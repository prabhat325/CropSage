import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PROJECT_ROOT = str(Path(__file__).resolve().parents[1])

TOOL_SERVER_MAP: dict[str, str] = {
    "detect_disease": "mcp_servers.disease.server",
    "search_advisory": "mcp_servers.knowledge.server",
    "get_forecast": "mcp_servers.weather.server",
    "get_mandi_prices": "mcp_servers.mandi.server",
    "estimate_net_return": "mcp_servers.mandi.server",
}


def _unwrap_exception(exc: BaseException) -> str:
    """Extract the real root-cause message from an ExceptionGroup."""
    if hasattr(exc, "exceptions") and exc.exceptions:
        return "; ".join(_unwrap_exception(e) for e in exc.exceptions)
    return f"{type(exc).__name__}: {exc}"


async def call_mcp_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Spawn the matching MCP server over stdio, invoke the tool, and return its JSON dict."""
    module_name = TOOL_SERVER_MAP.get(tool_name)
    if not module_name:
        return {"ok": False, "data": None, "error": f"Unknown MCP tool: {tool_name}"}

    env = os.environ.copy()
    env["PYTHONPATH"] = PROJECT_ROOT

    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-m", module_name],
        cwd=PROJECT_ROOT,
        env=env,
    )

    try:
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, arguments=arguments)

                if getattr(result, "is_error", getattr(result, "isError", False)):
                    return {
                        "ok": False,
                        "data": None,
                        "error": f"MCP tool '{tool_name}' returned an error.",
                    }

                if result.content and hasattr(result.content[0], "text"):
                    raw_text = result.content[0].text
                    try:
                        return json.loads(raw_text)
                    except json.JSONDecodeError:
                        return {"ok": True, "data": raw_text, "error": None}

                return {"ok": False, "data": None, "error": "Empty response from MCP server."}
    except BaseException as exc:
        return {"ok": False, "data": None, "error": _unwrap_exception(exc)}


def call_mcp_tool_sync(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Synchronous wrapper for calling MCP tools inside standard LangGraph nodes or routes."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(call_mcp_tool(tool_name, arguments))

    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, call_mcp_tool(tool_name, arguments)).result()