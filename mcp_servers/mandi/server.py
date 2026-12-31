from fastmcp import FastMCP
from mcp_servers.mandi.client import fetch_mandi_prices
from mcp_servers.mandi.transport_cost import calculate_net_return

mcp = FastMCP("cropsage-mandi")


@mcp.tool()
def get_mandi_prices(crop: str, state: str, district: str = "") -> dict:
    """Fetch modal mandi prices and price dates for a crop in a given state/district."""
    return fetch_mandi_prices(crop=crop, state=state, district=district)


@mcp.tool()
def estimate_net_return(
    price: float,
    quantity: float,
    distance: float,
    rate: float,
) -> dict:
    """Estimate net return (INR) after transport costs given price/quintal, quantity (quintals), distance (km), and rate (INR/km)."""
    return calculate_net_return(
        price_per_quintal=price,
        quantity_quintals=quantity,
        distance_km=distance,
        rate_per_km=rate,
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")