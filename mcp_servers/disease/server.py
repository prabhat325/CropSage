"""MCP server exposing CropSage's detect_disease tool with LLM vision fallback (<70% confidence)."""

from __future__ import annotations

import base64
import json
import mimetypes
import re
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


def _extract_json(text: str) -> dict:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def _analyze_with_llm(image_path: Path, ml_raw: dict) -> dict:
    """Pass low-confidence ML disease detection + leaf image to Gemini vision LLM."""
    from langchain_core.messages import HumanMessage
    from agents.llm import extract_text, get_llm

    mime_type, _ = mimetypes.guess_type(image_path.name)
    if not mime_type or not mime_type.startswith("image/"):
        mime_type = "image/jpeg"

    img_b64 = base64.b64encode(image_path.read_bytes()).decode("utf-8")
    top_preds = ml_raw.get("top_predictions") or []

    prompt = (
        "You are an expert agricultural plant pathologist. "
        "Our local ML leaf-disease classifier had LOW confidence (<70%) on this image.\n"
        f"ML top predictions: {json.dumps(top_preds)}\n\n"
        "Inspect the uploaded leaf image carefully and respond with ONLY a valid JSON object "
        "(no markdown, no extra text) using this exact schema:\n"
        "{\n"
        '  "crop": "string (e.g. Tomato, Potato, Wheat, Rice, Unknown)",\n'
        '  "disease": "string (e.g. Early Blight, Healthy, Leaf Spot, or Uncertain)",\n'
        '  "confidence": 0.0,\n'
        '  "reasoning": "1-2 sentence visual explanation of symptoms seen on the leaf",\n'
        '  "note": "Brief caution if image is blurry or non-leaf"\n'
        "}\n"
        "Rules: Be honest about confidence (0.0 to 1.0). If the photo is not a plant leaf "
        "or too blurry to diagnose, set crop='Unknown', disease='Uncertain', and confidence <= 0.40."
    )

    llm = get_llm(provider="gemini", temperature=0.1)
    msg = HumanMessage(
        content=[
            {"type": "text", "text": prompt},
            {
                "type": "image_url",
                "image_url": {"url": f"data:{mime_type};base64,{img_b64}"},
            },
        ]
    )
    response = llm.invoke([msg])
    parsed = _extract_json(extract_text(response.content))

    return {
        "crop": str(parsed.get("crop") or ml_raw.get("crop") or "Unknown").strip(),
        "disease": str(parsed.get("disease") or ml_raw.get("disease") or "Uncertain").strip(),
        "confidence": round(float(parsed.get("confidence", ml_raw["confidence"])), 4),
        "reasoning": str(parsed.get("reasoning") or "").strip(),
        "note": str(parsed.get("note") or "").strip(),
    }


@mcp.tool()
def detect_disease(image_path: str) -> dict:
    """Detect crop disease from a leaf image; falls back to LLM vision if ML confidence < 70%."""
    path = Path(image_path)
    if not image_path or not path.exists() or not path.is_file():
        return {"ok": False, "data": None, "error": f"Image file not found: {image_path}"}

    try:
        raw = _ml_predict(str(path))
        ml_confidence = float(raw["confidence"])
        ml_is_low = ml_confidence < CONFIDENCE_THRESHOLD

        data = {
            "crop": raw["crop"],
            "disease": raw["disease"],
            "confidence": round(ml_confidence, 4),
            "low_confidence": ml_is_low,
            "top_predictions": raw["top_predictions"],
            "image_path": str(path),
            "is_mock": False,
            "used_llm_fallback": False,
            "source": "ml_onnx",
        }

        if ml_is_low:
            ml_snapshot = {
                "crop": raw["crop"],
                "disease": raw["disease"],
                "confidence": round(ml_confidence, 4),
                "top_predictions": raw["top_predictions"],
            }
            try:
                llm_out = _analyze_with_llm(path, raw)
                llm_conf = float(llm_out["confidence"])
                data.update(
                    {
                        "crop": llm_out["crop"],
                        "disease": llm_out["disease"],
                        "confidence": llm_conf,
                        "low_confidence": llm_conf < CONFIDENCE_THRESHOLD,
                        "used_llm_fallback": True,
                        "source": "llm_vision_fallback",
                        "llm_reasoning": llm_out["reasoning"],
                        "llm_note": llm_out["note"],
                        "ml_prediction": ml_snapshot,
                    }
                )
            except Exception as llm_exc:
                data["ml_prediction"] = ml_snapshot
                data["llm_fallback_error"] = str(llm_exc)

        return {"ok": True, "data": data, "error": None}
    except Exception as exc:
        return {"ok": False, "data": None, "error": str(exc)}


if __name__ == "__main__":
    mcp.run(transport="stdio")
