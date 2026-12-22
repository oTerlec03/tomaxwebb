from __future__ import annotations

import re
from typing import Any

from .sms_client import SmsClient


def login_trendyol(
    context: Any,
    username: str,
    password: str,
    sms_client: SmsClient | None = None,
    login_url: str = "https://partner.trendyol.com/auth/login",
) -> bool:

    page = context.pages[0] if context.pages else context.new_page()
    page.goto(login_url, wait_until="domcontentloaded")
    page.wait_for_load_state("networkidle")


    page.wait_for_selector("input[type='email'], input[name='email'], input[placeholder*='E-posta'], input[placeholder*='email']", timeout=15000)
    page.fill("input[type='email'], input[name='email'], input[placeholder*='E-posta'], input[placeholder*='email']", username)


    page.wait_for_selector("input[type='password']", timeout=10000)
    page.fill("input[type='password']", password)


    page.click("button[type='submit'], button:has-text('Giriş'), button:has-text('Giriş Yap')")


    otp_ekrani = False
    if sms_client:
        try:
            page.wait_for_selector("input[name='otp'], input[inputmode='numeric'], input[placeholder*='Kod'], input[placeholder*='kod']", timeout=15000)
            otp_ekrani = True
        except Exception:
            otp_ekrani = False

    if sms_client and otp_ekrani:
        otp = sms_client.wait_otp(timeout=120)
        if otp:
            m = re.search(r"\b(\d{4,6})\b", otp)
            if m:
                page.fill("input[name='otp'], input[inputmode='numeric'], input[placeholder*='Kod'], input[placeholder*='kod']", m.group(1))
                page.click("button[type='submit'], button:has-text('Doğrula'), button:has-text('Giriş')")

    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(3000)
    return "login" not in page.url and "auth" not in page.url
