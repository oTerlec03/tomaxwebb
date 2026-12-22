from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from . import config
from .trendyol_api import TrendyolAPI
from .n11_api import N11RestAPI
from .pazarama_api import PazaramaAPI
from .idefix_api import IdefixAPI
from .hepsiburada_api import HepsiburadaAPI
try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

mcp = FastMCP("seller-automation")


CDP_PORT = 9224
_PANEL_URLS = {
    "idefix": "https://satici.idefix.com/dashboard",
    "hepsiburada": "https://merchant.hepsiburada.com/v2/dashboard",
    "n11": "https://so.n11.com/selleroffice/",
}


def _load_accounts() -> dict[str, dict[str, str]]:

    try:
        from . import vault
        return vault.load_credentials().get("accounts", {})
    except Exception as _sh:
        _sessiz(_sh)
    plain = config.PLAIN_CREDS_FILE
    if plain.exists():
        return json.loads(plain.read_text(encoding="utf-8")).get("accounts", {})
    return {}


def _account(marketplace: str) -> dict[str, str]:
    acc = _load_accounts().get(marketplace, {})
    if not acc:
        raise ValueError(f"'{marketplace}' için kimlik yok (config/credentials).")
    return acc


_REST_CLIENTS: dict[str, Any] = {}


def _rest_client(marketplace: str):

    if marketplace in _REST_CLIENTS:
        return _REST_CLIENTS[marketplace]
    acc = _account(marketplace)
    if marketplace == "trendyol":
        c = TrendyolAPI(acc["seller_id"], acc["api_key"], acc["api_secret"])
    elif marketplace == "n11":
        c = N11RestAPI(acc["api_key"], acc["api_secret"])
    elif marketplace == "pazarama":
        c = PazaramaAPI(acc["api_key"], acc["api_secret"])
    else:
        raise ValueError(f"'{marketplace}' REST client'ı yok (panel/browser gerekir).")
    _REST_CLIENTS[marketplace] = c
    return c


_BROWSER = None
_PW = None
_PANEL_CLIENTS: dict[str, Any] = {}


def _get_browser():

    global _BROWSER, _PW
    if _BROWSER is None:
        from playwright.sync_api import sync_playwright
        _PW = sync_playwright().start()
        _BROWSER = _PW.chromium.connect_over_cdp(f"http://127.0.0.1:{CDP_PORT}")
    return _BROWSER


def _browser_page(marketplace: str):

    browser = _get_browser()
    ctx = browser.contexts[0]
    for p in ctx.pages:
        if marketplace in (p.url or ""):
            return p
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto(_PANEL_URLS[marketplace], wait_until="domcontentloaded", timeout=30000)
    return page


def _panel_client(marketplace: str):

    if marketplace in _PANEL_CLIENTS:
        return _PANEL_CLIENTS[marketplace]
    page = _browser_page(marketplace)
    if marketplace == "idefix":
        c = IdefixAPI(page)
    elif marketplace == "hepsiburada":
        c = HepsiburadaAPI(page)
    else:
        raise ValueError(f"'{marketplace}' panel client'ı yok.")
    _PANEL_CLIENTS[marketplace] = c
    return c


@mcp.tool()
def update_price_stock(marketplace: str, items: list[dict[str, Any]]) -> dict[str, Any]:

    if marketplace == "trendyol":
        return _rest_client("trendyol").update_price_stock(items)
    if marketplace == "n11":
        return _rest_client("n11").update_price_stock(items)
    if marketplace == "pazarama":

        price_items = [i for i in items if "stockCount" not in i]
        stock_items = [i for i in items if "stockCount" in i]
        out: dict[str, Any] = {}
        if price_items:
            out["price"] = _rest_client("pazarama").update_price(price_items)
        if stock_items:
            out["stock"] = _rest_client("pazarama").update_stock(stock_items)
        return out
    raise ValueError(f"'{marketplace}' için update_price_stock desteklenmiyor.")


@mcp.tool()
def edit_product(marketplace: str, items: list[dict[str, Any]]) -> dict[str, Any]:

    if marketplace == "trendyol":
        return _rest_client("trendyol").update_product(items)
    if marketplace == "n11":
        return _rest_client("n11").update_product(items)
    raise ValueError(f"'{marketplace}' için edit_product desteklenmiyor.")


@mcp.tool()
def get_orders(
    marketplace: str,
    status: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:

    from datetime import datetime

    def _dt(s: str | None):
        return datetime.fromisoformat(s) if s else None

    if marketplace == "trendyol":
        return _rest_client("trendyol").get_orders(
            start_date=_dt(start_date), end_date=_dt(end_date), status=status
        )
    if marketplace == "n11":
        return _rest_client("n11").get_shipment_packages(
            start_date=_dt(start_date), end_date=_dt(end_date), status=status
        )
    if marketplace == "pazarama":
        return _rest_client("pazarama").get_orders(
            start_date=start_date, end_date=end_date
        )
    if marketplace == "idefix":
        return _panel_client("idefix").get_shipments()
    if marketplace == "hepsiburada":
        return _panel_client("hepsiburada").get_orders_to_pack()
    raise ValueError(f"'{marketplace}' için get_orders desteklenmiyor.")


@mcp.tool()
def upload_invoice(marketplace: str, order_id: str, invoice_url: str) -> dict[str, Any]:

    if marketplace == "pazarama":
        return _rest_client("pazarama").update_invoice_link({
            "orderId": order_id, "invoiceLink": invoice_url,
        })
    raise ValueError(
        f"'{marketplace}' fatura yükleme: "
        "n11=DOM (PDF upload), hepsiburada=PUT /packages/.../invoice (entegratör bekliyor)."
    )


@mcp.tool()
def join_campaign(marketplace: str, campaign_id: str) -> dict[str, Any]:

    if marketplace == "n11":

        raise ValueError("n11 kampanya katılımı panel API'si (browser) gerektirir.")
    raise ValueError(f"'{marketplace}' için join_campaign desteklenmiyor.")


@mcp.tool()
def get_finance(
    marketplace: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:

    from datetime import datetime

    def _dt(s: str | None):
        return datetime.fromisoformat(s) if s else None

    if marketplace == "trendyol":
        return _rest_client("trendyol").get_settlements(
            start_date=_dt(start_date), end_date=_dt(end_date)
        )
    if marketplace == "n11":

        return _rest_client("n11").get_shipment_packages(
            start_date=_dt(start_date), end_date=_dt(end_date)
        )
    if marketplace == "pazarama":
        return _rest_client("pazarama").get_payment_agreement(
            start_date=start_date or "", end_date=end_date or ""
        )
    if marketplace == "idefix":
        return _panel_client("idefix").get_earning()
    if marketplace == "hepsiburada":
        return {
            "cargo_support": _panel_client("hepsiburada").get_cargo_support_summary(
                start_date or "", end_date or ""
            ),
            "statements": _panel_client("hepsiburada").get_statements_summary(),
            "upcoming_payments": _panel_client("hepsiburada").get_upcoming_payments(),
        }
    raise ValueError(f"'{marketplace}' için get_finance desteklenmiyor.")


@mcp.tool()
def list_marketplaces() -> dict[str, Any]:

    return {
        "trendyol": {"auth": "AppKey/AppSecret", "rest": True, "kampanya": "Excel (API yok)"},
        "n11": {"auth": "AppKey/AppSecret", "rest": True, "fatura": "DOM (API yok)"},
        "pazarama": {"auth": "OAuth2", "rest": True, "kampanya": "Panel"},
        "hepsiburada": {"auth": "Basic+ServisAnahtarı", "rest": "entegratör bekliyor"},
        "idefix": {"auth": "session", "rest": False, "panel_api": "mcapi.idefix.com"},
    }


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
