from pathlib import Path
import secrets

from fastapi import UploadFile


# Maximum allowed image size: 5 MB
MAX_FILE_SIZE = 5 * 1024 * 1024

# Only these image formats are accepted
ALLOWED_FORMATS = {
    "jpeg": ".jpg",
    "png": ".png",
    "webp": ".webp"
}

# Project root/data/uploads
UPLOAD_DIR = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "uploads"
)


def detect_image_format(file_bytes: bytes) -> str | None:
    """Identify an image format using its file signature."""

    if file_bytes.startswith(b"\xff\xd8\xff"):
        return "jpeg"

    if file_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"

    if (
        file_bytes.startswith(b"RIFF")
        and file_bytes[8:12] == b"WEBP"
    ):
        return "webp"

    return None


async def save_uploaded_image(upload: UploadFile) -> dict:
    """Validate and save an uploaded crop image."""

    file_bytes = await upload.read(MAX_FILE_SIZE + 1)

    # Check file size
    if len(file_bytes) > MAX_FILE_SIZE:
        raise ValueError("Image size must not exceed 5 MB.")

    if not file_bytes:
        raise ValueError("Uploaded image is empty.")

    # Verify actual image format
    image_format = detect_image_format(file_bytes)

    if image_format is None:
        raise ValueError(
            "Invalid image. Only JPG, PNG and WEBP are supported."
        )

    # Create upload directory if it doesn't exist
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    # Generate a unique filename instead of trusting the original name
    filename = (
        secrets.token_hex(16)
        + ALLOWED_FORMATS[image_format]
    )

    file_path = UPLOAD_DIR / filename

    # Save image
    file_path.write_bytes(file_bytes)

    return {
        "filename": filename,
        "image_path": str(file_path),
        "file_size": len(file_bytes),
        "image_format": image_format
    }