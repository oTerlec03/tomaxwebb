from __future__ import annotations

import re
from typing import Any

import pandas as pd
from rapidfuzz import fuzz, process
try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz


CSBM_MOCK = pd.DataFrame([
    ("Örnek İl", "Örnek İlçe", "Örnek", "Örnek", "Sokak", "00000"),
], columns=["il", "ilce", "mahalle", "sokak", "tip", "pk"])


PK_HAVUZ_PATH = __import__("pathlib").Path(__file__).resolve().parent.parent / "data" / "pk_havuzu.json"


def pk_havuzu_oku() -> dict:

    try:
        import json
        return json.loads(PK_HAVUZ_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"mah": {}, "ilce": {}}


def pk_havuzu_yaz(havuz: dict) -> None:
    import json
    try:
        PK_HAVUZ_PATH.write_text(json.dumps(havuz, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
    except Exception as e:
        print(f"[adres] pk havuzu yazılamadı: {e}")


def pk_generic_mi(pk: str) -> bool:

    return bool(pk) and len(str(pk)) == 5 and str(pk).endswith("000")


_DIA = str.maketrans("çğöşüÇĞÖŞÜ", "cgosuCGOSU")


def tr_kucult(s: str) -> str:

    return s.replace("I", "ı").replace("İ", "i").lower()


def tr_norm(s: str) -> str:

    s = tr_kucult(str(s or "")).translate(_DIA).replace("ı", "i")
    return re.sub(r"\s+", " ", s).strip(" .,;-/")


def tr_title(s: str) -> str:

    def kelime(w: str) -> str:
        if not w or w[0].isdigit():
            return w
        ilk = w[0]
        if ilk == "i":
            ilk = "İ"
        elif ilk == "ı":
            ilk = "I"
        else:
            ilk = ilk.upper()
        return ilk + tr_kucult(w[1:])
    return " ".join(kelime(w) for w in str(s or "").split())


IL_PLAKA = {tr_norm(x): f"{n:02d}000" for n, x in enumerate([
    "Adana", "Adıyaman", "Afyonkarahisar", "Ağrı", "Amasya", "Ankara", "Antalya",
    "Artvin", "Aydın", "Balıkesir", "Bilecik", "Bingöl", "Bitlis", "Bolu", "Burdur",
    "Bursa", "Çanakkale", "Çankırı", "Çorum", "Denizli", "Diyarbakır", "Edirne",
    "Elazığ", "Erzincan", "Erzurum", "Eskişehir", "Gaziantep", "Giresun",
    "Gümüşhane", "Hakkâri", "Hatay", "Isparta", "Mersin", "İstanbul", "İzmir",
    "Kars", "Kastamonu", "Kayseri", "Kırklareli", "Kırşehir", "Kocaeli", "Konya",
    "Kütahya", "Malatya", "Manisa", "Kahramanmaraş", "Mardin", "Muğla", "Muş",
    "Nevşehir", "Niğde", "Ordu", "Rize", "Sakarya", "Samsun", "Siirt", "Sinop",
    "Sivas", "Tekirdağ", "Tokat", "Trabzon", "Tunceli", "Şanlıurfa", "Uşak",
    "Van", "Yozgat", "Zonguldak", "Aksaray", "Bayburt", "Karaman", "Kırıkkale",
    "Batman", "Şırnak", "Bartın", "Ardahan", "Iğdır", "Yalova", "Karabük",
    "Kilis", "Osmaniye", "Düzce"], start=1)}


_BIRLER = ["", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
_ONLAR = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"]
SAYI_SOZLUK: dict[str, int] = {}
_HAM_SAYILAR: set[str] = set()
for _o, _oad in enumerate(_ONLAR):
    for _b, _bad in enumerate(_BIRLER):
        if _o or _b:
            _raw = (_oad + " " + _bad).strip()
            SAYI_SOZLUK[tr_norm(_raw)] = _o * 10 + _b
            _HAM_SAYILAR.add(_raw)

_SOZ_SAYI_RE = re.compile(
    r"\b(" + "|".join(re.escape(v) for v in
                      sorted(set(SAYI_SOZLUK) | _HAM_SAYILAR, key=len, reverse=True)) + r")\b")


def sayilari_coz(metin: str) -> str:

    m2 = tr_kucult(metin)
    return _SOZ_SAYI_RE.sub(
        lambda m: str(SAYI_SOZLUK.get(tr_norm(m.group(1)), m.group(1))), m2)


_RE_SLASH = re.compile(r"\b(\d{1,4})\s*/\s*(\d{1,4})\b")


_RE_IC_ACIK = re.compile(r"(?:daire|iç kapı|ic kapı|apartman)\s*[:.]?\s*(\d{1,4})\b", re.I)
_RE_IC_KISA = re.compile(r"\bd\s*[:.]?\s*(\d{1,4})\b(?!\s*(?:blok|blv))", re.I)
_RE_APT = re.compile(r"\bapt\.?(?:artment)?\s*[:.]?\s*(\d{1,4})\b", re.I)
_RE_NO = re.compile(r"\b(?:no|numara|n)\s*[:.]?\s*(\d{1,4})\b", re.I)
_RE_KAT = re.compile(r"\bkat\s*[:.]?\s*([\wçğıöşüÇĞİÖŞÜ\d]{1,4})", re.I)
_RE_BLOK = re.compile(r"\blok\s*[:.]?\s*([\wçğıöşüÇĞİÖŞÜ\d]{1,4})|([a-zçğıöşü0-9]{1,4})\s*blok\b", re.I)
_RE_CIPLAK_SAYI = re.compile(r"\b(\d{1,4})\b")


def no_daire_cikar(metin: str) -> dict:

    m = sayilari_coz(metin)
    no = ic = None
    ek: list[str] = []

    sl = _RE_SLASH.search(m)
    if sl:
        no, ic = sl.group(1), sl.group(2)
    if ic is None:
        mi = _RE_IC_ACIK.search(m)
        if mi:
            ic = mi.group(1)
    if ic is None:
        mkisa = _RE_IC_KISA.search(m)
        if mkisa:
            ic = mkisa.group(1)
    if no is None:
        mn = _RE_NO.search(m)
        if mn:
            no = mn.group(1)
    mk = _RE_KAT.search(m)
    if mk:
        ek.append("Kat " + mk.group(1))
    mb = _RE_BLOK.search(m)
    if mb:
        blok_deger = mb.group(1) or mb.group(2)
        if blok_deger:
            ek.append(tr_title(blok_deger) + " Blok")
    if no is None and ic is None and not ek:
        for aday in _RE_CIPLAK_SAYI.finditer(m):
            no = aday.group(1)
    return {"no": no, "ic_kapi": ic, "ek": ek}


_TIP_KELIMELERI = r"(?:sokak|sokağı|sok|sk|st|caddesi|cadde|cad|cd|blv|bulvar|bulvarı|meydan|meydanı)"
_TIP_RE = re.compile(r"\b" + _TIP_KELIMELERI + r"\b\.?", re.I)


_TIP_ETIKET = {"sokak": "Sok.", "sokağı": "Sok.", "sok": "Sok.", "sk": "Sok.", "st": "Sok.",
               "caddesi": "Cad.", "cadde": "Cad.", "cad": "Cad.", "cd": "Cad.",
               "blv": "Blv.", "bulvar": "Blv.", "bulvarı": "Blv.",
               "meydan": "Mey.", "meydanı": "Mey."}


def sokak_segmenti(metin: str) -> tuple[str, str | None]:

    m = _TIP_RE.search(metin)
    if not m:
        return "", None
    onceki = metin[:m.start()].strip(" ,;-")
    parcalar = re.split(r"[\s,]+", onceki)

    ad = []
    for p in reversed(parcalar):
        if re.fullmatch(_TIP_KELIMELERI + r"|mah(?:allesi|alle|le|\.|)?|mh|no|numara|daire|kat|blok|\d+[./]\d*", p, re.I):
            break
        ad.insert(0, p)
        if len(ad) >= 4:
            break
    return " ".join(ad), _TIP_ETIKET.get(tr_norm(m.group(0)).replace(".", ""), "Sok.")


def mahalle_segmenti(metin: str) -> str:

    m = re.search(r"\b([\wçğıöşüÇĞİÖŞÜ .]{2,40}?)\s*mah(?:allesi|alle|le|\.|h)?\b\.?", metin, re.I)
    if not m:
        m2 = re.search(r"\b([\wçğıöşüÇĞİÖŞÜ .]{2,40}?)\s*mh\b\.?", metin, re.I)
        if not m2:
            return ""
        m = m2
    ad = re.split(r"[\s,]+", m.group(1).strip())
    temiz = []
    for p in reversed(ad):
        if re.fullmatch(r"\d+[./]\d*|no|numara|daire|kat|blok", p, re.I):
            break
        temiz.insert(0, p)
        if len(temiz) >= 3:
            break
    return " ".join(temiz)


class CSBM:


    def __init__(self, df: pd.DataFrame):
        self.df = df.copy()
        if "tip" not in self.df:
            self.df["tip"] = None
        if "pk" not in self.df:
            self.df["pk"] = None
        self.df["_il"] = self.df["il"].map(tr_norm)
        self.df["_ilce"] = self.df["ilce"].map(tr_norm)
        self.df["_mah"] = self.df["mahalle"].map(tr_norm)
        self.df["_sok"] = (self.df["sokak"].map(tr_norm) + " " + self.df["tip"].map(
            lambda t: tr_norm(t or ""))).str.strip()
        self._bolge: dict[tuple[str, str], dict] = {}
        self._ilceler: dict[str, set] = {}

    def ilceler(self, il: str) -> set:

        k = tr_norm(il)
        if k not in self._ilceler:
            alt = self.df[self.df["_il"] == k]
            self._ilceler[k] = set(alt["_ilce"])
        return self._ilceler[k]

    def bolge(self, il: str, ilce: str) -> dict:

        k = (tr_norm(il), tr_norm(ilce))
        if k not in self._bolge:
            alt = self.df[(self.df["_il"] == k[0]) & (self.df["_ilce"] == k[1])]
            self._bolge[k] = {
                "satirlar": alt,
                "sok_norm": alt["_sok"].tolist(),
                "sok_ham": alt["sokak"].tolist(),
                "tip": alt["tip"].tolist(),
                "mah": alt["mahalle"].tolist(),
                "mah_norm": sorted(set(alt["_mah"])),
                "mah_ham": {tr_norm(r["mahalle"]): r["mahalle"] for _, r in alt.iterrows()},
                "mah_pk": {tr_norm(r["mahalle"]): str(r["pk"])
                           for _, r in alt.iterrows() if r.get("pk")},
            }
        return self._bolge[k]

    def ilce_duzelt(self, il: str, ilce_ham: str, esik: int = 85) -> tuple[str, str] | None:

        aday = list(self.ilceler(il))
        if not aday:
            return None
        src = process.extractOne(tr_norm(ilce_ham), aday, scorer=fuzz.ratio, score_cutoff=esik)
        if not src:
            return None
        ham = self.df[(self.df["_il"] == tr_norm(il)) & (self.df["_ilce"] == src[0])]
        return (str(ham.iloc[0]["ilce"]) if not ham.empty else ilce_ham, src[0])


def normalize_address(row: dict | pd.Series, csbm: "CSBM | pd.DataFrame",
                      esik_sokak: int = 70, esik_mahalle: int = 80) -> dict:

    if isinstance(csbm, pd.DataFrame):
        csbm = CSBM(csbm)


    import math

    def g(k, v=None):
        val = row.get(k, v) if hasattr(row, "get") else v
        if isinstance(val, float) and math.isnan(val):
            return None
        return val
    platform = str(g("pz") or g("platform") or g("_pz") or "").upper() or None
    adres = str(g("adres") or g("adres_metni") or "")
    teslimat = str(g("teslimatAdres") or "")


    ham_giris = (adres.strip() or teslimat.strip())

    if adres.strip() and teslimat.strip() and tr_norm(adres) != tr_norm(teslimat):
        adres = adres + " " + teslimat
    elif not adres.strip():
        adres = teslimat
    ham = adres

    il = str(g("teslimatSehir") or g("il") or "").strip()
    ilce = str(g("teslimatIlce") or g("ilce") or "").strip()
    mahalle_ham = ""
    notlar: list[str] = []
    skorlar: dict[str, float] = {}


    pk = str(g("teslimatPK") or g("pk") or "").strip()
    if not tr_norm(adres) and not il:
        return {"ham": ham_giris, "il": "", "ilce": "", "mahalle": "", "sokak": "",
                "tip": "", "no": None, "ic_kapi": None, "ek": [], "pk": pk,
                "formatli": ham_giris, "skorlar": {},
                "manuel": True, "notlar": ["adres ve il sütunu boş"]}


    satirlar = [s.strip() for s in adres.split("\n") if s.strip()]
    if len(satirlar) >= 2 and satirlar[0].count("/") == 2:
        m_i, i_i, il_p = (x.strip() for x in satirlar[0].split("/", 2))
        mahalle_ham = m_i
        ilce = ilce or i_i
        il = il or il_p
        adres = " ".join(satirlar[1:])
        notlar.append("HB kalıbından il/ilçe/mahalle alındı")
    elif len(satirlar) > 1:
        adres = " ".join(satirlar)


    _mpk = re.search(r"posta\s*kodu\s*[:.]?\s*(\d{4,6})", adres, re.I)
    if _mpk:
        pk = pk or _mpk.group(1)
        adres = adres.replace(_mpk.group(0), " ")
        adres = re.sub(r"\s+", " ", adres).strip()


    if il and ilce and tr_norm(il) == tr_norm(ilce):
        adaylar = sorted(csbm.ilceler(il))
        en_iyi = None
        for pencere in _token_pencereleri(adres):
            src = (process.extractOne(pencere, adaylar, scorer=fuzz.ratio,
                                      score_cutoff=85) if adaylar else None)
            if src and (en_iyi is None or src[1] > en_iyi[1]):
                en_iyi = src
        if en_iyi:
            ham_s = csbm.df[csbm.df["_ilce"] == en_iyi[0]]
            ilce = str(ham_s.iloc[0]["ilce"]) if not ham_s.empty else ilce
            notlar.append(f"ilçe sütunu il ile aynıydı — metinden '{ilce}' bulundu")


    if not il or not ilce:
        bul = _metinden_il_ilce(adres, csbm)
        if bul:
            il = il or bul[0]
            ilce = ilce or bul[1]
            notlar.append("il/ilçe metinden bulundu")


    if il:
        adres = _token_soku(adres, il)
    if ilce:
        adres = _token_soku(adres, ilce)

    adres = sayilari_coz(adres)


    nd = no_daire_cikar(adres)


    seg, tip_metin = sokak_segmenti(adres)
    sokak_ham, tip, mahalle_db = "", "", ""
    if seg and il and ilce:
        bolge = csbm.bolge(il, ilce)
        if bolge["sok_norm"]:
            src = process.extractOne(
                tr_norm(seg) + " " + tr_norm(tip_metin or ""),
                bolge["sok_norm"], scorer=fuzz.token_set_ratio,
                score_cutoff=esik_sokak)
            if src:
                i = bolge["sok_norm"].index(src[0])
                sokak_ham, tip = bolge["sok_ham"][i], bolge["tip"][i]
                mahalle_db = bolge["mah"][i]
                skorlar["sokak"] = round(src[1], 1)
            else:
                sokak_ham, tip = tr_title(seg), (tip_metin or "")
                notlar.append(f"sokak CSBM'de bulunamadı (skor<{esik_sokak}) — ham korundu")
        else:
            notlar.append(f"CSBM'de {il}/{ilce} bölgesi yok — ham korundu")
            sokak_ham, tip = tr_title(seg), (tip_metin or "")
    elif seg:
        sokak_ham, tip = tr_title(seg), (tip_metin or "")
        notlar.append("il/ilçe yok — fuzzy yapılamadı")

    if tip:
        tip = {"Sokak": "Sok.", "Caddesi": "Cad.", "Bulvarı": "Blv.",
               "Meydanı": "Mey."}.get(str(tip), tip if tip.endswith(".") else "Sok.")


    mahalle = ""
    seg_mah = mahalle_segmenti(adres)
    aday_norm = tr_norm(mahalle_ham) or tr_norm(seg_mah)
    if il and ilce:
        bolge = csbm.bolge(il, ilce)
        if aday_norm and bolge["mah_norm"]:
            src = process.extractOne(aday_norm, bolge["mah_norm"],
                                     scorer=fuzz.ratio, score_cutoff=esik_mahalle)
            if src:
                mahalle = bolge["mah_ham"].get(src[0], src[0])
                skorlar["mahalle"] = round(src[1], 1)
        if not mahalle and mahalle_ham:
            mahalle = mahalle_ham
            notlar.append("mahalle DB'de yok — platform değeri korundu")
        if not mahalle and mahalle_db:
            mahalle = mahalle_db
            notlar.append("mahalle YOKTU — sokaktan tamamlandı (reverse lookup)")
        if not mahalle and seg_mah:
            mahalle = seg_mah
            notlar.append("mahalle DB'de yok — metinden ham korundu")
    else:
        mahalle = mahalle_ham or seg_mah


    if il and (not pk or pk_generic_mi(pk)):
        aday_pk, kaynak = "", ""
        if ilce:
            try:
                _bol = csbm.bolge(il, ilce)
                if mahalle:
                    aday_pk = (_bol.get("mah_pk") or {}).get(tr_norm(mahalle), "")
                    if aday_pk:
                        kaynak = "CSBM"
            except Exception as _sh:
                _sessiz(_sh)
            if not aday_pk:
                _hv = pk_havuzu_oku()
                if mahalle:
                    _am = f"{tr_norm(il)}|{tr_norm(ilce)}|{tr_norm(mahalle)}"
                    if _am in (_hv.get("mah") or {}):
                        aday_pk, kaynak = _hv["mah"][_am], "havuz·mahalle"
                if not aday_pk:
                    _ai = f"{tr_norm(il)}|{tr_norm(ilce)}"
                    if _ai in (_hv.get("ilce") or {}):
                        aday_pk, kaynak = _hv["ilce"][_ai], "havuz·ilçe"
        if aday_pk and not pk_generic_mi(aday_pk):
            pk = aday_pk
            notlar.append(f"PK tamamlandı: {pk} ({kaynak})")
        elif not pk:
            _t = IL_PLAKA.get(tr_norm(il), "")
            if _t:
                pk = _t
                notlar.append(f"PK il-düzeyi türetildi: {pk} ({tr_title(il)})")
        elif pk_generic_mi(pk):
            notlar.append("PK il-düzeyi (XX000) — mahalle/ilçe PK'sı bulunamadı")


    formatli = _sablon(tr_title(mahalle) if mahalle else "",
                       tr_title(sokak_ham) if sokak_ham else "",
                       tip, nd["no"], nd["ic_kapi"], nd["ek"],
                       tr_title(ilce) if ilce else "",
                       tr_title(il) if il else "", pk)
    manuel = (not il) or (not ilce) or (not sokak_ham)
    if manuel:


        notlar.append("tam çözülemedi — ham adres aktarıldı")
        formatli = ham_giris
    return {"ham": ham, "il": tr_title(il) if il else "", "ilce": tr_title(ilce) if ilce else "",
            "mahalle": tr_title(mahalle) if mahalle else "",
            "sokak": tr_title(sokak_ham) if sokak_ham else "", "tip": tip,
            "no": nd["no"], "ic_kapi": nd["ic_kapi"], "ek": nd["ek"],
            "pk": pk,
            "formatli": formatli, "skorlar": skorlar,
            "manuel": manuel, "notlar": notlar}


def _token_soku(metin: str, *kelimeler: str, esik: int = 85) -> str:

    hedefler = [tr_norm(k) for k in kelimeler if tr_norm(k)]
    if not hedefler:
        return metin
    kalan = []
    for t in re.split(r"(\s+)", metin):
        if t.strip() and any(fuzz.ratio(tr_norm(t.strip(" .,;-/")), h) >= esik for h in hedefler):
            continue
        kalan.append(t)
    return re.sub(r"\s+", " ", "".join(kalan)).strip()


def _metinden_ilce_adayi(adres: str) -> str:

    parca = [p for p in re.split(r"[,\s]+", adres) if re.search(r"[a-zçğıöşü]", tr_kucult(p))
             and not _TIP_RE.search(p)]
    return parca[-1] if parca else ""


_IL_KESTIR_RE = re.compile(
    r"\b(istanbul|ankara|izmir|eskisehir|denizli|bursa|antalya|konya|adana|kocaeli|"
    r"kahramanmaras|amasya|burdur|tunceli|karaman|manisa|aydin|mugla|balikesir)\b")


def _token_pencereleri(adres: str, pencere: int = 2) -> list[str]:

    tok = [t for t in re.split(r"[\s,;/]+", tr_norm(adres)) if t]
    pens = []
    for i in range(len(tok)):
        pens.append(tok[i])
        if i + 1 < len(tok):
            pens.append(tok[i] + " " + tok[i + 1])
    return pens


def _metinden_il_ilce(adres: str, csbm: CSBM, esik: int = 82) -> tuple[str, str] | None:

    n = tr_norm(adres)
    m = _IL_KESTIR_RE.search(n)
    if not m:
        return None
    il_n = m.group(1)
    ilceler = sorted(csbm.ilceler(il_n))
    if not ilceler:
        return None
    en_iyi = None
    for pencere in _token_pencereleri(adres):
        src = process.extractOne(pencere, ilceler, scorer=fuzz.ratio, score_cutoff=esik)
        if src and (en_iyi is None or src[1] > en_iyi[1]):
            en_iyi = src
    if en_iyi:
        ham = csbm.df[csbm.df["_ilce"] == en_iyi[0]]
        return str(ham.iloc[0]["il"]), str(ham.iloc[0]["ilce"])
    return None


def _sablon(mah: str, sok: str, tip: str, no, ic, ek: list, ilce: str, il: str,
            pk: str = "") -> str:

    parca = []
    if mah:
        parca.append(f"{mah} Mah.")
    if sok:
        parca.append(f"{sok} {tip or 'Sok.'}".strip())
    if no:
        parca.append(f"No: {no}")
    if ic or ek:
        if ic:
            bolum = f"İç Kapı: {ic}"
            if ek:
                bolum += " (" + ", ".join(ek) + ")"
        else:
            bolum = "(" + ", ".join(ek) + ")"
        parca.append(bolum)
    if ilce or il:
        parca.append((ilce + " / " + il).strip(" /"))
    if pk:
        parca.append(f"· PK: {pk}")
    return re.sub(r"\s+", " ", " ".join(parca)).strip(" ,·")


def normalize_adresler(df: pd.DataFrame, csbm: "CSBM | pd.DataFrame | None" = None,
                       ham_sutun: str = "adres") -> pd.DataFrame:

    if csbm is None:
        csbm = CSBM(CSBM_MOCK)
    elif isinstance(csbm, pd.DataFrame):
        csbm = CSBM(csbm)
    sonuc = df.copy()

    def uygula(r):
        d = normalize_address(r.to_dict(), csbm)
        return pd.Series({
            "formatli_adres": d["formatli"],
            "il_n": d["il"], "ilce_n": d["ilce"],
            "mahalle_n": d["mahalle"], "sokak_n": d["sokak"],
            "no_n": d["no"], "ic_kapi_n": d["ic_kapi"], "pk_n": d.get("pk", ""),
            "manuel_kontrol": d["manuel"],
            "notlar_n": "; ".join(d["notlar"]),
        })
    sonuc = pd.concat([sonuc, sonuc.apply(uygula, axis=1)], axis=1)
    return sonuc
