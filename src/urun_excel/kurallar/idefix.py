from __future__ import annotations
from os import getenv as _release_env

import contextvars
import json
import re
import unicodedata
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from html import unescape
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Tuple

from . import _uyari

VERI_DIZINI = Path(__file__).resolve().parent / "veri"
ESIK_OTOMATIK = 0.90
ESIK_ONERI = 0.60

URETICI_VARSAYILAN = _release_env("KOKPIT_MANUFACTURER", '')
ITHALATCI_VARSAYILAN = _release_env("KOKPIT_IMPORTER", '')
CE_VARSAYILAN = "Ürün Görselinde Bulunmuyor"
CE_SECENEKLERI = ("Ürün Görselinde Bulunuyor", "Ürün Görselinde Bulunmuyor")
KDV_SECENEKLERI = ("0", "1", "10", "20")
KDV_VARSAYILAN = 20
KDV_VARSAYILAN_GUVEN = 0.80


SABIT_BEYAN_TAVAN = 0.85


ORTAK_ZORUNLU = (
    "Ürün Adı", "Barkod", "Kategori", "Marka", "Ürün Açıklaması", "Satıcı Stok Kodu", "Varyant Grup Id",
    "Stok Adedi", "Idefix Satış Fiyatı", "KDV", "Görsel 1", "Menşei", "Üretici Bilgisi",
    "İthalatçı / Yetkili Temsilci / İfa Hizmet Sağlayıcı", "CE Uygunluk Sembolü",
    "Kullanım Talimatı / Uyarıları Görseli", "Paket Görseli (Ön)", "Paket Görseli (Arka)",
    "Ürün Bilgi Formu Görseli", "Enerji Sınıfı Görseli", "Enerji ve Besin Değerleri Görseli",
)
ORTAK_OPSIYONEL = (
    "Piyasa Satış Fiyatı", "Desi", "Görsel 2", "Görsel 3", "Görsel 4", "Görsel 5", "Görsel 6", "Görsel 7",
    "Görsel 8", "Parti/Lot/SKT",
)
YER_TUTUCU_GORSEL_KOLONLARI = ORTAK_ZORUNLU[15:]


_TR = str.maketrans({"İ": "i", "I": "i", "ı": "i", "Ş": "s", "ş": "s", "Ğ": "g", "ğ": "g", "Ü": "u", "ü": "u",
                     "Ö": "o", "ö": "o", "Ç": "c", "ç": "c", "Â": "a", "â": "a", "Î": "i", "î": "i", "Û": "u",
                     "û": "u"})


def _fold(s: Any) -> str:

    if s is None:
        return ""
    t = unicodedata.normalize("NFKC", str(s)).translate(_TR)
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    t = (t.replace("’", "'").replace("‘", "'").replace("´", "'").replace("`", "'").replace("″", '"')
         .replace("”", '"').replace("“", '"').replace("×", "x").replace("–", "-").replace("—", "-"))
    return re.sub(r"\s+", " ", t).strip()


def _kelimeler(s: Any) -> str:

    return re.sub(r"[^a-z0-9]+", " ", _fold(s)).strip()


def _anahtar(s: Any) -> str:

    return re.sub(r"[^a-z0-9]+", "", _fold(s))


def _bos(v: Any) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "") or (isinstance(v, float) and v != v)


def _sayi(v: Any) -> Optional[float]:

    if _bos(v) or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if not s or s in ("-", ".", ","):
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _sade_sayi(f: float) -> Any:

    r = round(float(f), 2)
    return int(r) if abs(r - round(r)) < 1e-9 else r


@lru_cache(maxsize=None)
def _veri(ad: str) -> dict:
    with open(VERI_DIZINI / ad, encoding="utf-8") as f:
        return json.load(f)


def sablonlar() -> Dict[str, dict]:

    return _veri("idefix_sablonlar.json")["sablonlar"]


def _marka_kayitlari() -> dict:
    return _veri("idefix_markalar.json")


def _listeler() -> dict:
    return _veri("idefix_listeler.json")


@lru_cache(maxsize=None)
def _marka_kayit_indeksi() -> Dict[str, dict]:

    idx: Dict[str, dict] = {}
    for ad, k in _marka_kayitlari()["markalar"].items():
        for t in [ad] + list(k.get("takma", ())):
            idx.setdefault(_anahtar(t), k)
    return idx


@lru_cache(maxsize=None)
def _kategori_indeksleri() -> Tuple[Dict[str, str], Dict[str, str]]:
    kimlik, ad = {}, {}
    for slug, v in sablonlar().items():
        kimlik.setdefault(str(v["kategori_id"]), slug)
        ad[_kelimeler(slug)] = slug
    return kimlik, ad


_RE_DOSYA = re.compile(r"^(?P<slug>.+?)-\d{4,6}-\d{8,14}(?:\.xlsx?)?$", re.I)


def kategori_coz(kategori: Any) -> Tuple[Optional[str], Optional[str]]:

    if _bos(kategori):
        return None, None
    s = str(kategori).strip()
    if isinstance(kategori, float) and kategori.is_integer():
        s = str(int(kategori))
    kimlik, ad = _kategori_indeksleri()
    if re.fullmatch(r"\d{5,12}", s):
        return kimlik.get(s), s
    s = s.replace("\\", "/").rsplit("/", 1)[-1] if re.search(r"\.xlsx?$", s, re.I) else s
    m = _RE_DOSYA.match(s)
    if m:
        s = m.group("slug")
    for aday in (s, s.split(">")[-1], s.split("/")[-1]):
        slug = ad.get(_kelimeler(aday))
        if slug:
            return slug, str(sablonlar()[slug]["kategori_id"])
    return None, None


def _ek_kolon(slug: Optional[str], etiket: str) -> Optional[dict]:
    if not slug or slug not in sablonlar():
        return None
    f = _fold(etiket)
    for k in sablonlar()[slug].get("ek_kolonlar", ()):
        if _fold(k["etiket"]) == f:
            return k
    return None


class Sonuc(NamedTuple):

    deger: Any
    guven: float
    kaynak: Optional[str]
    alan: str
    sinif: str
    gerekce: str
    soru: Optional[str] = None
    karar: Optional[str] = None
    uyarilar: Tuple[str, ...] = ()
    zorunlu: Optional[bool] = None


def _sinif(deger: Any, guven: float) -> str:
    if deger is None:
        return "sor"
    g = float(guven) + 1e-9
    return "otomatik" if g >= ESIK_OTOMATIK else ("onay" if g >= ESIK_ONERI else "sor")


def _liste_norm(secenekler: Any) -> Optional[List[str]]:

    if secenekler is None:
        return None
    if isinstance(secenekler, str):
        return [secenekler] if secenekler.strip() else None
    out = [str(x) for x in secenekler if not _bos(x)]
    return out or None


def _s(alan: str, deger: Any, guven: float, kaynak: Optional[str], gerekce: str, **kw) -> Sonuc:
    if deger is None:
        guven, kaynak = 0.0, None
    return Sonuc(deger, round(float(guven), 3), kaynak, alan, _sinif(deger, guven), gerekce, **kw)


def _yok(alan: str, gerekce: str, **kw) -> Sonuc:
    return _s(alan, None, 0.0, None, gerekce, **kw)


@dataclass(frozen=True)
class Politika:

    mensei_onayli: bool = False
    uretici: Any = None
    uretici_onayli: bool = False
    ithalatci: Any = None
    ithalatci_onayli: bool = False
    ce: Optional[str] = None
    ce_onayli: bool = False
    gorsel_yer_tutucu_onayli: bool = False
    marka_kararlari: Optional[Mapping[str, str]] = None
    markalar_satirlari: Any = None
    sabit_ozellikler: Optional[Mapping[str, str]] = None

    def __post_init__(self):
        if self.markalar_satirlari is not None and not isinstance(self.markalar_satirlari, MarkaIndeksi):
            object.__setattr__(self, "markalar_satirlari", MarkaIndeksi(self.markalar_satirlari))

    def cikar(self, alan_etiketi, urun_adi, kategori=None, secenekler=None, master_satiri=None):
        return cikar(alan_etiketi, urun_adi, kategori, secenekler, master_satiri, politika=self)

    def ayrintili(self, alan_etiketi, urun_adi, kategori=None, secenekler=None, master_satiri=None):
        return cikar_ayrintili(alan_etiketi, urun_adi, kategori, secenekler, master_satiri, politika=self)


VARSAYILAN_POLITIKA = Politika()
_POLITIKA_BAGLAMI: "contextvars.ContextVar[Optional[Politika]]" = contextvars.ContextVar("idefix_politika", default=None)


@contextmanager
def politika_baglami(politika: Optional[Politika]):

    jeton = _POLITIKA_BAGLAMI.set(politika)
    try:
        yield politika
    finally:
        _POLITIKA_BAGLAMI.reset(jeton)


def aktif_politika() -> Politika:
    return _POLITIKA_BAGLAMI.get() or VARSAYILAN_POLITIKA


def _politika_coz(politika: Any, satir: "_Satir") -> Politika:

    if isinstance(politika, Politika):
        return politika
    ozel = satir.d.get("_politika")
    if isinstance(ozel, Politika):
        return ozel
    if isinstance(ozel, Mapping):
        try:
            return Politika(**ozel)
        except TypeError as e:
            _uyari.kaydet("idefix", "master_satiri['_politika'] geçersiz: %s" % e)
    return aktif_politika()


def _politika_metin(deger: Any, marka: Optional[str]) -> Optional[str]:
    if isinstance(deger, Mapping):
        mk = _anahtar(marka)
        for k, v in deger.items():
            if k != "*" and _anahtar(k) == mk and not _bos(v):
                return str(v).strip()
        v = deger.get("*")
        return None if _bos(v) else str(v).strip()
    return None if _bos(deger) else str(deger).strip()


_MASTER_TAKMA = {
    "kod": ("kod", "satici stok kodu", "stok kodu", "urun kodu"),
    "barkod": ("barkod", "barcode"),
    "marka": ("marka", "marka adi"),
    "ad": ("urun adi", "ad"),
    "aciklama": ("urun aciklamasi", "aciklama"),
    "fiyat": ("fiyat", "idefix satis fiyati", "satis fiyati"),
    "stok": ("stok", "stok adedi"),
    "kdv": ("kdv", "kdv orani"),
    "kategori": ("kategori",),
}


_MASTER_IZINLI = frozenset({k for t in _MASTER_TAKMA.values() for k in t}
                           | {"varyant grup id", "varyant grup", "grup kodu", "_politika", "gorsel", "resim", "resim 1"})
_RE_GORSEL_ANAHTARI = re.compile(r"^gorsel ?\d+$")


class _Satir:

    __slots__ = ("d",)

    def __init__(self, master: Optional[Mapping[str, Any]]):
        self.d = {}
        for k, v in (master or {}).items():
            if _bos(v):
                continue
            fk = _fold(k)
            if fk in _MASTER_IZINLI or _RE_GORSEL_ANAHTARI.match(fk):
                self.d.setdefault(fk, v)

    def al(self, anahtar: str) -> Any:
        for k in _MASTER_TAKMA.get(anahtar, (anahtar,)):
            if k in self.d:
                return self.d[k]
        return None

    def gorsel(self, n: int) -> Any:
        for k in ("gorsel %d" % n, "gorsel%d" % n):
            if k in self.d:
                return self.d[k]
        if n == 1:
            for k in ("gorsel", "resim 1", "resim"):
                if k in self.d:
                    return self.d[k]
        return None


_RE_ADET = re.compile(r"(?<![\d.,/x*])(\d{1,5})\s*adet\b")
_RE_CIFT = re.compile(r"\d+\s*[x*]\s*\d+\s+\d+\s*adet\b")
_RE_LI = re.compile(r"(?<![\d.,/x*-])(\d{1,3})\s*'?\s*(?:li|lu)\b")
_RE_PARCA = re.compile(r"(?<![\d.,/x*-])(\d{1,3})\s*'?\s*(?:parca|prc|pcs)\b")
_RE_SET = re.compile(r"\b(?:set|seti|takim|takimi|tk|kit|komple|paket|paketi)\b")
_BIRIMLER = {"mm": ("L", 1.0, "mm"), "cm": ("L", 10.0, "cm"), "m": ("L", 1000.0, "m"), "mt": ("L", 1000.0, "m"),
             "mtr": ("L", 1000.0, "m"), "metre": ("L", 1000.0, "m"), "kg": ("M", 1000.0, "kg"),
             "gr": ("M", 1.0, "gr"), "g": ("M", 1.0, "gr"), "gram": ("M", 1.0, "gr")}
_RE_OLCU = re.compile(r"(?<![\w.,/])(\d+(?:[.,]\d+)?)\s*(mm|cm|metre|mtr|mt|m|kg|gram|gr|g)(?![a-z0-9])")
_RE_EN_BOY = re.compile(r"(?<![\w.,/])(\d+(?:[.,]\d+)?)\s*(mm|cm)\s*x\s*(\d+(?:[.,]\d+)?)\s*(metre|mtr|mt|m)(?![a-z0-9])")


class _Ad:

    __slots__ = ("ham", "n", "adetler", "setler", "parcalar", "cift", "set_kelimesi", "olculer", "en_boy")

    def __init__(self, ad: Any):
        self.ham = "" if ad is None else str(ad)
        n = self.n = _fold(self.ham)
        self.adetler = tuple(sorted({int(x) for x in _RE_ADET.findall(n)}))
        self.setler = tuple(sorted({int(x) for x in _RE_LI.findall(n)}))
        self.parcalar = tuple(sorted({int(x) for x in _RE_PARCA.findall(n)}))
        self.cift = bool(_RE_CIFT.search(n))
        self.set_kelimesi = bool(_RE_SET.search(n))
        self.olculer = tuple((float(m.group(1).replace(",", ".")), _BIRIMLER[m.group(2)][2], m.start())
                             for m in _RE_OLCU.finditer(n))
        m = _RE_EN_BOY.search(n)
        self.en_boy = ((float(m.group(1).replace(",", ".")), m.group(2), float(m.group(3).replace(",", ".")),
                        "m") if m else None)


@lru_cache(maxsize=16384)
def _ad(urun_adi: Optional[str]) -> _Ad:
    return _Ad(urun_adi)


@lru_cache(maxsize=512)
def _fold_haritasi(liste: Tuple[str, ...]) -> Dict[str, str]:
    h: Dict[str, str] = {}
    for o in liste:
        h.setdefault(_fold(o), o)
    return h


def _listede(deger: Any, liste: Optional[Sequence[str]]) -> Optional[str]:

    if deger is None or not liste:
        return None
    s = str(deger)
    if s in liste:
        return s
    return _fold_haritasi(tuple(liste)).get(_fold(s))


def _secenek_olcusu(opt: str) -> Optional[dict]:

    f = _fold(opt)
    num = r"(\d+(?:[.,]\d+)?)"
    birim = r"(mm|cm|mt|m|kg|gr|g)"
    m = re.fullmatch(num + r"\s*" + birim, f)
    if m:
        a, k, b = _BIRIMLER[m.group(2)]
        v = float(m.group(1).replace(",", "."))
        return {"tip": "tek", "aile": a, "taban": v * k, "birim": b}
    m = re.fullmatch(num + r"\s*-\s*" + num + r"\s*" + birim, f)
    if m:
        a, k, b = _BIRIMLER[m.group(3)]
        return {"tip": "aralik", "aile": a, "alt": float(m.group(1).replace(",", ".")) * k,
                "ust": float(m.group(2).replace(",", ".")) * k, "birim": b}
    m = re.fullmatch(num + r"\s*" + birim + r"?\s*ve uzeri", f)
    if m and m.group(2):
        a, k, b = _BIRIMLER[m.group(2)]
        return {"tip": "uzeri", "aile": a, "alt": float(m.group(1).replace(",", ".")) * k, "birim": b}
    return None


def _olcu_sec(deger: float, birim: str, liste: Sequence[str]) -> Tuple[Optional[str], float, str]:

    aile, katsayi, norm = _BIRIMLER[birim]
    taban = deger * katsayi
    tam, aralik = [], []
    for opt in liste:
        p = _secenek_olcusu(opt)
        if not p or p["aile"] != aile:
            continue
        if p["tip"] == "tek" and abs(p["taban"] - taban) < 1e-6:
            tam.append((opt, p["birim"]))
        elif p["tip"] == "aralik" and p["alt"] < taban < p["ust"]:
            aralik.append(opt)
        elif p["tip"] == "uzeri" and taban > p["alt"]:
            aralik.append(opt)
    if tam:
        ayni = [o for o, b in tam if b == norm] or [o for o, _ in tam]
        ayri = list(dict.fromkeys(ayni))
        if len(ayri) == 1:
            return ayri[0], 0.90, "tam eşleşme"
        return None, 0.0, "listede birden çok eşdeğer seçenek var"
    ayri = list(dict.fromkeys(aralik))
    if len(ayri) == 1:
        return ayri[0], 0.75, "aralık seçeneğinin kesin içinde"
    if len(ayri) > 1:
        return None, 0.0, "birden çok aralığa düşüyor"
    return None, 0.0, "listede karşılığı yok"


def _sayi_sec(n: int, liste: Sequence[str]) -> Optional[str]:

    ayni = str(n)
    for o in liste:
        if o.strip() == ayni:
            return o
    f = re.compile(r"^%d\s*'?\s*(?:li|lu)$" % n)
    for o in liste:
        if f.match(_fold(o)):
            return o
    return None


_RENK_TEMEL = ("beyaz", "siyah", "gri", "kirmizi", "mavi", "yesil", "sari", "turuncu", "mor", "pembe", "kahverengi",
               "lacivert", "bordo", "bej", "krem", "turkuaz", "antrasit", "haki", "ekru", "seffaf", "gumus", "fusya",
               "lila", "eflatun", "mercan", "vizon", "fume", "camel", "mint", "petrol", "taba", "indigo", "pudra")
_RENK_YAN = ("koyu", "acik", "neon", "parlak", "mat")
_RENK_KAPLAMA = ("krom", "nikel")
_RENK_GUVENLI = set(_RENK_TEMEL) | set(_RENK_YAN) | set(_RENK_KAPLAMA) | {"altin", "gold"}
_RENK_TAKMA = {"kahve": "kahverengi"}


@lru_cache(maxsize=256)
def _renk_adaylari(liste: Tuple[str, ...]) -> Tuple[Tuple[str, str, re.Pattern, bool], ...]:

    out = []
    for opt in liste:
        f = _fold(opt)
        tok = [t for t in re.split(r"[\s\-/]+", f) if t]
        if not tok or not all(t in _RENK_GUVENLI for t in tok):
            continue
        if all(t in _RENK_YAN for t in tok):
            continue
        desen = re.compile(r"(?<![a-z0-9])" + r"[\s\-/]*".join(map(re.escape, tok)) + r"(?![a-z0-9])")
        out.append((f, opt, desen, any(t in _RENK_KAPLAMA for t in tok)))
    out.sort(key=lambda t: -len(t[0]))
    return tuple(out)


def _r_renk(a: _Ad, satir, liste, slug, ctx):
    if not liste:
        return None, 0.0, None, "renk listesi yok"
    n = a.n

    for k, v in _RENK_TAKMA.items():
        n = re.sub(r"(?<![a-z0-9])%s(?![a-z0-9])" % k, v, n)
    n = re.sub(r"(?<![a-z0-9])(altin|gold)(?!\s*renk)(?![a-z0-9]*\s*renk)", " ", n)
    hits: List[Tuple[int, int, str, bool]] = []
    for f, opt, desen, kaplama in _renk_adaylari(tuple(liste)):
        for m in desen.finditer(n):
            hits.append((m.start(), m.end(), opt, kaplama))

    hits = [h for h in hits if not (h[3] and re.match(r"\s*(?:vanadyum|molibden|celik)", n[h[1]:]))]

    tut = [h for h in hits if not any(o is not h and o[0] <= h[0] and h[1] <= o[1] and (o[1] - o[0]) > (h[1] - h[0])
                                      for o in hits)]
    secenekler = list(dict.fromkeys(h[2] for h in tut))
    if not secenekler:

        var = [t for t in _RENK_TEMEL if re.search(r"(?<![a-z0-9])%s(?![a-z0-9])" % t, n)]
        if not var and re.search(r"(?<![a-z0-9])(?:altin|gold)\s*renk", a.n):
            var = ["altin"]
        if var:
            return None, 0.0, None, "adda renk '%s' var ama seçenek listesinde karşılığı yok" % var[0]
        return None, 0.0, None, "adda renk sözcüğü yok"
    if len(secenekler) == 1:
        kaplama = any(h[3] for h in tut)
        return secenekler[0], (0.80 if kaplama else 0.90), "ad", "adda tek renk sözcüğü: %s" % secenekler[0]
    cok = _listede("Çok Renkli", liste)
    if cok:
        return cok, 0.65, "ad", "adda birden çok renk (%s) -> 'Çok Renkli'" % ", ".join(secenekler)
    return None, 0.0, None, "adda birden çok renk var, listede 'Çok Renkli' yok"


def _adet_belirle(a: _Ad) -> Tuple[Optional[int], str]:

    if a.cift:
        return None, "çift sayılı ifade ('5x5 25 Adet')"
    ad, st = set(a.adetler), set(a.setler) | set(a.parcalar)
    if len(st) > 1:
        return None, "adda birden çok set sayısı"
    if ad and st:
        return (next(iter(ad)), "acik") if ad == st else (None, "'(N Adet)' ile set sayısı çelişiyor")
    if len(ad) > 1:
        return None, "adda birden çok adet ifadesi"
    if len(ad) == 1:
        if a.set_kelimesi and not re.search(r"\bpaket", a.n):
            return None, "SET/TAKIM sözcüğü + '(N Adet)': set başına parça sayısı belirsiz"
        return next(iter(ad)), "acik"
    if len(st) == 1:
        return next(iter(st)), "acik"
    if a.set_kelimesi:
        return None, "SET/TAKIM sözcüğü var ama sayı yok"
    return None, "yok"


def _tekli(satir) -> bool:
    kod = satir.al("kod")
    return not _bos(kod) and str(kod).strip().upper().endswith("T")


def _r_parca(a: _Ad, satir, liste, slug, ctx):
    if not liste:
        return None, 0.0, None, "Parça Sayısı listesi yok"
    n, durum = _adet_belirle(a)
    if n is not None:
        sec = _sayi_sec(n, liste)
        if sec is None:
            return None, 0.0, None, "adetten çıkan %d listede yok (yuvarlama yapılmaz)" % n
        return sec, 0.92, "ad", "adda açık adet ifadesi: %d" % n
    if durum != "yok":
        return None, 0.0, None, durum
    if not _tekli(satir):
        return None, 0.0, None, "adda adet/set ifadesi yok ve KOD sonu 'T' değil: tekli kanıtı yok (boş)"
    sec = _sayi_sec(1, liste)
    if sec is None:
        return None, 0.0, None, "tekli ürün ama listede '1' yok"
    return sec, 0.90, "master", "KOD sonu 'T' = tekli ürün -> 1 parça"


def _r_paket(a: _Ad, satir, liste, slug, ctx):
    if not liste:
        return None, 0.0, None, "Paket İçi Adet listesi yok"
    ad = set(a.adetler)
    if len(ad) == 1 and not a.cift and not a.setler:
        n = next(iter(ad))
        sec = _sayi_sec(n, liste)
        if sec is None:
            return None, 0.0, None, "'(%d Adet)' listede yok (yuvarlama yapılmaz)" % n
        return sec, 0.92, "ad", "adda '(%d Adet)'" % n
    if len(a.setler) == 1 and not ad and re.search(r"\bpaket", a.n):
        n = a.setler[0]
        sec = _sayi_sec(n, liste)
        return ((sec, 0.88, "ad", "adda '%d'li paket'" % n) if sec else
                (None, 0.0, None, "'%d'li paket' listede yok" % n))
    if ad or a.setler or a.parcalar or a.cift:
        return None, 0.0, None, "adet/set ifadeleri belirsiz veya çelişkili"
    if a.set_kelimesi:
        return None, 0.0, None, "SET/TAKIM sözcüğü var ama paket adedi yok"
    if not _tekli(satir):
        return None, 0.0, None, "adda paket ifadesi yok ve KOD sonu 'T' değil: tekli kanıtı yok (boş)"
    sec = _sayi_sec(1, liste)
    if sec is None:
        return None, 0.0, None, "listede '1' yok"
    return sec, 0.90, "master", "KOD sonu 'T' = tekli ürün -> paket içi 1"


def _r_set_icerik(a: _Ad, satir, liste, slug, ctx):
    if not liste:
        return None, 0.0, None, "liste yok"
    n, durum = _adet_belirle(a)
    if n is None:
        return None, 0.0, None, "Set İçerik Adeti: adda açık set sayısı yok (%s)" % durum
    sec = _sayi_sec(n, liste)
    if sec is None:
        return None, 0.0, None, "%d listede yok" % n
    return sec, 0.80, "ad", "adda açık adet: %d" % n


_BANT_KATEGORILERI = {"bant", "koli-bantlari", "kopuk-bant", "cift-tarafli-bant"}


def _tek_olcu(a: _Ad, aile: str) -> Optional[Tuple[float, str]]:

    ol = [(v, b) for v, b, _ in a.olculer if _BIRIMLER[b][0] == aile]
    return ol[0] if len(ol) == 1 else None


def _r_uzunluk(a: _Ad, satir, liste, slug, ctx):
    if not liste:
        return None, 0.0, None, "Uzunluk listesi yok"
    if slug in _BANT_KATEGORILERI and a.en_boy:
        v, b = a.en_boy[2], a.en_boy[3]
        sec, g, neden = _olcu_sec(v, b, liste)
        return (sec, g, "ad", "bant: '%s x %s %s' -> uzunluk" % (a.en_boy[0], v, b)) if sec else (None, 0.0, None, neden)
    if slug in ("su-terazileri", "metre"):
        if slug == "metre":
            m_olcu = [(v, b) for v, b, _ in a.olculer if b == "m"]
            o = m_olcu[0] if len(m_olcu) == 1 else None
        else:
            o = _tek_olcu(a, "L")
        if o is None:
            return None, 0.0, None, "adda tek bir uzunluk ölçüsü yok"
        sec, g, neden = _olcu_sec(o[0], o[1], liste)
        return (sec, g, "ad", "adda tek uzunluk ölçüsü: %s %s" % (o[0], o[1])) if sec else (None, 0.0, None, neden)
    return None, 0.0, None, "bu kategoride uzunluk adından güvenle çıkarılmaz"


def _r_genislik(a: _Ad, satir, liste, slug, ctx):
    if not liste:
        return None, 0.0, None, "Genişlik listesi yok"
    if slug in _BANT_KATEGORILERI and a.en_boy:
        v, b = a.en_boy[0], a.en_boy[1]
        sec, g, neden = _olcu_sec(v, b, liste)
        return (sec, g, "ad", "bant: '%s %s x ...' -> genişlik" % (v, b)) if sec else (None, 0.0, None, neden)
    if slug == "metre":
        mm = [(v, b) for v, b, _ in a.olculer if b == "mm"]
        if len(mm) == 1:
            sec, g, neden = _olcu_sec(mm[0][0], "mm", liste)
            return (sec, g, "ad", "ölçü aleti: tek mm ölçüsü -> genişlik") if sec else (None, 0.0, None, neden)
    return None, 0.0, None, "ürün boyutlarının hangisinin genişlik olduğu adından belli değil"


def _etiketli_olcu(a: _Ad, aile: str, etiket_deseni: str) -> Optional[Tuple[float, str]]:

    for v, b, pos in a.olculer:
        if _BIRIMLER[b][0] != aile:
            continue
        onces = a.n[max(0, pos - 25):pos]
        sonra = a.n[pos:pos + 25]
        if re.search(etiket_deseni, onces) or re.search(etiket_deseni, sonra):
            return v, b
    return None


def _r_agirlik(a: _Ad, satir, liste, slug, ctx):
    if not liste:
        return None, 0.0, None, "Ağırlık listesi yok"
    o = _etiketli_olcu(a, "M", r"agirlik")
    if o is None:
        return None, 0.0, None, "adda açık 'ağırlık' etiketli ölçü yok (kg/gr çoğu zaman kapasite/net miktardır)"
    sec, g, neden = _olcu_sec(o[0], o[1], liste)
    return (sec, min(g, 0.85), "ad", "açık 'ağırlık' ölçüsü") if sec else (None, 0.0, None, neden)


def _r_max_yuk(a: _Ad, satir, liste, slug, ctx):
    if not liste:
        return None, 0.0, None, "liste yok"
    o = _etiketli_olcu(a, "M", r"kapasite|yuk\b|tasima")
    if o is None:
        return None, 0.0, None, "adda açık yük/kapasite etiketli kg ölçüsü yok"
    sec, g, neden = _olcu_sec(o[0], o[1], liste)
    return (sec, min(g, 0.85), "ad", "açık kapasite ölçüsü") if sec else (None, 0.0, None, neden)


_MALZEME_GUVENLI = (
    ("paslanmaz celik", "paslanmaz celik"), ("celik", "celik"), ("aluminyum", "aluminyum"), ("plastik", "plastik"),
    ("metal", "metal"), ("demir", "demir"), ("bakir", "bakir"), ("pirinc", "pirinc"), ("bronz", "bronz"),
    ("cinko", "cinko"), ("dokum", "dokum"), ("kaucuk", "kaucuk"), ("silikon", "silikon"), ("naylon", "naylon"),
    ("deri", "deri"), ("pvc", "pvc"), ("krom", "krom"),
)
_IS_PARCASI = re.compile(r"(?:matkap|uc|ucu|testere|bicak|kesici|kesme|delme|disk|zimpara|freze|kilavuz|bits)\b")


def _malzeme_ara(a: _Ad, liste: Sequence[str], takma: Mapping[str, str]) -> Tuple[Optional[str], float, str]:

    n = a.n
    bulunan: Dict[str, int] = {}
    for kok, kanon in _MALZEME_GUVENLI:
        for m in re.finditer(r"(?<![a-z0-9])%s(?:li|lu|den|dan)?(?![a-z0-9])" % kok, n):
            sonra = n[m.end():m.end() + 24]
            onra = n[max(0, m.start() - 8):m.start()]
            if _IS_PARCASI.match(sonra.strip()) or re.search(r"icin\s*$", onra):
                continue
            if kok == "krom" and re.match(r"\s*(?:vanadyum|molibden|celik)", n[m.end():]):
                continue
            bulunan.setdefault(kanon, m.start())
    if "paslanmaz celik" in bulunan:
        bulunan.pop("celik", None)
    if not bulunan:
        return None, 0.0, "adda açık ürün-malzemesi sözcüğü yok"
    sonuc = set()
    for kanon in bulunan:
        hedef = takma.get(kanon, kanon)
        o = _listede(hedef, liste) or _fold_haritasi(tuple(liste)).get(hedef)
        if o is None:
            for opt in liste:
                if re.sub(r"[\s\-]*x$", "", _fold(opt)) == hedef:
                    o = opt
                    break
        if o is not None:
            sonuc.add(o)
    if len(sonuc) == 1:
        return next(iter(sonuc)), 0.75, "adda malzeme sözcüğü: %s" % ", ".join(bulunan)
    if len(sonuc) > 1:
        return None, 0.0, "adda birden çok malzeme sözcüğü: %s" % ", ".join(bulunan)
    return None, 0.0, "adda malzeme sözcüğü var (%s) ama listede karşılığı yok" % ", ".join(bulunan)


def _r_materyal(a: _Ad, satir, liste, slug, ctx):
    if not liste:
        return None, 0.0, None, "Materyal listesi yok"
    d, g, ne = _malzeme_ara(a, liste, {})
    return (d, g, "ad", ne) if d else (None, 0.0, None, ne)


def _r_malzeme(a: _Ad, satir, liste, slug, ctx):
    if not liste:
        return None, 0.0, None, "Malzeme listesi yok"
    d, g, ne = _malzeme_ara(a, liste, {"celik": "metal", "demir": "metal", "aluminyum": "metal",
                                       "paslanmaz celik": "metal"})
    return (d, min(g, 0.70), "ad", ne) if d else (None, 0.0, None, ne)


def _r_guvenlik_kilidi(a: _Ad, satir, liste, slug, ctx):
    if not liste:
        return None, 0.0, None, "liste yok"
    if re.search(r"kilitsiz", a.n):
        o = _listede("Yok", liste)
        return (o, 0.85, "ad", "adda 'kilitsiz'") if o else (None, 0.0, None, "listede 'Yok' yok")
    if re.search(r"(?<![a-z0-9])kilitli|(?<![a-z0-9])(?:oto|otomatik|emniyet\w*)\s+kilit", a.n):
        o = _listede("Var", liste)
        return (o, 0.85, "ad", "adda kilit ifadesi") if o else (None, 0.0, None, "listede 'Var' yok")
    return None, 0.0, None, "adda kilit ifadesi yok (yokluk 'Yok' kanıtı değildir)"


def _r_calisma_sekli(a: _Ad, satir, liste, slug, ctx):
    if not liste:
        return None, 0.0, None, "liste yok"
    turler = set()
    if re.search(r"(?<![a-z0-9])(?:sarjli|sarj edilebilir|aku(?:lu)?)(?![a-z0-9])", a.n):
        turler.add("Şarjlı")
    if re.search(r"(?<![a-z0-9])pilli(?![a-z0-9])", a.n):
        turler.add("Pilli")
    if re.search(r"(?<![a-z0-9])(?:solar|gunes enerjili)(?![a-z0-9])", a.n):
        turler.add("Solar")
    if len(turler) != 1:
        return None, 0.0, None, ("adda birden çok çalışma şekli" if turler else "adda şarjlı/pilli/solar ifadesi yok")
    o = _listede(next(iter(turler)), liste)
    return (o, 0.90, "ad", "adda '%s' ifadesi" % o) if o else (None, 0.0, None, "listede karşılığı yok")


def _r_priz(a: _Ad, satir, liste, slug, ctx):
    if not liste:
        return None, 0.0, None, "liste yok"
    m = re.findall(r"(?<![\d.,/x*-])(\d{1,2})\s*'?\s*(?:li|lu)?\s*priz\b", a.n)
    if len(set(m)) != 1:
        return None, 0.0, None, "adda açık priz sayısı yok"
    o = _sayi_sec(int(m[0]), liste)
    return (o, 0.85, "ad", "adda '%s priz'" % m[0]) if o else (None, 0.0, None, "%s listede yok" % m[0])


def _r_var_yok(desen: str, ne: str):
    def kural(a: _Ad, satir, liste, slug, ctx):
        if not liste:
            return None, 0.0, None, "liste yok"
        if re.search(desen, a.n):
            o = _listede("Var", liste)
            return (o, 0.85, "ad", "adda %s" % ne) if o else (None, 0.0, None, "listede 'Var' yok")
        return None, 0.0, None, "adda %s ifadesi yok (yokluk 'Yok' kanıtı değildir)" % ne
    return kural


def _r_amper(a: _Ad, satir, liste, slug, ctx):
    if not liste:
        return None, 0.0, None, "liste yok"
    m = re.findall(r"(?<![\w.,/])(\d{1,4})\s*(?:amper|amp)\b", a.n)
    if len(set(m)) != 1:
        return None, 0.0, None, "adda açık 'N amper' ifadesi yok"
    o = _sayi_sec(int(m[0]), liste)
    return (o, 0.85, "ad", "adda '%s amper'" % m[0]) if o else (None, 0.0, None, "%s listede yok" % m[0])


def _r_kullanicidan(neden: str):
    def kural(a: _Ad, satir, liste, slug, ctx):
        return None, 0.0, None, neden
    return kural


_OZNITELIK_KURALLARI = {
    "renk": _r_renk,
    "parca sayisi": _r_parca,
    "paket ici adet": _r_paket,
    "set icerik adeti": _r_set_icerik,
    "uzunluk": _r_uzunluk,
    "genislik": _r_genislik,
    "agirlik": _r_agirlik,
    "maksimum yuk kapasitesi": _r_max_yuk,
    "materyal": _r_materyal,
    "malzeme": _r_malzeme,
    "guvenlik kilidi": _r_guvenlik_kilidi,
    "calisma sekli": _r_calisma_sekli,
    "priz sayisi": _r_priz,
    "usb girisi": _r_var_yok(r"(?<![a-z0-9])usb(?![a-z0-9])", "'USB'"),
    "akim koruma": _r_var_yok(r"akim\s+korumal?[ia]|akim\s+korumasi", "'akım koruma'"),
    "amper": _r_amper,
    "boyut/ebat": _r_kullanicidan("Boyut/Ebat adından güvenle çıkarılamaz (referans değerleri listenin ilk seçeneğiydi)"),
    "yas grubu": _r_kullanicidan("Yaş Grubu için ad kanıtı olmaz; kullanıcı sabit değer onaylarsa Politika.sabit_ozellikler"),
    "garanti suresi": _r_kullanicidan("Garanti Süresi sabit varsayılan basılmaz; yalnız dayanıklı ürün + kullanıcı onayı"),
    "garanti tipi": _r_kullanicidan("Garanti Tipi için kanıt yok"),
    "kesme genisligi": _r_kullanicidan("Kesme Genişliği adındaki ölçüden güvenle çıkarılamaz (araç boyu ile karışır)"),
    "kablo uzunlugu": _r_kullanicidan("Kablo Uzunluğu bantları çakışıyor; adından güvenle çıkarılamaz"),
    "yukseklik": _r_kullanicidan("Yükseklik adından güvenle çıkarılamaz (referans değeri ilk seçenekti)"),
    "derinlik": _r_kullanicidan("Derinlik adından güvenle çıkarılamaz (referans değeri ilk seçenekti)"),
    "arac bilgisi": _r_kullanicidan("Araç Bilgisi: 160 araç modeli listesi; ad çıkarımı güvenilmez, kullanıcı seçmeli"),
}


@dataclass(frozen=True)
class MarkaSonuc:
    id: Optional[str]
    guven: float
    kaynak: Optional[str]
    aciklama: str
    adaylar: Tuple[Tuple[str, str], ...] = ()


class MarkaIndeksi:


    def __init__(self, satirlar: Iterable[Sequence[Any]]):
        self.harita: Dict[str, Dict[str, str]] = {}
        self.satir_sayisi = 0
        for r in satirlar:
            if r is None or len(r) < 2:
                continue
            a, b = r[0], r[1]
            sa = None if _bos(a) else str(a).strip()
            sb = None if _bos(b) else str(b).strip()
            if not sa or not sb:
                continue
            if sa.endswith(".0"):
                sa = sa[:-2]
            if sb.endswith(".0"):
                sb = sb[:-2]
            if re.fullmatch(r"\d+", sa) and not re.fullmatch(r"\d+", sb):
                kimlik, ad = sa, sb
            elif re.fullmatch(r"\d+", sb) and not re.fullmatch(r"\d+", sa):
                kimlik, ad = sb, sa
            else:
                continue
            self.satir_sayisi += 1
            self.harita.setdefault(_anahtar(ad), {}).setdefault(kimlik, ad)

    def ara(self, marka_adi: str) -> Dict[str, str]:
        return self.harita.get(_anahtar(marka_adi), {})


_INDEKS_ONBELLEK: List[Tuple[Any, int, MarkaIndeksi]] = []


def marka_indeksi(markalar_sayfasi_satirlari: Any) -> MarkaIndeksi:

    if isinstance(markalar_sayfasi_satirlari, MarkaIndeksi):
        return markalar_sayfasi_satirlari
    n = len(markalar_sayfasi_satirlari) if hasattr(markalar_sayfasi_satirlari, "__len__") else -1
    for obj, boy, idx in _INDEKS_ONBELLEK:
        if obj is markalar_sayfasi_satirlari and boy == n and n >= 0:
            return idx
    idx = MarkaIndeksi(markalar_sayfasi_satirlari)
    if n >= 0:
        _INDEKS_ONBELLEK.append((markalar_sayfasi_satirlari, n, idx))
        del _INDEKS_ONBELLEK[:-2]
    return idx


def marka_id_ayrintili(marka_adi: Any, markalar_sayfasi_satirlari: Any = None,
                       kararlar: Optional[Mapping[str, str]] = None) -> MarkaSonuc:

    if _bos(marka_adi):
        return MarkaSonuc(None, 0.0, None, "MASTER'da marka boş: marka seçtirilmeli ya da ürün atlanmalı")
    anahtar = _anahtar(marka_adi)
    kay = _marka_kayitlari()

    for k, v in (kararlar or {}).items():
        if _anahtar(k) == anahtar:
            if re.fullmatch(r"\d{5,12}", str(v).strip()):
                return MarkaSonuc(str(v).strip(), 0.95, "karar", "kullanıcı kararı")
            _uyari.kaydet("idefix", "marka kararı sayısal ID değil: %s=%r" % (k, v))

    k = _marka_kayit_indeksi().get(anahtar)
    if k is not None:
        adaylar = tuple((c["id"], c["ad"]) for c in k.get("adaylar", ()))
        if k["durum"] == "dogrulandi":
            return MarkaSonuc(k["id"], 0.95, "kayit", k["aciklama"], adaylar)
        if k["durum"] == "canli":
            return MarkaSonuc(k["id"], 0.85, "kayit", k["aciklama"], adaylar)
        return MarkaSonuc(None, 0.0, "kayit", k["aciklama"], adaylar or ((k["id"], k["ad"]),))

    if anahtar in kay["id_yok"]:
        y = kay["id_yok"][anahtar]
        return MarkaSonuc(None, 0.0, "kayit", y["aciklama"], tuple((c["id"], c["ad"]) for c in y.get("adaylar", ())))

    if markalar_sayfasi_satirlari is not None:
        bulunan = marka_indeksi(markalar_sayfasi_satirlari).ara(str(marka_adi))
        if len(bulunan) == 1:
            kimlik, ad_ = next(iter(bulunan.items()))
            return MarkaSonuc(kimlik, 0.85, "sayfa",
                              "Markalar sayfasında birebir tek kayıt (%s): kullanıcı onayı önerilir" % ad_,
                              ((kimlik, ad_),))
        if len(bulunan) > 1:
            return MarkaSonuc(None, 0.0, "sayfa", "Markalar sayfasında aynı adla %d farklı ID var: kullanıcı seçmeli"
                              % len(bulunan), tuple(bulunan.items()))
        return MarkaSonuc(None, 0.0, None, "Markalar sayfasında birebir eşleşme yok (marka ekleme talebi / kullanıcı kararı)")
    return MarkaSonuc(None, 0.0, None, "marka kayıtlı değil ve Markalar sayfası verilmedi")


def marka_id_coz(marka_adi: Any, markalar_sayfasi_satirlari: Any = None) -> Tuple[Optional[str], float]:

    s = marka_id_ayrintili(marka_adi, markalar_sayfasi_satirlari)
    return s.id, s.guven


def _aciklama_temiz(v: Any) -> Optional[str]:

    try:
        from ..cozucu import aciklama_temizle
    except ImportError as e:
        _uyari.kaydet("idefix", "açıklama temizleyici yüklenemedi (%s): açıklama yazılmaz" % e)
        return None
    t = aciklama_temizle(v, False)
    return t or None


def _gorsel_url(v: Any) -> Tuple[Optional[str], float, str]:

    if _bos(v):
        return None, 0.0, "görsel yok"
    s = str(v).strip()
    if re.match(r"^https?://", s, re.I):
        bosluklu = " " in s
        s = s.replace(" ", "%20")
        if re.match(r"^https://\S+$", s, re.I):
            g = 0.95 if re.search(r"/Content/img/pazaryeri/", s, re.I) else 0.90
            return s, (min(g, 0.88) if bosluklu else g), ("https URL (dosya adındaki boşluk %20 yapıldı)" if bosluklu
                                                           else "https URL")
        if re.match(r"^http://\S+$", s, re.I):
            return s, 0.60, "http (https değil): İdefix https ister"
    return None, 0.0, "URL değil (%r): görsel olarak yazılamaz" % s[:40]


def _kdv(satir: _Satir) -> Tuple[Any, float, Optional[str], str]:

    ham = satir.al("kdv")
    if _bos(ham):
        return (KDV_VARSAYILAN, KDV_VARSAYILAN_GUVEN, "sabit",
                "MASTER'da KDV yok: 20 yalnız ÖNERİ (canlı katalogda 5084/5089 ürün; referanslarda 1233/1233 = 20)")
    v = _sayi(ham)
    if v is not None and abs(v - round(v)) < 1e-9 and int(round(v)) in (0, 1, 10, 20):
        return int(round(v)), 0.95, "master", "MASTER KDV"
    return None, 0.0, None, "MASTER KDV (%r) şablon listesinde (0,1,10,20) yok: sessizce 20 yazılmaz" % (ham,)


_MENSEI_KODLARI = {"TR": "Türkiye", "TW": "Tayvan", "CN": "Çin Halk Cumhuriyeti", "DE": "Almanya", "IT": "İtalya",
                   "IN": "Hindistan", "ES": "İspanya", "FR": "Fransa", "JP": "Japonya", "PL": "Polonya",
                   "US": "Amerika Birleşik Devletleri", "KR": "Güney Kore", "RO": "Romanya", "AT": "Avusturya",
                   "CH": "İsviçre", "SE": "İsveç", "BG": "Bulgaristan", "VN": "Vietnam", "PK": "Pakistan"}
_RE_MENSEI = re.compile(r"Men[sş]ei\s*:\s*([^<\r\n•|]{2,40})", re.I)


def _mensei(satir: _Satir, liste: Optional[Sequence[str]], pol: Politika, marka: Optional[str]) -> Sonuc:
    alan = "mensei"
    aciklama = satir.al("aciklama")
    m = _RE_MENSEI.search(str(aciklama)) if not _bos(aciklama) else None
    soru = ("Menşei (zorunlu): ürün açıklamasında 'Menşei: XX' satırı yok; listeden seçin"
            " (TOMAX için MASTER açıklamaları Tayvan diyor, canlı listelemeler 'Türkiye' ile açıldı)")
    if not m:
        return _yok(alan, "açıklamada 'Menşei: XX' satırı yok", soru=soru)
    ham = m.group(1).strip().rstrip(".")
    ad = _MENSEI_KODLARI.get(ham.upper()) if re.fullmatch(r"[A-Za-z]{2}", ham) else ham
    liste = liste or _listeler()["mensei_adlari"]
    sec = _listede(ad, liste) if ad else None
    if sec is None:
        return _yok(alan, "açıklamadaki menşei '%s' şablon listesinde yok" % ham, soru=soru,
                    uyarilar=("menşei listede yok: %s" % ham,))
    if pol.mensei_onayli:
        return _s(alan, sec, 0.90, "master", "MASTER açıklaması 'Menşei: %s'; kullanıcı onaylı" % ham)
    if _fold(sec) == "turkiye":

        return _s(alan, sec, SABIT_BEYAN_TAVAN, "master",
                  "MASTER açıklaması 'Menşei: %s' (canlı listelemeler de 'Türkiye'); menşei beyanı kullanıcı onayı bekliyor" % ham,
                  karar="mensei_onayli",
                  soru="Menşei 'Türkiye' açıklamadaki 'Menşei: %s' satırından yazılsın mı? (menşei beyanı)" % ham)
    return _s(alan, sec, 0.70, "master",
              "MASTER açıklaması 'Menşei: %s' -> '%s'; TR dışı menşei kullanıcı onaylı değil (referanslar hep 'Türkiye')"
              % (ham, sec), karar="mensei_onayli",
              soru="Menşei '%s' açıklamadaki '%s' değerinden yazılsın mı? (TOMAX: Tayvan)" % (sec, ham))


def _sabit_metin(alan: str, pol_deger: Any, onayli: bool, varsayilan: str, marka: Optional[str],
                 karar: str, soru: str, gerekce: str) -> Sonuc:
    kullanici = _politika_metin(pol_deger, marka)
    if kullanici:
        return _s(alan, kullanici, 0.95, "sabit", "kullanıcı değeri")
    if onayli:
        return _s(alan, varsayilan, 0.90, "sabit", gerekce + "; kullanıcı onaylı")
    return _s(alan, varsayilan, 0.70, "sabit", gerekce + "; kullanıcı onayı bekliyor", karar=karar, soru=soru)


def _ce(liste: Optional[Sequence[str]], pol: Politika) -> Sonuc:
    alan = "ce_uygunluk"
    liste = liste or CE_SECENEKLERI
    if pol.ce:
        o = _listede(pol.ce, liste)
        if o:
            return _s(alan, o, 0.95, "sabit", "kullanıcı değeri")
        _uyari.kaydet("idefix", "Politika.ce izinli listede yok: %r" % pol.ce)
    o = _listede(CE_VARSAYILAN, liste)
    if o is None:
        return _yok(alan, "'%s' seçeneği listede yok" % CE_VARSAYILAN)
    if pol.ce_onayli:
        return _s(alan, o, 0.90, "sabit", "ürün görselinde CE yok varsayımı; kullanıcı onaylı")
    return _s(alan, o, 0.75, "sabit", "ürün görselinde CE işareti yok varsayımı (canlı 1095 listeleme bu değerle açıldı)",
              karar="ce_onayli",
              soru="CE Uygunluk Sembolü 'Ürün Görselinde Bulunmuyor' olarak yazılsın mı? (görselde CE varsa 'Bulunuyor')")


def _yer_tutucu_gorsel(etiket: str, satir: _Satir, pol: Politika) -> Sonuc:
    alan = "yer_tutucu_gorsel"
    url, g, ne = _gorsel_url(satir.gorsel(1))
    if url is None:
        return _yok(alan, "Görsel 1 yok/geçersiz (%s): '%s' için kopyalanacak görsel yok" % (ne, etiket),
                    soru="'%s' (zorunlu) için görsel yükleyin ya da Görsel 1 kopyasını onaylayın" % etiket)

    g = min(g, 0.90 if pol.gorsel_yer_tutucu_onayli else 0.70)
    kopya = ("Görsel 1 kopyası (yer tutucu); kullanıcı onaylı" if pol.gorsel_yer_tutucu_onayli else
             "Görsel 1 kopyası (yer tutucu): canlıdaki 1095 listeleme bu biçimde açıldı ama anlamsal olarak "
             "ürün resmi enerji/ambalaj etiketi DEĞİL; kullanıcı onayı bekliyor")
    uy = ()
    if not re.search(r"/Content/img/pazaryeri/", url, re.I):
        uy = ("görsel boyutu doğrulanmadı (İdefix en az 860x574 ister; ham B2B görseli küçük olabilir)",)
    return _s(alan, url, g, "master", kopya,
              karar=None if pol.gorsel_yer_tutucu_onayli else "gorsel_yer_tutucu_onayli",
              soru=None if pol.gorsel_yer_tutucu_onayli else
              "6 zorunlu görsel kolonuna (Kullanım Talimatı, Paket Ön/Arka, Ürün Bilgi Formu, Enerji Sınıfı, Enerji ve "
              "Besin Değerleri) Görsel 1 kopyalansın mı? (Tek seferlik karar; sonucu pilot yükleme doğrular)",
              uyarilar=uy)


_ALAN_KIMLIGI = {
    "urun adi": "urun_adi", "barkod": "barkod", "kategori": "kategori", "marka": "marka",
    "urun aciklamasi": "aciklama", "satici stok kodu": "stok_kodu", "varyant grup id": "varyant_grup",
    "stok adedi": "stok", "idefix satis fiyati": "fiyat", "piyasa satis fiyati": "piyasa_fiyati", "kdv": "kdv",
    "desi": "desi", "mensei": "mensei", "uretici bilgisi": "uretici", "ce uygunluk sembolu": "ce_uygunluk",
    "parti/lot/skt": "lot", "kullanim talimati/uyarilari gorseli": "yer_tutucu_gorsel",
    "paket gorseli (on)": "yer_tutucu_gorsel", "paket gorseli (arka)": "yer_tutucu_gorsel",
    "urun bilgi formu gorseli": "yer_tutucu_gorsel", "enerji sinifi gorseli": "yer_tutucu_gorsel",
    "enerji ve besin degerleri gorseli": "yer_tutucu_gorsel",
}
_ORTAK_ZORUNLU_FOLD = {re.sub(r"\s*/\s*", "/", _fold(x)) for x in ORTAK_ZORUNLU}


def _etiket_anahtari(alan_etiketi: Any) -> str:
    return re.sub(r"\s*/\s*", "/", _fold(alan_etiketi))


def _liste_kapisi(s: Sonuc, liste: Optional[Sequence[str]]) -> Sonuc:

    if s.deger is None or not liste:
        return s
    o = _listede(s.deger, liste)
    if o is None and isinstance(s.deger, (int, float)):
        o = _listede(_sade_sayi(s.deger), liste)
    if o is None:
        return _yok(s.alan, "değer izinli listede yok (%r): %s" % (s.deger, s.gerekce), soru=s.soru,
                    uyarilar=s.uyarilar + ("liste dışı değer atıldı: %r" % (s.deger,),), zorunlu=s.zorunlu)
    return s._replace(deger=o)


def cikar_ayrintili(alan_etiketi: Any, urun_adi: Any, kategori: Any = None, secenekler: Any = None,
                    master_satiri: Optional[Mapping[str, Any]] = None,
                    politika: Optional[Politika] = None) -> Sonuc:

    satir = _Satir(master_satiri)
    pol = _politika_coz(politika, satir)
    etiket = "" if alan_etiketi is None else str(alan_etiketi).strip()
    fe = _etiket_anahtari(etiket)
    liste = _liste_norm(secenekler)
    slug, kategori_id = kategori_coz(kategori)
    if slug is None and not _bos(satir.al("kategori")):
        slug, kategori_id = kategori_coz(satir.al("kategori"))
    ad_metni = urun_adi if not _bos(urun_adi) else satir.al("ad")
    ad_metni = None if _bos(ad_metni) else str(ad_metni).strip()
    marka = None if _bos(satir.al("marka")) else str(satir.al("marka")).strip()
    kimlik = _ALAN_KIMLIGI.get(fe)
    if kimlik is None and fe.startswith("ithalatci"):
        kimlik = "ithalatci"
    zorunlu = True if fe in _ORTAK_ZORUNLU_FOLD else (False if kimlik is not None or fe.startswith("gorsel ") else None)
    ek = _ek_kolon(slug, etiket)
    if ek is not None:
        zorunlu = bool(ek.get("zorunlu"))

    s = _alan_coz(fe, etiket, kimlik, ad_metni, slug, kategori_id, liste, satir, marka, pol, ek)
    s = _liste_kapisi(s, liste)
    if s.zorunlu is None and zorunlu is not None:
        s = s._replace(zorunlu=zorunlu)
    if s.deger is None and s.zorunlu is False:
        s = s._replace(sinif="bos")
    return s


def _alan_coz(fe: str, etiket: str, kimlik: Optional[str], ad_metni: Optional[str], slug: Optional[str],
              kategori_id: Optional[str], liste: Optional[Sequence[str]], satir: _Satir, marka: Optional[str],
              pol: Politika, ek: Optional[dict]) -> Sonuc:

    if kimlik == "urun_adi":
        if ad_metni is None:
            return _yok(kimlik, "ürün adı boş")
        if len(ad_metni) > 200:
            return _yok(kimlik, "ürün adı %d karakter: panel sınırı 200 (kırpma yapılmaz)" % len(ad_metni),
                        uyarilar=("ürün adı 200 karakteri aşıyor",))
        uy = ("ürün adı 75 karakteri aşıyor (öneri sınırı)",) if len(ad_metni) > 75 else ()
        return _s(kimlik, ad_metni, 0.95, "master", "MASTER ürün adı birebir", uyarilar=uy)

    if kimlik == "barkod":
        v = satir.al("barkod")
        if _bos(v):
            return _yok(kimlik, "MASTER BARKOD yok", soru="Barkod (zorunlu) girilmeli")
        b = str(int(v)) if isinstance(v, float) and v.is_integer() else str(v).strip()
        if b.upper().startswith("CLH"):
            return _yok(kimlik, "ESKİ BARKOD (CLH…) yeni ürüne yazılmaz", soru="Yeni barkod (600…) girilmeli")
        if len(b) < 6:
            return _yok(kimlik, "barkod 6 karakterden kısa (panel sınırı)")
        return _s(kimlik, b, 0.95, "master", "MASTER BARKOD (metin)")

    if kimlik == "kategori":
        if liste and len(liste) == 1:
            if kategori_id is not None and kategori_id != liste[0]:
                return _yok(kimlik, "kategori ID'si (%s) şablonun DV ID'siyle (%s) uyuşmuyor" % (kategori_id, liste[0]),
                            uyarilar=("şablon/kategori uyumsuz",))
            return _s(kimlik, liste[0], 0.98, "sabit", "şablonun kategori ID'si (C kolonu DV)")
        if kategori_id is None:
            return _yok(kimlik, "kategori çözülemedi (şablon slug'ı / dosya adı / ID verilmeli)",
                        soru="Hedef İdefix şablonu (kategori) seçilmeli")
        return _s(kimlik, kategori_id, 0.98 if slug else 0.80, "sabit",
                  "şablon '%s' kategori ID'si" % slug if slug else "verilen kategori ID'si (şablon tablosunda yok)")

    if kimlik == "marka":
        r = marka_id_ayrintili(marka, pol.markalar_satirlari, pol.marka_kararlari)
        if r.id is None:
            adaylar = "; ".join("%s=%s" % (a[1], a[0]) for a in r.adaylar)
            return _yok(kimlik, r.aciklama, karar="marka_kararlari",
                        soru="Marka '%s' için İdefix marka ID seçilmeli%s" % (marka or "(boş)",
                                                                              (" (adaylar: %s)" % adaylar) if adaylar else ""))
        return _s(kimlik, r.id, r.guven, "master", "MASTER marka '%s' -> %s (%s)" % (marka, r.id, r.aciklama),
                  karar="marka_kararlari" if r.guven < ESIK_OTOMATIK else None)

    if kimlik == "aciklama":
        v = satir.al("aciklama")
        if _bos(v):
            return _yok(kimlik, "MASTER ürün açıklaması yok", soru="Ürün açıklaması (zorunlu) girilmeli")
        temiz = _aciklama_temiz(v)
        if temiz is None:
            return _yok(kimlik, "açıklama temizlenince boş kaldı (yalnız HTML / yasak satırlar) ya da temizleyici yok",
                        soru="Ürün açıklaması (zorunlu) girilmeli")
        return _s(kimlik, temiz, 0.95, "master", "MASTER açıklaması (HTML ve yasak satırlar çekirdekteki temizleyiciyle "
                                                  "ayıklandı: İdefix HTML kabul etmez)")

    if kimlik in ("stok_kodu", "varyant_grup"):
        v = satir.al("kod")
        if kimlik == "varyant_grup":
            ozel = None
            for k in ("varyant grup id", "varyant grup", "grup kodu"):
                if k in satir.d:
                    ozel = satir.d[k]
                    break
            v = ozel if ozel is not None else v
        if _bos(v):
            return _yok(kimlik, "MASTER KOD yok")
        k = str(int(v)) if isinstance(v, float) and v.is_integer() else str(v).strip()
        if k.upper().startswith("CLH"):
            return _yok(kimlik, "ESKİ KOD (CLH…) yeni ürüne yazılmaz")
        if len(k) < 4:
            return _yok(kimlik, "stok kodu 4 karakterden kısa (panel sınırı)")
        return _s(kimlik, k, 0.95, "master", "MASTER KOD" + (" (varyantsız ürün: kendi grubu)" if kimlik == "varyant_grup" else ""))

    if kimlik == "stok":
        v = _sayi(satir.al("stok"))
        if v is None or v < 0:
            return _yok(kimlik, "MASTER stok yok/negatif", soru="Stok adedi girilmeli")
        uy = ("stok 0: ürün satışa kapalı açılır (varsayılan: atla)",) if v == 0 else ()
        return _s(kimlik, int(round(v)), 0.95, "master", "MASTER stok (güncel)", uyarilar=uy)

    if kimlik in ("fiyat", "piyasa_fiyati"):
        v = _sayi(satir.al("fiyat"))
        if v is None or v <= 0:
            return _yok(kimlik, "MASTER fiyat yok/sıfır", soru="Satış fiyatı girilmeli" if kimlik == "fiyat" else None)
        if kimlik == "fiyat":
            return _s(kimlik, _sade_sayi(v), 0.95, "master", "MASTER fiyat (güncel fiyat motoru)")
        return _s(kimlik, _sade_sayi(v), 0.90, "master", "Piyasa fiyatı = satış fiyatı (referans uygulaması; indirim iddiası yok)")

    if kimlik == "kdv":
        d, g, k, ne = _kdv(satir)
        return _s(kimlik, d, g, k, ne)

    if kimlik == "desi":
        return _yok(kimlik, "Desi MASTER'dan ASLA alınmaz (proje sert kuralı): kullanıcı/havuz girer; opsiyonel kolon",
                    soru="Desi (opsiyonel): havuz/kullanıcıdan girilmeli")

    if kimlik == "mensei":
        return _mensei(satir, liste, pol, marka)

    if kimlik == "uretici":
        return _sabit_metin(kimlik, pol.uretici, pol.uretici_onayli, URETICI_VARSAYILAN, marka, "uretici_onayli",
                            "Üretici Bilgisi 'Firma' yazılsın mı? (İdefix mevzuat alanı; ürünün gerçek üreticisi "
                            "marka sahibi olabilir)", "sabit 'Firma' (canlı 1095 listeleme bu değerle açıldı)")
    if kimlik == "ithalatci":
        return _sabit_metin("ithalatci", pol.ithalatci, pol.ithalatci_onayli, ITHALATCI_VARSAYILAN, marka,
                            "ithalatci_onayli", "İthalatçı / Yetkili Temsilci 'Firma' yazılsın mı?",
                            "sabit 'Firma' (canlı 1095 listeleme bu değerle açıldı)")
    if kimlik == "ce_uygunluk":
        return _ce(liste, pol)
    if kimlik == "yer_tutucu_gorsel":
        return _yer_tutucu_gorsel(etiket, satir, pol)
    if kimlik == "lot":
        return _yok(kimlik, "Parti/Lot/SKT yalnız gıda/kozmetik içindir: boş bırakılır")

    mg = re.fullmatch(r"gorsel (\d)", fe)
    if mg:
        n = int(mg.group(1))
        url, g, ne = _gorsel_url(satir.gorsel(n))
        alan = "gorsel_%d" % n
        if n == 1:
            if url is None:
                return _yok(alan, "Görsel 1: %s" % ne, soru="Görsel 1 (zorunlu, https, en az 860x574) girilmeli")
            uy = ("görsel boyutu doğrulanmadı (İdefix en az 860x574; ham B2B görseli küçük olabilir)",) \
                if not re.search(r"/Content/img/pazaryeri/", url, re.I) else ()
            return _s(alan, url, g, "master", "MASTER Görsel 1 (%s)" % ne, uyarilar=uy)
        if url is None:
            return _yok(alan, "Görsel %d: %s" % (n, ne))
        return _s(alan, url, min(g, 0.90), "master", "MASTER Görsel %d (%s)" % (n, ne))


    return _oznitelik(fe, etiket, ad_metni, slug, liste, satir, pol, ek)


def _oznitelik(fe: str, etiket: str, ad_metni: Optional[str], slug: Optional[str], liste: Optional[Sequence[str]],
               satir: _Satir, pol: Politika, ek: Optional[dict]) -> Sonuc:
    alan = "oznitelik:" + fe
    if liste is None and ek is not None:
        liste = ek.get("secenekler") or None
    zorunlu = bool(ek.get("zorunlu")) if ek is not None else None

    for k, v in (pol.sabit_ozellikler or {}).items():
        ks = _etiket_anahtari(k)
        if ks == fe or (slug and ks == "%s:%s" % (slug, fe)):
            o = _listede(v, liste)
            if o is not None:
                return _s(alan, o, 0.90, "sabit", "kullanıcı sabiti", zorunlu=zorunlu)
            _uyari.kaydet("idefix", "sabit özellik izinli listede yok: %s=%r (%s)" % (etiket, v, slug))
    kural = _OZNITELIK_KURALLARI.get(fe)
    if kural is None:
        return _yok(alan, "'%s' için kural yok (tanımsız öznitelik): kanıt yoksa boş" % etiket, zorunlu=zorunlu,
                    soru=("'%s' (zorunlu) için değer seçilmeli" % etiket) if zorunlu else None)
    if not liste:
        return _yok(alan, "'%s' için izinli liste yok (kategori/şablon çözülemedi): yazılmaz" % etiket,
                    zorunlu=zorunlu)
    a = _ad(ad_metni)
    deger, guven, kaynak, gerekce = kural(a, satir, list(liste), slug, None)
    if deger is None:
        soru = None
        if zorunlu:
            soru = "'%s' (zorunlu, %s): ürün adında kanıt yok; %d seçenekten seçilmeli" % (etiket, slug or "?", len(liste))
        return _yok(alan, gerekce, zorunlu=zorunlu, soru=soru)
    return _s(alan, deger, guven, kaynak, gerekce, zorunlu=zorunlu)


def cikar(alan_etiketi: Any, urun_adi: Any, kategori: Any = None, secenekler: Any = None,
          master_satiri: Optional[Mapping[str, Any]] = None, politika: Optional[Politika] = None):

    s = cikar_ayrintili(alan_etiketi, urun_adi, kategori, secenekler, master_satiri, politika)
    return s.deger, s.guven, s.kaynak


def kategori_ek_kolonlari(kategori: Any) -> List[dict]:

    slug, _ = kategori_coz(kategori)
    return [dict(k) for k in sablonlar()[slug].get("ek_kolonlar", ())] if slug else []


def _harf_no(h: str) -> int:
    n = 0
    for c in h:
        n = n * 26 + ord(c) - 64
    return n


_RE_HUCRE = re.compile(r'<c r="([A-Z]+)(\d+)"([^>]*?)(?:/>|>(.*?)</c>)', re.S)
_RE_SI = re.compile(r"<si>(.*?)</si>", re.S)
_RE_T = re.compile(r"<t[^>]*>(.*?)</t>", re.S)


class _Xlsx:


    def __init__(self, yol):
        self.z = zipfile.ZipFile(str(yol))
        wb = self.z.read("xl/workbook.xml").decode("utf-8")
        rel = self.z.read("xl/_rels/workbook.xml.rels").decode("utf-8")
        hedef = {m.group(1): m.group(2) for m in re.finditer(r'<Relationship [^>]*?Id="([^"]+)"[^>]*?Target="([^"]+)"', rel)}
        hedef.update({m.group(2): m.group(1) for m in re.finditer(r'<Relationship [^>]*?Target="([^"]+)"[^>]*?Id="([^"]+)"', rel)})
        self.sayfalar: Dict[str, str] = {}
        for m in re.finditer(r'<sheet [^>]*?name="([^"]+)"[^>]*?r:id="([^"]+)"', wb):
            t = hedef.get(m.group(2))
            if t:
                self.sayfalar[unescape(m.group(1))] = "xl/" + t.lstrip("/").replace("xl/", "")
        self._ss: Optional[List[str]] = None

    def _paylasilan(self) -> List[str]:
        if self._ss is None:
            ham = self.z.read("xl/sharedStrings.xml").decode("utf-8")
            self._ss = [unescape("".join(_RE_T.findall(m.group(1)))) for m in _RE_SI.finditer(ham)]
        return self._ss

    def hucreler(self, sayfa: str, ust_satir: Optional[int] = None):

        xml = self.z.read(self.sayfalar[sayfa]).decode("utf-8")
        i = xml.find("<sheetData")
        j = xml.find("</sheetData>")
        xml = xml[i:j] if i >= 0 else xml
        ss = None
        for m in _RE_HUCRE.finditer(xml):
            harf, sat, nitelik, ic = m.group(1), int(m.group(2)), m.group(3) or "", m.group(4)
            if ust_satir is not None and sat > ust_satir:
                break
            if ic is None:
                yield harf, sat, None, self._stil(nitelik)
                continue
            tip = re.search(r'\bt="(\w+)"', nitelik)
            v = re.search(r"<v>(.*?)</v>", ic, re.S)
            if tip and tip.group(1) == "s" and v:
                if ss is None:
                    ss = self._paylasilan()
                deger = ss[int(v.group(1))]
            elif tip and tip.group(1) == "inlineStr":
                deger = unescape("".join(_RE_T.findall(ic)))
            elif v:
                deger = unescape(v.group(1))
            else:
                deger = None
            yield harf, sat, deger, self._stil(nitelik)

    @staticmethod
    def _stil(nitelik: str) -> Optional[int]:
        m = re.search(r'\bs="(\d+)"', nitelik)
        return int(m.group(1)) if m else None

    def stiller(self) -> List[Tuple[Optional[str], Optional[str]]]:

        xml = self.z.read("xl/styles.xml").decode("utf-8")
        fontlar = [(re.search(r'<color rgb="([0-9A-Fa-f]{8})"', f) or [None, None])[1]
                   for f in re.findall(r"<font>(.*?)</font>", re.search(r"<fonts[^>]*>(.*?)</fonts>", xml, re.S).group(1), re.S)]
        dolgular = [(re.search(r'<fgColor rgb="([0-9A-Fa-f]{8})"', f) or [None, None])[1]
                    for f in re.findall(r"<fill>(.*?)</fill>", re.search(r"<fills[^>]*>(.*?)</fills>", xml, re.S).group(1), re.S)]
        xfs = re.search(r"<cellXfs[^>]*>(.*?)</cellXfs>", xml, re.S).group(1)
        out = []
        for m in re.finditer(r"<xf\b([^>]*?)(?:/>|>)", xfs):
            fid = re.search(r'fontId="(\d+)"', m.group(1))
            lid = re.search(r'fillId="(\d+)"', m.group(1))
            f = fontlar[int(fid.group(1))] if fid and int(fid.group(1)) < len(fontlar) else None
            d = dolgular[int(lid.group(1))] if lid and int(lid.group(1)) < len(dolgular) else None
            out.append((f.upper() if f else None, d.upper() if d else None))
        return out

    def dogrulamalar(self, sayfa: str) -> List[Tuple[List[str], str]]:

        xml = self.z.read(self.sayfalar[sayfa]).decode("utf-8")
        out = []
        for m in re.finditer(r"<dataValidation\b([^>]*)>(.*?)</dataValidation>", xml, re.S):
            if 'type="list"' not in m.group(1):
                continue
            sq = re.search(r'sqref="([^"]+)"', m.group(1))
            f1 = re.search(r"<formula1>(.*?)</formula1>", m.group(2), re.S)
            if sq and f1:
                out.append((sq.group(1).split(), unescape(f1.group(1))))
        return out


def _dv_liste(x: "_Xlsx", formul: str) -> Tuple[Optional[List[str]], str]:
    f = formul.strip()
    if f.startswith('"') and f.endswith('"'):
        return [p.strip() for p in f[1:-1].split(",")], "dv"
    m = re.fullmatch(r"'?([^'!]+)'?!\$?([A-Z]+)\$?(\d+):\$?([A-Z]+)\$?(\d+)", f)
    if not m:
        return None, "dv_cozulemedi"
    sayfa, c1, r1, c2, r2 = m.group(1), m.group(2), int(m.group(3)), m.group(4), int(m.group(5))
    if sayfa not in x.sayfalar:
        return None, "sayfa_yok:" + sayfa
    n1, n2 = _harf_no(c1), _harf_no(c2)
    degerler = []
    for harf, sat, v, _ in x.hucreler(sayfa):
        if r1 <= sat <= r2 and n1 <= _harf_no(harf) <= n2 and v not in (None, ""):
            degerler.append((sat, _harf_no(harf), v))
    degerler.sort()
    return [v for _, _, v in degerler], "sayfa:" + sayfa


def sablon_ozeti_oku(xlsx_yolu: Any) -> dict:

    yol = Path(xlsx_yolu)
    x = _Xlsx(yol)
    ana = next((a for a in x.sayfalar if a not in ("Urun_Ozellik_Bilgileri", "Markalar", "Menşei", "Yardım")), None)
    if ana is None:
        raise ValueError("ana sayfa bulunamadı: %s" % yol.name)
    stiller = x.stiller()
    basliklar: Dict[str, Tuple[str, Optional[int]]] = {}
    for harf, sat, v, st in x.hucreler(ana, ust_satir=1):
        if sat == 1 and v is not None:
            basliklar[harf] = (v, st)
    dvler: Dict[str, Tuple[Optional[List[str]], str]] = {}
    for araliklar, f1 in x.dogrulamalar(ana):
        liste, kaynak = _dv_liste(x, f1)
        for ar in araliklar:
            m = re.match(r"([A-Z]+)(\d+)", ar)
            if m and int(m.group(2)) == 2:
                dvler.setdefault(m.group(1), (liste, kaynak))
    kolonlar = []
    for harf in sorted(basliklar, key=_harf_no):
        etiket, st = basliklar[harf]
        yazi, dolgu = stiller[st] if st is not None and st < len(stiller) else (None, None)
        if yazi == "FFFF0000":
            isaret, zorunlu = "kirmizi_yazi", True
        elif dolgu == "FF32CD32":
            isaret, zorunlu = "yesil_opsiyonel", False
        else:
            isaret, zorunlu = "siyah_opsiyonel", False
        liste, kaynak = dvler.get(harf, (None, None))
        kolonlar.append({"no": _harf_no(harf), "harf": harf, "etiket": etiket.strip(), "etiket_ham": etiket,
                         "isaret": isaret, "zorunlu": zorunlu, "yazi": yazi, "dolgu": dolgu,
                         "liste": liste, "liste_kaynak": kaynak})
    kategori_id = None
    for k in kolonlar:
        if _fold(k["etiket"]) == "kategori" and k["liste"] and len(k["liste"]) == 1:
            kategori_id = k["liste"][0]
    mensei = []
    if "Menşei" in x.sayfalar:
        satirlar: Dict[int, Dict[str, str]] = {}
        for harf, sat, v, _ in x.hucreler("Menşei"):
            if sat > 1 and v is not None:
                satirlar.setdefault(sat, {})[harf] = v
        mensei = [(r.get("A"), r.get("B")) for _, r in sorted(satirlar.items()) if r.get("A") and r.get("B")]
    ad = yol.name
    m = _RE_DOSYA.match(ad)
    return {"dosya": ad, "slug": m.group("slug") if m else None, "damga": re.search(r"-(\d{8,14})\.xlsx?$", ad).group(1)
            if re.search(r"-(\d{8,14})\.xlsx?$", ad) else None, "sayfalar": list(x.sayfalar),
            "ana_sayfa": ana, "kolonlar": kolonlar, "kategori_id": kategori_id, "mensei": mensei}


def markalar_oku(xlsx_yolu: Any) -> List[Tuple[str, str]]:

    x = _Xlsx(xlsx_yolu)
    satirlar: Dict[int, Dict[str, str]] = {}
    for harf, sat, v, _ in x.hucreler("Markalar"):
        if v is not None and harf in ("A", "B"):
            satirlar.setdefault(sat, {})[harf] = v
    return [(r["A"], r["B"]) for _, r in sorted(satirlar.items()) if "A" in r and "B" in r
            and re.fullmatch(r"\d+", str(r["A"]).strip())]


__all__ = ["cikar", "cikar_ayrintili", "marka_id_coz", "marka_id_ayrintili", "marka_indeksi", "MarkaIndeksi",
           "Politika", "politika_baglami", "aktif_politika", "Sonuc", "kategori_coz", "kategori_ek_kolonlari", "sablonlar", "sablon_ozeti_oku",
           "markalar_oku", "ORTAK_ZORUNLU", "ORTAK_OPSIYONEL"]
