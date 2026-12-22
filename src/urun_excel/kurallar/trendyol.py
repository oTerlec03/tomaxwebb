from os import getenv as _release_env
import json
import os
import re
import unicodedata

from . import _uyari

_HERE = os.path.dirname(os.path.abspath(__file__))
_SEC_PATH = os.path.join(_HERE, "veri", "trendyol_secenekler.json")
_SEC = None


URETICI_ADI = _release_env("KOKPIT_MANUFACTURER", '')
URETICI_MAIL = _release_env("KOKPIT_MANUFACTURER_EMAIL", '')
URETICI_ADRES = _release_env("KOKPIT_MANUFACTURER_ADDRESS", '')
KULLANIM_TALIMATI = "Kullanmadan önce talimatları okuyunuz."
GARANTI_VARSAYILAN = "2 Yıl"
ESIK_OTOMATIK = 0.90
ESIK_ONERI = 0.60


SABIT_TAVAN = 0.85
BOZULMA_TAVAN = 0.65


_TR = str.maketrans({"İ": "i", "I": "i", "ı": "i", "Ş": "s", "ş": "s", "Ğ": "g", "ğ": "g",
                     "Ü": "u", "ü": "u", "Ö": "o", "ö": "o", "Ç": "c", "ç": "c",
                     "Â": "a", "â": "a", "Î": "i", "î": "i", "Û": "u", "û": "u", "’": "'", "`": "'"})


def nrm(s):

    if s is None:
        return ""
    t = unicodedata.normalize("NFC", str(s)).translate(_TR).lower()
    t = t.replace("̇", "")
    return re.sub(r"\s+", " ", t).strip()


def squash(s):
    return re.sub(r"[^a-z0-9]", "", nrm(s))


def _sec():
    global _SEC
    if _SEC is None:
        try:
            with open(_SEC_PATH, encoding="utf-8") as _f:
                _SEC = json.load(_f)
        except (OSError, ValueError) as e:
            _uyari.kaydet("trendyol", "trendyol_secenekler.json yuklenemedi: %s: %s" % (type(e).__name__, e))
            _SEC = {"sablonlar": {}, "kategori_adi_to_slug": {}, "kategori_id_to_slug": {}}
    return _SEC


def veri_saglam():

    s = _sec()
    return bool(s.get("sablonlar")) and bool(s.get("mensei_token_sayilari"))


def slug_of(kategori):

    if kategori is None:
        return None
    k = str(kategori).strip()
    s = _sec()
    if k.endswith(".xlsx"):
        k = k[:-5]
    if k in s["sablonlar"]:
        return k
    if k in s["kategori_id_to_slug"]:
        return s["kategori_id_to_slug"][k]
    return s["kategori_adi_to_slug"].get(squash(k))


def kategori_id(kategori):
    sl = slug_of(kategori)
    if sl and sl in _sec()["sablonlar"]:
        return _sec()["sablonlar"][sl]["kategori_id"]
    return None


def _sablon_secenekleri(sl, etiket):
    try:
        return _sec()["sablonlar"][sl]["alanlar"][etiket]["secenekler"]
    except (KeyError, TypeError):
        return None


_PACK = re.compile(r"\(\s*\d+\s*adet\s*\)")


def _core(n):

    return _PACK.sub(" ", n).strip()


def _pack_n(n):
    m = re.search(r"\(\s*(\d+)\s*adet\s*\)", n)
    return int(m.group(1)) if m else None


def _num(s):
    return float(str(s).replace(",", "."))


def _fmt_tr(x, nd=1):

    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    return (("%." + str(nd) + "f") % x).replace(".", ",")


def _opt_eq(label, opts):

    if not opts:
        return None
    for o in opts:
        if o == label:
            return o
    nl = nrm(label)
    for o in opts:
        if nrm(o) == nl:
            return o
    return None


class _Ctx:
    __slots__ = ("raw", "n", "core", "slug", "opts", "master", "marka", "etiket", "pack")

    def __init__(self, raw, n, slug, opts, master, etiket):
        self.raw = raw
        self.n = n
        self.core = _core(n)
        self.pack = _pack_n(n)
        self.slug = slug
        self.opts = opts
        self.master = master or {}
        self.etiket = etiket
        self.marka = nrm(self.master.get("Marka")) if self.master.get("Marka") else None


def _ret(val, conf, src, opts):

    if val is None:
        return (None, 0.0, None)
    if opts:
        v = _opt_eq(val, opts)
        if v is None:
            return (None, 0.0, None)
        val = v
    return (val, round(float(conf), 2), src)


_MARKA_MENSEI = {
    "izeltas": ("TR", .96), "izeltas elta": ("TR", .98), "elta": ("TR", .98),
    "cer-pa norm": ("TR", .98), "cerpa": ("TR", .98), "cer-pa": ("TR", .98),
    "esas": ("TR", .98), "karbosan": ("TR", .98), "mte": ("TR", .98), "m.t.e.": ("TR", .98),
    "fisco": ("TR", .95), "tomax": ("TW", .80), "rikoty": ("CN", .80),
}

_MARKA_IPUCU = [
    (r"^tomax\b|\bodeon\b", "tomax"), (r"^elta\b", "izeltas elta"),
    (r"^karbosan\b", "karbosan"), (r"^m\.?t\.?e\.?\b", "mte"),
    (r"^(cerpa|cer-pa|x-plus|klass|prosoft)\b", "cer-pa norm"),
    (r"^(fisco|metresan)\b", "fisco"), (r"^rikoty\b", "rikoty"),
]

_BILINEN_MARKA = {"izeltas", "izeltaselta", "elta", "cerpa", "cerpanorm", "esas", "karbosan", "mte", "fisco", "tomax"}
_MARKA_ADI = {"tomax": "TOMAX", "izeltas elta": "İzeltaş Elta", "karbosan": "KARBOSAN", "mte": "MTE",
              "cer-pa norm": "CER-PA NORM", "fisco": "FISCO"}

_MARKA_YER_TUTUCU = {"diger", "digerleri", "digermarka", "other", "others", "yok", "markayok", "markasiz", "markasi", "marka",
                     "belirtilmemis", "belirtilmemismarka", "bilinmiyor", "bilinmeyen", "unknown", "na", "nan", "none", "null",
                     "genel", "standart", "test", "deneme", "isimsiz", "noname", "nobrand", "hepsi", "karisik"}


def marka_yer_tutucu(v):

    sq = squash(v)
    if len(sq) < 2 or sq.isdigit() or sq in _MARKA_YER_TUTUCU:
        return True
    return sq.startswith("marka") and any(k in sq for k in ("yok", "belirt", "bilin"))


_MEN_MIN_N, _MEN_SAFLIK = 6, 0.90
_MEN_COUNTS = None


def _men_counts():
    global _MEN_COUNTS
    if _MEN_COUNTS is None:
        _MEN_COUNTS = _sec().get("mensei_token_sayilari") or {}
    return _MEN_COUNTS


def _tokens(n):
    c = re.sub(r"\b([a-z]{1,3})-([a-z]{3,})", r"\1\2", _core(n))
    return set(re.findall(r"[a-z]{3,}", c))


def mensei_tahmin(marka_n, ad_n, counts=None, slug=None, kat_counts=None):

    if marka_n and marka_yer_tutucu(marka_n):
        marka_n = None
    if not marka_n:
        for pat, mk in _MARKA_IPUCU:
            if re.search(pat, ad_n):
                marka_n = mk
                break
    if not marka_n or marka_n not in _MARKA_MENSEI:
        return (None, 0.0, "marka-bilinmiyor")
    dv, dc = _MARKA_MENSEI[marka_n]
    taban = min(dc, SABIT_TAVAN)
    counts = counts if counts is not None else _men_counts()
    tabl = counts.get(marka_n) or {}
    best = None
    for t in _tokens(ad_n):
        c = tabl.get(t)
        if not c:
            continue
        tot = sum(c.values())
        if tot < _MEN_MIN_N:
            continue
        top, cnt = max(c.items(), key=lambda kv: kv[1])
        if top != dv and cnt / tot >= _MEN_SAFLIK:
            if best is None or tot > best[0]:
                best = (tot, top, cnt / tot, t)


    if best:
        return (best[1], round(min(best[2], 0.93, taban), 2), "hat:" + best[3])

    kc = kat_counts if kat_counts is not None else (_sec().get("mensei_marka_kategori") or {})
    if slug and (marka_n + "|" + slug) in kc:
        c = kc[marka_n + "|" + slug]
        tot = sum(c.values())
        top, cnt = max(c.items(), key=lambda kv: kv[1])
        if tot >= 10 and top != dv and cnt / tot >= 0.8:
            return (top, round(min(cnt / tot, 0.9, taban), 2), "kat:" + slug)
    return (dv, round(taban, 2), "marka")


def h_mensei(c):
    mv = c.master.get("Menşei") or c.master.get("Mensei")
    if mv:
        v = str(mv).strip()
        if v.lower() in ("türkiye", "turkiye", "tr"):
            v = "TR"
        r = _ret(v, 0.97, "master", c.opts)
        if r[0]:
            return r
    val, conf, why = mensei_tahmin(c.marka, c.n, slug=c.slug)
    if val is not None and not veri_saglam():
        conf = min(conf, BOZULMA_TAVAN)
    return _ret(val, conf, "ad" if why.startswith(("hat:", "kat:")) else "sabit", c.opts)


def garanti_ifadesi(n):

    if re.search(r"\bgarantisiz\b|\bgaranti\s*(?:yok|disi)\b|\bgaranti\s*kapsami\s*disi", n):
        return ("yok", None)
    m = re.search(r"(?<![\d.,/])(\d{1,2})\s*(yil|sene|ay)\s*(?:lik\s*)?garanti", n) \
        or re.search(r"garanti\w*\s*(?:suresi)?\s*[:\-]?\s*(\d{1,2})\s*(yil|sene|ay)\b", n)
    if m:
        deger = int(m.group(1))
        return ("ay", deger * 12 if m.group(2) in ("yil", "sene") else deger)
    return None


def h_garanti(c):
    acik = garanti_ifadesi(c.n)
    if acik is not None:

        if acik[0] == "ay" and acik[1] >= 12 and acik[1] % 12 == 0:
            r = _ret(f"{acik[1] // 12} Yıl", 0.95, "ad", c.opts)
            if r[0]:
                return r
        return (None, 0.0, None)
    gv = str(c.master.get("Garanti Süresi") or "").strip()
    if gv:
        if re.match(r"^\d+\s*y[ıi]l$", gv, re.I):
            y = int(re.match(r"^(\d+)", gv).group(1))
            if y >= 2:
                r = _ret(f"{y} Yıl", 0.8, "master", c.opts)
                if r[0]:
                    return r
        if gv.isdigit() and int(gv) % 12 == 0 and int(gv) >= 24:
            r = _ret(f"{int(gv) // 12} Yıl", 0.8, "master", c.opts)
            if r[0]:
                return r
    return _ret(GARANTI_VARSAYILAN, 0.75, "sabit", c.opts)


_TV_TOR = r"(?=.*\b(?:tornavida|kontrol kalem\w*))"
_TV_DUZ = r"(?:\bduz\b|\bsl\s?\d|\bslot\b)"
_TV_YLD = r"(?:\byildiz\b|\bph\s?\d|\bpz\s?\d|\bphillips\b|\bpozidriv\b)"
_TV_DIGER = r"(?:\btorx\b|\bstar\b|\ballen\b|\balyan\b|\bhex\b)"
TIP_KURAL = {
    "ahsap-metal-kesme": [
        (r"\bgonye\b", "Gönye Kesme", .90),
        (r"\btezgah\b", "Tezgah Tipi Testere", .85),
        (r"\b(metal|inox|demir)\b", "Metal Kesme", .85),
    ],
    "anahtar": [


        (r"^(?!.*\b(?:torx|star)\b).*\bkombine\b", "Kombine Anahtar", .95),
        (r"\bkombine\b", "Kombine Anahtar", .75),
        (r"\btork\s+anahtar|\btorque\b|\bdinamometrik\b|\btork\b.*\bn\.?\s?m\b|\bn\.?\s?m\b.*\btork\b", "Tork Anahtarı", .90),
        (r"^(?!.*\b(?:torx|star|lokma\w*|uc|ucu|uclu|bits)\b).*(?:\ballen\b|\balyan\b)", "Allen Anahtarları", .90),
        (r"\ballen\b|\balyan\b", "Allen Anahtarları", .70),
        (r"\bboru anahtar", "Boru Anahtarı", .90),
        (r"\biki agiz", "İki Ağızlı Anahtar", .90),
        (r"\bingiliz\b|\bfransiz\b|\bayarli anahtar", "İngiliz Anahtarı", .85),
        (r"^(?!.*\bduz\b).*\byildiz\b.*(?:anahtar|tek agiz)", "Yıldız Anahtar", .90),
    ],
    "tornavida": [
        (r"(?=.*\b(?:tornavida|kontrol kalem\w*))(?=.*(?:\bset\w*\b|\btakim\b|\b\d+\s*'?\s*li\b|\b\d+\s*'?\s*lu\b))", "Tornavida Seti", .90),
        (r"(?!.*\b(?:tornavida|kontrol kalem\w*))(?=.*(?:\bset\w*\b|\btakim\b|\b\d+\s*parca\b|\b\d+\s*'?\s*li\b|\b\d+\s*'?\s*lu\b))", "Tornavida Seti", .70),


        (r"^" + _TV_TOR + r"(?!.*" + _TV_DUZ + r")(?!.*" + _TV_DIGER + r")(?=.*" + _TV_YLD + r")", "Yıldız Tornavida", .90),
        (r"^" + _TV_TOR + r"(?!.*" + _TV_YLD + r")(?!.*" + _TV_DIGER + r")(?=.*" + _TV_DUZ + r")", "Düz Tornavida", .90),
    ],
    "kilit": [
        (r"\basma\s+kilit", "Asma Kilitler", .95),
        (r"\bsilindir", "Silindir Kilitler", .85),
        (r"\bgomme\b", "Gömme Kilitler", .85),
        (r"\bkapi kilid", "Kapı Kilidi", .85),
        (r"\bpencere", "Pencere Kilidi", .85),
        (r"\bbisiklet|\bmotosiklet", "Bisiklet & Motosiklet Kilitleri", .85),
        (r"\bcocuk", "Çocuk Emniyet Kilidi", .80),
        (r"\btopuzlu", "Topuzlu Kilitler", .85),
        (r"\btirajli", "Tirajlı Kilitler", .85),
    ],
    "matkap-aksesuarlari": [
        (r"mandren anahtar", "Mandren Anahtarı", .90),
        (r"anahtarsiz.*mandren|mandren.*anahtarsiz", "Anahtarsız Mandren", .90),
        (r"anahtarli.*mandren|mandren.*anahtarli", "Anahtarlı Mandren", .90),
        (r"\bpanc\b", "Panç", .85),
        (r"\bmurc\b", "Murç", .80),
        (r"kilavuz kol", "Kılavuz Kolları", .85),
        (r"merkezleme", "Matkap Merkezleme Pimi", .80),
        (r"\bkomur", "Matkap Kömürü", .85),
        (r"\bpunta\b", "Punta Matkabı", .85),
        (r"toz (toplay|tutucu)", "Toz Toplayıcı Aparat", .80),
        (r"bits(?:\s+uc)?\s+tutucu|bits uzatma|bits.*adapt|uzatma adapt|manyetik tutucu", "Bits Tutucu", .85),
        (r"\bbits\b.*\b(ph\s?\d|phillips|yildiz)|\b(ph\s?\d)\b.*bits|yildiz.*bits", "Yıldız Vidalama", .80),
        (r"\bbits\b.*\bpz\s?\d|\bpz\s?\d.*bits|pozidriv", "Yıldız Vidalama", .70),
        (r"^(?!.*\b(?:torx|bits tutucu|adapt)).*\bph\s?\d\b", "Yıldız Vidalama", .70),
        (r"\bbits\b.*\b(duz|slot)\b|\b(duz|slot)\b.*\bbits\b", "Düz Vidalama", .80),
    ],
    "olcum-cihazi": [
        (r"\bkumpas", "Kumpas", .90),
        (r"mikro\s*metre|mikrometre", "Mikrometre", .90),
        (r"komparator", "Komparatör", .90),
        (r"\bnivo\b", "Nivo", .85),
        (r"aci olcer", "Açı Ölçer", .85),
        (r"termometre", "Termometreler", .85),
        (r"multimetre", "Multimetre", .90),
        (r"kontrol kalem", "Kontrol Kalemi", .85),
        (r"lazer|mesafe olcer|seviye olcer", "Lazermetre", .75),
        (r"\bsentil\b", "Diğer Ölçüm Cihazları", .65),
    ],
    "kumpas": [
        (r"d[ij]g[ij]tal|dijital|digital", "Dijital", .95),
        (r"mekanik|analog|surgulu", "Mekanik", .90),
    ],
    "su-motoru-ve-pompa": [
        (r"dalgic", "Dalgıç Pompa", .90),
        (r"hidrofor", "Bahçe Hidroforları", .85),
        (r"santrifuj", "Santrifüj Pompalar", .85),
        (r"\bbahce\b.*pompa", "Bahçe Pompası", .80),
    ],
    "kaldirma-ekipmanlari": [
        (r"\bvinc\b", "Vinçler", .85),
        (r"\bkriko\b", "Makine Krikosu", .80),
        (r"transpalet", "Transpalet", .85),
        (r"manyetik kaldirac", "Manyetik Kaldıraç", .85),
        (r"\bsapan", "Sapanlar", .80),
        (r"ceraskal", "Ceraskal", .85),
    ],
    "grup-priz-uzatma-kablosu": [
        (r"\bmakarali", "Makaralı", .85),
        (r"uzatma kablo", "Uzatma Kablosu", .80),
    ],
    "firca-ve-rulo": [
        (r"\bfirca", "Fırça", .80),
        (r"\bmala\b", "Mala", .80),
        (r"\bspatula|ispatula", "Ispatula", .80),
    ],
    "vida-civi-dubel": [
        (r"\bdubel", "Dübel", .95),
        (r"\bcivi\b", "Çivi", .90),
        (r"\bcivata", "Civata", .90),
        (r"\bvida\b", "Vida", .90),
    ],
    "taslama": [
        (r"\bavuc\b", "Avuç Taşlamalar", .85),
        (r"\bkalipci", "Kalıpçı Taşlamalar", .85),
    ],
}


_GENEL_KELIME = {"takimi", "takim", "seti", "set", "aleti", "aletleri", "urunu", "urunleri", "ekipman", "ekipmanlari",
                 "cihaz", "cihazi", "cihazlari", "anahtar", "anahtari", "anahtarlari", "tornavida", "kilit", "kilitler",
                 "pompa", "pompasi", "makine", "makinesi", "testere", "bicak", "bicagi", "matkap", "aksesuar", "aksesuarlari",
                 "diger", "belirtilmemis", "standart", "tipi", "tip", "genel", "ve", "ile", "icin"}


def _stem(w):
    return w[:5]


def genel_secenek_eslestir(c, min_conf=0.4):

    if not c.opts:
        return (None, 0.0, None)
    toks = {_stem(t) for t in re.findall(r"[a-z]{4,}", c.core) if t not in _GENEL_KELIME}
    best, best_n, second_n = None, 0, 0
    for o in c.opts:
        ot = {_stem(t) for t in re.findall(r"[a-z]{4,}", nrm(o)) if t not in _GENEL_KELIME}
        if not ot:
            continue
        n = len(ot & toks)
        if n > best_n:
            best, best_n, second_n = o, n, best_n
        elif n > second_n:
            second_n = n
    if best and best_n >= 1 and best_n > second_n:
        return (best, min_conf, "ad")
    return (None, 0.0, None)


def h_tip(c):
    kural = TIP_KURAL.get(c.slug)
    bulunan = []
    for pat, lab, conf in kural or []:
        if re.search(pat, c.core):
            r = _ret(lab, conf, "ad", c.opts)
            if r[0]:
                bulunan.append(r)
    if bulunan:
        ilk = bulunan[0]

        baska = {r[0] for r in bulunan[1:] if r[0] != ilk[0] and r[1] >= 0.80}
        if ilk[1] >= ESIK_OTOMATIK and baska:
            return (ilk[0], 0.80, "ad")
        return ilk
    if kural is None:
        return genel_secenek_eslestir(c)
    return (None, 0.0, None)


_SET_KESIN = [
    r"\b(\d{1,3})\s*(?:parca|prc|pcs|pc)\b",
    r"\b(\d{1,3})\s*['\"]?\s*(?:li|lu)\b(?!\s*paket)",
    r"\((\d{1,3})\s*(?:li|lu)\s*paket\)",
]
_SET_ZAYIF = r"\b(?:set|seti|takim|takimi)\s*(\d{1,3})\b(?![.,]\d)"
_SET_KELIME = r"\b(?:set|seti|setleri|takim|takimi|takimlari)\b"

_SET_ZAYIF_SONRA = re.compile(r"\s*(?:$|[)\],;]|adet\b|parca\b|prc\b|pcs\b|pc\b|li\b|lu\b|'\s*li\b|'\s*lu\b)")
_SAYI_PARCASI_ONCE = re.compile(r"\d\s*[.,/x*×\-–]\s*$")


def set_adedi(n):

    core = _core(n)
    for p in _SET_KESIN:
        for m in re.finditer(p, core):
            if _SAYI_PARCASI_ONCE.search(core[:m.start(1)]):
                continue
            v = int(m.group(1))
            if 2 <= v <= 500:
                return v, "set"
    for m in re.finditer(_SET_ZAYIF, core):
        if _SAYI_PARCASI_ONCE.search(core[:m.start(1)]) or not _SET_ZAYIF_SONRA.match(core[m.end(1):]):
            continue
        v = int(m.group(1))
        if 2 <= v <= 500:
            return v, "set_zayif"
    return None, None


def _sayi_secenegi(v, opts):

    if not opts:
        return str(v)
    for cand in (str(v), f"{v} Parça", f"{v}'li", f"{v}'lı", f"{v}'lu", f"{v}'lü"):
        o = _opt_eq(cand, opts)
        if o:
            return o
    for o in opts:
        m = re.match(r"^(\d+)\s*-\s*(\d+)$", o.strip())
        if m and int(m.group(1)) <= v <= int(m.group(2)):
            return o
    for o in opts:
        m = re.match(r"^(\d+)\s*(?:ve üzeri|\+)$", o.strip(), re.I)
        if m and v >= int(m.group(1)):
            return o
    return None


def h_parca_sayisi(c):
    n_set, tur = set_adedi(c.n)
    if n_set:
        o = _sayi_secenegi(n_set, c.opts)
        if o:

            return (o, 0.90 if tur == "set" else 0.75, "ad")
        return (None, 0.0, None)
    if c.pack and c.pack >= 2:
        o = _sayi_secenegi(c.pack, c.opts)
        if o:
            return (o, 0.60, "ad")
        return (None, 0.0, None)
    if re.search(_SET_KELIME, c.core):
        return (None, 0.0, None)
    o = _sayi_secenegi(1, c.opts)
    if o:
        return (o, 0.70, "ad")
    return (None, 0.0, None)


def h_set_icerik(c):
    n_set, tur = set_adedi(c.n)
    v = n_set or (c.pack if c.pack and c.pack >= 2 else None)
    if v:
        o = _sayi_secenegi(v, c.opts)
        if o:
            return (o, (0.85 if tur == "set" else 0.70) if n_set else 0.6, "ad")
        return (None, 0.0, None)
    if re.search(_SET_KELIME, c.core):
        return (None, 0.0, None)
    o = _sayi_secenegi(1, c.opts)
    return (o, 0.65, "ad") if o else (None, 0.0, None)


def h_paket_icerigi(c):
    n_set, tur = set_adedi(c.n)
    v = n_set or (c.pack if c.pack and c.pack >= 2 else None)
    if v:
        o = _sayi_secenegi(v, c.opts)
        if o:
            return (o, (0.8 if tur == "set" else 0.7) if n_set else 0.6, "ad")
        return (None, 0.0, None)
    o = _opt_eq("Tekli", c.opts)
    return (o, 0.7, "ad") if o else (None, 0.0, None)


_N = r"(\d{1,4}(?:[.,]\d{1,3})?)"


def _uzunluk_m(core):
    m = re.search(r"(?<![\w.,/])" + _N + r"\s*(?:mt|metre|m)\b(?!\s*m)\.?", core)
    if m:
        return _num(m.group(1))
    return None


def _olcu_mm(core):

    m = re.search(r"(?<![\w.,/])" + _N + r"\s*mm\b", core)
    return _num(m.group(1)) if m else None


def _olcu_cm(core):
    m = re.search(r"(?<![\w.,/])" + _N + r"\s*cm\b", core)
    return _num(m.group(1)) if m else None


def _sayili_secenek(v, opts, unit_forms):

    cands = []
    for u in unit_forms:
        cands.append(f"{_fmt_tr(v)} {u}".strip())
        cands.append(f"{_fmt_tr(v)}{u}".strip())
    for cnd in cands:
        o = _opt_eq(cnd, opts)
        if o:
            return o
    return None


def h_uzunluk(c):
    if c.slug in ("serit-metre",):
        m = _uzunluk_m(c.core)
        if m is None:
            return (None, 0.0, None)
        o = _sayili_secenek(m, c.opts, ["m", "M"])
        if not o and m >= 30 and c.opts:
            o = _opt_eq("30 m ve üzeri", c.opts)
        return (o, 0.92, "ad") if o else (None, 0.0, None)

    cm = _olcu_cm(c.core)
    if cm is not None:
        o = _sayili_secenek(cm, c.opts, ["cm"])
        if o:
            return (o, 0.85, "ad")
    mm = _olcu_mm(c.core)
    if mm is not None and mm % 10 == 0:
        o = _sayili_secenek(mm / 10, c.opts, ["cm"])
        if o:
            return (o, 0.75, "ad")
    m = _uzunluk_m(c.core)
    if m is not None:
        o = _sayili_secenek(m, c.opts, ["m", "M"])
        if o:
            return (o, 0.85, "ad")
    return (None, 0.0, None)


def h_boyut(c):
    mm = _olcu_mm(c.core)
    if mm is None:
        return (None, 0.0, None)
    o = _sayili_secenek(mm, c.opts, ["mm"])
    return (o, 0.85, "ad") if o else (None, 0.0, None)


def h_disk_capi(c):
    m = re.match(r"^(?:[a-z.\- ]+?\s)?(\d{2,3})\s*x\s*\d", c.core) or re.search(r"(?<![\w.,/x])(\d{2,3})\s*x\s*\d{1,2}(?:[.,]\d)?\b", c.core)
    d = int(m.group(1)) if m else None
    if d is None:
        mm = _olcu_mm(c.core)
        d = int(mm) if mm else None
    if d is None:
        return (None, 0.0, None)
    o = _opt_eq(str(d), c.opts)
    return (o, 0.85, "ad") if o else (None, 0.0, None)


def h_guc_watt(c):
    m = re.search(r"(?<![\w.,/])(\d{2,5})\s*(?:w|watt|vat)\b", c.core)
    if not m:
        return (None, 0.0, None)
    v = int(m.group(1))
    for cnd in (f"{v} Watt", f"{v} watt", f"{v} W"):
        o = _opt_eq(cnd, c.opts)
        if o:
            return (o, 0.9, "ad")
    for o in c.opts or []:
        mr = re.match(r"^(\d+)\s*-\s*(\d+)\s*watt$", o.strip(), re.I)
        if mr and int(mr.group(1)) <= v <= int(mr.group(2)):
            return (o, 0.8, "ad")
    return (None, 0.0, None)


def h_hacim(c):
    m = re.search(r"(?<![\w.,/])" + _N + r"\s*(ml|cc|lt|litre|l)\b", c.core)
    if not m:
        return (None, 0.0, None)
    v = _num(m.group(1))
    lit = v / 1000.0 if m.group(2) in ("ml", "cc") else v
    o = _sayili_secenek(lit, c.opts, ["L", "l"])
    if not o:

        o = _opt_eq(f"{_fmt_tr(lit, 1)} L", c.opts)
    return (o, 0.85, "ad") if o else (None, 0.0, None)


_RENKLER = [
    (r"\bsiyah\b", "Siyah"), (r"\bbeyaz\b", "Beyaz"), (r"\bkirmizi\b", "Kırmızı"),
    (r"\bmavi\b", "Mavi"), (r"\byesil\b", "Yeşil"), (r"\bsari\b", "Sarı"), (r"\bturuncu\b", "Turuncu"),
    (r"\bgri\b", "Gri"), (r"\bmor\b", "Mor"), (r"\bpembe\b", "Pembe"),
    (r"\bkahve(?:rengi)?\b", "Kahverengi"), (r"\blacivert\b", "Lacivert"),
    (r"\bgumus\b", "Gümüş"), (r"\b(?:gold|altin)\b(?!\s*-?\s*lock)", "Altın"), (r"\bseffaf\b", "Şeffaf"),
    (r"\bbej\b", "Bej"), (r"\bbordo\b", "Bordo"), (r"\bturkuaz\b", "Turkuaz"), (r"\bhaki\b", "Haki"),
    (r"\bkrem\b", "Krem"), (r"\binox\b|\bparlak inox\b", "Inox"),
]

_RENK_KELIME = (r"siyah|beyaz|kirmizi|mavi|yesil|sari|turuncu|gri|mor|pembe|kahve(?:rengi)?|lacivert|gumus|gold|altin|seffaf|bej|bordo"
                r"|turkuaz|haki|krem")
_RENK_BAGLAM = re.compile(r"\b(?:" + _RENK_KELIME + r")\s*[-/]?\s*(?:seri\w*|series|line|edition|koleksiyon\w*|kalite\w*)\b")


def _renk_temiz(core, marka=None):

    t = _RENK_BAGLAM.sub(" ", core)
    if marka and len(marka) >= 3:
        t = t.replace(marka, " ")
    return t


def _renk_listesi(core, marka=None):
    bulunan = []
    core = _renk_temiz(core, marka)
    for pat, lab in _RENKLER:
        if re.search(pat, core):

            if lab == "Inox":
                continue
            bulunan.append(lab)
    return bulunan


def h_web_color(c):
    cl = _renk_listesi(c.core, c.marka)
    if not cl:
        return (None, 0.0, None)
    if len(cl) >= 2:
        o = _opt_eq("Çok Renkli", c.opts)
        return (o, 0.7, "ad") if o else (None, 0.0, None)
    o = _opt_eq(cl[0], c.opts)
    return (o, 0.85, "ad") if o else (None, 0.0, None)


def h_renk(c):
    cl = _renk_listesi(c.core, c.marka)
    if not cl:
        return (None, 0.0, None)
    if len(cl) >= 2:
        return ("Çok Renkli", 0.7, "ad")
    return (cl[0], 0.85, "ad")


_MALZEME = [
    (r"\bcelik\b|\bcr-?v\b|\bkrom vanadyum\b|\bhss\b|\bcarbon\b|\bkarbon\b", "Çelik"),
    (r"\bplastik\b|\bpvc\b|\babs\b|\bpolipropilen\b", "Plastik"),
    (r"\bahsap\b|\bagac\b", "Ahşap"), (r"\baluminyum\b", "Alüminyum"), (r"\bpirinc\b", "Pirinç"),
    (r"\bbakir\b", "Bakır"), (r"\bcam\b(?!\s+(vantuz|kazima))", "Cam"), (r"\bkaucuk\b", "Kauçuk"),
    (r"\bnaylon\b", "Naylon"), (r"\bdemir\b", "Demir"), (r"\bpaslanmaz\b|\binox\b", "Paslanmaz Çelik"),
    (r"\bkrom\b", "Çelik"),
]


def h_materyal(c):
    for pat, lab in _MALZEME:
        if re.search(pat, c.core):
            o = _opt_eq(lab, c.opts)
            if o:
                return (o, 0.8, "ad")

            if lab == "Paslanmaz Çelik":
                o = _opt_eq("Çelik", c.opts)
                if o:
                    return (o, 0.7, "ad")
    o = _opt_eq("Belirtilmemiş", c.opts)
    if o:
        return (o, 0.55, "sabit")
    return (None, 0.0, None)


def h_calisma_tipi(c):
    if re.search(r"\bsarjli\b|\bsarj edilebilir\b|\busb\b", c.core):
        return _ret("Şarjlı", 0.85, "ad", c.opts)
    if re.search(r"\bsolar\b|\bgunes\b", c.core):
        return _ret("Solar", 0.85, "ad", c.opts)
    if re.search(r"\bpilli\b|\bpil\b", c.core):
        return _ret("Pilli", 0.8, "ad", c.opts)
    return (None, 0.0, None)


def h_piller(c):
    if re.search(r"\bpilsiz\b", c.core):
        return _ret("Pilsiz Kullanım", 0.8, "ad", c.opts)
    if re.search(r"pil(ler)? dahil|pil(ler)?le birlikte", c.core):
        return _ret("Evet", 0.8, "ad", c.opts)
    if re.search(r"pil(ler)? (haric|dahil degil)", c.core):
        return _ret("Hayır", 0.8, "ad", c.opts)
    return _ret("Belirtilmemiş", 0.65, "sabit", c.opts)


def h_yapistirici_tipi(c):
    kural = [
        (r"kopuk", "Köpük Bant", .85),
        (r"cift tarafli", "Çift Taraflı Bant", .85),
        (r"ambalaj|koli", "Koli Bandı", .85),
        (r"maskeleme", "Maskeleme Boya Bandı", .85),
        (r"tamir band", "Tamir Bandı", .85),
        (r"elektrik band", "Elektrik Bandı", .85),
        (r"izolasyon|izole band", "İzolasyon Bandı", .85),
        (r"montaj band", "Montaj Bandı", .85),
        (r"hizli yapistirici", "Hızlı Yapıştırıcı", .85),
        (r"super guclu", "Süper Güçlü Yapıştırıcı", .85),
        (r"epoksi", "Epoksiler", .85),
        (r"japon", "Japon Yapıştırıcısı", .85),
        (r"tutkal", "Tutkal", .85),
        (r"kaydirmaz band|ofis band|serit band", "Şerit Bant", .55),
    ]
    if re.search(r"\bbant\s+kesici|\bbant\s+kesme|\bdispenser|\bbant\s+makin|\bbant\s+aparat", c.core):
        return (None, 0.0, None)
    for pat, lab, conf in kural:
        if re.search(pat, c.core):
            r = _ret(lab, conf, "ad", c.opts)
            if r[0]:
                return r
    return (None, 0.0, None)


def h_cesit(c):
    kural = [
        (r"\bmatkap\b", "Havalı Matkap"), (r"somun|lokma", "Havalı Somun Sıkma"),
        (r"taslama", "Havalı Taşlama"), (r"zimba", "Havalı Zımba"), (r"zimpara", "Havalı Zımpara"),
        (r"gres", "Havalı Gres Pompası"), (r"\bcivi\b", "Havalı Çivi Sökme"),
    ]
    for pat, lab in kural:
        if re.search(pat, c.core):
            r = _ret(lab, 0.8, "ad", c.opts)
            if r[0]:
                return r
    return (None, 0.0, None)


def h_kesme_genisligi(c):
    return (None, 0.0, None)


def h_tamir(c):

    return _ret("Tamir Edilebilir, Satıcı ile İletişime Geçiniz.", 0.60, "sabit", c.opts)


def h_ce(c):
    return (None, 0.0, None)


def h_stok_kodu(c):
    v = _m(c, "KOD", "Stok Kodu")
    return (v, 0.8, "master") if v else (None, 0.0, None)


def _m(c, *keys):
    for k in keys:
        v = c.master.get(k)
        if v is not None and str(v).strip() != "":
            return str(v).strip()
    return None


def h_barkod(c):
    v = _m(c, "BARKOD", "Barkod")
    return (v, 1.0, "master") if v else (None, 0.0, None)


def h_model_kodu(c):
    v = _m(c, "KOD", "Model Kodu")
    return (v, 1.0, "master") if v else (None, 0.0, None)


def h_marka(c):

    v = _m(c, "Marka")
    if v:
        if squash(v) in _BILINEN_MARKA:
            return (v, 0.97, "master")
        if marka_yer_tutucu(v):
            return (None, 0.0, None)
        return (v, 0.50, "master")
    for pat, mk in _MARKA_IPUCU:
        if re.search(pat, c.n):
            ad = _MARKA_ADI.get(mk)
            return (ad, 0.6, "ad") if ad else (None, 0.0, None)
    return (None, 0.0, None)


def h_kategori(c):
    kid = kategori_id(c.slug)
    return (kid, 1.0, "sabit") if kid else (None, 0.0, None)


def h_para_birimi(c):
    return _ret("TRY", 1.0, "sabit", c.opts)


def h_urun_adi(c):
    v = _m(c, "Ürün Adı", "Urun Adi")
    if v:
        return (v[:100], 1.0, "master")
    return (c.raw[:100], 1.0, "ad") if c.raw else (None, 0.0, None)


def h_aciklama(c):
    v = _m(c, "Ürün Açıklaması")
    return (v, 0.95, "master") if v else (None, 0.0, None)


def h_fiyat(c):
    v = _m(c, "Fiyat")
    return (v, 0.9, "master") if v else (None, 0.0, None)


def h_stok(c):
    v = _m(c, "Stok")
    return (v, 0.9, "master") if v else (None, 0.0, None)


def h_kdv(c):
    v = _m(c, "KDV Oranı", "KDV")
    if v:
        return _ret(v, 0.95, "master", c.opts)
    return _ret("20", SABIT_TAVAN, "sabit", c.opts)


def h_desi(c):

    return (None, 0.0, None)


def h_otv(c):
    return ("0", SABIT_TAVAN, "sabit")


def h_sevkiyat_suresi(c):
    return ("1", SABIT_TAVAN, "sabit")


def h_sevkiyat_tipi(c):
    return _ret("Hızlı Teslimat", SABIT_TAVAN, "sabit", c.opts)


def _uretici_baska(c):

    ad = _m(c, "Üretici Adı")
    return bool(ad) and nrm(ad) != nrm(URETICI_ADI)


def h_uretici_adi(c):
    v = _m(c, "Üretici Adı")
    return (v or URETICI_ADI, SABIT_TAVAN, "master" if v else "sabit")


def h_uretici_adres(c):
    v = _m(c, "Üretici Adres Bilgisi")
    if v:
        return (v, SABIT_TAVAN, "master")
    return (None, 0.0, None) if _uretici_baska(c) else (URETICI_ADRES, SABIT_TAVAN, "sabit")


def h_uretici_mail(c):
    v = _m(c, "Üretici Mail Adresi")
    if v:
        return (v, SABIT_TAVAN, "master")
    return (None, 0.0, None) if _uretici_baska(c) else (URETICI_MAIL, SABIT_TAVAN, "sabit")


def h_ucuncul_mail(c):
    return (URETICI_MAIL, 0.5, "sabit")


def h_kullanim_talimati(c):
    return (KULLANIM_TALIMATI, 0.7, "sabit")


def h_gorsel1(c):
    v = _m(c, "Görsel 1")
    return (v, 0.95, "master") if v else (None, 0.0, None)


def h_diger_ozellikler(c):
    return (None, 0.0, None)


_HANDLERS = {
    "barkod": h_barkod, "modelkodu": h_model_kodu, "marka": h_marka, "kategori": h_kategori,
    "parabirimi": h_para_birimi, "urunadi": h_urun_adi, "urunaciklamasi": h_aciklama,
    "piyasasatisfiyatikdvdahil": h_fiyat, "trendyoldasatilacakfiyatkdvdahil": h_fiyat,
    "urunstokadedi": h_stok, "kdvorani": h_kdv, "desi": h_desi, "otvorani": h_otv,
    "sevkiyatsuresi": h_sevkiyat_suresi, "sevkiyattipi": h_sevkiyat_tipi,
    "ureticiadi": h_uretici_adi, "ureticiadresbilgisi": h_uretici_adres, "ureticimailadresi": h_uretici_mail,
    "ucunculithalatcimailadresi": h_ucuncul_mail, "kullanimtalimatiuyarilari": h_kullanim_talimati,
    "gorsel1": h_gorsel1, "digerozellikler": h_diger_ozellikler,
    "mensei": h_mensei, "garantisuresi": h_garanti, "tip": h_tip,
    "parcasayisi": h_parca_sayisi, "seticerikadeti": h_set_icerik,
    "paketicerigi": h_paket_icerigi,
    "uzunluk": h_uzunluk, "boyut": h_boyut, "diskcapi": h_disk_capi, "gucwatt": h_guc_watt, "hacim": h_hacim,
    "renk": h_renk, "webcolor": h_web_color, "materyal": h_materyal,
    "calismatipi": h_calisma_tipi, "pillerkutuyadahilmi": h_piller,
    "yapistiricitipi": h_yapistirici_tipi, "cesit": h_cesit, "kesmegenisligi": h_kesme_genisligi,
    "tamiredilebilirlik": h_tamir, "ceuygunluksembolu": h_ce, "stokkodu": h_stok_kodu,
}


def desteklenen_alanlar():
    return sorted(_HANDLERS)


def cikar(alan_etiketi, urun_adi, kategori, secenekler=None, master_satiri=None):

    key = squash(alan_etiketi)
    h = _HANDLERS.get(key)
    if h is None:
        return (None, 0.0, None)
    sl = slug_of(kategori)
    opts = secenekler
    if isinstance(opts, dict):
        opts = opts.get(alan_etiketi)
    if opts is None and sl:
        opts = _sablon_secenekleri(sl, alan_etiketi)
    c = _Ctx(urun_adi or "", nrm(urun_adi), sl, list(opts) if opts else None, master_satiri, alan_etiketi)
    try:
        val, conf, src = h(c)
    except Exception as e:
        _uyari.kaydet("trendyol", "%s: %s: %s" % (getattr(h, "__name__", "?"), type(e).__name__, e))
        return (None, 0.0, None)
    if val is None:
        return (None, 0.0, None)
    if c.opts and _opt_eq(str(val), c.opts) is None:
        return (None, 0.0, None)
    if c.opts:
        val = _opt_eq(str(val), c.opts)
    if src in ("ad", "sabit") and not veri_saglam():
        conf = min(float(conf), BOZULMA_TAVAN)
    return (str(val), round(float(conf), 2), src)


def sinif(guven):
    if guven is None:
        return "sor"
    if guven >= ESIK_OTOMATIK:
        return "otomatik"
    if guven >= ESIK_ONERI:
        return "oneri"
    return "sor"
