import sys
from pathlib import Path

# Ensure project root is on sys.path when running directly
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents.graph import run_cropsage
from agents.response import response_node
from agents.verifier import verifier_node


def _print_result(title: str, res: dict) -> None:
    print(f"\n{'=' * 60}\nTEST: {title}\n{'=' * 60}")
    print("OK:", res.get("ok"))
    print("INTENT:", res.get("intent"))
    print("VERIFIED:", res.get("verified"))
    print("CONFIDENCE WARNING:", res.get("confidence_warning"))
    print("TOOLS CALLED:", list((res.get("tool_results") or {}).keys()))
    print("RESPONSE:\n", res.get("final_response"))


def test_mandi_flow() -> None:
    res = run_cropsage(
        user_query="What is today's potato mandi price in Agra, Uttar Pradesh?",
        crop="Potato",
        location="Agra",
    )
    _print_result("1. Mandi Price Flow", res)
    assert res["ok"] is True
    assert "get_mandi_prices" in res["tool_results"]


def test_weather_flow() -> None:
    res = run_cropsage(
        user_query="Can I spray fungicide tomorrow in Prayagraj?",
        location="Prayagraj",
    )
    _print_result("2. Weather & Spraying Flow", res)
    assert res["ok"] is True
    assert "get_forecast" in res["tool_results"]


def test_clarification_flow() -> None:
    res = run_cropsage(
        user_query="What is the mandi price of tomato today?",
    )
    _print_result("3. Missing-Location Clarification Flow", res)
    assert res["ok"] is True
    assert res["tool_results"] == {}
    assert len(res["final_response"]) > 0


def test_multi_intent_flow() -> None:
    res = run_cropsage(
        user_query="My tomato leaves have dark spots. What is the disease and can I spray tomorrow in Prayagraj?",
        image_path="data/uploads/test_leaf.jpg",
        crop="Tomato",
        location="Prayagraj",
    )
    _print_result("4. Multi-Intent (Disease + Weather)", res)
    assert res["ok"] is True
    assert "detect_disease" in res["tool_results"]
    assert "get_forecast" in res["tool_results"]


def test_low_confidence_safety() -> None:
    mock_state = {
        "user_query": "What is wrong with my wheat leaf?",
        "plan": {"needs_clarification": False},
        "tool_results": {
            "detect_disease": {
                "ok": True,
                "data": {
                    "crop": "Wheat",
                    "disease": "Leaf Rust",
                    "confidence": 0.52,
                    "low_confidence": True,
                },
                "error": None,
            }
        },
        "draft_response": "Your wheat leaf has Leaf Rust (52% confidence). Apply fungicide immediately.",
    }
    ver_out = verifier_node(mock_state)
    mock_state.update(ver_out)
    resp_out = response_node(mock_state)

    print(f"\n{'=' * 60}\nTEST: 5. Low-Confidence Safety Check\n{'=' * 60}")
    print("VERIFICATION:", ver_out["verification"])
    print("FINAL RESPONSE:\n", resp_out["final_response"])

    assert ver_out["verification"]["confidence_warning"] is True
    assert len(resp_out["final_response"]) > 0


if __name__ == "__main__":
    test_mandi_flow()
    test_weather_flow()
    test_clarification_flow()
    test_multi_intent_flow()
    test_low_confidence_safety()
    print("\nALL 5 E2E FLOWS PASSED.")