from typing import Literal
from langgraph.graph import StateGraph, START, END
from agents.state import CropState


# --- Dummy Nodes (to be replaced with real agents & MCP calls) ---

def planner_node(state: CropState) -> dict:
    plan = []
    if state.get("image_path"):
        plan.append("detect_disease")
    plan.append("search_advisory")
    return {
        "crop": state.get("crop") or "tomato",
        "location": state.get("location") or "Prayagraj",
        "language": state.get("language") or "en",
        "plan": plan,
        "retries": 0,
    }


def tools_node(state: CropState) -> dict:
    # Placeholder for MCP tool execution
    results = {}
    for tool in state.get("plan", []):
        results[tool] = {"ok": True, "data": f"dummy_output_for_{tool}", "error": None}
    return {"results": results}


def advisory_node(state: CropState) -> dict:
    return {
        "draft": f"Draft advice for '{state['query']}' using tools: {list(state.get('results', {}).keys())}."
    }


def verifier_node(state: CropState) -> dict:
    # Passes on first try in skeleton mode
    return {"issues": []}


def response_node(state: CropState) -> dict:
    return {"answer": f"[{state.get('language', 'en')}] {state.get('draft', '')}"}


# --- Routing Functions ---

def route_after_planner(state: CropState) -> Literal["tools", "__end__"]:
    """If the planner asked a clarifying question (no tools planned), stop and reply."""
    if not state.get("plan"):
        return END
    return "tools"


def route_after_verifier(state: CropState) -> Literal["advisory", "response"]:
    """Retry advisory at most once if verifier finds issues."""
    issues = state.get("issues", [])
    retries = state.get("retries", 0)
    if issues and retries < 1:
        return "advisory"
    return "response"


# --- Build & Compile Graph ---

def build_graph():
    builder = StateGraph(CropState)

    builder.add_node("planner", planner_node)
    builder.add_node("tools", tools_node)
    builder.add_node("advisory", advisory_node)
    builder.add_node("verifier", verifier_node)
    builder.add_node("response", response_node)

    builder.add_edge(START, "planner")
    builder.add_conditional_edges("planner", route_after_planner, {"tools": "tools", END: END})
    builder.add_edge("tools", "advisory")
    builder.add_edge("advisory", "verifier")
    builder.add_conditional_edges(
        "verifier",
        route_after_verifier,
        {"advisory": "advisory", "response": "response"},
    )
    builder.add_edge("response", END)

    return builder.compile()


cropsage_graph = build_graph()


if __name__ == "__main__":
    sample_input: CropState = {
        "query": "My tomato leaves have brown spots. What should I do?",
        "image_path": "data/uploads/sample.jpg",
        "language": "en",
    }
    output = cropsage_graph.invoke(sample_input)
    print("Plan:", output.get("plan"))
    print("Results:", output.get("results"))
    print("Final Answer:", output.get("answer"))