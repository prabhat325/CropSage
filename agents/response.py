import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from agents.llm import extract_text, get_llm
from agents.state import CropState

RESPONSE_SYSTEM_PROMPT = """You are the Response Agent for CropSage, an AI smart-farming assistant for Indian farmers.
Produce the final, farmer-friendly response using the Advisory Agent's draft and the Verifier Agent's audit.

Rules:
1. If verification.passed is false, fix EVERY issue listed in verification.issues using ONLY the raw tool_results.
2. If verification.confidence_warning is true, include a clear caution that the disease confidence is low and advise uploading a clearer close-up photo or consulting a local Krishi Vigyan Kendra (KVK) / agronomist.
3. Keep the formatting clean, practical, and easy to read (short headings or bullet points, clear action steps).
4. Never mention internal system terms like "MCP", "Verifier Agent", "tool_results", or "JSON".
5. Respond in the same language as the user's query (default to simple English if unclear).
"""


def response_node(state: CropState) -> dict[str, Any]:
    """LangGraph node: polish and finalize the farmer-facing response."""
    plan = state.get("plan") or {}
    draft = state.get("draft_response") or ""

    # Pass clarification questions straight through without extra LLM calls
    if plan.get("needs_clarification"):
        return {"final_response": draft}

    verification = state.get("verification") or {}
    llm = get_llm("groq", temperature=0.3)

    payload = {
        "user_query": state.get("user_query", ""),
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
        if not verification.get("passed", False):
            final_text = (
                "Caution: This response could not be fully verified against "
                "the available agricultural references. Please consult your "
                "local KVK or agricultural expert before taking action.\n\n"
                + draft
            )
        else:
            final_text = draft

    return {"final_response": final_text}