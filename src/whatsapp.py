from __future__ import annotations

from typing import Any


def send_report_whatsapp(
    context: Any,
    target: str,
    message: str,
    whatsapp_url: str = "https://web.whatsapp.com",
) -> bool:

    page = context.pages[0] if context.pages else context.new_page()
    page.goto(whatsapp_url, wait_until="domcontentloaded")


    page.wait_for_timeout(5000)


    page.fill("div[contenteditable='true'][data-tab='3']", target)
    page.keyboard.press("Enter")
    page.wait_for_timeout(2000)


    page.fill("div[contenteditable='true'][data-tab='10']", message)
    page.keyboard.press("Enter")

    return True
