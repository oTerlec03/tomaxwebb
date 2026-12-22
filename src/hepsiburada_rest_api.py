from __future__ import annotations

import base64
from typing import Any

import httpx


CATALOG_BASE = "https://mpop-sit.hepsiburada.com/product/api"
LISTING_BASE = "https://listing-external-sit.hepsiburada.com"
OMS_BASE = "https://oms-external-sit.hepsiburada.com"


class HepsiburadaRestAPI:


    def __init__(self, merchant_id: str, secret_key: str, user_agent: str, timeout: float = 30.0):
        self.merchant_id = merchant_id
        self.secret_key = secret_key
        self.user_agent = user_agent
        self.timeout = timeout
        token = base64.b64encode(f"{merchant_id}:{secret_key}".encode()).decode()
        self._headers = {
            "Authorization": f"Basic {token}",
            "User-Agent": user_agent,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def _req(self, method: str, url: str, body: dict | None = None, params: dict | None = None):
        with httpx.Client(timeout=self.timeout) as c:
            r = c.request(method, url, headers=self._headers, json=body, params=params)
        r.raise_for_status()
        try:
            return r.json()
        except Exception:
            return r.text


    def get_categories(self, leaf: bool = True, status: str = "ACTIVE", available: bool = True,
                       page: int = 0, size: int = 100) -> dict:

        return self._req("GET", f"{CATALOG_BASE}/categories/get-all-categories", params={
            "leaf": str(leaf).lower(), "status": status,
            "available": str(available).lower(), "page": page, "size": size,
        })

    def get_category_attributes(self, category_id: int) -> dict:

        return self._req("GET", f"{CATALOG_BASE}/categories/{category_id}/attributes")

    def get_attribute_values(self, category_id: int, attribute_id: int) -> dict:

        return self._req("GET", f"{CATALOG_BASE}/categories/{category_id}/attribute/{attribute_id}/values")

    def import_products(self, items: list[dict]) -> dict:

        return self._req("POST", f"{CATALOG_BASE}/products/import", body={"items": items})

    def get_product_status(self, tracking_id: str) -> dict:

        return self._req("GET", f"{CATALOG_BASE}/products/status/{tracking_id}")

    def approve_prematch(self, items: list[dict]) -> dict:

        return self._req("POST", f"{CATALOG_BASE}/products/approve-prematch", body={"items": items})

    def reject_prematch(self, items: list[dict]) -> dict:

        return self._req("POST", f"{CATALOG_BASE}/products/reject-prematch", body={"items": items})


    def get_listings(self, offset: int = 0, limit: int = 50) -> dict:

        return self._req("GET", f"{LISTING_BASE}/listings/merchantid/{self.merchant_id}",
                         params={"offset": offset, "limit": limit})

    def update_price(self, items: list[dict]) -> dict:

        return self._req("POST", f"{LISTING_BASE}/listings/merchantid/{self.merchant_id}/price-uploads",
                         body={"items": items})

    def update_stock(self, items: list[dict]) -> dict:

        return self._req("POST", f"{LISTING_BASE}/listings/merchantid/{self.merchant_id}/inventory-uploads",
                         body={"items": items})

    def get_commissions(self, sku_list: list[str]) -> dict:

        return self._req("GET", f"{LISTING_BASE}/commissions/merchantid/{self.merchant_id}",
                         params={"skuList": ",".join(sku_list)})

    def activate_listing(self, sku: str) -> dict:

        return self._req("POST", f"{LISTING_BASE}/listings/merchantid/{self.merchant_id}/sku/{sku}/activate")

    def deactivate_listing(self, sku: str) -> dict:

        return self._req("POST", f"{LISTING_BASE}/listings/merchantid/{self.merchant_id}/sku/{sku}/deactivate")


    def get_orders(self, limit: int = 10, offset: int = 0) -> dict:

        return self._req("GET", f"{OMS_BASE}/orders/merchantid/{self.merchant_id}",
                         params={"limit": limit, "offset": offset})

    def get_packages(self, limit: int = 10, offset: int = 0) -> dict:

        return self._req("GET", f"{OMS_BASE}/packages/merchantid/{self.merchant_id}",
                         params={"limit": limit, "offset": offset})

    def get_missing_invoice(self, limit: int = 10, offset: int = 0) -> dict:

        return self._req("GET", f"{OMS_BASE}/packages/merchantid/{self.merchant_id}/missing-invoice",
                         params={"limit": limit, "offset": offset})

    def upload_invoice(self, package_number: str, invoice_url: str) -> dict:

        return self._req("PUT",
                         f"{OMS_BASE}/packages/merchantid/{self.merchant_id}/packagenumber/{package_number}/invoice",
                         body={"invoiceLink": invoice_url})
