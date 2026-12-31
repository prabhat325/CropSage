
import json
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from agents.llm import get_llm, extract_text
from agents.state import CropState


PLANNER_SYSTEM_PROMPT = """You are the Planner Agent for CropSage, an AI smart-farming assistant for Indian farmers.

Analyze the user's request and output ONLY a valid JSON object (no markdown, no extra text) with this exact schema:

{
  "intent": "disease_diagnosis | weather_advisory | mandi_price | general_advisory | multi_intent",
  "crop": "string or null",
  "location": "string or null",
  "state": "string or null",
  "district": "string or null",
  "tools_to_call": [
    {"tool": "tool_name", "args": {}}
  ],
  "needs_clarification": false,
  "clarification_question": null
}

Available MCP tools and their exact argument schemas:

1. detect_disease: {"image_path": "<path>"}
   - Always include this FIRST if image_path is provided.

2. search_advisory: {"query": "<farming/treatment question>", "crop": "<crop or empty>"}
   - Include for disease treatment, pest control, fertilizer, or general crop guidance.

3. get_forecast: {"location": "<city or district>", "days": 3}
   - Include for weather, rain, or spraying suitability questions when location is known.

4. get_mandi_prices: {"crop": "<crop>", "state": "<Indian state>", "district": "<district or empty>"}
   - Include for market/mandi price questions when crop and state are known.

5. estimate_net_return: {"price": 0.0, "quantity": 0.0, "distance": 0.0, "rate": 0.0}
   - Include ONLY if the user provides price, quantity (quintals), distance (km), and transport rate (INR/km).

Rules:
- If image_path is present, always include detect_disease.
- You can also include get_forecast if the user asks about weather or spraying and location is given.
- If the user asks for mandi prices or weather without giving the required location/state, set needs_clarification to true and ask a short, clear question.
- Never invent tool names or missing numeric values.
"""


def _extract_json(text: str) -> dict[str, Any]:
    """Strip optional markdown code fences and parse JSON."""

    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    return json.loads(cleaned)


def _fallback_plan(state: CropState) -> dict[str, Any]:
    """Create a safe deterministic plan if LLM planning fails."""

    tools = []
    query = state.get("user_query") or ""
    query_lower = query.lower()

    if state.get("image_path"):
        tools.append({
            "tool": "detect_disease",
            "args": {"image_path": state["image_path"]},
        })

    weather_requested = any(
        word in query_lower
        for word in ["weather", "forecast", "rain", "raining", "spraying"]
    )

    if weather_requested and state.get("location"):
        tools.append({
            "tool": "get_forecast",
            "args": {
                "location": state["location"],
                "days": 3,
            },
        })

    if query:
        tools.append({
            "tool": "search_advisory",
            "args": {
                "query": query,
                "crop": state.get("crop") or "",
            },
        })

    return {
        "intent": (
            "disease_diagnosis"
            if state.get("image_path")
            else "general_advisory"
        ),
        "crop": state.get("crop"),
        "location": state.get("location"),
        "state": None,
        "district": None,
        "tools_to_call": tools,
        "needs_clarification": False,
        "clarification_question": None,
    }


def planner_node(state: CropState) -> dict[str, Any]:
    """Classify user intent and build the MCP tool execution plan."""

    llm = get_llm("groq", temperature=0.0)

    user_context = {
        "user_query": state.get("user_query", ""),
        "image_path": state.get("image_path"),
        "crop": state.get("crop"),
        "location": state.get("location"),
    }

    try:
        response = llm.invoke(
            [
                SystemMessage(content=PLANNER_SYSTEM_PROMPT),
                HumanMessage(content=json.dumps(user_context)),
            ]
        )

        plan = _extract_json(extract_text(response.content))

    except Exception:
        plan = _fallback_plan(state)

    return {
        "intent": plan.get("intent", "general_advisory"),
        "crop": plan.get("crop") or state.get("crop"),
        "location": plan.get("location") or state.get("location"),
        "plan": plan,
    }
