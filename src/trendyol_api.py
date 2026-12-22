from __future__ import annotations

import base64
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from .models import Order, OrderItem

BASE_URL = "https://api.trendyol.com/sapigw/suppliers"


def _epoch_ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def _iso(epoch_ms: int | None) -> str:
    if not epoch_ms:
        return ""
    return datetime.fromtimestamp(epoch_ms / 1000, tz=timezone.utc).astimezone().isoformat()


class TrendyolAPI:
    def __init__(self, seller_id: str, api_key: str, api_secret: str, timeout: float = 30.0):
        self.seller_id = str(seller_id)
        self.api_key = api_key
        self.api_secret = api_secret
        self.timeout = timeout
        token = base64.b64encode(f"{api_key}:{api_secret}".encode()).decode()
        self._headers = {
            "Authorization": f"Basic {token}",
            "User-Agent": f"{self.seller_id} - SelfIntegration",
            "Content-Type": "application/json",
        }

    def _url(self, path: str) -> str:
        return f"{BASE_URL}/{self.seller_id}/{path.lstrip('/')}"

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.get(self._url(path), headers=self._headers, params=params)
        resp.raise_for_status()
        return resp.json()

    def _post(self, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(self._url(path), headers=self._headers, json=body)
        resp.raise_for_status()
        return resp.json()

    def _put(self, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.put(self._url(path), headers=self._headers, json=body)
        resp.raise_for_status()
        return resp.json()


    def get_orders(
        self,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        page: int = 0,
        size: int = 200,
        status: str | None = None,
        order_number: str | None = None,
    ) -> dict[str, Any]:

        params: dict[str, Any] = {"page": page, "size": size}
        if start_date:
            params["startDate"] = _epoch_ms(start_date)
        if end_date:
            params["endDate"] = _epoch_ms(end_date)
        if status:
            params["status"] = status
        if order_number:
            params["orderNumber"] = order_number
        return self._get("orders", params)

    def get_all_orders(
        self,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        status: str | None = None,
        size: int = 200,
    ) -> list[dict[str, Any]]:

        all_orders: list[dict[str, Any]] = []
        page = 0
        while True:
            data = self.get_orders(start_date, end_date, page=page, size=size, status=status)
            content = data.get("content", [])
            all_orders.extend(content)
            total_pages = data.get("totalPages", 0)
            if page + 1 >= total_pages or not content:
                break
            page += 1
        return all_orders


    def get_shipment_packages(
        self,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        page: int = 0,
        size: int = 200,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"page": page, "size": size}
        if start_date:
            params["startDate"] = _epoch_ms(start_date)
        if end_date:
            params["endDate"] = _epoch_ms(end_date)
        return self._get("shipment-packages", params)


    def get_products(
        self,
        page: int = 0,
        size: int = 50,
        approved: bool | None = None,
        barcode: str | None = None,
        stock_code: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"page": page, "size": size}
        if approved is not None:
            params["approved"] = str(approved).lower()
        if barcode:
            params["barcode"] = barcode
        if stock_code:
            params["stockCode"] = stock_code
        return self._get("products", params)


    def update_price_stock(self, items: list[dict[str, Any]]) -> dict[str, Any]:

        return self._post("products/price-and-inventory", {"items": items})


    def update_product(self, items: list[dict[str, Any]]) -> dict[str, Any]:

        return self._put("v2/products", {"items": items})


    def get_settlements(
        self,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        page: int = 0,
        size: int = 200,
    ) -> dict[str, Any]:

        params: dict[str, Any] = {"page": page, "size": size}
        if start_date:
            params["startDate"] = _epoch_ms(start_date)
        if end_date:
            params["endDate"] = _epoch_ms(end_date)
        return self._get("settlements", params)

    def get_other_financials(
        self,
        transaction_type: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        page: int = 0,
        size: int = 200,
    ) -> dict[str, Any]:

        params: dict[str, Any] = {"page": page, "size": size}
        if transaction_type:
            params["transactionType"] = transaction_type
        if start_date:
            params["startDate"] = _epoch_ms(start_date)
        if end_date:
            params["endDate"] = _epoch_ms(end_date)
        return self._get("finance/other-financials", params)


def parse_order(raw: dict[str, Any]) -> Order:

    lines = raw.get("lines", [])
    items: list[OrderItem] = []
    for ln in lines:
        price = float(ln.get("price") or ln.get("amount") or 0.0)
        discount = float(ln.get("discount") or 0.0)

        commission_rate = float(ln.get("commission") or 0.0)
        commission_amount = (price - discount) * commission_rate / 100.0
        items.append(
            OrderItem(
                sku=ln.get("sku") or ln.get("merchantSku") or "",
                product_name=ln.get("productName") or "",
                barcode=ln.get("barcode") or "",
                quantity=int(ln.get("quantity") or 1),
                price=price,
                discount=discount,
                commission=commission_amount,
                commission_rate=commission_rate,
                cargo_cost=float(ln.get("cargoCost") or 0.0),
                merchant_sku_id=str(ln.get("merchantSkuId") or ""),
                raw=ln,
            )
        )

    addr = raw.get("shipmentAddress") or {}
    return Order(
        order_number=str(raw.get("orderNumber") or ""),
        order_date=_iso(raw.get("orderDate")),
        customer_name=raw.get("customerFirstName") or "",
        customer_surname=raw.get("customerLastName") or "",
        status=raw.get("status") or "",
        total_price=float(raw.get("grossAmount") or 0.0),
        gross_amount=float(raw.get("grossAmount") or 0.0),
        cargo_provider=raw.get("cargoProviderName") or "",
        cargo_tracking=raw.get("cargoTrackingNumber") or "",
        shipment_address=(
            f"{addr.get('fullAddress', '')} {addr.get('district', '')} "
            f"{addr.get('city', '')}".strip()
        ),
        items=items,
        raw=raw,
    )


def days_ago(n: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=n)
