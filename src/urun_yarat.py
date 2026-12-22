from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

ROOT = Path(__file__).resolve().parent.parent
TASLAK_DIZIN = ROOT / "data" / "urun_taslaklari"
PZ_AGAC = ROOT / "data" / "pazarama_kategori_agaci.json"


PAZARYERLERI = {
    "ty": ("Trendyol", True),
    "pz": ("Pazarama", True),
    "hb": ("Hepsiburada", True),
    "n11": ("N11", False),
    "idf": ("İdefix", False),
    "koc": ("Koçtaş", False),
    "ptt": ("PTT AVM", False),
    "amb": ("Amazon", False),
}
CANLI = tuple(k for k, v in PAZARYERLERI.items() if v[1])

_TR = str.maketrans("İIıŞşĞğÜüÖöÇç", "iiissgguuoocc")
_DURAN = {"adet", "mm", "cm", "ile", "icin", "veya", "ve", "tomax", "izeltas", "cerpa", "karbosan", "fisco", "esas", "elta",
          "takimi", "set", "model"}


def jeton(s) -> list[str]:

    t = str(s or "").translate(_TR).lower()
    t = re.sub(r"\(\s*\d+\s*(adet|lı|li|lu|lü|düzine|paket)[^)]*\)", " ", t)
    return [x for x in re.findall(r"[a-z]{3,}", t) if x not in _DURAN]


_PZ_YAPRAK: dict = {"imza": None, "liste": []}


def pz_yapraklar(yol: Path | None = None) -> list[dict]:

    yol = Path(yol) if yol else PZ_AGAC
    try:
        imza = (str(yol), yol.stat().st_mtime_ns)
    except OSError:
        return []
    if _PZ_YAPRAK["imza"] == imza:
        return _PZ_YAPRAK["liste"]
    try:
        veri = json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    liste = []
    for n in veri if isinstance(veri, list) else (veri.get("data") or []):
        if not n.get("leaf"):
            continue
        ad = str(n.get("displayName") or n.get("name") or "").strip()
        ust = [str(p).strip() for p in (n.get("parentCategories") or [])]
        parca = [p for p in ust if p]
        if not parca or parca[-1] != ad:
            parca.append(ad)
        liste.append({"id": n.get("id"), "ad": ad, "yol": " › ".join(parca),
                      "belirtec": set(jeton(ad)), "yolBelirtec": set(jeton(" ".join(ust)))})
    _PZ_YAPRAK.update(imza=imza, liste=liste)
    return liste


def pz_kategori_oner(ad: str, k: int = 5, yapraklar: list | None = None) -> list[dict]:

    yap = yapraklar if yapraklar is not None else pz_yapraklar()
    kel = jeton(ad)
    if not kel or not yap:
        return []
    sonuc = []
    for y in yap:
        s = 0.0
        ad_k = " ".join(sorted(y["belirtec"]))
        for w in kel:
            if w in y["belirtec"]:
                s += 3
            elif w in ad_k:
                s += 2
            elif w in y["yolBelirtec"]:
                s += 1.5
        if s > 0:
            sonuc.append((s, len(y["belirtec"]), y))
    sonuc.sort(key=lambda t: (-t[0], t[1]))
    return [{"id": y["id"], "ad": y["ad"], "yol": y["yol"], "skor": round(s, 1)} for s, _, y in sonuc[:k]]


_MASTER_INDEKS: dict = {}


def master_oner(ad: str, pazaryeri_sayfa: str, master_yol: Path, k: int = 3) -> list[dict]:

    import math
    import collections
    anahtar = (str(master_yol), pazaryeri_sayfa)
    try:
        imza = Path(master_yol).stat().st_mtime_ns
    except OSError:
        return []
    ind = _MASTER_INDEKS.get(anahtar)
    if not ind or ind["imza"] != imza:
        import openpyxl
        wb = openpyxl.load_workbook(master_yol, read_only=True)
        try:
            if pazaryeri_sayfa not in wb.sheetnames:
                return []
            rows = wb[pazaryeri_sayfa].iter_rows(values_only=True)
            h = list(next(rows))
            ia, ik = h.index("Ürün Adı"), h.index("Kategori")
            veri = [(jeton(r[ia]), str(r[ik]).strip()) for r in rows if r and r[ia] and r[ik]]
        finally:
            wb.close()
        veri = [v for v in veri if v[0] and v[1]]
        if pazaryeri_sayfa == "Trendyol":
            veri = [v for v in veri if v[1].lower() != "anahtar"]
        df = collections.Counter(t for tk, _ in veri for t in set(tk))
        n = len(veri)
        idf = {t: math.log((n + 1) / (c + 1)) + 1 for t, c in df.items()}
        inv = collections.defaultdict(list)
        vec = []
        for i, (tk, _) in enumerate(veri):
            v = {t: idf[t] for t in set(tk)}
            vec.append(v)
            for t in v:
                inv[t].append(i)
        nrm = [math.sqrt(sum(w * w for w in v.values())) or 1 for v in vec]
        ind = {"imza": imza, "veri": veri, "idf": idf, "inv": inv, "vec": vec, "nrm": nrm}
        _MASTER_INDEKS[anahtar] = ind
    sorgu = {t: ind["idf"].get(t, 0) for t in set(jeton(ad)) if t in ind["idf"]}
    if not sorgu:
        return []
    qn = (sum(w * w for w in sorgu.values()) ** 0.5) or 1
    skor = collections.defaultdict(float)
    for t, w in sorgu.items():
        for j in ind["inv"][t]:
            skor[j] += w * ind["vec"][j][t]
    en = sorted(skor.items(), key=lambda x: -x[1] / (ind["nrm"][x[0]] * qn))[:7]
    oy = collections.defaultdict(float)
    for j, s in en:
        oy[ind["veri"][j][1]] += s / (ind["nrm"][j] * qn)
    return [{"ad": a, "oy": round(v, 3)} for a, v in sorted(oy.items(), key=lambda x: -x[1])[:k]]


def _sayi(v):
    try:
        return float(str(v).replace(",", ".").replace("₺", "").strip())
    except (TypeError, ValueError):
        return None


def _resimler(g: dict) -> list[str]:
    return [u.strip() for u in str(g.get("gorsel") or "").split("|") if u.strip()]


def _ortak_eksik(g: dict) -> list[str]:
    e = []
    for alan, ad in (("ad", "ürün adı"), ("barkod", "barkod"), ("fiyat", "satış fiyatı"), ("stok", "stok"),
                     ("aciklama", "ürün açıklaması")):
        if not str(g.get(alan) or "").strip():
            e.append(ad)
    if not _resimler(g):
        e.append("ürün görseli")
    if _sayi(g.get("fiyat")) is not None and _sayi(g.get("fiyat")) <= 0:
        e.append("satış fiyatı > 0 olmalı")
    return e


def pz_yuk(g: dict, marka_id: str | None = None) -> tuple[dict | None, list[str]]:

    e = _ortak_eksik(g)
    pz = g.get("pz") or {}
    if not str(pz.get("kategori") or "").strip():
        e.append("Pazarama kategorisi")
    marka_id = marka_id or pz.get("markaId")
    if not marka_id:
        e.append("Pazarama marka kimliği (marka bulunamadı)")
    attr = []
    for aid, vid in (pz.get("ozellikler") or {}).items():
        if str(vid).strip():
            attr.append({"attributeId": str(aid), "attributeValueId": str(vid)})
    for z in pz.get("zorunlu") or []:
        if not any(a["attributeId"] == str(z.get("id")) for a in attr):
            e.append(f"Pazarama özelliği: {z.get('ad')}")
    if e:
        return None, e
    kod = str(g.get("modelKodu") or g.get("barkod")).strip()
    return {
        "name": str(g["ad"]).strip()[:250], "displayName": str(g["ad"]).strip()[:250],
        "description": re.sub(r"<[^>]+>", " ", str(g["aciklama"])).strip(),
        "brandId": marka_id, "desi": _sayi(g.get("desi")) or 1,
        "code": str(g["barkod"]).strip(), "groupCode": kod,
        "stockCode": str(g.get("stokkodu") or kod).strip(),
        "stockCount": int(_sayi(g.get("stok")) or 0), "vatRate": int(_sayi(g.get("kdv") or 20) or 0),
        "listPrice": _sayi(g["fiyat"]), "salePrice": _sayi(g["fiyat"]),
        "categoryId": str(pz["kategori"]),
        "images": [{"imageurl": u} for u in _resimler(g)],
        "attributes": attr,
    }, []


def hb_yuk(g: dict, merchant_id: str) -> tuple[dict | None, list[str]]:

    e = _ortak_eksik(g)
    hb = g.get("hb") or {}
    if not str(hb.get("kategori") or "").strip():
        e.append("Hepsiburada kategorisi")
    if not str(g.get("marka") or "").strip():
        e.append("marka")
    oz = {k: v for k, v in (hb.get("ozellikler") or {}).items() if str(v).strip()}
    for z in hb.get("zorunlu") or []:
        if z not in oz and z not in ("merchantSku", "Barcode", "UrunAdi", "UrunAciklamasi", "Marka", "tax_vat_rate",
                                     "price", "stock", "kg", "Image1", "Image2", "Image3", "Image4", "Image5"):
            e.append(f"Hepsiburada alanı: {z}")
    if e:
        return None, e
    kod = str(g.get("stokkodu") or g.get("modelKodu") or g.get("barkod")).strip()
    fiyat = f"{_sayi(g['fiyat']):.2f}".replace(".", ",")
    att = {"merchantSku": kod, "Barcode": str(g["barkod"]).strip(), "UrunAdi": str(g["ad"]).strip()[:200],
           "UrunAciklamasi": re.sub(r"<[^>]+>", " ", str(g["aciklama"])).strip(), "Marka": str(g["marka"]).strip(),
           "tax_vat_rate": str(int(_sayi(g.get("kdv") or 20) or 0)), "kg": str(_sayi(g.get("desi")) or 1),
           "price": fiyat, "stock": str(int(_sayi(g.get("stok")) or 0))}
    for i, u in enumerate(_resimler(g)[:5], 1):
        att[f"Image{i}"] = u
    att.update(oz)
    return {"categoryId": int(hb["kategori"]) if str(hb["kategori"]).isdigit() else hb["kategori"],
            "merchant": merchant_id, "attributes": att}, []


def onizle(g: dict, pazaryerleri: list[str], merchant_id: str = "", marka_idleri: dict | None = None) -> dict:

    cikti = {}
    for pz in pazaryerleri:
        if pz not in PAZARYERLERI:
            cikti[pz] = {"hazir": False, "eksik": ["bilinmeyen pazaryeri"], "canli": False}
            continue
        etiket, canli = PAZARYERLERI[pz]
        if pz == "pz":
            _, e = pz_yuk(g, (marka_idleri or {}).get("pz"))
        elif pz == "hb":
            _, e = hb_yuk(g, merchant_id or "MERCHANT")
        elif pz == "ty":
            e = _ortak_eksik(g)
            if not str((g.get("ty") or {}).get("kategori") or "").strip():
                e.append("Trendyol kategorisi")
        else:
            e = _ortak_eksik(g)
        cikti[pz] = {"hazir": not e, "eksik": e, "canli": canli, "etiket": etiket}
    return cikti


def taslak_kaydet(g: dict, pazaryerleri: list[str], dizin: Path | None = None) -> str:

    d = Path(dizin) if dizin else TASLAK_DIZIN
    d.mkdir(parents=True, exist_ok=True)
    ad = re.sub(r"[^0-9A-Za-z_-]", "_", str(g.get("barkod") or "urun"))[:40]
    yol = d / f"{ad}_{time.strftime('%Y%m%d_%H%M%S')}.json"
    kayit = {k: v for k, v in g.items() if k in ("ad", "barkod", "aciklama", "marka", "kdv", "fiyat", "stok", "gorsel",
                                                 "modelKodu", "stokkodu", "desi", "ty", "pz", "hb")}
    kayit["taslakPazaryerleri"] = pazaryerleri
    kayit["zaman"] = time.strftime("%Y-%m-%d %H:%M:%S")
    yol.write_text(json.dumps(kayit, ensure_ascii=False, indent=1), encoding="utf-8")
    return yol.name


def olustur(g: dict, pazaryerleri: list[str], istemci: dict, taslak_dizin: Path | None = None) -> dict:

    sonuc: dict = {}
    kilit = threading.Lock()

    def yaz(pz, durum, mesaj, **ek):
        with kilit:
            sonuc[pz] = {"durum": durum, "mesaj": mesaj, "etiket": PAZARYERLERI.get(pz, (pz,))[0], **ek}

    def is_ty():
        e = _ortak_eksik(g) + ([] if str((g.get("ty") or {}).get("kategori") or "").strip() else ["Trendyol kategorisi"])
        if e:
            return yaz("ty", "eksik", "Eksik: " + ", ".join(e))
        r = istemci["ty"](g)
        if r.get("status") == "ok":
            yaz("ty", "ok", "onaya gönderildi", ref=str(r.get("batchRequestId") or "")[:36])
        else:
            yaz("ty", "hata", str(r.get("hata") or "bilinmeyen hata")[:240])

    def is_pz():
        pz = g.get("pz") or {}
        marka_id = pz.get("markaId") or istemci["pz_marka"](g.get("marka"), pz.get("kategori"))
        yuk, e = pz_yuk(g, marka_id)
        if e:
            return yaz("pz", "eksik", "Eksik: " + ", ".join(e))
        r = istemci["pz_olustur"]([yuk])
        if isinstance(r, dict) and r.get("success") is False:
            return yaz("pz", "hata", str(r.get("userMessage") or r.get("message") or "reddedildi")[:240])
        yaz("pz", "ok", "ürün ekleme isteği iletildi — onay sürecinde", ref=str(yuk["code"]))

    def is_hb():
        mid = istemci["hb_merchant"]()
        kayit, e = hb_yuk(g, mid)
        if e:
            return yaz("hb", "eksik", "Eksik: " + ", ".join(e))
        r = istemci["hb_import"]([kayit])
        tid = str((r.get("data") or {}).get("trackingId") or r.get("trackingId") or "")
        if r.get("success") is False or not tid:
            return yaz("hb", "hata", str(r.get("message") or r.get("hata") or "içe aktarma kabul edilmedi")[:240])
        yaz("hb", "ok", "içe aktarma sıraya alındı — sonuç Hepsiburada panelinde", ref=tid)

    isler = {"ty": is_ty, "pz": is_pz, "hb": is_hb}
    taslaklar = [p for p in pazaryerleri if p in PAZARYERLERI and p not in isler]
    kanal = [p for p in pazaryerleri if p in isler]

    def guvenli(pz):
        try:
            isler[pz]()
        except Exception as ex:
            _sessiz(ex)
            yaz(pz, "hata", f"{type(ex).__name__}: {str(ex)[:200]}")

    ts = [threading.Thread(target=guvenli, args=(p,), name=f"urun-yarat-{p}") for p in kanal]
    for t in ts:
        t.start()
    for t in ts:
        t.join(180)
    if taslaklar:
        e = _ortak_eksik(g)
        if e:
            for p in taslaklar:
                yaz(p, "eksik", "Eksik: " + ", ".join(e))
        else:
            ad = taslak_kaydet(g, taslaklar, taslak_dizin)
            for p in taslaklar:
                yaz(p, "taslak", "canlı gönderim ucu henüz yok — taslak kaydedildi", ref=ad)
    for p in pazaryerleri:
        if p not in PAZARYERLERI:
            yaz(p, "hata", "bilinmeyen pazaryeri")
    return sonuc
