from __future__ import annotations

from typing import Any

from .costs import profit_curve


def campaign_profit_curve(
    base_cost: float,
    commission_rate: float,
    cargo_cost: float,
    fixed_cost: float = 0.0,
    price_min: float = 0.0,
    price_max: float = 1000.0,
    steps: int = 50,
) -> list[dict[str, float]]:

    return profit_curve(
        base_cost, commission_rate, cargo_cost, fixed_cost,
        price_min, price_max, steps,
    )


def list_campaigns(context: Any) -> list[dict[str, Any]]:


    return []


def join_campaign(context: Any, campaign_id: str, product_ids: list[str]) -> bool:


    return False
