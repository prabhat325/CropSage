
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from agents.graph import run_cropsage

from backend.database.db import get_db
from backend.database.models import Conversation, User, Detection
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

    # Run the agent after validating the question.
        # Retrieve the uploaded image if a detection ID was provided.
    image_path = None
    crop = None

    if request.detection_id is not None:
        detection = (
            db.query(Detection)
            .filter(
                Detection.id == request.detection_id,
                Detection.user_id == current_user.id
            )
            .first()
        )

        if detection is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Detection not found."
            )

        if not detection.image_path:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No image is available for this detection."
            )

        image_path = detection.image_path
        crop = detection.crop_name

    # Run the agent with the question and optional image.
    try:
        result = run_cropsage(
            user_query=question,
            image_path=image_path,
            crop=crop
        )
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The advisory service is temporarily unavailable."
        )

    answer = (result.get("final_response") or "").strip()

    if not answer:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The advisory service returned an empty response."
        )

    tool_results = result.get("tool_results") or {}
    failed_tools = [
        name
        for name, tool_result in tool_results.items()
        if isinstance(tool_result, dict)
        and tool_result.get("ok") is False
    ]

    # Save both the question and the generated answer.
    conversation = Conversation(
        user_id=current_user.id,
        question=question,
        answer=answer,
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
            detail="Could not save your conversation."
        )

    return {
        "id": conversation.id,
        "question": conversation.question,
        "answer": conversation.answer,
        "language": conversation.language,
        "status": "partial" if failed_tools else "completed",
        "message": (
            "Some advisory tools were unavailable."
            if failed_tools
            else "Your response has been generated."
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
