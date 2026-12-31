
import json
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from agents.llm import get_llm, extract_text
from agents.state import CropState


VERIFIER_SYSTEM_PROMPT = """You are the Verifier Agent for CropSage.

Audit the draft response against the raw MCP tool results and original
agricultural reference passages.

Output ONLY valid JSON with this schema:

{
    "passed": true,
    "issues": [],
    "confidence_warning": false,
    "verification_notes": "Short summary"
}

Strict rules:

1. Every disease name, confidence score, weather value, spraying status,
   mandi price and date must match the tool results.

2. Agricultural recommendations must be supported by the original
   agricultural reference text, not merely by another LLM-generated
   advisory passage.

3. Do not treat general agricultural knowledge as evidence.

4. Weather suitability for spraying does not establish that a pesticide
   or fungicide application is necessary or safe.

5. Do not infer that irrigation is needed merely because the forecast
   is dry. Check whether the recommendation is supported by the source.

6. If detect_disease reports low_confidence=true, the draft must explain
   that the diagnosis is uncertain and recommend a clearer photo or
   consultation with a KVK/agronomist.

7. If get_forecast reports unsuitable spraying conditions, the draft
   must not recommend spraying on those days.

8. If a tool fails or returns cached data, the draft must not describe
   the result as fresh live data.

If a claim is unsupported, mark passed=false and list the claim.
"""


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    result = json.loads(cleaned)

    if not isinstance(result, dict):
        raise ValueError("Verifier did not return a JSON object.")

    return result


def _get_reference_text(tool_results: dict) -> str:
    """Collect original document passages, excluding generated summaries."""

    advisory = tool_results.get("search_advisory") or {}
    data = advisory.get("data") or {}

    references = data.get("references") or []

    texts = []

    for reference in references:
        if isinstance(reference, dict):
            text = reference.get("text", "")
            if text:
                texts.append(text)

    return "\n".join(texts).lower()


def _deterministic_checks(
    draft: str,
    tool_results: dict,
) -> list[str]:
    """Check known unsupported agricultural claims against original sources."""

    issues = []
    draft_lower = draft.lower()
    evidence = _get_reference_text(tool_results)

    # A dry weather forecast does not independently establish
    # that irrigation is safe or necessary.
    if re.search(
        r"safe for both spraying and irrigation|"
        r"ideal for both spraying and irrigation",
        draft_lower,
    ):
        issues.append(
            "The draft treats weather suitability as proof that "
            "irrigation is safe or appropriate."
        )

    # Weather spraying suitability is not a pesticide safety guarantee.
    if re.search(
        r"safe for (?:both )?(?:pesticide|fungicide) spraying|"
        r"conditions are safe for spraying",
        draft_lower,
    ):
        issues.append(
            "The draft overstates weather-based spraying suitability "
            "as a general pesticide/fungicide safety guarantee."
        )

    # Specific irrigation timing must be documented.
    if re.search(
        r"within the next\s+\d+\s+days|"
        r"within\s+\d+\s+days|"
        r"usually\s+\d+\s*[-–to]+\s*\d*\s*weeks after",
        draft_lower,
    ):
        if not re.search(
            r"within the next\s+\d+\s+days|"
            r"within\s+\d+\s+days|"
            r"\d+\s*[-–to]+\s*\d*\s*weeks after",
            evidence,
        ):
            issues.append(
                "The draft gives a specific irrigation time interval "
                "that is not present in the original references."
            )

    # Specific clock-time advice must be supported.
    if re.search(
        r"\b(?:at|between|from)\s+\d{1,2}\s*(?::\d{2})?\s*"
        r"(?:am|pm)\b",
        draft_lower,
    ):
        if not re.search(
            r"\b(?:at|between|from)\s+\d{1,2}\s*(?::\d{2})?\s*"
            r"(?:am|pm)\b",
            evidence,
        ):
            issues.append(
                "The draft gives specific clock-time advice "
                "not supported by the original references."
            )

    # Irrigation methods must be documented.
    if re.search(
        r"\bdrip irrigation\b|\bfurrow irrigation\b|"
        r"\buse drip or furrow\b",
        draft_lower,
    ):
        if not re.search(
            r"\bdrip irrigation\b|\bfurrow irrigation\b",
            evidence,
        ):
            issues.append(
                "The draft recommends a specific irrigation method "
                "not supported by the original references."
            )

    # Specific water-application instructions must be documented.
    if re.search(
        r"apply water slowly|water slowly and evenly|"
        r"without water.logging",
        draft_lower,
    ):
        if not re.search(
            r"apply water slowly|water slowly and evenly|"
            r"without water.logging",
            evidence,
        ):
            issues.append(
                "The draft gives specific water-application instructions "
                "not supported by the original references."
            )

    return issues


def verifier_node(state: CropState) -> dict[str, Any]:
    """Verify tool grounding, agricultural evidence and safety."""

    plan = state.get("plan") or {}

    if plan.get("needs_clarification"):
        return {
            "verification": {
                "passed": True,
                "issues": [],
                "confidence_warning": False,
                "verification_notes": (
                    "Clarification turn; no tool outputs to verify."
                ),
            }
        }

    tool_results = state.get("tool_results") or {}
    draft = state.get("draft_response") or ""

    disease_res = tool_results.get("detect_disease") or {}
    disease_data = disease_res.get("data") or {}

    low_conf = bool(
        disease_res.get("ok")
        and disease_data.get("low_confidence", False)
    )

    # Run deterministic checks first.
    deterministic_issues = _deterministic_checks(
        draft,
        tool_results,
    )

    payload = {
        "user_query": state.get("user_query", ""),
        "tool_results": tool_results,
        "draft_response": draft,
    }

    try:
        llm = get_llm("groq", temperature=0.0)

        response = llm.invoke(
            [
                SystemMessage(content=VERIFIER_SYSTEM_PROMPT),
                HumanMessage(
                    content=json.dumps(payload, indent=2, default=str)
                ),
            ]
        )

        verification = _extract_json(
            extract_text(response.content)
        )

        # Validate the returned structure.
        verification.setdefault("issues", [])

        if not isinstance(verification["issues"], list):
            raise ValueError("Verifier issues must be a list.")

        if not isinstance(verification.get("passed"), bool):
            raise ValueError("Verifier passed must be a boolean.")

        if not isinstance(
            verification.get("confidence_warning"),
            bool,
        ):
            verification["confidence_warning"] = False

    except Exception:
        verification = {
            "passed": False,
            "issues": [
                "LLM verification could not be completed."
            ],
            "confidence_warning": low_conf,
            "verification_notes": (
                "Verification failed; the draft could not be "
                "fully checked."
            ),
        }

    # Merge deterministic issues with LLM issues.
    all_issues = list(verification.get("issues", []))

    for issue in deterministic_issues:
        if issue not in all_issues:
            all_issues.append(issue)

    if low_conf:
        verification["confidence_warning"] = True

    verification["issues"] = all_issues

    # Fail closed whenever either verification layer finds an issue.
    verification["passed"] = (
        verification.get("passed", False)
        and not all_issues
    )

    if all_issues:
        verification["verification_notes"] = (
            "One or more grounding or safety checks failed."
        )

    return {"verification": verification}
