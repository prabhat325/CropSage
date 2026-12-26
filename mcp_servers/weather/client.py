import json
from datetime import datetime, timezone
from pathlib import Path
import httpx

REVERSE_GEOCODE_URL = "https://api-bdc.io/data/reverse-geocode-client"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "cache"


def _cache_file(location: str) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = "".join(c if c.isalnum() else "_" for c in location.lower()).strip("_")
    return CACHE_DIR / f"weather_{safe_name}.json"


def _spray_advice(rain_prob: float, wind_kmh: float) -> str:
    if rain_prob >= 40:
        return "Not suitable for spraying (high chance of rain)."
    if wind_kmh >= 15:
        return "Not suitable for spraying (high wind may cause drift)."
    return "Suitable for spraying (prefer early morning or late afternoon)."


def reverse_geocode(lat: float, lon: float) -> dict:
    """Resolve latitude/longitude into city/district and state using BigDataCloud."""
    with httpx.Client(timeout=10.0, follow_redirects=True) as client:
        resp = client.get(
            REVERSE_GEOCODE_URL,
            params={"latitude": lat, "longitude": lon, "localityLanguage": "en"},
        )
        resp.raise_for_status()
        data = resp.json()

    city = (
        data.get("city")
        or data.get("locality")
        or data.get("principalSubdivision")
        or ""
    ).strip()
    state = (data.get("principalSubdivision") or "").strip()
    display_name = ", ".join(p for p in [city, state] if p) or f"{lat:.2f}, {lon:.2f}"
    return {
        "city": city,
        "district": city,
        "state": state,
        "display_name": display_name,
    }


def fetch_weather_by_coords(
    lat: float,
    lon: float,
    days: int = 3,
    location_name: str = "",
) -> dict:
    """Fetch weather forecast directly for exact GPS coordinates."""
    days = max(1, min(days, 7))
    resolved_name = location_name or f"{lat:.2f}, {lon:.2f}"
    cache_path = _cache_file(f"{resolved_name}_{lat:.2f}_{lon:.2f}")

    try:
        with httpx.Client(timeout=10.0) as client:
            fc_resp = client.get(
                FORECAST_URL,
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,relative_humidity_2m,wind_speed_10m",
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max",
                    "forecast_days": days,
                    "timezone": "auto",
                },
            )
            fc_resp.raise_for_status()
            fc = fc_resp.json()

        daily = fc.get("daily", {})
        current = fc.get("current", {})
        forecast_days = []
        dates = daily.get("time", [])
        for i, date_str in enumerate(dates):
            rain_prob = daily.get("precipitation_probability_max", [0] * len(dates))[i] or 0
            rain_mm = daily.get("precipitation_sum", [0] * len(dates))[i] or 0
            wind_max = daily.get("wind_speed_10m_max", [0] * len(dates))[i] or 0
            forecast_days.append(
                {
                    "date": date_str,
                    "temp_min_c": daily.get("temperature_2m_min", [None] * len(dates))[i],
                    "temp_max_c": daily.get("temperature_2m_max", [None] * len(dates))[i],
                    "rain_mm": rain_mm,
                    "rain_probability_pct": rain_prob,
                    "wind_max_kmh": wind_max,
                    "spraying_advice": _spray_advice(rain_prob, wind_max),
                }
            )

        payload = {
            "location": resolved_name,
            "latitude": lat,
            "longitude": lon,
            "current_temp_c": current.get("temperature_2m"),
            "current_humidity_pct": current.get("relative_humidity_2m"),
            "current_wind_kmh": current.get("wind_speed_10m"),
            "forecast": forecast_days,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "from_cache": False,
        }
        cache_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return {"ok": True, "data": payload, "error": None}
    except Exception as exc:
        if cache_path.exists():
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            cached["from_cache"] = True
            return {"ok": True, "data": cached, "error": f"Live API failed ({exc}); returned cached data."}
        return {"ok": False, "data": None, "error": str(exc)}


def fetch_weather(location: str, days: int = 3) -> dict:
    days = max(1, min(days, 7))
    cache_path = _cache_file(location)

    try:
        with httpx.Client(timeout=10.0) as client:
            # 1. Geocode location -> latitude & longitude
            geo_resp = client.get(
                GEOCODE_URL,
                params={"name": location, "count": 1, "language": "en", "format": "json"},
            )
            geo_resp.raise_for_status()
            geo_results = geo_resp.json().get("results") or []
            if not geo_results:
                return {"ok": False, "data": None, "error": f"Location not found: {location}"}

            place = geo_results[0]
            lat, lon = place["latitude"], place["longitude"]
            resolved_name = f"{place.get('name', location)}, {place.get('admin1', '')}".strip(", ")

            # 2. Fetch daily forecast + current humidity
            fc_resp = client.get(
                FORECAST_URL,
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,relative_humidity_2m,wind_speed_10m",
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max",
                    "forecast_days": days,
                    "timezone": "auto",
                },
            )
            fc_resp.raise_for_status()
            fc = fc_resp.json()

        daily = fc.get("daily", {})
        current = fc.get("current", {})
        forecast_days = []

        dates = daily.get("time", [])
        for i, date_str in enumerate(dates):
            rain_prob = daily.get("precipitation_probability_max", [0] * len(dates))[i] or 0
            rain_mm = daily.get("precipitation_sum", [0] * len(dates))[i] or 0
            wind_max = daily.get("wind_speed_10m_max", [0] * len(dates))[i] or 0
            forecast_days.append(
                {
                    "date": date_str,
                    "temp_min_c": daily.get("temperature_2m_min", [None] * len(dates))[i],
                    "temp_max_c": daily.get("temperature_2m_max", [None] * len(dates))[i],
                    "rain_mm": rain_mm,
                    "rain_probability_pct": rain_prob,
                    "wind_max_kmh": wind_max,
                    "spraying_advice": _spray_advice(rain_prob, wind_max),
                }
            )

        payload = {
            "location": resolved_name,
            "current_temp_c": current.get("temperature_2m"),
            "current_humidity_pct": current.get("relative_humidity_2m"),
            "current_wind_kmh": current.get("wind_speed_10m"),
            "forecast": forecast_days,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "from_cache": False,
        }

        cache_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return {"ok": True, "data": payload, "error": None}

    except Exception as exc:
        # Fallback to cached data if available
        if cache_path.exists():
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            cached["from_cache"] = True
            return {"ok": True, "data": cached, "error": f"Live API failed ({exc}); returned cached data."}
        return {"ok": False, "data": None, "error": str(exc)}