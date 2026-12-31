import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from agents.llm import get_llm, extract_text
from agents.mcp_client import call_mcp_tool_sync
from agents.state import CropState

ADVISORY_SYSTEM_PROMPT = """You are the Advisory Agent for CropSage, an AI smart-farming assistant for Indian farmers.
Draft a clear, practical agricultural response based STRICTLY on the provided tool outputs.

Rules:
1. Grounding: Only state disease names, confidence scores, weather forecasts, spraying suitability, mandi prices, and dates that appear in the tool outputs. Never invent numbers or prices.
2. Low confidence: If disease detection has low_confidence=true (confidence < 0.70), clearly state that the diagnosis is uncertain and recommend a clearer photo or consulting a local Krishi Vigyan Kendra (KVK) / agronomist.
3. Spraying safety: If weather data is present, explicitly state whether conditions are suitable for spraying based on rain probability and wind speed.
4. Mandi prices: Always include the mandi name, modal price (INR/quintal), and price_date. Mention if the data came from cache (from_cache=true).
5. Tool failures: If any tool returned ok=false, briefly note that the live data was unavailable rather than guessing.
6. Tone: Practical, farmer-friendly, structured with short bullet points.
"""


def advisory_node(state: CropState) -> dict[str, Any]:
    """LangGraph node: execute planned MCP tools and draft a grounded advisory."""
    plan = state.get("plan") or {}

    # If the planner needs more info from the farmer, skip tool execution
    if plan.get("needs_clarification"):
        question = plan.get("clarification_question") or "Could you please share your crop name and location (district/state)?"
        return {
            "tool_results": {},
            "draft_response": question,
        }

    tools_to_call = plan.get("tools_to_call") or []
    tool_results: dict[str, Any] = {}
    detected_crop = state.get("crop")
    detected_disease = None

    for step in tools_to_call:
        tool_name = step.get("tool")
        args = dict(step.get("args") or {})

        # If detect_disease already ran, enrich search_advisory with the actual detected disease
                # Match the knowledge MCP server's argument names.
        if tool_name == "search_advisory":
            question = args.pop("query", None) or args.get("question")
            args["question"] = question or state.get("user_query") or ""

            if detected_crop:
                args["crop"] = detected_crop

            if detected_disease:
                args["disease"] = detected_disease

        result = call_mcp_tool_sync(tool_name, args)
        tool_results[tool_name] = result

        # Capture detected crop & disease for downstream tools and state
        if tool_name == "detect_disease" and result.get("ok") and result.get("data"):
            data = result["data"]
            detected_crop = data.get("crop") or detected_crop
            detected_disease = data.get("disease")

    # Build grounded draft using Gemini primary -> Groq fallback
    llm = get_llm("groq", temperature=0.2)
    context_payload = {
        "user_query": state.get("user_query", ""),
        "crop": detected_crop,
        "location": state.get("location"),
        "tool_results": tool_results,
    }

    try:
        response = llm.invoke(
            [
                SystemMessage(content=ADVISORY_SYSTEM_PROMPT),
                HumanMessage(content=json.dumps(context_payload, indent=2)),
            ]
        )
        draft = extract_text(response.content)
    except Exception as exc:
        draft = f"Unable to generate advisory draft right now ({exc}). Raw tool results were collected."

    return {
        "crop": detected_crop,
        "tool_results": tool_results,
        "draft_response": draft,
    }

def extract_text(content) -> str:
    """Normalize LangChain AIMessage.content (str or list of blocks) into plain text."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in content
        ]
        return "\n".join(p for p in parts if p).strip()
    return str(content).strip()