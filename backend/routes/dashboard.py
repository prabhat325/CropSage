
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

router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"]
)


@router.get("/summary")
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # 1. Get farmer profile
    profile = (
        db.query(FarmerProfile)
        .filter(FarmerProfile.user_id == current_user.id)
        .first()
    )

    # 2. Count this farmer's detections
    total_detections = (
        db.query(Detection)
        .filter(Detection.user_id == current_user.id)
        .count()
    )

    # 3. Count this farmer's conversations
    total_conversations = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .count()
    )

    # 4. Get the five most recent detections
    recent_detections = (
        db.query(Detection)
        .filter(Detection.user_id == current_user.id)
        .order_by(Detection.created_at.desc())
        .limit(5)
        .all()
    )

    # 5. Get the five most recent conversations
    recent_conversations = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.created_at.desc())
        .limit(5)
        .all()
    )

    # 6. Prepare profile information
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

    # 7. Prepare recent detection information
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

    # 8. Prepare recent conversation information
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

    # 9. Return dashboard data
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
            "recent_detections": detection_data,
            "recent_conversations": conversation_data
        },
        "error": None
    }
