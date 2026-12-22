import ipaddress
import json
import os
import re
import unicodedata
import warnings
from urllib.parse import quote, urlsplit, urlunsplit

try:
    from . import _uyari
except ImportError:
    _uyari = None

_HERE = os.path.dirname(os.path.abspath(__file__))
_VERI = os.path.join(_HERE, "veri")
SABLON_JSON = os.path.join(_VERI, "hepsiburada_sablonlar.json")
ESLEME_JSON = os.path.join(_VERI, "hepsiburada_kategori_esleme.json")

ESIK_OTOMATIK = 0.90
ESIK_ONERI = 0.60


GARANTI_ONERI_AY = 24
GARANTI_ESKI_UYGULAMA_AY = 12
GARANTI_ONERI_GUVEN = 0.65
ADI_BASLIK_DUZENI = True
ADI_KUCUK_SOZ = {"ve", "ile", "icin", "veya"}

_STANDART_ZORUNLU = ("Ürün Açıklaması", "Desi", "Garanti Süresi (Ay)")


_MARKA = {
    "izeltas": ("İzeltaş", 0.95), "izeltas elta": ("İzeltaş", 0.75),
    "tomax": ("Tomax", 0.95),
    "cerpa": ("Cer-Pa", 0.95), "cer pa": ("Cer-Pa", 0.95), "cerpa norm": ("Cer-Pa", 0.95), "cer pa norm": ("Cer-Pa", 0.95),
    "esas": ("ESAŞ", 0.95),
    "karbosan": ("Karbosan", 0.95),
    "mte": ("MTE", 0.95), "m t e": ("MTE", 0.95),
    "fisco": ("Fisco", 0.95),
}

_MARKA_AD_ONEKI = {"izeltas": "İzeltaş", "tomax": "Tomax", "cerpa": "Cer-Pa", "cer pa": "Cer-Pa", "cerpa norm": "Cer-Pa",
                   "esas": "ESAŞ", "karbosan": "Karbosan", "mte": "MTE", "fisco": "Fisco"}


_YEDEK_KATEGORI = {
    "tornavida": "Tornavida", "kablobagi": "Kablo-Bagi", "otoservisekipmanlari": "Oto-Servis-Ekipmanlari",
    "dosemecivizimbacakma": "-Zimba-Cakma", "zimbacakma": "-Zimba-Cakma",
    "sumotorlariveompalar": "Su-Motorlari-ve-Pompalar", "sumotorlarivepompalar": "Su-Motorlari-ve-Pompalar",
    "sumotoruvepompalar": "Su-Motorlari-ve-Pompalar",
    "uzatmakablosugruppriz": "Uzatma-Kablosu---Grup-Priz",
}
_KDV_ONDALIKLI = {"Asma-Kilitler", "Fener", "Fren-Bakim-Spreyi"}


UYARILAR = []


def _uyar(mesaj):

    if _uyari is not None:
        _uyari.kaydet("hepsiburada", mesaj)
    else:
        if len(UYARILAR) < 200:
            UYARILAR.append(str(mesaj)[:300])
        warnings.warn("hepsiburada kural modülü: %s" % (mesaj,), RuntimeWarning, stacklevel=3)


_TR = str.maketrans({"İ": "i", "I": "i", "ı": "i", "Ş": "s", "ş": "s", "Ğ": "g", "ğ": "g", "Ü": "u", "ü": "u",
                     "Ö": "o", "ö": "o", "Ç": "c", "ç": "c", "Â": "a", "â": "a", "Î": "i", "î": "i", "Û": "u", "û": "u",
                     "’": "'", "‘": "'", "´": "'", "`": "'", "“": '"', "”": '"', "″": '"', "×": "x"})


def _f(s):

    if s is None:
        return ""
    t = unicodedata.normalize("NFC", str(s)).translate(_TR).lower()
    t = t.replace("̇", "")
    return re.sub(r"\s+", " ", t).strip()


def _n(s):

    return re.sub(r"[^a-z0-9]+", " ", _f(s)).strip()


def _sq(s):

    return re.sub(r"[^a-z0-9]", "", _f(s))


def _bos(v):
    if v is None:
        return True
    if isinstance(v, float) and v != v:
        return True
    return str(v).strip() == ""


_SABLON = None
_ESLEME = None
_ANAHTAR_SLUG = None


def _yukle(yol, bos, ad):
    try:
        with open(yol, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        _uyar("%s yok: %s (veri_uret() ile üretilebilir)" % (ad, yol))
    except (OSError, ValueError) as e:
        _uyar("%s okunamadı: %s: %s" % (ad, type(e).__name__, e))
    return bos


def _sablon_verisi():
    global _SABLON
    if _SABLON is None:
        _SABLON = _yukle(SABLON_JSON, {"meta": {}, "listeler": {}, "sablonlar": {}}, "şablon verisi")
    return _SABLON


def _esleme():
    global _ESLEME
    if _ESLEME is None:
        _ESLEME = _yukle(ESLEME_JSON, {"master_kategori": {}, "sablonsuz": {}}, "kategori eşlemesi")
    return _ESLEME


def veri_yenile():

    global _SABLON, _ESLEME, _ANAHTAR_SLUG
    _SABLON = _ESLEME = _ANAHTAR_SLUG = None


def _anahtar_slug():

    global _ANAHTAR_SLUG
    if _ANAHTAR_SLUG is not None:
        return _ANAHTAR_SLUG
    m = dict(_YEDEK_KATEGORI)
    sab = _sablon_verisi().get("sablonlar", {})
    for slug, s in sab.items():
        m[_sq(slug)] = slug
        if s.get("sayfa"):
            m[_sq(s["sayfa"])] = slug
        if s.get("category_id") is not None:
            m.setdefault("id" + str(s["category_id"]), slug)
    for ad, slug in _esleme().get("master_kategori", {}).items():
        m[_sq(ad)] = slug
    for ad, slug in _esleme().get("canli_kategori", {}).items():
        m.setdefault(_sq(ad), slug)
    _ANAHTAR_SLUG = m
    return m


def kategori_slug(kategori):

    if kategori is None or _bos(kategori):
        return None
    if isinstance(kategori, float) and kategori.is_integer():
        kategori = int(kategori)
    k = str(kategori).strip().replace("\\", "/")
    k = k.rsplit("/", 1)[-1] if re.search(r"\.xls[xm]?$", k, re.I) else k
    k = re.sub(r"\.xls[xm]?$", "", k, flags=re.I)
    m = _anahtar_slug()
    for aday in (k, k.split(" / ")[-1] if " / " in k else k):
        s = m.get(_sq(aday))
        if s:
            return s
    if re.fullmatch(r"\d{4,}", k):
        return m.get("id" + k)
    return None


def sablon_bilgisi(kategori):

    slug = kategori_slug(kategori)
    s = _sablon_verisi().get("sablonlar", {}).get(slug) if slug else None
    return dict(s, slug=slug) if s else None


def zorunlu_alanlar(kategori):

    s = sablon_bilgisi(kategori)
    if not s:
        return []
    etiketler = [k["etiket"] for k in s.get("kolonlar", []) if k.get("zorunlu")]
    for e in _STANDART_ZORUNLU:
        if e not in etiketler:
            etiketler.append(e)
    return etiketler


def _liste_kimlik(liste_id):
    return _sablon_verisi().get("listeler", {}).get(liste_id)


def _gomulu_liste(slug, etiket):

    s = _sablon_verisi().get("sablonlar", {}).get(slug) if slug else None
    if not s:
        return None
    sq = _sq(etiket)
    for k in s.get("kolonlar", []):
        if _sq(k.get("etiket")) == sq and k.get("liste"):
            return _liste_kimlik(k["liste"])
    return None


def _secenek_listesi(secenekler, etiket):
    if secenekler is None:
        return None
    if isinstance(secenekler, dict):
        if etiket in secenekler:
            secenekler = secenekler[etiket]
        else:
            sq = _sq(etiket)
            secenekler = next((v for k, v in secenekler.items() if _sq(k) == sq), None)
        if secenekler is None:
            return None
    if isinstance(secenekler, str):
        secenekler = [secenekler]
    lst = [x for x in secenekler if not _bos(x)]
    return lst or None


def _sayi(s):
    t = str(s).strip().replace("%", "").replace(",", ".")
    return float(t) if re.fullmatch(r"[+-]?\d+(\.\d+)?", t) else None


def _bitisik(s):

    return re.sub(r"\s+", "", _f(s))


def _oturt(deger, opts):

    if deger is None or not opts:
        return None
    for o in opts:
        if o == deger or str(o) == str(deger):
            return o
    f = _f(deger)
    for o in opts:
        if _f(o) == f:
            return o
    v = _sayi(deger)
    if v is not None:
        for o in opts:
            if _sayi(o) == v:
                return o
    q = _bitisik(deger)
    if q:
        for o in opts:
            if _bitisik(o) == q:
                return o
    return None


def _ilk_oturan(adaylar, opts):
    for a in adaylar:
        r = _oturt(a, opts)
        if r is not None:
            return r
    return None


_MASTER_ANAHTAR = {
    "kod": ("kod", "saticistokkodu", "stokkodu", "merchantsku", "sku", "productidentifier"),
    "barkod": ("barkod", "barcode", "ean"),
    "marka": ("marka", "brand"),
    "ad": ("urunadi", "urunismi", "ad", "title", "name"),
    "aciklama": ("urunaciklamasi", "aciklama", "description"),
    "kdv": ("kdv", "kdvorani", "taxvatrate"),
    "kategori": ("kategori",),
}


class _Master(object):


    def __init__(self, satir):
        self._d = {}
        if isinstance(satir, dict):
            for k, v in satir.items():
                if not _bos(v):
                    self._d.setdefault(_sq(k), v)

    def al(self, *adlar):
        for a in adlar:
            v = self._d.get(a)
            if v is not None:
                return v
        return None

    def ozel(self, anahtar):
        return self.al(*_MASTER_ANAHTAR[anahtar])

    def gorsel(self, n):
        return self.al("gorsel%d" % n, "image%d" % n)

    def __bool__(self):
        return bool(self._d)


_HARF = "A-Za-zÇĞİIıÖŞÜçğöşüÂÎÛâîû"
_HARF_RE = re.compile("[%s]+" % _HARF)
_BIRIM = {"mm", "cm", "mt", "gr", "kg", "lt", "ml", "cc", "hp", "kw", "dm"}


_LATIN_I = {"inox", "kit", "pin", "bit", "bits", "vida", "civata", "disk", "klips", "filtre", "fiber", "kilit", "lastik",
            "plastik", "metrik", "silikon", "pil", "izole", "izoleli", "elektrik", "ince", "iki"}

_KISALTMA = {"hss", "sds", "pvc", "led", "usb", "ppr", "crv", "cr", "ph", "pz", "sl", "tx", "hex", "tct", "cnc", "din", "iso",
             "sae", "npt", "bsp", "unc", "unf", "lcd", "rgb", "uv", "abs", "pu", "pe", "pp", "hrc", "mig", "tig", "mag", "ip",
             "vip", "ce", "tse", "tpr", "ptfe", "tv"}


_I_SOZLUK_ONB = {}


def _i_sozluk():

    if "d" not in _I_SOZLUK_ONB:
        try:
            with open(os.path.join(_VERI, "hb_i_sozluk.json"), encoding="utf-8") as f:
                _I_SOZLUK_ONB["d"] = json.load(f)
        except (OSError, ValueError):
            _I_SOZLUK_ONB["d"] = {}
    return _I_SOZLUK_ONB["d"]


def _ascii_katla(s):
    return s.translate(str.maketrans("İĞŞÜÖÇ", "IGSUOC")).lower()


def _tr_kucuk(s):
    return s.replace("İ", "i").replace("I", "ı").lower()


def _tr_baslik(run):
    low = _tr_kucuk(run)
    bas = {"i": "İ", "ı": "I"}.get(low[0], low[0].upper())
    return bas + low[1:]


def _buyuk_harf_orani(ad):

    toplam = buyuk = 0
    for run in _HARF_RE.findall(ad):
        if len(run) < 3 or _f(run) in _BIRIM or _f(run) == "adet":
            continue
        toplam += len(run)
        buyuk += sum(1 for ch in run if ch == ch.upper())
    return (buyuk / float(toplam)) if toplam else 0.0


def baslik_duzeni(ad, belirsiz=None):

    if not ad or _buyuk_harf_orani(ad) < 0.6:
        return ad
    ascii_ad = not re.search("[İŞĞÜÖÇ]", ad)
    ilk = [True]

    def _degistir(m):
        run = m.group(0)
        bas_ilk = ilk[0]
        ilk[0] = False
        if run != run.upper():
            return run
        fk = _f(run)
        s, e = m.span()
        if s >= 2 and ad[s - 1] in "'’" and ad[s - 2].isalnum():
            return _tr_kucuk(run)
        if fk in _BIRIM and len(run) >= 2:
            return fk
        yan = (ad[s - 1] if s > 0 else "", ad[e] if e < len(ad) else "")
        if (yan[0].isdigit() or yan[1].isdigit()) and len(run) <= 4:
            return run
        if fk in _KISALTMA and "İ" not in run and len(run) >= 2:
            return run
        if fk in ADI_KUCUK_SOZ and not bas_ilk:
            return _tr_kucuk(run)
        if "I" in run and "İ" not in run and not re.search("[ÇĞÖŞÜ]", run) and len(run) >= 3:
            dogru = _i_sozluk().get(_ascii_katla(run))
            if dogru:
                return {"i": "İ", "ı": "I"}.get(dogru[0], dogru[0].upper()) + dogru[1:]
            if fk not in _LATIN_I and belirsiz is not None and ascii_ad:
                belirsiz.append(run)
        if fk in _LATIN_I and "İ" not in run:
            return ("İ" if run[0] == "I" else run[0]) + run[1:].lower()
        return _tr_baslik(run)

    return _HARF_RE.sub(_degistir, ad)


def hb_marka(master_marka):

    if _bos(master_marka):
        return None, 0.0
    return _MARKA.get(_n(master_marka), (None, 0.0))


_ONEK_SERIT = " -.,:;®™©/\\|•·–—_()[]"


def _marka_takmalari(marka):

    takma = {_n(marka)}
    for a, kanon in _MARKA_AD_ONEKI.items():
        if kanon == marka:
            takma.add(a)
    for a, (kanon, _g) in _MARKA.items():
        if kanon == marka and a != "izeltas elta":
            takma.add(a)
    return sorted(takma, key=len, reverse=True)


def _onek_soy(ad, takma):

    for t in takma:
        for i in range(1, min(len(ad), 40) + 1):
            if _n(ad[:i]) == t and (i == len(ad) or not ad[i].isalnum()):
                return ad[i:].lstrip(_ONEK_SERIT)
    return None


def _marka_onek(ad, marka):

    takma = _marka_takmalari(marka)
    kalan = _onek_soy(ad, takma)
    if kalan is None:
        kalan = ad
    else:
        while True:
            k2 = _onek_soy(kalan, takma)
            if k2 is None:
                break
            kalan = k2
    tek = [t for t in takma if " " not in t]
    kalan = " ".join(w for w in kalan.split(" ") if _n(w) not in tek)
    return marka + ((" " + kalan) if kalan else "")


def _ad_marka_oneki(ad):

    n = _n(ad)
    for t in sorted(_MARKA_AD_ONEKI, key=len, reverse=True):
        if n == t or n.startswith(t + " "):
            return _MARKA_AD_ONEKI[t]
    return None


_TAG_RE = re.compile(r"<[^<>]{1,2000}>")
_BR_RE = re.compile(r"<br\s*/?>", re.I)
_PARA_RE = re.compile(r"(?:<br\s*/?>\s*){2,}|\n\s*\n", re.I)
_YASAK_SATIR = re.compile(
    r"\bkargo|\biade\b|gonderilecek|gonderilir|gonderim|\bfiyat|\bkampanya|\bindirim|\bfirsat|\bucretsiz\b|"
    r"\bhttps?\b|\bwww\b|\.com\b|\.net\b|\.org\b|\btl\b|\bwhatsapp\b|\bsiparis")


_EPOSTA_RE = re.compile(r"[a-z0-9._%+-]{1,64}@[a-z0-9.-]{1,255}\.[a-z]{2,}")
_ILETISIM_RE = re.compile(
    r"(?<![\d.,/-])(?:\+?90[\s.-]?)?0?\s?\(?[2-5]\d{2}\)?[\s.-]?\d{3}[\s.-]?\d{2}[\s.-]?\d{2}(?![\d.,/-])|"
    r"\b(?:tel|gsm|telefon|whatsapp|wp|iletisim)\b\s*[:.]")

_TEHLIKELI_BLOK_RE = re.compile(r"(?is)<\s*(script|style|iframe|object|embed|form|svg|math)\b.*?(?:<\s*/\s*\1\s*>|$)")
_TEHLIKELI_ETIKET_RE = re.compile(r"(?i)<\s*/?\s*(?:link|meta|base|img|input|button|a)\b[^<>]{0,2000}>")
_OLAY_ATTR_RE = re.compile(r"(?i)\s+(?:on\w+|style|srcdoc)\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)")


def _html_guvenli(s):
    s = _TEHLIKELI_BLOK_RE.sub(" ", s)
    s = _OLAY_ATTR_RE.sub("", s)
    s = re.sub(r"(?i)javascript\s*:", "", s)
    return s


def _satir_yasakli(satir):
    duz = _TAG_RE.sub(" ", satir)
    duz = duz.replace("&nbsp;", " ").replace("&amp;", "&")
    fk = _f(duz)
    if not fk.strip():
        return False
    if re.search(r"(?i)https?://|www\.", satir):
        return True
    if _YASAK_SATIR.search(_n(duz)) or re.search(r"https?://|www\.", fk) or _ILETISIM_RE.search(fk) \
            or ("@" in fk and _EPOSTA_RE.search(fk)):
        return True

    belirtec = [t for t in fk.split() if re.search(r"[a-z0-9]", t)]
    if belirtec and all(t.startswith("#") for t in belirtec):
        return True
    return False


def aciklama_temizle(metin, html=True):

    if _bos(metin):
        return None
    s = _html_guvenli(str(metin).replace("\r\n", "\n").replace("\r", "\n"))
    paragraflar = []
    for p in _PARA_RE.split(s):
        satirlar = [ln.strip() for ln in re.split(r"<br\s*/?>|\n", p, flags=re.I)]
        tut = [_TEHLIKELI_ETIKET_RE.sub("", ln).strip() for ln in satirlar if ln and not _satir_yasakli(ln)]
        tut = [ln for ln in tut if ln]
        if tut:
            paragraflar.append("<br>".join(tut))
    sonuc = "<br><br>".join(paragraflar)
    if not html:
        sonuc = _TAG_RE.sub("", _BR_RE.sub("\n", sonuc.replace("<br><br>", "\n\n")))
        sonuc = re.sub(r"[ \t]+", " ", sonuc).strip()
    harf = len(re.findall(r"[A-Za-zÇĞİıÖŞÜçğöşü]", _TAG_RE.sub("", sonuc)))
    return sonuc if harf >= 8 else None


def _kod_metni(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else None
    s = str(v).strip()
    if re.fullmatch(r"\d+\.0+", s):
        s = s.split(".")[0]
    return s or None


def gorsel_url(v):

    if _bos(v):
        return None
    s = str(v).strip()
    if re.search(r"[\x00-\x1f\x7f]", s) or not re.match(r"^https?://", s, re.I):
        return None
    try:
        p = urlsplit(s)
    except ValueError:
        return None
    if not p.netloc or "." not in p.netloc.split("@")[-1]:
        return None
    if "@" in p.netloc or not p.netloc.isascii():
        return None
    try:
        p.port
    except ValueError:
        return None
    host = (p.hostname or "").lower()
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified):
        return None
    if host.endswith((".local", ".localhost", ".internal", ".lan")):
        return None
    guvenli = "/%:@!$&'()*+,;=-._~"

    yol = quote(re.sub(r"%(?![0-9A-Fa-f]{2})", "%25", p.path), safe=guvenli)
    sorgu = quote(re.sub(r"%(?![0-9A-Fa-f]{2})", "%25", p.query), safe=guvenli + "?")
    return urlunsplit((p.scheme.lower(), p.netloc, yol, sorgu, ""))


def _gorsel_guven(url):
    yol = urlsplit(url).path.lower()
    return 0.88 if re.search(r"\.(?:jpe?g|png)$", yol) else 0.6


class _Ctx(object):
    __slots__ = ("etiket", "ad", "slug", "m", "_opts", "_opts_hazir", "secenekler", "n", "f", "_aciklama")

    def __init__(self, etiket, ad, slug, master, secenekler):
        self.etiket = etiket
        self.ad = ad
        self.slug = slug
        self.m = master
        self.secenekler = secenekler
        self._opts = None
        self._opts_hazir = False
        self.n = _n(ad)
        self.f = _f(ad)
        self._aciklama = None

    def opts(self):

        if not self._opts_hazir:
            o = _secenek_listesi(self.secenekler, self.etiket)
            if o is None:
                o = _gomulu_liste(self.slug, self.etiket)
            self._opts = o
            self._opts_hazir = True
        return self._opts

    def aciklama(self):
        if self._aciklama is None:
            self._aciklama = str(self.m.ozel("aciklama") or "")
        return self._aciklama


def _w(c, pat):
    return re.search(pat, c.n) is not None


def _marka_cozum(c):

    marka, g = hb_marka(c.m.ozel("marka"))
    if marka is not None:
        ad = c.ad or str(c.m.ozel("ad") or "")
        if marka == "İzeltaş" and re.match(r"elta\b", _n(ad)):
            g = min(g, 0.75)
        return marka, g, "master"
    if _bos(c.m.ozel("marka")):
        onek = _ad_marka_oneki(c.ad)
        if onek is not None:
            return onek, 0.75, "ad"
    return None, 0.0, None


def _h_urun_adi(c):
    ad = c.ad or str(c.m.ozel("ad") or "")
    ad = re.sub(r"\s+", " ", ad).strip()
    if not ad:
        return None
    kaynak = "master" if c.m.ozel("ad") else "ad"
    belirsiz = []
    duz = baslik_duzeni(ad, belirsiz) if ADI_BASLIK_DUZENI else ad
    marka, mg, _k = _marka_cozum(c)
    if marka is None:
        return duz, 0.5, kaynak
    onek = _ad_marka_oneki(duz)
    if onek is not None and onek != marka:

        return _marka_onek(duz, marka), 0.65, kaynak
    guven = 0.9 if mg >= 0.9 else 0.8
    if belirsiz:
        guven = min(guven, 0.80)
    return _marka_onek(duz, marka), guven, kaynak


def _h_stok_kodu(c):
    k = _kod_metni(c.m.ozel("kod"))
    if not k or len(k) < 2 or re.search(r"\s", k):
        return None
    return k, 0.97, "master"


def _h_barkod(c):
    b = _kod_metni(c.m.ozel("barkod"))
    if not b or not re.fullmatch(r"\d{5,20}", b):
        return None
    if len(b) == 13:
        return b, 0.97, "master"
    if len(b) in (15, 17) and b.startswith("6000000"):
        return b, 0.95, "master"
    return b, 0.8, "master"


def _h_marka(c):
    marka, g, k = _marka_cozum(c)
    return (marka, g, k) if marka is not None else None


def _h_kdv(c):
    opts = c.opts()
    master_kdv = c.m.ozel("kdv")
    sayi, kaynak, guven = None, "sabit", 0.85
    if not _bos(master_kdv):
        v = _sayi(master_kdv)
        if v is not None and v in (0.0, 1.0, 8.0, 10.0, 18.0, 20.0):
            sayi, kaynak, guven = v, "master", 0.97
    if sayi is None:
        sayi = 20.0
    if opts:
        o = _oturt(str(int(sayi)), opts)
        return (o, guven, kaynak) if o is not None else None
    ondalikli = c.slug in _KDV_ONDALIKLI
    return (("%.1f" % sayi) if ondalikli else str(int(sayi))), guven, kaynak


def _h_gorsel(n):
    def h(c):
        u = gorsel_url(c.m.gorsel(n))
        if u is None:
            return None
        return u, (_gorsel_guven(u) if n == 1 else min(0.85, _gorsel_guven(u))), "master"
    return h


def _h_aciklama(c):
    t = aciklama_temizle(c.m.ozel("aciklama"))
    return (t, 0.85, "master") if t else None


def _h_desi(c):
    return None


_RE_GARANTI_YOK = re.compile(r"\bgarantisiz\b|\bgaranti\s*(?:yok|disi)\b|\bgaranti\s*kapsami\s*disi")
_RE_GARANTI_ONCE = re.compile(r"(?<![\d.,/])(\d{1,2})\s*(?:(yil|sene)|(ay))(?:lik)?\s*garanti")
_RE_GARANTI_SONRA = re.compile(r"\bgaranti\w*\s*(?:suresi)?\s*[:=-]?\s*(\d{1,2})\s*(?:(yil|sene)|(ay))\b")


def garanti_ifadesi(ad):

    n = _n(ad)
    if _RE_GARANTI_YOK.search(n):
        return ("yok", None)
    m = _RE_GARANTI_ONCE.search(n) or _RE_GARANTI_SONRA.search(n)
    if not m:
        return None
    ay = int(m.group(1)) * (12 if m.group(2) else 1)
    return ("ay", ay) if 1 <= ay <= 240 else None


def garanti_alternatifleri(secenekler=None):

    out = []
    for ay, neden in ((GARANTI_ONERI_AY, "yasal asgari (6502 sayılı TKHK: dayanıklı tüketim malı için 2 yıl)"),
                      (GARANTI_ESKI_UYGULAMA_AY, "önceki uygulama (referans şablonlarda 12 ay)")):
        deger = str(ay)
        if secenekler:
            deger = _oturt(deger, [x for x in secenekler if not _bos(x)])
            if deger is None:
                continue
        out.append({"ay": ay, "deger": deger, "neden": neden})
    return out


def _h_garanti(c):

    opts = c.opts()
    acik = garanti_ifadesi(c.ad)
    if acik is not None:
        if acik[0] == "yok":
            if not opts:
                return 0, GARANTI_ONERI_GUVEN, "ad"
            o = _oturt("0", opts)
            return (o, GARANTI_ONERI_GUVEN, "ad") if o is not None else None
        ay = acik[1]
        guven = 0.9 if ay >= GARANTI_ONERI_AY else GARANTI_ONERI_GUVEN
        if opts:
            o = _oturt(str(ay), opts)
            return (o, guven, "ad") if o is not None else None
        return ay, guven, "ad"
    if opts:
        o = _oturt(str(GARANTI_ONERI_AY), opts)
        return (o, GARANTI_ONERI_GUVEN, "sabit") if o is not None else None
    return GARANTI_ONERI_AY, GARANTI_ONERI_GUVEN, "sabit"


_RE_SET_KELIME = re.compile(r"\b(?:set|seti|takim|takimi|tk)\b|tornavidaset")
_RE_N_LI = re.compile(r"\b(\d{1,3})\s*(?:li|lu)\b(?!\s*(?:paket|adet))")
_RE_N_PARCA = re.compile(r"\b(\d{1,3})\s*(?:parca|parcali)\b")
_RE_N_P = re.compile(r"\b(\d{1,3})\s*p\b")
_RE_ADET = re.compile(r"\(\s*(\d{1,5})\s*adet\s*\)|\b(\d{1,5})\s*adet\s*$")


_RE_TAKIM_TASIYICI = re.compile(r"\btakim\s+(?:canta\w*|dolap\w*|sandik\w*|kizag\w*|araba\w*|tezgah\w*|sehpa\w*|kutu\w*|"
                                r"tabure\w*|pano\w*)")


def _set_bilgisi(c):

    n = _RE_TAKIM_TASIYICI.sub(" ", c.n)
    sayi, acik = None, False
    m = _RE_N_PARCA.search(n)
    if m:
        sayi, acik = int(m.group(1)), True
    if sayi is None:
        m = _RE_N_LI.search(n)
        if m:
            sayi = int(m.group(1))
    if sayi is None and re.search(r"tornavidaset", n):
        m = _RE_N_P.search(n)
        if m:
            sayi = int(m.group(1))
    is_set = bool(_RE_SET_KELIME.search(n)) or sayi is not None
    return is_set, sayi, acik


def _adet(c):
    m = _RE_ADET.search(c.f)
    if not m:
        return None
    return int(m.group(1) or m.group(2))


def _tornavida_turu(c):
    n = c.n
    if "kontrol kalemi" in n:
        return None
    if not re.search(r"tornavida|sungusu|klemens", n):
        return None
    is_set, _sayi_, _acik = _set_bilgisi(c)
    if is_set:
        return "Tornavida Seti", 0.85
    tur = set()
    if re.search(r"\btorx\b|\bstar\b", n):
        tur.add("torx")
    if re.search(r"\bpz\d*x?\d*\b|\bpz\b|pozidriv", n):
        tur.add("pozidriv")
    if re.search(r"\byildiz\b|\bph\d*x?\d*\b|\bph\b|phillips", n):
        tur.add("yildiz")
    if re.search(r"\bduz\b|\bsl\b|slotted", n):
        tur.add("duz")
    if re.search(r"\ballen\b", n):
        tur.add("allen")
    if re.search(r"\baltigen\b|\bhex\b", n):
        tur.add("altigen")
    if re.search(r"\blokma\b", n):
        tur.add("lokma")
    if re.search(r"\bdegisken\b", n):
        tur.add("degisken")
    if "pozidriv" in tur:
        tur.discard("yildiz")
    if len(tur) != 1:
        return None
    ad = {"torx": "Torx Uçlu Tornavida", "pozidriv": "Pozidriv Tornavida", "yildiz": "Yıldız Tornavida",
          "duz": "Düz Tornavida", "allen": "Allen Tornavida", "altigen": "Altıgen Tornavida",
          "lokma": "Lokma Tornavida", "degisken": "Değişken Uçlu Tornavida"}[next(iter(tur))]
    return ad, 0.85


def _kablo_bagi_turu(c):
    if re.search(r"\bklips|\bklipsi", c.n) and not re.search(r"kelepce|kablo bagi|\bbag\b", c.n):
        opts = c.opts()
        if opts and _oturt("Kablo Klipsi", opts):
            return "Kablo Klipsi", 0.75
    return "Kablo Bağı", 0.9


_OTO_KAP = r"\bsehpa|\bdolap|\bcanta|\bsandik|\bcekmece|\barabasi|\bmasasi|\bkizagi|\btakim"


def _oto_servis_turu(c):
    n = c.n
    if re.search(r"cekmece\s+rayi?\b", n):
        return None
    if re.search(r"tel\s+firca", n):
        return "Tel Fırça", 0.8
    if re.search(r"\bsprey", n):
        return "Sprey", 0.8
    if re.search(r"\badaptor", n):
        return "Adaptör", 0.8
    if re.search(r"\btornavida\s+ucu\b|\bbits\b", n):
        return "Tornavida Ucu", 0.75
    if re.search(r"\bvantuz", n):
        return "Vantuzlu", 0.7
    if re.search(r"\banahtar", n) and not re.search(_OTO_KAP, n):
        return "Anahtar", 0.8
    return "Oto Servis Ekipmanları", 0.65


def _zimba_turu(c):
    n = c.n
    if re.search(r"\bhavali\b", n):
        return "Havalı", 0.8
    if re.search(r"\belektrikli\b", n):
        return "Elektrikli", 0.8
    if re.search(r"civi\s+cakma", n):
        return "Çivi Çakma Makinesi", 0.8
    if re.search(r"zimba\s+makinesi|zimba\s+tabancasi", n):
        return "Zımba Makinesi", 0.8
    return None


_TURU = {"Tornavida": _tornavida_turu, "Kablo-Bagi": _kablo_bagi_turu, "Oto-Servis-Ekipmanlari": _oto_servis_turu,
         "-Zimba-Cakma": _zimba_turu}


def _h_turu(c):
    fn = _TURU.get(c.slug)
    if fn is None:
        return None
    r = fn(c)
    if r is None:
        return None
    return r[0], r[1], ("sabit" if c.slug == "Kablo-Bagi" and r[0] == "Kablo Bağı" else "ad")


def _h_motor_gucu(c):
    if c.slug != "Su-Motorlari-ve-Pompalar":
        return None
    opts = c.opts()
    if not opts:
        return None
    m = re.search(r"(?<![\d.,/])(\d+(?:[.,]\d+)?)\s*hp\b", c.f)
    deger = None
    if m:
        deger = m.group(1)
    else:
        k = re.search(r"(?<![\d.,])(\d)\s*/\s*(\d)\s*hp\b", c.f)
        if k and int(k.group(2)) > 0:
            deger = repr(round(int(k.group(1)) / float(int(k.group(2))), 3))
    if deger is None:
        return None
    x = float(deger.replace(",", "."))
    t = ("%g" % x).replace(".", ",")
    o = _ilk_oturan(["%s hp" % t, "%s hp" % ("%.2f" % x).replace(".", ","), "%s hp" % ("%.1f" % x).replace(".", ",")], opts)
    return (o, 0.8, "ad") if o is not None else None


def _uzatma(c):
    return c.slug == "Uzatma-Kablosu---Grup-Priz" or (c.slug is None and _w(c, r"\buzatma\b|\bgrup priz\b"))


def _var_yok(opts, var):
    return _ilk_oturan(["Var" if var else "Yok", "Evet" if var else "Hayır"], opts)


def _h_uzatma_anahtar(c):
    if not _uzatma(c):
        return None
    opts = c.opts() or ["Var", "Yok"]
    if re.search(r"\banahtarsiz\b|\bsalter\s*siz\b", c.n):
        return _var_yok(opts, False), 0.8, "ad"
    if re.search(r"\banahtarli\b|\bsalterli\b|\bsalter\b", c.n):
        return _var_yok(opts, True), 0.8, "ad"
    return None


def _h_uzatma_typec(c):
    if not _uzatma(c):
        return None
    if re.search(r"\btype\s*c\b|\btip\s*c\b|\busb\s*c\b|\btypec\b", c.n):
        o = _var_yok(c.opts() or ["Var", "Yok"], True)
        return (o, 0.8, "ad") if o else None
    return None


def _h_uzatma_usb(c):
    if not _uzatma(c):
        return None
    if re.search(r"\btype\s*c\b|\btip\s*c\b|\busb\s*c\b", c.n):
        return None
    if re.search(r"\busb\b", c.n):
        o = _var_yok(c.opts() or ["Var", "Yok"], True)
        return (o, 0.8, "ad") if o else None
    return None


def _h_uzatma_priz(c):
    if not _uzatma(c):
        return None
    opts = c.opts()
    if not opts:
        return None
    m = (re.search(r"\b(\d{1,2})\s*(?:li|lu)\s*(?:grup\s*)?priz", c.n)
         or re.search(r"\b(\d{1,2})\s*prizli\b", c.n)
         or re.search(r"\bpriz\s*sayisi\s*(\d{1,2})\b", c.n))
    if not m:
        return None
    o = _oturt(str(int(m.group(1))), opts)
    return (o, 0.8, "ad") if o is not None else None


def _h_uzatma_kablo(c):
    if not _uzatma(c):
        return None
    opts = c.opts()
    if not opts:
        return None
    m = re.search(r"(?<![\d.,/x])(\d+(?:[.,]\d+)?)\s*(?:m|mt|metre)\b", c.f)
    if not m:
        return None
    x = float(m.group(1).replace(",", "."))
    o = _ilk_oturan(["%s m" % ("%g" % x).replace(".", ",")], opts)
    return (o, 0.85, "ad") if o is not None else None


_RENK = {"siyah": "Siyah", "beyaz": "Beyaz", "kirmizi": "Kırmızı", "mavi": "Mavi", "yesil": "Yeşil", "sari": "Sarı",
         "turuncu": "Turuncu", "gri": "Gri", "mor": "Mor", "pembe": "Pembe", "kahverengi": "Kahverengi",
         "lacivert": "Lacivert", "bordo": "Bordo", "gumus": "Gümüş", "antrasit": "Antrasit", "turkuaz": "Turkuaz",
         "seffaf": "Şeffaf", "krem": "Krem", "bej": "Bej", "haki": "Haki", "fusya": "Fuşya"}
_RENK_DISLA = re.compile(r"\b(?:siyah|beyaz|gri|altin|gumus)\s+(?:oksit|nikel|krom|kaplama|kapli|oksitli|boyali)\b|"
                         r"\b(?:altin|gumus)\s+kaplama")


def _h_renk(c):
    n = _RENK_DISLA.sub(" ", c.n)
    bulunan = []
    for k, v in _RENK.items():
        if re.search(r"\b%s\b" % k, n) and v not in bulunan:
            bulunan.append(v)
    if len(bulunan) != 1:
        return None
    opts = c.opts()
    if opts:
        o = _oturt(bulunan[0], opts)
        return (o, 0.85, "ad") if o is not None else None
    return bulunan[0], 0.55, "ad"


_MALZEME = [
    (r"paslanmaz|\binox\b", ["Paslanmaz Çelik"]),
    (r"\balumin\w*|\baliminyum\b", ["Alüminyum"]),
    (r"krom\s+vanadyum|\bcr\s*-?\s*v\b|\bcrv\b", ["Krom Vanadyum"]),
    (r"\bcelik\b", ["Çelik"]),
    (r"\bbakir\b", ["Bakır"]),
    (r"\bpirinc\b", ["Pirinç"]),
    (r"\bplastik\b", ["Plastik"]),
    (r"\bahsap\b", ["Ahşap"]),
    (r"\bkaucuk\b", ["Kauçuk"]),
]
_MAL_PARCA = {"agiz", "uc", "uclu", "sap", "sapli", "kafa", "bas", "tutacak", "kol", "govde", "kapak", "kilif", "kilifli",
              "kapli", "kaplama", "kaplamali", "kutu", "kutulu", "canta", "cantali", "ayak", "ucu", "yedek", "kasa",
              "kasali"}
_MAL_IS = {"kesme", "kesici", "kesim", "delme", "isleme", "testere", "testeresi", "panc", "matkap", "freze", "zimpara",
           "torpu", "bicagi", "makas", "makasi", "sac", "kilavuz", "icin"}


def _h_malzeme(c):

    kel = c.n.split()
    bulunan = []
    for rx, adaylar in _MALZEME:
        for m in re.finditer(rx, c.n):
            on = len(c.n[:m.start()].split())
            sonraki = kel[on + len(m.group(0).split()): on + len(m.group(0).split()) + 3]
            onceki = kel[max(0, on - 1):on]
            if sonraki and sonraki[0] in _MAL_PARCA:
                continue
            if sonraki and sonraki[0] == "kilitli" and not (len(sonraki) > 1 and sonraki[1] == "kelepce"):
                continue
            if set(sonraki) & _MAL_IS or (onceki and onceki[0] in _MAL_IS):
                continue
            if adaylar not in bulunan:
                bulunan.append(adaylar)
            break
    if len(bulunan) != 1:
        return None
    opts = c.opts()
    if opts:
        o = _ilk_oturan(bulunan[0], opts)
        return (o, 0.8, "ad") if o is not None else None
    return bulunan[0][0], 0.55, "ad"


def _h_parca_sayisi(c):
    opts = c.opts()
    if not opts:
        return None
    is_set, sayi, acik = _set_bilgisi(c)
    if sayi is None or sayi < 2:
        return None
    adaylar = ["%d Parça" % sayi, "%d'li" % sayi, "%d'lı" % sayi, "%d'lu" % sayi, "%d'lü" % sayi, "%d lu" % sayi, "%d li" % sayi]
    o = _ilk_oturan(adaylar, opts)
    return (o, 0.85 if acik else 0.8, "ad") if o is not None else None


_RE_BOYUT_OLCU = re.compile(
    r"(?<![\d.,/x-])(\d+(?:[.,]\d+)?)(?:\s*x\s*(\d+(?:[.,]\d+)?))?(?:\s*x\s*(\d+(?:[.,]\d+)?))?\s*mm\b(?!-)")


def _h_boyut(c):

    opts = c.opts()
    if not opts:
        return None
    ad = re.sub(r"\(\s*\d+\s*adet\s*\)", " ", c.f)
    ad = re.sub(r"\s*-\s*", "-", ad)
    if re.search(r"\d\s*/\s*\d", ad):
        return None
    eslesen = list(_RE_BOYUT_OLCU.finditer(ad))
    if len(eslesen) != 1:
        return None
    parcalar = [g for g in eslesen[0].groups() if g]
    sayilar = []
    for p in parcalar:
        x = float(p.replace(",", "."))
        sayilar.append(("%g" % x).replace(".", ","))
    adaylar = [(" x ".join(sayilar)) + " mm", "x".join(sayilar) + "mm"]
    o = _ilk_oturan(adaylar, opts)
    return (o, 0.8, "ad") if o is not None else None


def _h_paket_ici(c):
    opts = c.opts()
    if not opts:
        return None
    n = _adet(c)
    if n is None:
        return None
    o = _ilk_oturan([str(n), "%d Adet" % n], opts)
    return (o, 0.8, "ad") if o is not None else None


def _h_adet(c):
    opts = c.opts()
    if not opts:
        return None
    n = _adet(c)
    if n is None:
        return None
    o = _ilk_oturan(["%d Adet" % n, str(n)], opts)
    return (o, 0.75, "ad") if o is not None else None


def _h_setli(c):
    opts = c.opts()
    if not opts:
        return None
    is_set, _s, acik = _set_bilgisi(c)
    if not is_set:
        return None
    o = _ilk_oturan(["Setli Ürün", "Setli"], opts)
    return (o, 0.85 if (acik or re.search(r"\bset|\btakim", c.n)) else 0.8, "ad") if o is not None else None


_MENSEI_TERCIH = {"TR": "TR - (Türkiye)", "TW": "TW - (Tayvan)", "CN": "CN - (Çin Halk Cumhuriyeti)",
                  "DE": "DE - (Almanya)", "IT": "IT - (İtalya)", "ES": "ES - (İspanya)", "JP": "JP - (Japonya)"}
_MENSEI_AD = {"turkiye": "TR", "tayvan": "TW", "cin": "CN", "almanya": "DE", "italya": "IT", "ispanya": "ES", "japonya": "JP"}


def _h_mensei(c):

    opts = c.opts()
    if not opts:
        return None
    kaynak_metin = _f(c.aciklama() + " " + c.ad)
    metin = _TAG_RE.sub(" ", kaynak_metin)
    kod, guven = None, 0.6
    m = re.search(r"mensei\s*[:=-]\s*([a-z]{2}\b|[a-z ]{3,12})", metin)
    if m:
        v = m.group(1).strip()
        kod = v.upper() if len(v) == 2 else _MENSEI_AD.get(v.split()[0] if v.split() else v)
    if kod is None:
        m = re.search(r"made in ([a-z]+)", metin)
        if m:
            kod = _MENSEI_AD.get({"germany": "almanya", "turkey": "turkiye", "china": "cin", "taiwan": "tayvan",
                                  "italy": "italya", "spain": "ispanya", "japan": "japonya"}.get(m.group(1), ""))
            guven = 0.7
    if kod is None or kod not in _MENSEI_TERCIH:
        return None
    o = _oturt(_MENSEI_TERCIH[kod], opts)

    if o is None or o != _MENSEI_TERCIH[kod]:
        return None
    return o, guven, "master"


_ETIKET = {
    "urunadi": _h_urun_adi, "urunismi": _h_urun_adi, "urunbasligi": _h_urun_adi,
    "saticistokkodu": _h_stok_kodu, "stokkodu": _h_stok_kodu, "merchantsku": _h_stok_kodu,
    "barkod": _h_barkod, "barcode": _h_barkod,
    "marka": _h_marka,
    "kdv": _h_kdv, "kdvorani": _h_kdv, "taxvatrate": _h_kdv,
    "urunaciklamasi": _h_aciklama, "aciklama": _h_aciklama, "urunaciklamasi2": _h_aciklama,
    "desi": _h_desi, "kg": _h_desi,
    "garantisuresiay": _h_garanti, "garantisuresi": _h_garanti, "garantisureay": _h_garanti,
    "turu": _h_turu,
    "motorgucu": _h_motor_gucu,
    "anahtar": _h_uzatma_anahtar, "typec": _h_uzatma_typec, "usbcikisi": _h_uzatma_usb,
    "prizsayisi": _h_uzatma_priz, "kablo": _h_uzatma_kablo,
    "renk": _h_renk,
    "malzeme": _h_malzeme, "materyal": _h_malzeme,
    "parcasayisi": _h_parca_sayisi,
    "boyut": _h_boyut,
    "paketiciurunsayisi": _h_paket_ici, "adet": _h_adet,
    "setlitekil": _h_setli,
    "mensei": _h_mensei,
}
_GORSEL_RE = re.compile(r"^(?:gorsel|image)(\d{1,2})$")

_VERI_ISTEMEYEN = {_h_urun_adi, _h_stok_kodu, _h_barkod, _h_marka, _h_aciklama, _h_desi, _h_garanti, _h_kdv}
VERISIZ_TAVAN = 0.85


def _isleyici(etiket):
    q = _sq(etiket)
    h = _ETIKET.get(q)
    if h is not None:
        return h
    m = _GORSEL_RE.match(q)
    if m and 1 <= int(m.group(1)) <= 10:
        return _h_gorsel(int(m.group(1)))
    return None


def cikar(alan_etiketi, urun_adi, kategori=None, secenekler=None, master_satiri=None):

    yok = (None, 0.0, None)
    h = _isleyici(alan_etiketi)
    if h is None:
        return yok
    try:
        slug = kategori_slug(kategori)
        c = _Ctx(alan_etiketi, str(urun_adi).strip() if not _bos(urun_adi) else "", slug, _Master(master_satiri), secenekler)
        r = h(c)
        if r is None:
            return yok
        deger, guven, kaynak = r
        if deger is None:
            return yok
        if h not in _VERI_ISTEMEYEN and not getattr(h, "__qualname__", "").startswith("_h_gorsel") \
                and not _sablon_verisi().get("sablonlar"):
            guven = min(float(guven), VERISIZ_TAVAN)
        opts = _secenek_listesi(secenekler, alan_etiketi)
        if opts:
            o = _oturt(deger, opts)
            if o is None:
                return yok
            deger = o
        return deger, round(float(guven), 2), kaynak
    except (TypeError, ValueError, KeyError, IndexError, AttributeError) as e:
        _uyar("%s: %s: %s" % (alan_etiketi, type(e).__name__, e))
        return yok


def sinif(guven):

    if guven is None:
        return "sor"
    g = float(guven) + 1e-9
    return "otomatik" if g >= ESIK_OTOMATIK else ("oneri" if g >= ESIK_ONERI else "sor")


_SKIP_SAYFA = {"Şablon Bilgileri ve Standartlar", "Hidden-LoopUp", "product-type-and-category", "attribute-mappings"}


def _hucre_metni(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return str(int(v)) + ".0" if v.is_integer() else repr(v)
    s = str(v).strip()
    return s or None


def veri_uret(sablon_klasoru, cikti=None, max_liste=5000):

    import datetime
    import openpyxl
    from openpyxl.utils import column_index_from_string, get_column_letter

    def aralik(f):
        m = re.match(r"(?:'?(?P<sh>[^'!]+)'?!)?\$?(?P<c1>[A-Z]+)\$?(?P<r1>\d+)(?::\$?(?P<c2>[A-Z]+)\$?(?P<r2>\d+))?\s*$", f.strip())
        if not m:
            return None
        return (m.group("sh"), column_index_from_string(m.group("c1")), int(m.group("r1")),
                column_index_from_string(m.group("c2") or m.group("c1")), int(m.group("r2") or m.group("r1")))

    listeler, liste_no, sablonlar = {}, {}, {}
    for dosya in sorted(os.listdir(sablon_klasoru)):
        if not dosya.lower().endswith(".xlsx") or dosya.startswith("~$"):
            continue
        wb = openpyxl.load_workbook(os.path.join(sablon_klasoru, dosya), read_only=False, data_only=True)
        sayfalar = [s for s in wb.sheetnames if s not in _SKIP_SAYFA]
        if len(sayfalar) != 1:
            _uyar("%s: beklenen 1 veri sayfası, bulunan %s" % (dosya, sayfalar))
            if not sayfalar:
                continue
        ws = wb[sayfalar[0]]
        gizli = wb["Hidden-LoopUp"] if "Hidden-LoopUp" in wb.sheetnames else None
        kolonlar = []
        for k in range(1, ws.max_column + 1):
            et = ws.cell(3, k).value
            if et is None:
                continue
            kolonlar.append({"no": k, "harf": get_column_letter(k), "etiket": str(et).strip(),
                             "zorunlu": str(ws.cell(2, k).value or "").strip().lower() == "zorunlu",
                             "anahtar": None, "liste": None, "liste_boyut": 0})
        kol_no = {k["no"]: k for k in kolonlar}
        for dv in ws.data_validations.dataValidation:
            if str(dv.type).lower() != "list" or not dv.formula1:
                continue
            f = str(dv.formula1)
            if f.startswith('"'):
                degerler = [x.strip() for x in f.strip('"').split(",") if x.strip()]
            else:
                a = aralik(f)
                if a is None:
                    _uyar("%s: DV formülü çözülemedi: %s" % (dosya, f))
                    continue
                sh, c1, r1, c2, r2 = a
                kaynak = wb[sh] if sh and sh in wb.sheetnames else ws
                degerler = []
                for r in range(r1, r2 + 1):
                    for cc in range(c1, c2 + 1):
                        t = _hucre_metni(kaynak.cell(r, cc).value)
                        if t is not None:
                            degerler.append(t)
            for parca in str(dv.sqref).split():
                m = re.match(r"([A-Z]+)\d+(?::([A-Z]+)\d+)?$", parca)
                if not m:
                    continue
                ca, cb = column_index_from_string(m.group(1)), column_index_from_string(m.group(2) or m.group(1))
                for k in range(ca, cb + 1):
                    kol = kol_no.get(k)
                    if kol is None or kol["liste"] is not None or kol["liste_boyut"]:
                        continue
                    kol["liste_boyut"] = len(degerler)
                    if len(degerler) <= max_liste:
                        anahtar = tuple(degerler)
                        if anahtar not in liste_no:
                            liste_no[anahtar] = "L%03d" % (len(liste_no) + 1)
                            listeler[liste_no[anahtar]] = list(degerler)
                        kol["liste"] = liste_no[anahtar]
        if "attribute-mappings" in wb.sheetnames:
            for row in wb["attribute-mappings"].iter_rows(min_row=1, values_only=True):
                if len(row) >= 4 and isinstance(row[1], (int, float)) and row[2] is not None:
                    kol = kol_no.get(int(row[1]) + 1)
                    if kol is not None and kol["etiket"] == str(row[2]).strip():
                        kol["anahtar"] = str(row[3]).strip() if row[3] is not None else None
        ptc = [None, None]
        if "product-type-and-category" in wb.sheetnames:
            p = wb["product-type-and-category"]
            for i, h in enumerate((p.cell(2, 1).value, p.cell(2, 2).value)):
                ptc[i] = int(h) if isinstance(h, (int, float)) else None
        std = []
        if "Şablon Bilgileri ve Standartlar" in wb.sheetnames:
            sw = wb["Şablon Bilgileri ve Standartlar"]
            for r in range(5, sw.max_row + 1):
                ad, zo = sw.cell(r, 1).value, sw.cell(r, 2).value
                if ad and zo and str(zo).strip().lower() == "zorunlu":
                    std.append(str(ad).strip())
        slug = os.path.splitext(dosya)[0]
        sablonlar[slug] = {"dosya": dosya, "sayfa": sayfalar[0], "product_type_id": ptc[0], "category_id": ptc[1],
                           "baslik_satiri": 3, "zorunlu_satiri": 2, "veri_satiri": 4, "kolonlar": kolonlar,
                           "standart_zorunlu": std}
    veri = {"meta": {"uretim_tarihi": datetime.date.today().isoformat(), "sablon_sayisi": len(sablonlar),
                     "max_liste": max_liste, "kaynak": "data/sablonlar/kategori/HepsiBurada"},
            "listeler": listeler, "sablonlar": sablonlar}
    if cikti:
        with open(cikti, "w", encoding="utf-8") as fh:
            json.dump(veri, fh, ensure_ascii=False, separators=(",", ":"))
    return veri
