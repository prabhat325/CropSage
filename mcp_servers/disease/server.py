from pathlib import Path
from fastmcp import FastMCP

mcp = FastMCP("cropsage-disease")

CONFIDENCE_THRESHOLD = 0.70

# Try importing the real PyTorch predictor; fall back to stub if not ready yet
try:
    from ml.predict import predict_disease as _ml_predict
except ImportError:
    _ml_predict = None


def _run_detection(image_path: str) -> dict:
    path = Path(image_path)
    if not image_path or not path.exists() or not path.is_file():
        return {
            "ok": False,
            "data": None,
            "error": f"Image file not found: {image_path}",
        }

    try:
        if _ml_predict is not None:
            raw = _ml_predict(str(path))
            crop = raw.get("crop", "unknown")
            disease = raw.get("disease", "unknown")
            confidence = float(raw.get("confidence", 0.0))
            top_predictions = raw.get("top_predictions", [])
            is_mock = False
        else:
            # Stub response until ml/predict.py is plugged in
            crop = "tomato"
            disease = "early blight"
            confidence = 0.87
            top_predictions = [
                {"label": "Tomato___Early_blight", "confidence": 0.87},
                {"label": "Tomato___Late_blight", "confidence": 0.09},
                {"label": "Tomato___healthy", "confidence": 0.04},
            ]
            is_mock = True

        return {
            "ok": True,
            "data": {
                "crop": crop,
                "disease": disease,
                "confidence": round(confidence, 4),
                "low_confidence": confidence < CONFIDENCE_THRESHOLD,
                "top_predictions": top_predictions,
                "image_path": str(path),
                "is_mock": is_mock,
            },
            "error": None,
        }
    except Exception as exc:
        return {"ok": False, "data": None, "error": str(exc)}


@mcp.tool()
def detect_disease(image_path: str) -> dict:
    """Detect crop disease from a leaf image path and return crop, disease, and confidence score."""
    return _run_detection(image_path=image_path)


if __name__ == "__main__":
    mcp.run(transport="stdio")