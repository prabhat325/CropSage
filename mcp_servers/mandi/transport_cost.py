def calculate_net_return(
    price_per_quintal: float,
    quantity_quintals: float,
    distance_km: float,
    rate_per_km: float,
) -> dict:
    if price_per_quintal < 0 or quantity_quintals <= 0 or distance_km < 0 or rate_per_km < 0:
        return {"ok": False, "data": None, "error": "Invalid negative or zero input value."}

    gross_revenue = round(price_per_quintal * quantity_quintals, 2)
    transport_cost = round(distance_km * rate_per_km, 2)
    net_amount = round(gross_revenue - transport_cost, 2)

    return {
        "ok": True,
        "data": {
            "gross_revenue_inr": gross_revenue,
            "transport_cost_inr": transport_cost,
            "net_amount_inr": net_amount,
            "net_per_quintal_inr": round(net_amount / quantity_quintals, 2),
        },
        "error": None,
    }