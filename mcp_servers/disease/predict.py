"""Disease inference helper for CropSage (supports ONNX Runtime and PyTorch)."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import numpy as np
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DEFAULT_ONNX_MODEL = PROJECT_ROOT / "ml" / "models" / "best_model.onnx"
DEFAULT_ONNX_META = PROJECT_ROOT / "ml" / "models" / "model_meta.json"
DEFAULT_PT_CHECKPOINT = PROJECT_ROOT / "ml" / "models" / "best_model.pt"
ALLOWED_EXTENSIONS = {
    ".jpg", ".jpeg", ".jfif", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".avif",
}

_IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
_IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

_ONNX_CACHE: dict[str, tuple[object, list[str], int]] = {}
_PT_CACHE: dict[str, tuple[object, list[str], int, object]] = {}


_KNOWN_CROPS = (
    "Apple", "Banana", "Bean", "Bell_pepper", "Blueberry", "Cherry",
    "Citrus", "Corn", "Cotton", "Cucumber", "Grape", "Groundnut", "Guava",
    "Lemon", "Mango", "Orange", "Paddy", "Peach", "Pepper", "Potato",
    "Pumpkin", "Raspberry", "Rice", "Soyabean", "Soybean", "Squash",
    "Strawberry", "Sugarcane", "Tea", "Tomato", "Wheat",
)


def _parse_class_label(raw_label: str) -> tuple[str, str]:
    if "___" in raw_label:
        crop, disease = raw_label.split("___", 1)
        return crop.replace("_", " ").strip(), disease.replace("_", " ").strip()

    cleaned = raw_label.replace("_", " ").strip()
    lower = cleaned.lower()

    for prefix in ("healthy ", "diseased "):
        if lower.startswith(prefix):
            crop_part = cleaned[len(prefix):].strip()
            if crop_part:
                return crop_part.title(), prefix.strip()

    for crop in _KNOWN_CROPS:
        crop_clean = crop.replace("_", " ").lower()
        if lower.startswith(crop_clean + " "):
            remainder = cleaned[len(crop_clean):].strip()
            if remainder.lower().startswith("leaf "):
                remainder = remainder[5:].strip()
            if remainder.lower() == "leaf":
                remainder = "healthy"
            return crop.replace("_", " "), remainder or "healthy"

    return "Unknown", cleaned


def _to_chw_float(rgb: Image.Image) -> np.ndarray:
    arr = np.asarray(rgb, dtype=np.float32) / 255.0
    arr = (arr - _IMAGENET_MEAN) / _IMAGENET_STD
    return np.transpose(arr, (2, 0, 1))


def _center_crop_resize(rgb: Image.Image, target_size: int, scale: float) -> Image.Image:
    resize_size = int(target_size * scale)
    w, h = rgb.size
    if w < h:
        new_w, new_h = resize_size, int(h * resize_size / w)
    else:
        new_w, new_h = int(w * resize_size / h), resize_size
    resized = rgb.resize((new_w, new_h), Image.Resampling.BILINEAR)
    left = (new_w - target_size) // 2
    top = (new_h - target_size) // 2
    return resized.crop((left, top, left + target_size, top + target_size))


def _preprocess_numpy(img_file: Path, img_size: int, tta: bool = False) -> np.ndarray:
    """Return a (1, 3, H, W) array or a (4, 3, H, W) TTA batch (center + zoom + flips)."""
    with Image.open(img_file) as img:
        rgb = img.convert("RGB")
        base_crop = _center_crop_resize(rgb, img_size, scale=1.14)
        if not tta:
            return np.expand_dims(_to_chw_float(base_crop), axis=0)

        zoom_crop = _center_crop_resize(rgb, img_size, scale=1.35)
        views = [
            _to_chw_float(base_crop),
            _to_chw_float(base_crop.transpose(Image.Transpose.FLIP_LEFT_RIGHT)),
            _to_chw_float(zoom_crop),
            _to_chw_float(zoom_crop.transpose(Image.Transpose.FLIP_LEFT_RIGHT)),
        ]
        return np.stack(views, axis=0)


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=-1, keepdims=True)
    exp = np.exp(shifted)
    return exp / np.sum(exp, axis=-1, keepdims=True)


def _predict_onnx(img_file: Path, onnx_path: Path, meta_path: Path, tta: bool = True) -> tuple[np.ndarray, list[str]]:
    import onnxruntime as ort

    key = str(onnx_path.resolve())
    if key not in _ONNX_CACHE:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        _ONNX_CACHE[key] = (session, meta["class_names"], int(meta.get("img_size", 224)))

    session, class_names, img_size = _ONNX_CACHE[key]
    input_arr = _preprocess_numpy(img_file, img_size, tta=tta)
    input_name = session.get_inputs()[0].name
    logits = session.run(None, {input_name: input_arr})[0]
    probs = _softmax(logits).mean(axis=0)
    return probs, class_names


def _predict_pytorch(img_file: Path, checkpoint_path: Path) -> tuple[np.ndarray, list[str]]:
    import torch
    from ml.model_utils import get_transforms, load_checkpoint

    key = str(checkpoint_path.resolve())
    if key not in _PT_CACHE:
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model, class_names, img_size = load_checkpoint(checkpoint_path, device)
        _PT_CACHE[key] = (model, class_names, img_size, device)

    model, class_names, img_size, device = _PT_CACHE[key]
    transform = get_transforms(img_size=img_size, is_train=False)
    with Image.open(img_file) as img:
        tensor = transform(img.convert("RGB")).unsqueeze(0).to(device)

    with torch.no_grad():
        probs = torch.softmax(model(tensor), dim=1).squeeze(0).cpu().numpy()
    return probs, class_names


def predict_disease(
    image_path: str,
    top_k: int = 3,
    confidence_threshold: float = 0.70,
    tta: bool = True,
    checkpoint_path: Path = DEFAULT_PT_CHECKPOINT,
    onnx_path: Path = DEFAULT_ONNX_MODEL,
    meta_path: Path = DEFAULT_ONNX_META,
) -> dict:
    """Run disease classification on a leaf image and return the standard MCP response."""
    img_file = Path(image_path)
    if not img_file.is_file():
        return {"ok": False, "data": None, "error": f"Image file not found: {image_path}"}

    if img_file.suffix.lower() not in ALLOWED_EXTENSIONS:
        return {
            "ok": False,
            "data": None,
            "error": (
                f"Unsupported image format '{img_file.suffix}'. "
                "Use JPG, JPEG, PNG, WEBP, BMP, GIF, TIFF, or AVIF."
            ),
        }

    try:
        if onnx_path.is_file() and meta_path.is_file():
            probs, class_names = _predict_onnx(img_file, onnx_path, meta_path, tta=tta)
        elif checkpoint_path.is_file():
            probs, class_names = _predict_pytorch(img_file, checkpoint_path)
        else:
            return {
                "ok": False,
                "data": None,
                "error": (
                    f"No trained model found at {onnx_path} or {checkpoint_path}. "
                    "Train in Colab and place best_model.onnx + model_meta.json in ml/models/."
                ),
            }

        k = min(top_k, len(class_names))
        top_indices = np.argsort(probs)[::-1][:k]

        predictions = []
        for idx in top_indices:
            crop, disease = _parse_class_label(class_names[int(idx)])
            predictions.append({
                "label": class_names[int(idx)],
                "crop": crop,
                "disease": disease,
                "confidence": round(float(probs[int(idx)]), 4),
            })

        top_conf = predictions[0]["confidence"] if predictions else 0.0
        return {
            "ok": True,
            "data": {
                "top_predictions": predictions,
                "is_uncertain": top_conf < confidence_threshold,
                "confidence_threshold": confidence_threshold,
            },
            "error": None,
        }
    except Exception as exc:
        return {"ok": False, "data": None, "error": str(exc)}
