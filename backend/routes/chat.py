
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from backend.database.db import get_db
from backend.database.models import Conversation, User
from backend.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationHistoryItem
)
from backend.utils.dependencies import get_current_user


router = APIRouter(
    prefix="/chat",
    tags=["Chat"]
)


@router.post(
    "",
    response_model=ChatResponse,
    status_code=status.HTTP_201_CREATED
)
def submit_question(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    question = request.question.strip()

    if not question:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Question cannot be empty."
        )

    conversation = Conversation(
        user_id=current_user.id,
        question=question,
        answer=None,
        language=request.language
    )

    try:
        db.add(conversation)
        db.commit()
        db.refresh(conversation)

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save your question."
        )

    return {
        "id": conversation.id,
        "question": conversation.question,
        "answer": None,
        "language": conversation.language,
        "status": "pending_integration",
        "message": (
            "Your question has been saved. "
            "The AI advisory service is not connected yet."
        )
    }


@router.get(
    "/history",
    response_model=list[ConversationHistoryItem]
)
def get_chat_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    conversations = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.created_at.desc())
        .all()
    )

    return conversations
