import mimetypes

from fastapi.responses import FileResponse
from pathlib import Path
from ml.predict import predict_disease
from starlette.concurrency import run_in_threadpool

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from backend.database.db import get_db
from backend.database.models import User, Detection
from backend.services.image_service import save_uploaded_image
from backend.utils.dependencies import get_current_user


router = APIRouter(
    prefix="/detection",
    tags=["Crop Disease Detection"]
)


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_crop_image(
    image: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    saved_image = None

    try:
        # 1. Validate and save the uploaded image
        saved_image = await save_uploaded_image(image)

        # 2. Run the trained ML model
        prediction = await run_in_threadpool(
            predict_disease,
            saved_image["image_path"]
        )

        confidence = float(prediction["confidence"])
        is_uncertain = confidence < 0.70

        # 3. Save the prediction in the database
        detection = Detection(
            user_id=current_user.id,
            image_path=saved_image["image_path"],
            crop_name=prediction["crop"],
            disease_name=prediction["disease"],
            confidence=str(confidence)
        )

        db.add(detection)
        db.commit()
        db.refresh(detection)

        # 4. Return the prediction to the frontend
        return {
            "ok": True,
            "message": "Image uploaded and prediction completed.",
            "data": {
                "detection_id": detection.id,
                "filename": saved_image["filename"],
                "image_path": detection.image_path,
                "file_size": saved_image["file_size"],
                "image_format": saved_image["image_format"],
                "user_id": current_user.id,
                "status": "completed",
                "disease_prediction": {
                    "crop": prediction["crop"],
                    "disease": prediction["disease"],
                    "confidence": confidence,
                    "is_uncertain": is_uncertain,
                    "top_predictions": prediction["top_predictions"]
                }
            },
            "error": None
        }

    except ValueError as error:
        db.rollback()

        if saved_image:
            Path(saved_image["image_path"]).unlink(
                missing_ok=True
            )

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error)
        )

    except SQLAlchemyError:
        db.rollback()

        if saved_image:
            Path(saved_image["image_path"]).unlink(
                missing_ok=True
            )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save detection record."
        )

    except Exception:
        db.rollback()

        if saved_image:
            Path(saved_image["image_path"]).unlink(
                missing_ok=True
            )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Disease prediction failed. Please try again."
        )

    finally:
        await image.close()

@router.get("/history")
def get_detection_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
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
                "created_at": detection.created_at
            }
            for detection in detections
        ],
        "error": None
    }


@router.get("/{detection_id}")
def get_detection_details(
    detection_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    detection = (
        db.query(Detection)
        .filter(
            Detection.id == detection_id,
            Detection.user_id == current_user.id
        )
        .first()
    )

    if detection is None:
        raise HTTPException(
            status_code=404,
            detail="Detection not found."
        )

    return {
        "ok": True,
        "message": "Detection details fetched successfully.",
        "data": {
            "detection_id": detection.id,
            "crop_name": detection.crop_name,
            "disease_name": detection.disease_name,
            "confidence": detection.confidence,
            "image_path": detection.image_path,
            "created_at": detection.created_at
        },
        "error": None
    }


@router.get("/{detection_id}/image")
def get_detection_image(
    detection_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    detection = (
        db.query(Detection)
        .filter(
            Detection.id == detection_id,
            Detection.user_id == current_user.id
        )
        .first()
    )

    if detection is None:
        raise HTTPException(
            status_code=404,
            detail="Detection not found."
        )

    image_path = Path(detection.image_path).resolve()

    upload_directory = (
        Path(__file__).resolve().parents[2] / "data" / "uploads"
    ).resolve()

    if not image_path.is_relative_to(upload_directory):
        raise HTTPException(
            status_code=400,
            detail="Invalid image location."
        )

    if not image_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Image file not found."
        )

    media_type, _ = mimetypes.guess_type(image_path.name)

    if media_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(
            status_code=400,
            detail="Unsupported image format."
        )

    return FileResponse(
        path=image_path,
        media_type=media_type
    )
