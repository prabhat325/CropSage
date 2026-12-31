
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, ConfigDict


# Google authentication request
class GoogleLoginRequest(BaseModel):
    credential: str


# Manual signup request
class SignupRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


# Manual login request
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


# User information returned by the backend
class UserResponse(BaseModel):
    id: int
    email: EmailStr
    full_name: str | None = None
    profile_picture: str | None = None

    class Config:
        from_attributes = True


# Common response for all login methods
class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


from pydantic import ConfigDict


class FarmerProfileUpdate(BaseModel):
    phone_number: str | None = None
    state: str | None = None
    district: str | None = None
    village: str | None = None
    preferred_language: str | None = None
    farm_size: str | None = None


class FarmerProfileResponse(BaseModel):
    id: int
    user_id: int
    phone_number: str | None = None
    state: str | None = None
    district: str | None = None
    village: str | None = None
    preferred_language: str | None = None
    farm_size: str | None = None

    model_config = ConfigDict(from_attributes=True)

# Chat request
# Chat request
class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    language: str = Field(default="hi", max_length=10)
    detection_id: int | None = Field(default=None, gt=0)

# Chat response
class ChatResponse(BaseModel):
    id: int
    question: str
    answer: str | None = None
    language: str
    status: str
    message: str


# Conversation history item
class ConversationHistoryItem(BaseModel):
    id: int
    question: str
    answer: str | None = None
    language: str
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)