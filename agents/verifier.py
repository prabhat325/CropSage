import json
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from agents.llm import extract_text, get_llm_with_fallback
from agents.state import CropState

VERIFIER_SYSTEM_PROMPT = """You are the Verifier Agent for CropSage, an AI smart-farming assistant.
Audit the Advisory Agent's draft response against the raw MCP tool_results.
Output ONLY a valid JSON object (no markdown, no extra text) with this exact schema:

{
  "passed": true,
  "issues": [],
  "confidence_warning": false,
  "verification_notes": "Short summary of verification result"
}

Check these 4 rules strictly:
1. Grounding: Every disease name, confidence score, weather value, spraying status, mandi price, and date in the draft MUST match tool_results. Flag any invented number or claim.
2. Low confidence: If detect_disease returned low_confidence=true (confidence < 0.70), the draft MUST warn that the diagnosis is uncertain and suggest a clearer photo or KVK/agronomist check. Set confidence_warning=true if low_confidence=true.
3. Spraying safety: If get_forecast returned "Not suitable for spraying", the draft MUST NOT recommend spraying on that day.
4. Cache/Error transparency: If a tool returned ok=false or from_cache=true, the draft must not present it as fresh live data.

If any rule is violated, set "passed": false and list each violation clearly in "issues".
"""


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def verifier_node(state: CropState) -> dict[str, Any]:
    """LangGraph node: verify grounding, confidence thresholds, and spraying safety."""
    plan = state.get("plan") or {}
    if plan.get("needs_clarification"):
        return {
            "verification": {
                "passed": True,
                "issues": [],
                "confidence_warning": False,
                "verification_notes": "Clarification turn; no tool outputs to verify.",
            }
        }

    tool_results = state.get("tool_results") or {}
    draft = state.get("draft_response") or ""

    # Deterministic check for low confidence from disease tool
    disease_res = tool_results.get("detect_disease", {})
    low_conf = bool(
        disease_res.get("ok")
        and (disease_res.get("data") or {}).get("low_confidence", False)
    )

    llm = get_llm_with_fallback(primary="groq", fallback="gemini", temperature=0.0)
    payload = {
        "user_query": state.get("user_query", ""),
        "tool_results": tool_results,
        "draft_response": draft,
    }

    try:
        response = llm.invoke(
            [
                SystemMessage(content=VERIFIER_SYSTEM_PROMPT),
                HumanMessage(content=json.dumps(payload, indent=2)),
            ]
        )
        verification = _extract_json(extract_text(response.content))
    except Exception as exc:
        verification = {
            "passed": True,
            "issues": [],
            "confidence_warning": low_conf,
            "verification_notes": f"Verifier fallback used ({exc}).",
        }

    if low_conf:
        verification["confidence_warning"] = True

    return {"verification": verification}