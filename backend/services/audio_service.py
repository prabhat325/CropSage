
from pathlib import Path
import secrets

from fastapi import UploadFile


MAX_AUDIO_SIZE = 10 * 1024 * 1024  # 10 MB

AUDIO_DIR = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "audio"
)

SUPPORTED_FORMATS = {
    "webm": {
        "extension": ".webm",
        "content_type": "audio/webm"
    },
    "wav": {
        "extension": ".wav",
        "content_type": "audio/wav"
    },
    "mp3": {
        "extension": ".mp3",
        "content_type": "audio/mpeg"
    },
    "ogg": {
        "extension": ".ogg",
        "content_type": "audio/ogg"
    }
}


def detect_audio_format(file_bytes: bytes) -> str | None:

    # WebM / Matroska
    if file_bytes.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm"

    # WAV
    if (
        file_bytes.startswith(b"RIFF")
        and file_bytes[8:12] == b"WAVE"
    ):
        return "wav"

    # OGG
    if file_bytes.startswith(b"OggS"):
        return "ogg"

    # MP3 with ID3 metadata
    if file_bytes.startswith(b"ID3"):
        return "mp3"

    # MP3 without ID3 metadata
    if (
        len(file_bytes) >= 2
        and file_bytes[0] == 0xFF
        and (file_bytes[1] & 0xE0) == 0xE0
    ):
        return "mp3"

    return None


async def save_uploaded_audio(upload: UploadFile) -> dict:

    file_bytes = await upload.read(MAX_AUDIO_SIZE + 1)

    if not file_bytes:
        raise ValueError("Audio file is empty.")

    if len(file_bytes) > MAX_AUDIO_SIZE:
        raise ValueError("Audio file cannot exceed 10 MB.")

    audio_format = detect_audio_format(file_bytes)

    if audio_format is None:
        raise ValueError(
            "Unsupported or invalid audio format. "
            "Upload WEBM, WAV, MP3 or OGG."
        )

    AUDIO_DIR.mkdir(parents=True, exist_ok=True)

    format_info = SUPPORTED_FORMATS[audio_format]

    filename = (
        secrets.token_hex(16)
        + format_info["extension"]
    )

    file_path = AUDIO_DIR / filename

    file_path.write_bytes(file_bytes)

    return {
        "filename": filename,
        "file_path": str(file_path),
        "file_size": len(file_bytes),
        "audio_format": audio_format,
        "content_type": format_info["content_type"]
    }
