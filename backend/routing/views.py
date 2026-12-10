from datetime import timezone
from django.conf import settings
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .serializers import PlanRouteRequestSerializer
from .services.recommend import recommend_route, summarize_route_risk
from .services.risk import evaluate_checkpoint_risk
from .services.routing_api import (
    CHECKPOINT_SPACING_MILES,
    RoutingAPIError,
    fetch_three_routes,
    geocode_place,
    sample_checkpoints,
)
from .services.weather_api import WeatherAPIError, fetch_weather_for_checkpoints


@api_view(["GET"])
def health_check(request):
    return Response({"status": "ok"})


def _downsample_coordinates(coords: list[list[float]], max_points: int = 500) -> list[list[float]]:
    """Keep route polylines crisp while capping JSON size for fast map rendering."""
    if len(coords) <= max_points:
        return coords
    step = len(coords) / max_points
    sampled = [coords[int(i * step)] for i in range(max_points - 1)]
    sampled.append(coords[-1])
    return sampled


@api_view(["POST"])
def plan_route(request):
    serializer = PlanRouteRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"error": "Invalid request parameters.", "details": serializer.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    data = serializer.validated_data
    departure_dt = data["departure_time"]
    if departure_dt.tzinfo is None:
        departure_dt = departure_dt.replace(tzinfo=timezone.utc)
    else:
        departure_dt = departure_dt.astimezone(timezone.utc)

    load_weight = float(data["load_weight"])

    try:
        origin_geo = geocode_place(data["origin"], settings.ORS_API_KEY)
        dest_geo = geocode_place(data["destination"], settings.ORS_API_KEY)
        raw_routes = fetch_three_routes(origin_geo, dest_geo, settings.ORS_API_KEY)
    except RoutingAPIError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    # Sample 25-mile checkpoints for all routes
    all_checkpoints: list[dict] = []
    route_checkpoints_list: list[list[dict]] = []
    for raw_route in raw_routes:
        cps = sample_checkpoints(
            raw_route["coordinates"],
            raw_route["distance_miles"],
            raw_route["duration_seconds"],
            departure_dt,
            spacing_miles=CHECKPOINT_SPACING_MILES,
        )
        route_checkpoints_list.append(cps)
        all_checkpoints.extend(cps)

    # Batch-fetch 0..48h weather for all checkpoints across all 3 routes
    try:
        all_weather_series = fetch_weather_for_checkpoints(all_checkpoints)
    except WeatherAPIError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

    # Attach weather & risk evaluations (both baseline 0h and 0..48h slider snapshots)
    routes_payload = []
    cursor = 0
    for idx, (raw_route, cps) in enumerate(zip(raw_routes, route_checkpoints_list)):
        count = len(cps)
        route_weather = all_weather_series[cursor : cursor + count]
        cursor += count

        enriched_checkpoints = []
        for cp, hourly_series in zip(cps, route_weather):
            hourly_forecast = []
            for offset_hr, wx in enumerate(hourly_series):
                risk_info = evaluate_checkpoint_risk(
                    wind_mph=wx["wind_mph"],
                    rain_in_hr=wx["rain_in_hr"],
                    snow_in_hr=wx["snow_in_hr"],
                    load_weight_lbs=load_weight,
                )
                hourly_forecast.append(
                    {
                        "offset_hours": offset_hr,
                        "wind_mph": wx["wind_mph"],
                        "rain_in_hr": wx["rain_in_hr"],
                        "snow_in_hr": wx["snow_in_hr"],
                        **risk_info,
                    }
                )

            baseline = hourly_forecast[0]
            enriched_checkpoints.append(
                {
                    "index": cp["index"],
                    "lat": cp["lat"],
                    "lon": cp["lon"],
                    "distance_miles": cp["distance_miles"],
                    "eta": cp["eta"],
                    "wind_mph": baseline["wind_mph"],
                    "rain_in_hr": baseline["rain_in_hr"],
                    "snow_in_hr": baseline["snow_in_hr"],
                    "risk_score": baseline["risk_score"],
                    "risk_level": baseline["risk_level"],
                    "base_risk_level": baseline["base_risk_level"],
                    "escalated_by_load": baseline["escalated_by_load"],
                    "hourly_forecast": hourly_forecast,
                }
            )

        risk_summary = summarize_route_risk(
            enriched_checkpoints, raw_route["distance_miles"]
        )

        routes_payload.append(
            {
                "id": f"route-{idx + 1}",
                "name": f"Route {idx + 1}",
                "distance_miles": raw_route["distance_miles"],
                "duration_seconds": raw_route["duration_seconds"],
                "duration_minutes": raw_route["duration_minutes"],
                "coordinates": _downsample_coordinates(raw_route["coordinates"]),
                "checkpoints": enriched_checkpoints,
                "risk_summary": risk_summary,
                "recommended": False,
            }
        )

    rec_idx, rec_reason = recommend_route(routes_payload)
    routes_payload[rec_idx]["recommended"] = True

    return Response(
        {
            "origin": origin_geo,
            "destination": dest_geo,
            "departure_time": departure_dt.isoformat(),
            "load_weight": load_weight,
            "checkpoint_spacing_miles": CHECKPOINT_SPACING_MILES,
            "recommended_route_id": routes_payload[rec_idx]["id"],
            "recommendation_reason": rec_reason,
            "routes": routes_payload,
        }
    )
