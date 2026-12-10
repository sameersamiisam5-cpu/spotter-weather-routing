"""Open-Meteo hourly weather fetching for route checkpoints and 0-48h forecast slider."""

from datetime import datetime, timedelta, timezone
import requests

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
CM_PER_INCH = 2.54
FORECAST_SLIDER_HOURS = 48


class WeatherAPIError(Exception):
    """Raised when Open-Meteo weather fetching fails."""


def _to_utc_hour_key(dt: datetime) -> str:
    """Format a datetime truncated to the nearest UTC hour matching Open-Meteo keys."""
    if dt.tzinfo is None:
        utc_dt = dt.replace(tzinfo=timezone.utc)
    else:
        utc_dt = dt.astimezone(timezone.utc)
    rounded = utc_dt.replace(minute=0, second=0, microsecond=0)
    return rounded.strftime("%Y-%m-%dT%H:%M")


def _extract_weather_at_hour(hourly: dict, time_index_map: dict[str, int], target_dt: datetime) -> dict:
    """Look up wind (mph), rain (in/hr), and snow (in/hr) for a target UTC hour."""
    times = hourly.get("time", [])
    if not times:
        return {"wind_mph": 0.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0}

    key = _to_utc_hour_key(target_dt)
    idx = time_index_map.get(key)
    if idx is None:
        # Clamp to earliest or latest available forecast hour
        idx = 0 if key < times[0] else len(times) - 1

    wind = hourly.get("wind_speed_10m", [0.0])[idx] or 0.0
    rain = hourly.get("precipitation", [0.0])[idx] or 0.0
    # Open-Meteo returns snowfall in cm even when precipitation_unit=inch
    snow_cm = hourly.get("snowfall", [0.0])[idx] or 0.0

    return {
        "wind_mph": round(float(wind), 1),
        "rain_in_hr": round(float(rain), 3),
        "snow_in_hr": round(float(snow_cm) / CM_PER_INCH, 3),
    }


def fetch_weather_for_checkpoints(checkpoints: list[dict]) -> list[list[dict]]:
    """Batch-fetch 7-day hourly weather for all checkpoints in a single Open-Meteo call.

    Returns a list aligned with `checkpoints`, where each item is a 49-element list
    (offset 0..48 hours from that checkpoint's planned ETA) of weather dicts:
        {wind_mph, rain_in_hr, snow_in_hr}
    """
    if not checkpoints:
        return []

    all_forecasts: list[list[dict]] = []
    batch_size = 50

    for start in range(0, len(checkpoints), batch_size):
        batch = checkpoints[start : start + batch_size]
        latitudes = ",".join(str(cp["lat"]) for cp in batch)
        longitudes = ",".join(str(cp["lon"]) for cp in batch)

        try:
            resp = requests.get(
                OPEN_METEO_URL,
                params={
                    "latitude": latitudes,
                    "longitude": longitudes,
                    "hourly": "wind_speed_10m,precipitation,snowfall",
                    "wind_speed_unit": "mph",
                    "precipitation_unit": "inch",
                    "forecast_days": 7,
                    "timezone": "UTC",
                },
                timeout=20,
            )
        except requests.RequestException as exc:
            raise WeatherAPIError(f"Open-Meteo request failed: {exc}") from exc

        if resp.status_code != 200:
            raise WeatherAPIError(
                f"Open-Meteo returned HTTP {resp.status_code}: {resp.text[:200]}"
            )

        payload = resp.json()
        # Open-Meteo returns a dict for 1 coordinate, or a list of dicts for multiple
        results = payload if isinstance(payload, list) else [payload]

        for cp, location_data in zip(batch, results):
            hourly = location_data.get("hourly", {})
            times = hourly.get("time", [])
            time_index_map = {t: i for i, t in enumerate(times)}
            base_eta: datetime = cp["_eta_dt"]

            cp_series = []
            for offset in range(FORECAST_SLIDER_HOURS + 1):
                target_dt = base_eta + timedelta(hours=offset)
                cp_series.append(_extract_weather_at_hour(hourly, time_index_map, target_dt))
            all_forecasts.append(cp_series)

    return all_forecasts
