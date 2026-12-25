
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.database.db import get_db
from backend.database.models import FarmerProfile, User
from backend.schemas import (
    FarmerProfileUpdate,
    FarmerProfileResponse
)
from backend.utils.dependencies import get_current_user


router = APIRouter(
    prefix="/profile",
    tags=["Farmer Profile"]
)


@router.get(
    "/me",
    response_model=FarmerProfileResponse
)
def get_my_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    profile = db.query(FarmerProfile).filter(
        FarmerProfile.user_id == current_user.id
    ).first()

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Farmer profile not found. Please create your profile."
        )

    return profile


@router.put(
    "/me",
    response_model=FarmerProfileResponse
)
def create_or_update_profile(
    request: FarmerProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    profile = db.query(FarmerProfile).filter(
        FarmerProfile.user_id == current_user.id
    ).first()

    if profile is None:
        profile = FarmerProfile(
            user_id=current_user.id
        )
        db.add(profile)

    update_data = request.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(profile, field, value)

    db.commit()
    db.refresh(profile)

    return profile
