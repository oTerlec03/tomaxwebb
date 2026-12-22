from __future__ import annotations

import hashlib
import io
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

ROOT = Path(__file__).resolve().parent.parent
YOL = ROOT / "data" / "gorsel_hash.json"
PZLER = ("TY", "HB", "N11", "IDF")
ESIK = 5
ZAMAN_ASIMI = 15

_KILIT = threading.RLock()
_BELLEK: dict = {"imza": None, "v": {}}
_DURUM: dict = {"calisiyor": False, "son": None, "sonuc": None}


def hash_hesapla(bayt: bytes | None) -> dict | None:

    if not bayt:
        return None
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(bayt))
        im.load()

        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            zemin = Image.new("RGBA", im.size, (255, 255, 255, 255))
            zemin.alpha_composite(im)
            im = zemin
        g = im.convert("L").resize((8, 8), Image.LANCZOS)
        px = list(g.getdata())
        ort = sum(px) / 64.0
        bit = 0
        for p in px:
            bit = (bit << 1) | (1 if p >= ort else 0)
        return {"sha256": hashlib.sha256(bayt).hexdigest(), "ahash": f"{bit:016x}"}
    except Exception as e:
        _sessiz(e)
        return None


def karsilastir(h1: dict | None, h2: dict | None) -> dict:

    if not (h1 and h2 and h1.get("ahash") and h2.get("ahash")):
        return {"ayni": False, "hamming": None, "durum": "yok"}
    if h1.get("sha256") and h1.get("sha256") == h2.get("sha256"):
        return {"ayni": True, "hamming": 0, "durum": "ayni"}
    ham = bin(int(h1["ahash"], 16) ^ int(h2["ahash"], 16)).count("1")
    return {"ayni": ham <= ESIK, "hamming": ham,
            "durum": "ayni" if ham == 0 else ("yakin" if ham <= ESIK else "farkli")}


def oku() -> dict:
    try:
        imza = (str(YOL), YOL.stat().st_mtime_ns)
    except OSError:
        return {}
    with _KILIT:
        if _BELLEK["imza"] == imza:
            return _BELLEK["v"]
    try:
        v = json.loads(YOL.read_text(encoding="utf-8"))
    except Exception as e:
        _sessiz(e)
        return {}
    with _KILIT:
        _BELLEK.update(imza=imza, v=v)
    return v


def yaz(veri: dict) -> None:
    with _KILIT:
        YOL.parent.mkdir(parents=True, exist_ok=True)
        gecici = YOL.with_suffix(".tmp")
        gecici.write_text(json.dumps(veri, ensure_ascii=False, separators=(",", ":")),
                          encoding="utf-8")
        os.replace(gecici, YOL)


def indir(url: str) -> bytes:
    import httpx
    r = httpx.get(url, timeout=ZAMAN_ASIMI, follow_redirects=True,
                  headers={"user-agent": "Mozilla/5.0 (Kokpit gorsel-hash)"})
    r.raise_for_status()
    return r.content


def urun_isle(barkod: str, kaynak: dict, b2b_bayt: bytes | None = None,
              bekleme: float = 0.0) -> dict:

    kayit: dict = {"zaman": time.strftime("%d.%m %H:%M"), "gun": time.strftime("%Y-%m-%d")}
    for ad in ("b2b",) + PZLER:
        url = kaynak.get(ad)
        bayt = None
        if ad == "b2b" and b2b_bayt:
            bayt, kaynak_ad = b2b_bayt, "sql"
        elif url:
            kaynak_ad = "url"
            try:
                bayt = indir(url)
            except Exception as e:
                _sessiz(e)
                kayit[ad] = {"url": url, "hata": f"{type(e).__name__}: {str(e)[:80]}"}
                continue
            finally:
                if bekleme:
                    time.sleep(bekleme)
        else:
            continue
        h = hash_hesapla(bayt)
        if h is None:
            kayit[ad] = {"url": url, "hata": "görsel açılamadı"}
            continue
        kayit[ad] = {**h, "url": url, "kaynak": kaynak_ad, "boyut": len(bayt)}
    return kayit


def sonuc(kayit: dict | None) -> dict:

    kayit = kayit or {}
    b2b = kayit.get("b2b") or {}
    out = {}
    for pz in PZLER:
        k = kayit.get(pz)
        if not k:
            out[pz] = {"durum": "yok", "hamming": None}
        elif k.get("hata"):
            out[pz] = {"durum": "hata", "hamming": None}
        elif not b2b.get("ahash"):
            out[pz] = {"durum": "b2b-yok", "hamming": None}
        else:
            c = karsilastir(b2b, k)
            out[pz] = {"durum": c["durum"], "hamming": c["hamming"]}
    return out


def ozet(veri: dict | None = None) -> dict:

    veri = veri if veri is not None else oku()
    sayac = {pz: {} for pz in PZLER}
    farkli, satir = [], {}
    son = None
    for bk, kayit in veri.items():
        s = sonuc(kayit)
        kisa = {}
        for pz, d in s.items():
            sayac[pz][d["durum"]] = sayac[pz].get(d["durum"], 0) + 1
            if d["durum"] not in ("yok", "b2b-yok"):
                kisa[pz] = [d["durum"], d["hamming"]]
        if kisa:
            satir[bk] = kisa
        if any(d["durum"] == "farkli" for d in s.values()):
            farkli.append(bk)
        if kayit.get("gun") and (son is None or kayit["gun"] > son):
            son = kayit["gun"]
    return {"urun": len(veri), "b2bVar": sum(1 for k in veri.values()
                                             if (k.get("b2b") or {}).get("ahash")),
            "sayac": sayac, "farkli": farkli, "satir": satir, "sonGun": son,
            "tur": dict(_DURUM)}


def tur(kaynaklar: dict, b2b_bayt_getir: Callable[[str, dict], bytes | None] | None = None,
        is_parcacigi: int = 4, bekleme: float = 0.15, zorla: bool = False,
        sinir: int | None = None) -> dict:

    with _KILIT:
        if _DURUM["calisiyor"]:
            return {"status": "calisiyor"}
        _DURUM["calisiyor"] = True
    t0 = time.time()
    bugun = time.strftime("%Y-%m-%d")
    veri = dict(oku())
    try:
        is_listesi = [(bk, k) for bk, k in kaynaklar.items()
                      if any(k.get(a) for a in ("b2b",) + PZLER)
                      and (zorla or (veri.get(bk) or {}).get("gun") != bugun)]
        if sinir:
            is_listesi = is_listesi[:sinir]

        def _is(par):
            bk, k = par
            bayt = None
            if b2b_bayt_getir:
                try:
                    bayt = b2b_bayt_getir(bk, k)
                except Exception as e:
                    _sessiz(e)
            return bk, urun_isle(bk, k, bayt, bekleme)

        yapilan = 0
        with ThreadPoolExecutor(max_workers=max(1, is_parcacigi)) as havuz:
            for bk, kayit in havuz.map(_is, is_listesi):
                veri[bk] = kayit
                yapilan += 1
                if yapilan % 200 == 0:
                    yaz(veri)

        for bk in [b for b in veri if b not in kaynaklar]:
            veri.pop(bk, None)
        yaz(veri)
        o = ozet(veri)
        s = {"status": "ok", "islenen": yapilan, "atlanan": len(kaynaklar) - yapilan,
             "farkli": len(o["farkli"]), "sure": round(time.time() - t0, 1)}
        print(f"[gorsel-hash] tur: {yapilan} ürün işlendi · B2B'den farklı görselli "
              f"{s['farkli']} ürün · {s['sure']} sn (salt okunur)", flush=True)
        return s
    finally:
        with _KILIT:
            _DURUM.update(calisiyor=False, son=time.strftime("%d.%m %H:%M:%S"))
            _DURUM["sonuc"] = {"islenen": locals().get("yapilan", 0),
                               "sure": round(time.time() - t0, 1)}
