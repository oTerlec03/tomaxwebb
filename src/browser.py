from __future__ import annotations

from pathlib import Path
from typing import Any

from . import config

CHROME_PATHS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def find_browser() -> str | None:
    for p in CHROME_PATHS:
        if Path(p).exists():
            return p
    return None


def launch_seller(
    headless: bool = False,
    profile_dir: Path | None = None,
    **kwargs: Any,
):

    from playwright.sync_api import sync_playwright

    profile_dir = profile_dir or config.SELLER_PROFILE_DIR
    profile_dir.mkdir(parents=True, exist_ok=True)

    executable = kwargs.pop("executable_path", None) or find_browser()
    if not executable:
        raise RuntimeError("Chrome/Edge bulunamadı.")

    pw = sync_playwright().start()
    context = pw.chromium.launch_persistent_context(
        user_data_dir=str(profile_dir),
        headless=headless,
        executable_path=executable,
        args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
        **kwargs,
    )
    return pw, context
