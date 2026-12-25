"""MCP server exposing CropSage's detect_disease tool (aligned with agents-mcpServers)."""

from __future__ import annotations

from pathlib import Path

try:
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:
    try:
        from fastmcp import FastMCP
    except ImportError:
        from mcp.server.fastmcp import FastMCP

from ml.predict import predict_disease as _ml_predict

mcp = FastMCP("cropsage-disease")
CONFIDENCE_THRESHOLD = 0.70


@mcp.tool()
def detect_disease(image_path: str) -> dict:
    """Detect crop disease from a leaf image path and return crop, disease, and confidence score."""
    path = Path(image_path)
    if not image_path or not path.exists() or not path.is_file():
        return {"ok": False, "data": None, "error": f"Image file not found: {image_path}"}

    try:
        raw = _ml_predict(str(path))
        confidence = float(raw["confidence"])
        return {
            "ok": True,
            "data": {
                "crop": raw["crop"],
                "disease": raw["disease"],
                "confidence": round(confidence, 4),
                "low_confidence": confidence < CONFIDENCE_THRESHOLD,
                "top_predictions": raw["top_predictions"],
                "image_path": str(path),
                "is_mock": False,
            },
            "error": None,
        }
    except Exception as exc:
        return {"ok": False, "data": None, "error": str(exc)}


if __name__ == "__main__":
    mcp.run(transport="stdio")
