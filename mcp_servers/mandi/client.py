import json
import os
from datetime import datetime, timezone
from pathlib import Path
import httpx
from dotenv import load_dotenv

load_dotenv()

RESOURCE_ID = "9ef84268-d588-465a-a308-a864a43d0070"
DATA_GOV_URL = f"https://api.data.gov.in/resource/{RESOURCE_ID}"
SECONDARY_API_URL = "https://mandi-api.onrender.com/v1/prices"
CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "cache"


def _cache_file(crop: str, state: str, district: str) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    raw = f"mandi_{crop}_{state}_{district}".lower()
    safe_name = "".join(c if c.isalnum() else "_" for c in raw).strip("_")
    return CACHE_DIR / f"{safe_name}.json"


def _normalize_record(r: dict, crop: str, state: str, district: str) -> dict:
    """Normalize records from either data.gov.in or mandi-api.onrender.com into one schema."""
    return {
        "mandi": r.get("market") or r.get("mandi") or "Unknown",
        "district": r.get("district") or district or "",
        "state": r.get("state") or state,
        "commodity": r.get("commodity") or crop,
        "variety": r.get("variety") or "",
        "min_price_inr_per_quintal": float(r.get("min_price") or r.get("minPrice") or 0),
        "max_price_inr_per_quintal": float(r.get("max_price") or r.get("maxPrice") or 0),
        "modal_price_inr_per_quintal": float(r.get("modal_price") or r.get("modalPrice") or 0),
        "price_date": r.get("arrival_date") or r.get("date") or r.get("price_date") or "Unknown",
    }


def _matches_district(record: dict, target_district: str) -> bool:
    """Return True if a mandi record belongs to the requested city/district."""
    target = target_district.strip().lower()
    if not target:
        return True
    rec_dist = (record.get("district") or "").strip().lower()
    rec_mandi = (record.get("mandi") or "").strip().lower()
    return rec_dist == target or target in rec_dist or target in rec_mandi


def _fetch_from_data_gov(crop: str, state: str, district: str, limit: int) -> list[dict]:
    api_key = os.getenv("DATA_GOV_API_KEY")
    if not api_key:
        raise ValueError("DATA_GOV_API_KEY is missing in .env")

    params = {
        "api-key": api_key,
        "format": "json",
        "limit": limit,
        "filters[commodity]": crop.strip().title(),
        "filters[state.keyword]": state.strip().title(),
    }
    if district.strip():
        params["filters[district]"] = district.strip().title()

    with httpx.Client(timeout=30.0) as client:
        resp = client.get(DATA_GOV_URL, params=params)
        resp.raise_for_status()
        records = resp.json().get("records", [])

    markets = [_normalize_record(r, crop, state, district) for r in records]
    if district.strip():
        markets = [m for m in markets if _matches_district(m, district)]
    return markets


def _fetch_from_secondary(crop: str, state: str, district: str, limit: int) -> list[dict]:
    params = {
        "state": state.strip().title(),
        "commodity": crop.strip().title(),
    }

    with httpx.Client(timeout=20.0) as client:
        resp = client.get(
            SECONDARY_API_URL,
            params=params,
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()
        body = resp.json()

    # Handle both {"data": [...]} and raw list [...] responses
    if isinstance(body, dict):
        records = body.get("data") or body.get("records") or body.get("prices") or []
    elif isinstance(body, list):
        records = body
    else:
        records = []

    markets = [_normalize_record(r, crop, state, district) for r in records]

    # Strictly filter to the requested city/district (do not leak other cities in the state)
    if district.strip():
        markets = [m for m in markets if _matches_district(m, district)]

    return markets[:limit]


def fetch_mandi_prices(crop: str, state: str, district: str = "", limit: int = 10) -> dict:
    cache_path = _cache_file(crop, state, district)
    errors = []

    # 1. Primary: data.gov.in
    try:
        markets = _fetch_from_data_gov(crop, state, district, limit)
        if markets:
            markets.sort(key=lambda x: x["modal_price_inr_per_quintal"], reverse=True)
            payload = {
                "crop": crop,
                "state": state,
                "district": district or "All",
                "markets": markets,
                "source": "data.gov.in",
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "from_cache": False,
            }
            cache_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            return {"ok": True, "data": payload, "error": None}
        errors.append("data.gov.in returned 0 records")
    except Exception as exc:
        errors.append(f"data.gov.in failed: {exc}")

    # 2. Secondary fallback: mandi-api.onrender.com
    try:
        markets = _fetch_from_secondary(crop, state, district, limit)
        if markets:
            markets.sort(key=lambda x: x["modal_price_inr_per_quintal"], reverse=True)
            payload = {
                "crop": crop,
                "state": state,
                "district": district or "All",
                "markets": markets,
                "source": "mandi-api.onrender.com",
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "from_cache": False,
            }
            cache_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            return {"ok": True, "data": payload, "error": None}
        errors.append("mandi-api.onrender.com returned 0 records")
    except Exception as exc:
        errors.append(f"mandi-api.onrender.com failed: {exc}")

    # 3. Final fallback: local cache (still strictly filtered by city/district)
    if cache_path.exists():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        cached_markets = cached.get("markets") or []
        if district.strip():
            cached_markets = [m for m in cached_markets if _matches_district(m, district)]
        if cached_markets:
            cached["markets"] = cached_markets
            cached["from_cache"] = True
            return {
                "ok": True,
                "data": cached,
                "error": f"Live APIs failed ({' | '.join(errors)}); returned cached data.",
            }
        # Remove stale cache file that doesn't match the requested district
        cache_path.unlink(missing_ok=True)

    return {"ok": False, "data": None, "error": " | ".join(errors)}