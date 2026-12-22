from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .models import Order, OrderItem


@dataclass
class CostConfig:


    base_cost: float = 0.0
    commission_rate: float = 0.0
    cargo_cost: float | None = None
    fixed_cost: float = 0.0


@dataclass
class ProfitBreakdown:


    sku: str = ""
    product_name: str = ""
    quantity: int = 1
    unit_price: float = 0.0
    net_price: float = 0.0
    revenue: float = 0.0
    base_cost: float = 0.0
    commission: float = 0.0
    cargo_cost: float = 0.0
    fixed_cost: float = 0.0
    profit: float = 0.0
    margin: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "sku": self.sku,
            "product_name": self.product_name,
            "quantity": self.quantity,
            "unit_price": round(self.unit_price, 2),
            "net_price": round(self.net_price, 2),
            "revenue": round(self.revenue, 2),
            "base_cost": round(self.base_cost, 2),
            "commission": round(self.commission, 2),
            "cargo_cost": round(self.cargo_cost, 2),
            "fixed_cost": round(self.fixed_cost, 2),
            "profit": round(self.profit, 2),
            "margin": round(self.margin, 4),
        }


def resolve_cargo_cost(
    item: OrderItem,
    cfg: CostConfig,
    historical_cargo: dict[str, float] | None = None,
) -> float:

    if cfg.cargo_cost is not None:
        return cfg.cargo_cost
    if historical_cargo and item.sku in historical_cargo:
        return historical_cargo[item.sku]
    return 0.0


def compute_item_profit(
    item: OrderItem,
    cfg: CostConfig,
    historical_cargo: dict[str, float] | None = None,
) -> ProfitBreakdown:

    revenue = item.line_total

    if item.commission > 0:
        commission = item.commission * item.quantity
    else:
        commission = revenue * cfg.commission_rate

    if item.cargo_cost > 0:
        cargo = item.cargo_cost * item.quantity
    else:
        cargo = resolve_cargo_cost(item, cfg, historical_cargo) * item.quantity
    base = cfg.base_cost * item.quantity
    fixed = cfg.fixed_cost * item.quantity
    profit = revenue - base - commission - cargo - fixed
    margin = (profit / revenue) if revenue else 0.0

    return ProfitBreakdown(
        sku=item.sku,
        product_name=item.product_name,
        quantity=item.quantity,
        unit_price=item.price,
        net_price=item.net_price,
        revenue=revenue,
        base_cost=base,
        commission=commission,
        cargo_cost=cargo,
        fixed_cost=fixed,
        profit=profit,
        margin=margin,
    )


def compute_order_profit(
    order: Order,
    cost_map: dict[str, CostConfig],
    historical_cargo: dict[str, float] | None = None,
) -> list[ProfitBreakdown]:

    default = CostConfig()
    out: list[ProfitBreakdown] = []
    for item in order.items:
        cfg = cost_map.get(item.sku, default)
        out.append(compute_item_profit(item, cfg, historical_cargo))
    return out


def profit_curve(
    base_cost: float,
    commission_rate: float,
    cargo_cost: float,
    fixed_cost: float = 0.0,
    price_min: float = 0.0,
    price_max: float = 1000.0,
    steps: int = 50,
) -> list[dict[str, float]]:

    curve: list[dict[str, float]] = []
    step = (price_max - price_min) / max(steps - 1, 1)
    for i in range(steps):
        price = price_min + i * step
        revenue = price
        commission = revenue * commission_rate
        profit = revenue - base_cost - commission - cargo_cost - fixed_cost
        curve.append(
            {
                "price": round(price, 2),
                "profit": round(profit, 2),
                "margin": round(profit / revenue, 4) if revenue else 0.0,
            }
        )
    return curve
