
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.database.db import get_db
from backend.database.models import User
from backend.auth.google import verify_google_token
from backend.auth.session import create_access_token
from backend.auth.password import hash_password, verify_password

from backend.schemas import (
    GoogleLoginRequest,
    SignupRequest,
    LoginRequest,
    LoginResponse
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)


# --------------------------------------------------
# 1. MANUAL SIGNUP
# --------------------------------------------------

@router.post(
    "/signup",
    response_model=LoginResponse,
    status_code=status.HTTP_201_CREATED
)
def signup(
    request: SignupRequest,
    db: Session = Depends(get_db)
):
    # Check whether email is already registered
    existing_user = db.query(User).filter(
        User.email == request.email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists."
        )

    # Hash the password before storing it
    secured_password = hash_password(request.password)

    # Create new user
    new_user = User(
        full_name=request.full_name,
        email=request.email,
        hashed_password=secured_password,
        google_id=None
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    # Generate JWT token
    access_token = create_access_token(new_user.id)

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": new_user
    }


# --------------------------------------------------
# 2. MANUAL LOGIN
# --------------------------------------------------

@router.post("/login", response_model=LoginResponse)
def login(
    request: LoginRequest,
    db: Session = Depends(get_db)
):
    # Find user using email
    user = db.query(User).filter(
        User.email == request.email
    ).first()

    # Check whether account exists and has a password
    if not user or not user.hashed_password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password."
        )

    # Verify entered password
    if not verify_password(request.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password."
        )

    # Generate JWT token
    access_token = create_access_token(user.id)

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user
    }


# --------------------------------------------------
# 3. GOOGLE LOGIN / SIGNUP
# --------------------------------------------------

@router.post("/google", response_model=LoginResponse)
def google_login(
    request: GoogleLoginRequest,
    db: Session = Depends(get_db)
):
    # Verify Google ID token
    try:
        google_user = verify_google_token(request.credential)

    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Google token."
        )

    # First search using Google ID
    user = db.query(User).filter(
        User.google_id == google_user["google_id"]
    ).first()

    if not user:
        # Check whether the verified email already belongs
        # to an existing manual account
        user = db.query(User).filter(
            User.email == google_user["email"]
        ).first()

        if user:
            if user.google_id is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="This email is linked to another Google account."
                )

            # Link the verified Google identity to this account
            user.google_id = google_user["google_id"]

        else:
            # Create a new Google account
            user = User(
                google_id=google_user["google_id"],
                email=google_user["email"],
                full_name=google_user["full_name"],
                profile_picture=google_user["profile_picture"]
            )

            db.add(user)

    else:
        user.email = google_user["email"]
        user.full_name = google_user["full_name"]
        user.profile_picture = google_user["profile_picture"]

    db.commit()
    db.refresh(user)

    access_token = create_access_token(user.id)

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user
    }
