from __future__ import annotations

import itertools
import json
import os
import re
import threading
import time
from pathlib import Path
try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

ROOT = Path(__file__).resolve().parent.parent
MASA_DIZIN = ROOT / "data" / "kampanya_masasi"


def _guvenli(kimlik: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "-", str(kimlik))[:80]


def yol(tip: str, donem_id) -> Path:
    MASA_DIZIN.mkdir(parents=True, exist_ok=True)
    return MASA_DIZIN / f"{_guvenli(tip)}_{_guvenli(donem_id)}.json"


def oku(tip: str, donem_id) -> dict | None:
    try:
        return json.loads(yol(tip, donem_id).read_text(encoding="utf-8"))
    except Exception:
        return None


_REPLACE_DENEME = 8
_REPLACE_BEKLE_ILK = 0.1
_REPLACE_BEKLE_SON = 1.0
_TMP_SAYAC = itertools.count()


def _bekle(sn: float) -> None:
    time.sleep(sn)


def _tmp_adi(hedef: Path) -> str:

    return f"{hedef}.{os.getpid()}.{threading.get_ident()}.{next(_TMP_SAYAC)}.tmp"


def _degistir(tmp: str, hedef: Path) -> None:

    adim = (_REPLACE_BEKLE_SON - _REPLACE_BEKLE_ILK) / max(1, _REPLACE_DENEME - 2)
    for deneme in range(_REPLACE_DENEME):
        try:
            os.replace(tmp, hedef)
            return
        except PermissionError as e:
            if deneme == _REPLACE_DENEME - 1:
                raise
            _sessiz(e)
            _bekle(min(_REPLACE_BEKLE_SON, _REPLACE_BEKLE_ILK + adim * deneme))


def yaz(tip: str, donem_id, govde: dict) -> None:

    y = yol(tip, donem_id)
    tmp = _tmp_adi(y)
    try:
        Path(tmp).write_text(json.dumps(govde, ensure_ascii=False), encoding="utf-8")
        _degistir(tmp, y)
    except BaseException:
        try:
            Path(tmp).unlink(missing_ok=True)
        except OSError as e:
            _sessiz(e)
        raise


def kayit(tip: str, donem_id, etiket: str, bas_ms, bitis_ms, urunler: list,
          cekildi: str | None = None, isaret_koru: bool = True) -> dict:

    eski = oku(tip, donem_id) or {}
    eski_isaret = {str(u.get("barkod")): u for u in (eski.get("urunler") or [])
                   if u.get("barkod") is not None}
    birlesik = []
    for u in urunler or []:
        bk = str(u.get("barkod") or "")
        once = eski_isaret.get(bk) or {}
        u = dict(u)


        if isaret_koru:
            for alan in ("katildi", "cikti", "katilimZaman", "cikisZaman",
                         "islemFiyat"):
                if once.get(alan) is not None:
                    u[alan] = once.get(alan)
        birlesik.append(u)
    govde_tam = {
        "tip": tip, "donemId": str(donem_id), "etiket": etiket,
        "bas": bas_ms, "bitis": bitis_ms, "aktif": True,
        "cekildi": cekildi or time.strftime("%d.%m.%Y %H:%M"),
        "urunler": birlesik,
    }
    yaz(tip, donem_id, govde_tam)
    return govde_tam


def _sayi(v) -> float:

    try:
        return float(v)
    except (TypeError, ValueError):
        pass
    try:
        import datetime as _dt
        return _dt.datetime.fromisoformat(str(v)).timestamp() * 1000
    except Exception:
        return 0.0


def liste() -> list:

    cikan = []
    for f in sorted(MASA_DIZIN.glob("*.json"), reverse=True):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception as _sh:
            _sessiz(_sh)
            continue
        ur = d.get("urunler") or []
        cikan.append({
            "tip": d.get("tip"), "donemId": d.get("donemId"),
            "etiket": d.get("etiket"), "bas": d.get("bas"), "bitis": d.get("bitis"),
            "aktif": bool(d.get("aktif")), "cekildi": d.get("cekildi"),
            "urunSayisi": len(ur),
            "katilan": sum(1 for u in ur if u.get("katildi") and not u.get("cikti")),
            "cikan": sum(1 for u in ur if u.get("cikti")),
        })
    cikan.sort(key=lambda x: (not x.get("aktif"), -_sayi(x.get("bitis"))))
    return cikan


def deaktif_et(tip: str, donem_id) -> bool:
    d = oku(tip, donem_id)
    if not d or not d.get("aktif"):
        return False
    d["aktif"] = False
    d["deaktifZaman"] = time.strftime("%d.%m.%Y %H:%M")
    yaz(tip, donem_id, d)
    return True


def devir_tara(simdi_ms: float | None = None) -> list:

    simdi_ms = simdi_ms if simdi_ms is not None else time.time() * 1000
    kapatilan = []
    for f in MASA_DIZIN.glob("*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception as _sh:
            _sessiz(_sh)
            continue
        bitis = d.get("bitis") or 0
        if d.get("aktif") and bitis and bitis < simdi_ms:
            if deaktif_et(d.get("tip"), d.get("donemId")):
                kapatilan.append(f"{d.get('tip')}:{d.get('etiket')}")
    return kapatilan


def isaretle(tip: str, donem_id, barkodlar: list, katildi: bool,
             fiyat=None, ek: dict | None = None,
             fiyat_map: dict | None = None) -> int:

    d = oku(tip, donem_id)
    if not d:
        return 0
    istenen = {str(b) for b in (barkodlar or [])}
    n = 0
    for u in d.get("urunler") or []:
        if str(u.get("barkod") or "") in istenen:
            if katildi:
                u["katildi"] = True
                u["cikti"] = False
                u["katilimZaman"] = time.strftime("%d.%m %H:%M")
                u["cikisZaman"] = None
            else:
                u["cikti"] = True
                u["katildi"] = False
                u["cikisZaman"] = time.strftime("%d.%m %H:%M")
            if fiyat_map:
                _f = fiyat_map.get(str(u.get("barkod") or ""))
                if _f is not None:
                    u["islemFiyat"] = _f
            elif fiyat is not None:
                u["islemFiyat"] = fiyat
            if ek:
                u.update(ek)
            n += 1
    if n:
        yaz(tip, donem_id, d)
    return n
