from typing import Any, Optional

from agents.advisory import advisory_node
from agents.planner import planner_node
from agents.response import response_node
from agents.state import CropState
from agents.verifier import verifier_node

try:
    from langgraph.graph import END, START, StateGraph
    _LANGGRAPH_AVAILABLE = True
except ImportError:
    END = START = StateGraph = None
    _LANGGRAPH_AVAILABLE = False


class _SequentialPipelineFallback:
    """Direct sequential runner used only if LangGraph cannot be imported (e.g. blocked DLL)."""

    def invoke(self, initial_state: CropState) -> CropState:
        state: CropState = dict(initial_state)
        for node in (planner_node, advisory_node, verifier_node, response_node):
            update = node(state)
            if update:
                state.update(update)
        return state


def build_graph():
    if not _LANGGRAPH_AVAILABLE:
        return _SequentialPipelineFallback()

    workflow = StateGraph(CropState)

    workflow.add_node("planner", planner_node)
    workflow.add_node("advisory", advisory_node)
    workflow.add_node("verifier", verifier_node)
    workflow.add_node("response", response_node)

    workflow.add_edge(START, "planner")
    workflow.add_edge("planner", "advisory")
    workflow.add_edge("advisory", "verifier")
    workflow.add_edge("verifier", "response")
    workflow.add_edge("response", END)

    return workflow.compile()


cropsage_graph = build_graph()


def run_cropsage(
    user_query: str,
    image_path: Optional[str] = None,
    crop: Optional[str] = None,
    location: Optional[str] = None,
    language: Optional[str] = None,
) -> dict[str, Any]:
    """Single entry point for the backend to run the full CropSage multi-agent workflow."""
    initial_state: CropState = {
        "user_query": user_query,
        "image_path": image_path,
        "crop": crop,
        "location": location,
        "language": language,
    }

    result = cropsage_graph.invoke(initial_state)
    verification = result.get("verification") or {}

    return {
        "ok": True,
        "intent": result.get("intent"),
        "crop": result.get("crop"),
        "location": result.get("location"),
        "verified": verification.get("passed", False),
        "confidence_warning": verification.get("confidence_warning", False),
        "final_response": result.get("final_response", ""),
        "tool_results": result.get("tool_results") or {},
    }
