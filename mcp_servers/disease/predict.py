"""Disease inference helper for CropSage."""

from __future__ import annotations

from pathlib import Path
import sys
from PIL import Image
import torch

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.model_utils import get_transforms, load_checkpoint, parse_class_label

DEFAULT_CHECKPOINT = PROJECT_ROOT / "ml" / "models" / "best_model.pt"
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png"}

_MODEL_CACHE: dict[str, tuple[torch.nn.Module, list[str], int, torch.device]] = {}


def _get_loaded_model(checkpoint_path: Path) -> tuple[torch.nn.Module, list[str], int, torch.device]:
    key = str(checkpoint_path.resolve())
    if key not in _MODEL_CACHE:
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model, class_names, img_size = load_checkpoint(checkpoint_path, device)
        _MODEL_CACHE[key] = (model, class_names, img_size, device)
    return _MODEL_CACHE[key]


def predict_disease(
    image_path: str,
    top_k: int = 3,
    confidence_threshold: float = 0.70,
    checkpoint_path: Path = DEFAULT_CHECKPOINT,
) -> dict:
    """Run disease classification on a leaf image and return the standard MCP response."""
    img_file = Path(image_path)
    if not img_file.is_file():
        return {"ok": False, "data": None, "error": f"Image file not found: {image_path}"}

    if img_file.suffix.lower() not in ALLOWED_EXTENSIONS:
        return {
            "ok": False,
            "data": None,
            "error": f"Unsupported image format '{img_file.suffix}'. Use JPG or PNG.",
        }

    if not checkpoint_path.is_file():
        return {
            "ok": False,
            "data": None,
            "error": f"Model checkpoint not found at {checkpoint_path}. Run ml/train.py first.",
        }

    try:
        model, class_names, img_size, device = _get_loaded_model(checkpoint_path)
        transform = get_transforms(img_size=img_size, is_train=False)
        with Image.open(img_file) as img:
            tensor = transform(img.convert("RGB")).unsqueeze(0).to(device)

        with torch.no_grad():
            probs = torch.softmax(model(tensor), dim=1).squeeze(0)

        k = min(top_k, len(class_names))
        top_probs, top_indices = torch.topk(probs, k=k)

        predictions = []
        for score, idx in zip(top_probs.cpu().tolist(), top_indices.cpu().tolist()):
            crop, disease = parse_class_label(class_names[idx])
            predictions.append({
                "label": class_names[idx],
                "crop": crop,
                "disease": disease,
                "confidence": round(score, 4),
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
