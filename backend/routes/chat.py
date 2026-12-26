from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from agents.graph import run_cropsage
from backend.database.db import get_db
from backend.database.models import Conversation, Detection, FarmerProfile, User
from backend.schemas import ChatRequest, ConversationHistoryItem
from backend.utils.dependencies import get_current_user

router = APIRouter(
    prefix="/chat",
    tags=["Chat"],
)

# Top-level alias router for frontend GET /history
history_router = APIRouter(tags=["History"])


def _build_sources(tool_results: dict) -> list[dict]:
    sources = []
    knowledge = tool_results.get("search_advisory") or {}
    if knowledge.get("ok") and knowledge.get("data"):
        for p in knowledge["data"].get("passages") or []:
            src = p.get("source")
            if src:
                sources.append({"title": src, "url": ""})
    weather = tool_results.get("get_forecast") or {}
    if weather.get("ok"):
        sources.append({"title": "Open-Meteo Weather Forecast", "url": "https://open-meteo.com"})
    mandi = tool_results.get("get_mandi_prices") or {}
    if mandi.get("ok") and mandi.get("data"):
        src = mandi["data"].get("source") or "AGMARKNET / data.gov.in"
        url = "https://data.gov.in" if "data.gov.in" in src else ""
        sources.append({"title": f"Mandi prices ({src})", "url": url})
    return sources


@router.post("", status_code=status.HTTP_200_OK)
def submit_question(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    question = request.question.strip()
    if not question:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Question cannot be empty.",
        )

    # Pull farmer's default location from profile if not passed explicitly
    profile = (
        db.query(FarmerProfile)
        .filter(FarmerProfile.user_id == current_user.id)
        .first()
    )
    location = request.location
    if not location and profile:
        parts = [p for p in [profile.district, profile.state] if p]
        if parts:
            location = ", ".join(parts)

    # Invoke the full LangGraph multi-agent workflow (Planner -> Advisory -> Verifier -> Response)
    agent_error = None
    try:
        agent_result = run_cropsage(
            user_query=question,
            image_path=None,
            crop=request.crop,
            location=location,
            language=request.language,
        )
        answer = agent_result.get("final_response") or ""
        tool_results = agent_result.get("tool_results") or {}
        intent = agent_result.get("intent")
        verified = bool(agent_result.get("verified", False))
        confidence_warning = bool(agent_result.get("confidence_warning", False))
        status_label = "completed"
    except Exception as exc:
        agent_error = str(exc)
        answer = "Sorry, I could not process your request right now. Please try again."
        tool_results = {}
        intent = None
        verified = False
        confidence_warning = False
        status_label = "error"

    conversation = Conversation(
        user_id=current_user.id,
        question=question,
        answer=answer,
        language=request.language,
    )

    try:
        db.add(conversation)
        db.commit()
        db.refresh(conversation)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save your conversation.",
        )

    sources = _build_sources(tool_results)
    detection_data = None
    det_res = tool_results.get("detect_disease") or {}
    if det_res.get("ok") and det_res.get("data"):
        detection_data = det_res["data"]

    return {
        "ok": agent_error is None,
        "data": {
            "id": conversation.id,
            "question": conversation.question,
            "answer": conversation.answer,
            "reply": conversation.answer,
            "language": conversation.language,
            "status": status_label,
            "message": "Advisory generated successfully." if agent_error is None else agent_error,
            "intent": intent,
            "verified": verified,
            "confidence_warning": confidence_warning,
            "detection": detection_data,
            "sources": sources,
            "tool_results": tool_results,
        },
        "error": agent_error,
    }


@router.delete("/history")
def clear_chat_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete all chat conversations belonging to the current user."""
    try:
        deleted = (
            db.query(Conversation)
            .filter(Conversation.user_id == current_user.id)
            .delete(synchronize_session=False)
        )
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not clear chat history.",
        )

    return {
        "ok": True,
        "data": {"deleted_count": deleted},
        "error": None,
    }


@router.delete("/{conversation_id}")
def delete_chat_message(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a single chat conversation belonging to the current user."""
    conversation = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
        .first()
    )
    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )

    try:
        db.delete(conversation)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not delete conversation.",
        )

    return {
        "ok": True,
        "data": {"deleted_id": conversation_id},
        "error": None,
    }


@router.get(
    "/history",
    response_model=list[ConversationHistoryItem],
)
def get_chat_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversations = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.created_at.desc())
        .all()
    )
    return conversations


@history_router.get("/history")
def get_combined_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Combined history endpoint matching frontend app.js contract."""
    detections = (
        db.query(Detection)
        .filter(Detection.user_id == current_user.id)
        .order_by(Detection.created_at.desc())
        .limit(50)
        .all()
    )
    conversations = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.created_at.desc())
        .limit(50)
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
                "image_url": f"/detection/{d.id}/image",
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
        )

    recommendations = [
        {
            "id": c.id,
            "query": c.question,
            "response": c.answer or "",
            "language": c.language,
            "sources": [],
            "detection_id": None,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in conversations
    ]

    return {
        "ok": True,
        "data": {
            "detections": detection_list,
            "recommendations": recommendations,
        },
        "error": None,
    }
