from fastmcp import FastMCP
from mcp_servers.weather.client import fetch_weather

mcp = FastMCP("cropsage-weather")


@mcp.tool()
def get_forecast(location: str, days: int = 3) -> dict:
    """Get weather forecast (rain, humidity, temperature, wind) and spraying advice for a location."""
    return fetch_weather(location=location, days=days)


if __name__ == "__main__":
    mcp.run(transport="stdio")