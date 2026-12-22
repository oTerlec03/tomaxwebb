import os, re, json, math, collections

from . import _uyari

HERE = os.path.dirname(os.path.abspath(__file__))


_TRMAP = str.maketrans({"İ": "i", "I": "ı", "Ş": "ş", "Ğ": "ğ", "Ü": "ü", "Ö": "ö", "Ç": "ç"})
_ASCII = str.maketrans({"ı": "i", "ş": "s", "ğ": "g", "ü": "u", "ö": "o", "ç": "c", "â": "a", "î": "i", "û": "u"})


def fold(s):

    return str(s if s is not None else "").translate(_TRMAP).lower().translate(_ASCII)


def _blank(v):
    return v is None or str(v).strip() == ""


def _mget(m, *keys):
    if not m:
        return None
    for k in keys:
        if k in m and not _blank(m[k]):
            return m[k]
    low = {str(k).strip().lower(): v for k, v in m.items() if k is not None}
    for k in keys:
        v = low.get(str(k).strip().lower())
        if not _blank(v):
            return v
    return None


def _in_options(val, secenekler):

    if secenekler is None:
        return val
    fv = fold(val).strip()
    for o in secenekler:
        if fold(o).strip() == fv:
            return o
    return None


def _btg_secenek(val, secenekler):

    sv = str(val).strip()
    if secenekler is None:
        return sv
    for o in secenekler:
        m = re.search(r"\((\d+)\)\s*$", str(o))
        if m and m.group(1) == sv:
            return o
    for o in secenekler:
        if str(o).strip() == sv:
            return o
    return None


def _ret(val, conf, src, secenekler=None):
    if val is None or (isinstance(val, str) and val.strip() == ""):
        return (None, 0.0, None)
    if secenekler is not None:
        v2 = _in_options(val, secenekler)
        if v2 is None:
            return (None, 0.0, None)
        val = v2
    return (val, conf, src)


NONE3 = (None, 0.0, None)


def parse_adet(name):

    s = fold(name)
    m = None
    for m in re.finditer(r"(\d+)\s*adet\b", s):
        pass
    if m:
        return int(m.group(1))
    m = re.search(r"\(\s*(\d+)\s*(?:lu|li)\s*paket\s*\)", s)
    if m:
        return int(m.group(1))
    m = re.search(r"(?<![\d.,x/])(\d{1,3})\s*'?\s*(?:lu|li)\b", s)
    if m:
        return int(m.group(1))
    m = re.search(r"(?<![\d.,x/])(\d{1,3})\s*(?:parca|pcs|pc)\b", s)
    if m:
        return int(m.group(1))
    m = re.search(r"\bset\s+(\d{1,3})\b", s)
    if m:
        return int(m.group(1))
    return None


def parse_length_m(name):

    s = fold(name)
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:mt|metre|m)\b(?!m)", s)
    if m:
        return float(m.group(1).replace(",", "."))
    return None


def parse_weight_g(name):
    s = fold(name)
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(kg|kilogram)\b", s)
    if m:
        return float(m.group(1).replace(",", ".")) * 1000.0
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(gr|gram)\b", s)
    if m:
        return float(m.group(1).replace(",", "."))
    return None


def parse_size_text(name):

    s = str(name or "")
    m = re.search(r"(\d+(?:[.,]\d+)?\s*[xX×]\s*\d+(?:[.,]\d+)?(?:\s*[xX×]\s*\d+(?:[.,]\d+)?)?)\s*(mm|cm|mt|m)\b", s, re.I)
    if m:
        a = re.sub(r"\s*[xX×]\s*", "x", m.group(1)).replace(",", ".")
        return f"{a} {m.group(2).lower().replace('mt', 'm')}"
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(mm|cm|mt|m)\b", s, re.I)
    if m:
        return f"{m.group(1).replace(',', '.')} {m.group(2).lower().replace('mt', 'm')}"
    m = re.search(r"(\d+/\d+|\d+)\s*(?:\"|''|inç|inc)", s, re.I)
    if m:
        return f"{m.group(1)} inç"
    return None


_COLOR_WORDS = [
    ("siyah", "Siyah"), ("beyaz", "Beyaz"), ("kirmizi", "Kırmızı"), ("mavi", "Mavi"), ("sari", "Sarı"),
    ("yesil", "Yeşil"), ("turuncu", "Turuncu"), ("gri", "Gri"), ("kahve", "Kahverengi"), ("seffaf", "Şeffaf"),
    ("gumus", "Gümüş"), ("altin", "Altın"), ("pembe", "Pembe"), ("mor", "Mor"),
]


def parse_colors(name):
    s = " " + fold(name) + " "
    found = []
    for k, v in _COLOR_WORDS:
        if re.search(r"[\s\-/(]" + k + r"[\s\-/),.]", s):
            found.append(v)
    return found


_MODEL = None


def _load_model():
    global _MODEL
    if _MODEL is None:
        try:
            with open(os.path.join(HERE, "veri", "ptt_amazon_model.json"), encoding="utf-8") as _f:
                _MODEL = json.load(_f)
        except (OSError, ValueError) as e:
            _uyari.kaydet("ptt_amazon", "ptt_amazon_model.json yuklenemedi: %s: %s" % (type(e).__name__, e))
            _MODEL = {}
    return _MODEL


def _clean(name):
    s = fold(name)
    s = re.sub(r"\(\s*\d+\s*adet\s*\)", " ", s)
    s = re.sub(r"\(\s*\d+\s*(?:metre|mt|m)\s*\)", " ", s)
    return s


def _feats(name):
    s = _clean(name)
    toks = re.findall(r"[a-z]+", s)
    f = set()
    for t in toks:
        if len(t) >= 2:
            f.add("t:" + t)
            if len(t) >= 6:
                f.add("s:" + t[:5])
    for a, b in zip(toks, toks[1:]):
        f.add("b:" + a + " " + b)
    if re.match(r"^\s*elta\b", s):
        f.add("elta")
    return f


class _Learned:


    def __init__(self, rules, nb, conv=lambda x: x):
        self.rules = rules or []
        self.nb = nb or {}
        self.conv = conv
        self._tot = None
        self._V = set()

    def _prep(self):
        if self._tot is None:
            fc = self.nb.get("feat", {})
            self._tot = {c: sum(d.values()) for c, d in fc.items()}
            for d in fc.values():
                self._V.update(d.keys())

    def predict(self, name):
        fs = _feats(name)
        for r in self.rules:
            if r["feat"] in fs:
                return self.conv(r["label"]), round(min(0.97, r["purity"] * 0.97), 3), "dl"
        if not self.nb:
            return None, 0.0, None
        self._prep()
        use = [f for f in fs if f in self._V and f != "adetli"]
        if not use:
            return None, 0.0, None
        fc, cc, N = self.nb["feat"], self.nb["classes"], self.nb["n"]
        Vn, a = len(self._V), 0.3
        sc = {}
        for c, k in cc.items():
            lp = math.log(k / N)
            d = fc.get(c, {})
            t = self._tot.get(c, 0)
            for f in use:
                lp += math.log((d.get(f, 0) + a) / (t + a * Vn))
            sc[c] = lp
        m = max(sc.values())
        z = sum(math.exp(v - m) for v in sc.values())
        best = max(sc, key=sc.get)
        return self.conv(best), round(1.0 / z, 3), "nb"


_LEARN_CACHE = {}


def _learned(kind):
    if kind not in _LEARN_CACHE:
        m = _load_model().get(kind, {})
        conv = (lambda x: int(x)) if kind == "ptt_kategori" else (lambda x: x)
        _LEARN_CACHE[kind] = _Learned(m.get("rules"), m.get("nb"), conv)
    return _LEARN_CACHE[kind]


def _learn_rules(items, min_support=3, min_purity=0.88, max_rules=400):
    F = [_feats(n) for n, _ in items]
    unc = list(range(len(items)))
    rules = []
    while unc and len(rules) < max_rules:
        cnt = collections.defaultdict(collections.Counter)
        for i in unc:
            for f in F[i]:
                cnt[f][items[i][1]] += 1
        best = None
        for f, c in sorted(cnt.items()):
            tot = sum(c.values())
            if tot < min_support:
                continue
            lab, m = c.most_common(1)[0]
            pur = m / tot
            if pur < min_purity:
                continue
            sc = m * pur
            if best is None or sc > best[0]:
                best = (sc, f, lab, m, tot, pur)
        if best is None:
            break
        _, f, lab, m, tot, pur = best
        rules.append({"feat": f, "label": lab, "support": tot, "correct": m, "purity": round(pur, 3)})
        unc = [i for i in unc if f not in F[i]]
    return rules


def _build_nb(items, min_count=2):
    cc = collections.Counter()
    fc = collections.defaultdict(collections.Counter)
    for n, c in items:
        cc[str(c)] += 1
        for f in _feats(n):
            fc[str(c)][f] += 1
    glob = collections.Counter()
    for d in fc.values():
        for f, k in d.items():
            glob[f] += k
    keep = {f for f, k in glob.items() if k >= min_count}
    return {"classes": dict(cc), "feat": {c: {f: k for f, k in d.items() if f in keep} for c, d in fc.items()}, "n": sum(cc.values())}


def egit(items, conv=lambda x: x):

    return _Learned(_learn_rules(items), _build_nb(items), conv)


PTT_LEAF_MIN = {
    2886: "İngiliz Anahtarları", 2793: "Matkap Uçları", 2893: "Lokma Anahtarları", 2876: "Düz Tornavidalar",
    2797: "Vidalama Aksesuarları", 2881: "Eğe Setleri", 2905: "Mengeneler", 2801: "Zımparalar", 2861: "Penseler",
    2904: "El Zımparaları", 3035: "Dübeller", 2908: "Sac ve Metal Kesme Makasları", 459: "Takım (Giyim>Tesettür - YANLIŞ AİLE)",
    2796: "Kesici - Taşlayıcı Diskler", 2866: "Kargaburun", 2880: "İskarpela", 2859: "Yan Keskiler", 2863: "Çekiçler",
    2873: "Su Terazileri", 2860: "Yassı Keskiler", 2867: "Kerpetenler", 2858: "Maket Bıçakları", 2951: "Kablo Bağları",
    3107: "Fırçalar", 3115: "Metre", 3042: "Bantlar", 2798: "Daire Testere Bıçakları", 1309: "Cam Rende (Bebek - YANLIŞ AİLE)",
    2794: "Dekupaj Uçları", 2870: "Ahşap Testereleri", 3113: "Kumpas", 2869: "Demir Testereleri", 3041: "Yapıştırıcılar",
    2800: "Mandrenler", 3178: "Budama Makasları", 3783: "Çift Taraflı Bant", 2896: "Mekanik Tabancalar",
    2909: "Boru Kesme Makasları", 2900: "İşkenceler", 2808: "Gönye Kesme", 3186: "Alet Sapları",
    2943: "Grup Priz ve Uzatma Kablosu", 2902: "Rendeler", 2848: "Kaldıraçlar", 3179: "Budama Testereleri",
    2901: "Perçinler", 2843: "Havalı Aletler", 5980: "Segman", 2851: "Taşıma Arabaları",
    3193: "Hortum ve Toplama Ürünleri", 3116: "Mikrometre", 2818: "Freze", 2899: "Gönyeler",
}


_PTT_HAND_RULES = [
    (r"makara(li)? uzatma|uzatma kablo", 2943),
    (r"\bkumpas\b|mikro ?metre|\bsentil\b", 3113),
    (r"\bsu teraz", 2873),
    (r"maket bicag|kazima bicag", 2858),
    (r"\biskarpela\b", 2880),
    (r"\bkerpeten", 2867),
    (r"\bkargaburun\b", 2866),
    (r"\bdubel", 3035),
    (r"demir testere", 2869),
    (r"budama testere", 3179),
    (r"\bbag makasi|cimen makasi|dal kesme makasi|budama makas", 3178),
    (r"\brende\b|duz taban", 2902),
    (r"\bpercin\b", 2901),
    (r"\bdekupaj\b|tilki kuyru", 2794),
    (r"\bfreze\b", 2818),
    (r"\bmandren\b", 2800),
    (r"plastik kilitli kelepce", 2951),
]

_PTT_BRAND_CANON = {
    "izeltas": "İzeltaş", "izeltas elta": "İzeltaş", "elta": "İzeltaş", "tomax": "Tomax", "esas": "Esaş",
    "karbosan": "Karbosan", "mte": "Mte", "m.t.e.": "Mte", "m.t.e": "Mte", "fisco": "Fisco",
    "cer-pa norm": "Cer-pa norm", "cerpa norm": "Cer-pa norm", "cer-pa": "Cer-pa norm", "cerpa": "Cer-pa norm",
}


PTT_SABIT_GUVEN = 0.80
PTT_SABIT = {
    "kdv orani": (20, 0.85),
    "aktif": (1, PTT_SABIT_GUVEN), "tek kutu": (0, PTT_SABIT_GUVEN), "kargo profili": ("PTT Kargo", 0.5),
    "tahmini kargo suresi": (2, PTT_SABIT_GUVEN), "garanti suresi": (24, PTT_SABIT_GUVEN),
    "garanti veren firma": ("Firma", PTT_SABIT_GUVEN),
    "sepet maksimum adedi": (10, PTT_SABIT_GUVEN), "kargosuz urun": (0, PTT_SABIT_GUVEN),
    "kargo tedarikciden": (0, PTT_SABIT_GUVEN),
}
_PTT_KDV_ORANLARI = (0, 1, 8, 10, 18, 20)


def _ptt_kdv(master):

    v = _mget(master, "KDV Oranı", "KDV", "Kdv Oranı", "KDV Orani")
    if v is None:
        return None
    try:
        f = float(str(v).strip().replace("%", "").replace(",", "."))
    except (ValueError, TypeError):
        return None
    return int(f) if f == int(f) and int(f) in _PTT_KDV_ORANLARI else None


PTT_KAT_TAVAN = 0.85
PTT_KAT_NB_TAVAN = 0.80
PTT_KAT_DUZELTME_GUVEN = 0.70
PTT_KAT_DISI_AILE_TAVAN = 0.70


PTT_YANLIS_AILE = {
    459: "Giyim & Aksesuar > Kadın > Tesettür Giyim > Takım",
    1309: "Anne & Bebek & Oyuncak > Beslenme Gereçleri > Bebek Besleme Araçları > Cam Rende",
}
PTT_HIRDAVAT_DISI = {3783: "Ofis & Kırtasiye > Çift Taraflı Bant", 5980: "Otomobil & Motosiklet > Motor Parçaları > Segman"}

_PTT_EXACT = {
    "kategori id", "barkod(ean)", "barkod", "satici stok kodu (urun kodu)", "satici stok kodu", "urun adi",
    "urun aciklama", "marka", "stok miktari", "fiyat (kdv dahil)", "kdv orani", "desi", "aktif", "tek kutu",
    "kargo profili", "tahmini kargo suresi", "garanti suresi", "garanti veren firma", "sepet maksimum adedi",
    "kargosuz urun", "kargo tedarikciden",
}


def _opt_str(secenekler):
    return None if secenekler is None else [str(x).strip() for x in secenekler]


def _desi_fam(name):
    n = re.sub(r"\(\s*\d+\s*adet\s*\)", "", fold(name))
    n = re.sub(r"\d+([.,/x ]\d+)*", "#", n)
    n = re.sub(r"^\s*(elta|m\.t\.e\.)\s+", "", n)
    return re.sub(r"\s+", " ", n).strip()


def _ptt_kat_son(cid, guven, kaynak, urun_adi, so, tavan=PTT_KAT_TAVAN, ince=True):

    try:
        cid = int(cid)
    except (ValueError, TypeError):
        return NONE3
    guven = float(guven)
    if cid in PTT_YANLIS_AILE:
        d = ptt_kategori_duzeltme(urun_adi, cid)
        if d is None:
            return NONE3
        cid, kaynak, guven = d[0], "ad", min(guven, PTT_KAT_DUZELTME_GUVEN)
    elif ince:
        d = ptt_kategori_duzeltme(urun_adi, cid)
        if d is not None:
            cid, kaynak, guven = d[0], "ad", min(guven, PTT_KAT_DUZELTME_GUVEN)
    if so is not None and str(cid) not in so:
        return NONE3
    if cid in PTT_HIRDAVAT_DISI:
        guven = min(guven, PTT_KAT_DISI_AILE_TAVAN)
    return (cid, round(min(guven, tavan, PTT_KAT_TAVAN), 3), kaynak)


def _ptt_kategori(urun_adi, master_satiri=None, secenekler=None, kullan_master=True):

    so = _opt_str(secenekler)
    mid = _mget(master_satiri, "PTT Kategori ID", "Kategori id", "Kategori ID") if kullan_master else None
    if mid is not None:
        try:
            v = int(float(mid))
            if so is None or str(v) in so:
                r = _ptt_kat_son(v, PTT_KAT_TAVAN, "master", urun_adi, so, ince=False)
                if r[0] is not None:
                    return r
        except (ValueError, TypeError, OverflowError):
            _uyari.kaydet("ptt_amazon", "MASTER 'Kategori id' sayisal degil: %r" % (str(mid)[:20],))
    s = fold(urun_adi)
    for pat, cid in _PTT_HAND_RULES:
        if re.search(pat, s):
            r = _ptt_kat_son(cid, PTT_KAT_TAVAN, "ad", urun_adi, so)
            if r[0] is not None:
                return r
    v, c, how = _learned("ptt_kategori").predict(urun_adi)
    if v is not None and c >= 0.5:


        r = _ptt_kat_son(v, c, "ad", urun_adi, so, tavan=(PTT_KAT_NB_TAVAN if how == "nb" else PTT_KAT_TAVAN))
        if r[0] is not None:
            return r
        if int(v) in PTT_YANLIS_AILE:
            return NONE3
    leaf = _load_model().get("ptt_kategori", {}).get("leaf", {})
    toks = {t[:5] for t in re.findall(r"[a-z]+", s) if len(t) >= 4}
    best = None
    for lid, nm in leaf.items():
        ls = {t[:5] for t in re.findall(r"[a-z]+", fold(nm)) if len(t) >= 4}
        if ls and (toks & ls):
            sc = len(toks & ls) / len(ls)
            if best is None or sc > best[0]:
                best = (sc, int(lid))
    if best and best[0] >= 0.5:
        return _ptt_kat_son(best[1], 0.35, "ad", urun_adi, so)
    return NONE3


def _ptt_marka(urun_adi, master_satiri, secenekler):
    raw = _mget(master_satiri, "Marka")
    src = "master"
    if raw is None:
        s = fold(urun_adi)
        if re.match(r"^\s*m\.t\.e\.", s):
            raw, src = "MTE", "ad"
        elif re.match(r"^\s*elta\b", s):
            raw, src = "İzeltaş", "ad"
        elif re.match(r"^\s*(x-plus|klass)\b", s):
            raw, src = "CER-PA NORM", "ad"
        else:
            return NONE3
    cand = _PTT_BRAND_CANON.get(fold(raw).strip())
    bilinen = cand is not None
    if cand is None:
        cand = str(raw).strip()
    if secenekler is not None:
        got = _in_options(cand, secenekler)
        if got is None:
            return NONE3
        cand = got

    if src == "master":
        return (cand, 0.9 if (bilinen or secenekler is not None) else 0.75, src)
    return (cand, 0.7, src)


def _ptt_image(master_satiri, n):
    v = _mget(master_satiri, "Görsel %d" % n, "Görsel%d" % n)
    if v is None:
        return NONE3
    v = str(v).strip()
    if not re.match(r"^https?://", v, re.I):
        return NONE3
    return (v.replace(" ", "%20"), 0.9, "master")


def _ptt_cikar(label, urun_adi, kategori, secenekler, master):
    k = re.sub(r"\s+", " ", fold(label).strip())
    if k == "kategori id":
        return _ptt_kategori(urun_adi, master, secenekler)
    if k.startswith("barkod"):
        v = _mget(master, "BARKOD", "Barkod")
        return _ret(str(v).strip() if v is not None else None, 0.99, "master", secenekler)
    if k.startswith("satici stok kodu"):
        v = _mget(master, "KOD", "Satıcı Stok Kodu")
        return _ret(str(v).strip() if v is not None else None, 0.99, "master", secenekler)
    if k == "urun adi":
        v = _mget(master, "Ürün Adı")
        if v is not None:
            return _ret(str(v).strip(), 0.99, "master", secenekler)
        return _ret(str(urun_adi).strip() if urun_adi else None, 0.9, "ad", secenekler)
    if k == "urun aciklama":
        v = _mget(master, "Ürün Açıklaması")
        if v is None:
            return _ret(str(urun_adi).strip() if urun_adi else None, 0.4, "ad", secenekler)
        return _ret(v, 0.95, "master", secenekler)
    if k == "marka":
        return _ptt_marka(urun_adi, master, secenekler)
    if k == "stok miktari":
        v = _mget(master, "Stok")
        try:
            return _ret(int(float(v)), 0.4, "master", secenekler)
        except (ValueError, TypeError, OverflowError):
            return NONE3
    if k.startswith("fiyat"):
        v = _mget(master, "Fiyat")
        return _ret(v, 0.4, "master", secenekler)
    if k == "desi":

        dm = _load_model().get("ptt_desi", {})
        f = _desi_fam(urun_adi)
        if f in dm.get("fam", {}):
            return _ret(float(dm["fam"][f]), 0.7, "ad", secenekler)

        cid = _ptt_kategori(urun_adi, None, None)[0]
        if cid is not None and str(cid) in dm.get("cat", {}):
            return _ret(float(dm["cat"][str(cid)]), 0.5, "ad", secenekler)


        return NONE3
    if k == "kdv orani":
        kd = _ptt_kdv(master)
        if kd is not None:
            return _ret(kd, 0.97, "master", secenekler)
    m = re.match(r"^resim\s*(\d+)", k)
    if m:
        return _ptt_image(master, int(m.group(1)))
    if k in PTT_SABIT:
        val, c = PTT_SABIT[k]
        return _ret(val, c, "sabit", secenekler)
    return NONE3


_PTT_DUZELTME = [

    (459, r"cekmece ray|\bray(i|lari|lar)?\b", 3019, "Hırdavat Ürünleri > Mobilya Hırdavatları > Çekmece Rayları"),
    (459, r"takim canta|\bcanta|alet sandig", 3030, "Hırdavat Ürünleri > Takım Çantaları ve Avadanlıklar > Takım Çantaları"),
    (459, r"avadanlik", 3029, "Hırdavat Ürünleri > Takım Çantaları ve Avadanlıklar > Avadanlıklar"),
    (459, r"tasima araba", 2851, "Elektrikli El Aletleri > Kaldırma Ekipmanları > Taşıma Arabaları"),
    (459, r"servis araba|servis masa|atolye masa", 3012, "Hırdavat Ürünleri > Takım Arabaları ve dolapları > Takım Arabaları"),
    (459, r"takim dolab|servis dolab|\bpano\b|dolap|cekmece", 3013, "Hırdavat Ürünleri > Takım Arabaları ve dolapları > Takım Dolapları"),
    (459, r"tornavida", 2876, "El Aletleri > Tornavidalar > Düz Tornavidalar"),
    (459, r"anahtar", 2886, "El Aletleri > Anahtarlar > İngiliz Anahtarları"),
    (1309, r"elmas kesici|segmentli elmas|turbo elmas|surekli elmas|elektrolize elmas|\bsc kesici|mermer bombeli", 2796,
     "Elektrikli El Aletleri > Uçlar ve Aparatlar > Kesici - Taşlayıcı Diskler (alternatif: 2795 Elmas Testereler)"),
    (2876, r"torx", 2877, "El Aletleri > Tornavidalar > Torx Tornavidalar"),
    (2876, r"lokma uclu|lokma", 2878, "El Aletleri > Tornavidalar > Lokma Uçlu Tornavidalar"),
    (2876, r"yildiz|\bph\b|\bpz\b", 2875, "El Aletleri > Tornavidalar > Yıldız Tornavidalar"),
    (2908, r"budama testere|dal budama", 3179, "Bahçe Aletleri > Budama Testereleri"),
    (2908, r"bag makas|cimen makas|dal kesme|budama", 3178, "Bahçe Aletleri > Budama Makasları"),
    (2870, r"elmas kesici|segmentli elmas|turbo elmas", 2796, "Kesici - Taşlayıcı Diskler (ahşap testeresi değil)"),
    (2870, r"^(?!.*testere).*(tasl|flap|bileme|\bdisk)", 2796, "Kesici - Taşlayıcı Diskler (ahşap testeresi değil)"),
]


_PTT_DUZELTME_HARIC = {
    459: r"\bsehpa|\bsehba|\bsandar\b|\bhobby\b",
    1309: r"kesme elmasi|cam kesme",
}


def ptt_kategori_duzeltme(urun_adi, mevcut_id):

    s = fold(urun_adi)
    cur, why = int(mevcut_id), None
    for _ in range(3):
        haric = _PTT_DUZELTME_HARIC.get(cur)
        if haric and re.search(haric, s):
            return None if why is None else (cur, why)
        for cid, pat, new, w in _PTT_DUZELTME:
            if cid == cur and re.search(pat, s):
                cur, why = new, w
                break
        else:
            break
    return (cur, why) if why else None


AMZ_PT_UNIVERSE = [
    "HARDWARE_PLANER", "SAW", "HAMMER_MALLET", "ABRASIVE_BRUSH", "SANDER", "DRILL_BITS", "PLIERS", "ADHESIVE_TAPES",
    "BONDING_ADHESIVES", "WRENCH", "UTILITY_KNIFE", "UTILITY_SPONGE", "HOT_GLUE_GUN", "CORD_MANAGEMENT_COVER",
    "HARDWARE_CLAMP_VISE", "GARDEN_SHEAR_SCISSORS", "ABRASIVE_WHEELS", "STAPLER", "SAW_BLADE", "FASTENER_DRIVE_BIT",
    "ROUTER_BIT", "SCREWS", "LEVEL", "MACHINE_LUBRICANT", "TAPE_MEASURE", "WINDING_REEL", "CHISEL", "CABINET",
]


_AMZ_PT_RULES = [
    (r"takim dolab|cekmece|servis masa|takim canta|\bpano\b|alet canta|sehpa", "CABINET"),
    (r"makara(li)? uzatma|uzatma kablo", "WINDING_REEL"),
    (r"(plastik|celik|serit|sapli|krom|fiber)\s+metre\b|\bmetre\s+\d", "TAPE_MEASURE"),
    (r"su teraz|seviye olcer|\blazerli\b", "LEVEL"),
    (r"maket bicag|kazima bicag", "UTILITY_KNIFE"),
    (r"yan keski|tepe keski|kablo kesici|kargaburun|\bpens[ei]|kerpeten", "PLIERS"),
    (r"iskarpela|\bkeski\b|\blevye\b", "CHISEL"),
    (r"\bcekic|madirga|tokmak|balyoz", "HAMMER_MALLET"),
    (r"\brende\b|duz taban", "HARDWARE_PLANER"),
    (r"\bfreze\b", "ROUTER_BIT"),
    (r"budama|bag makas|cimen makas|dal kesme", "GARDEN_SHEAR_SCISSORS"),
    (r"elmas kesici|elmasli .*(kesici|kesme)|elmas kesme|segmentli elmas|turbo elmas|surekli elmas|elektrolize elmas|elmas bicak|fayans kesici", "SAW_BLADE"),
    (r"sunta kesme|daire testere|dekupaj|tilki kuyru", "SAW_BLADE"),
    (r"demir testere|el testere", "SAW"),
    (r"mengene|iskence", "HARDWARE_CLAMP_VISE"),
    (r"cektirme", None),
    (r"silikon tabanc|sosis tabanc|epoksi tabanc", "HOT_GLUE_GUN"),
    (r"sunger zimpara|zimpara sunger", "UTILITY_SPONGE"),
    (r"tel firca|\bfirca\b", "ABRASIVE_BRUSH"),
    (r"matkap ucu|\bpanc\b|kilavuz|\bsds\b", "DRILL_BITS"),
    (r"\bbits\b|torx uc|lokmali .*\buc\b|allen uc|pozidriv|uc seti|tornavida uc", "FASTENER_DRIVE_BIT"),
    (r"tornavida|mandren|\bege\b|torpu|egesi|gonye|boru kes|tel kesme|kaportaci|tenekeci|\bmakas|vantuz|hava tabanc|kopuk tabanc|\bpercin\b|zimba(?! tabanc)|\bkumpas\b|mikro ?metre|\bsentil\b", None),
    (r"zimba tabanc|tel zimba|el zimba", "STAPLER"),
    (r"anahtar|\blokma\b|circir|cirkir|mafsal|\bt kol\b|ara kol|uzatma kol|adaptor", "WRENCH"),
    (r"kesici|tasl|flap disk|fiber disk|zimpara|elmas tas|bileme|\bkum\b", "ABRASIVE_WHEELS"),
    (r"yapistirici|sabitleyici|sizdirmaz|\btmx\b|tutkal", "BONDING_ADHESIVES"),
    (r"\bbant\b|\bbandi\b|\bbanti\b|teflon bant", "ADHESIVE_TAPES"),
    (r"gres pompa|yagdanlik|madeni yag", "MACHINE_LUBRICANT"),
    (r"kilitli kelepce|kablo bag", "CORD_MANAGEMENT_COVER"),
]

_BTG_RULES = {
    "WRENCH": [
        (r"tork", "12708182031"), (r"boru|stilson", "12708176031"), (r"kurbagacik", "12708179031"), (r"kanca", "12708177031"),
        (r"allen|alyan", "12708173031"), (r"kombine", "12708178031"), (r"iki agiz|acik uc|cift agiz", "12708175031"),
        (r"yildiz", "12708181031"), (r"lokma|kovan|circir|mafsal|ara kol|t kol|adaptor", "12708180031"), (r"takim|set", "12708174031"),
    ],
    "DRILL_BITS": [
        (r"karot", "12708745031"), (r"\bsds\b", "12708306031"), (r"\bset\b|takim", "12707497031"),
        (r"extra uzun|ekstra uzun", "12708733031"), (r"uzun", "12708737031"), (r"kisa", "12708734031"),
        (r"hex|altigen", "12708294031"), (r"matkap ucu|panc|kilavuz", "12707498031"),
    ],
    "PLIERS": [(r"\bset\b|takim", "12708163031"), (r"kargaburun", "12708159031"), (r"yan keski|kesici", "12708155031"), (r"pense|kerpeten", "12708154031")],
    "ADHESIVE_TAPES": [(r"maskeleme", "12707869031"), (r"tamir", "12707873031"), (r"montaj|cift tarafli|kopuk|akrilik", "12707870031"), (r"seffaf", "12619374031"), (r"ambalaj|koli", "12707867031")],
    "BONDING_ADHESIVES": [(r"silikon", "12707398031"), (r"tutkal", "12707401031"), (r"japon", "12707392031"), (r".*", "12707402031")],
    "HARDWARE_CLAMP_VISE": [(r"mengene", "12708149031"), (r"iskence", "12708152031")],
    "ABRASIVE_WHEELS": [(r"kesici|kesme", "14573722031"), (r".*", "14573728031")],
    "SAW_BLADE": [(r"elmas", "12708243031"), (r".*", "12708241031")],
    "FASTENER_DRIVE_BIT": [(r"\bset\b|takim", "12708327031"), (r"lokma", "12708747031"), (r"uzatma|adaptor", "12708749031"), (r".*", "12708328031")],
    "HAMMER_MALLET": [(r"balyoz|madirga", "12708221031"), (r"lastik|kaucuk|plastik", "12708224031"), (r"tesviyeci|muhendis", "12708227031"), (r".*", "12708233031")],
    "CHISEL": [(r"\bset\b|takim", "12708129031"), (r"iskarpela", "12708131031"), (r".*", "12708130031")],
    "LEVEL": [(r"lazer|seviye olcer", "12708408031"), (r"teraz", "29677250031")],
    "ABRASIVE_BRUSH": [(r".*", "12707469031")],
    "HARDWARE_PLANER": [(r".*", "12708108031")],
    "SAW": [(r".*", "12708188031")],
    "UTILITY_KNIFE": [(r".*", "12708078031")],
    "UTILITY_SPONGE": [(r".*", "12708218031")],
    "HOT_GLUE_GUN": [(r".*", "12707542031")],
    "CORD_MANAGEMENT_COVER": [(r".*", "12707640031")],
    "GARDEN_SHEAR_SCISSORS": [(r".*", "22833498031")],
    "STAPLER": [(r".*", "12707475031")],
    "ROUTER_BIT": [(r".*", "12708269031")],
    "SCREWS": [(r".*", "12708042031")],
    "MACHINE_LUBRICANT": [(r".*", "13246859031")],
    "TAPE_MEASURE": [(r".*", "12707573031")],
    "WINDING_REEL": [(r".*", "12707621031")],
    "CABINET": [(r".*", "12707427031")],
    "SANDER": [(r"eksantrik", "12708390031"), (r".*", "12708389031")],
}

_UNIT_COUNT_TYPE = {"ADHESIVE_TAPES": "metre", "ABRASIVE_WHEELS": "birim", "ABRASIVE_BRUSH": "birim",
                    "MACHINE_LUBRICANT": "birim", "CORD_MANAGEMENT_COVER": "birim", "STAPLER": "Parça"}


def _amz_pt(urun_adi, master_satiri=None, kategori=None, secenekler=None, use_learned=True):
    if kategori and str(kategori).upper() in AMZ_PT_UNIVERSE:
        return _ret(str(kategori).upper(), 0.99, "master", secenekler)
    s = re.sub(r"\(\s*\d+\s*(?:metre|mt|m)\s*\)", " ", fold(urun_adi))
    for pat, pt in _AMZ_PT_RULES:
        if re.search(pat, s):
            if pt is None:
                return NONE3
            return _ret(pt, 0.8, "ad", secenekler)
    if use_learned:
        v, c, how = _learned("amz_pt").predict(urun_adi)
        if v is not None and c >= 0.6:
            return _ret(v, round(c * 0.8, 3), "ad", secenekler)
    return NONE3


def _amz_btg(urun_adi, pt, secenekler=None):

    s = fold(urun_adi)
    for pat, btg in _BTG_RULES.get(pt or "", []):
        if re.search(pat, s):
            v = _btg_secenek(btg, secenekler)
            return (v, 0.75, "ad") if v is not None else NONE3
    return NONE3


def _amz_material(urun_adi, secenekler):
    s = fold(urun_adi)
    table = [
        (r"paslanmaz|inox", "Paslanmaz Çelik"), (r"krom vanadyum|\bcrv\b", "Krom Vanadyum Çelik"), (r"\bkrom\b", "Krom"),
        (r"aluminyum|alumin", "Alüminyum"), (r"\bbakir", "Bakır"), (r"\bplastik|\bpvc\b", "Plastik"), (r"\bahsap", "Ahşap"),
        (r"elmas", "Elmas"), (r"\bcelik|\bhss\b|cobalt|kobalt", "Çelik"), (r"kaucuk|lastik", "Kauçuk"),
    ]
    for pat, v in table:
        if re.search(pat, s):
            if secenekler is None:
                return (v, 0.6, "ad")
            got = _in_options(v, secenekler)
            if got is not None:
                return (got, 0.6, "ad")
    return NONE3


def _amz_key(label):
    k = fold(label).strip()
    k = re.sub(r"^amz:", "", k).strip()
    if "unit_count" in k:
        return "unit_count_type" if ".type" in k else "unit_count_value"
    k = re.sub(r"\[.*?\]", "", k)
    if k.startswith("fulfillment_availability"):


        m = re.search(r"#\d+\.(\w+)$", k)
        return m.group(1) if m else k
    k = re.sub(r"#\d+\.\w+$", "", k).strip()
    return k


def _amz_slot(label):

    m = re.search(r"#(\d+)\.", str(label))
    return int(m.group(1)) if m else 1


_AMZ_DG_RISK = (r"yapistirici|silikon|tutkal|sprey|spray|gres|yaglayici|madeni yag|motor yagi|\byag\b|akulu|bataryali|pilli|lityum|"
                r"boya|cozucu|tiner|yanici|patlay|kopuk|solvent|\bgaz\b|gazli")


def _amz_cikar(label, urun_adi, kategori, secenekler, master):
    k = _amz_key(label)
    pt = str(kategori).upper() if kategori and str(kategori).upper() in AMZ_PT_UNIVERSE else None
    if pt is None:
        pt = _amz_pt(_mget(master, "Ürün Adı") or urun_adi, None, None)[0] or _mget(master, "Amazon Product Type")
    name = str(_mget(master, "Ürün Adı") or urun_adi or "")
    adet = parse_adet(name)
    slot = _amz_slot(label)

    if k in ("product_type", "urun turu"):
        return _amz_pt(name, master, kategori, secenekler)
    if k in ("recommended_browse_nodes", "onerilen urun kategorisi aglari", "btg"):
        if slot > 1:
            return NONE3
        r = _amz_btg(name, pt, secenekler)
        if r[0] is None:
            mb = _mget(master, "Amazon BTG")
            if mb is not None:
                v = _btg_secenek(re.sub(r"\.0$", "", str(mb).strip()), secenekler)
                return (v, 0.6, "master") if v is not None else NONE3
        return r
    if k in ("contribution_sku", "sku"):
        v = _mget(master, "KOD")
        return _ret(str(v).strip() if v is not None else None, 0.99, "master", secenekler)
    if k in ("item_name", "urun adi"):
        v = _mget(master, "Ürün Adı") or urun_adi
        return _ret(str(v).strip() if v else None, 0.7, "master", secenekler)
    if k in ("brand", "marka adi"):
        raw = _mget(master, "Marka")
        if raw is None:
            return NONE3
        al = {"cer-pa norm": "Cer-Pa", "cerpa": "Cer-Pa", "izeltas": "İzeltaş", "izeltas elta": "İzeltaş"}
        return _ret(al.get(fold(raw).strip(), str(raw).strip()), 0.8, "master", secenekler)
    if k in ("amzn1.volt.ca.product_id_type", "urun kimligi turu"):
        b = re.sub(r"\D", "", str(_mget(master, "BARKOD") or ""))
        v = "EAN" if len(b) == 13 else ("UPC" if len(b) == 12 else "GTIN’den muaf")
        return _ret(v, 0.5, "master", secenekler)
    if k in ("amzn1.volt.ca.product_id_value", "urun kimligi"):
        b = re.sub(r"\D", "", str(_mget(master, "BARKOD") or ""))
        return _ret(b or None, 0.5, "master", secenekler)
    if k in ("manufacturer", "uretici"):


        v = _mget(master, "Üretici Adı")
        return _ret(v or "Firma", 0.85 if v else 0.70, "master" if v else "sabit", secenekler)
    if k in ("product_description", "urun aciklamasi"):
        v = _mget(master, "Ürün Açıklaması")
        if v is None:
            return NONE3
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(v))).strip()
        return _ret(txt, 0.8, "master", secenekler)
    if k in ("bullet_point", "madde isareti"):
        if slot > 1:
            return NONE3
        return _ret(name.strip() or None, 0.5, "ad", secenekler)
    if k in ("condition_type", "urun durumu"):
        return _ret("Yeni", 0.95, "sabit", secenekler)
    if k in ("fulfillment_channel_code", "ikmal kanali kodu (tr)", "ikmal kanali kodu"):


        return _ret("Satıcıdan Gönderim (Varsayılan)", 0.80, "sabit", secenekler)
    if k in ("country_of_origin", "mense ulke"):
        raw = _mget(master, "Menşei")
        tab = {"tr": "Türkiye", "turkiye": "Türkiye", "tw": "Tayvan", "cn": "Çin", "de": "Almanya", "it": "İtalya"}
        if raw is None:
            return NONE3
        return _ret(tab.get(fold(raw).strip(), str(raw).strip()), 0.7, "master", secenekler)
    if k in ("supplier_declared_dg_hz_regulation", "tehlikeli mal yonetmeligi"):


        if slot > 1 or pt in ("BONDING_ADHESIVES", "MACHINE_LUBRICANT") or re.search(_AMZ_DG_RISK, fold(name)):
            return NONE3
        return _ret("Uygun Değil", 0.55, "sabit", secenekler)
    if k in ("batteries_required", "pil gerekli mi?", "pil gerekli mi"):
        s = fold(name)
        v = "Evet" if re.search(r"akulu|bataryali|pilli|lazerli|digital|dijital", s) else "Yok hayır"
        return _ret(v, 0.7, "ad", secenekler)
    if k in ("number_of_items", "urun sayisi"):
        return _ret(adet if adet else 1, 0.7 if adet else 0.5, "ad", secenekler)
    if k in ("unit_count_value", "birim sayisi"):
        if (pt or "") == "ADHESIVE_TAPES":
            L = parse_length_m(name)
            if L:
                return _ret(round(L * (adet or 1), 2), 0.6, "ad", secenekler)
        return _ret(adet if adet else 1, 0.6 if adet else 0.45, "ad", secenekler)
    if k in ("unit_count_type", "birim sayisi turu"):
        return _ret(_UNIT_COUNT_TYPE.get(pt or "", "Adet"), 0.6, "sabit", secenekler)
    if k in ("model_number", "model numarasi", "part_number", "parca numarasi", "model_name", "model adi"):
        v = _mget(master, "KOD")
        return _ret(str(v).strip() if v is not None else None, 0.8, "master", secenekler)
    if k in ("included_components", "icindeki parcalar"):
        if slot > 1:
            return NONE3
        if secenekler is not None:
            for o in secenekler:
                if fold(o) in ("sadece alet", "yalnizca alet"):
                    return (o, 0.5, "sabit")
            return NONE3
        return _ret(("%d adet %s" % (adet or 1, name))[:120], 0.4, "ad")
    if k in ("color", "renk"):
        cs = parse_colors(name)
        if len(cs) == 1:
            return _ret(cs[0], 0.7, "ad", secenekler)
        if len(cs) > 1:
            return _ret("Çok Renkli", 0.4, "ad", secenekler)
        return NONE3
    if k in ("material", "malzeme"):
        return _amz_material(name, secenekler)
    if k in ("size", "boyut"):
        v = parse_size_text(name)
        return _ret(v, 0.5, "ad", secenekler) if v else NONE3
    if k in ("power_source_type", "guc kaynagi"):
        s = fold(name)
        v = "Pnömatik" if "havali" in s else ("Batarya Enerjili" if re.search(r"akulu|bataryal", s) else None)
        return _ret(v, 0.5, "ad", secenekler) if v else NONE3
    if k in ("number_of_boxes", "kutu sayisi"):
        return _ret(1, 0.6, "sabit", secenekler)
    if k in ("is_fragile", "kirilabilir mi?", "is_expiration_dated_product", "montaj gerektirir", "is_assembly_required"):
        return _ret("Yok hayır", 0.5, "sabit", secenekler)
    if k in ("item_package_weight", "paket agirligi"):
        g = parse_weight_g(name)
        return _ret(g, 0.3, "ad", secenekler) if g else NONE3
    return NONE3


def _is_ptt_label(label):
    low = re.sub(r"\s+", " ", fold(label).strip())
    if low.startswith("amz:") or low.startswith("amazon:"):
        return False
    if low.startswith("ptt:"):
        return True
    return low in _PTT_EXACT or re.match(r"^resim\s*\d+", low) is not None


def cikar(alan_etiketi, urun_adi, kategori=None, secenekler=None, master_satiri=None):

    lab = str(alan_etiketi or "")
    low = fold(lab).strip()
    if low.startswith("ptt:"):
        lab = lab[4:]
    if low.startswith("amazon:"):
        lab = "AMZ:" + lab[7:]
    if _is_ptt_label(lab):
        return _ptt_cikar(lab, urun_adi, kategori, secenekler, master_satiri)
    return _amz_cikar(lab, urun_adi, kategori, secenekler, master_satiri)


def cikar_pz(pz, alan_etiketi, urun_adi, kategori=None, secenekler=None, master_satiri=None):

    if pz not in ("ptt", "amazon"):
        raise ValueError("pz 'ptt' veya 'amazon' olmali: %r" % (pz,))
    lab = str(alan_etiketi or "")
    low = fold(lab).strip()
    if low.startswith("ptt:"):
        return _ptt_cikar(lab[4:], urun_adi, kategori, secenekler, master_satiri)
    if low.startswith("amazon:"):
        return _amz_cikar("AMZ:" + lab[7:], urun_adi, kategori, secenekler, master_satiri)
    if low.startswith("amz:"):
        return _amz_cikar(lab, urun_adi, kategori, secenekler, master_satiri)
    if pz == "ptt":
        return _ptt_cikar(lab, urun_adi, kategori, secenekler, master_satiri)
    return _amz_cikar(lab, urun_adi, kategori, secenekler, master_satiri)
