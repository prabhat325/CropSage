
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database.db import get_db
from backend.database.models import (
    User,
    FarmerProfile,
    Detection,
    Conversation
)
from backend.utils.dependencies import get_current_user

from mcp_servers.weather.client import fetch_weather
from mcp_servers.mandi.client import fetch_mandi_prices

router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"]
)


def get_date(value):
    if not value:
        return None
    return str(value)[:10]


@router.get("/summary")
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # 1. Farmer profile
    profile = (
        db.query(FarmerProfile)
        .filter(FarmerProfile.user_id == current_user.id)
        .first()
    )

    # 2. Statistics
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

    # 3. Recent detections
    recent_detections = (
        db.query(Detection)
        .filter(Detection.user_id == current_user.id)
        .order_by(Detection.created_at.desc())
        .limit(5)
        .all()
    )

    # 4. Recent conversations
    recent_conversations = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.created_at.desc())
        .limit(5)
        .all()
    )

    # 5. Farmer profile data
    farmer_profile = None

    if profile:
        farmer_profile = {
            "phone_number": profile.phone_number,
            "state": profile.state,
            "district": profile.district,
            "village": profile.village,
            "preferred_language": profile.preferred_language,
            "farm_size": profile.farm_size
        }

    # 6. Weather integration
    weather_data = None

    if profile and profile.state and profile.district:
        try:
            location = f"{profile.district}, {profile.state}"
            result = fetch_weather(location, days=3)

            if result.get("ok") and result.get("data"):
                raw = result["data"]

                forecast = [
                    {
                        "date": day.get("date"),
                        "temp_max": day.get("temp_max_c"),
                        "temp_min": day.get("temp_min_c"),
                        "rain_chance": day.get("rain_probability_pct"),
                        "wind_kmh": day.get("wind_max_kmh")
                    }
                    for day in raw.get("forecast", [])
                ]

                weather_data = {
                    "location": raw.get("location", location),
                    "as_of": get_date(raw.get("fetched_at")),
                    "cached": raw.get("from_cache", False),
                    "forecast": forecast,
                    "spray_advice": (
                        raw.get("forecast", [{}])[0].get("spraying_advice")
                        if raw.get("forecast")
                        else None
                    ),
                    "irrigation_advice": None
                }

        except Exception as exc:
            print("Dashboard weather error:", exc)

    # 7. Mandi integration
    mandi_data = None

    latest_crop = (
        recent_detections[0].crop_name
        if recent_detections
        else None
    )

    if profile and profile.state and latest_crop:
        try:
            result = fetch_mandi_prices(
                crop=latest_crop,
                state=profile.state,
                district=profile.district or "",
                limit=10
            )

            if result.get("ok") and result.get("data"):
                raw = result["data"]

                prices = [
                    {
                        "market": market.get("mandi"),
                        "price_per_quintal": market.get(
                            "modal_price_inr_per_quintal"
                        ),
                        "date": market.get("price_date")
                    }
                    for market in raw.get("markets", [])
                ]

                valid_prices = [
                    p for p in prices
                    if isinstance(p["price_per_quintal"], (int, float))
                ]

                best = max(
                    valid_prices,
                    key=lambda p: p["price_per_quintal"],
                    default=None
                )

                mandi_data = {
                    "commodity": raw.get("crop", latest_crop),
                    "as_of": get_date(raw.get("fetched_at")),
                    "cached": raw.get("from_cache", False),
                    "best_market": best["market"] if best else None,
                    "prices": prices
                }

        except Exception as exc:
            print("Dashboard mandi error:", exc)

    # 8. Detection response
    detection_data = [
        {
            "id": detection.id,
            "crop_name": detection.crop_name,
            "disease_name": detection.disease_name,
            "confidence": detection.confidence,
            "created_at": detection.created_at,
            "image_url": f"/detection/{detection.id}/image"
        }
        for detection in recent_detections
    ]

    # 9. Conversation response
    conversation_data = [
        {
            "id": conversation.id,
            "question": conversation.question,
            "answer": conversation.answer,
            "language": conversation.language,
            "created_at": conversation.created_at
        }
        for conversation in recent_conversations
    ]

    # 10. Final response
    return {
        "ok": True,
        "data": {
            "user": {
                "id": current_user.id,
                "full_name": current_user.full_name,
                "email": current_user.email,
                "profile_picture": current_user.profile_picture
            },
            "farmer_profile": farmer_profile,
            "statistics": {
                "total_detections": total_detections,
                "total_conversations": total_conversations
            },
            "weather": weather_data,
            "mandi": mandi_data,
            "recent_detections": detection_data,
            "recent_conversations": conversation_data
        },
        "error": None
    }
