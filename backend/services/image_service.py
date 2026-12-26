import io
from pathlib import Path
import secrets

from fastapi import UploadFile
from PIL import Image, UnidentifiedImageError


# Maximum allowed image size: 10 MB
MAX_FILE_SIZE = 10 * 1024 * 1024

# Map Pillow format names to file extensions
ALLOWED_FORMATS = {
    "jpeg": ".jpg",
    "jpg": ".jpg",
    "png": ".png",
    "webp": ".webp",
    "bmp": ".bmp",
    "gif": ".gif",
    "tiff": ".tiff",
    "avif": ".avif",
}

# Project root/data/uploads
UPLOAD_DIR = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "uploads"
)


def detect_image_format(file_bytes: bytes) -> str | None:
    """Identify any valid image format using Pillow."""
    try:
        with Image.open(io.BytesIO(file_bytes)) as img:
            fmt = (img.format or "").lower()
            if fmt in ALLOWED_FORMATS:
                return fmt
            # Still accept any valid Pillow-readable image by saving it as JPEG
            return "jpeg" if fmt else None
    except (UnidentifiedImageError, OSError):
        return None


async def save_uploaded_image(upload: UploadFile) -> dict:
    """Validate and save an uploaded crop image (supports all common image formats)."""

    file_bytes = await upload.read(MAX_FILE_SIZE + 1)

    # Check file size
    if len(file_bytes) > MAX_FILE_SIZE:
        raise ValueError("Image size must not exceed 10 MB.")

    if not file_bytes:
        raise ValueError("Uploaded image is empty.")

    # Verify actual image format
    image_format = detect_image_format(file_bytes)

    if image_format is None:
        raise ValueError("Invalid image file. Please upload a valid image.")

    # Create upload directory if it doesn't exist
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    # Generate a unique filename instead of trusting the original name
    ext = ALLOWED_FORMATS.get(image_format, ".jpg")
    filename = secrets.token_hex(16) + ext
    file_path = UPLOAD_DIR / filename

    # If the format wasn't directly in ALLOWED_FORMATS, convert to RGB JPEG
    try:
        with Image.open(io.BytesIO(file_bytes)) as img:
            if (img.format or "").lower() in ALLOWED_FORMATS:
                file_path.write_bytes(file_bytes)
            else:
                img.convert("RGB").save(file_path, format="JPEG", quality=92)
    except (UnidentifiedImageError, OSError):
        raise ValueError("Could not read uploaded image file.")

    return {
        "filename": filename,
        "image_path": str(file_path),
        "file_size": file_path.stat().st_size,
        "image_format": image_format,
    }