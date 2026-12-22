from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from urllib.parse import quote

import httpx
try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

REST_BASE = "https://api.n11.com"
PANEL_BASE = "https://so.n11.com"


def _epoch_ms(dt: datetime) -> int:

    return int(dt.timestamp() * 1000)


class N11RestAPI:


    def __init__(self, app_key: str, app_secret: str, timeout: float = 30.0):
        self.app_key = app_key
        self.app_secret = app_secret
        self.timeout = timeout
        self._headers = {
            "appkey": app_key,
            "appsecret": app_secret,
            "Content-Type": "application/json",
        }

    def _get(self, path: str, params: dict | None = None) -> dict:
        with httpx.Client(timeout=self.timeout) as c:
            r = c.get(f"{REST_BASE}{path}", headers=self._headers, params=params)
        r.raise_for_status()
        return r.json()

    def _post(self, path: str, body: dict | None = None) -> dict:
        with httpx.Client(timeout=self.timeout) as c:
            r = c.post(f"{REST_BASE}{path}", headers=self._headers, json=body)
        r.raise_for_status()
        return r.json()

    def _put(self, path: str, body: dict | None = None) -> dict:
        with httpx.Client(timeout=self.timeout) as c:
            r = c.put(f"{REST_BASE}{path}", headers=self._headers, json=body)
        r.raise_for_status()
        return r.json()


    def get_products(
        self,
        page: int = 0,
        size: int = 20,
        stock_code: str | None = None,
        sale_status: str | None = None,
        product_status: str | None = None,
    ) -> dict:

        params: dict[str, Any] = {"page": page, "size": size}
        if stock_code:
            params["stockCode"] = stock_code
        if sale_status:
            params["saleStatus"] = sale_status
        if product_status:
            params["productStatus"] = product_status
        return self._get("/ms/product-query", params)

    def update_price_stock(self, skus: list[dict], integrator: str = "Firma") -> dict:

        return self._post("/ms/product/tasks/price-stock-update", {
            "payload": {"integrator": integrator, "skus": skus}
        })

    def create_product(self, skus: list[dict], integrator: str = "Firma") -> dict:

        return self._post("/ms/product/tasks/product-create", {
            "payload": {"integrator": integrator, "skus": skus}
        })

    def update_product(self, skus: list[dict], integrator: str = "Firma") -> dict:

        return self._post("/ms/product/tasks/product-update", {
            "payload": {"integrator": integrator, "skus": skus}
        })

    def get_task_details(self, task_id: int, page: int = 0, size: int = 1000) -> dict:

        return self._post("/ms/product/task-details/page-query", {
            "taskId": task_id,
            "pageable": {"page": page, "size": size},
        })


    def get_categories(self) -> dict:
        return self._get("/cdn/categories")

    def get_category_attributes(self, category_id: int) -> dict:
        return self._get(f"/cdn/category/{category_id}/attribute")


    def get_shipment_packages(
        self,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        status: str | None = None,
        page: int = 0,
        size: int = 100,
        order_number: str | None = None,
    ) -> dict:

        params: dict[str, Any] = {"page": page, "size": size}
        if start_date:
            params["startDate"] = _epoch_ms(start_date)
        if end_date:
            params["endDate"] = _epoch_ms(end_date)
        if status:
            params["status"] = status
        if order_number:
            params["orderNumber"] = order_number
        return self._get("/rest/delivery/v1/shipmentPackages", params)

    def update_order(self, line_ids: list[int], status: str = "Picking") -> dict:

        return self._put("/rest/order/v1/update", {
            "lines": [{"lineId": i} for i in line_ids],
            "status": status,
        })


class N11PanelAPI:


    def __init__(self, page):
        self.page = page

    def _fetch(self, method: str, path: str, body: dict | None = None):

        body_js = f"opts.body = JSON.stringify({json.dumps(body)});" if body is not None else ""
        js = f"""
        (async () => {{
            const opts = {{method: '{method}', credentials: 'include',
                          headers: {{'Content-Type': 'application/json'}}}};
            {body_js}
            const r = await fetch('{path}', opts);
            const txt = await r.text();
            return {{status: r.status, body: txt}};
        }})()
        """
        result = self.page.evaluate(js)
        if result["status"] >= 400:
            raise RuntimeError(f"HTTP {result['status']}: {result['body'][:300]}")
        try:
            return json.loads(result["body"])
        except Exception:
            return result["body"]


    def get_product_list(
        self,
        tab: str = "on_sale",
        size: int = 10,
        stock_code: str | None = None,
        product_title: str | None = None,
    ) -> dict:

        body = {
            "productTitle": product_title,
            "stockCode": stock_code,
            "pimsId": None,
            "gtin": None,
            "modelCode": None,
            "categoryIds": None,
            "brandName": None,
            "tabParam": tab,
            "id": None,
            "productStatus": None,
            "productInApprovalReason": None,
            "after": None,
            "before": None,
            "jumpPage": None,
            "goLast": False,
            "n11Warehouse": None,
            "pageRequest": {"sortOrders": None, "pageSize": str(size)},
        }
        return self._fetch(
            "POST",
            f"/api/seller-product-query/api/v1/product/internal/search?tab={tab}",
            body,
        )

    def get_product_detail(self, product_id: int) -> dict:

        return self._fetch("GET", f"/api/seller-product-query/api/v1/product/{product_id}")


    def get_product_deals(
        self,
        start_date: str = "2026-01-01 00:00:00",
        finish_date: str = "2099-01-04 23:59:59",
        page: int = 0,
        page_size: int = 10,
    ) -> dict:

        qs = (
            f"startDate={quote(start_date, safe=':')}"
            f"&finishDate={quote(finish_date, safe=':')}"
            f"&searchCategoryIds=&page={page}&pageSize={page_size}"
        )
        return self._fetch("GET", f"/sellerofficeapi/rest/product-deals?{qs}")

    def apply_deal(self, deal_id: int) -> dict:

        return self._fetch("POST", f"/sellerofficeapi/rest/product-deals/{deal_id}/apply")

    def revoke_deal(self, deal_id: int) -> dict:

        return self._fetch("POST", f"/sellerofficeapi/rest/product-deals/{deal_id}/revoke")

    def get_bulk_deal_template(self, page: int = 0) -> dict:

        return self._fetch("GET", f"/sellerofficeapi/rest/bulk-product-deals/template?page={page}")


    def get_notifications(self, seller_id: int) -> dict:

        return self._fetch("GET", f"/api/notification-query/{seller_id}")


def cookies_from_playwright(context) -> dict[str, str]:

    return {c["name"]: c["value"] for c in context.cookies()}


class N11PanelDirect:


    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/152.0.0.0 Safari/537.36")

    def __init__(self, seller_id: int, cookie_jar: str, timeout: float = 20.0):
        self.seller_id = seller_id
        self._h = {
            "cookie": cookie_jar,
            "accept": "application/json",
            "user-agent": self.UA,
            "origin": "https://so.n11.com",
            "referer": "https://so.n11.com/selleroffice/app/main",
        }
        self.timeout = timeout

    @classmethod
    def from_cdp(cls, cdp_url: str = "http://127.0.0.1:9222") -> "N11PanelDirect":

        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(cdp_url, timeout=15000)
            ck = br.contexts[0].cookies(["https://so.n11.com"])
            br.close()
        jar = "; ".join(c["name"] + "=" + c["value"] for c in ck)
        sid = 0
        for c in ck:
            if c["name"] in ("sellerId", "seller_id"):
                try:
                    sid = int(c["value"])
                except ValueError:
                    pass
        nesne = cls(sid, jar)
        if not sid:
            try:
                info = nesne._get("/api/login")
                sid = int((((info or {}).get("additionalProperties") or {})
                           .get("sellerId")) or 0)
                nesne.seller_id = sid
            except Exception as _sh:
                _sessiz(_sh)
        return nesne

    def _get(self, path: str) -> dict:
        r = httpx.get(f"{PANEL_BASE}{path}", headers=self._h, timeout=self.timeout)
        r.raise_for_status()
        return r.json() if r.text else {}

    def _post(self, path: str, body: dict) -> dict:
        r = httpx.post(f"{PANEL_BASE}{path}",
                       headers={**self._h, "content-type": "application/json"},
                       json=body, timeout=self.timeout)
        r.raise_for_status()
        return r.json() if r.text else {}


    def dashboard_metrics(self) -> dict:

        d = self._get(f"/api/seller-dashboard-query/{self.seller_id}"
                      "?type=SELLER_PERFORMANCE_METRICS")
        return (d.get("SELLER_PERFORMANCE_METRICS") or d)

    def order_summary(self) -> dict:

        d = self._get(f"/api/seller-dashboard-query/{self.seller_id}"
                      "?type=ORDER_SUMMARY")
        return (d.get("ORDER_SUMMARY") or d)

    def products_summary(self) -> dict:

        d = self._get(f"/api/seller-dashboard-query/{self.seller_id}"
                      "?type=PRODUCTS_SUMMARY")
        return (d.get("PRODUCTS_SUMMARY") or d)

    def claim_summary(self) -> dict:

        d = self._get(f"/api/seller-dashboard-query/{self.seller_id}"
                      "?type=CLAIM_SUMMARY")
        return (d.get("CLAIM_SUMMARY") or d)

    def sales_chart(self, start_ms: int, end_ms: int, label: str = "Özel") -> dict:

        from datetime import datetime, timezone
        return self._post("/api/sales-chart/data", {
            "id": 1, "label": label,
            "startDate": start_ms, "endDate": end_ms,
            "sellerId": self.seller_id})

    def sales_chart_period(self, gun: int) -> dict:

        import time as _t
        from datetime import datetime, timezone
        simdi = _t.time() * 1000
        return self.sales_chart(int(simdi - gun * 86400_000), int(simdi),
                                f"Son {gun} Gün")

    def invoice_summary(self) -> dict:

        return self._get("/selleroffice/rest/order/invoice-summary")
