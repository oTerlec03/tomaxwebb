from __future__ import annotations

import calendar
import datetime as _dt
import hashlib
import io
import json
import math
import re
import time
import unicodedata
import uuid

try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    try:
        from hata_log import sessiz as _sessiz
    except ImportError:
        def _sessiz(hata=None, derinlik=1):
            return None

TABAN = "https://apigw.trendyol.com/checkout-promotioncoupon-promotionscbff-service"
AY_ADLARI = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım",
             "Aralık"]
AD_ONEK = "NETTO NET! - "

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
SIPARIS_LIMITI = 1000000
UYGULAMA_LIMITI = 10
KADEME_AZAMI = 50
ORNEK_ADET = 20


B_ID = "Trendyol Ürün ID"
B_AD = "Ürün Bilgisi"
B_MARKA = "Marka"
B_RENK = "Renk"
B_BARKOD = "Barkod"
B_MODEL = "Model Kodu"
B_FIYAT = "Güncel Satış Fiyatı"
B_BUYBOX = "Buybox"
B_DAHIL = "Kampayaya Dahil Edilsin Mi?"
SAYFA = "Ürünler"


NEDENLER = ("marka", "donem", "varyant_donem", "fiyat_yok", "kar_bilinmiyor", "kar_yok", "kar_kapisi",
            "varyant_disarida")


_KAPALI_DURUM = ("CANCEL", "IPTAL", "EXPIRE", "FINISH", "ENDED", "COMPLETE", "BITTI", "SONA")
_KAPALI_OLUMSUZ = ("NOT", "NON", "NO")
SAAT_PAYI_DK = 2


class PromoYetkisiz(RuntimeError):


    def __init__(self, mesaj, durum=None, metin=""):
        super().__init__(mesaj)
        self.durum = durum
        self.metin = metin


class PromoHata(RuntimeError):


    def __init__(self, mesaj, durum=None, metin="", ag=False):
        super().__init__(mesaj)
        self.durum = durum
        self.metin = metin
        self.ag = ag


def _tr_norm(s) -> str:

    if s is None:
        return ""
    t = unicodedata.normalize("NFC", str(s))
    t = t.replace("İ", "i").replace("I", "i").replace("ı", "i")
    t = t.casefold().replace("̇", "")
    return " ".join(t.split())


def _bk(x) -> str:

    if x is None:
        return ""
    if isinstance(x, float) and x.is_integer():
        x = int(x)
    return str(x).strip().upper()


def _int_or_none(x):
    if x is None or isinstance(x, bool):
        return None
    try:
        if isinstance(x, float):
            return int(x) if x.is_integer() else None
        s = str(x).strip()
        if not s:
            return None
        return int(float(s)) if re.fullmatch(r"\d+(\.0+)?", s) else None
    except (TypeError, ValueError):
        return None


def _sayi(x, ad):

    if isinstance(x, bool):
        raise ValueError(f"{ad} sayı olmalı")
    try:
        v = float(x)
    except (TypeError, ValueError):
        raise ValueError(f"{ad} sayı olmalı") from None
    if math.isnan(v) or math.isinf(v):
        raise ValueError(f"{ad} sayı olmalı")
    return v


def _yuzde_norm(y):

    v = round(float(y), 2)
    return int(v) if v.is_integer() else v


def _yuzde_metin(y) -> str:

    v = _yuzde_norm(y)
    if isinstance(v, int):
        return str(v)
    return ("%.2f" % v).rstrip("0").rstrip(".").replace(".", ",")


def _simdi(simdi=None) -> _dt.datetime:
    if simdi is None:
        return _dt.datetime.now()
    if callable(simdi):
        return _simdi(simdi())
    if isinstance(simdi, (int, float)) and not isinstance(simdi, bool):
        return _dt.datetime.fromtimestamp(simdi)
    return simdi


_TZ_EK = re.compile(r"(?:[.,]\d+)?\s*(Z|[+-]\d{2}(?::?\d{2})?)\s*", re.I)


def _tarih_coz(x):

    if x is None or isinstance(x, bool):
        return None
    try:
        if isinstance(x, (int, float)):
            v = float(x)
            return _dt.datetime.fromtimestamp(v / 1000.0 if v > 1e11 else v)
        s = str(x).strip()
        if not s:
            return None
        if re.fullmatch(r"\d{9,13}(?:\.\d+)?", s):
            return _tarih_coz(float(s))
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?", s)
        if not m:
            return None
        y, a, g = int(m.group(1)), int(m.group(2)), int(m.group(3))
        d = _dt.datetime(y, a, g, int(m.group(4) or 0), int(m.group(5) or 0), int(m.group(6) or 0))
        t = _TZ_EK.fullmatch(s[m.end():]) if m.group(4) is not None else None
        if t:
            ek = t.group(1).upper()
            rk = ek[1:].replace(":", "")
            fark = _dt.timedelta(0) if ek == "Z" else _dt.timedelta(hours=int(rk[:2]), minutes=int(rk[2:4] or 0))
            d = d.replace(tzinfo=_dt.timezone(-fark if ek.startswith("-") else fark)).astimezone().replace(tzinfo=None)
        return d
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _cagir(fn, *a):

    if fn is None:
        return
    try:
        fn(*a)
    except Exception as _e:
        _sessiz(_e)


class PromoHttp:


    def __init__(self, token_fn, istemci=None, zaman_asimi=60):
        self.token_fn = token_fn
        self.zaman_asimi = zaman_asimi
        self._istemci = istemci
        self._kendi = istemci is None

    def _c(self):
        if self._istemci is None:
            import httpx
            self._istemci = httpx.Client(timeout=self.zaman_asimi)
        return self._istemci

    def kapat(self):
        if self._kendi and self._istemci is not None:
            try:
                self._istemci.close()
            except Exception as _e:
                _sessiz(_e)
            self._istemci = None

    @staticmethod
    def _basliklar(tok: str) -> dict:
        return {"authorization": "Bearer " + tok,
                "accept": "application/json, text/plain, */*",
                "x-agentname": "Promotion Seller Center Micro Frontend",
                "x-applicationid": "1",
                "x-storefrontid": "1",
                "x-culture": "tr-TR",


                "accept-language": "tr-TR,tr;q=0.9",
                "x-correlationid": str(uuid.uuid4())}

    @staticmethod
    def _metin(r) -> str:
        try:
            return str(r.text or "")
        except Exception:
            return ""

    def _istek(self, yontem: str, yol: str, **kw):
        url = TABAN + yol
        tazelendi = False
        tok = self.token_fn() or ""
        if not tok:
            tazelendi = True
            tok = self.token_fn(force=True) or ""
            if not tok:
                raise PromoYetkisiz("TY panel oturumu yok (auth_token)")
        while True:
            try:
                if yontem == "GET":
                    r = self._c().get(url, headers=self._basliklar(tok), **kw)
                else:
                    r = self._c().post(url, headers=self._basliklar(tok), **kw)
            except Exception as e:
                raise PromoHata(f"{yontem} {yol} → ağ hatası: {type(e).__name__}: {e}", ag=True) from e
            kod = int(getattr(r, "status_code", 0) or 0)
            if kod in (401, 403) and not tazelendi:
                tazelendi = True
                try:
                    tok2 = self.token_fn(force=True) or ""
                except Exception as _e:
                    _sessiz(_e)
                    tok2 = ""
                if tok2:
                    tok = tok2
                    continue
            if kod in (401, 403):
                m = self._metin(r)
                raise PromoYetkisiz(f"{yol} → {kod}: {m[:200]}", durum=kod, metin=m)
            if not 200 <= kod < 300:
                m = self._metin(r)
                raise PromoHata(f"{yol} → {kod}: {m[:200]}", durum=kod, metin=m)
            return r

    def get(self, yol, params=None):
        return self._istek("GET", yol, params=params or {})

    def post_json(self, yol, govde):
        return self._istek("POST", yol, json=govde)

    def post_dosya(self, yol, alan, dosya_adi, bayt, mime):
        return self._istek("POST", yol, files={alan: (dosya_adi, bayt, mime)})


def _json(r, yol=""):
    try:
        t = r.text if hasattr(r, "text") else ""
        if t is not None and not str(t).strip():
            return {}
        return r.json()
    except Exception as e:
        raise PromoHata(f"{yol} → JSON çözülemedi: {type(e).__name__}") from e


def excel_indir(http) -> bytes:

    r = http.get("/excel-products")
    b = getattr(r, "content", None) or b""
    if not b.startswith(b"PK"):
        raise PromoHata(f"/excel-products xlsx dönmedi ({len(b)} bayt)", durum=getattr(r, "status_code", None))
    return b


def fiyat_coz(metin):

    if metin is None or isinstance(metin, bool):
        return None
    if isinstance(metin, (int, float)):
        v = float(metin)
        return None if (math.isnan(v) or math.isinf(v)) else v
    s = re.sub(r"[^\d.,\-]", "", str(metin))
    if not s or not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(".", "").replace(",", ".") if s.count(",") == 1 else s.replace(",", "")
    elif "." in s and re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        v = float(s)
    except ValueError:
        return None
    return None if (math.isnan(v) or math.isinf(v)) else v


def _basliklar_bul(satir) -> dict:

    hedef = {"id": B_ID, "ad": B_AD, "marka": B_MARKA, "renk": B_RENK, "barkod": B_BARKOD, "model": B_MODEL,
             "fiyat": B_FIYAT, "buybox": B_BUYBOX}
    ters = {_tr_norm(v): k for k, v in hedef.items()}
    ix = {}
    for i, h in enumerate(satir):
        n = _tr_norm(h)
        if not n:
            continue
        if n in ters and ters[n] not in ix:
            ix[ters[n]] = i
        elif "dahil" not in ix and (n.startswith("kampayaya dahil") or n.startswith("kampanyaya dahil")):
            ix["dahil"] = i
    eksik = [hedef.get(k, B_DAHIL) for k in ("id", "barkod", "fiyat", "dahil") if k not in ix]
    if eksik:
        if any(_tr_norm(h) in ("trendyol product id", "include in promotion?") for h in satir):

            raise PromoHata("Trendyol Excel'i İngilizce döndü (dil başlığı) — Türkçe başlık bekleniyor, plan kurulmadı: "
                            + ", ".join(eksik))
        raise PromoHata("Excel başlığı bulunamadı: " + ", ".join(eksik))
    return ix


def _sayfa_sec(wb):
    for ws in wb.worksheets:
        if _tr_norm(ws.title) == _tr_norm(SAYFA):
            return ws
    return wb.worksheets[0]


def excel_oku(bayt) -> list:

    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(bayt), read_only=True, data_only=True)
    try:
        ws = _sayfa_sec(wb)
        satirlar = ws.iter_rows(values_only=True)
        bas = next(satirlar, None)
        if bas is None:
            raise PromoHata("Excel boş")
        ix = _basliklar_bul(bas)

        def al(row, k):
            i = ix.get(k)
            return row[i] if i is not None and i < len(row) else None

        def metin(v):
            if v is None:
                return ""
            if isinstance(v, float) and v.is_integer():
                v = int(v)
            return str(v).strip()

        cikti = []
        for row in satirlar:
            if not row:
                continue
            cid = _int_or_none(al(row, "id"))
            bk = metin(al(row, "barkod"))
            if cid is None or not bk:
                continue
            cikti.append({"contentId": cid, "ad": metin(al(row, "ad")), "marka": metin(al(row, "marka")),
                          "renk": metin(al(row, "renk")), "barkod": bk, "modelKodu": metin(al(row, "model")),
                          "fiyat": fiyat_coz(al(row, "fiyat")), "buybox": metin(al(row, "buybox")),
                          "dahil": metin(al(row, "dahil"))})
        return cikti
    finally:
        try:
            wb.close()
        except Exception as _e:
            _sessiz(_e)


def excel_evet_yaz(bayt, barkodlar) -> bytes:

    import openpyxl
    hedef = {_bk(b) for b in (barkodlar or []) if _bk(b)}
    wb = openpyxl.load_workbook(io.BytesIO(bayt))
    ws = _sayfa_sec(wb)
    bas = [c.value for c in ws[1]]
    ix = _basliklar_bul(bas)
    kb, kd = ix["barkod"] + 1, ix["dahil"] + 1
    for r in range(2, ws.max_row + 1):
        bk = _bk(ws.cell(r, kb).value)
        if not bk:
            continue
        yeni = "Evet" if bk in hedef else "Hayır"
        c = ws.cell(r, kd)
        if c.value != yeni:
            c.value = yeni
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def excel_dogrula(http, bayt, dosya_adi) -> dict:

    r = http.post_dosya("/verify-products-excel", "file", dosya_adi, bayt, XLSX_MIME)
    j = _json(r, "/verify-products-excel")
    if not isinstance(j, dict):
        raise PromoHata("/verify-products-excel beklenmeyen cevap: " + PromoHttp._metin(r)[:200])

    def idler(x):
        out = []
        for v in (x or []):
            i = _int_or_none(v)
            if i is not None:
                out.append(i)
        return out
    return {"excelId": j.get("excelId"), "fileName": j.get("fileName"),
            "valid": idler(j.get("validContentIds")), "invalid": idler(j.get("invalidContentIds"))}


def sonraki_ay(simdi=None):

    s = _simdi(simdi)
    return (s.year + 1, 1) if s.month == 12 else (s.year, s.month + 1)


def ay_adi(ay) -> str:
    a = int(ay)
    if not 1 <= a <= 12:
        raise ValueError(f"ay 1–12 olmalı: {ay}")
    return AY_ADLARI[a - 1]


def baslangic_tarihi(simdi=None) -> str:

    s = _simdi(simdi).replace(minute=0, second=0, microsecond=0) + _dt.timedelta(hours=1)
    return s.strftime("%Y-%m-%dT%H:00:00.000")


def bitis_tarihi(yil, ay) -> str:

    y, a = int(yil), int(ay)
    ay_adi(a)
    g = calendar.monthrange(y, a)[1]
    return f"{y:04d}-{a:02d}-{g:02d}T23:00:00.000"


def indirim_adi(yil, ay, yuzde) -> str:
    return f"{AD_ONEK}{ay_adi(ay)} %{_yuzde_metin(yuzde)}"


def _dt_coz(x):

    if isinstance(x, _dt.datetime):
        return x.astimezone().replace(tzinfo=None) if x.tzinfo is not None else x
    return _tarih_coz(x)


def _iso(d) -> str:
    return d.strftime("%Y-%m-%dT%H:%M:%S.000")


def _tarih_metin(d) -> str:
    return d.strftime("%d.%m.%Y %H:%M")


_EK_BIRLER = {1: "de", 2: "de", 3: "te", 4: "te", 5: "te", 6: "da", 7: "de", 8: "de", 9: "da"}
_EK_ONLAR = {1: "da", 2: "de", 3: "da", 4: "ta", 5: "de"}


def _saat_eki(d) -> str:
    n = d.minute or d.hour
    if n == 0:
        return "da"
    return _EK_BIRLER[n % 10] if n % 10 else _EK_ONLAR[n // 10]


def _tam_saat_yukari(d):

    t = d.replace(minute=0, second=0, microsecond=0)
    return t if t == d else t + _dt.timedelta(hours=1)


def _grup_bitis_ham(g):

    return g["bitis"] if "bitis" in g else g.get("endDate")


def _grup_baslangic_ham(g):

    return g["baslangic"] if "baslangic" in g else g.get("startDate")


def onceki_netto_bitisi(digerAy_gruplari, hedef_bitis, simdi=None):

    s = _simdi(simdi)
    hb = _dt_coz(hedef_bitis)
    if hb is None:
        raise ValueError(f"hedef bitiş okunamadı: {hedef_bitis!r}")
    bilinen, kapsayan, bilinmeyen = [], [], []
    for g in digerAy_gruplari or []:
        if not isinstance(g, dict) or _kapali_mi(g):
            continue
        ad = str(g.get("ad") or g.get("name") or "")
        bs = _dt_coz(_grup_baslangic_ham(g))
        if bs is not None and bs >= hb:
            continue
        bt = _dt_coz(_grup_bitis_ham(g))
        if bt is None:
            bilinmeyen.append({"ad": ad, "bitis": None, "bilinmeyen": True})
            continue
        if bt <= s:
            continue
        if bt >= hb:
            kapsayan.append({"ad": ad, "baslangic": _iso(bs) if bs is not None else None, "bitis": _iso(bt),
                             "kapsar": True})
            continue
        bilinen.append((bt, ad))
    bilinen.sort(key=lambda t: t[1])
    bilinen.sort(key=lambda t: t[0], reverse=True)
    return (bilinen[0][0] if bilinen else None,
            [{"ad": ad, "bitis": _iso(bt)} for bt, ad in bilinen] + kapsayan + bilinmeyen)


def _kapsayan_metin(liste) -> str:

    kap = [x for x in liste or [] if isinstance(x, dict) and x.get("kapsar")]

    def tek(x):
        bs, bt = _dt_coz(x.get("baslangic")), _dt_coz(x.get("bitis"))
        return (f"{x.get('ad') or '?'} · " + (_tarih_metin(bs) if bs is not None else "başlangıcı okunamadı") + " → "
                + (_tarih_metin(bt) if bt is not None else "?"))
    return "; ".join(tek(x) for x in kap[:2]) + (" …" if len(kap) > 2 else "")


def ertelenmis_baslangic(onceki_bitis=None, simdi=None) -> str:

    normal = baslangic_tarihi(simdi)
    if onceki_bitis is None:
        return normal
    ob = _dt_coz(onceki_bitis)
    if ob is None:
        raise ValueError(f"önceki NETTO bitişi okunamadı: {onceki_bitis!r}")
    t = _tam_saat_yukari(ob)
    return t.strftime("%Y-%m-%dT%H:00:00.000") if t > _tarih_coz(normal) else normal


def cakisan_diger_gruplar(gruplar, baslangic, bitis=None) -> list:

    b, e = _dt_coz(baslangic), (_dt_coz(bitis) if bitis is not None else None)
    out = []
    for g in gruplar or []:
        if not isinstance(g, dict):
            continue
        if e is not None:
            bs = _dt_coz(_grup_baslangic_ham(g))
            if bs is not None and bs >= e:
                continue
        bt = _dt_coz(_grup_bitis_ham(g))
        if b is None or bt is None or bt > b:
            out.append(g)
    return out


def _onceki_liste(onceki) -> list:
    out = []
    for x in onceki or []:
        if not isinstance(x, dict):
            continue
        bt = _dt_coz(x.get("bitis"))
        d = {"ad": str(x.get("ad") or ""), "bitis": _iso(bt) if bt is not None else None}
        if bt is None:
            d["bilinmeyen"] = True
        if x.get("kapsar"):
            bs = _dt_coz(x.get("baslangic"))
            d["baslangic"], d["kapsar"] = (_iso(bs) if bs is not None else None), True
        out.append(d)
    return out[:20]


def _erteleme_nedeni(onceki_bitis, onceki_liste) -> str:

    ob = _dt_coz(onceki_bitis).replace(microsecond=0)
    adlar = [x["ad"] for x in onceki_liste if x.get("ad") and x.get("bitis") and _dt_coz(x["bitis"]) == ob]
    ad = (adlar[0] + (f" ve {len(adlar) - 1} diğeri" if len(adlar) > 1 else "")) if adlar else ""
    return "önceki NETTO" + (f" ({ad})" if ad else "") + f" {_tarih_metin(ob)}'{_saat_eki(ob)} bitince"


def kademeler(ust=18, alt=9, adim=1) -> list:

    u, a, d = _sayi(ust, "üst %"), _sayi(alt, "alt %"), _sayi(adim, "adım")
    if not 0 < a:
        raise ValueError("alt % 0'dan büyük olmalı")
    if not a <= u:
        raise ValueError("alt %, üst %'den büyük olamaz")
    if not u <= 50:
        raise ValueError("üst % en fazla 50 olabilir")
    if not d > 0:
        raise ValueError("adım 0'dan büyük olmalı")
    if (u - a) / d + 1 > KADEME_AZAMI + 1e-9:
        raise ValueError(f"en fazla {KADEME_AZAMI} dilim (her dilim ayrı TY indirimi)")
    vals, i = [], 0
    while True:
        v = round(u - i * d, 2)
        if v < a - 1e-9:
            break
        vals.append(_yuzde_norm(v))
        i += 1
    if vals[-1] > a + 1e-9:
        vals.append(_yuzde_norm(a))
    if len(vals) > KADEME_AZAMI:
        raise ValueError(f"en fazla {KADEME_AZAMI} dilim (her dilim ayrı TY indirimi)")
    return vals


def marka_listesi(urunler) -> list:

    gr = {}
    for u in urunler or []:
        m = (u.get("marka") or "").strip()
        n = _tr_norm(m)
        g = gr.setdefault(n, {"adet": 0, "yazim": {}})
        g["adet"] += 1
        g["yazim"][m] = g["yazim"].get(m, 0) + 1
    out = [{"marka": max(g["yazim"].items(), key=lambda kv: (kv[1], kv[0]))[0], "adet": g["adet"]}
           for g in gr.values()]
    out.sort(key=lambda x: (-x["adet"], _tr_norm(x["marka"])))
    return out


def _kar(kar_fn, bk, fiyat, yuzde, hata: dict):

    try:
        v = kar_fn(bk, fiyat, yuzde)
    except Exception as e:
        _sessiz(e)
        hata["adet"] += 1
        if hata["ornek"] is None:
            hata["ornek"] = f"{type(e).__name__}: {e}"[:200]
        return None
    if v is None or isinstance(v, bool):
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return None if (math.isnan(v) or math.isinf(v)) else v


def _ozet_urun(u, **ek) -> dict:
    d = {"contentId": u.get("contentId"), "barkod": u.get("barkod"), "ad": u.get("ad"), "marka": u.get("marka"),
         "modelKodu": u.get("modelKodu"), "fiyat": u.get("fiyat")}
    d.update(ek)
    return d


def _imza(yil, ay, baslangic, bitis, dilimler) -> str:
    veri = {"yil": yil, "ay": ay, "baslangic": baslangic, "bitis": bitis,
            "kademeler": [(dl["yuzde"], sorted(x["contentId"] for x in dl["urunler"])) for dl in dilimler]}
    return hashlib.sha256(json.dumps(veri, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def _varyant_birlestir(tum, dilim_urun, kad, kar_fn, min_kar, karhata, dis) -> None:

    uyeler: dict = {}
    for u in tum:
        mk = _bk(u.get("modelKodu"))
        if mk:
            uyeler.setdefault(mk, []).append(_bk(u.get("barkod")))
    yer = {}
    for d, lst in enumerate(dilim_urun):
        for x in lst:
            yer[_bk(x.get("barkod"))] = (d, x)

    def disari(bks):
        for b in bks:
            d, x = yer.pop(b)
            dilim_urun[d].remove(x)
            dis("varyant_disarida", x, kar0=x.get("kar0"), marj=x.get("marj"), modelKodu=x.get("modelKodu"))

    for mk, bks in uyeler.items():
        if len(bks) < 2:
            continue
        icerde = [b for b in bks if b in yer]
        if not icerde:
            continue
        if len(icerde) < len(bks):
            disari(icerde)
            continue
        dmax = max(yer[b][0] for b in icerde)
        tasinan = []
        for b in icerde:
            d, x = yer[b]
            if d == dmax:
                continue
            kar_d = _kar(kar_fn, x.get("barkod"), x.get("fiyat"), kad[dmax], karhata)
            if kar_d is None or kar_d < min_kar:
                tasinan = None
                break
            tasinan.append((b, d, x, kar_d))
        if tasinan is None:
            disari(icerde)
            continue
        for b, d, x, kar_d in tasinan:
            dilim_urun[d].remove(x)
            x.update(yuzde=kad[dmax], kar=round(kar_d, 2), inen=True, varyant=True)
            dilim_urun[dmax].append(x)
            yer[b] = (dmax, x)
    for lst in dilim_urun:
        lst.sort(key=lambda x: (-(x.get("marj") or 0), _bk(x.get("barkod"))))


EK_AZAMI = 50
_EK_NEDENLER = ("kar_bilinmiyor", "kar_yok", "kar_kapisi", "varyant_disarida")


def _ek_haritasi(ek_indirim, tum) -> dict:

    if ek_indirim is None:
        return {}
    if not isinstance(ek_indirim, dict):
        raise ValueError("ek indirim {barkod: yüzde} sözlüğü olmalı")
    ham: dict = {}
    for b, y in ek_indirim.items():
        bk = _bk(b)
        if not bk or y is None:
            continue
        v = _sayi(y, "ek indirim %")
        if v == 0:
            continue
        if not 0 < v < EK_AZAMI:
            raise ValueError(f"ek indirim % 0 – {EK_AZAMI} arası olmalı ({bk}: {y})")
        ham[bk] = max(ham.get(bk, 0), _yuzde_norm(v))
    if not ham:
        return {}
    model_ek: dict = {}
    for u in tum:
        bk, mk = _bk(u.get("barkod")), _bk(u.get("modelKodu"))
        if mk and bk in ham:
            model_ek[mk] = max(model_ek.get(mk, 0), ham[bk])
    out: dict = {}
    for u in tum:
        bk, mk = _bk(u.get("barkod")), _bk(u.get("modelKodu"))
        e = max(ham.get(bk, 0), model_ek.get(mk, 0) if mk else 0)
        if e > 0:
            out[bk] = e
    return out


def plan_hazirla(urunler, donem_barkodlari, kar_fn, ayar, diger_promosyonlar=None, simdi=None, onceki_bitis=None,
                 onceki=None, ek_indirim=None) -> dict:

    ayar = dict(ayar or {})
    ust = ayar.get("ust") if ayar.get("ust") is not None else 18
    alt = ayar.get("alt") if ayar.get("alt") is not None else 9
    adim = ayar.get("adim") if ayar.get("adim") is not None else 1
    kad = kademeler(ust, alt, adim)
    min_kar = _sayi(ayar.get("min_kar_tl") if ayar.get("min_kar_tl") is not None else 0.0, "min. kâr")
    markalar = ayar.get("markalar")
    if markalar is not None:
        markalar = [str(m) for m in markalar if m is not None]
    s = _simdi(simdi)
    if ayar.get("yil") is not None and ayar.get("ay") is not None:
        yil, ay = int(ayar["yil"]), int(ayar["ay"])
        ay_adi(ay)
    else:
        yil, ay = sonraki_ay(s)
    kapsayan = _kapsayan_metin(onceki)
    if kapsayan:
        raise ValueError(f"{ay_adi(ay)} NETTO'su kurulamaz: daha ileri bir ayın NETTO NET! indirimi bu dönemi kapsıyor "
                         f"({kapsayan}) — aynı ürün iki Net İndirime girerdi. Program indirimi bitirmez/iptal etmez; "
                         "Trendyol panelinden kontrol et.")
    baslangic, bitis = ertelenmis_baslangic(onceki_bitis, s), bitis_tarihi(yil, ay)
    ertelendi = baslangic != baslangic_tarihi(s)
    onceki_liste = _onceki_liste(onceki)
    if _tarih_coz(bitis) <= _tarih_coz(baslangic):
        raise ValueError(f"bitiş ({bitis}) başlangıçtan ({baslangic}) önce — ay seçimini kontrol et"
                         + (" (başlangıç önceki NETTO'nun bitişine ertelendi)" if ertelendi else ""))

    marka_set = {_tr_norm(m) for m in markalar} if markalar is not None else None
    donem = {_bk(b) for b in (donem_barkodlari or []) if _bk(b)}


    tum, gorulen = [], set()
    for u in urunler or []:
        bk = _bk(u.get("barkod"))
        cid = _int_or_none(u.get("contentId"))
        if not bk or cid is None or bk in gorulen:
            continue
        gorulen.add(bk)
        tum.append(dict(u, contentId=cid))

    donem_model = {_bk(u.get("modelKodu")) for u in tum if _bk(u.get("barkod")) in donem and _bk(u.get("modelKodu"))}


    ek_urun = _ek_haritasi(ek_indirim, tum)

    def kar_ek(bk, fiyat, yuzde=0):
        return kar_fn(bk, fiyat, yuzde + ek_urun.get(_bk(bk), 0))

    disarida = {n: 0 for n in NEDENLER}
    ornek = {n: [] for n in NEDENLER}
    karhata = {"adet": 0, "ornek": None}

    def dis(neden, u, **ek):
        disarida[neden] += 1
        if len(ornek[neden]) < ORNEK_ADET:
            e = ek_urun.get(_bk(u.get("barkod")))
            if e and neden in _EK_NEDENLER:
                ek["ekYuzde"] = e
            ornek[neden].append(_ozet_urun(u, **ek))

    havuz, ek_havuz, ek_yz, aday = 0, 0, set(), []
    for u in tum:
        bk = _bk(u.get("barkod"))
        if marka_set is not None and _tr_norm(u.get("marka")) not in marka_set:
            dis("marka", u)
            continue
        if bk in donem:
            dis("donem", u)
            continue
        mk = _bk(u.get("modelKodu"))
        if mk and mk in donem_model:
            dis("varyant_donem", u)
            continue
        havuz += 1
        if bk in ek_urun:
            ek_havuz += 1
            ek_yz.add(ek_urun[bk])
        f = u.get("fiyat")
        try:
            f = float(f) if f is not None and not isinstance(f, bool) else None
        except (TypeError, ValueError):
            f = None
        if f is None or math.isnan(f) or f <= 0:
            dis("fiyat_yok", u)
            continue
        k0 = _kar(kar_ek, u.get("barkod"), f, 0, karhata)
        if k0 is None:
            dis("kar_bilinmiyor", u)
            continue
        if k0 < min_kar:
            dis("kar_yok", u, kar0=round(k0, 2))
            continue
        aday.append((u, f, k0, k0 / f))


    aday.sort(key=lambda t: (-t[3], _bk(t[0].get("barkod"))))
    n, k = len(aday), len(kad)
    dilim_urun = [[] for _ in kad]
    for r, (u, f, k0, marj) in enumerate(aday):
        hedef = min(k - 1, r * k // n)
        d, kar_d = hedef, None
        while d < k:
            kar_d = _kar(kar_ek, u.get("barkod"), f, kad[d], karhata)
            if kar_d is not None and kar_d >= min_kar:
                break
            d += 1
        if d >= k:
            dis("kar_kapisi", u, kar0=round(k0, 2), marj=round(marj, 4),
                enAltKar=(round(kar_d, 2) if kar_d is not None else None))
            continue
        dilim_urun[d].append({"contentId": u["contentId"], "barkod": u.get("barkod"), "ad": u.get("ad"),
                              "marka": u.get("marka"), "modelKodu": u.get("modelKodu"), "fiyat": f,
                              "kar0": round(k0, 2), "marj": round(marj, 4), "yuzde": kad[d],
                              "kar": round(kar_d, 2), "inen": d != hedef})
        if _bk(u.get("barkod")) in ek_urun:
            dilim_urun[d][-1]["ekYuzde"] = ek_urun[_bk(u.get("barkod"))]

    _varyant_birlestir(tum, dilim_urun, kad, kar_ek, min_kar, karhata, dis)

    dilimler = []
    for y, lst in zip(kad, dilim_urun):
        if not lst:
            continue
        dilimler.append({"yuzde": y, "ad": indirim_adi(yil, ay, y), "adet": len(lst),
                         "ortMarj": round(sum(x["marj"] for x in lst) / len(lst), 4),
                         "enDusukKar": round(min(x["kar"] for x in lst), 2),
                         "urunler": lst})


    diger = {}
    for cid, v in (diger_promosyonlar or {}).items():
        i = _int_or_none(cid)
        if i is not None and isinstance(v, dict):
            diger[i] = v
    risk = {"adet": 0, "ornek": []}
    if diger:
        for dl in dilimler:
            for x in dl["urunler"]:
                o = diger.get(x["contentId"])
                if not o:
                    continue
                try:
                    ek = float(o.get("ek_yuzde") or 0)
                except (TypeError, ValueError):
                    continue
                kb = _kar(kar_ek, x["barkod"], x["fiyat"], x["yuzde"] + ek, karhata)
                if kb is not None and kb < 0:
                    risk["adet"] += 1
                    if len(risk["ornek"]) < ORNEK_ADET:
                        risk["ornek"].append({"contentId": x["contentId"], "barkod": x["barkod"], "ad": x["ad"],
                                              "yuzde": x["yuzde"], "digerAd": o.get("ad"), "ekYuzde": ek,
                                              "birlesikKar": round(kb, 2)})

    dahil = sum(dl["adet"] for dl in dilimler)
    ozet = {"havuz": havuz, "dahil": dahil, "indirimSayisi": len(dilimler), "toplamUrun": len(urunler or []),
            "siralanan": n, "karHata": karhata["ornek"]}
    if ek_urun:
        ozet.update(ekHavuz=ek_havuz,
                    ekDahil=sum(1 for dl in dilimler for x in dl["urunler"] if x.get("ekYuzde")),
                    ekYuzdeler=sorted(ek_yz))
    return {"yil": yil, "ay": ay, "ayAdi": ay_adi(ay), "baslangic": baslangic, "bitis": bitis,
            "baslangicErtelendi": ertelendi,
            "baslangicNeden": _erteleme_nedeni(onceki_bitis, onceki_liste) if ertelendi else None,
            "oncekiNetto": onceki_liste,
            "ayar": {"ust": _yuzde_norm(_sayi(ust, "üst %")), "alt": _yuzde_norm(_sayi(alt, "alt %")),
                     "adim": _yuzde_norm(_sayi(adim, "adım")), "min_kar_tl": min_kar, "markalar": markalar,
                     "yil": yil, "ay": ay},
            "kademeler": dilimler,
            "disarida": disarida,
            "disaridaOrnek": ornek,
            "birlesikRisk": risk,
            "ozet": ozet,
            "markalar": marka_listesi(tum),
            "imza": _imza(yil, ay, baslangic, bitis, dilimler)}


def govde_olustur(ad, yuzde, content_ids, baslangic, bitis) -> dict:

    if not str(ad or "").strip():
        raise ValueError("indirim adı boş")
    y = _yuzde_norm(_sayi(yuzde, "yüzde"))
    if not 0 < y <= 100:
        raise ValueError(f"yüzde aralık dışı: {yuzde}")
    ids = []
    for c in content_ids or []:
        i = _int_or_none(c)
        if i is None:
            raise ValueError(f"geçersiz contentId: {c!r}")
        ids.append(i)
    if not ids:
        raise ValueError("ürün listesi boş")
    for t in (baslangic, bitis):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.000", str(t or "")):
            raise ValueError(f"tarih biçimi YYYY-MM-DDTHH:MM:SS.000 olmalı: {t!r}")
    return {"awardCondition": {"contentIds": []},
            "discountType": "PERCENTAGE_DISCOUNT_OVER_AMOUNT",
            "awardType": "PERCENTAGE",
            "selectionConditionOver": "AMOUNT",
            "name": str(ad),
            "promotionGroupItems": [{"awardValue": y, "awardQuantity": 0, "conditionOverValue": 0,
                                     "maxOrderCount": SIPARIS_LIMITI, "awardApplyLimit": UYGULAMA_LIMITI}],
            "requestBy": "Promotion Seller Center UI",
            "startDate": baslangic,
            "endDate": bitis,
            "condition": {"brandIds": [], "categoryIds": [], "contentIds": ids,
                          "standaloneStorefrontIds": None, "userSegments": []},
            "storeFrontId": 1,
            "corporateSeller": False,
            "usableForAZChannel": False,
            "postOrder": {"isPartiallyRefundable": True},
            "isPermittedToVisible": False,
            "isCrossBorderEligible": False}


def _baslik(r, ad):
    h = getattr(r, "headers", None) or {}
    try:
        v = h.get(ad)
        if v is None:
            for k, vv in dict(h).items():
                if str(k).lower() == ad:
                    v = vv
                    break
        return _int_or_none(v)
    except Exception as _e:
        _sessiz(_e)
        return None


def indirimleri_listele(http, sayfa_boyutu=50, en_cok_sayfa=20) -> list:

    out = []
    sayfa = 1
    while True:
        if sayfa > en_cok_sayfa:
            raise PromoHata(f"/promotion-groups {en_cok_sayfa} sayfayı aştı — indirim listesi eksik kalır")
        r = http.get("/promotion-groups", params={"page": sayfa, "pageSize": sayfa_boyutu, "status": "",
                                                  "storefrontIds": 1})
        j = _json(r, "/promotion-groups")
        if isinstance(j, list):
            grs = j
        elif isinstance(j, dict) and "promotionGroups" in j and isinstance(j["promotionGroups"], (list, type(None))):
            grs = j["promotionGroups"] or []
        else:
            raise PromoHata("/promotion-groups beklenmeyen cevap (promotionGroups yok): "
                            + PromoHttp._metin(r)[:200])
        out.extend(g for g in grs if isinstance(g, dict))
        toplam = _baslik(r, "x-paging-total-page")
        if toplam is not None:
            if sayfa >= toplam:
                break
        elif len(grs) < sayfa_boyutu:
            break
        if not grs:
            break
        sayfa += 1
    return out


def grup_kapali_mi(g) -> bool:

    return isinstance(g, dict) and _kapali_mi(g)


def _kapali_mi(g) -> bool:
    for k in ("status", "promotionStatus", "state", "statusName", "durum"):
        v = g.get(k)
        if v is None:
            continue
        sozcukler = [w for w in re.split(r"[\W_]+", _tr_norm(v).upper()) if w]
        for i, w in enumerate(sozcukler):
            if w.startswith(_KAPALI_DURUM) and not (i and sozcukler[i - 1] in _KAPALI_OLUMSUZ):
                return True
    return False


def mevcut_ayni_ay(liste, yil, ay) -> dict:

    kalip = re.compile(r"^" + re.escape(_tr_norm(AD_ONEK.strip())) + r"\s*" + re.escape(_tr_norm(ay_adi(ay)))
                       + r"\s*%\s*(\d+(?:[.,]\d+)?)$")
    out = {}
    for g in liste or []:
        if not isinstance(g, dict):
            continue
        m = kalip.match(_tr_norm(g.get("name") or g.get("ad") or ""))
        if not m or _kapali_mi(g):
            continue
        bt = _tarih_coz(g.get("endDate"))
        if bt is not None and (bt.year, bt.month) < (int(yil), int(ay)):
            continue
        y = _yuzde_norm(float(m.group(1).replace(",", ".")))
        out.setdefault(y, g)
    return out


def grup_urunleri(g):

    try:
        ids = ((g or {}).get("condition") or {}).get("contentIds")
    except AttributeError:
        return None
    if not isinstance(ids, list) or not ids:
        return None
    out = {i for i in (_int_or_none(x) for x in ids) if i is not None}
    return out or None


def _grup_yuzde(g):

    for k in (g.get("promotionGroupItems") or []):
        v = k.get("awardValue") if isinstance(k, dict) else None
        if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v < 100:
            return _yuzde_norm(v)
    m = re.search(r"%\s*(\d+(?:[.,]\d+)?)", str(g.get("name") or ""))
    return _yuzde_norm(float(m.group(1).replace(",", "."))) if m else None


def netto_gruplari(liste, yil, ay, simdi=None, icerik_bul=None) -> dict:

    s = _simdi(simdi)
    onek = _tr_norm("NETTO NET!")
    out = {"ayniAy": [], "digerAy": []}
    for g in liste or []:
        if not isinstance(g, dict):
            continue
        ad = str(g.get("name") or g.get("ad") or "")
        if not _tr_norm(ad).startswith(onek) or _kapali_mi(g):
            continue
        bt = _tarih_coz(g.get("endDate"))
        if bt is not None and bt <= s:
            continue
        ayni = mevcut_ayni_ay([g], yil, ay)
        ic = grup_urunleri(g)
        if ic is None and icerik_bul is not None:
            try:
                v = icerik_bul(g)
                ic = {i for i in (_int_or_none(x) for x in v) if i is not None} if v is not None else None
            except Exception as _e:
                _sessiz(_e)
                ic = None
        out["ayniAy" if ayni else "digerAy"].append(
            {"id": g.get("id"), "ad": ad, "yuzde": (next(iter(ayni)) if ayni else _grup_yuzde(g)),
             "baslangic": g.get("startDate"), "bitis": g.get("endDate"), "urunler": ic})
    return out


def netto_cakisma_ozeti(plan, gruplar) -> dict:

    plan_urun = {}
    for dl in (plan or {}).get("kademeler") or []:
        for x in dl.get("urunler") or []:
            cid = _int_or_none(x.get("contentId"))
            if cid is not None:
                plan_urun[cid] = _yuzde_norm(dl.get("yuzde"))
    ayni = (gruplar or {}).get("ayniAy") or []
    diger_hepsi = (gruplar or {}).get("digerAy") or []
    bas = (plan or {}).get("baslangic")
    diger = cakisan_diger_gruplar(diger_hepsi, bas, (plan or {}).get("bitis"))
    cakisan_id = {id(g) for g in diger}
    ayni_ids = set().union(*[g["urunler"] for g in ayni if g.get("urunler")])
    mevcut_yz = {_yuzde_norm(g["yuzde"]) for g in ayni if g.get("yuzde") is not None}
    atlanacak = sorted({y for y in plan_urun.values() if y in mevcut_yz}, reverse=True)
    diger_ids = set().union(*[g["urunler"] for g in diger if g.get("urunler")])
    return {"ayniAy": {"grup": len(ayni), "yuzdeler": sorted(mevcut_yz, reverse=True),
                       "atlanacakDilim": atlanacak,
                       "indirimsizKalacak": sum(1 for c, y in plan_urun.items() if y in mevcut_yz and c not in ayni_ids),
                       "zatenNettoUrun": sum(1 for c, y in plan_urun.items() if c in ayni_ids and y not in mevcut_yz),
                       "bilinmeyen": [g["ad"] for g in ayni if g.get("urunler") is None][:10]},
            "digerAy": {"grup": len(diger_hepsi), "cakisanGrup": len(diger),
                        "cakisanUrun": sum(1 for c in plan_urun if c in diger_ids),
                        "gruplar": [{"ad": g["ad"], "bitis": g.get("bitis"), "yuzde": g.get("yuzde"),
                                     "urun": (len(g["urunler"]) if g.get("urunler") is not None else None),
                                     "cakisir": id(g) in cakisan_id}
                                    for g in diger_hepsi][:10],
                        "bilinmeyen": [g["ad"] for g in diger if g.get("urunler") is None][:10],
                        "bitisBilinmeyen": [g["ad"] for g in diger if _dt_coz(_grup_bitis_ham(g)) is None][:10],
                        "ertelendi": bool((plan or {}).get("baslangicErtelendi")), "baslangic": bas}}


def _grup_id(r):
    try:
        j = r.json()
    except Exception:
        return None
    if isinstance(j, (int, str)) and not isinstance(j, bool):
        return j
    if isinstance(j, dict):
        for k in ("id", "promotionGroupId", "promotionId"):
            if j.get(k) is not None:
                return j.get(k)
    return None


def _baslangic_tazele(bas, simdi):

    s = _simdi(simdi) + _dt.timedelta(minutes=SAAT_PAYI_DK)
    b = _tarih_coz(bas)
    return baslangic_tarihi(s) if (b is None or b <= s) else bas


def _onceki_engel(diger_netto, bas, bitis, simdi):

    try:
        ob, liste = onceki_netto_bitisi(diger_netto, bitis, simdi)
    except ValueError as e:
        return f"önceki NETTO denetimi yapılamadı ({e}) — oluşturma durduruldu, Trendyol'a bir şey yazılmadı."
    bil = [x["ad"] or "?" for x in liste if x.get("bilinmeyen")]
    if bil:
        return ("bitişi okunamayan başka bir açık NETTO NET! indirimi var (" + ", ".join(bil[:3])
                + (" …" if len(bil) > 3 else "") + ") — zaman çakışması kontrol edilemedi; oluşturma durduruldu, "
                "Trendyol'a bir şey yazılmadı. Trendyol panelinden kontrol et.")
    kap = _kapsayan_metin(liste)
    if kap:
        return ("daha ileri bir ayın NETTO NET! indirimi bu dönemi kapsıyor (" + kap + ") — aynı ürün iki Net "
                "İndirime girerdi; oluşturma durduruldu, Trendyol'a bir şey yazılmadı. Trendyol panelinden kontrol et.")
    b = _tarih_coz(bas)
    if ob is None or b is None or ob <= b:
        return None
    gec = [x for x in liste if _dt_coz(x["bitis"]) > b]
    return ("önizlemeden sonra süren başka bir NETTO bulundu — yeniden önizle ("
            + "; ".join(f"{x['ad']} · bitiş {_tarih_metin(_dt_coz(x['bitis']))}" for x in gec[:3])
            + f"; plan başlangıcı {_tarih_metin(b)}). Trendyol'a bir şey yazılmadı.")


def calistir(http, plan, excel_bayt, defter_yaz=None, ilerleme=None, mevcut=None, simdi=None, haric=None,
             diger_netto=None) -> dict:

    dilimler = list(plan.get("kademeler") or [])
    k = len(dilimler)
    mevcut_n = {}
    for y, g in (mevcut or {}).items():
        try:
            mevcut_n[_yuzde_norm(y)] = g
        except (TypeError, ValueError):
            continue
    haric_n = None if haric is None else {i for i in (_int_or_none(x) for x in haric) if i is not None}
    s0 = _simdi(simdi)
    bas = _baslangic_tazele(plan.get("baslangic"), s0)
    bitis = plan.get("bitis")
    olusan, atlanan, hata = [], [], None

    def defter(**kw):
        kayit = {"zaman": time.strftime("%Y-%m-%d %H:%M:%S"), "ts": round(time.time(), 3)}
        kayit.update(kw)
        _cagir(defter_yaz, kayit)

    engel = _onceki_engel(diger_netto, bas, bitis, s0) if diger_netto is not None else None
    if engel:
        defter(adim="durdu", sonuc="önceki NETTO", hata=engel, baslangic=bas, bitis=bitis)
        _cagir(ilerleme, k, k, "durdu: " + engel[:120])
        return {"durum": "hata", "olusan": [], "atlanan": [], "hata": engel, "baslangic": bas, "bitis": bitis}

    for i, dl in enumerate(dilimler, 1):
        y = dl.get("yuzde")
        ad = dl.get("ad") or indirim_adi(plan.get("yil"), plan.get("ay"), y)
        urunler = dl.get("urunler") or []
        barkodlar = [u.get("barkod") for u in urunler]
        plan_ids = {_int_or_none(u.get("contentId")) for u in urunler} - {None}
        _cagir(ilerleme, i, k, f"{ad}: hazırlanıyor ({len(barkodlar)} ürün)")
        g = mevcut_n.get(_yuzde_norm(y))
        if g is not None:
            at = {"yuzde": y, "ad": ad, "adet": len(barkodlar), "neden": "zaten var",
                  "id": g.get("id") if isinstance(g, dict) else None}
            if haric_n is not None:
                at["indirimsiz"] = len(plan_ids - haric_n)
            atlanan.append(at)
            defter(adim="atla", yuzde=y, ad=ad, adet=len(barkodlar), sonuc="zaten var",
                   indirimsiz=at.get("indirimsiz"))
            continue
        zaten = 0
        if haric_n:
            zaten = len(plan_ids & haric_n)
            if zaten:
                urunler = [u for u in urunler if _int_or_none(u.get("contentId")) not in haric_n]
                barkodlar = [u.get("barkod") for u in urunler]
                plan_ids = plan_ids - haric_n
            if not plan_ids:
                neden = "ürünlerin hepsi zaten açık bir NETTO NET! indiriminde"
                atlanan.append({"yuzde": y, "ad": ad, "adet": len(dl.get("urunler") or []), "neden": neden,
                                "zatenNetto": zaten})
                defter(adim="atla", yuzde=y, ad=ad, adet=len(dl.get("urunler") or []), sonuc=neden, zatenNetto=zaten)
                continue
        adim = "excel"
        try:
            bas = _baslangic_tazele(bas, simdi)
            bt = _tarih_coz(bitis)
            if bt is None or not _tarih_coz(bas) < bt:
                raise ValueError(f"başlangıç ({bas}) bitişten ({bitis}) önce değil — ay seçimini kontrol et")
            xb = excel_evet_yaz(excel_bayt, barkodlar)
            adim = "dogrula"
            _cagir(ilerleme, i, k, f"{ad}: Excel doğrulanıyor")
            dg = excel_dogrula(http, xb, f"NETTO_NET_{_yuzde_metin(y)}.xlsx")
            valid = set(dg["valid"])
            gecerli = sorted(valid & plan_ids)
            eksik = sorted(plan_ids - valid)
            fazla = sorted(valid - plan_ids)
            defter(adim="dogrula", yuzde=y, ad=ad, adet=len(barkodlar), excelId=dg.get("excelId"),
                   valid=len(valid), invalid=len(dg["invalid"]), eksik=len(eksik), fazla=len(fazla),
                   sonuc="ok")
            if not gecerli:
                neden = "geçerli ürün yok" if not valid else f"TY geçerli listesi planla eşleşmedi (fazla {len(fazla)})"
                atlanan.append({"yuzde": y, "ad": ad, "adet": len(barkodlar), "neden": neden,
                                "invalid": len(dg["invalid"]), "excelId": dg.get("excelId")})
                defter(adim="atla", yuzde=y, ad=ad, adet=len(barkodlar), excelId=dg.get("excelId"),
                       invalid=len(dg["invalid"]), sonuc=neden)
                continue
            adim = "olustur"
            _cagir(ilerleme, i, k, f"{ad}: indirim oluşturuluyor ({len(gecerli)} ürün)")
            govde = govde_olustur(ad, y, gecerli, bas, bitis)
            r = http.post_json("/promotion-groups", govde)
            gid = _grup_id(r)
            kayit = {"yuzde": y, "ad": ad, "adet": len(gecerli), "id": gid, "excelId": dg.get("excelId"),
                     "invalid": len(dg["invalid"]), "eksik": len(eksik), "fazla": len(fazla), "zatenNetto": zaten}
            olusan.append(kayit)

            defter(adim="olustur", yuzde=y, ad=ad, adet=len(gecerli), excelId=dg.get("excelId"),
                   invalid=len(dg["invalid"]), sonuc="ok", http=getattr(r, "status_code", None),
                   cevap=PromoHttp._metin(r)[:300], id=gid, baslangic=bas, bitis=bitis, contentIds=gecerli)
        except Exception as e:
            _sessiz(e)
            hata = f"{ad}: {type(e).__name__}: {e}"
            if adim == "olustur" and getattr(e, "ag", False):
                hata += " — indirim TY'de oluşmuş olabilir, TY indirim listesinden kontrol et"
            defter(adim="hata", asama=adim, yuzde=y, ad=ad, adet=len(barkodlar), sonuc="hata",
                   http=getattr(e, "durum", None), cevap=str(getattr(e, "metin", "") or e)[:300])
            break

    durum = "tamam" if hata is None else ("kismi" if olusan else "hata")
    _cagir(ilerleme, k, k, "bitti" if hata is None else "durdu: " + hata[:120])
    return {"durum": durum, "olusan": olusan, "atlanan": atlanan, "hata": hata, "baslangic": bas, "bitis": bitis}
