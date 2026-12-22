from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AYAR_YOL = ROOT / "config" / "fiyat_carpanlari.json"
TABAN_VARSAYILAN = 650.0
TEKLI_EK = "|T"


def marka_norm(marka) -> str:

    m = " ".join(str(marka or "").split())
    return m.replace("i", "İ").replace("ı", "I").upper()


def grup(marka, kod) -> str:

    m = marka_norm(marka)
    tekli = str(kod or "").strip().upper().endswith("T")
    return m + TEKLI_EK if (m and tekli) else m


def yukle() -> dict:

    try:
        v = json.loads(AYAR_YOL.read_text(encoding="utf-8"))
    except FileNotFoundError:
        v = {}
    c = {}
    for k, d in (v.get("carpanlar") or {}).items():
        try:
            c[marka_norm(k.split(TEKLI_EK)[0]) + (TEKLI_EK if k.endswith(TEKLI_EK) else "")] = float(d)
        except (TypeError, ValueError):
            continue
    try:
        taban = float(v.get("taban_tl", TABAN_VARSAYILAN))
    except (TypeError, ValueError):
        taban = TABAN_VARSAYILAN
    return {"taban": taban, "carpanlar": c}


def kaydet(carpanlar: dict, taban=None) -> dict:

    temiz = {}
    for k, d in (carpanlar or {}).items():
        ad = str(k)
        if ad.startswith("_"):
            continue
        anahtar = marka_norm(ad.split(TEKLI_EK)[0]) + (TEKLI_EK if ad.endswith(TEKLI_EK) else "")
        deger = float(d)
        if not (1 <= deger <= 10):
            raise ValueError(f"{anahtar}: çarpan 1–10 arasında olmalı (gelen {deger})")
        temiz[anahtar] = deger
    if not temiz:
        raise ValueError("çarpan tablosu boş")
    t = yukle()["taban"] if taban in (None, "") else float(taban)
    if not (0 <= t <= 100000):
        raise ValueError(f"taban fiyat geçersiz ({t})")
    AYAR_YOL.parent.mkdir(parents=True, exist_ok=True)
    AYAR_YOL.write_text(json.dumps({"taban_tl": t, "carpanlar": dict(sorted(temiz.items()))},
                                   ensure_ascii=False, indent=2), encoding="utf-8")
    return {"taban": t, "carpanlar": temiz}


def carpan(marka, kod, ayar: dict | None = None) -> float | None:

    a = ayar if ayar is not None else yukle()
    return a["carpanlar"].get(grup(marka, kod))


def fiyat(ham, paket, marka, kod, ayar: dict | None = None) -> dict:

    a = ayar if ayar is not None else yukle()
    g = grup(marka, kod)
    c = a["carpanlar"].get(g)
    out = {"fiyat": None, "ham": ham, "paket": paket, "grup": g, "carpan": c,
           "tabanda": False, "neden": None}
    try:
        h = Decimal(str(ham))
        p = max(1, int(paket or 1))
    except Exception:
        h, p = Decimal(0), 1
    if h <= 0:
        out["neden"] = "HAM (liste) fiyatı yok"
        return out
    if c is None:
        out["neden"] = f"'{g}' grubunun çarpanı tanımlı değil"
        return out

    v = (h * p * Decimal(str(c))).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN)
    taban = Decimal(str(a["taban"]))
    if v < taban:
        v, out["tabanda"] = taban, True
    out["fiyat"] = float(v)
    return out


def ozet(urunler: list[dict], ayar: dict | None = None, ham_al=None) -> list[dict]:

    a = ayar if ayar is not None else yukle()
    g: dict[str, dict] = {k: {"grup": k, "carpan": v, "urun": 0, "tabanda": 0, "hamYok": 0}
                          for k, v in a["carpanlar"].items()}
    for p in urunler or []:
        ham = ham_al(p) if ham_al else p.get("ham")
        r = fiyat(ham, p.get("paket"), p.get("marka"), p.get("kod"), a)
        if not r["grup"]:
            continue
        s = g.setdefault(r["grup"], {"grup": r["grup"], "carpan": None, "urun": 0,
                                     "tabanda": 0, "hamYok": 0})
        s["urun"] += 1
        if r["tabanda"]:
            s["tabanda"] += 1
        if r["neden"] and r["carpan"] is not None:
            s["hamYok"] += 1
    return sorted(g.values(), key=lambda s: s["grup"])
