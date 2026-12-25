# CropSage — Agent & MCP Integration Contracts

Owner: Vaibhav (`agents/` & `mcp_servers/`)

---

## 1. Backend Handoff (FastAPI -> Agents)

Import and call a single function from `agents/graph.py`. Do not import LangGraph internals or call MCP servers directly.

### Function Signature
```python
from agents.graph import run_cropsage

result = run_cropsage(
    user_query: str,
    image_path: str | None = None,
    crop: str | None = None,
    location: str | None = None,
) -> dict