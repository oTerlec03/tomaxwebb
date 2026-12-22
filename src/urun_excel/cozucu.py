from __future__ import annotations

import html
import math
import re
import unicodedata

ESIK_OTOMATIK = 0.90
ESIK_ONERI = 0.60
SECENEK_GOSTER = 60

_TR = str.maketrans({"ı": "i", "İ": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g", "ç": "c", "Ç": "c",
                     "ö": "o", "Ö": "o", "ü": "u", "Ü": "u", "â": "a", "î": "i", "û": "u"})


def fold(s) -> str:

    if s is None:
        return ""
    t = unicodedata.normalize("NFKC", str(s)).translate(_TR).lower()
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip()


def bos_mu(v) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


_RE_GORSEL = re.compile(r"^(?:gorsel|resim|image|foto)[ _]*(?:linki)?[ _-]*(\d+)\b")
_RE_ID_KOD = re.compile(r"^(?:stok kodu|model kodu|grup kodu|satici stok kodu.*|urun kodu|productidentifier|varyant grup id)$")


def cekirdek_anahtar(etiket: str):

    f = fold(etiket)
    if not f:
        return None
    m = _RE_GORSEL.match(f)
    if m:
        return ("gorsel", int(m.group(1)))
    if _RE_ID_KOD.match(f):
        return ("kod", 0)
    if f.startswith("barkod") or f == "ean":
        return ("barkod", 0)
    if f in ("urun adi", "name [tr]"):
        return ("ad", 0)
    if f.startswith("description [tr]") or f == "shortdescription":
        return ("aciklama_kisa", 0)
    if re.match(r"^(?:urun )?aciklama(?:si)?$", f) or f == "summary":
        return ("aciklama", 0)
    if re.search(r"\bfiyat", f):
        return ("fiyat", 0)
    if f in ("stok adedi", "stok miktari", "urun stok adedi", "stok", "quantity"):
        return ("stok", 0)
    if f in ("kdv", "kdv orani"):
        return ("kdv", 0)
    if f == "europe1pricefactory_ptg":
        return ("kdv_ptg", 0)
    if f == "para birimi":
        return ("para_birimi", 0)
    if f in ("desi", "deci"):
        return ("desi", 0)
    return None


_RE_YASAK_SATIR = re.compile(r"kargo bilgisi|fiyat.{0,25}adet icin|^#|(\s#\w+){2,}|^\W*marka\s*:")
_RE_SATIR_AYIRAC = re.compile(r"(<\s*br\s*/?\s*>|</\s*(?:p|div|li|tr|h\d)\s*>|[\r\n]+)", re.I)


def aciklama_temizle(metin, html_koru: bool) -> str:

    if bos_mu(metin):
        return ""
    t = str(metin)
    t = re.sub(r"(?is)<\s*(script|style)[^>]*>.*?<\s*/\s*\1\s*>", " ", t)
    if html_koru:
        parca = _RE_SATIR_AYIRAC.split(t)
        cikti = []
        for i in range(0, len(parca), 2):
            icerik = parca[i]
            ayirac = parca[i + 1] if i + 1 < len(parca) else ""
            d = fold(html.unescape(re.sub(r"<[^>]+>", " ", icerik)))
            if _RE_YASAK_SATIR.search(d):
                continue
            cikti.append(icerik + ayirac)
        sonuc = "".join(cikti).strip()
        return sonuc if fold(re.sub(r"<[^>]+>", " ", sonuc)) else ""
    t = re.sub(r"(?i)<\s*br\s*/?\s*>|</\s*(p|div|li|tr|h\d)\s*>", "\n", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t).replace("\u00a0", " ")
    satirlar = []
    for s in re.split(r"[\r\n]+", t):
        d = fold(s)
        if not d:
            continue
        if _RE_YASAK_SATIR.search(d):
            continue
        satirlar.append(re.sub(r"[ \t]+", " ", s).strip())
    return "\n".join(satirlar).strip()


def _html_koru(pz: str) -> bool:
    return pz in ("trendyol", "ptt")


def _pz_aciklama_temizle(pz: str, metin):
    if pz == "hepsiburada":
        try:
            from .kurallar import modul_yukle
            m = modul_yukle("hepsiburada")
            f = getattr(m, "aciklama_temizle", None)
            if f is not None:
                return f(metin) or ""
        except Exception:
            pass
    return None


def _pz_gorsel_url(pz: str, url):
    if pz == "hepsiburada":
        try:
            from .kurallar import modul_yukle
            f = getattr(modul_yukle("hepsiburada"), "gorsel_url", None)
            if f is not None:
                return f(url)
        except Exception:
            return url
    return url


KURAL_ONCELIKLI = {"hepsiburada": {"ad"}}


_RE_TR_BINLIK = re.compile(r"[+-]?[1-9]\d{0,2}(?:\.\d{3})+")


def sayi_ayikla(v):

    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        try:
            f = float(v)
        except OverflowError:
            return None
        return f if math.isfinite(f) else None
    t = str(v).strip().replace("\u00a0", "").replace(" ", "")
    t = re.sub(r"(?i)(?:tl|try|\u20ba|%)", "", t)
    if not t or re.search(r"[eE]", t):
        return None
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        if re.fullmatch(r"[+-]?[1-9]\d{0,2},\d{3}", t):
            return None
        t = t.replace(",", "") if t.count(",") > 1 else t.replace(",", ".")
    elif "." in t:
        if _RE_TR_BINLIK.fullmatch(t):
            t = t.replace(".", "")
        elif t.count(".") > 1:
            return None
    try:
        f = float(t)
    except (ValueError, OverflowError):
        return None
    return f if math.isfinite(f) else None


def sayisal_gecerli(anahtar, deger, pz=None):

    f = sayi_ayikla(deger)
    if f is None:
        return False, "%s sayı olmalı: %r" % (anahtar, str(deger)[:30])
    if anahtar == "desi":
        if not (0 < f <= 1000) or (pz == "koctas" and f < 1):
            return False, "desi %s olmalı (en çok 1000): %r" % ("en az 1" if pz == "koctas" else "0'dan büyük", str(deger)[:30])
    elif anahtar == "fiyat":
        if not (0.005 <= f <= 10_000_000):
            return False, "fiyat 0'dan büyük ve en çok 10.000.000 olmalı: %r" % (str(deger)[:30],)
    elif anahtar == "stok":
        if f < 0 or f > 1_000_000 or f != int(f):
            return False, "stok 0 ya da tam sayı olmalı (en çok 1.000.000): %r" % (str(deger)[:30],)
    elif anahtar == "kdv":
        if f not in (0, 1, 10, 20):
            return False, "KDV %%0/%%1/%%10/%%20 olmalı: %r" % (str(deger)[:30],)
    return True, None


def _sayi(v):
    f = sayi_ayikla(v)
    if f is None:
        return None
    return int(f) if f == int(f) else f


def _kdv_ptg(kdv):
    n = _sayi(kdv)
    return "tr-vat-%d" % n if isinstance(n, int) and n in (0, 1, 10, 20) else None


def _liste_uyumu(deger, liste):

    if not liste:
        return deger
    s = str(deger)
    for o in liste:
        if o == s:
            return o
    fs = fold(s)
    for o in liste:
        if fold(o) == fs:
            return o
    n = _sayi(s)
    if n is not None and re.fullmatch(r"[+-]?\d+(?:[.,]\d+)?%?", s.strip()):
        for o in liste:
            if re.fullmatch(r"\s*%?\s*[+-]?\d+(?:[.,]\d+)?\s*%?\s*", str(o)) and _sayi(o) == n:
                return o
    return None


def cekirdek_deger(pz: str, anahtar, n: int, urun: dict):

    if anahtar == "kod":
        return urun.get("kod"), None
    if anahtar == "barkod":
        return urun.get("barkod"), None
    if anahtar == "ad":
        return urun.get("ad"), None
    if anahtar == "aciklama":
        v = _pz_aciklama_temizle(pz, urun.get("aciklama"))
        if v is None:
            v = aciklama_temizle(urun.get("aciklama"), _html_koru(pz))
        return (v or None), (None if v else "açıklama boş")
    if anahtar == "aciklama_kisa":
        v = aciklama_temizle(urun.get("aciklama") or urun.get("ad"), False)
        v = re.sub(r"\s+", " ", v).strip()
        return (v[:150].rstrip() or None), None
    if anahtar == "fiyat":
        return urun.get("fiyat"), (None if urun.get("fiyat") not in (None, "") else "fiyat girilmemiş")
    if anahtar == "stok":
        return urun.get("stok"), (None if urun.get("stok") not in (None, "") else "stok girilmemiş")
    if anahtar == "kdv":
        return urun.get("kdv"), None
    if anahtar == "kdv_ptg":
        return _kdv_ptg(urun.get("kdv")), None
    if anahtar == "para_birimi":
        return "TRY", None
    if anahtar == "desi":
        d = _sayi(urun.get("desi"))
        if d and pz == "koctas" and d < 1:
            return None, "Koçtaş desisi (deci) en az 1 olmalı; girilen %s" % d
        return (d, None) if d else (None, "desi girilmemiş (MASTER'dan alınmaz; form/havuz)")
    if anahtar == "gorsel":
        g = urun.get("gorseller") or []
        u = g[n - 1] if 0 < n <= len(g) else None
        if u is not None:
            u2 = _pz_gorsel_url(pz, u)
            if u2 is None:
                return None, "görsel adresi geçersiz: %r" % str(u)[:60]
            u = u2
        return u, None
    return None, None


SABIT_ONERI = {
    ("koctas", "packagecount"): (1, 0.80, "kargo paketi sayısı: ürün tek koli gönderilir"),
}


def _kayit(kol, **kw):
    r = {"kolon": kol["no"], "harf": kol.get("harf"), "etiket": kol["etiket"], "zorunlu": bool(kol.get("zorunlu")),
         "deger": None, "kaynak": None, "guven": 0.0, "sinif": "bos", "soru": None, "secenekler": None,
         "neden": None, "oneri": None, "oneri_guven": 0.0}
    r.update(kw)
    return r


def _secenek_listesi(kol):
    lst = kol.get("liste")
    return list(lst) if lst else None


def kok_eslesir(a: str, b: str) -> bool:

    if a == b:
        return True
    n = min(len(a), len(b))
    if n < 4:
        return False
    ortak = 0
    for x, y in zip(a, b):
        if x != y:
            break
        ortak += 1
    return ortak >= 4 and ortak >= 0.8 * n


ONERI_DISLA = {("pazarama", "anahtar"), ("hepsiburada", "anahtar")}


_ELEKTRIK_KANIT = re.compile(r"priz|salter|dimmer|cerceve|sigorta|kablo|sensor|isik|kumanda|zil\b|termostat|\bled\b|elektrik|volt|amper|"
                             r"\busb\b|komutator|vavien|vaviyen|ankastre|sivaalti|sivaustu|fisl|kontak")


def kategori_uyumsuz(pz: str, slug, ad) -> bool:

    if (pz, str(slug or "")) not in ONERI_DISLA:
        return False
    return not _ELEKTRIK_KANIT.search(fold(ad))


MASTER_IZINLI = {"marka", "kategori", "alt kategori", "ana kategori", "urun grubu", "kategori adi"}


def master_satiri_kur(urun: dict) -> dict:

    m = {"KOD": urun.get("kod"), "BARKOD": urun.get("barkod"), "Marka": urun.get("marka"),
         "Ürün Adı": urun.get("ad"), "Ürün Açıklaması": urun.get("aciklama"), "Fiyat": urun.get("fiyat"),
         "Stok": urun.get("stok"), "KDV Oranı": urun.get("kdv"), "KDV": urun.get("kdv"),
         "Kategori": urun.get("kategori_adi")}
    for i, g in enumerate(urun.get("gorseller") or [], 1):
        m["Görsel %d" % i] = g
    if urun.get("master"):
        for k, v in urun["master"].items():
            if fold(k) in MASTER_IZINLI:
                m.setdefault(k, v)
    return m


def _buyuk_liste(sema: dict, kol: dict, liste_getir, onbellek: dict):

    anahtar = (id(sema), kol["no"])
    if anahtar not in onbellek:
        try:
            tum = [str(x) for x in liste_getir(sema, kol["no"])]
            onbellek[anahtar] = (set(tum), {fold(x): x for x in tum}) if tum else None
        except Exception:
            onbellek[anahtar] = None
    return onbellek[anahtar]


def coz_urun(pz: str, sema: dict, urun: dict, *, kural_cikar, defter=None, cevaplar=None,
             pratik_zorunlu=None, liste_getir=None, liste_onbellek=None) -> list:

    liste_onbellek = liste_onbellek if liste_onbellek is not None else {}
    cevaplar = {fold(k): v for k, v in (cevaplar or {}).items()}
    pratik = set(fold(x) for x in (pratik_zorunlu or []))
    master = master_satiri_kur(urun)
    kategori = sema.get("slug") or sema.get("kategori_adi")
    onceden = {int(k): v for k, v in (sema.get("onceden_dolu") or {}).items() if not bos_mu(v)}
    sonuc = []
    for kol in sema.get("kolonlar", []):
        etiket = kol["etiket"]
        fe = fold(etiket)
        zorunlu = bool(kol.get("zorunlu")) or fe in pratik
        liste = _secenek_listesi(kol)
        kural_liste = liste or (list(kol.get("oneri_listesi")) if kol.get("oneri_listesi") else None)
        kay = _kayit(kol, zorunlu=zorunlu, soru=kol.get("soru"),
                     secenekler=(liste[:SECENEK_GOSTER] if liste else None))
        kay["liste_boyut"] = len(liste) if liste else int(kol.get("liste_boyut") or 0)
        deger, guven, kaynak, neden = None, 0.0, None, None
        ic = False


        if fe in cevaplar and not bos_mu(cevaplar[fe]):
            ck0 = cekirdek_anahtar(etiket)
            gecerli0, neden0 = (sayisal_gecerli(ck0[0], cevaplar[fe], pz) if ck0 and ck0[0] in ("desi", "fiyat", "stok", "kdv") else (True, None))
            if gecerli0:
                deger, guven, kaynak, ic = cevaplar[fe], 1.0, "kullanici", True
            else:
                kay["neden"] = neden0

        if deger is None and kol["no"] in onceden:
            deger, guven, kaynak, ic = onceden[kol["no"]], 1.0, "sablon", True

        yedek = None
        if deger is None:
            ck = cekirdek_anahtar(etiket)
            if ck:
                dv, neden = cekirdek_deger(pz, ck[0], ck[1], urun)
                if not bos_mu(dv):
                    if ck[0] in KURAL_ONCELIKLI.get(pz, ()):
                        yedek = dv
                    else:
                        deger, guven, kaynak, ic = dv, 1.0, "form", True

        if deger is None and yedek is None and defter is not None:
            try:
                dv, dg = defter.bul(pz, sema.get("slug"), etiket, urun)
            except Exception as e:
                dv, dg = None, 0.0
                kay["neden"] = "defter okunamadı: %s" % type(e).__name__
            if not bos_mu(dv):
                deger, guven, kaynak = dv, float(dg), "defter"

        if deger is None and (pz, fe) in SABIT_ONERI:
            dv, dg, gerekce = SABIT_ONERI[(pz, fe)]
            deger, guven, kaynak = dv, dg, "sabit_oneri"
            kay["neden"] = gerekce

        if deger is None or (kaynak == "defter" and guven < ESIK_OTOMATIK - 1e-9):
            try:
                dv, dg, dk = kural_cikar(pz, etiket, urun.get("ad"), kategori, kural_liste, master)
            except Exception as e:
                dv, dg, dk = None, 0.0, None
                kay["neden"] = "kural hatası: %s" % type(e).__name__
            if not bos_mu(dv):
                if guven < dg or (kaynak == "defter" and guven <= dg):
                    deger, guven, kaynak = dv, float(dg), (dk or "kural")
            elif deger is None:
                kay["oneri_guven"] = float(dg or 0.0)
            if yedek is not None and (deger is None or guven < ESIK_ONERI):

                deger, guven, kaynak = yedek, 0.80, "form_oneri"
                kay["neden"] = "kural modülü doğrulayamadı; girdiğiniz değer öneri olarak bırakıldı"


        if deger is not None and liste:
            kanon = _liste_uyumu(deger, liste)
            if kanon is None:
                kay["neden"] = "değer izinli listede yok: %r" % (deger,)
                deger, guven, kaynak, ic = None, 0.0, None, False
            else:
                deger = kanon
        elif deger is not None and not liste and kol.get("liste_boyut") and not kol.get("oneri_listesi"):

            tam = _buyuk_liste(sema, kol, liste_getir, liste_onbellek) if liste_getir is not None else None
            if tam is None:
                if not ic and guven > 0.80:
                    guven = 0.80
                kay["neden"] = kay["neden"] or "büyük liste doğrulanamadı: değer onay ister"
                ic = False
            else:
                ham, fk = tam
                s = str(deger)
                if s in ham:
                    pass
                elif fold(s) in fk:
                    deger = fk[fold(s)]
                else:
                    kay["neden"] = "değer izinli listede yok: %r" % (deger,)
                    deger, guven, kaynak, ic = None, 0.0, None, False

        if deger is not None and kol.get("veri_tipi") in ("decimal", "whole"):
            f = sayi_ayikla(deger)
            if f is None or (kol["veri_tipi"] == "whole" and f != int(f)):
                kay["neden"] = "sayı olmalı%s: %r" % (" (tam sayı)" if kol["veri_tipi"] == "whole" else "", str(deger)[:30])
                deger, guven, kaynak, ic = None, 0.0, None, False

        if deger is None:
            kay["sinif"] = "sor" if zorunlu else "bos"
            kay["neden"] = kay["neden"] or neden or ("kanıt yok" if zorunlu else None)
        else:
            kay.update(deger=deger, kaynak=kaynak, guven=round(guven, 3))
            if ic or guven >= ESIK_OTOMATIK - 1e-9:
                kay["sinif"] = "otomatik"
            elif guven >= ESIK_ONERI - 1e-9:
                if zorunlu:
                    kay["sinif"] = "oneri"
                else:
                    kay["oneri"], kay["oneri_guven"] = deger, guven
                    kay.update(deger=None, kaynak=None, guven=0.0, sinif="bos")
            else:
                kay["sinif"] = "sor" if zorunlu else "bos"
                kay["oneri"], kay["oneri_guven"] = deger, guven
                kay["neden"] = kay["neden"] or neden
                kay.update(deger=None, kaynak=None, guven=0.0)
        sonuc.append(kay)
    return sonuc


def ozet_say(kayitlar: list) -> dict:

    sayim = {"otomatik": 0, "oneri": 0, "sor": 0, "bos": 0}
    for k in kayitlar:
        sayim[k["sinif"]] = sayim.get(k["sinif"], 0) + 1
    return sayim
