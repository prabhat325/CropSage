from concurrent.futures import ThreadPoolExecutor
import math
import re

from fastapi import APIRouter, Depends, HTTPException, Query
import httpx
from pydantic import BaseModel
from sqlalchemy.orm import Session

from agents.mcp_client import call_mcp_tool_sync
from backend.database.db import get_db
from backend.database.models import Conversation, Detection, FarmerProfile, User
from backend.utils.dependencies import get_current_user
from mcp_servers.weather.client import fetch_weather_by_coords, reverse_geocode


class LocationUpdateRequest(BaseModel):
    lat: float | None = None
    lon: float | None = None
    city: str | None = None
    state: str | None = None

router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"],
)


def _translate_spray_advice(advice: str | None, language: str) -> str | None:
    if not advice or language != "hi":
        return advice
    mapping = {
        "Suitable for spraying (prefer early morning or late afternoon).":
            "छिड़काव के लिए उपयुक्त (सुबह जल्दी या देर दोपहर को करें)।",
        "Not suitable for spraying (high chance of rain).":
            "छिड़काव के लिए उपयुक्त नहीं (बारिश की अधिक संभावना है)।",
        "Not suitable for spraying (high wind may cause drift).":
            "छिड़काव के लिए उपयुक्त नहीं (तेज़ हवा के कारण दवा उड़ सकती है)।",
    }
    return mapping.get(advice, advice)


def _format_weather_for_ui(weather_res: dict, language: str = "en") -> dict | None:
    if not weather_res or not weather_res.get("ok") or not weather_res.get("data"):
        return None
    w = weather_res["data"]
    forecast_items = []
    spray_advice = None
    for idx, f in enumerate(w.get("forecast") or []):
        if idx == 0:
            spray_advice = _translate_spray_advice(f.get("spraying_advice"), language)
        forecast_items.append(
            {
                "date": f.get("date"),
                "temp_max": f.get("temp_max_c"),
                "temp_min": f.get("temp_min_c"),
                "rain_chance": f.get("rain_probability_pct", 0),
                "wind_kmh": f.get("wind_max_kmh", 0),
            }
        )
    irrigation_advice = None
    if forecast_items:
        rain0 = forecast_items[0].get("rain_chance") or 0
        if language == "hi":
            irrigation_advice = (
                "आज बारिश की संभावना है। सिंचाई टालने पर विचार करें।"
                if rain0 >= 50
                else "आज बारिश की संभावना कम है। मिट्टी की नमी के अनुसार सिंचाई करें।"
            )
        else:
            irrigation_advice = (
                "Rain is likely today. Consider delaying irrigation."
                if rain0 >= 50
                else "Low rain chance today. Irrigate as needed based on soil moisture."
            )

    fetched_at = w.get("fetched_at") or ""
    as_of = fetched_at[:10] if len(fetched_at) >= 10 else fetched_at
    return {
        "location": w.get("location"),
        "as_of": as_of,
        "cached": bool(w.get("from_cache", False)),
        "forecast": forecast_items,
        "spray_advice": spray_advice,
        "irrigation_advice": irrigation_advice,
    }


def _format_mandi_for_ui(mandi_res: dict) -> dict | None:
    if not mandi_res or not mandi_res.get("ok") or not mandi_res.get("data"):
        return None
    m = mandi_res["data"]
    markets = m.get("markets") or []
    if not markets:
        return None
    prices = [
        {
            "market": mk.get("mandi"),
            "price_per_quintal": mk.get("modal_price_inr_per_quintal"),
            "date": mk.get("price_date"),
        }
        for mk in markets
    ]
    best = max(markets, key=lambda mk: mk.get("modal_price_inr_per_quintal") or 0)
    fetched_at = m.get("fetched_at") or ""
    as_of = fetched_at[:10] if len(fetched_at) >= 10 else fetched_at
    return {
        "commodity": m.get("crop"),
        "as_of": as_of,
        "cached": bool(m.get("from_cache", False)),
        "best_market": best.get("mandi"),
        "prices": prices,
    }


@router.post("/location")
def update_user_location(
    req: LocationUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Save farmer's location from either GPS coordinates (lat/lon) or manual city/state."""
    if req.city and req.city.strip():
        import httpx

        city_query = req.city.strip()
        state_input = (req.state or "").strip()
        try:
            with httpx.Client(timeout=10.0) as client:
                r = client.get(
                    "https://geocoding-api.open-meteo.com/v1/search",
                    params={"name": city_query, "count": 1, "language": "en", "format": "json"},
                )
                r.raise_for_status()
                results = r.json().get("results") or []
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Could not look up city: {exc}")

        if results:
            place = results[0]
            geo = {
                "city": place.get("name") or city_query,
                "district": place.get("name") or city_query,
                "state": state_input or place.get("admin1") or "",
                "lat": place.get("latitude"),
                "lon": place.get("longitude"),
            }
            geo["display_name"] = ", ".join(p for p in [geo["city"], geo["state"]] if p)
        else:
            geo = {
                "city": city_query,
                "district": city_query,
                "state": state_input,
                "lat": None,
                "lon": None,
                "display_name": ", ".join(p for p in [city_query, state_input] if p),
            }
    elif req.lat is not None and req.lon is not None:
        try:
            geo = reverse_geocode(req.lat, req.lon)
            geo["lat"] = req.lat
            geo["lon"] = req.lon
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Could not detect location name: {exc}")
    else:
        raise HTTPException(status_code=400, detail="Provide either lat/lon or city name.")

    profile = (
        db.query(FarmerProfile)
        .filter(FarmerProfile.user_id == current_user.id)
        .first()
    )
    if profile is None:
        profile = FarmerProfile(user_id=current_user.id)
        db.add(profile)

    if geo["district"]:
        profile.district = geo["district"]
    if geo["state"]:
        profile.state = geo["state"]

    db.commit()
    db.refresh(profile)

    return {
        "ok": True,
        "data": {
            "lat": geo.get("lat"),
            "lon": geo.get("lon"),
            "city": geo["city"],
            "district": geo["district"],
            "state": geo["state"],
            "display_name": geo["display_name"],
        },
        "error": None,
    }


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two GPS coordinates in kilometers."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _geocode_open_meteo(client: httpx.Client, name: str) -> tuple[float, float, str] | None:
    q = name.strip()
    if not q:
        return None
    try:
        r = client.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": q, "count": 1, "language": "en", "format": "json"},
        )
        if r.status_code == 200:
            results = r.json().get("results") or []
            if results:
                p = results[0]
                label = ", ".join(x for x in [p.get("name"), p.get("admin1")] if x) or q
                return float(p["latitude"]), float(p["longitude"]), label
    except Exception:
        pass
    return None


def _geocode_nominatim(client: httpx.Client, params: dict) -> tuple[float, float, str] | None:
    try:
        r = client.get(
            "https://nominatim.openstreetmap.org/search",
            params={**params, "format": "json", "limit": 1},
            headers={"User-Agent": "CropSage/1.0 (Smart Farming Assistant)"},
        )
        if r.status_code == 200:
            items = r.json() or []
            if items:
                p = items[0]
                return float(p["lat"]), float(p["lon"]), p.get("display_name") or ""
    except Exception:
        pass
    return None


@router.get("/distance")
def get_mandi_distance(
    pincode: str = Query(..., min_length=6, max_length=6),
    mandi: str = Query(..., min_length=1, max_length=150),
    district: str = Query(default="", max_length=100),
    current_user: User = Depends(get_current_user),
):
    """Estimate road distance (Haversine x 1.25) between a 6-digit Indian PIN code and a mandi."""
    pin = pincode.strip()
    if not re.fullmatch(r"\d{6}", pin):
        return {
            "ok": False,
            "distance_km": None,
            "error": "Please enter a valid 6-digit Indian PIN code.",
        }

    mandi_clean = re.sub(r"\bAPMC\b", "", mandi, flags=re.IGNORECASE).strip(" ,-") or mandi.strip()
    district_clean = district.strip()

    try:
        with httpx.Client(timeout=4.0) as client:
            # 1. Validate PIN code via Postal PIN Code API
            pin_resp = client.get(f"https://api.postalpincode.in/pincode/{pin}")
            pin_resp.raise_for_status()
            pin_data = pin_resp.json()
            if (
                not isinstance(pin_data, list)
                or not pin_data
                or pin_data[0].get("Status") != "Success"
                or not pin_data[0].get("PostOffice")
            ):
                return {
                    "ok": False,
                    "distance_km": None,
                    "error": f"PIN code {pin} was not found. Please check and try again.",
                }

            po = pin_data[0]["PostOffice"][0]
            po_name = (po.get("Name") or "").strip()
            po_block = (po.get("Block") or "").strip()
            po_district = (po.get("District") or "").strip()
            po_state = (po.get("State") or "").strip()
            origin_label = ", ".join(x for x in [po_name or po_block, po_district, po_state] if x)

            # 2. Fast geocoding: Nominatim postalcode for PIN, Open-Meteo for mandi/district
            origin_geo = (
                _geocode_nominatim(client, {"postalcode": pin, "country": "India"})
                or _geocode_open_meteo(client, po_district)
            )
            dest_geo = (
                _geocode_open_meteo(client, mandi_clean)
                or _geocode_nominatim(client, {"q": f"{mandi_clean}, {district_clean}, India", "countrycodes": "in"})
                or _geocode_open_meteo(client, district_clean)
            )

            if not origin_geo or not dest_geo:
                return {
                    "ok": False,
                    "distance_km": None,
                    "origin": origin_label or pin,
                    "destination": mandi,
                    "error": "Could not estimate distance automatically; please enter km manually.",
                }

            # 3. Haversine straight-line distance * 1.25 Indian road factor
            straight_km = _haversine_km(origin_geo[0], origin_geo[1], dest_geo[0], dest_geo[1])
            road_km = round(straight_km * 1.25, 1)

            return {
                "ok": True,
                "distance_km": road_km,
                "origin": origin_label or origin_geo[2],
                "destination": mandi,
            }
    except Exception:
        return {
            "ok": False,
            "distance_km": None,
            "error": "Could not estimate distance automatically; please enter km manually.",
        }


@router.get("/mandi")
def get_dashboard_mandi(
    crop: str = Query(default="Wheat"),
    state: str | None = Query(default=None),
    district: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Fetch only mandi prices for the selected crop and user's location."""
    profile = (
        db.query(FarmerProfile)
        .filter(FarmerProfile.user_id == current_user.id)
        .first()
    )
    resolved_district = (district if district is not None else (profile.district if profile else "") or "").strip()
    resolved_state = (state if state is not None else (profile.state if profile else "") or "").strip()
    if not resolved_state:
        return {
            "ok": True,
            "data": {"location_needed": True, "mandi": None},
            "error": None,
        }

    mandi_res = call_mcp_tool_sync(
        "get_mandi_prices",
        {"crop": (crop or "Wheat").strip(), "state": resolved_state, "district": resolved_district},
    )
    return {
        "ok": True,
        "data": {"location_needed": False, "mandi": _format_mandi_for_ui(mandi_res)},
        "error": None,
    }


@router.get("")
def get_dashboard(
    language: str = Query(default="en"),
    crop: str = Query(default="Wheat"),
    lat: float | None = Query(default=None),
    lon: float | None = Query(default=None),
    location: str | None = Query(default=None),
    state: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Dashboard endpoint powered by the user's detected/saved location (no random city fallback)."""
    profile = (
        db.query(FarmerProfile)
        .filter(FarmerProfile.user_id == current_user.id)
        .first()
    )

    resolved_display = None
    resolved_district = (location or (profile.district if profile else None) or "").strip()
    resolved_state = (state or (profile.state if profile else None) or "").strip()

    if lat is not None and lon is not None:
        try:
            geo = reverse_geocode(lat, lon)
            resolved_display = geo["display_name"]
            if not resolved_district:
                resolved_district = geo["district"]
            if not resolved_state:
                resolved_state = geo["state"]
        except Exception:
            resolved_display = f"{lat:.2f}, {lon:.2f}"

    has_location = (lat is not None and lon is not None) or bool(resolved_district or resolved_state)
    weather_res = None
    mandi_res = None

    if has_location:
        with ThreadPoolExecutor(max_workers=2) as pool:
            if lat is not None and lon is not None:
                wx_future = pool.submit(
                    fetch_weather_by_coords,
                    lat,
                    lon,
                    3,
                    resolved_display or resolved_district,
                )
            else:
                wx_location = ", ".join(p for p in [resolved_district, resolved_state] if p)
                wx_future = pool.submit(call_mcp_tool_sync, "get_forecast", {"location": wx_location, "days": 3})

            mandi_future = None
            if resolved_state:
                mandi_future = pool.submit(
                    call_mcp_tool_sync,
                    "get_mandi_prices",
                    {"crop": (crop or "Wheat").strip(), "state": resolved_state, "district": resolved_district},
                )

            weather_res = wx_future.result()
            mandi_res = mandi_future.result() if mandi_future else None

    detections = (
        db.query(Detection)
        .filter(Detection.user_id == current_user.id)
        .order_by(Detection.created_at.desc())
        .limit(20)
        .all()
    )

    detection_list = []
    for d in detections:
        conf = None
        if d.confidence is not None:
            try:
                conf = float(d.confidence)
            except ValueError:
                conf = None
        detection_list.append(
            {
                "id": d.id,
                "crop": d.crop_name,
                "disease": d.disease_name,
                "confidence": conf,
                "low_confidence": (conf is not None and conf < 0.70),
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
        )

    return {
        "ok": True,
        "data": {
            "user": {
                "name": current_user.full_name,
                "email": current_user.email,
                "picture": current_user.profile_picture,
                "preferred_language": (profile.preferred_language if profile else language),
            },
            "location_needed": not has_location,
            "location": {
                "district": resolved_district or None,
                "state": resolved_state or None,
                "display_name": resolved_display or (", ".join(p for p in [resolved_district, resolved_state] if p) or None),
            },
            "weather": _format_weather_for_ui(weather_res, language=language),
            "mandi": _format_mandi_for_ui(mandi_res),
            "detections": detection_list,
        },
        "error": None,
    }


@router.get("/summary")
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = (
        db.query(FarmerProfile)
        .filter(FarmerProfile.user_id == current_user.id)
        .first()
    )

    total_detections = (
        db.query(Detection)
        .filter(Detection.user_id == current_user.id)
        .count()
    )

    total_conversations = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .count()
    )

    recent_detections = (
        db.query(Detection)
        .filter(Detection.user_id == current_user.id)
        .order_by(Detection.created_at.desc())
        .limit(5)
        .all()
    )

    recent_conversations = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.created_at.desc())
        .limit(5)
        .all()
    )

    farmer_profile = None
    if profile:
        farmer_profile = {
            "phone_number": profile.phone_number,
            "state": profile.state,
            "district": profile.district,
            "village": profile.village,
            "preferred_language": profile.preferred_language,
            "farm_size": profile.farm_size,
        }

    detection_data = [
        {
            "id": detection.id,
            "crop_name": detection.crop_name,
            "disease_name": detection.disease_name,
            "confidence": detection.confidence,
            "created_at": detection.created_at,
            "image_url": f"/detection/{detection.id}/image",
        }
        for detection in recent_detections
    ]

    conversation_data = [
        {
            "id": conversation.id,
            "question": conversation.question,
            "answer": conversation.answer,
            "language": conversation.language,
            "created_at": conversation.created_at,
        }
        for conversation in recent_conversations
    ]

    return {
        "ok": True,
        "data": {
            "user": {
                "id": current_user.id,
                "full_name": current_user.full_name,
                "email": current_user.email,
                "profile_picture": current_user.profile_picture,
            },
            "farmer_profile": farmer_profile,
            "statistics": {
                "total_detections": total_detections,
                "total_conversations": total_conversations,
            },
            "recent_detections": detection_data,
            "recent_conversations": conversation_data,
        },
        "error": None,
    }
