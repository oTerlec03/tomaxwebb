from __future__ import annotations

import time
from typing import Any

import httpx


class SmsClient:
    def __init__(self, host: str = "127.0.0.1", port: int = 8000, token: str | None = None):
        self.base = f"http://{host}:{port}"
        self.token = token

    def _headers(self) -> dict[str, str]:
        return {"X-SMS-Token": self.token} if self.token else {}

    def health(self) -> dict[str, Any]:
        with httpx.Client(timeout=5) as c:
            return c.get(f"{self.base}/health").json()

    def wait_otp(self, timeout: float = 120.0, poll: float = 1.0) -> str | None:

        deadline = time.time() + timeout
        while time.time() < deadline:
            bekle = max(1.0, min(30.0, deadline - time.time()))
            try:
                with httpx.Client(timeout=bekle + 10) as c:
                    resp = c.get(
                        f"{self.base}/sms/wait",
                        params={"timeout": bekle},
                        headers=self._headers(),
                    )
                if resp.status_code == 401:
                    raise PermissionError("SMS köprüsü token'ı reddetti (401)")
                data = resp.json()
                if data.get("timeout"):
                    continue
                return data.get("text") or ""
            except httpx.HTTPError:
                time.sleep(poll)
        return None
