from __future__ import annotations

import asyncio
import hmac
import time
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import BaseModel

app = FastAPI(title="Seller SMS Bridge")


_pending: list[dict[str, Any]] = []
_waiters: list[asyncio.Future] = []


class SmsIn(BaseModel):
    sender: str = ""
    text: str = ""
    received_at: str = ""


    model_config = {"populate_by_name": True, "extra": "allow"}


def _token_ok(token: str | None, expected: str | None) -> bool:


    if not expected or not token:
        return False
    return hmac.compare_digest(str(token).encode(), str(expected).encode())


def _sms_teslim(sms: dict) -> None:

    while _waiters:
        waiter = _waiters.pop(0)
        if not waiter.done():
            waiter.set_result(sms)
            return
    _pending.append(sms)


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "pending": len(_pending)}


@app.post("/sms")
async def receive_sms(
    request: Request,
    x_sms_token: str | None = Header(default=None),
) -> dict[str, Any]:
    body = await request.json()
    expected = app.state.expected_token
    if not _token_ok(x_sms_token, expected):
        raise HTTPException(status_code=401, detail="invalid token")

    sms = {
        "sender": body.get("from") or body.get("sender") or "",
        "text": body.get("text") or body.get("content") or "",
        "received_at": body.get("received_at") or body.get("time") or "",
        "ts": time.time(),
    }

    _sms_teslim(sms)
    return {"status": "ok"}


@app.get("/sms/wait")
async def wait_sms(
    timeout: float = 60.0,
    x_sms_token: str | None = Header(default=None),
) -> dict[str, Any]:
    expected = app.state.expected_token
    if not _token_ok(x_sms_token, expected):
        raise HTTPException(status_code=401, detail="invalid token")

    if _pending:
        return _pending.pop(0)

    loop = asyncio.get_running_loop()
    fut: asyncio.Future = loop.create_future()
    _waiters.append(fut)
    try:
        sms = await asyncio.wait_for(fut, timeout=max(1.0, min(float(timeout), 55.0)))
        return sms
    except asyncio.TimeoutError:
        return {"timeout": True}
    finally:

        if fut in _waiters:
            _waiters.remove(fut)
