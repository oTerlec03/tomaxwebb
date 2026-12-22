from __future__ import annotations
from os import getenv as _release_env

import json
from typing import Any

PANEL_BASE = "https://mcapi.idefix.com"
VENDOR_ID = _release_env("KOKPIT_IDEFIX_VENDOR_ID", '')


class IdefixAPI:


    def __init__(self, page, vendor_id: str = VENDOR_ID):
        self.page = page
        self.vendor_id = str(vendor_id)

    def get_token(self) -> str:

        js = """
        (() => {
            try {
                const raw = localStorage.getItem('persist:root');
                if (!raw) return '';
                const outer = JSON.parse(raw);
                const auth = JSON.parse(outer.auth || '{}');
                return auth.token || '';
            } catch (e) { return ''; }
        })()
        """
        return self.page.evaluate(js)

    def _fetch(self, method: str, path: str, body: dict | None = None, params: dict | None = None):

        qs = ""
        if params:
            qs = "?" + "&".join(f"{k}={v}" for k, v in params.items())
        token = self.get_token()
        body_js = f"opts.body = JSON.stringify({json.dumps(body)});" if body is not None else ""
        js = f"""
        (async () => {{
            const opts = {{method: '{method}',
                          headers: {{'Content-Type': 'application/json', 'token': '{token}'}}}};
            {body_js}
            const r = await fetch('{PANEL_BASE}{path}{qs}', opts);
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


    def get_inventory_list(
        self,
        tab: str = "tabAll",
        page: int = 1,
        limit: int = 10,
        sort: str = "newest",
    ) -> dict:

        return self._fetch(
            "GET",
            f"/pim/vendor/{self.vendor_id}/inventory/list",
            params={"tabName": tab, "page": page, "limit": limit, "sort": sort},
        )

    def get_inventory_count(self) -> dict:

        return self._fetch("GET", f"/pim/vendor/{self.vendor_id}/inventory/count/list")

    def get_product_pool(self, page: int = 1, limit: int = 10) -> dict:

        return self._fetch(
            "GET",
            f"/pim/{self.vendor_id}/product/pool/list",
            params={"page": page, "limit": limit},
        )

    def get_categories(self) -> dict:

        return self._fetch("GET", f"/pim/{self.vendor_id}/category/tree/list")

    def get_leaf_categories(self) -> dict:

        return self._fetch("GET", f"/pim/{self.vendor_id}/category/leaf/list")

    def get_cargo_companies(self) -> dict:

        return self._fetch("GET", f"/pim/cargo/{self.vendor_id}/cargo-company-list")

    def get_vendor_info(self) -> dict:

        return self._fetch("GET", f"/pim/vendor/{self.vendor_id}/show")


    def get_shipments(
        self,
        page: int = 1,
        limit: int = 10,
        sort: str = "newest",
        delayed_shipment: int = 0,
        invoice_entry_expected: int = 0,
        external_cargo_include: int = 0,
        start_date: str = "",
        end_date: str = "",
    ) -> dict:

        return self._fetch(
            "GET",
            f"/oms/shipment/{self.vendor_id}/list",
            params={
                "limit": limit, "sort": sort, "page": page,
                "delayedShipment": delayed_shipment,
                "invoiceEntryExpected": invoice_entry_expected,
                "externalCargoInclude": external_cargo_include,
                "startDate": start_date, "endDate": end_date,
            },
        )

    def get_shipment_count(self) -> dict:

        return self._fetch("GET", f"/oms/shipment/{self.vendor_id}/count/list")

    def get_order_item_states(self) -> dict:

        return self._fetch("GET", "/oms/order-item/states")

    def get_dashboard(self) -> dict:

        return self._fetch("GET", f"/oms/dashboard/{self.vendor_id}/v2")


    def get_earning(self) -> dict:

        return self._fetch("GET", f"/escrow/{self.vendor_id}/earning")

    def get_earning_reasons(self) -> dict:

        return self._fetch("GET", "/escrow/earning-reasons")


    def get_shared_offers_unseen(self) -> dict:

        return self._fetch("GET", f"/promo/{self.vendor_id}/vendor-shared-offers/unseen-counts")


    def get_unread_announcements(self) -> dict:

        return self._fetch("GET", f"/notification/mc/{self.vendor_id}/announcement/unread/count")
