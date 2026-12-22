from __future__ import annotations

import time
from typing import Any

import httpx

API_KEY = ""
BASE_URL = "https://koctas.mirakl.net/api"


class KoctasAPI:


    def __init__(self, api_key: str, timeout: float = 30.0):
        self.api_key = api_key
        self.timeout = timeout
        self._headers = {
            "Authorization": api_key,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def _get(self, path: str, params: dict | None = None) -> dict:
        r = httpx.get(f"{BASE_URL}{path}", headers=self._headers,
                      params=params, timeout=self.timeout)
        if r.status_code == 404:
            return {}
        r.raise_for_status()
        return r.json() if r.text else {}

    def _put(self, path: str, body: dict | None = None) -> dict:
        r = httpx.put(f"{BASE_URL}{path}", headers=self._headers,
                      json=body, timeout=self.timeout)
        r.raise_for_status()
        return r.json() if r.text else {}


    def get_orders(self, start_date: str = "", end_date: str = "",
                   limit: int = 50, offset: int = 0) -> dict:

        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if start_date:
            params["start_update_date"] = start_date
        if end_date:
            params["end_update_date"] = end_date
        return self._get("/orders", params)

    def get_order(self, order_id: str) -> dict:

        return self._get(f"/orders/{order_id}")


    def get_offers(self, limit: int = 50, offset: int = 0,
                   active: bool | None = None, sku: str | None = None) -> dict:

        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if active is not None:
            params["active"] = str(active).lower()
        if sku:
            params["sku"] = sku
        return self._get("/offers", params)

    def update_offer(self, offers: list[dict]) -> dict:

        return self._put("/offers", {"offers": offers})


    def get_shipments(self, limit: int = 50) -> dict:

        return self._get("/shipments", {"limit": limit})
