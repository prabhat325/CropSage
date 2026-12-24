"""Top-level ML disease predictor matching the M3 Disease MCP server interface."""

from __future__ import annotations

from pathlib import Path
from mcp_servers.disease.predict import predict_disease as _predict_mcp


def predict_disease(image_path: str, top_k: int = 3) -> dict:
    """Predict crop disease and return {crop, disease, confidence, top_predictions}."""
    res = _predict_mcp(image_path=image_path, top_k=top_k)
    if not res["ok"]:
        raise RuntimeError(res["error"] or "Disease prediction failed.")

    preds = res["data"]["top_predictions"]
    top = preds[0]
    return {
        "crop": top["crop"],
        "disease": top["disease"],
        "confidence": top["confidence"],
        "top_predictions": preds,
    }


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) < 2:
        print("Usage: python ml/predict.py <image_path>")
        sys.exit(1)
    print(json.dumps(predict_disease(str(Path(sys.argv[1]))), indent=2))
