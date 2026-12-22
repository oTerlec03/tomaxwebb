from __future__ import annotations

from datetime import datetime
from typing import Any

from . import storage
from .costs import CostConfig, compute_order_profit
from .models import Order
from .report import build_report
from .trendyol_api import TrendyolAPI, parse_order


def run_pipeline(
    api: TrendyolAPI,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    cost_map: dict[str, CostConfig] | None = None,
    report_fmt: str = "text",
    save: bool = True,
) -> dict[str, Any]:

    cost_map = cost_map or {}
    raw_orders = api.get_all_orders(start_date=start_date, end_date=end_date)
    orders = [parse_order(r) for r in raw_orders]

    conn = storage.get_conn()
    historical = storage.historical_cargo_costs(conn)

    breakdowns = []
    for order in orders:
        breakdowns.extend(compute_order_profit(order, cost_map, historical))

    if save and orders:
        storage.save_orders(conn, orders)
    conn.close()

    report = build_report(orders, breakdowns, fmt=report_fmt)
    summary = {
        "order_count": len(orders),
        "total_revenue": round(sum(b.revenue for b in breakdowns), 2),
        "total_profit": round(sum(b.profit for b in breakdowns), 2),
    }
    return {
        "orders": orders,
        "breakdowns": breakdowns,
        "report": report,
        "summary": summary,
    }
