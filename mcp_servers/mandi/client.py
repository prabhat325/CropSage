import json
import os
from datetime import datetime, timezone
from pathlib import Path
import httpx
from dotenv import load_dotenv

load_dotenv()

RESOURCE_ID = "9ef84268-d588-465a-a308-a864a43d0070"
API_URL = f"https://api.data.gov.in/resource/{RESOURCE_ID}"
CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "cache"


def _cache_file(crop: str, state: str, district: str) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    raw = f"mandi_{crop}_{state}_{district}".lower()
    safe_name = "".join(c if c.isalnum() else "_" for c in raw).strip("_")
    return CACHE_DIR / f"{safe_name}.json"


def fetch_mandi_prices(crop: str, state: str, district: str = "", limit: int = 10) -> dict:
    api_key = os.getenv("DATA_GOV_API_KEY")
    cache_path = _cache_file(crop, state, district)

    if not api_key:
        return {"ok": False, "data": None, "error": "DATA_GOV_API_KEY is missing in .env"}

    params = {
        "api-key": api_key,
        "format": "json",
        "limit": limit,
        "filters[commodity]": crop.strip().title(),
        "filters[state.keyword]": state.strip().title(),
    }
    if district.strip():
        params["filters[district]"] = district.strip().title()

    try:
        with httpx.Client(timeout=120.0) as client:
            resp = client.get(API_URL, params=params)
            resp.raise_for_status()
            records = resp.json().get("records", [])

        if not records:
            return {
                "ok": False,
                "data": [],
                "error": f"No mandi price records found for {crop} in {district or state}.",
            }

        markets = []
        for r in records:
            markets.append(
                {
                    "mandi": r.get("market", "Unknown"),
                    "district": r.get("district", district),
                    "state": r.get("state", state),
                    "commodity": r.get("commodity", crop),
                    "variety": r.get("variety", ""),
                    "min_price_inr_per_quintal": float(r.get("min_price") or 0),
                    "max_price_inr_per_quintal": float(r.get("max_price") or 0),
                    "modal_price_inr_per_quintal": float(r.get("modal_price") or 0),
                    "price_date": r.get("arrival_date", "Unknown"),
                }
            )

        # Sort highest modal price first
        markets.sort(key=lambda x: x["modal_price_inr_per_quintal"], reverse=True)

        payload = {
            "crop": crop,
            "state": state,
            "district": district or "All",
            "markets": markets,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "from_cache": False,
        }

        cache_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return {"ok": True, "data": payload, "error": None}

    except Exception as exc:
        if cache_path.exists():
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            cached["from_cache"] = True
            return {
                "ok": True,
                "data": cached,
                "error": f"Live API failed ({exc}); returned cached data.",
            }
        return {"ok": False, "data": None, "error": str(exc)}