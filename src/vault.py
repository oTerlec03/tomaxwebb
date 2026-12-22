from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from . import config


def _load_or_create_key() -> bytes:

    env = (os.environ.get("KOKPIT_VAULT_KEY") or "").strip()
    if env:
        return env.encode("ascii")
    if config.KEY_FILE.exists():
        return config.KEY_FILE.read_bytes()
    config.ensure_dirs()
    key = Fernet.generate_key()
    config.KEY_FILE.write_bytes(key)
    return key


def _fernet() -> Fernet:
    return Fernet(_load_or_create_key())


def encrypt_plain(plain_path: Path | None = None, out_path: Path | None = None) -> Path:

    plain_path = plain_path or config.PLAIN_CREDS_FILE
    out_path = out_path or config.CREDS_FILE

    if not plain_path.exists():
        raise FileNotFoundError(f"Plain kimlik dosyası bulunamadı: {plain_path}")

    data = json.loads(plain_path.read_text(encoding="utf-8"))
    token = _fernet().encrypt(json.dumps(data, ensure_ascii=False).encode("utf-8"))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(token)
    return out_path


def load_credentials(creds_path: Path | None = None) -> dict[str, Any]:

    creds_path = creds_path or config.CREDS_FILE
    if not creds_path.exists():
        raise FileNotFoundError(
            f"Şifreli kimlik dosyası yok: {creds_path}. "
            "Önce credentials.plain.json doldurup encrypt_credentials.py çalıştırın."
        )
    token = creds_path.read_bytes()
    try:
        plain = _fernet().decrypt(token)
    except InvalidToken as exc:
        raise ValueError("Kimlik dosyası çözülemedi (yanlış vault.key?).") from exc
    return json.loads(plain.decode("utf-8"))


def save_credentials(data: dict[str, Any], creds_path: Path | None = None) -> Path:

    creds_path = creds_path or config.CREDS_FILE
    token = _fernet().encrypt(json.dumps(data, ensure_ascii=False).encode("utf-8"))
    creds_path.parent.mkdir(parents=True, exist_ok=True)
    creds_path.write_bytes(token)
    return creds_path
