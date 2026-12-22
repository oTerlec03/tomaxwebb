from __future__ import annotations

import json
import os
import threading
import time
from decimal import Decimal
from pathlib import Path

from src import desi_gozlem


_DESI_KILIT = threading.RLock()

ROOT = Path(__file__).resolve().parent.parent
FIYAT_PATH = ROOT / "data" / "kargo_fiyatlari.json"
DESI_PATH = ROOT / "data" / "urun_desi.json"
PDF_PATH = ROOT / "data" / "kargo_fiyatlari.pdf"
KDV = 1.20
HAFTA_SN = 7 * 86400
CDP = "http://127.0.0.1:9222"
AKTIF_URL = ("https://apigw.trendyol.com/partner/"
             "sellerproductivity-spr-partner-gw-service/shipment-company-ingester/"
             "seller-center-cargo-prices-file/active-pdf-url?countryCode=TR")
VARSAYILAN_KARGO = Decimal("115")


def _json_mt_cache(yol: Path):

    durum = _MT_CACHE.setdefault(str(yol), {"mt": -1, "v": None})
    try:
        mt = yol.stat().st_mtime_ns
    except OSError:
        return None
    if durum["mt"] != mt or durum["v"] is None:
        try:
            durum["v"] = json.loads(yol.read_text(encoding="utf-8"))
            durum["mt"] = mt
        except Exception:
            return None
    return durum["v"]


_MT_CACHE: dict = {}


def _tablo_yukle() -> dict:
    v = _json_mt_cache(FIYAT_PATH)
    if not v:
        return {}
    v = dict(v)

    if v.get("surat"):
        v["surat"] = {int(k): x for k, x in v["surat"].items()}
    if v.get("tablo"):
        v["tablo"] = {int(k): x for k, x in v["tablo"].items()}
    return v


AYAR_PATH = ROOT / "data" / "kargo_ayar.json"


def ayar_yukle() -> dict:
    a = dict(_json_mt_cache(AYAR_PATH) or {})
    a.setdefault("firma", "Sürat")
    a.setdefault("kendiAnlasma", False)
    return a


def ayar_kaydet(firma: str = None, kendi: bool = None) -> dict:
    a = ayar_yukle()
    if firma:
        a["firma"] = firma
    if kendi is not None:
        a["kendiAnlasma"] = bool(kendi)
    AYAR_PATH.write_text(json.dumps(a, ensure_ascii=False), encoding="utf-8")
    return a


def pdf_parse(pdf_yolu: Path = PDF_PATH) -> dict:

    import pdfplumber
    tarih = ""
    firmalar: list = []
    tablo: dict = {}
    with pdfplumber.open(pdf_yolu) as pdf:
        for sayfa in pdf.pages:
            for satir in (sayfa.extract_table() or []):
                hucreler = [h for h in satir] if satir else []
                if not hucreler:
                    continue
                ilk = (hucreler[0] or "").strip()
                if ilk == "Desi/KG" and not firmalar:
                    firmalar = [(h or "").strip() for h in hucreler[1:] if (h or "").strip()]
                    continue
                if "İTİBARIYLA" in ilk.upper() or ilk.startswith("*"):
                    if "İTİBARIYLA" in ilk.upper() and not tarih:
                        tarih = ilk.split()[0] + " " + ilk.split()[1]
                    continue
                try:
                    desi = int(ilk)
                except ValueError:
                    continue
                degerler = []
                for h in hucreler[1:]:
                    h = (h or "").strip().replace(",", ".")
                    try:
                        degerler.append(round(float(h) * KDV, 2))
                    except ValueError:
                        pass
                if degerler:
                    tablo[desi] = degerler
    if not firmalar or not tablo:
        raise RuntimeError("PDF tablosu çözülemedi")

    try:
        si = firmalar.index("Sürat")
    except ValueError:
        si = 4
    surat = {d: v[si] for d, v in tablo.items() if si < len(v)}
    return {"tarih": tarih, "firmalar": firmalar, "tablo": tablo, "surat": surat}


def yenile() -> str:

    import httpx
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.connect_over_cdp(CDP)
        page = next(pg for ctx in br.contexts for pg in ctx.pages
                    if "partner.trendyol.com" in (pg.url or "")
                    and "login" not in (pg.url or ""))
        tok = page.evaluate("document.cookie.match(/auth_token=([^;]+)/)?.[1] || ''")
        r = page.evaluate("""async ([u, t]) => {
            const resp = await fetch(u, {headers:{authorization:'Bearer '+t, accept:'application/json'}});
            return {s: resp.status, b: await resp.text()};
        }""", [AKTIF_URL, tok])
        br.close()
    if r["s"] != 200:
        raise RuntimeError(f"active-pdf-url → {r['s']}")
    pdf_url = json.loads(r["b"]).get("pdfUrl")
    if not pdf_url:
        raise RuntimeError("pdfUrl boş")
    icerik = httpx.get(pdf_url, timeout=60).content
    PDF_PATH.write_bytes(icerik)
    veri = pdf_parse(PDF_PATH)
    veri["kaynak"] = pdf_url.rsplit("/", 1)[-1]
    veri["guncellendi"] = time.time()
    FIYAT_PATH.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
    enyuksek = max(veri["surat"])
    return (f"Sürat tablosu {veri['tarih']} · {len(veri['surat'])} desi "
            f"(0-2 desi ₺{veri['surat'].get(0):.2f} KDV'li · max {enyuksek} desi)")


def firma_fiyati(firma: str, desi, kdvli: bool = True):

    v = _tablo_yukle()
    firmalar, tablo = v.get("firmalar") or [], v.get("tablo") or {}
    try:
        d = int(Decimal(str(desi)))
    except Exception:
        return None
    for kaynak_firmalar, kaynak_tablo in ((firmalar, tablo),
                                          (HB_FIRMALAR, hb_tablo_yukle().get("tablo") or {})):
        try:
            fi = kaynak_firmalar.index(firma)
        except ValueError:
            continue
        satir = kaynak_tablo.get(d)
        if satir is None:
            ust = [k for k in kaynak_tablo if k >= d]
            satir = kaynak_tablo.get(min(ust)) if ust else None
        if satir and fi < len(satir):
            fiyat = satir[fi]


            return fiyat if kaynak_firmalar is HB_FIRMALAR or kdvli else round(fiyat / KDV, 2)
    return None


def surat_fiyati(desi, kdvli: bool = True):

    return firma_fiyati("Sürat", desi, kdvli)


def kargo_maliyeti(barkod: str) -> Decimal:

    desi = desi_ogren(barkod)
    if desi is not None:
        f = firma_fiyati(ayar_yukle()["firma"], desi)
        if f:
            return Decimal(str(f))
    return VARSAYILAN_KARGO


def desi_yukle() -> dict:
    return _json_mt_cache(DESI_PATH) or {}


def desi_kaydet(barkod: str, desi, kaynak_no: str = "", pz: str = "") -> None:

    barkod = str(barkod or "").strip()
    kaynak_no = str(kaynak_no or "").strip()
    gecerli = desi_gozlem.siparis_gozlemi({"no": kaynak_no, "pz": pz, "desi": desi})
    if not barkod or not gecerli:
        return
    pz, d = gecerli
    with _DESI_KILIT:
        h = desi_yukle()
        kayit = h.setdefault(barkod, {"desiler": []})
        desiler = kayit["desiler"]
        onceki = next((g for g in desiler if g.get("no") == kaynak_no), None)
        if onceki is None:
            desiler.append({"desi": d, "t": time.strftime("%d.%m %H:%M"),
                            "no": kaynak_no, "pz": pz, "ts": time.time()})
            kanal_indisleri = [i for i, g in enumerate(desiler)
                              if (o := desi_gozlem.siparis_gozlemi(g)) and o[0] == pz]
            for i in reversed(kanal_indisleri[:-40]):
                del desiler[i]
        elif onceki.get("desi") == d:
            return
        else:
            onceki["desi"] = d
        metin = json.dumps(h, ensure_ascii=False)


        tmp = f"{DESI_PATH}.{os.getpid()}.{threading.get_ident()}.tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(metin)
            for deneme in range(5):
                try:
                    os.replace(tmp, DESI_PATH)
                    break
                except PermissionError:
                    if deneme == 4:
                        raise
                    time.sleep(0.2)
        except Exception as e:
            print(f"[kargo] desi havuzu yazılamadı ({barkod}): {e}", flush=True)
            try:
                os.remove(tmp)
            except OSError:
                pass


def desi_ogren(barkod: str):

    kayit = desi_yukle().get(str(barkod)) or {}
    desiler = [o[1] for g in kayit.get("desiler") or []
               if (o := desi_gozlem.siparis_gozlemi(g))]
    return max(desiler, default=None)


def desi_raporu(kimlik_coz) -> dict:

    with _DESI_KILIT:
        havuz = {k: {"desiler": tuple(v.get("desiler") or [])} for k, v in desi_yukle().items()}
    return desi_gozlem.rapor(havuz, kimlik_coz)


def taze_mi(gun: int = 7) -> bool:

    v = _tablo_yukle().get("guncellendi") or 0
    return bool(v) and time.time() - v < gun * 86400


HB_FIYAT_PATH = ROOT / "data" / "hb_kargo_fiyatlari.json"
HB_PDF_PATH = ROOT / "data" / "hb_kargo_fiyatlari.pdf"
HB_FIRMALAR = ["Aras Kargo", "DHL Kargo", "hepsiJET", "Kolay Gelsin", "PTT Kargo",
               "Sürat Kargo", "Yurtiçi Kargo", "Ceva Tedarik", "Ceva Lojistik",
               "hepsiJET XL", "Horoz Lojistik"]
_HB_TABLO_CACHE: dict = {}


def hb_pdf_parse(pdf_yolu: Path = HB_PDF_PATH) -> dict:

    import re
    import pypdf
    tablo: dict = {}
    okun = pypdf.PdfReader(str(pdf_yolu))
    for sayfa in okun.pages:
        for satir in (sayfa.extract_text() or "").splitlines():
            m = re.match(r"^(\d{1,3})\s+((?:₺[\d.,]+\s*){5,})$", satir.strip())
            if not m:
                continue
            desi = int(m.group(1))
            fiyatlar = [float(x.replace(".", "").replace(",", "."))
                        for x in re.findall(r"₺([\d.,]+)", m.group(2))]
            if len(fiyatlar) == len(HB_FIRMALAR):

                tablo[desi] = [round(x * KDV, 2) for x in fiyatlar]
    if len(tablo) < 50:
        raise RuntimeError(f"HB kargo PDF çözülemedi ({len(tablo)} satır)")
    si = HB_FIRMALAR.index("Sürat Kargo")
    return {"tarih": "01.08.2026", "firmalar": list(HB_FIRMALAR), "tablo": tablo,
            "surat": {d: v[si] for d, v in tablo.items()}, "kdvli": True,
            "kaynak": "1agustos_fiyat_degisimi_mp.pdf", "guncellendi": time.time()}


def hb_tablo_yukle(taze: bool = False) -> dict:

    if not taze and _HB_TABLO_CACHE.get("v"):
        return _HB_TABLO_CACHE["v"]
    try:
        v = json.loads(HB_FIYAT_PATH.read_text(encoding="utf-8"))
        v["tablo"] = {int(k): x for k, x in (v.get("tablo") or {}).items()}
        v["surat"] = {int(k): x for k, x in (v.get("surat") or {}).items()}
        if not v.get("kdvli"):

            v["tablo"] = {d: [round(float(x) * KDV, 2) for x in sat]
                          for d, sat in v["tablo"].items()}
            v["surat"] = {d: round(float(x) * KDV, 2) for d, x in v["surat"].items()}
            v["kdvli"] = True
            v["kdv_bellekte"] = True
    except Exception:
        v = {}
    _HB_TABLO_CACHE["v"] = v
    return v


def hb_firma_fiyati(firma: str, desi) -> float | None:

    v = hb_tablo_yukle()
    firmalar, tablo = v.get("firmalar") or [], v.get("tablo") or {}
    if not firmalar or not tablo:
        return None
    try:
        fi = firmalar.index(firma)
    except ValueError:
        return None
    try:
        d = int(Decimal(str(desi)))
    except Exception:
        return None
    satir = tablo.get(d)
    if satir is None:
        ust = [k for k in tablo if k >= d]
        satir = tablo.get(min(ust)) if ust else None
    if not satir or fi >= len(satir):
        return None
    return float(satir[fi])


def hb_kargo_yukle_ve_yaz() -> str:

    veri = hb_pdf_parse()
    HB_FIYAT_PATH.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
    _HB_TABLO_CACHE.clear()
    return (f"HB Sürat tablosu {veri['tarih']} · {len(veri['surat'])} desi "
            f"(0-2 desi ₺{veri['surat'].get(0)} · 10 desi ₺{veri['surat'].get(10)})")


PZ_KARGO_PATH = ROOT / "data" / "kargo_belgeler" / "pazarama_kargo.json"
PTT_KARGO_PATH = ROOT / "data" / "kargo_belgeler" / "ptt_kargo_fiyatlari.json"
N11_STANDART = 118.0
PZ_STANDART = 118.0
IDF_STANDART = 118.0
IDF_KARGO = 0.0

_PZ_KARGO_CACHE: dict = {}


def pz_tablo_yukle() -> dict:

    if _PZ_KARGO_CACHE.get("v"):
        return _PZ_KARGO_CACHE["v"]
    try:
        v = json.loads(PZ_KARGO_PATH.read_text(encoding="utf-8"))
        v["tablo"] = {int(k): x for k, x in (v.get("tablo") or {}).items()}
    except Exception:
        v = {}
    _PZ_KARGO_CACHE["v"] = v
    return v


def pz_fiyati(desi, firma: str = "Sürat Kargo"):

    v = pz_tablo_yukle()
    firmalar, tablo = v.get("firmalar") or [], v.get("tablo") or {}
    if not firmalar or not tablo:
        return None
    fi = None
    for i, f in enumerate(firmalar):
        if f == firma or f.startswith(firma):
            fi = i
            break
    if fi is None:
        return None
    try:
        d = int(Decimal(str(desi)))
    except Exception:
        return None
    if d < 1:
        d = 1
    satir = tablo.get(d)
    if satir is None:
        ust = [k for k in tablo if k >= d]
        satir = tablo.get(min(ust)) if ust else None
    if not satir or fi >= len(satir):
        return None
    return float(satir[fi])


def ptt_fiyati(desi):

    try:
        v = json.loads(PTT_KARGO_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None
    try:
        d = float(Decimal(str(desi)))
    except Exception:
        return None
    if d < 0:
        d = 0.0
    for b in v.get("bantlar") or []:
        if d <= float(b["ust"]):
            return float(b["fiyat"])
    import math
    di = math.ceil(d)
    for L in v.get("lineer") or []:
        if L["desi_min"] <= di <= L["desi_max"]:
            return round(L["taban"] + (di - L["desi_min"]) * L["desi_basi"], 2)
    return None


def n11_kargosu(barkod_ya_kod, firma: str | None = None):

    kargo, _desi, _kaynak = kargo_katalog("n11", [barkod_ya_kod], firma=firma)
    return kargo


def kargo_katalog(pz: str, adaylar, firma: str | None = None):

    pz = str(pz or "").lower()
    desi = None
    for a in adaylar or []:
        if not a:
            continue
        desi = desi_ogren(str(a))
        if desi is not None:
            break
    if desi is not None:
        f = None
        try:
            if pz == "pz":
                f = pz_fiyati(desi, "Sürat Kargo")
            elif pz == "ptt":
                f = ptt_fiyati(desi)
            elif pz == "hb":
                f = (hb_firma_fiyati("Sürat Kargo", desi)
                     or firma_fiyati("Sürat", desi))
            else:

                f = firma_fiyati(firma or ayar_yukle()["firma"], desi)
        except Exception:
            f = None
        if f:
            return float(f), desi, "desi"
    if pz in ("n11",):
        return float(N11_STANDART), desi, "sabit"
    if pz in ("pz", "pazarama"):
        return float(PZ_STANDART), desi, "sabit"
    if pz in ("idf", "id", "idefix"):
        return float(IDF_STANDART), desi, "sabit"
    if pz == "hb":
        return 110.0, desi, "sabit"
    return float(VARSAYILAN_KARGO), desi, "sabit"
