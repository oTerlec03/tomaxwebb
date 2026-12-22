from __future__ import annotations

import copy
import html
import json
import os
import posixpath
import re
import tempfile
import time
import unicodedata
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

REPO = Path(__file__).resolve().parents[2]
SABLON_KOK = REPO / "data" / "sablonlar" / "kategori"

KULLANILMAZ = {
    "allen anahtarları15.06.26-11.03.xlsx":
        "Kategori kimliği 'Alyan, Lokma Takımı' şablonuyla aynı (e10c8842-…): ürün YANLIŞ kategoriye yaratılır; Pazarama'dan doğru şablon indirilene dek kullanılamaz",
}
INDEKS_YOLU = SABLON_KOK / "_indeks.json"

PAZARYERI_KLASOR = {
    "trendyol": "Trendyol", "hepsiburada": "HepsiBurada", "n11": "N11", "pazarama": "Pazarama",
    "idefix": "idefix", "koctas": "Koctas", "ptt": "PTT", "amazon": "Amazon",
}
_TAKMA = {"ty": "trendyol", "hb": "hepsiburada", "idf": "idefix", "pz": "pazarama", "koc": "koctas", "amz": "amazon",
          "pttavm": "ptt", "koctasmirakl": "koctas"}
BUYUK_LISTE = 3000
_UZANTILAR = (".xlsx", ".xlsm")

_URI_X14_DV = "{CCE6A557-97BC-4b89-ADB6-D9C93CAAB3DF}"

_TR = str.maketrans({"ı": "i", "İ": "i", "I": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g", "ç": "c", "Ç": "c",
                     "ö": "o", "Ö": "o", "ü": "u", "Ü": "u", "â": "a", "Â": "a", "î": "i", "Î": "i", "û": "u", "Û": "u"})


def _fold(s) -> str:

    if s is None:
        return ""
    t = unicodedata.normalize("NFKC", str(s)).translate(_TR).lower()
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip()


def _slug(s) -> str:
    return re.sub(r"[^a-z0-9]+", "-", _fold(s)).strip("-")


def _etiket(s) -> str:
    return " ".join(str(s).split()) if s is not None else ""


def _m(v) -> str:

    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float):
        if v == int(v) and abs(v) < 1e15:
            return str(int(v))
        return repr(v)
    return str(v).strip()


def _anahtar(s) -> str:

    t = _fold(re.sub(r"\([^)]*\)", " ", str(s or "")))
    return re.sub(r"[^a-z0-9]", "", t)


def _anahtar_tam(s) -> str:

    return re.sub(r"[^a-z0-9]", "", _fold(s))


def _harf(n: int) -> str:
    s = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _kolon_no(harf: str) -> int:
    n = 0
    for ch in harf.upper():
        n = n * 26 + ord(ch) - 64
    return n


def _xml_coz(s: str) -> str:
    s = html.unescape(s)
    return re.sub(r"_x([0-9A-Fa-f]{4})_", lambda m: chr(int(m.group(1), 16)), s)


_RE_REF = re.compile(r"^\$?([A-Za-z]{1,3})\$?(\d+)$")


def _aralik_coz(ref: str):

    ref = ref.strip().replace("$", "")
    if ":" in ref:
        a, b = ref.split(":", 1)
    else:
        a = b = ref
    ma, mb = _RE_REF.match(a), _RE_REF.match(b)
    if not ma or not mb:
        return None
    return (_kolon_no(ma.group(1)), int(ma.group(2)), _kolon_no(mb.group(1)), int(mb.group(2)))


def _renk_rgb(c):
    if not c or c[0] != "rgb":
        return None
    h = str(c[1])[-6:]
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return None


def _kirmizi(c) -> bool:

    if not c:
        return False
    if c[0] == "indexed":
        return c[1] in (2, 10)
    rgb = _renk_rgb(c)
    return bool(rgb and rgb[0] >= 180 and rgb[1] <= 80 and rgb[2] <= 80)


def _mor(c) -> bool:
    rgb = _renk_rgb(c)
    return bool(rgb and rgb[0] >= 200 and rgb[1] <= 60 and rgb[2] >= 200)


def _yesil(c) -> bool:
    rgb = _renk_rgb(c)
    return bool(rgb and rgb[1] >= 170 and rgb[0] <= 160 and rgb[2] <= 110)


class _Xlsx:


    def __init__(self, yol):
        self.yol = str(yol)
        self.z = zipfile.ZipFile(self.yol)
        self._sayfalar = None
        self._adlar = None
        self._stil = None
        self._sst_onbellek = {}
        self._sst_akis = None
        self._sst_dosya = None
        self._sst_son = 0
        self._sst_bitti = False

    def kapat(self):
        if self._sst_dosya is not None and not self._sst_dosya.closed:
            self._sst_dosya.close()
        self.z.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.kapat()


    def _wb(self):
        if self._sayfalar is not None:
            return
        kok = ET.fromstring(self.z.read("xl/workbook.xml"))
        ns = kok.tag[1:kok.tag.index("}")] if kok.tag.startswith("{") else ""
        rels = {}
        if "xl/_rels/workbook.xml.rels" in self.z.namelist():
            for r in ET.fromstring(self.z.read("xl/_rels/workbook.xml.rels")):
                rels[r.get("Id")] = r.get("Target") or ""
        sayfalar, adlar = [], {}
        for sh in kok.iter("{%s}sheet" % ns):
            rid = next((v for k, v in sh.attrib.items() if k.endswith("}id")), None)
            hedef = rels.get(rid, "")
            part = hedef.lstrip("/") if hedef.startswith("/") else posixpath.normpath(posixpath.join("xl", hedef))
            sayfalar.append({"ad": sh.get("name"), "durum": sh.get("state") or "visible", "part": part})
        for dn in kok.iter("{%s}definedName" % ns):
            ad = dn.get("name")
            yerel = dn.get("localSheetId")
            adlar[ad if yerel is None else "%s@%s" % (ad, yerel)] = (dn.text or "").strip()
        self._sayfalar, self._adlar = sayfalar, adlar

    @property
    def sayfalar(self):
        self._wb()
        return self._sayfalar

    @property
    def adlar(self):
        self._wb()
        return self._adlar

    def sayfa_ad_listesi(self):
        return [s["ad"] for s in self.sayfalar]

    def sayfa_bul(self, ad):

        if ad is None:
            return None
        for s in self.sayfalar:
            if s["ad"] == ad:
                return s
        f = _fold(ad)
        for s in self.sayfalar:
            if _fold(s["ad"]) == f:
                return s
        return None


    def stil(self, idx):

        if self._stil is None:
            self._stil = self._stil_oku()
        fonts, fills, xfs = self._stil
        try:
            fid, fl = xfs[int(idx or 0)]
            yazi, kalin = fonts[fid] if fid < len(fonts) else (None, False)
            tip, fg = fills[fl] if fl < len(fills) else (None, None)
        except (IndexError, ValueError, TypeError):
            return {"yazi": None, "kalin": False, "dolgu": None, "dolgu_tip": None}
        return {"yazi": yazi, "kalin": kalin, "dolgu": fg if tip == "solid" else None, "dolgu_tip": tip}

    def _stil_oku(self):
        def renk(el):
            if el is None:
                return None
            if el.get("rgb"):
                return ("rgb", el.get("rgb").upper())
            if el.get("indexed") is not None:
                return ("indexed", int(el.get("indexed")))
            if el.get("theme") is not None:
                return ("theme", int(el.get("theme")), round(float(el.get("tint") or 0), 2))
            if el.get("auto"):
                return ("auto",)
            return None

        try:
            kok = ET.fromstring(self.z.read("xl/styles.xml"))
        except KeyError:
            return [], [], []
        ns = kok.tag[1:kok.tag.index("}")] if kok.tag.startswith("{") else ""
        q = lambda t: "{%s}%s" % (ns, t)
        fonts, fills, xfs = [], [], []
        for f in kok.iterfind("%s/%s" % (q("fonts"), q("font"))):
            b = f.find(q("b"))
            kalin = b is not None and b.get("val") not in ("0", "false")
            fonts.append((renk(f.find(q("color"))), kalin))
        for f in kok.iterfind("%s/%s" % (q("fills"), q("fill"))):
            pf = f.find(q("patternFill"))
            if pf is None:
                fills.append((None, None))
            else:
                fills.append((pf.get("patternType"), renk(pf.find(q("fgColor")))))
        for x in kok.iterfind("%s/%s" % (q("cellXfs"), q("xf"))):
            xfs.append((int(x.get("fontId") or 0), int(x.get("fillId") or 0)))
        return fonts, fills, xfs


    def _sst_ilerle(self, hedef_idx):

        if self._sst_bitti or self._sst_son > hedef_idx:
            return
        if self._sst_akis is None:
            try:
                f = self.z.open("xl/sharedStrings.xml")
            except KeyError:
                self._sst_bitti = True
                return
            self._sst_dosya = f
            self._sst_akis = ET.iterparse(f)
        si_t = t_t = r_t = None
        for _ev, el in self._sst_akis:
            if si_t is None:
                ns = el.tag[1:el.tag.index("}")] if el.tag.startswith("{") else ""
                si_t, t_t, r_t = "{%s}si" % ns, "{%s}t" % ns, "{%s}r" % ns
            if el.tag != si_t:
                continue
            self._sst_son += 1
            parcalar = []
            for ch in el:
                if ch.tag == t_t:
                    parcalar.append(ch.text or "")
                elif ch.tag == r_t:
                    for sub in ch:
                        if sub.tag == t_t:
                            parcalar.append(sub.text or "")
            self._sst_onbellek[self._sst_son - 1] = "".join(parcalar)
            el.clear()
            if self._sst_son > hedef_idx:
                return
        self._sst_bitti = True
        self._sst_dosya.close()

    def _sst_coz(self, indeksler):

        istenen = set(indeksler)
        if istenen:
            self._sst_ilerle(max(istenen))
        return {i: self._sst_onbellek.get(i) for i in istenen}


    def _satirlar_ham(self, part, ilk=1, son=None):

        ns = None
        row_t = c_t = v_t = is_t = t_t = r_t = f_t = None
        onceki = 0
        with self.z.open(part) as f:
            for _ev, el in ET.iterparse(f):
                if ns is None:
                    ns = el.tag[1:el.tag.index("}")] if el.tag.startswith("{") else ""
                    row_t, c_t, v_t, is_t, t_t, r_t, f_t = ("{%s}%s" % (ns, x) for x in ("row", "c", "v", "is", "t", "r", "f"))
                if el.tag != row_t:
                    continue
                r = int(el.get("r") or onceki + 1)
                onceki = r
                if r < ilk:
                    el.clear()
                    continue
                if son is not None and r > son:
                    break
                hucreler, son_c = [], 0
                for c in el:
                    if c.tag != c_t:
                        continue
                    ref = c.get("r")
                    col = 0
                    if ref:
                        for ch in ref:
                            o = ord(ch)
                            if 65 <= o <= 90:
                                col = col * 26 + o - 64
                            elif 97 <= o <= 122:
                                col = col * 26 + o - 96
                            else:
                                break
                    if not col:
                        col = son_c + 1
                    son_c = col
                    t = c.get("t") or "n"
                    s = int(c.get("s") or 0)
                    if t == "inlineStr":
                        ie = c.find(is_t)
                        v = None
                        if ie is not None:
                            p = []
                            for ch in ie:
                                if ch.tag == t_t:
                                    p.append(ch.text or "")
                                elif ch.tag == r_t:
                                    p.extend((sub.text or "") for sub in ch if sub.tag == t_t)
                            v = "".join(p)
                        t = "str"
                    else:
                        ve = c.find(v_t)
                        v = ve.text if ve is not None else None
                        if (v is None or v == "") and c.find(f_t) is not None:
                            t, v = "str", "=" + (c.find(f_t).text or "")
                    hucreler.append((col, t, v, s))
                el.clear()
                yield r, hucreler

    @staticmethod
    def _deger(t, v, sst):
        if v is None:
            return None
        if t == "s":
            try:
                return sst.get(int(v))
            except ValueError:
                return None
        if t in ("str", "e", "d"):
            return v
        if t == "b":
            return v == "1"
        try:
            return int(v) if re.fullmatch(r"-?\d+", v) else float(v)
        except ValueError:
            return v

    def satir_oku(self, ad_veya_part, ilk=1, son=None, bos_dahil=False):

        part = ad_veya_part
        sh = self.sayfa_bul(ad_veya_part)
        if sh is not None:
            part = sh["part"]
        ham = list(self._satirlar_ham(part, ilk, son))
        idx = {int(v) for _r, hs in ham for (_c, t, v, _s) in hs if t == "s" and v is not None}
        sst = self._sst_coz(idx) if idx else {}
        out = []
        for r, hs in ham:
            d = {}
            for c, t, v, s in hs:
                val = self._deger(t, v, sst)
                if val is None and not bos_dahil:
                    continue
                d[c] = (val, s)
            out.append((r, d))
        return out

    def sutunlari_oku(self, part, istenen):

        if not istenen:
            return {}
        r_min = min(a for a, _ in istenen.values())
        r_max = None if any(b is None for _, b in istenen.values()) else max(b for _, b in istenen.values())
        ham = {c: [] for c in istenen}
        for r, hs in self._satirlar_ham(part, r_min, r_max):
            for c, t, v, _s in hs:
                if c in istenen and v is not None and v != "":
                    a, b = istenen[c]
                    if r >= a and (b is None or r <= b):
                        ham[c].append((r, t, v))
        idx = set()
        for c, lst in ham.items():
            if len(lst) <= BUYUK_LISTE:
                idx.update(int(v) for _r, t, v in lst if t == "s")
        sst = self._sst_coz(idx) if idx else {}
        out = {}
        for c, lst in ham.items():
            if len(lst) > BUYUK_LISTE:
                out[c] = (len(lst), None)
            else:
                out[c] = (len(lst), [(r, self._deger(t, v, sst)) for r, t, v in lst])
        return out

    def tum_sutun_degerleri(self, part, kolon, r1=1, r2=None):

        ham = []
        for r, hs in self._satirlar_ham(part, r1, r2):
            for c, t, v, _s in hs:
                if c == kolon and v is not None and v != "":
                    ham.append((r, t, v))
        idx = {int(v) for _r, t, v in ham if t == "s"}
        sst = self._sst_coz(idx) if idx else {}
        return [(r, self._deger(t, v, sst)) for r, t, v in ham]

    def boyut_satir(self, part):

        with self.z.open(part) as f:
            bas = f.read(4096).decode("utf-8", "replace")
        m = re.search(r"<dimension\s+ref=\"([^\"]+)\"", bas)
        if not m:
            return None
        ar = _aralik_coz(m.group(1))
        return ar[3] if ar else None


    def kuyruk(self, part):
        veri = self.z.read(part)
        i = veri.rfind(b"</sheetData>")
        return veri[i:].decode("utf-8", "replace") if i >= 0 else veri.decode("utf-8", "replace")

    def dv_oku(self, part):

        return _dv_ayikla(self.kuyruk(part))

    def cf_say(self, part):
        t = self.kuyruk(part)
        std = len(re.findall(r"<cfRule\b", t))
        x14 = len(re.findall(r"<(?:\w+:)cfRule\b", t))
        return std, x14


def _attr(s: str) -> dict:
    return {k: _xml_coz(v) for k, v in re.findall(r"([\w:.\-]+)\s*=\s*\"([^\"]*)\"", s)}


def _dv_ayikla(tail: str) -> list:
    out = []

    for m in re.finditer(r"<dataValidation\b((?:[^>\"']|\"[^\"]*\"|'[^']*')*?)(?:/>|>(.*?)</dataValidation>)", tail, re.S):
        a = _attr(m.group(1))
        ic = m.group(2) or ""
        f1 = re.search(r"<formula1>(.*?)</formula1>", ic, re.S)
        f2 = re.search(r"<formula2>(.*?)</formula2>", ic, re.S)
        out.append({
            "tur": a.get("type"), "kaynak": "dv",
            "sqref": [x for x in (_aralik_coz(p) for p in (a.get("sqref") or "").split()) if x],
            "f1": _xml_coz(f1.group(1)) if f1 else None, "f2": _xml_coz(f2.group(1)) if f2 else None,
            "istem": a.get("prompt"), "hata": a.get("error"),
        })
    for ext in re.finditer(r"<ext\b[^>]*uri=\"%s\"[^>]*>(.*?)</ext>" % re.escape(_URI_X14_DV), tail, re.S | re.I):
        for m in re.finditer(r"<(?:\w+:)?dataValidation\b([^>]*)>(.*?)</(?:\w+:)?dataValidation>", ext.group(1), re.S):
            a = _attr(m.group(1))
            ic = m.group(2)
            fs = []
            for fm in re.finditer(r"<(?:\w+:)?formula([12])>\s*<(?:\w+:)?f>(.*?)</(?:\w+:)?f>", ic, re.S):
                fs.append((fm.group(1), _xml_coz(fm.group(2))))
            sq = re.search(r"<(?:\w+:)?sqref>(.*?)</(?:\w+:)?sqref>", ic, re.S)
            ref = sq.group(1).split() if sq else []
            out.append({
                "tur": a.get("type"), "kaynak": "dv_x14",
                "sqref": [x for x in (_aralik_coz(p) for p in ref) if x],
                "f1": next((v for k, v in fs if k == "1"), None), "f2": next((v for k, v in fs if k == "2"), None),
                "istem": a.get("prompt"), "hata": a.get("error"),
            })
    return out


_RE_ARALIK = re.compile(
    r"^(?:'((?:[^']|'')+)'|([^'!]+))!\$?([A-Z]{1,3})\$?(\d+)(?::\$?([A-Z]{1,3})\$?(\d+))?$")
_RE_YEREL = re.compile(r"^\$?([A-Z]{1,3})\$?(\d+)(?::\$?([A-Z]{1,3})\$?(\d+))?$")


def _hedef_aralik(f: str, adlar: dict, varsayilan_sayfa: str):

    f = (f or "").strip()
    if f.startswith("="):
        f = f[1:].strip()
    for _ in range(3):
        if f in adlar:
            f = adlar[f].strip()
        else:
            break
    m = _RE_ARALIK.match(f)
    if m:
        sayfa = (m.group(1) or m.group(2)).replace("''", "'")
        c1, r1 = _kolon_no(m.group(3)), int(m.group(4))
        c2 = _kolon_no(m.group(5)) if m.group(5) else c1
        r2 = int(m.group(6)) if m.group(6) else r1
        return sayfa, c1, r1, c2, r2
    m = _RE_YEREL.match(f)
    if m:
        c1, r1 = _kolon_no(m.group(1)), int(m.group(2))
        c2 = _kolon_no(m.group(3)) if m.group(3) else c1
        r2 = int(m.group(4)) if m.group(4) else r1
        return varsayilan_sayfa, c1, r1, c2, r2
    return None


def _satir_ici_liste(f: str):

    f = f.strip()
    if len(f) >= 2 and f[0] == '"' and f[-1] == '"':
        govde = f[1:-1].replace('""', '"')
        return [p.strip() for p in govde.split(",") if p.strip() != ""]
    return None


def _liste_degeri(v) -> str:
    return _m(v)


def _tekil(liste):

    gorulen, out = set(), []
    for x in liste:
        if x not in gorulen:
            gorulen.add(x)
            out.append(x)
    return out


class _ListeCozucu:


    def __init__(self, xl: _Xlsx):
        self.xl = xl
        self.adlar = xl.adlar
        self._sayfa_onbellek = {}

    def istek_ekle(self, istekler, f, varsayilan_sayfa):
        h = _hedef_aralik(f, self.adlar, varsayilan_sayfa)
        if h is None:
            return None
        sh = self.xl.sayfa_bul(h[0])
        if sh is None:
            return None
        istekler.setdefault(sh["part"], {})
        c1, r1, c2, r2 = h[1:]
        for c in range(c1, c2 + 1):
            a, b = istekler[sh["part"]].get(c, (r1, r2))
            istekler[sh["part"]][c] = (min(a, r1), max(b, r2))
        return sh["part"], c1, r1, c2, r2

    def yukle(self, istekler):
        for part, cols in istekler.items():
            if part not in self._sayfa_onbellek:
                self._sayfa_onbellek[part] = {}
            eksik = {c: ar for c, ar in cols.items() if c not in self._sayfa_onbellek[part]}
            if eksik:
                oku = self.xl.sutunlari_oku(part, eksik)
                for c, (adet, vals) in oku.items():
                    self._sayfa_onbellek[part][c] = (adet, vals, eksik[c])

    def degerler(self, hedef):

        part, c1, r1, c2, r2 = hedef
        toplam, deger, tam = 0, [], True
        satir_bazli = []
        for c in range(c1, c2 + 1):
            adet, vals, (a, b) = self._sayfa_onbellek[part][c]
            if vals is None:
                toplam += adet
                tam = False
                continue
            sec = [(r, v) for r, v in vals if r1 <= r <= r2 and v is not None and _m(v) != ""]
            toplam += len(sec)
            satir_bazli.extend(sec)
        if not tam:
            return None, toplam
        satir_bazli.sort(key=lambda x: x[0])
        return [_liste_degeri(v) for _r, v in satir_bazli], toplam


def _dosya_kimlik(pz: str, yol: Path) -> dict:
    stem = yol.stem
    kid, ad, ek = None, stem, {}
    if pz == "trendyol":
        ad = stem.replace("-", " ")
    elif pz == "hepsiburada":
        ad = re.sub(r"-+", " ", stem).strip()
    elif pz == "n11":
        m = re.match(r"^(\d+)[_\-\s]+(.+)$", stem)
        if m:
            kid, ad = m.group(1), m.group(2).strip()
    elif pz == "pazarama":
        m = re.match(r"^(.*?)\s*(\d{2}\.\d{2}\.\d{2}-\d{2}\.\d{2})(-\d+)?$", stem)
        if m:
            ad = m.group(1).strip()
            ek = {"tarih": m.group(2) + (m.group(3) or "")}
    elif pz == "idefix":
        m = re.match(r"^(.+?)-(\d{3,7})-(\d{8,14})$", stem)
        if m:
            ad = m.group(1).replace("-", " ")
            ek = {"on_kimlik": m.group(2), "zaman": m.group(3)}
    return {"ad": ad, "kimlik_oneki": kid, "ek": ek, "stem": stem}


_SLUG_ONBELLEK = {}


def _slug_haritasi(pz: str) -> dict:

    kl = SABLON_KOK / PAZARYERI_KLASOR[pz]
    try:
        mt = kl.stat().st_mtime
    except OSError:
        return {}
    anah = (str(kl), mt)
    if anah in _SLUG_ONBELLEK:
        return _SLUG_ONBELLEK[anah]
    dosyalar = sorted(p for p in kl.iterdir() if p.suffix.lower() in _UZANTILAR and not p.name.startswith("~$"))
    taban = {}
    for p in dosyalar:
        taban.setdefault(_slug(_dosya_kimlik(pz, p)["ad"]) or _slug(p.stem), []).append(p)
    harita = {}
    for s, lst in taban.items():
        if len(lst) == 1:
            harita[lst[0].name] = s
        else:
            for p in lst:
                k = _dosya_kimlik(pz, p)
                ayirt = _slug(k["ek"].get("zaman") or k["ek"].get("tarih") or p.stem)
                harita[p.name] = "%s-%s" % (s, ayirt)
    _SLUG_ONBELLEK.clear()
    _SLUG_ONBELLEK[anah] = harita
    return harita


def _sozluk_oku(xl: _Xlsx, sayfa_adi: str) -> dict:
    if xl.sayfa_bul(sayfa_adi) is None:
        return {}
    out = {}
    for _r, hs in xl.satir_oku(sayfa_adi, 1, 400):
        vals = {c: _m(v[0]) for c, v in hs.items() if _m(v[0]) != ""}
        a = vals.get(1)
        if not a or _fold(a) in ("alan adi", "baslik", "bilgiler", "renk aciklamasi", "#"):
            continue
        zc = next((c for c in (2, 3, 4) if c in vals and re.match(r"^(zorunlu|zorunu|opsiyonel)", _fold(vals[c])) and len(vals[c]) < 40), None)
        if zc is None:
            continue
        if zc == 2:
            aciklama, std = vals.get(3), vals.get(4)
        else:
            aciklama, std = vals.get(2), None
        out[_etiket(a)] = {"zorunlu": vals[zc], "aciklama": aciklama, "deger_standardi": std}
    return out


def _sozluk_zorunlu_mu(ham: str) -> bool:
    f = _fold(ham)
    return f in ("zorunlu", "zorunu") or (f.startswith("zorunlu") and "degil" not in f and "/" not in f)


def _sozluk_eslestir(sozluk: dict) -> dict:
    return {_anahtar(k): v for k, v in sozluk.items() if _anahtar(k)}


def _sozluk_bul(esl: dict, etiket: str):
    k = _anahtar(etiket)
    if not k:
        return None
    if k in esl:
        return esl[k]
    for ak, v in esl.items():
        if len(ak) >= 5 and len(k) >= 5 and (k.startswith(ak) or ak.startswith(k)):
            return v
    return None


def _pz(pz) -> str:
    k = _fold(pz).replace(" ", "").replace("ç", "c")
    k = _TAKMA.get(k, k)
    if k not in PAZARYERI_KLASOR:
        raise ValueError("bilinmeyen pazaryeri: %r (beklenen: %s)" % (pz, ", ".join(PAZARYERI_KLASOR)))
    return k


def sablon_listesi(pz) -> list:

    pz = _pz(pz)
    kl = SABLON_KOK / PAZARYERI_KLASOR[pz]
    if not kl.is_dir():
        return []
    return sorted((p for p in kl.iterdir() if p.is_file() and p.suffix.lower() in _UZANTILAR and not p.name.startswith("~$")),
                  key=lambda p: p.name.lower())


def sablon_ara(pz, anahtar) -> list:

    pz = _pz(pz)
    a = str(anahtar).strip()
    p = Path(a)


    if p.suffix.lower() in _UZANTILAR and p.parent != Path(".") and p.is_file():
        return [p]
    dosyalar = sablon_listesi(pz)
    harita = _slug_haritasi(pz)

    sonuc = [d for d in dosyalar if d.name == a or d.stem == a or d.name.lower() == a.lower()]
    if sonuc:
        return sonuc

    s = _slug(a)
    sonuc = [d for d in dosyalar if harita.get(d.name) == s]
    if sonuc:
        return sonuc

    f = _fold(a)
    sonuc = []
    for d in dosyalar:
        k = _dosya_kimlik(pz, d)
        if _fold(k["ad"]) == f or _fold(d.stem) == f or (k["kimlik_oneki"] and k["kimlik_oneki"] == a) or _slug(k["ad"]) == s:
            sonuc.append(d)
    if sonuc:
        return sonuc

    if len(dosyalar) == 1 and (not f or f in (pz, "tek", "varsayilan", "default", _fold(PAZARYERI_KLASOR[pz]))):
        return dosyalar

    if pz == "amazon":
        yol = amazon_tip_dosyasi(a)
        if yol is not None:
            return [yol]

    idx = indeks_oku()
    if idx:
        for kayit in idx.get("sablonlar", []):
            if kayit.get("pazaryeri") == pz and kayit.get("kategori_id") and str(kayit["kategori_id"]) == a:
                yol = SABLON_KOK / kayit["dosya"]
                if yol.is_file():
                    sonuc.append(yol)
    return sonuc


_AMZ_TIP_ONBELLEK = {}


def amazon_urun_tipleri() -> dict:

    out = {}
    for yol in sablon_listesi("amazon"):
        try:
            st = yol.stat()
        except OSError:
            continue
        anah = (str(yol), st.st_mtime_ns)
        if anah not in _AMZ_TIP_ONBELLEK:
            tipler = []
            with _Xlsx(yol) as xl:
                sh = xl.sayfa_bul("AttributePTDMAP")
                if sh is not None:
                    r1 = xl.satir_oku(sh["part"], 1, 1)
                    if r1:
                        tipler = [_m(v[0]) for c, v in sorted(r1[0][1].items()) if c >= 2 and _m(v[0]) != ""]
            _AMZ_TIP_ONBELLEK[anah] = tipler
        for t in _AMZ_TIP_ONBELLEK[anah]:
            out.setdefault(t.upper(), yol)
    return out


def amazon_tip_dosyasi(urun_tipi):

    return amazon_urun_tipleri().get(str(urun_tipi).strip().upper().replace("-", "_").replace(" ", "_"))


def sablon_bul(pz, anahtar):

    adaylar = sablon_ara(pz, anahtar)
    if not adaylar:
        return None
    if len(adaylar) > 1:
        raise ValueError("%r birden çok şablonla eşleşiyor: %s" % (anahtar, ", ".join(p.name for p in adaylar)))
    return adaylar[0]


_ANA_AYAR = {
    "trendyol": {"sayfa": "Ürünlerinizi Burada Listeleyin", "baslik": 1, "veri": 2},
    "hepsiburada": {"sayfa": None, "baslik": 3, "zorunlu": 2, "veri": 4},
    "n11": {"sayfa": "Toplu Ürün Ekle", "baslik": 1, "veri": 2},
    "pazarama": {"sayfa": "Ürünlerinizi Burada Listeleyin", "baslik": 1, "veri": 2},
    "idefix": {"sayfa": "Ürünlerinizi Burada Listeleyin", "baslik": 1, "veri": 2},
    "koctas": {"sayfa": "Data", "baslik": 2, "veri": 3, "ust_baslik": 1},
    "ptt": {"sayfa": "Ürünler", "baslik": 1, "veri": 2},
    "amazon": {"sayfa": "Şablon", "baslik": 5, "veri": 7, "etiket_tr": 4, "grup": 3, "ornek": 6},
}
_HB_YARDIMCI = {"sablon bilgileri ve standartlar", "hidden-loopup", "product-type-and-category", "attribute-mappings"}


_YAN_LISTE = {
    "idefix": {"Marka": ("Markalar", "Marka Id", "Marka Adı")},
    "ptt": {"Marka": ("Marka Listesi", "Marka Adı", None), "Kategori id": ("Kategori ID", None, None)},
}

_TEMEL = {
    "trendyol": ["Barkod", "Model Kodu", "Marka", "Kategori", "Para Birimi", "Ürün Adı", "Ürün Açıklaması",
                 "Piyasa Satış Fiyatı (KDV Dahil)", "Trendyol'da Satılacak Fiyat (KDV Dahil)", "Ürün Stok Adedi", "Stok Kodu",
                 "KDV Oranı", "ÖTV Oranı", "Desi", "Parti/Lot/SKT Bilgisi", "Görsel 1", "Görsel 2", "Görsel 3", "Görsel 4",
                 "Görsel 5", "Görsel 6", "Görsel 7", "Görsel 8", "Sevkiyat Süresi", "Sevkiyat Tipi", "Menşei",

                 "Üretici Adı", "Üretici Adres Bilgisi", "Üretici Mail Adresi", "Birincil İthalatçı Adı",
                 "Birincil İthalatçı Adres Bilgisi", "Birincil İthalatçı Mail Adresi", "İkincil İthalatçı Adı",
                 "İkincil İthalatçı Adres Bilgisi", "İkincil İthalatçı Mail Adresi", "Üçüncül İthalatçı Adı",
                 "Üçüncül İthalatçı Adres Bilgisi", "Üçüncül İthalatçı Mail Adresi", "Kullanım Talimatı/Uyarıları",
                 "Bakım Talimatları (Genel)", "Diğer Özellikler", "Paket Görseli (arka)"],
    "hepsiburada": ["Ürün Adı", "Satıcı Stok Kodu", "Barkod", "Varyant Grup Id", "Ürün Açıklaması", "Marka", "Desi", "KDV",
                    "Garanti Süresi (Ay)", "Görsel1", "Görsel2", "Görsel3", "Görsel4", "Görsel5", "Görsel6", "Görsel7",
                    "Görsel8", "Görsel9", "Görsel10", "Fiyat", "Stok", "Video", "Üretici Bilgisi",
                    "Kullanım Talimatı/Uyarıları", "Menşei", "İthalatçı/ Yetkili Temsilci/ İfa Hizmet Sağlayıcı",
                    "CE Uygunluk Sembolu", "Paket Görseli (ön)", "Paket Görseli (arka)"],
    "n11": ["Stok Kodu", "Model Kodu", "Marka", "Kategori", "Para Birimi", "Ürün Adı", "Ürün Açıklaması",
            "Piyasa Satış Fiyatı (KDV Dahil)", "N11 Satış Fiyatı (KDV Dahil)", "Stok", "KDV Oranı", "Hazırlık Süresi",
            "Teslimat Şablonu İsmi", "Katalog ID", "Barkod (GTIN,EAN)", "Maksimum Satış Adedi"]
            + ["Görsel %d" % i for i in range(1, 13)],
    "pazarama": ["Barkod", "Marka", "Grup Kodu", "Kategori", "Para Birimi", "Ürün Adı", "Ürün Açıklama", "Satış Fiyatı",
                 "İndirimli Satış Fiyatı", "Stok Adedi", "Stok Kodu", "KDV Oranı", "Görsel Linki-1", "Görsel Linki-2",
                 "Görsel Linki-3", "Görsel Linki-4", "Görsel Linki-5", "Maksimum Ürün Satış Adedi Kısıtı", "Ürün Bilgi Formu",
                 "Son Kullanma Tarihi", "Seri No", "Parti No", "Kullanım Kılavuzu Linki", "Ön Ambalaj Linki",
                 "Arka Ambalaj Linki", "ÖTV Oranı"],
    "idefix": ["Ürün Adı", "Barkod", "Kategori", "Marka", "Ürün Açıklaması", "Satıcı Stok Kodu", "Varyant Grup Id",
               "Stok Adedi", "Idefix Satış Fiyatı", "Piyasa Satış Fiyatı", "KDV", "Desi", "Menşei", "Üretici Bilgisi",
               "İthalatçı / Yetkili Temsilci / İfa Hizmet Sağlayıcı", "CE Uygunluk Sembolü",
               "Kullanım Talimatı / Uyarıları Görseli", "Paket Görseli (Ön)", "Paket Görseli (Arka)",
               "Ürün Bilgi Formu Görseli", "Enerji Sınıfı Görseli", "Enerji ve Besin Değerleri Görseli", "Parti/Lot/SKT"]
              + ["Görsel %d" % i for i in range(1, 9)],
}


def _temel_kumesi(pz):
    return {_anahtar_tam(x) for x in _TEMEL.get(pz, [])}


def sablon_oku(pz, dosya_veya_slug, kategori=None, urun_tipi=None) -> dict:

    pz = _pz(pz)
    yol = sablon_bul(pz, dosya_veya_slug)
    if yol is None:
        raise FileNotFoundError("şablon bulunamadı: %s / %r" % (pz, dosya_veya_slug))
    if pz == "amazon" and urun_tipi is None and amazon_tip_dosyasi(dosya_veya_slug) == yol:
        urun_tipi = str(dosya_veya_slug).strip().upper().replace("-", "_").replace(" ", "_")
    st = yol.stat()
    anah = (pz, str(yol), st.st_mtime_ns, st.st_size, kategori, urun_tipi)
    if anah in _SEMA_ONBELLEK:
        return copy.deepcopy(_SEMA_ONBELLEK[anah])
    t0 = time.time()
    with _Xlsx(yol) as xl:
        sema = _SEMA_YAPICI[pz](xl, pz, yol, kategori, urun_tipi)
    sema["dosya_boyut"] = st.st_size
    sema["okuma_sn"] = round(time.time() - t0, 3)
    if len(_SEMA_ONBELLEK) >= 16:
        _SEMA_ONBELLEK.pop(next(iter(_SEMA_ONBELLEK)))
    _SEMA_ONBELLEK[anah] = copy.deepcopy(sema)
    return sema


_SEMA_ONBELLEK = {}


def _kolon_bos(no, etiket_ham):
    return {
        "no": no, "harf": _harf(no), "etiket": _etiket(etiket_ham), "etiket_ham": etiket_ham, "zorunlu": False,
        "isaret": "yok", "kategori_ozel": False, "kategori_ozel_opsiyonel": False, "liste": None, "liste_boyut": 0,
        "liste_kaynak": None, "oneri_listesi": None, "yinelenen": False, "soru": None, "aciklama": None,
    }


def _baslik_kolonlari(xl, part, baslik_satiri, ek_satirlar=()):

    son = max([baslik_satiri] + list(ek_satirlar))
    satirlar = {r: d for r, d in xl.satir_oku(part, 1, son, bos_dahil=True)}
    bas = satirlar.get(baslik_satiri, {})
    kolonlar = []
    for c in sorted(bas):
        v = bas[c][0]
        if v is None or _m(v) == "":
            continue
        k = _kolon_bos(c, v if isinstance(v, str) else _m(v))
        k["_stil"] = bas[c][1]
        kolonlar.append(k)
    return kolonlar, satirlar


def _yinelenenleri_isaretle(kolonlar):
    sayac = {}
    for k in kolonlar:
        sayac.setdefault(_fold(k["etiket"]), []).append(k)
    for lst in sayac.values():
        if len(lst) > 1:
            for i, k in enumerate(lst):
                k["yinelenen"] = True
                k["yinelenen_sira"] = i


def _dv_kolon_eslestir(dvler, kolonlar, veri_satiri):

    kno = {k["no"] for k in kolonlar}
    secili = {}
    for dv in dvler:
        for (c1, r1, c2, r2) in dv["sqref"]:
            for c in range(c1, min(c2, max(kno) if kno else c2) + 1):
                if c not in kno:
                    continue
                kapsar = r1 <= veri_satiri <= r2
                if not kapsar and r2 < veri_satiri:
                    continue
                onc = (0 if kapsar else 1, 0 if dv["tur"] == "list" else 1, 0 if dv["kaynak"] == "dv" else 1)
                if c not in secili or onc < secili[c][0]:
                    secili[c] = (onc, dv)
    return {c: v[1] for c, v in secili.items()}


def _listeleri_coz(xl, kolonlar, dv_harita, varsayilan_sayfa_ad, uyarilar):

    cz = _ListeCozucu(xl)
    istekler, hedefler = {}, {}
    for k in kolonlar:
        dv = dv_harita.get(k["no"])
        if not dv or dv["tur"] != "list" or not dv["f1"]:
            continue
        il = _satir_ici_liste(dv["f1"])
        if il is not None:
            il = _tekil(il)
            k["liste"], k["liste_boyut"], k["liste_kaynak"] = il, len(il), dv["kaynak"]
            continue
        h = cz.istek_ekle(istekler, dv["f1"], varsayilan_sayfa_ad)
        if h is None:
            k["liste_kaynak"] = "formul"
            hedefler[k["no"]] = None
            continue
        hedefler[k["no"]] = (h, dv["kaynak"])
    cz.yukle(istekler)
    for k in kolonlar:
        h = hedefler.get(k["no"])
        if not h:
            continue
        hedef, kaynak = h
        liste, toplam = cz.degerler(hedef)
        k["liste_boyut"] = toplam
        k["liste_kaynak"] = kaynak
        k["_hedef"] = hedef
        if liste is not None and toplam <= BUYUK_LISTE:
            k["liste"] = _tekil(liste)
            k["liste_boyut"] = len(k["liste"])
        elif toplam > BUYUK_LISTE:
            k["liste"] = None


def _yan_liste_ekle(xl, pz, kolonlar, uyarilar):

    tablo = _YAN_LISTE.get(pz, {})
    for k in kolonlar:
        ad = next((v for ak, v in tablo.items() if _fold(ak) == _fold(k["etiket"])), None)
        if not ad or k.get("liste_kaynak"):
            continue
        sayfa, deger_basligi, etiket_basligi = ad
        sh = xl.sayfa_bul(sayfa)
        if sh is None:
            uyarilar.append("liste sayfası yok: %s (%s)" % (sayfa, k["etiket"]))
            continue
        part = sh["part"]
        k["liste_kaynak"] = "sayfa:%s" % sh["ad"]
        k["_yan"] = (part, deger_basligi, etiket_basligi)
        son = xl.boyut_satir(part)
        adet = max(0, (son or 1) - 1)
        k["liste_boyut"] = adet
        if adet and adet <= BUYUK_LISTE and not (pz == "ptt" and _fold(k["etiket"]) == "kategori id"):
            satir1 = xl.satir_oku(part, 1, 1)
            basliklar = {_fold(_m(v[0])): c for c, v in (satir1[0][1].items() if satir1 else [])}
            dc = basliklar.get(_fold(deger_basligi), 1) if deger_basligi else 1
            k["liste"] = _tekil([_m(v) for _r, v in xl.tum_sutun_degerleri(part, dc, 2)])
            k["liste_boyut"] = len(k["liste"])


def _oneri_listeleri(xl, sayfa_adi, baslik_satiri=1):

    sh = xl.sayfa_bul(sayfa_adi)
    if sh is None:
        return None
    satirlar = xl.satir_oku(sh["part"], 1, None)
    if not satirlar:
        return {}
    bas = {c: _etiket(v[0]) for c, v in dict(satirlar[0][1]).items() if satirlar[0][0] == baslik_satiri}
    sut = {c: [] for c in bas}
    for r, d in satirlar:
        if r <= baslik_satiri:
            continue
        for c, (v, _s) in d.items():
            if c in sut and v is not None and _m(v) != "":
                sut[c].append(_m(v))
    return {_fold(bas[c]): vals for c, vals in sut.items() if _fold(bas[c])}


def _temizle_kolon(k):
    return {a: b for a, b in k.items() if not a.startswith("_")}


def _gizli_topla(kolonlar):

    return {k["no"]: {"yan": list(k["_yan"]) if k.get("_yan") else None,
                      "hedef": list(k["_hedef"]) if k.get("_hedef") and k.get("liste") is None else None}
            for k in kolonlar if k.get("_yan") or (k.get("_hedef") and k.get("liste") is None)}


def _meta_kimlik(pz, yol):
    kk = _dosya_kimlik(pz, yol)
    harita = _slug_haritasi(pz)
    return kk, harita.get(yol.name) or _slug(kk["ad"])


_TEK_SABLON_AD = {"ptt": ("ptt", "PTT AVM (tek şablon)"), "koctas": ("koctas", "Koçtaş (Mirakl, tek şablon)")}


def _ortak_cerceve(pz, yol, sayfa_ad, baslik, zorunlu_satiri, veri):
    kk, slug = _meta_kimlik(pz, yol)
    if pz in _TEK_SABLON_AD:
        slug, kk = _TEK_SABLON_AD[pz][0], dict(kk, ad=_TEK_SABLON_AD[pz][1])
    return {
        "pazaryeri": pz, "dosya": str(yol), "slug": slug, "kategori_adi": kk["ad"], "kategori_id": kk["kimlik_oneki"],
        "sayfa": sayfa_ad, "baslik_satiri": baslik, "zorunlu_satiri": zorunlu_satiri, "veri_satiri": veri,
        "kolonlar": [], "sozluk": {}, "uyarilar": [], "ek": {}, "onceden_dolu": {}, "ornek_satirlari": [],
    }


def _onceden_dolu(satirlar, veri_satiri, kolonlar):
    d = {}
    satir = satirlar.get(veri_satiri, {})
    kno = {k["no"] for k in kolonlar}
    for c, (v, _s) in satir.items():
        if c in kno and v is not None and _m(v) != "":
            d[c] = v if not isinstance(v, float) or v != int(v) else int(v)
    return d


def _sozluk_isle(sema, kolonlar, sozluk):
    sema["sozluk"] = sozluk
    esl = _sozluk_eslestir(sozluk)
    for k in kolonlar:
        s = _sozluk_bul(esl, k["etiket"])
        if not s:
            continue
        if s.get("aciklama"):
            k["aciklama"] = s["aciklama"]
        k["sozluk_zorunlu"] = _sozluk_zorunlu_mu(s.get("zorunlu") or "")
        if k["sozluk_zorunlu"] and not k["zorunlu"]:
            k["pratikte_zorunlu"] = True


def _soru_uret(kolonlar, goster_alani="etiket"):
    for k in kolonlar:
        ad = k.get(goster_alani) or k["etiket"]
        k["soru"] = "%s nedir?" % ad


def _sonlandir(sema, kolonlar, satirlar, veri_satiri, uyarilar, temel=None, dvler=None):

    _yinelenenleri_isaretle(kolonlar)
    yin = {}
    for k in kolonlar:
        if k.get("yinelenen"):
            yin.setdefault(k["etiket"], []).append(k)
    if yin:

        sema["ek"]["yinelenenler"] = {
            e: {"kolonlar": [k["no"] for k in lst],
                "kazanan": next((k["no"] for k in lst if k["zorunlu"]), lst[0]["no"])} for e, lst in yin.items()}
    if dvler is not None:
        sema["ek"]["dv_sayisi"] = {"std": sum(1 for d in dvler if d["kaynak"] == "dv"),
                                   "x14": sum(1 for d in dvler if d["kaynak"] == "dv_x14")}
    if temel is not None:
        for k in kolonlar:
            k["kategori_ozel"] = _anahtar_tam(k["etiket"]) not in temel
    for k in kolonlar:
        if k["kategori_ozel"] and not k["zorunlu"]:
            k["kategori_ozel_opsiyonel"] = True
    sema["kolonlar"] = [_temizle_kolon(k) for k in kolonlar]
    sema["_gizli"] = _gizli_topla(kolonlar)
    sema["uyarilar"] = uyarilar


def _sema_tablo(xl, pz, yol, kategori, urun_tipi):
    ayar = _ANA_AYAR[pz]
    uyarilar = []
    sayfa = xl.sayfa_bul(ayar["sayfa"]) if ayar["sayfa"] else None
    if sayfa is None:

        sayfa = next((s for s in xl.sayfalar if s["durum"] == "visible"), xl.sayfalar[0])
        uyarilar.append("veri sayfası '%s' bulunamadı; '%s' kullanıldı" % (ayar["sayfa"], sayfa["ad"]))
    baslik, veri = ayar["baslik"], ayar["veri"]
    kolonlar, satirlar = _baslik_kolonlari(xl, sayfa["part"], baslik, ek_satirlar=range(veri, veri + 4))
    sema = _ortak_cerceve(pz, yol, sayfa["ad"], baslik, None, veri)

    for k in kolonlar:
        st = xl.stil(k["_stil"])
        yazi, dolgu = st["yazi"], st["dolgu"]
        if pz in ("trendyol", "pazarama"):
            if _kirmizi(yazi):
                k["zorunlu"], k["isaret"] = True, "kirmizi_yazi"
        elif pz == "idefix":
            if _kirmizi(yazi):
                k["zorunlu"], k["isaret"] = True, "kirmizi_yazi"
            elif _yesil(dolgu):
                k["kategori_ozel"] = True
                k["kategori_ozel_opsiyonel"] = True
                k["isaret"] = "yesil_dolgu"
        elif pz == "n11":
            if _mor(dolgu):
                k["zorunlu"], k["isaret"] = True, "mor_dolgu"
        elif pz == "ptt":
            if st["dolgu_tip"] == "solid" and _kirmizi(dolgu):
                k["zorunlu"], k["isaret"] = True, "kirmizi_dolgu"
            elif _yesil(dolgu):
                k["isaret"] = "yesil_dolgu"

    dvler = xl.dv_oku(sayfa["part"])
    dv_harita = _dv_kolon_eslestir(dvler, kolonlar, veri)
    _listeleri_coz(xl, kolonlar, dv_harita, sayfa["ad"], uyarilar)
    for k in kolonlar:
        dv = dv_harita.get(k["no"])
        if dv:
            k["veri_tipi"] = dv["tur"]
            if dv.get("istem") and not k["aciklama"]:
                k["aciklama"] = dv["istem"]


    if pz in _YAN_LISTE:
        _yan_liste_ekle(xl, pz, kolonlar, uyarilar)


    ek_sayfa = {"n11": "Ürün Özellik Bilgileri", "trendyol": "Urun_Ozellik_Bilgileri",
                "pazarama": "Ürün Özellik Bilgileri", "idefix": "Urun_Ozellik_Bilgileri"}.get(pz)
    if ek_sayfa and xl.sayfa_bul(ek_sayfa) is not None:
        try:
            oneri = _oneri_listeleri(xl, ek_sayfa)
        except (ET.ParseError, KeyError, ValueError) as e:
            oneri = None
            uyarilar.append("%s okunamadı: %s" % (ek_sayfa, type(e).__name__))
        if oneri:
            for k in kolonlar:
                vals = oneri.get(_fold(k["etiket"]))
                if not vals:
                    continue
                if pz == "n11":
                    if len(vals) <= BUYUK_LISTE:
                        k["oneri_listesi"] = vals
                    else:
                        k["oneri_boyut"] = len(vals)
                elif k["liste"] is None and k["liste_kaynak"] is None and not k.get("_hedef"):
                    if len(vals) <= BUYUK_LISTE:
                        k["liste"], k["liste_boyut"], k["liste_kaynak"] = vals, len(vals), "sayfa:%s" % ek_sayfa
                    else:
                        k["liste_boyut"], k["liste_kaynak"] = len(vals), "sayfa:%s" % ek_sayfa


    od = _onceden_dolu(satirlar, veri, kolonlar)
    kat_kol = next((k for k in kolonlar if _fold(k["etiket"]) in ("kategori", "kategori id")), None)
    kat_id = None
    if kat_kol is not None:
        if kat_kol["no"] in od:
            kat_id = _m(od[kat_kol["no"]])
        elif pz == "idefix" and kat_kol.get("liste") and len(kat_kol["liste"]) == 1:

            kat_id = kat_kol["liste"][0]
            od[kat_kol["no"]] = int(kat_id) if re.fullmatch(r"[1-9]\d{0,17}", kat_id) else kat_id
    dolu_satirlar = [r for r in sorted(satirlar) if r >= veri and any(_m(v[0]) != "" for v in satirlar[r].values())]
    if pz in ("trendyol", "n11", "pazarama", "idefix"):

        sema["onceden_dolu"] = od
        if kat_id is None:
            uyarilar.append("kategori kimliği bulunamadı (%s kolonu boş)" % (kat_kol["etiket"] if kat_kol else "Kategori"))
        sema["kategori_id"] = kat_id or sema["kategori_id"]
        sema["ornek_satirlari"] = [r for r in dolu_satirlar if r != veri]
    else:
        sema["ornek_satirlari"] = dolu_satirlar


    yardim = {"trendyol": "Yardım", "n11": "Kılavuz", "pazarama": "Yardım", "ptt": "Kılavuz", "idefix": None}.get(pz)
    if yardim:
        try:
            _sozluk_isle(sema, kolonlar, _sozluk_oku(xl, yardim))
        except (ET.ParseError, KeyError) as e:
            uyarilar.append("%s sözlüğü okunamadı: %s" % (yardim, type(e).__name__))

    if pz == "ptt":
        digerleri = {}
        for ad in ("Güvenlik Görselleri&Belgeleri", "Güvenlik Firmaları", "Varyant", "Parçalar"):
            sh = xl.sayfa_bul(ad)
            if sh is None:
                continue
            ornek = [r for r, d in xl.satir_oku(sh["part"], 2, 40) if any(_m(v[0]) != "" for v in d.values())]
            digerleri[sh["ad"]] = ornek
        sema["ek"]["ornek_sayfalar"] = digerleri
        sema["ek"]["sayfalar"] = xl.sayfa_ad_listesi()
        kid = next((k for k in kolonlar if _fold(k["etiket"]) == "kategori id"), None)
        if kid is not None:
            sema["ek"]["kategori_agaci_boyut"] = kid.get("liste_boyut", 0)
            sema["kategori_id"] = None
    if pz == "idefix":
        sema["ek"]["marka_sayfasi"] = "Markalar"
        sema["ek"]["mensei_sayfasi"] = "Menşei"
        sema["ek"]["on_kimlik"] = _dosya_kimlik(pz, yol)["ek"].get("on_kimlik")
        sema["ek"]["zaman"] = _dosya_kimlik(pz, yol)["ek"].get("zaman")
    if pz == "pazarama":
        sema["ek"]["tarih"] = _dosya_kimlik(pz, yol)["ek"].get("tarih")

    _soru_uret(kolonlar)
    _sonlandir(sema, kolonlar, satirlar, veri, uyarilar, temel=_temel_kumesi(pz) if pz in _TEMEL else None, dvler=dvler)
    return sema


def _sema_hb(xl, pz, yol, kategori, urun_tipi):
    uyarilar = []
    ana = next((s for s in xl.sayfalar if _fold(s["ad"]) not in _HB_YARDIMCI), None)
    if ana is None:
        raise ValueError("Hepsiburada veri sayfası bulunamadı: %s" % yol.name)
    baslik, zr, veri = 3, 2, 4
    kolonlar, satirlar = _baslik_kolonlari(xl, ana["part"], baslik, ek_satirlar=(1, zr, veri))
    sema = _ortak_cerceve(pz, yol, ana["ad"], baslik, zr, veri)
    zsat, usat = satirlar.get(zr, {}), satirlar.get(1, {})
    grup, g = {}, None
    for c in range(1, (max(k["no"] for k in kolonlar) if kolonlar else 0) + 1):
        if c in usat and _m(usat[c][0]) != "":
            g = _m(usat[c][0])
        grup[c] = g
    for k in kolonlar:
        z = zsat.get(k["no"])
        if z and _fold(_m(z[0])) == "zorunlu":
            k["zorunlu"], k["isaret"] = True, "zorunlu_etiketi"
        k["grup"] = grup.get(k["no"])
        gf = _fold(k["grup"] or "")
        if gf.startswith("urun tipi") or gf.startswith("varyant"):
            k["kategori_ozel"] = True
    dvler = xl.dv_oku(ana["part"])
    dv_harita = _dv_kolon_eslestir(dvler, kolonlar, veri)
    _listeleri_coz(xl, kolonlar, dv_harita, ana["ad"], uyarilar)
    for k in kolonlar:
        dv = dv_harita.get(k["no"])
        if dv:
            k["veri_tipi"] = dv["tur"]

    pt = xl.sayfa_bul("product-type-and-category")
    if pt is not None:
        rows = xl.satir_oku(pt["part"], 1, 3)
        if len(rows) >= 2:
            ba = {c: _m(v[0]) for c, v in rows[0][1].items()}
            de = {c: _m(v[0]) for c, v in rows[1][1].items()}
            for c, ad in ba.items():
                if ad == "productTypeId":
                    sema["ek"]["product_type_id"] = de.get(c)
                elif ad == "categoryId":
                    sema["ek"]["category_id"] = de.get(c)
                    sema["kategori_id"] = de.get(c) or None
    am = xl.sayfa_bul("attribute-mappings")
    if am is not None:
        eslesme = {}
        for _r, d in xl.satir_oku(am["part"], 2, 400):
            lab, api = _m(d.get(3, (None,))[0]), _m(d.get(4, (None,))[0])
            if lab and api:
                eslesme.setdefault(_fold(lab), api)
        for k in kolonlar:
            api = eslesme.get(_fold(k["etiket"]))
            if api:
                k["api_anahtari"] = api
    if sema["kategori_id"] is None:
        uyarilar.append("kategori kimliği bulunamadı (product-type-and-category)")
    sema["kategori_adi"] = ana["ad"]
    _sozluk_isle(sema, kolonlar, _sozluk_oku(xl, "Şablon Bilgileri ve Standartlar"))
    sema["ek"]["gizli_sayfalar"] = [s["ad"] for s in xl.sayfalar if s["durum"] != "visible"]
    _soru_uret(kolonlar)
    _sonlandir(sema, kolonlar, satirlar, veri, uyarilar, temel=_temel_kumesi(pz), dvler=dvler)
    return sema


def _kategori_esle(adaylar, istek):

    if istek in adaylar:
        return istek
    f = _fold(istek)
    sl = _slug(istek)
    tam = [a for a in adaylar if _fold(a) == f or _slug(a) == sl]
    if len(tam) == 1:
        return tam[0]
    son = [a for a in adaylar if _fold(a.rsplit("/", 1)[-1]) == f or _slug(a.rsplit("/", 1)[-1]) == sl]
    if len(son) == 1:
        return son[0]
    ic = [a for a in adaylar if f and f in _fold(a)]
    if len(ic) == 1:
        return ic[0]
    aday = tam or son or ic
    raise ValueError("Koçtaş kategorisi %s: %r%s" % ("belirsiz" if aday else "bulunamadı", istek,
                                                    " (adaylar: %s)" % "; ".join(aday[:8]) if aday else ""))


def _sema_koctas(xl, pz, yol, kategori, urun_tipi):
    uyarilar = []
    data = xl.sayfa_bul("Data")
    cols = xl.sayfa_bul("Columns")
    if data is None or cols is None:
        raise ValueError("Koçtaş şablonunda 'Data'/'Columns' sayfaları yok: %s" % yol.name)
    baslik, ust, veri = 2, 1, 3
    kolonlar, satirlar = _baslik_kolonlari(xl, data["part"], baslik, ek_satirlar=(ust,))
    sema = _ortak_cerceve(pz, yol, data["ad"], baslik, None, veri)
    for k in kolonlar:
        tr = satirlar.get(ust, {}).get(k["no"])
        k["etiket_tr"] = _etiket(_m(tr[0])) if tr else None
        k["kod"] = k["etiket"]

    rows = xl.satir_oku(cols["part"], 1, None)
    if not rows:
        raise ValueError("Koçtaş 'Columns' sayfası boş")
    ba = rows[0][1]
    kat_kolonlari = {c: _m(v[0]) for c, v in ba.items() if c >= 5 and _m(v[0]) != ""}
    matris = {}
    kod_bilgi = {}
    for r, d in rows[1:]:
        kod = _m(d.get(1, (None,))[0])
        if not kod:
            continue
        kod_bilgi[kod] = {"etiket": _m(d.get(2, (None,))[0]), "aciklama": _m(d.get(3, (None,))[0]),
                          "ornek": _m(d.get(4, (None,))[0])}
        matris[kod] = {kat_kolonlari[c]: _m(d[c][0]) for c in kat_kolonlari if c in d}
    kategoriler = list(kat_kolonlari.values())
    secili = None
    if kategori:
        secili = _kategori_esle(kategoriler, str(kategori))
    else:
        uyarilar.append("kategori verilmedi: zorunlu = TÜM kategorilerde REQUIRED olan alanlar; kategori seçilince tam matris uygulanır")
    for k in kolonlar:
        durumlar = matris.get(k["kod"], {})
        if secili is not None:
            d = durumlar.get(secili)
        else:
            vals = set(durumlar.values())
            d = "REQUIRED" if vals == {"REQUIRED"} and durumlar else None
        k["durum"] = d
        k["zorunlu"] = d == "REQUIRED"
        k["isaret"] = "columns_matrisi" if d else "yok"
        k["onerilen"] = d == "RECOMMENDED"
        k["uygulanabilir"] = d != "NA" if secili is not None else True
        info = kod_bilgi.get(k["kod"])
        if info and info.get("aciklama"):
            k["aciklama"] = info["aciklama"]
        if k.get("etiket_tr"):
            k["soru"] = "%s (%s) nedir?" % (k["etiket_tr"], k["kod"])
        else:
            k["soru"] = "%s nedir?" % k["kod"]

    dvler = xl.dv_oku(data["part"])
    dv_harita = _dv_kolon_eslestir(dvler, kolonlar, veri)
    _listeleri_coz(xl, kolonlar, dv_harita, data["ad"], uyarilar)
    for k in kolonlar:
        dv = dv_harita.get(k["no"])
        if dv:
            k["veri_tipi"] = dv["tur"]
    sema["ek"]["kategoriler"] = [
        {"ad": kn, "son_ad": kn.rsplit("/", 1)[-1], "slug": _slug(kn),
         "zorunlu": [c for c, dd in matris.items() if dd.get(kn) == "REQUIRED"],
         "onerilen": [c for c, dd in matris.items() if dd.get(kn) == "RECOMMENDED"]}
        for kn in kategoriler]
    sema["ek"]["secili_kategori"] = secili
    r2 = xl.boyut_satir(data["part"])
    sema["ek"]["ornek_satir_sayisi"] = max(0, (r2 or veri - 1) - (veri - 1))
    sema["ornek_satir_araligi"] = [veri, r2] if r2 and r2 >= veri else None
    sema["ornek_satirlari"] = list(range(veri, min(r2, veri + 19) + 1)) if r2 and r2 >= veri else []
    if secili:
        sema["kategori_adi"] = secili
        sema["slug"] = _slug(secili)
        sema["kategori_id"] = secili
        kat_kolonu = next((k for k in kolonlar if k["kod"] == "category"), None)
        if kat_kolonu is not None:

            sema["onceden_dolu"] = {kat_kolonu["no"]: secili}
            if kat_kolonu.get("liste") is not None and secili not in kat_kolonu["liste"]:
                uyarilar.append("seçilen kategori 'category' liste doğrulamasında yok: %s" % secili)
    sema["ust_baslik_satiri"] = ust
    _sonlandir(sema, kolonlar, satirlar, veri, uyarilar, temel=None, dvler=dvler)
    return sema


class _FormulHata(Exception):
    pass


_TOK = re.compile(r"""\s*(?:
    (?P<str>"(?:[^"]|"")*")|
    (?P<ref>(?:'[^']+'|[^\W\d][\w ]*?)!\$?[A-Z]{1,3}\$?\d+)|
    (?P<num>\d+(?:\.\d+)?)|
    (?P<op><>|<=|>=|=|<|>|&)|
    (?P<par>[(),])|
    (?P<id>[A-Za-z_][\w.]*)
)""", re.X | re.U)


def _tokenle(s):
    pos, out = 0, []
    s = s.strip()
    while pos < len(s):
        m = _TOK.match(s, pos)
        if not m or m.end() == pos:
            raise _FormulHata("simge çözülemedi: %r" % s[pos:pos + 20])
        pos = m.end()
        for t in ("str", "ref", "num", "op", "par", "id"):
            if m.group(t) is not None:
                out.append((t, m.group(t)))
                break
    return out


class _Degerlendirici:


    def __init__(self, hucre, listeler):
        self.hucre = hucre
        self.listeler = listeler

    def calistir(self, formul):
        self.t = _tokenle(formul)
        self.i = 0
        v = self._ifade()
        if self.i != len(self.t):
            raise _FormulHata("beklenmeyen simge")
        return v

    def _bak(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def _al(self):
        x = self._bak()
        self.i += 1
        return x

    def _ifade(self):
        sol = self._birlestir()
        tip, v = self._bak()
        if tip == "op" and v in ("=", "<>", "<", ">", "<=", ">="):
            self._al()
            sag = self._birlestir()
            return self._karsilastir(sol, v, sag)
        return sol

    def _birlestir(self):
        sol = self._atom()
        while self._bak() == ("op", "&"):
            self._al()
            sag = self._atom()
            sol = _str(sol) + _str(sag)
        return sol

    @staticmethod
    def _karsilastir(a, op, b):
        if isinstance(a, str) or isinstance(b, str) or a is None or b is None:
            a, b = _str(a).lower(), _str(b).lower()
        if op == "=":
            return a == b
        if op == "<>":
            return a != b
        try:
            if op == "<":
                return a < b
            if op == ">":
                return a > b
            if op == "<=":
                return a <= b
            return a >= b
        except TypeError:
            return False

    def _atom(self):
        tip, v = self._al()
        if tip == "str":
            return v[1:-1].replace('""', '"')
        if tip == "num":
            return float(v) if "." in v else int(v)
        if tip == "ref":
            m = re.search(r"\$?([A-Z]{1,3})\$?\d+$", v)
            return self.hucre.get(m.group(1), "")
        if tip == "par" and v == "(":
            x = self._ifade()
            if self._al() != ("par", ")"):
                raise _FormulHata("kapatma parantezi yok")
            return x
        if tip == "id":
            ad = v
            if self._bak() == ("par", "("):
                self._al()
                args = []
                if self._bak() == ("par", ")"):
                    self._al()
                else:
                    while True:
                        args.append(self._arg(ad, len(args)))
                        sep = self._al()
                        if sep == ("par", ")"):
                            break
                        if sep != ("par", ","):
                            raise _FormulHata("ayraç bekleniyordu")
                return self._fonk(ad.upper(), args)
            if ad.upper() == "TRUE":
                return True
            if ad.upper() == "FALSE":
                return False
            if ad in self.listeler:
                return self.listeler[ad]
            return ad
        raise _FormulHata("beklenmeyen simge: %r" % (v,))

    def _arg(self, fonk, n):
        return self._ifade()

    def _fonk(self, f, a):
        if f == "AND":
            return all(_dogru(x) for x in a)
        if f == "OR":
            return any(_dogru(x) for x in a)
        if f == "NOT":
            return not _dogru(a[0])
        if f == "IF":
            return a[1] if _dogru(a[0]) else (a[2] if len(a) > 2 else False)
        if f == "LEN":
            return len(_str(a[0]))
        if f == "COUNTIF":
            lst, aranan = a[0], _str(a[1]).lower()
            if not isinstance(lst, list):
                lst = [lst]
            return sum(1 for x in lst if _str(x).lower() == aranan) if aranan != "" else 0
        if f == "ISNUMBER":
            return isinstance(a[0], (int, float)) and not isinstance(a[0], bool)
        if f == "TRUE":
            return True
        if f == "FALSE":
            return False
        raise _FormulHata("desteklenmeyen işlev: %s" % f)


def _str(x):
    if x is None:
        return ""
    if isinstance(x, bool):
        return "TRUE" if x else "FALSE"
    if isinstance(x, float) and x == int(x):
        return str(int(x))
    return str(x)


def _dogru(x):
    if isinstance(x, list):
        return bool(x)
    if isinstance(x, str):
        return x != ""
    return bool(x)


def _amz_sani(anahtar: str) -> str:
    return re.sub(r"[\[\]=#]", "", anahtar)


def _amazon_durum_matrisi(xl, sayfa_part, kolonlar_api, urun_tipleri, uyarilar):

    adlar = {a: html.unescape(t) for a, t in xl.adlar.items()}

    ptl = {}
    for n, t in adlar.items():
        m = re.match(r"^PTList(\d+)$", n)
        if m:
            ptl[int(m.group(1))] = re.findall(r'\$B\d+="([A-Za-z0-9_]+)"', t)

    cz = _ListeCozucu(xl)
    istek, hedefler = {}, {}
    for n, t in adlar.items():
        if re.match(r"^CONDITION_LIST_\d+$", n):
            h = cz.istek_ekle(istek, t, "Conditions List")
            if h:
                hedefler[n] = h
    cz.yukle(istek)
    listeler = {}
    for n, h in hedefler.items():
        v, _ = cz.degerler(h)
        listeler[n] = v or []

    idx = {}
    for n, t in adlar.items():
        m = re.match(r"^(req_tog|req|form_rg|only_enf|for_min|for_maxf)PTList(\d+)(.+)$", n)
        if m:
            idx.setdefault(m.group(3), {}).setdefault(m.group(1), {})[int(m.group(2))] = t

    tail = xl.kuyruk(sayfa_part)
    uygulanir = {}
    for m in re.finditer(r"<conditionalFormatting\b[^>]*sqref=\"([A-Z]+)7:[^\"]*\"[^>]*>(.*?)</conditionalFormatting>", tail, re.S):
        for f in re.findall(r"<formula>(ApplicablePTList\d+)</formula>", m.group(2)):
            uygulanir[m.group(1)] = f
    out = {}
    ev_onbellek = {}

    def degerlendir(formul, pt):
        anah = (formul, pt)
        if anah not in ev_onbellek:
            try:
                ev_onbellek[anah] = bool(_Degerlendirici({"B": pt}, listeler).calistir(formul))
            except (_FormulHata, IndexError, TypeError, ValueError):
                ev_onbellek[anah] = None
        return ev_onbellek[anah]

    cozulemeyen = 0
    for harf, api in kolonlar_api.items():
        s = _amz_sani(api)
        I = idx.get(s, {})
        satir = {}
        for pt in urun_tipleri:
            ks = [k for k, lst in ptl.items() if pt in lst]
            na = False
            af = adlar.get(uygulanir.get(harf, ""))
            if af:
                v = degerlendir(af, pt)
                if v is None:
                    cozulemeyen += 1
                na = bool(v)
            fr = any(degerlendir(I["form_rg"][k], pt) for k in ks if k in I.get("form_rg", {}))
            oe = any(degerlendir(I["only_enf"][k], pt) for k in ks if k in I.get("only_enf", {}))
            rq = any(k in I.get("req", {}) for k in ks)
            tog = any(k in I.get("req_tog", {}) for k in ks)
            fm = any(k in I.get("for_min", {}) for k in ks)
            if na:
                satir[pt] = "NA"
            elif rq and not fr and not oe:
                satir[pt] = "Z"
            elif rq or tog or fm:
                satir[pt] = "K"
            else:
                satir[pt] = "O"
        out[api] = satir
    if cozulemeyen:
        uyarilar.append("Amazon: %d koşul formülü çözülemedi (ilgili kolonlar 'uygulanabilir' sayıldı)" % cozulemeyen)
    return out


def _sema_amazon(xl, pz, yol, kategori, urun_tipi):
    uyarilar = []
    sablon = xl.sayfa_bul("Şablon")
    if sablon is None:
        raise ValueError("Amazon şablonunda 'Şablon' sayfası yok: %s" % yol.name)
    grup_s, etiket_s, api_s, ornek_s = 3, 4, 5, 6
    rows = {r: d for r, d in xl.satir_oku(sablon["part"], 1, 6, bos_dahil=False)}
    api_satir = rows.get(api_s, {})
    kolonlar = []
    grup, g = {}, None
    maxc = max(api_satir) if api_satir else 0
    for c in range(1, maxc + 1):
        if c in rows.get(grup_s, {}) and _m(rows[grup_s][c][0]) != "":
            g = _m(rows[grup_s][c][0])
        grup[c] = g
    for c in sorted(api_satir):
        api = _m(api_satir[c][0])
        if not api:
            continue
        k = _kolon_bos(c, api)
        k["api_anahtari"] = api
        tr = rows.get(etiket_s, {}).get(c)
        k["etiket_tr"] = _etiket(_m(tr[0])) if tr else None
        k["grup"] = grup.get(c)
        k["soru"] = "%s nedir?" % (k["etiket_tr"] or api)
        kolonlar.append(k)

    dvler = xl.dv_oku(sablon["part"])
    veri = 7
    dv_harita = _dv_kolon_eslestir(dvler, kolonlar, veri)
    pt_listesi = []
    kb = next((k for k in kolonlar if k["api_anahtari"].startswith("product_type")), None)
    gd = xl.sayfa_bul("Geçerli Değerler")
    gecerli = {}
    if gd is not None:
        for _r, d in xl.satir_oku(gd["part"], 1, 400):
            lab = _m(d.get(2, (None,))[0])
            if not lab:
                continue
            m = re.match(r"^(.*?)\s*-\s*\[\s*(.*?)\s*\]\s*$", lab)
            ad, pt = (m.group(1).strip(), m.group(2).strip()) if m else (lab, "")
            vals = [_m(v[0]) for c, v in sorted(d.items()) if c >= 3 and _m(v[0]) != ""]
            gecerli.setdefault(ad, {})[pt] = vals
    if kb is not None:
        for adi, pts in gecerli.items():
            if _fold(adi) == "urun turu":
                pt_listesi = pts.get("") or next(iter(pts.values()), [])
    if not pt_listesi:
        ap = xl.sayfa_bul("AttributePTDMAP")
        if ap is not None:
            r1 = xl.satir_oku(ap["part"], 1, 1)
            if r1:
                pt_listesi = [_m(v[0]) for c, v in sorted(r1[0][1].items()) if c >= 2 and _m(v[0]) != ""]
    if urun_tipi is not None:
        pt_sec = next((p for p in pt_listesi if p.upper() == str(urun_tipi).upper()), None)
        if pt_sec is None:
            raise ValueError("Amazon ürün tipi %r bu şablonda yok (%s). Mevcut: %s" % (urun_tipi, yol.name, ", ".join(pt_listesi)))
        urun_tipi = pt_sec

    api_harf = {_harf(k["no"]): k["api_anahtari"] for k in kolonlar}
    try:
        matris = _amazon_durum_matrisi(xl, sablon["part"], api_harf, pt_listesi, uyarilar)
    except (ET.ParseError, KeyError) as e:
        matris = {}
        uyarilar.append("Amazon zorunlu matrisi çıkarılamadı: %s" % type(e).__name__)

    vt = xl.sayfa_bul("Veri Tanımları")
    tanim = {}
    if vt is not None:
        for _r, d in xl.satir_oku(vt["part"], 1, 500):
            ad = _m(d.get(2, (None,))[0])
            if ad:
                tanim[ad] = {"etiket": _m(d.get(3, (None,))[0]), "kabul": _m(d.get(4, (None,))[0]),
                             "ornek": _m(d.get(5, (None,))[0]), "zorunlu": _m(d.get(6, (None,))[0])}
    sema = _ortak_cerceve(pz, yol, sablon["ad"], api_s, None, veri)
    sema["etiket_satiri"] = etiket_s
    sema["grup_satiri"] = grup_s
    sema["api_satiri"] = api_s
    sema["ornek_satirlari"] = [ornek_s]
    nm = {a: html.unescape(t) for a, t in xl.adlar.items()}
    cz = _ListeCozucu(xl)
    istek, bekleyen = {}, {}
    for k in kolonlar:
        api = k["api_anahtari"]
        durum = matris.get(api, {})
        if urun_tipi:
            d = durum.get(urun_tipi)
        else:
            d = "Z" if durum and all(durum.get(pt) == "Z" for pt in pt_listesi) else None
        k["durum"] = d
        k["zorunlu"] = d == "Z"
        k["kosullu_zorunlu"] = d == "K"
        k["isaret"] = "kosullu_bicimlendirme" if d else "yok"
        k["uygulanabilir"] = d != "NA" if urun_tipi else True
        k["durumlar"] = durum
        dt = None
        for ad, t in tanim.items():
            if ad == api or ad.startswith(api.split("[")[0] + "[") and _amz_sani(ad) == _amz_sani(api):
                dt = t
        if dt is None:
            dt = tanim.get(api)
        if dt and dt.get("kabul"):
            k["aciklama"] = dt["kabul"]

        dv = dv_harita.get(k["no"])
        if dv is not None:
            k["veri_tipi"] = dv["tur"]
        if dv and dv["tur"] == "list" and dv["f1"]:
            f = dv["f1"]
            il = _satir_ici_liste(f)
            if il is not None:
                k["liste"], k["liste_boyut"], k["liste_kaynak"] = il, len(il), "dv"
            elif urun_tipi:
                mm = re.search(r"&\s*\"([^\"]+)\"\s*\)\s*$", f)
                pt_ad = ("_" if urun_tipi[:1].isdigit() else "") + urun_tipi.replace("-", "_").replace(" ", "")
                ad = (pt_ad + mm.group(1)) if mm else None
                if ad and ad in nm:
                    h = cz.istek_ekle(istek, ad, "Dropdown Lists")
                    if h:
                        bekleyen[k["no"]] = (k, h)
                elif mm is None and f in nm:
                    h = cz.istek_ekle(istek, f, "Dropdown Lists")
                    if h:
                        bekleyen[k["no"]] = (k, h)
            else:
                k["liste_kaynak"] = "formul"
    cz.yukle(istek)
    for k, h in bekleyen.values():
        liste, toplam = cz.degerler(h)
        k["liste_boyut"], k["liste_kaynak"], k["_hedef"] = toplam, "dv", h
        if liste is not None and toplam <= BUYUK_LISTE:
            k["liste"] = _tekil(liste)
            k["liste_boyut"] = len(k["liste"])

    if kb is not None:
        kb["liste"], kb["liste_boyut"], kb["liste_kaynak"] = list(pt_listesi), len(pt_listesi), "referans"
    sema["ek"]["urun_tipleri"] = pt_listesi
    sema["ek"]["urun_tipi"] = urun_tipi
    sema["ek"]["gecerli_degerler"] = gecerli
    sema["ek"]["durum_matrisi"] = matris
    sema["ek"]["veri_tanimlari"] = tanim
    sema["ek"]["etiket_satiri"] = etiket_s
    if urun_tipi:
        sema["kategori_adi"] = urun_tipi
        sema["slug"] = urun_tipi.lower()
        sema["kategori_id"] = urun_tipi
    else:
        uyarilar.append("urun_tipi verilmedi: zorunlu = dosyadaki TÜM ürün tiplerinde zorunlu olan alanlar")
    _yinelenenleri_isaretle(kolonlar)
    sema["kolonlar"] = [_temizle_kolon(k) for k in kolonlar]
    sema["_gizli"] = _gizli_topla(kolonlar)
    sema["uyarilar"] = uyarilar
    return sema


_SEMA_YAPICI = {
    "trendyol": _sema_tablo, "n11": _sema_tablo, "pazarama": _sema_tablo, "idefix": _sema_tablo, "ptt": _sema_tablo,
    "hepsiburada": _sema_hb, "koctas": _sema_koctas, "amazon": _sema_amazon,
}


def liste_getir(sema, kolon_no, urun_tipi=None, ayrintili=False):

    kolon = next((k for k in sema["kolonlar"] if k["no"] == kolon_no), None)
    if kolon is None:
        raise KeyError("kolon yok: %r" % (kolon_no,))
    if kolon.get("liste") is not None and not ayrintili:
        return list(kolon["liste"])
    gizli = (sema.get("_gizli") or {}).get(kolon_no) or (sema.get("_gizli") or {}).get(str(kolon_no))
    if not gizli:
        return list(kolon["liste"]) if kolon.get("liste") is not None else []
    pz = sema["pazaryeri"]
    with _Xlsx(sema["dosya"]) as xl:
        if gizli.get("yan"):
            part, dbas, ebas = gizli["yan"]
            satir1 = xl.satir_oku(part, 1, 1)
            bas = {_fold(_m(v[0])): c for c, v in (satir1[0][1].items() if satir1 else [])}
            dc = bas.get(_fold(dbas), 1) if dbas else 1
            if pz == "ptt" and _fold(kolon["etiket"]) == "kategori id":
                out = []
                for _r, v in xl.tum_sutun_degerleri(part, 1, 2):
                    mm = re.search(r":\s*(\d+)\s*$", _m(v))
                    if mm:
                        out.append({"deger": mm.group(1), "etiket": _m(v)})
                return out if ayrintili else [o["deger"] for o in out]
            ec = bas.get(_fold(ebas)) if ebas else None
            dv = xl.tum_sutun_degerleri(part, dc, 2)
            if ayrintili and ec:
                ev = dict(xl.tum_sutun_degerleri(part, ec, 2))
                return [{"deger": _m(v), "etiket": _m(ev.get(r))} for r, v in dv]
            if ayrintili:
                return [{"deger": _m(v), "etiket": None} for _r, v in dv]
            return [_m(v) for _r, v in dv]
        if gizli.get("hedef"):
            part, c1, r1, c2, r2 = gizli["hedef"]
            out = []
            for c in range(c1, c2 + 1):
                out.extend(_m(v) for _r, v in xl.tum_sutun_degerleri(part, c, r1, r2))
            out = _tekil(out)
            return [{"deger": x, "etiket": None} for x in out] if ayrintili else out
    return list(kolon["liste"]) if kolon.get("liste") is not None else []


def _kayit_ozeti(sema, yol):
    st = Path(yol).stat()
    zor = [k["etiket"] for k in sema["kolonlar"] if k["zorunlu"]]
    return {
        "pazaryeri": sema["pazaryeri"],
        "dosya": Path(yol).resolve().relative_to(SABLON_KOK.resolve()).as_posix(),
        "slug": sema["slug"], "kategori_adi": sema["kategori_adi"], "kategori_id": sema["kategori_id"],
        "sayfa": sema["sayfa"], "baslik_satiri": sema["baslik_satiri"], "veri_satiri": sema["veri_satiri"],
        "zorunlu": zor, "zorunlu_sayisi": len(zor), "kolon_sayisi": len(sema["kolonlar"]),
        "liste_kolon_sayisi": sum(1 for k in sema["kolonlar"] if k.get("liste") is not None or k.get("liste_boyut")),
        "boyut": st.st_size, "mtime": st.st_mtime,
    }


def indeks_uret(cikti=None, pazaryerleri=None, ilerleme=None) -> dict:

    cikti = Path(cikti) if cikti else INDEKS_YOLU
    sablonlar, anomaliler, sure = [], [], {}
    pzs = [_pz(p) for p in (pazaryerleri or PAZARYERI_KLASOR)]
    for pz in pzs:
        t0 = time.time()
        dosyalar = sablon_listesi(pz)
        for yol in dosyalar:
            if ilerleme:
                ilerleme("%s: %s" % (pz, yol.name))
            try:
                sema = sablon_oku(pz, str(yol))
                kayit = _kayit_ozeti(sema, yol)
                kayit["okuma_sn"] = sema.get("okuma_sn")
                kayit["yinelenen_etiketler"] = sorted({k["etiket"] for k in sema["kolonlar"] if k.get("yinelenen")})
                kayit["cozulemeyen_liste"] = [k["etiket"] for k in sema["kolonlar"] if k.get("liste_kaynak") == "formul"]
                kayit["uyarilar"] = sema.get("uyarilar") or []
                if pz == "koctas":
                    kayit["kategori_sayisi"] = len(sema["ek"].get("kategoriler", []))
                if pz == "amazon":
                    kayit["urun_tipleri"] = sema["ek"].get("urun_tipleri", [])
                sablonlar.append(kayit)
                _anomali_tara(pz, kayit, anomaliler)
            except Exception as e:
                anomaliler.append({"pazaryeri": pz, "dosya": yol.name, "tur": "okuma_hatasi",
                                   "ayrinti": "%s: %s" % (type(e).__name__, str(e)[:200])})
        sure[pz] = {"dosya": len(dosyalar), "sn": round(time.time() - t0, 2)}
    grup = {}
    for k in sablonlar:
        if k.get("kategori_id"):
            grup.setdefault((k["pazaryeri"], str(k["kategori_id"])), []).append(k["dosya"])
    for (pz, kid), dl in grup.items():
        if len(dl) > 1:
            anomaliler.append({"pazaryeri": pz, "dosya": dl[0], "tur": "ayni_kategori_kimligi",
                               "ayrinti": "%s -> %s" % (kid, "; ".join(dl))})
    sonuc = {"uretim": time.strftime("%Y-%m-%d %H:%M:%S"), "kok": str(SABLON_KOK), "sablonlar": sablonlar,
             "anomaliler": anomaliler, "sureler": sure}
    cikti.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="_indeks_", suffix=".json", dir=str(cikti.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(sonuc, f, ensure_ascii=False, indent=1)
        os.replace(tmp, cikti)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return sonuc


def _anomali_tara(pz, kayit, out):
    ad = kayit["dosya"]
    if kayit["zorunlu_sayisi"] == 0 and pz not in ("koctas", "amazon"):
        out.append({"pazaryeri": pz, "dosya": ad, "tur": "zorunlu_0", "ayrinti": "zorunlu kolon bulunamadı"})
    if not kayit.get("kategori_id") and pz not in ("ptt", "amazon", "koctas"):
        out.append({"pazaryeri": pz, "dosya": ad, "tur": "kategori_kimligi_yok", "ayrinti": "kategori kimliği çıkarılamadı"})
    if kayit.get("yinelenen_etiketler"):
        out.append({"pazaryeri": pz, "dosya": ad, "tur": "baslik_yinelenmesi", "ayrinti": ", ".join(kayit["yinelenen_etiketler"])})
    if kayit.get("cozulemeyen_liste") and pz != "amazon":
        out.append({"pazaryeri": pz, "dosya": ad, "tur": "dv_cozulemedi", "ayrinti": ", ".join(kayit["cozulemeyen_liste"])})
    for u in kayit.get("uyarilar", []):
        if u.startswith(("kategori verilmedi", "urun_tipi verilmedi")):
            continue
        out.append({"pazaryeri": pz, "dosya": ad, "tur": "uyari", "ayrinti": u})


def indeks_oku(yol=None):

    p = Path(yol) if yol else INDEKS_YOLU
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def indeks_durumu(yol=None) -> dict:

    idx = indeks_oku(yol)
    if not idx:
        return {"var": False, "bayat": True, "eksik": [], "fazla": [], "degisen": [], "uretim": None}
    kayitli = {k["dosya"]: k for k in idx.get("sablonlar", [])}
    eksik, degisen, gorulen = [], [], set()
    for pz in PAZARYERI_KLASOR:
        try:
            dosyalar = sablon_listesi(pz)
        except Exception:
            continue
        for yol_ in dosyalar:
            rel = yol_.resolve().relative_to(SABLON_KOK.resolve()).as_posix()
            gorulen.add(rel)
            k = kayitli.get(rel)
            if k is None:
                eksik.append(rel)
            else:
                try:
                    st = yol_.stat()
                    if st.st_size != k.get("boyut") or abs(st.st_mtime - float(k.get("mtime") or 0)) > 2:
                        degisen.append(rel)
                except OSError:
                    degisen.append(rel)
    fazla = sorted(set(kayitli) - gorulen)
    return {"var": True, "bayat": bool(eksik or fazla or degisen), "eksik": eksik[:20], "fazla": fazla[:20],
            "degisen": degisen[:20], "uretim": idx.get("uretim")}
