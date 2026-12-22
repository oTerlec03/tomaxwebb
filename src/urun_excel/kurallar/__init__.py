import importlib
import re
import threading
import time

from . import _uyari

ESIK_OTOMATIK = 0.90
ESIK_ONERI = 0.60
PAZARYERLERI = ("trendyol", "hepsiburada", "n11", "pazarama", "idefix", "koctas", "ptt", "amazon")


KAYNAK_ONERI_SUFIKI = "_oneri"

_TAKMA_AD = {
    "trendyol": "trendyol", "ty": "trendyol",
    "hepsiburada": "hepsiburada", "hb": "hepsiburada",
    "n11": "n11",
    "pazarama": "pazarama", "pz": "pazarama",
    "idefix": "idefix", "idf": "idefix",
    "koctas": "koctas", "koctasmirakl": "koctas",
    "ptt": "ptt", "pttavm": "ptt",
    "amazon": "amazon", "amazontr": "amazon", "amz": "amazon",
}
_TR = str.maketrans({"İ": "i", "I": "i", "ı": "i", "Ş": "s", "ş": "s", "Ğ": "g", "ğ": "g", "Ü": "u", "ü": "u",
                     "Ö": "o", "ö": "o", "Ç": "c", "ç": "c", "Â": "a", "â": "a", "Î": "i", "î": "i", "Û": "u", "û": "u"})


_LISTE_ONERI = {("n11", "model")}


GUVEN_TAVANI = {
    ("ptt", "kategori id"): 0.85,
    ("ptt", "garanti suresi"): 0.85, ("ptt", "garanti veren firma"): 0.85, ("ptt", "tahmini kargo suresi"): 0.85,
    ("ptt", "sepet maksimum adedi"): 0.85, ("ptt", "aktif"): 0.85, ("ptt", "tek kutu"): 0.85,
    ("ptt", "kargosuz urun"): 0.85, ("ptt", "kargo tedarikciden"): 0.85,
    ("amazon", "manufacturer"): 0.85, ("amazon", "supplier_declared_dg_hz_regulation"): 0.85,
    ("amazon", "country_of_origin"): 0.85,
    ("amazon", "fulfillment_availability#1.fulfillment_channel_code"): 0.85,
}
_ONEK_RE = re.compile(r"^(ptt|amz|amazon):\s*")
_KOSELI_RE = re.compile(r"\[[^\]]*\]")
_SLOT_RE = re.compile(r"#\d+\.\w+$")


def _tavan_anahtari(alan_etiketi):
    f = _ONEK_RE.sub("", _fold(alan_etiketi))
    return _KOSELI_RE.sub("", f)


def _guven_tavani(pz, alan_etiketi):

    f = _tavan_anahtari(alan_etiketi)
    t = GUVEN_TAVANI.get((pz, f))
    if t is None:
        t = GUVEN_TAVANI.get((pz, _SLOT_RE.sub("", f).strip()))
    return t

_MODULLER = {}
_EKSIK_ZAMAN = {}
_YENIDEN_DENE_SN = 30.0
_KILIT = threading.RLock()
_DOSYA_RE = re.compile(r"\.xls[xmb]?$", re.I)
_DESI_RE = re.compile(r"^(desi|deci)( \(.*\))?$")
_KOD_RE = re.compile(r"barkod|\bean\b|\bgtin\b|stok kodu|urun kodu|model kodu|\bsku\b|product_id_value")


def _fold(s):

    if s is None:
        return ""
    return re.sub(r"\s+", " ", str(s).translate(_TR).lower()).strip()


def pz_adi(pz):

    k = re.sub(r"[^a-z0-9]", "", _fold(pz))
    ad = _TAKMA_AD.get(k)
    if ad is None:
        raise ValueError("bilinmeyen pazaryeri: %r (beklenen: %s)" % (pz, ", ".join(PAZARYERLERI)))
    return ad


def sinif(guven):

    if guven is None:
        return "sor"
    g = float(guven) + 1e-9
    if g >= ESIK_OTOMATIK:
        return "otomatik"
    if g >= ESIK_ONERI:
        return "oneri"
    return "sor"


def kaynak_temel(kaynak):

    if kaynak and KAYNAK_ONERI_SUFIKI and str(kaynak).endswith(KAYNAK_ONERI_SUFIKI):
        return str(kaynak)[:-len(KAYNAK_ONERI_SUFIKI)]
    return kaynak


def modul_yukle(pz):

    pz = pz_adi(pz)
    with _KILIT:
        if pz in _MODULLER:
            m = _MODULLER[pz]
            if m is not None or time.monotonic() - _EKSIK_ZAMAN.get(pz, 0.0) < _YENIDEN_DENE_SN:
                return m
        ad = "%s.%s" % (__name__, pz)
        m = None
        try:
            if pz in _EKSIK_ZAMAN:
                importlib.invalidate_caches()
            m = importlib.import_module(ad)
        except ModuleNotFoundError as e:
            if e.name == ad:
                if pz not in _EKSIK_ZAMAN:
                    _uyari.kaydet("kurallar", "modül yok (henüz yazılmadı?): %s" % pz)
            else:
                _uyari.kaydet("kurallar", "%s bağımlılığı eksik: %s" % (pz, e))
        except Exception as e:
            _uyari.kaydet("kurallar", "%s yüklenemedi: %s: %s" % (pz, type(e).__name__, e))
        if m is not None and not callable(getattr(m, "cikar", None)):
            _uyari.kaydet("kurallar", "%s modülünde cikar() yok" % pz)
            m = None
        _MODULLER[pz] = m
        if m is None:
            _EKSIK_ZAMAN[pz] = time.monotonic()
        return m


def modul_varmi(pz):

    return modul_yukle(pz) is not None


modül_varmi = modul_varmi


def _koctas_kategori(m, s):

    tam = list(getattr(m, "_KATEGORILER", ()) or ())
    if not tam or s in tam:
        return s
    f = m._fold
    kf = f(s)
    for c in tam:
        if f(c) == kf:
            return c
    son = f(s.replace("\\", "/").split("/")[-1])
    adaylar = [c for c in tam if f(c.split("/")[-1]) == son]
    return adaylar[0] if len(adaylar) == 1 else s


def kategori_coz(pz, kategori):

    pz = pz_adi(pz)
    if kategori is None:
        return None
    if isinstance(kategori, float) and kategori.is_integer():
        kategori = int(kategori)
    s = str(kategori).strip()
    if not s:
        return None
    if _DOSYA_RE.search(s):
        s = s.replace("\\", "/").rsplit("/", 1)[-1]
    if pz == "koctas":
        m = modul_yukle("koctas")
        if m is not None:
            return _koctas_kategori(m, s)
    return s


def kategori_taninir(pz, kategori):

    pz = pz_adi(pz)
    m = modul_yukle(pz)
    k = kategori_coz(pz, kategori)
    if m is None:
        return None
    if k is None:
        return False
    try:
        if pz == "trendyol":
            return m.slug_of(k) is not None
        if pz == "n11":
            return m.kategori_id(k) is not None
        if pz == "pazarama":
            return m.kategori_anahtari(k) is not None
        if pz == "koctas":
            return k in set(getattr(m, "_KATEGORILER", ()))
        if pz == "hepsiburada" and callable(getattr(m, "kategori_slug", None)):
            return m.kategori_slug(k) is not None
        if pz == "idefix" and callable(getattr(m, "kategori_coz", None)):
            sonuc = m.kategori_coz(k)
            return bool(sonuc and sonuc[0] is not None)
    except Exception as e:
        _uyari.kaydet("kurallar", "%s kategori_taninir: %s: %s" % (pz, type(e).__name__, e))
    return None


_LISTE_ONBELLEK = []


def _temiz_liste(lst):
    n = len(lst)
    ilk = lst[0] if n else None
    son = lst[-1] if n else None
    for g, gn, gi, gs, temiz in _LISTE_ONBELLEK:
        if g is lst and gn == n and gi == ilk and gs == son:
            return temiz
    temiz = [x for x in lst if x is not None and str(x).strip() != ""] or None
    _LISTE_ONBELLEK.append((lst, n, ilk, son, temiz))
    del _LISTE_ONBELLEK[:-8]
    return temiz


def _secenek_listesi(secenekler, alan_etiketi):

    if secenekler is None:
        return None
    if isinstance(secenekler, dict):
        if alan_etiketi in secenekler:
            secenekler = secenekler[alan_etiketi]
        else:
            f = _fold(alan_etiketi)
            secenekler = next((v for k, v in secenekler.items() if _fold(k) == f), None)
        if secenekler is None:
            return None
    if isinstance(secenekler, str):
        secenekler = [secenekler]
    if not isinstance(secenekler, (list, tuple)):
        secenekler = list(secenekler)
    return _temiz_liste(secenekler)


def _sayi(s):

    t = str(s).strip().replace("%", "").replace(",", ".").strip()
    if not re.fullmatch(r"[+-]?\d+(\.\d+)?", t):
        return None
    return float(t)


_HARITA_ONBELLEK = []


def _haritalar(sec):
    for lst, n, fm, nm in _HARITA_ONBELLEK:
        if lst is sec and n == len(sec):
            return fm, nm
    fm, nm = {}, {}
    for o in sec:
        so = str(o)
        fm.setdefault(_fold(so), so)
        v = _sayi(so)
        if v is not None:
            nm.setdefault(v, so)
    _HARITA_ONBELLEK.append((sec, len(sec), fm, nm))
    del _HARITA_ONBELLEK[:-8]
    return fm, nm


def listeye_oturt(deger, sec):

    if deger is None or not sec:
        return None
    s = str(deger)
    if s in sec:
        return s
    st = s.strip()
    if st in sec:
        return st
    fm, nm = _haritalar(sec)
    r = fm.get(_fold(st))
    if r is not None:
        return r
    v = _sayi(st)
    if v is not None:
        return nm.get(v)
    return None


def _kod_metni(v):
    if isinstance(v, bool) or v is None or isinstance(v, str):
        return v
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _koru(pz, alan_etiketi, sonuc, sec):

    yok = (None, 0.0, None)
    if not isinstance(sonuc, (tuple, list)) or len(sonuc) != 3:
        _uyari.kaydet("kurallar", "%s: modül (deger, guven, kaynak) üçlüsü döndürmedi: %r" % (pz, type(sonuc).__name__))
        return yok
    deger, guven, kaynak = sonuc
    if deger is None or (isinstance(deger, str) and deger.strip() == ""):
        return yok
    f = _fold(alan_etiketi)
    try:
        guven = max(0.0, min(1.0, float(guven)))
    except (TypeError, ValueError):
        _uyari.kaydet("kurallar", "%s/%s: güven sayı değil: %r" % (pz, alan_etiketi, guven))
        return yok
    if kaynak is None:
        _uyari.kaydet("kurallar", "%s/%s: kaynaksız değer atıldı (kaynak izi şart)" % (pz, alan_etiketi))
        return yok

    if kaynak_temel(kaynak) == "master" and _DESI_RE.match(f):
        _uyari.kaydet("kurallar", "%s/%s: MASTER kaynaklı Desi atıldı (sert kural)" % (pz, alan_etiketi))
        return yok

    if sec and (pz, f) not in _LISTE_ONERI:
        kanon = listeye_oturt(deger, sec)
        if kanon is None:
            _uyari.kaydet("kurallar", "%s/%s: dropdown dışı değer atıldı: %r" % (pz, alan_etiketi, str(deger)[:40]))
            return yok
        deger = kanon

    elif _KOD_RE.search(f):
        deger = _kod_metni(deger)

    tavan = _guven_tavani(pz, alan_etiketi)
    if tavan is not None and guven > tavan:
        guven = tavan

    if KAYNAK_ONERI_SUFIKI and kaynak in ("sabit", "master") and guven + 1e-9 < ESIK_OTOMATIK:
        kaynak = kaynak + KAYNAK_ONERI_SUFIKI
    return (deger, guven, kaynak)


def cikar_ham(pz, alan_etiketi, urun_adi, kategori, secenekler=None, master_satiri=None):

    pz = pz_adi(pz)
    m = modul_yukle(pz)
    if m is None:
        return (None, 0.0, None)
    sec = _secenek_listesi(secenekler, alan_etiketi)
    return m.cikar(alan_etiketi, urun_adi, kategori_coz(pz, kategori), sec, master_satiri)


def cikar(pz, alan_etiketi, urun_adi, kategori, secenekler=None, master_satiri=None):

    pz = pz_adi(pz)
    m = modul_yukle(pz)
    if m is None:
        return (None, 0.0, None)
    sec = _secenek_listesi(secenekler, alan_etiketi)
    try:
        sonuc = m.cikar(alan_etiketi, urun_adi, kategori_coz(pz, kategori), sec, master_satiri)
    except Exception as e:
        _uyari.kaydet("kurallar", "%s/%s: %s: %s" % (pz, alan_etiketi, type(e).__name__, e))
        return (None, 0.0, None)
    return _koru(pz, alan_etiketi, sonuc, sec)


def uyarilar():

    return _uyari.liste()


def uyarilari_temizle():
    _uyari.temizle()
