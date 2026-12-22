from __future__ import annotations

import time
from typing import Any

import httpx

TOKEN_URL = "https://isortagimgiris.pazarama.com/connect/token"
API_BASE = "https://isortagimapi.pazarama.com"


class PazaramaAPI:


    def __init__(self, client_id: str, client_secret: str, timeout: float = 30.0):
        self.client_id = client_id
        self.client_secret = client_secret
        self.timeout = timeout
        self._token: str | None = None
        self._token_expiry: float = 0.0


    def get_token(self) -> str:

        if self._token and time.time() < self._token_expiry - 60:
            return self._token
        with httpx.Client(timeout=self.timeout) as c:
            r = c.post(TOKEN_URL, data={
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
            })
        r.raise_for_status()
        data = r.json()

        self._token = (data.get("access_token")
                       or (data.get("data") or {}).get("accessToken"))
        if not self._token:
            raise RuntimeError(f"Pazarama token alınamadı: {r.text[:200]}")
        self._token_expiry = time.time() + int(
            data.get("expires_in")
            or (data.get("data") or {}).get("expiresIn")
            or 3600)
        return self._token

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.get_token()}",
            "Content-Type": "application/json",
        }

    def _get(self, path: str, params: dict | None = None) -> dict:
        with httpx.Client(timeout=self.timeout) as c:
            r = c.get(f"{API_BASE}{path}", headers=self._headers(), params=params)
        r.raise_for_status()
        return r.json()

    def _post(self, path: str, body: dict | None = None) -> dict:
        with httpx.Client(timeout=self.timeout) as c:
            r = c.post(f"{API_BASE}{path}", headers=self._headers(), json=body)
        r.raise_for_status()
        return r.json()

    def _put(self, path: str, body: dict | None = None) -> dict:
        with httpx.Client(timeout=self.timeout) as c:
            r = c.put(f"{API_BASE}{path}", headers=self._headers(), json=body)
        r.raise_for_status()
        return r.json()


    def update_price(self, items: list[dict]) -> dict:

        return self._post("/product/updatePrice-v2", {"items": items})

    def update_stock(self, items: list[dict]) -> dict:

        return self._post("/product/updateStock-v2", {"items": items})


    def create_products(self, products: list[dict]) -> dict:

        return self._post("/product/create", {"products": products})

    def get_products(
        self,
        approved: bool = True,
        size: int = 100,
        start_date: str | None = None,
        end_date: str | None = None,
        cursor: str | None = None,
        code: str | None = None,
    ) -> dict:

        path = "/product/products/approved" if approved else "/product/products/unapproved"
        params: dict[str, Any] = {"Size": size}
        if start_date:
            params["StartDate"] = start_date
        if end_date:
            params["EndDate"] = end_date
        if cursor:
            params["Cursor"] = cursor
        if code:
            params["Code"] = code
        return self._get(path, params)


    def get_orders(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
        order_item_status: int | None = None,
        page: int | None = None,
        size: int | None = None,
    ) -> dict:

        body: dict[str, Any] = {}
        if start_date:
            body["startDate"] = start_date
        if end_date:
            body["endDate"] = end_date
        if order_item_status is not None:
            body["orderItemStatus"] = order_item_status
        if page is not None:
            body["page"] = page
        if size is not None:
            body["size"] = size
        return self._post("/order/getOrdersForApi", body)


    def get_question_status(self) -> dict:

        return self._get("/QuestionAnswer/getQuestionStatus")


    def get_payment_agreement(
        self,
        start_date: str,
        end_date: str,
        order_id: str | None = None,
    ) -> dict:

        body: dict[str, Any] = {
            "startDate": start_date,
            "endDate": end_date,
            "allowanceStartDate": None,
            "allowanceEndDate": None,
            "orderId": order_id,
        }
        return self._post("/order/paymentAgreement", body)


    def update_vat_rate(self, items: list[dict]) -> dict:

        return self._put("/product/vatRate/bulk", {"items": items})


    def update_order_status(self, body: dict) -> dict:

        return self._put("/order/updateOrderStatus", body)

    def cancel_order(self, body: dict) -> dict:

        return self._post("/order/api/cancel", body)


    def update_refund(self, body: dict) -> dict:

        return self._post("/order/updateRefund", body)


    def update_invoice_link(self, body: dict) -> dict:

        return self._post("/order/invoice-link", body)


    def answer_question(self, body: dict) -> dict:

        return self._put("/QuestionAnswer/sellerAnswer", body)


    def get_categories(self) -> dict:

        return self._get("/category/getCategoryTree")

    def get_brands(self, page: int = 1, size: int = 100, name: str | None = None) -> dict:

        params: dict[str, Any] = {"Page": page, "Size": size}
        if name:
            params["name"] = name
        return self._get("/brand/getBrands", params)

    def get_delivery(self) -> dict:

        return self._get("/sellerRegister/getSellerDelivery")
