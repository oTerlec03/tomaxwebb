from __future__ import annotations

import csv
import io
import json
from dataclasses import asdict
from typing import Any

from .costs import ProfitBreakdown
from .models import Order


def _order_rows(orders: list[Order]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for o in orders:
        rows.append(
            {
                "order_number": o.order_number,
                "order_date": o.order_date,
                "customer": f"{o.customer_name} {o.customer_surname}".strip(),
                "status": o.status,
                "total_price": round(o.total_price, 2),
                "gross_amount": round(o.gross_amount, 2),
                "item_count": o.item_count,
                "cargo_provider": o.cargo_provider,
                "cargo_tracking": o.cargo_tracking,
            }
        )
    return rows


def _profit_rows(breakdowns: list[ProfitBreakdown]) -> list[dict[str, Any]]:
    return [b.to_dict() for b in breakdowns]


def to_csv(orders: list[Order], breakdowns: list[ProfitBreakdown]) -> str:

    buf = io.StringIO()
    w = csv.writer(buf)

    w.writerow(["# SİPARİŞLER"])
    w.writerow(
        [
            "order_number", "order_date", "customer", "status",
            "total_price", "gross_amount", "item_count",
            "cargo_provider", "cargo_tracking",
        ]
    )
    for r in _order_rows(orders):
        w.writerow([r[k] for k in (
            "order_number", "order_date", "customer", "status",
            "total_price", "gross_amount", "item_count",
            "cargo_provider", "cargo_tracking",
        )])

    w.writerow([])
    w.writerow(["# KAR/ZARAR"])
    w.writerow(
        [
            "sku", "product_name", "quantity", "unit_price", "net_price",
            "revenue", "base_cost", "commission", "cargo_cost", "fixed_cost",
            "profit", "margin",
        ]
    )
    for b in breakdowns:
        w.writerow(
            [
                b.sku, b.product_name, b.quantity, b.unit_price, b.net_price,
                b.revenue, b.base_cost, b.commission, b.cargo_cost, b.fixed_cost,
                b.profit, b.margin,
            ]
        )
    return buf.getvalue()


def to_json(orders: list[Order], breakdowns: list[ProfitBreakdown]) -> str:
    payload = {
        "orders": _order_rows(orders),
        "profit": _profit_rows(breakdowns),
        "summary": {
            "order_count": len(orders),
            "total_revenue": round(sum(b.revenue for b in breakdowns), 2),
            "total_profit": round(sum(b.profit for b in breakdowns), 2),
        },
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def to_text(orders: list[Order], breakdowns: list[ProfitBreakdown]) -> str:
    lines: list[str] = []
    lines.append("=== SİPARİŞ RAPORU ===")
    lines.append(f"Sipariş sayısı: {len(orders)}")
    total_rev = sum(b.revenue for b in breakdowns)
    total_profit = sum(b.profit for b in breakdowns)
    lines.append(f"Toplam gelir: {total_rev:.2f} TL")
    lines.append(f"Toplam kar: {total_profit:.2f} TL")
    lines.append("")

    for o in orders:
        lines.append(
            f"[{o.order_number}] {o.order_date} | {o.customer_name} {o.customer_surname} "
            f"| {o.status} | {o.total_price:.2f} TL | {o.item_count} kalem"
        )
    lines.append("")
    lines.append("--- Kar/Zarar ---")
    for b in breakdowns:
        lines.append(
            f"{b.sku} | {b.product_name} | adet={b.quantity} | "
            f"gelir={b.revenue:.2f} | kar={b.profit:.2f} | marj=%{b.margin*100:.1f}"
        )
    return "\n".join(lines)


def build_report(
    orders: list[Order],
    breakdowns: list[ProfitBreakdown],
    fmt: str = "text",
) -> str:

    if fmt == "csv":
        return to_csv(orders, breakdowns)
    if fmt == "json":
        return to_json(orders, breakdowns)
    return to_text(orders, breakdowns)
