import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from agents.llm import extract_text, get_llm_with_fallback
from agents.state import CropState

RESPONSE_SYSTEM_PROMPT = """You are the Response Agent for CropSage, an AI smart-farming assistant for Indian farmers.
Produce the final, farmer-friendly response using the Advisory Agent's draft and the Verifier Agent's audit.

Rules:
1. If verification.passed is false, fix EVERY issue listed in verification.issues using ONLY the raw tool_results.
2. If verification.confidence_warning is true, include a clear caution that the disease confidence is low and advise uploading a clearer close-up photo or consulting a local Krishi Vigyan Kendra (KVK) / agronomist.
3. Formatting (STRICT plain text — no Markdown symbols):
   - NEVER use #, ##, ###, **, *, --, or --- anywhere in your answer.
   - Put each section heading on its own line in plain text ending with a colon (for example: "Symptoms & Cause:", "Prevention & Organic Steps:", "Recommended Treatment:", "Safety Precautions:").
   - Leave one blank line between sections.
   - Present every item as a clean bullet point starting with "• " (one clear point per line).
   - Keep sentences short, simple, and farmer-friendly.
4. Never mention internal system terms like "MCP", "Verifier Agent", "tool_results", or "JSON".
5. Respond in preferred_language if specified ("hi" = Hindi, "en" = English); otherwise match the language of the user's query (default to simple English if unclear).
"""


def response_node(state: CropState) -> dict[str, Any]:
    """LangGraph node: polish and finalize the farmer-facing response."""
    plan = state.get("plan") or {}
    draft = state.get("draft_response") or ""

    # Pass clarification questions straight through without extra LLM calls
    if plan.get("needs_clarification"):
        return {"final_response": draft}

    verification = state.get("verification") or {}
    llm = get_llm_with_fallback(primary="gemini", fallback="groq", temperature=0.3)

    payload = {
        "user_query": state.get("user_query", ""),
        "preferred_language": state.get("language") or "auto",
        "draft_response": draft,
        "verification": verification,
        "tool_results": state.get("tool_results") or {},
    }

    try:
        response = llm.invoke(
            [
                SystemMessage(content=RESPONSE_SYSTEM_PROMPT),
                HumanMessage(content=json.dumps(payload, indent=2)),
            ]
        )
        final_text = extract_text(response.content)
    except Exception:
        final_text = draft

    return {"final_response": final_text}