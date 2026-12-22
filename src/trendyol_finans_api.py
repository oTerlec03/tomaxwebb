from __future__ import annotations
import httpx
from pathlib import Path

BASE = "https://apigw.trendyol.com/partner/seller-reporting-sfjdomestic-santral"


class TrendyolFinansAPI:


    def __init__(self, auth_token: str, timeout: float = 30.0):
        self.auth_token = auth_token
        self._headers = {
            "Authorization": f"Bearer {auth_token}",
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0",
            "Origin": "https://partner.trendyol.com",
            "Referer": "https://partner.trendyol.com/",
        }
        self._client = httpx.Client(headers=self._headers, timeout=timeout)


    def get_stopaj_list(self, size: int = 50, page: int = 0) -> list[dict]:

        r = self._client.get(f"{BASE}/stoppage-declaration/date", params={"size": size, "page": page})
        r.raise_for_status()
        return r.json().get("content", [])

    def download_stopaj(self, declaration_id: int, save_path: str | Path | None = None) -> bytes:

        r = self._client.get(f"{BASE}/stoppage/excel/presigned-url", params={"declarationId": declaration_id})
        r.raise_for_status()
        temp_url = r.json().get("tempUrl", "")
        if not temp_url:
            raise ValueError(f"tempUrl yok (declarationId={declaration_id})")
        r2 = httpx.get(temp_url, timeout=60)
        r2.raise_for_status()
        if save_path:
            Path(save_path).write_bytes(r2.content)
        return r2.content

    def create_stopaj(self, declaration_id: int) -> dict:

        r = self._client.post(f"{BASE}/stoppage/excel/create", params={"declarationId": declaration_id}, json={})
        r.raise_for_status()
        return r.json() if r.text else {"status": "created"}


    def get_che_list(self, size: int = 20, page: int = 0) -> list[dict]:

        r = self._client.get(f"{BASE}/che/reports", params={"sort": "createdDate,desc", "size": size, "page": page})
        r.raise_for_status()
        return r.json().get("content", [])

    def create_che(self, start_ms: int, end_ms: int, seller_type: str = "TRENDYOL") -> dict:

        r = self._client.post(f"{BASE}/che", json={
            "startDate": start_ms, "endDate": end_ms, "sellerType": seller_type
        })
        r.raise_for_status()
        return r.json() if r.text else {"status": "created"}

    def create_che_from_tarih(self, tarih) -> dict:

        return self.create_che(tarih.start_ms, tarih.end_ms)

    def download_che(self, report_id: int, save_path: str | Path | None = None) -> bytes:

        reports = self.get_che_list(size=50)
        rep = next((r for r in reports if r["id"] == report_id), None)
        if not rep:
            raise ValueError(f"Rapor {report_id} bulunamadı")
        url = rep.get("url", "")
        if not url:
            raise ValueError(f"Rapor {report_id} url yok (henüz READY değil?)")
        r = httpx.get(url, timeout=60)
        r.raise_for_status()
        if save_path:
            Path(save_path).write_bytes(r.content)
        return r.content

    def get_che_affiliates(self) -> list[dict]:

        r = self._client.get(f"{BASE}/che/affiliates")
        r.raise_for_status()
        return r.json()

    def close(self):
        self._client.close()


def get_auth_token_from_browser(cdp_url: str = "http://127.0.0.1:9222") -> str | None:

    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        ctx = pw.chromium.connect_over_cdp(cdp_url).contexts[0]
        for c in ctx.cookies():
            if c["name"] == "auth_token":
                return c["value"]
    finally:
        pw.stop()
    return None
