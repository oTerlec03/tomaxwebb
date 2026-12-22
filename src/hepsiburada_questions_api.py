from __future__ import annotations

import httpx

BASE = "https://api-asktoseller-merchant.hepsiburada.com/api/v2.0"


STATUS_WAITING = 1
STATUS_ANSWERED = 2
STATUS_REPORTED = 3


class HepsiburadaAskToSeller:


    def __init__(self, t_token: str, timeout: float = 30.0):
        self.t_token = t_token
        self.timeout = timeout
        self._headers = {
            "Authorization": f"Bearer {t_token}",
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "Origin": "https://merchant.hepsiburada.com",
            "Referer": "https://merchant.hepsiburada.com/",
        }
        self._client = httpx.Client(headers=self._headers, timeout=timeout)

    def _get(self, path: str, params: dict | None = None) -> dict:
        r = self._client.get(f"{BASE}{path}", params=params)

        if r.status_code == 404:
            return {"data": [], "totalCount": 0, "totalPageCount": 0, "currentPage": 1, "currentPageSize": 0}
        r.raise_for_status()
        return r.json()

    def _post(self, path: str, body: dict | None = None) -> dict:
        r = self._client.post(f"{BASE}{path}", json=body)
        r.raise_for_status()
        try:
            return r.json()
        except Exception:
            return {"status_code": r.status_code, "text": r.text}


    def get_questions(self, status: int = STATUS_WAITING, page: int = 1, size: int = 20,
                      sort_by: int = 1, desc: bool = False, search: str = "") -> dict:

        return self._get("/issues", params={
            "status": status, "page": page, "size": size,
            "sortBy": sort_by, "desc": str(desc).lower(), "search": search,
        })

    def get_question_count(self, search: str = "") -> dict:

        return self._get("/issues/count", params={"search": search})

    def get_question(self, issue_number: int) -> dict:

        return self._get(f"/issues/{issue_number}")

    def get_waiting_questions(self) -> list[dict]:

        all_items = []
        page = 1
        while True:
            r = self.get_questions(status=STATUS_WAITING, page=page, size=50)
            data = r.get("data", [])
            all_items.extend(data)
            total = r.get("totalPageCount", 1)
            if page >= total:
                break
            page += 1
        return all_items


    def answer_question(self, issue_number: int, text: str) -> dict:

        r = self._client.post(
            f"{BASE}/issues/{issue_number}/answer",
            files={"Answer": (None, text)},
        )
        if r.status_code in (200, 201, 204):
            try:
                return r.json()
            except Exception:
                return {"status_code": r.status_code, "ok": True}
        r.raise_for_status()
        return r.json()

    def reject_question(self, issue_number: int, reason: str) -> dict:

        r = self._client.post(
            f"{BASE}/issues/{issue_number}/reject",
            files={"RejectReason": (None, reason)},
        )
        if r.status_code in (200, 201, 204):
            try:
                return r.json()
            except Exception:
                return {"status_code": r.status_code, "ok": True}
        r.raise_for_status()
        return r.json()

    def close(self):
        self._client.close()


def get_t_token_from_browser(cdp_url: str = "http://127.0.0.1:9222") -> str | None:

    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        browser = pw.chromium.connect_over_cdp(cdp_url)
        ctx = browser.contexts[0]
        for c in ctx.cookies():
            if c.get("name") == "t_token":
                return c["value"]
    finally:
        pw.stop()
    return None
