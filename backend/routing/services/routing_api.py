"""OpenRouteService geocoding, truck routing, and 25-mile checkpoint sampling."""

from datetime import datetime, timedelta
import math
import requests

ORS_GEOCODE_URL = "https://api.heigit.org/pelias/v1/search"
ORS_DIRECTIONS_URL = "https://api.heigit.org/openrouteservice/v2/directions/driving-hgv/geojson"

CHECKPOINT_SPACING_MILES = 25.0
METERS_PER_MILE = 1609.344
EARTH_RADIUS_MILES = 3958.7613


class RoutingAPIError(Exception):
    """Raised when OpenRouteService geocoding or routing fails."""


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two (lat, lon) points in miles."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_MILES * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def geocode_place(query: str, api_key: str) -> dict:
    """Resolve a place name or address to {lat, lon, label} via OpenRouteService."""
    if not api_key:
        raise RoutingAPIError(
            "ORS_API_KEY is not configured. Add your free OpenRouteService API key to backend/.env."
        )

    try:
        resp = requests.get(
            ORS_GEOCODE_URL,
            params={"api_key": api_key, "text": query, "size": 1},
            timeout=15,
        )
    except requests.RequestException as exc:
        raise RoutingAPIError(f"Geocoding request failed: {exc}") from exc

    if resp.status_code != 200:
        raise RoutingAPIError(
            f"Geocoding failed for '{query}' (HTTP {resp.status_code}): {resp.text[:200]}"
        )

    features = resp.json().get("features", [])
    if not features:
        raise RoutingAPIError(f"Could not find location: '{query}'.")

    lon, lat = features[0]["geometry"]["coordinates"][:2]
    label = features[0].get("properties", {}).get("label", query)
    return {"lat": float(lat), "lon": float(lon), "label": label}


def _post_directions(payload: dict, api_key: str) -> list[dict]:
    """Execute a single ORS directions GeoJSON request and parse features."""
    headers = {
        "Authorization": api_key,
        "Content-Type": "application/json",
    }
    try:
        resp = requests.post(ORS_DIRECTIONS_URL, json=payload, headers=headers, timeout=25)
    except requests.RequestException as exc:
        raise RoutingAPIError(f"Directions request failed: {exc}") from exc

    if resp.status_code != 200:
        return []

    data = resp.json()
    parsed = []
    for feature in data.get("features", []):
        props = feature.get("properties", {})
        summary = props.get("summary", {})
        coords = feature.get("geometry", {}).get("coordinates", [])
        if not coords:
            continue
        distance_m = float(summary.get("distance", 0.0))
        duration_s = float(summary.get("duration", 0.0))
        parsed.append(
            {
                "distance_miles": round(distance_m / METERS_PER_MILE, 1),
                "duration_seconds": round(duration_s),
                "duration_minutes": round(duration_s / 60.0),
                "coordinates": [[c[1], c[0]] for c in coords],  # [lat, lon] for Leaflet
                "raw_coordinates": coords,  # [lon, lat]
            }
        )
    return parsed


def _build_detour_waypoint(
    origin: dict, dest: dict, offset_fraction: float
) -> list[float]:
    """Create a perpendicular waypoint near the route midpoint to force an alternate corridor."""
    mid_lat = (origin["lat"] + dest["lat"]) / 2.0
    mid_lon = (origin["lon"] + dest["lon"]) / 2.0
    d_lat = dest["lat"] - origin["lat"]
    d_lon = dest["lon"] - origin["lon"]
    # Perpendicular vector scaled by offset_fraction
    wp_lat = mid_lat - d_lon * offset_fraction
    wp_lon = mid_lon + d_lat * offset_fraction
    return [wp_lon, wp_lat]


def _is_distinct_route(candidate: dict, existing: list[dict]) -> bool:
    """Avoid returning near-identical duplicate routes."""
    for route in existing:
        dist_diff = abs(candidate["distance_miles"] - route["distance_miles"])
        dur_diff = abs(candidate["duration_seconds"] - route["duration_seconds"])
        if dist_diff < 1.5 and dur_diff < 120:
            return False
    return True


def fetch_three_routes(origin: dict, dest: dict, api_key: str) -> list[dict]:
    """Fetch 3 distinct truck routes from OpenRouteService.

    ORS's built-in `alternative_routes` only supports routes up to ~100 km.
    For longer interstate routes, we automatically fall back to requesting
    recommended, shortest, avoid-highways, and perpendicular-waypoint corridors.
    """
    coords_pair = [[origin["lon"], origin["lat"]], [dest["lon"], dest["lat"]]]

    # 1. Try native alternative_routes first (works well for regional routes <= 100 km)
    routes = _post_directions(
        {
            "coordinates": coords_pair,
            "alternative_routes": {
                "target_count": 3,
                "weight_factor": 1.4,
                "share_factor": 0.6,
            },
        },
        api_key,
    )

    if len(routes) >= 3:
        return routes[:3]

    # 2. Fallback / supplement for long-haul corridors (> 100 km)
    candidate_payloads = [
        {"coordinates": coords_pair, "preference": "recommended"},
        {"coordinates": coords_pair, "preference": "shortest"},
        {
            "coordinates": coords_pair,
            "preference": "recommended",
            "options": {"avoid_features": ["tollways"]},
        },
        {
            "coordinates": [
                coords_pair[0],
                _build_detour_waypoint(origin, dest, 0.08),
                coords_pair[1],
            ],
            "preference": "recommended",
        },
        {
            "coordinates": [
                coords_pair[0],
                _build_detour_waypoint(origin, dest, -0.08),
                coords_pair[1],
            ],
            "preference": "recommended",
        },
    ]

    for payload in candidate_payloads:
        if len(routes) >= 3:
            break
        for candidate in _post_directions(payload, api_key):
            if _is_distinct_route(candidate, routes):
                routes.append(candidate)
                if len(routes) >= 3:
                    break

    if not routes:
        raise RoutingAPIError(
            "OpenRouteService could not find a drivable truck route between those locations."
        )

    return routes[:3]


def sample_checkpoints(
    lat_lon_coords: list[list[float]],
    total_distance_miles: float,
    total_duration_seconds: float,
    departure_time: datetime,
    spacing_miles: float = CHECKPOINT_SPACING_MILES,
) -> list[dict]:
    """Walk route coordinates and place checkpoints every `spacing_miles` (25 mi).

    Computes each checkpoint's ETA using:
        ETA = departure_time + (distance_to_checkpoint / average_speed)
    """
    if not lat_lon_coords:
        return []

    avg_speed_mph = (
        total_distance_miles / (total_duration_seconds / 3600.0)
        if total_duration_seconds > 0 and total_distance_miles > 0
        else 55.0
    )

    checkpoints = [
        {
            "index": 0,
            "lat": round(lat_lon_coords[0][0], 5),
            "lon": round(lat_lon_coords[0][1], 5),
            "distance_miles": 0.0,
            "eta": (departure_time).isoformat(),
            "_eta_dt": departure_time,
        }
    ]

    cumulative_miles = 0.0
    next_target = spacing_miles

    for i in range(1, len(lat_lon_coords)):
        prev_lat, prev_lon = lat_lon_coords[i - 1]
        curr_lat, curr_lon = lat_lon_coords[i]
        seg_len = haversine_miles(prev_lat, prev_lon, curr_lat, curr_lon)

        if seg_len <= 0:
            continue

        while cumulative_miles + seg_len >= next_target:
            fraction = (next_target - cumulative_miles) / seg_len
            interp_lat = prev_lat + fraction * (curr_lat - prev_lat)
            interp_lon = prev_lon + fraction * (curr_lon - prev_lon)
            eta_dt = departure_time + timedelta(hours=next_target / avg_speed_mph)

            checkpoints.append(
                {
                    "index": len(checkpoints),
                    "lat": round(interp_lat, 5),
                    "lon": round(interp_lon, 5),
                    "distance_miles": round(next_target, 1),
                    "eta": eta_dt.isoformat(),
                    "_eta_dt": eta_dt,
                }
            )
            next_target += spacing_miles

        cumulative_miles += seg_len

    # Include final destination checkpoint if more than 2 miles past the last marker
    last_cp = checkpoints[-1]
    if total_distance_miles - last_cp["distance_miles"] > 2.0:
        end_eta = departure_time + timedelta(seconds=total_duration_seconds)
        checkpoints.append(
            {
                "index": len(checkpoints),
                "lat": round(lat_lon_coords[-1][0], 5),
                "lon": round(lat_lon_coords[-1][1], 5),
                "distance_miles": round(total_distance_miles, 1),
                "eta": end_eta.isoformat(),
                "_eta_dt": end_eta,
            }
        )

    return checkpoints
