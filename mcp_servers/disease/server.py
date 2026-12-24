"""MCP server exposing CropSage's detect_disease tool."""

from __future__ import annotations

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:  # mcp < 2.0 fallback
    from mcp.server.fastmcp import FastMCP as MCPServer

from mcp_servers.disease.predict import predict_disease

mcp = MCPServer("cropsage-disease")


@mcp.tool()
def detect_disease(image_path: str) -> dict:
    """Detect crop disease from a leaf image and return top 3 predictions with confidence."""
    return predict_disease(image_path=image_path, top_k=3, confidence_threshold=0.70)


if __name__ == "__main__":
    mcp.run()
