from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from agents.mcp_client import call_mcp_tool_sync
from backend.database.db import get_db
from backend.database.models import Conversation, Detection, FarmerProfile, User
from backend.utils.dependencies import get_current_user

router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"],
)


def _format_weather_for_ui(weather_res: dict) -> dict | None:
    if not weather_res or not weather_res.get("ok") or not weather_res.get("data"):
        return None
    w = weather_res["data"]
    forecast_items = []
    spray_advice = None
    for idx, f in enumerate(w.get("forecast") or []):
        if idx == 0:
            spray_advice = f.get("spraying_advice")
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
        if rain0 >= 50:
            irrigation_advice = "Rain is likely today. Consider delaying irrigation."
        else:
            irrigation_advice = "Low rain chance today. Irrigate as needed based on soil moisture."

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


@router.get("")
def get_dashboard(
    language: str = Query(default="en"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Dashboard endpoint matching frontend dashboard.js contract, powered by live MCP servers."""
    profile = (
        db.query(FarmerProfile)
        .filter(FarmerProfile.user_id == current_user.id)
        .first()
    )

    location = (profile.district if profile and profile.district else None) or "Prayagraj"
    state = (profile.state if profile and profile.state else None) or "Uttar Pradesh"
    district = (profile.district if profile and profile.district else "")

    with ThreadPoolExecutor(max_workers=2) as pool:
        wx_future = pool.submit(call_mcp_tool_sync, "get_forecast", {"location": location, "days": 3})
        mandi_future = pool.submit(
            call_mcp_tool_sync,
            "get_mandi_prices",
            {"crop": "Wheat", "state": state, "district": district},
        )
        weather_res = wx_future.result()
        mandi_res = mandi_future.result()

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
            "weather": _format_weather_for_ui(weather_res),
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
