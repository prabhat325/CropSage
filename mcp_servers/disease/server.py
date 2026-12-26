"""MCP server exposing CropSage's detect_disease tool with LLM vision fallback (<70% confidence)."""

from __future__ import annotations

import base64
import json
import mimetypes
import os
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
MAX_FALLBACK_IMAGE_BYTES = 3 * 1024 * 1024  # ~4 MB after base64 encoding


def _extract_json(text: str) -> dict:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            raise
        parsed = json.loads(match.group(0))
    if not isinstance(parsed, dict):
        raise ValueError("Expected a JSON object from vision LLM.")
    return parsed


def _invoke_vision_llm(provider: str, prompt: str, mime_type: str, img_b64: str, ml_raw: dict) -> dict:
    from langchain_core.messages import HumanMessage
    from agents.llm import extract_text, get_llm

    if provider == "gemini":
        llm = get_llm(provider="gemini", temperature=0.1)
    elif provider == "groq":
        from langchain_groq import ChatGroq

        llm = ChatGroq(
            model=os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b"),
            api_key=os.getenv("GROQ_API_KEY"),
            temperature=0.1,
            reasoning_format="hidden",
            reasoning_effort="none",
        )
    else:
        raise ValueError(f"Unsupported vision provider: {provider}")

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

    raw_conf = parsed.get("confidence", ml_raw["confidence"])
    try:
        conf = float(str(raw_conf).replace("%", "").strip())
        if 1.0 < conf <= 100.0:
            conf /= 100.0
    except (TypeError, ValueError):
        conf = float(ml_raw["confidence"])
    conf = round(max(0.0, min(1.0, conf)), 4)

    return {
        "crop": str(parsed.get("crop") or ml_raw.get("crop") or "Unknown").strip(),
        "disease": str(parsed.get("disease") or ml_raw.get("disease") or "Uncertain").strip(),
        "confidence": conf,
        "reasoning": str(parsed.get("reasoning") or "").strip(),
        "note": str(parsed.get("note") or "").strip(),
        "provider": provider,
    }


def _analyze_with_llm(image_path: Path, ml_raw: dict) -> dict:
    """Try Gemini Vision first, then Groq Vision; raise if both fail."""
    file_size = image_path.stat().st_size
    if file_size > MAX_FALLBACK_IMAGE_BYTES:
        raise ValueError(
            f"Image too large for LLM fallback (>{MAX_FALLBACK_IMAGE_BYTES // (1024 * 1024)} MB): {file_size} bytes"
        )

    mime_type, _ = mimetypes.guess_type(image_path.name)
    if not mime_type or not mime_type.startswith("image/"):
        mime_type = "image/jpeg"

    img_b64 = base64.b64encode(image_path.read_bytes()).decode("utf-8")
    top_preds = ml_raw.get("top_predictions") or []

    prompt = (
        "You are an expert agricultural plant pathologist AND entomologist.\n"
        "Inspect the uploaded photo INDEPENDENTLY first. Do NOT blindly trust the local ML model's "
        "predictions below—it had LOW confidence (<70%) and only covers a fixed set of disease classes "
        "(it often confuses pest damage, tearing, or nutrient stress with fungal blights).\n"
        f"Weak ML hints (ignore if they contradict the image): {json.dumps(top_preds)}\n\n"
        "Check ALL of these possibilities based on what you actually see in the image:\n"
        "1. Insect/Pest damage: ragged or chewed holes, shredded leaf edges, sawdust-like frass/droppings "
        "(e.g., Fall Armyworm, caterpillar, stem borer, leaf miner, aphids, whiteflies, mites).\n"
        "2. Plant disease: distinct fungal/bacterial/viral spots, rings, rust pustules, powdery coating, "
        "mosaic patterns, or intact necrotic lesions.\n"
        "3. Nutrient deficiency / stress: uniform yellowing, interveinal chlorosis, burnt leaf tips, curling.\n"
        "4. Healthy leaf, or blurry/non-leaf image.\n\n"
        "Respond with ONLY a valid JSON object (no markdown, no extra text) using this exact schema:\n"
        "{\n"
        '  "crop": "string (e.g. Corn, Tomato, Potato, Wheat, Rice, Cotton, Unknown)",\n'
        '  "disease": "string (specific disease OR pest damage, e.g. Fall Armyworm damage, Early Blight, Healthy, or Uncertain)",\n'
        '  "confidence": 0.0,\n'
        '  "reasoning": "1-2 sentence explanation of the exact visual signs (holes, frass, lesions, spots, color) seen on the leaf",\n'
        '  "note": "Brief caution if image is blurry, non-leaf, or needs field/KVK confirmation"\n'
        "}\n"
        "Rules: Be honest about confidence (0.0 to 1.0). Never label chewed holes + frass as a fungal blight. "
        "If the photo is not a plant leaf or too blurry to diagnose, set crop='Unknown', disease='Uncertain', and confidence <= 0.40."
    )

    errors = []
    for provider in ("gemini", "groq"):
        try:
            return _invoke_vision_llm(provider, prompt, mime_type, img_b64, ml_raw)
        except Exception as exc:
            errors.append(f"{provider}: {exc}")

    raise RuntimeError(" | ".join(errors))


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
                        "llm_confidence": llm_conf,
                        "low_confidence": True,  # ML was <70%; keep safety caution active
                        "used_llm_fallback": True,
                        "source": f"{llm_out['provider']}_vision_fallback",
                        "llm_provider": llm_out["provider"],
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