from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

SNAP_DIZIN = Path(__file__).resolve().parent.parent / "data" / "kampanya_snapshotlari"


def _anahtar(kanal: str, kimlikler) -> str:
    ham = "|".join(sorted(str(k) for k in (kimlikler or []))) or "bos"
    h = hashlib.md5((kanal + ":" + ham).encode("utf-8")).hexdigest()[:12]
    return f"{kanal}_{h}.json"


def snapshot_yolu(kanal: str, kimlikler) -> Path:
    SNAP_DIZIN.mkdir(parents=True, exist_ok=True)
    return SNAP_DIZIN / _anahtar(kanal, kimlikler)


def snapshot_oku(kanal: str, kimlikler) -> dict | None:

    try:
        return json.loads(snapshot_yolu(kanal, kimlikler).read_text(encoding="utf-8"))
    except Exception:
        return None


def snapshot_yaz(kanal: str, kimlikler, veri: dict) -> None:
    y = snapshot_yolu(kanal, kimlikler)
    govde = {"kanal": kanal, "kimlikler": sorted(str(k) for k in (kimlikler or [])),
             "cekildi": time.strftime("%d.%m.%Y %H:%M"), "z": time.time(), "veri": veri}
    tmp = str(y) + ".tmp"
    Path(tmp).write_text(json.dumps(govde, ensure_ascii=False), encoding="utf-8")
    import os as _os
    _os.replace(tmp, y)


def snapshot_sagla(kanal: str, kimlikler, cekici, force_yeni: bool = False) -> tuple[dict, bool]:

    if force_yeni:
        try:
            snapshot_yolu(kanal, kimlikler).unlink()
        except FileNotFoundError:
            pass
    sn = snapshot_oku(kanal, kimlikler)
    if sn is not None:
        return sn.get("veri") or {}, False
    veri = cekici() or {}
    snapshot_yaz(kanal, kimlikler, veri)
    return veri, True


def snapshot_guncelle(kanal: str, kimlikler, guncelleyici) -> None:

    sn = snapshot_oku(kanal, kimlikler)
    if sn is None:
        return
    veri = sn.get("veri") or {}
    try:
        guncelleyici(veri)
    except Exception as e:
        print(f"[kampanya-snapshot] güncelleme hatası ({kanal}): {e}", flush=True)
        return
    snapshot_yaz(kanal, kimlikler, veri)


def donem_kimlik_seti_eski(kanal: str, kimlikler) -> bool:

    return snapshot_oku(kanal, kimlikler) is not None
