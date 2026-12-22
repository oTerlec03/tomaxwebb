from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class OrderItem:


    sku: str = ""
    product_name: str = ""
    barcode: str = ""
    quantity: int = 1
    price: float = 0.0
    discount: float = 0.0
    commission: float = 0.0
    commission_rate: float = 0.0
    cargo_cost: float = 0.0
    merchant_sku_id: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def net_price(self) -> float:

        return self.price - self.discount

    @property
    def line_total(self) -> float:
        return self.net_price * self.quantity


@dataclass
class Order:


    order_number: str = ""
    order_date: str = ""
    customer_name: str = ""
    customer_surname: str = ""
    status: str = ""
    total_price: float = 0.0
    gross_amount: float = 0.0
    cargo_provider: str = ""
    cargo_tracking: str = ""
    shipment_address: str = ""
    items: list[OrderItem] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def item_count(self) -> int:
        return sum(i.quantity for i in self.items)

    @property
    def total_commission(self) -> float:
        return sum(i.commission * i.quantity for i in self.items)

    @property
    def total_cargo(self) -> float:
        return sum(i.cargo_cost * i.quantity for i in self.items)
