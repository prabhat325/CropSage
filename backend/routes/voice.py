
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from backend.database.db import get_db
from backend.database.models import User, VoiceNote
from backend.utils.dependencies import get_current_user
from backend.services.audio_service import (
    save_uploaded_audio,
    AUDIO_DIR
)

router = APIRouter(
    prefix="/voice",
    tags=["Voice"]
)

@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_voice_note(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    saved_audio = None

    try:
        saved_audio = await save_uploaded_audio(file)

        voice_note = VoiceNote(
            user_id=current_user.id,
            filename=saved_audio["filename"],
            file_path=saved_audio["file_path"],
            audio_format=saved_audio["audio_format"],
            content_type=saved_audio["content_type"],
            file_size=saved_audio["file_size"]
        )

        db.add(voice_note)
        db.commit()
        db.refresh(voice_note)

        return {
            "ok": True,
            "data": {
                "id": voice_note.id,
                "filename": voice_note.filename,
                "audio_format": voice_note.audio_format,
                "file_size": voice_note.file_size,
                "created_at": voice_note.created_at,
                "status": "saved"
            },
            "error": None
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except SQLAlchemyError:
        db.rollback()

        if saved_audio:
            Path(saved_audio["file_path"]).unlink(missing_ok=True)

        raise HTTPException(
            status_code=500,
            detail="Could not save voice note."
        )

    finally:
        await file.close()

@router.get("/history")
def get_voice_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    voice_notes = (
        db.query(VoiceNote)
        .filter(VoiceNote.user_id == current_user.id)
        .order_by(VoiceNote.created_at.desc())
        .all()
    )

    return {
        "ok": True,
        "data": [
            {
                "id": note.id,
                "filename": note.filename,
                "audio_format": note.audio_format,
                "file_size": note.file_size,
                "created_at": note.created_at,
                "audio_url": f"/voice/{note.id}/audio"
            }
            for note in voice_notes
        ],
        "error": None
    }

@router.get("/{voice_id}/audio")
def get_voice_audio(
    voice_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    voice_note = (
        db.query(VoiceNote)
        .filter(
            VoiceNote.id == voice_id,
            VoiceNote.user_id == current_user.id
        )
        .first()
    )

    if voice_note is None:
        raise HTTPException(
            status_code=404,
            detail="Voice note not found."
        )

    audio_path = Path(voice_note.file_path).resolve()
    audio_directory = AUDIO_DIR.resolve()

    if (
        audio_path.parent != audio_directory
        or not audio_path.is_file()
    ):
        raise HTTPException(
            status_code=404,
            detail="Audio file is unavailable."
        )

    return FileResponse(
        path=audio_path,
        media_type=voice_note.content_type,
        filename=voice_note.filename
    )