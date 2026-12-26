from typing import Any, Optional, TypedDict


class CropState(TypedDict, total=False):
    # Inputs
    user_query: str
    image_path: Optional[str]
    crop: Optional[str]
    location: Optional[str]
    language: Optional[str]

    # Planner output
    intent: Optional[str]
    plan: Optional[dict[str, Any]]

    # Advisory output
    tool_results: Optional[dict[str, Any]]
    draft_response: Optional[str]

    # Verifier output
    verification: Optional[dict[str, Any]]

    # Response output
    final_response: Optional[str]