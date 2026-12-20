"""Read quantity and length hints from Turkish product titles."""

from __future__ import annotations

import re
from typing import Optional


_RE_ADET_FIYAT = re.compile(r"\(\s*(\d+)\s*adet\s*\)", re.I)
_RE_ADET_STOK = re.compile(r"\(\s*(\d{1,4})\s*[Aa][Dd][Ee][Tt][^)]*\)")
_RE_LI_STOK = re.compile(r"(?<!\d)(\d{1,4})['’][lL][ıiİuüUIÜ][kK]?")
STOK_ALT, STOK_UST = 2, 1000


_RE_METRE = re.compile(r"\(\s*(\d+)\s*(?:metre|mt|m)\s*\)")
_RE_PARANTEZ = re.compile(r"\([^)]*\)")
_RE_METRE_SOZCUK = re.compile(r"(?<!\w)metre")
METRE_ALT, METRE_UST = 2, 1000


def _kucuk(s) -> str:

    return str(s or "").replace("İ", "i").replace("I", "ı").lower()


def _adet_fiyat(s: str) -> Optional[int]:
    m = _RE_ADET_FIYAT.search(s)
    return int(m.group(1)) if m else None


def _adet_stok(s: str) -> tuple:

    m = _RE_ADET_STOK.search(s) or _RE_LI_STOK.search(s)
    if not m:
        return False, None
    n = int(m.group(1))
    return True, (n if STOK_ALT <= n <= STOK_UST else None)


def metre_bilgisi(ad, sql_ad=None) -> dict:
    """Ignore instrument lengths and lengths already priced as a single roll."""
    k = _kucuk(ad)
    m = _RE_METRE.search(k)
    if not m:
        return {"n": None, "neden": "parantez içi metre belirteci yok"}
    n = int(m.group(1))
    if not (METRE_ALT <= n <= METRE_UST):
        return {"n": None, "neden": f"({n} metre) sınır dışı ({METRE_ALT}–{METRE_UST}) — çarpan yok"}
    if _RE_METRE_SOZCUK.search(_RE_PARANTEZ.sub(" ", k)):
        return {"n": None, "neden": f"ölçü aleti adı (parantez dışında 'METRE') — ({n} m) ürünün uzunluğu, çarpan yok"}
    if sql_ad and re.search(rf"(?<![\d.,]){n}\s*(?:metre|mt|m)(?!\w)", _kucuk(sql_ad)):
        return {"n": None, "neden": f"SQL adında aynı ölçü ({n} m) — SQL fiyatı zaten bu ürünün, çarpan yok"}
    return {"n": n, "neden": f"parantez içi ({n} metre) — fiyat ×{n}, stok ÷{n}"}


def paket_bilgisi(ad, sql_ad=None) -> dict:
    """Return the price factor, optional stock divisor, unit and explanation."""
    s = str(ad or "")
    af = _adet_fiyat(s)
    var, ast = _adet_stok(s)
    if af is not None or var:
        n = max(1, af or 1)
        return {"n": n, "stok": ast, "birim": "adet",
                "neden": f"adet belirteci — fiyat ×{n}, stok ÷{ast or 1}"}
    mt = metre_bilgisi(s, sql_ad)
    if mt["n"]:
        return {"n": mt["n"], "stok": mt["n"], "birim": "metre", "neden": mt["neden"]}
    return {"n": 1, "stok": None, "birim": None, "neden": mt["neden"]}


def paket_fiyat(ad, sql_ad=None) -> int:
    """Return the unit price multiplier. A missing quantity defaults to one."""
    return paket_bilgisi(ad, sql_ad)["n"]


def paket_stok(ad, sql_ad=None) -> Optional[int]:
    """Return a stock divisor from 2 to 1000, or None if none can be inferred."""
    return paket_bilgisi(ad, sql_ad)["stok"]


def _tamsayi(v) -> int:

    if isinstance(v, bool) or v is None:
        return 0
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v) if v.is_integer() else 0
    t = str(v).strip()
    return int(t) if t.isdecimal() else 0


def fiyat_paketi(ad, sql_ad=None, snap_paket=None) -> int:
    """Use a positive saved pack size when the title lacks a price quantity."""
    adet = _adet_fiyat(str(ad or ""))
    if adet is not None:
        return max(1, adet)
    b = paket_bilgisi(ad, sql_ad)
    if b["birim"] == "metre":
        return b["n"]
    sp = _tamsayi(snap_paket)
    if sp > 0:
        if b["birim"] is None:
            b0 = paket_bilgisi(ad)
            if b0["birim"] == "metre" and b0["n"] == sp:
                return paket_fiyat(ad, sql_ad) or 1
        return sp
    return paket_fiyat(ad, sql_ad) or 1
