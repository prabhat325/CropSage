from typing import Any
from typing_extensions import TypedDict


class CropState(TypedDict, total=False):
    query: str
    image_path: str | None
    language: str
    crop: str | None
    location: str | None
    plan: list[str]
    results: dict[str, Any]
    draft: str
    issues: list[str]
    retries: int
    answer: str