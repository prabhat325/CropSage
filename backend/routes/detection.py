import mimetypes
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from agents.graph import run_cropsage
from backend.database.db import get_db
from backend.database.models import Conversation, Detection, FarmerProfile, User
from backend.routes.chat import _build_sources
from backend.services.image_service import save_uploaded_image
from backend.utils.dependencies import get_current_user

router = APIRouter(
    prefix="/detection",
    tags=["Crop Disease Detection"],
)

# Top-level alias router for frontend POST /upload
upload_router = APIRouter(tags=["Upload"])


def _run_upload_and_detect(
    saved_image: dict,
    message: str,
    language: str,
    current_user: User,
    db: Session,
) -> dict:
    profile = (
        db.query(FarmerProfile)
        .filter(FarmerProfile.user_id == current_user.id)
        .first()
    )
    location = None
    if profile:
        parts = [p for p in [profile.district, profile.state] if p]
        if parts:
            location = ", ".join(parts)

    user_query = message.strip() or "Please diagnose this leaf photo and suggest treatment and prevention."

    try:
        agent_result = run_cropsage(
            user_query=user_query,
            image_path=saved_image["image_path"],
            location=location,
            language=language,
        )
        tool_results = agent_result.get("tool_results") or {}
        reply = agent_result.get("final_response") or ""
        sources = _build_sources(tool_results)
        det_res = tool_results.get("detect_disease") or {}
        det_data = det_res.get("data") if det_res.get("ok") else None
        det_error = None if det_res.get("ok") else det_res.get("error")
        status_label = "completed"
    except Exception as exc:
        tool_results = {}
        reply = f"Image uploaded, but disease analysis could not complete: {exc}"
        sources = []
        det_data = None
        det_error = str(exc)
        status_label = "error"

    detection = Detection(
        user_id=current_user.id,
        image_path=saved_image["image_path"],
        crop_name=det_data.get("crop") if det_data else None,
        disease_name=det_data.get("disease") if det_data else None,
        confidence=str(det_data.get("confidence")) if det_data and det_data.get("confidence") is not None else None,
    )

    conversation = Conversation(
        user_id=current_user.id,
        question=message.strip() or "[leaf photo]",
        answer=reply,
        language=language,
    )

    try:
        db.add(detection)
        db.add(conversation)
        db.commit()
        db.refresh(detection)
    except SQLAlchemyError:
        db.rollback()
        Path(saved_image["image_path"]).unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save detection record.",
        )

    return {
        "ok": True,
        "message": "Image analyzed and detection record saved.",
        "data": {
            "detection_id": detection.id,
            "filename": saved_image["filename"],
            "image_path": detection.image_path,
            "file_size": saved_image["file_size"],
            "image_format": saved_image["image_format"],
            "user_id": current_user.id,
            "status": status_label,
            "reply": reply,
            "detection": det_data,
            "disease_prediction": det_data,
            "detection_error": det_error,
            "sources": sources,
            "tool_results": tool_results,
        },
        "error": None,
    }


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_crop_image(
    image: UploadFile = File(...),
    message: str = Form(default=""),
    language: str = Form(default="en"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    saved_image = None
    try:
        saved_image = await save_uploaded_image(image)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        )
    finally:
        await image.close()

    import anyio
    return await anyio.to_thread.run_sync(
        _run_upload_and_detect, saved_image, message, language, current_user, db
    )


@upload_router.post("/upload", status_code=status.HTTP_200_OK)
async def upload_alias(
    file: UploadFile = File(...),
    message: str = Form(default=""),
    language: str = Form(default="en"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Frontend alias matching app.js multipart field name 'file'."""
    saved_image = None
    try:
        saved_image = await save_uploaded_image(file)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        )
    finally:
        await file.close()

    import anyio
    return await anyio.to_thread.run_sync(
        _run_upload_and_detect, saved_image, message, language, current_user, db
    )


@router.get("/history")
def get_detection_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    detections = (
        db.query(Detection)
        .filter(Detection.user_id == current_user.id)
        .order_by(Detection.created_at.desc())
        .all()
    )

    return {
        "ok": True,
        "message": "Detection history fetched successfully.",
        "data": [
            {
                "detection_id": detection.id,
                "crop_name": detection.crop_name,
                "disease_name": detection.disease_name,
                "confidence": detection.confidence,
                "image_path": detection.image_path,
                "created_at": detection.created_at,
            }
            for detection in detections
        ],
        "error": None,
    }


@router.get("/{detection_id}")
def get_detection_details(
    detection_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    detection = (
        db.query(Detection)
        .filter(
            Detection.id == detection_id,
            Detection.user_id == current_user.id,
        )
        .first()
    )

    if detection is None:
        raise HTTPException(status_code=404, detail="Detection not found.")

    return {
        "ok": True,
        "message": "Detection details fetched successfully.",
        "data": {
            "detection_id": detection.id,
            "crop_name": detection.crop_name,
            "disease_name": detection.disease_name,
            "confidence": detection.confidence,
            "image_path": detection.image_path,
            "created_at": detection.created_at,
        },
        "error": None,
    }


@router.get("/{detection_id}/image")
def get_detection_image(
    detection_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    detection = (
        db.query(Detection)
        .filter(
            Detection.id == detection_id,
            Detection.user_id == current_user.id,
        )
        .first()
    )

    if detection is None:
        raise HTTPException(status_code=404, detail="Detection not found.")

    image_path = Path(detection.image_path).resolve()
    upload_directory = (
        Path(__file__).resolve().parents[2] / "data" / "uploads"
    ).resolve()

    if not image_path.is_relative_to(upload_directory):
        raise HTTPException(status_code=400, detail="Invalid image location.")

    if not image_path.is_file():
        raise HTTPException(status_code=404, detail="Image file not found.")

    media_type, _ = mimetypes.guess_type(image_path.name)
    if media_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(status_code=400, detail="Unsupported image format.")

    return FileResponse(path=image_path, media_type=media_type)
