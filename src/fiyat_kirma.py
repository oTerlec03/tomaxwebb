from __future__ import annotations

import datetime as _dt
import json
import math
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

ROOT = Path(__file__).resolve().parent.parent
VERI_DIZIN = ROOT / "data"
AYAR_YOL = ROOT / "config" / "fiyat_kirma.json"

MUHUR_DOSYA = "fiyat_kirma_muhur.json"
ESKI_MUHUR_DOSYA = "buybox_kirilanlar.json"
RED_DOSYA = "fiyat_kirma_red.json"
KILIT_DOSYA = "fiyat_kirma_kilit.json"
KILIT_SN = 15 * 60

AYAR_VARSAYILAN = {"hb_yazma": "kapali", "min_kar_tl": 0, "azami_dusus_yuzde": 30, "esik_yuzde": 1, "esik_tl": 1,
                   "azami_dusus_zorla_yuzde": 50, "min_fiyat_tl": 10}
AYAR_SAYISAL = ("min_kar_tl", "azami_dusus_yuzde", "esik_yuzde", "esik_tl", "azami_dusus_zorla_yuzde", "min_fiyat_tl")
HB_YAZMA_SECENEK = ("kapali", "pilot", "acik")
MESAJ_HB_KAPALI = "HB fiyat yazma henüz açılmadı"
MESAJ_HB_DURAKLATILDI = "HB trafiği güvenlik nedeniyle duraklatıldı (data/hb_pause.flag)"
MESAJ_HB_SEPET = ("HB sepet kampanyası bu turda yalnız bilgi: tek seferlik katılım, ürün başı fiyat değişimi "
                  "= çık + tam listeyle yeniden katıl → otomatik YAPILMAZ")
MESAJ_FLASH_SABIT = "flaş fiyatı sabittir (TY uygular) — yalnız flaşa gir / flaştan çık"
MESAJ_HB_MSKU_YOK = "HB satıcı stok kodu (CH) çözülemedi — HB SKU ile fiyat yazılmaz (ProductNotFound / pilot hakkı yanar)"
MESAJ_FLASH_NORMAL_YOK = "normal fiyat çözülemedi (formül/MASTER yok) — flaştan çıkılmadı (çıkınca yazılacak fiyat yok)"
GECIS_ALANLARI = ("hot", "hotNeden", "hotSkor", "kuponOnerisi", "crTavsiye", "eskiKod", "kampanyaAd")
DOGRULAMA_SALEPRICE, DOGRULAMA_YOK = "salePrice", "yok"
LISTE_BOYUT_TAVAN = 2000


KAR_SINIFLARI = ("karli", "zararli", "bilinmiyor")
BUYBOX_SINIFLARI = ("rakipte", "bizde", "tek")
DURUM_SINIFLARI = ("kirilmamis", "kirik", "reddedilen")
UYGULANABILIRLIK = ("hemen", "zorla", "uygulanamaz", "yok")

PAZARYERLERI = ("ty", "hb")
KALDIRACLAR = ("normal", "afe", "komisyon", "flash", "plus", "hb-av", "hb-sepet")
KATMANLAR = ("normal", "afe", "komisyon", "flash", "plus", "donem", "hb-av", "hb-sepet")
KATMAN_ETIKET = {"normal": "Normal", "afe": "AFE", "komisyon": "Komisyon", "flash": "Flaş", "plus": "Plus",
                 "donem": "Dönem", "hb-av": "HB Avantajlı", "hb-sepet": "HB Sepet"}
YILDIZ = ("one", "two", "three")
YILDIZ_ETIKET = {"one": "1★", "two": "2★", "three": "3★"}
BAREMLER = ("B1", "B2", "B3", "B4")
ISLEM_KIR, ISLEM_GERI, ISLEM_CIK = "fiyat-kirma-kir", "fiyat-kirma-geri", "fiyat-kirma-cik"
GUN_MS = 86_400_000
FLASH_PENCERE_MS = GUN_MS
ASENKRON_KATMANLAR = ("afe", "komisyon", "plus")
ASENKRON_ENGEL_SN = 10 * 60

_DOSYA_KILIT = threading.RLock()
_UCUSTA: set = set()


@dataclass
class Kaynaklar:

    snap_urun: Callable[[str], dict | None] | None = None
    rakip_satirlari: Callable[[], list] | None = None
    rakip_zaman: Callable[[], float | None] | None = None
    masa_liste: Callable[[], list] | None = None
    masa_oku: Callable[[str, Any], dict | None] | None = None
    prog_katildi: Callable[[dict], bool] | None = None
    hb_program: Callable[[], set] | None = None
    flash_approved: Callable[[], list] | None = None
    flash_available: Callable[[], list] | None = None
    hb_avantajli: Callable[[], dict] | None = None
    kod_barkod: Callable[[], dict] | None = None
    normal_fiyat: Callable[[str], tuple] | None = None
    kar_ty: Callable[[str, float, float], float | None] | None = None
    kar_hb: Callable[[str, float, float], float | None] | None = None
    ty_fiyat_yaz: Callable[[str, float], dict] | None = None
    hb_fiyat_yaz: Callable[[str, str, float], dict] | None = None
    afe_katil: Callable[[str, float, str], dict] | None = None
    afe_cik: Callable[[list, float | None], dict] | None = None
    ratecard_fiyat: Callable[[str, float, Any], dict] | None = None
    plus_katil: Callable[[str, float | None, bool], dict] | None = None
    flash_katil: Callable[[str, Any], dict] | None = None
    flash_cik: Callable[[str], dict] | None = None
    hb_av_katil: Callable[[list, list | None], dict] | None = None
    hb_av_cik: Callable[[list], dict] | None = None
    hb_sepet_cik: Callable[[Any, list], dict] | None = None
    hb_duraklatildi: Callable[[], bool] | None = None
    islem_kaydet: Callable[[str, list, str, dict], Any] | None = None
    zaman: Callable[[], float] | None = None
    ayar: Callable[[], dict] | None = None
    hb_komisyon: Callable[[str], float | None] | None = None
    donem_katildi: Callable[[str], dict | None] | None = None
    taban_tl: Callable[[], float | None] | None = None


def _f(v) -> float | None:

    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    if x != x or x in (float("inf"), float("-inf")):
        return None
    return x


def _pf(v) -> float | None:

    x = _f(v)
    return x if x is not None and x > 0 else None


def _s(v) -> str:
    return str(v).strip() if v is not None else ""


def _bayrak(v) -> bool:

    return v is True or _s(v).lower() in ("1", "true", "evet", "on", "yes")


def _ilk(*degerler):
    for d in degerler:
        if d is not None:
            return d
    return None


def _esit(a, b, tol: float = 0.005) -> bool:
    a, b = _f(a), _f(b)
    return a is not None and b is not None and abs(a - b) <= tol


def dogrulama_turu(kaldirac: str, yon=None) -> str:

    if kaldirac in ("normal", "afe") or (kaldirac == "flash" and yon == "cik"):
        return DOGRULAMA_SALEPRICE
    return DOGRULAMA_YOK


def _tl(v) -> str:
    x = _f(v)
    return f"₺{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") if x is not None else "—"


def anahtar(pz, kimlik) -> str:

    return f"{_s(pz).lower()}:{_s(kimlik)}"


def _json_oku(yol: Path, varsayilan):

    for deneme in range(4):
        try:
            return json.loads(yol.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return varsayilan
        except ValueError as e:
            _sessiz(e)
            try:
                yol.replace(yol.with_name(f"{yol.name}.bozuk-{int(time.time())}"))
            except OSError as e2:
                _sessiz(e2)
            return varsayilan
        except OSError as e:
            if deneme == 3:
                _sessiz(e)
                raise
            time.sleep(0.05 * (deneme + 1))


def _json_yaz(yol: Path, veri) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    tmp = yol.with_name(yol.name + ".tmp")
    tmp.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")
    for deneme in range(5):
        try:
            os.replace(tmp, yol)
            return
        except PermissionError as e:
            if deneme == 4:
                raise
            _sessiz(e)
            time.sleep(0.05 * (deneme + 1))


def ayar_normalize(d) -> dict:
    a = dict(AYAR_VARSAYILAN)
    if isinstance(d, dict):
        for k in AYAR_VARSAYILAN:
            if d.get(k) is not None:
                a[k] = d[k]
    a["hb_yazma"] = _s(a["hb_yazma"]).lower() or "kapali"
    for k in AYAR_SAYISAL:
        v = _f(a[k])
        a[k] = v if v is not None else float(AYAR_VARSAYILAN[k])
    return a


def ayar_dogrula(d) -> tuple[dict | None, str | None]:
    a = ayar_normalize(d)
    if a["hb_yazma"] not in HB_YAZMA_SECENEK:
        return None, "hb_yazma kapali | pilot | acik olmalı"
    if not 0 <= a["azami_dusus_yuzde"] <= 100:
        return None, "azami_dusus_yuzde 0–100 arası olmalı"
    if not 0 <= a["azami_dusus_zorla_yuzde"] <= 100:
        return None, "azami_dusus_zorla_yuzde 0–100 arası olmalı"
    if a["min_fiyat_tl"] < 0:
        return None, "min_fiyat_tl negatif olamaz"
    if not 0 <= a["esik_yuzde"] <= 50:
        return None, "esik_yuzde 0–50 arası olmalı"
    if a["esik_tl"] < 0:
        return None, "esik_tl negatif olamaz"
    if abs(a["min_kar_tl"]) > 1_000_000:
        return None, "min_kar_tl makul aralıkta değil"
    return a, None


def ayar_oku(yol: Path | None = None) -> dict:

    return ayar_normalize(_json_oku(Path(yol) if yol else AYAR_YOL, {}))


def ayar_yaz(d: dict, yol: Path | None = None) -> dict:

    yol = Path(yol) if yol else AYAR_YOL
    with _DOSYA_KILIT:
        mevcut = ayar_oku(yol)
        birlesik = dict(mevcut)
        for k in AYAR_VARSAYILAN:
            if isinstance(d, dict) and d.get(k) is not None:
                birlesik[k] = d[k]
        a, hata = ayar_dogrula(birlesik)
        if hata:
            return {"status": "err", "hata": hata}
        _json_yaz(yol, a)
        return {"status": "ok", "ayar": a}


class _Baglam:


    def __init__(self, motor: "Motor"):
        self.m = motor
        self.k = motor.k
        self.simdi = motor.zaman()
        self.simdi_ms = self.simdi * 1000.0
        self.uyarilar: list = []
        self.cikis_ham: dict | None = None
        self._c: dict = {}

    def _once(self, ad: str, varsayilan, *args):
        key = (ad, args)
        if key not in self._c:
            self._c[key] = self.m._cagir(ad, *args, varsayilan=varsayilan, uyarilar=self.uyarilar)
        return self._c[key]


    def ayar(self) -> dict:
        if "ayar" not in self._c:
            self._c["ayar"] = self.m.ayar()
        return self._c["ayar"]

    def bugun_bas_ms(self) -> float:
        g = _dt.datetime.fromtimestamp(self.simdi).date()
        return _dt.datetime.combine(g, _dt.time.min).timestamp() * 1000.0


    def rakip(self) -> list:
        r = self._once("rakip_satirlari", [])
        if isinstance(r, dict):
            r = r.get("urunler") or []
        return r if isinstance(r, list) else []

    def rakip_satir(self, pz: str, kimlik: str) -> dict | None:
        if "rakip_idx" not in self._c:
            idx = {}
            for r in self.rakip():
                if isinstance(r, dict):
                    idx[(_s(r.get("pz")).lower() or "ty", _s(r.get("barkod")))] = r
            self._c["rakip_idx"] = idx
        return self._c["rakip_idx"].get((pz, kimlik))

    def rakip_zaman(self) -> float | None:

        if not callable(self.k.rakip_zaman):
            return None
        return _f(self._once("rakip_zaman", None))


    def snap(self, barkod: str) -> dict | None:
        v = self._once("snap_urun", None, barkod)
        return v if isinstance(v, dict) else None


    def masa_liste(self) -> list:
        v = self._once("masa_liste", [])
        return [m for m in v if isinstance(m, dict)] if isinstance(v, list) else []

    def masa(self, tip: str, donem_id) -> dict | None:
        v = self._once("masa_oku", None, tip, donem_id)
        return v if isinstance(v, dict) else None

    def aktif_masalar(self, tip: str) -> list:

        out = [m for m in self.masa_liste() if _s(m.get("tip")) == tip and m.get("aktif")]

        def _sira(m):
            bas, bitis = _f(m.get("bas")), _f(m.get("bitis"))
            suren = bool(bas is not None and bitis is not None and bas <= self.simdi_ms <= bitis)
            return (0 if suren else 1, bas or 0)
        out.sort(key=_sira)
        return out

    def masa_satir(self, tip: str, donem_id, barkod: str) -> dict | None:

        key = ("masa_idx", tip, _s(donem_id))
        if key not in self._c:
            idx: dict = {}
            d = self.masa(tip, donem_id) or {}
            kb = self.kod_barkod()
            for u in d.get("urunler") or []:
                if not isinstance(u, dict):
                    continue
                bk = _s(u.get("barkod"))
                if not bk:
                    continue
                idx.setdefault(bk, u)
                cozum = kb.get(bk.upper())
                if cozum:
                    idx.setdefault(_s(cozum), u)
            self._c[key] = idx
        return self._c[key].get(_s(barkod))


    def flash_approved(self) -> list:
        v = self._once("flash_approved", [])
        return v if isinstance(v, list) else []

    def flash_available(self) -> list:
        v = self._once("flash_available", [])
        return v if isinstance(v, list) else []


    def hb_av(self) -> list:
        v = self._once("hb_avantajli", None)
        if isinstance(v, dict):
            if v.get("status") != "ok" and v.get("hata"):
                self.uyarilar.append(f"HB avantajlı listesi: {v.get('hata')}")
            return [c for c in (v.get("kampanyalar") or []) if isinstance(c, dict)]
        return [c for c in v if isinstance(c, dict)] if isinstance(v, list) else []

    def hb_av_sku(self, sku: str) -> list:
        return [c for c in self.hb_av() if sku in {_s(x) for x in (c.get("skus") or [])} | {_s(c.get("hbSku"))}]

    def hb_program(self) -> set:
        v = self._once("hb_program", set())
        try:
            return {(_s(a), _s(b)) for a, b in v}
        except (TypeError, ValueError) as e:
            _sessiz(e)
            return set()

    def hb_sepet(self) -> list:
        d = self.masa("hb", "hb-sepet") or {}
        return [k for k in (d.get("urunler") or []) if isinstance(k, dict)]

    def hb_sepet_ic(self, sku: str) -> list:

        out = []
        for k in self.hb_sepet():
            durum = _s(k.get("durum")).lower()
            if durum and durum not in ("ongoing", "active", "available", "devam ediyor"):
                continue
            bitis = _f(k.get("bitis"))
            if bitis and bitis < self.simdi_ms:
                continue
            for ic in ((k.get("teklif") or {}).get("urunler") or []):
                if isinstance(ic, dict) and _s(ic.get("sku")) == sku:
                    out.append((k, ic))
        return out

    def hb_kom(self, kod: str) -> float | None:
        if not kod or not callable(self.k.hb_komisyon):
            return None
        return _f(self._once("hb_komisyon", None, kod))


    def kod_barkod(self) -> dict:
        v = self._once("kod_barkod", {})
        return v if isinstance(v, dict) else {}

    def normal(self, barkod: str) -> tuple[float | None, str | None]:
        if not barkod:
            return None, None
        v = self._once("normal_fiyat", None, barkod)
        if isinstance(v, (tuple, list)) and v:
            return _pf(v[0]), (_s(v[1]) or None) if len(v) > 1 else None
        if isinstance(v, dict):
            return _pf(v.get("fiyat")), _s(v.get("kaynak")) or None
        return _pf(v), None

    def muhur(self) -> dict:
        if "muhur" not in self._c:
            self._c["muhur"] = self.m.muhur_oku()
        return self._c["muhur"]

    def red(self) -> dict:
        if "red" not in self._c:
            self._c["red"] = self.m.red_oku()
        return self._c["red"]


class Motor:


    def __init__(self, kaynaklar: Kaynaklar, veri_dizin: Path | None = None, ayar_yol: Path | None = None):
        self.k = kaynaklar
        self.veri_dizin = Path(veri_dizin) if veri_dizin else VERI_DIZIN
        self.ayar_yol = Path(ayar_yol) if ayar_yol else AYAR_YOL


    def _cagir(self, ad: str, *args, varsayilan=None, uyarilar: list | None = None):

        fn = getattr(self.k, ad, None)
        if not callable(fn):
            if uyarilar is not None and f"kaynak bağlı değil: {ad}" not in uyarilar:
                uyarilar.append(f"kaynak bağlı değil: {ad}")
            return varsayilan
        try:
            return fn(*args)
        except Exception as e:
            _sessiz(e)
            if uyarilar is not None:
                uyarilar.append(f"{ad}: {type(e).__name__}: {str(e)[:100]}")
            return varsayilan

    def _yaz(self, ad: str, *args) -> tuple[dict | None, str | None]:

        fn = getattr(self.k, ad, None)
        if not callable(fn):
            return None, f"{ad} bağlı değil (kokpit_server entegrasyonu eksik)"
        try:
            r = fn(*args)
        except Exception as e:
            _sessiz(e)
            return None, f"{ad}: {type(e).__name__}: {str(e)[:160]}"
        if r is None:
            r = {"status": "ok"}
        if not isinstance(r, dict):
            r = {"status": "ok" if r else "err", "hata": "" if r else f"{ad} başarısız"}
        return r, None

    @staticmethod
    def _sonuc_ok(r: dict | None) -> tuple[bool, str, bool]:

        if not isinstance(r, dict):
            return False, "sonuç yok", False
        st = _s(r.get("status")).lower()
        if st == "kapali":
            return False, _s(r.get("mesaj") or r.get("hata")) or MESAJ_HB_KAPALI, False
        if st == "duraklatildi":
            return False, _s(r.get("hata") or r.get("mesaj")) or MESAJ_HB_DURAKLATILDI, False
        if st == "bekliyor":
            return True, _s(r.get("mesaj") or r.get("hata")) or "sonuç bekleniyor", True
        if st in ("ok", "basarili"):
            if r.get("hatalar"):
                return False, "; ".join(str(x) for x in r["hatalar"][:3]), False
            if isinstance(r.get("ok"), int) and not isinstance(r.get("ok"), bool) and r.get("ok") == 0 \
                    and r.get("hataAdet"):
                return False, _s(r.get("hata")) or "işlem yapılamadı", False
            if r.get("islem") == 0 and r.get("atlanan"):
                return False, "kalem atlandı (fiyat/grup eksik)", False
            return True, _s(r.get("mesaj")), False
        return False, _s(r.get("hata") or r.get("mesaj")) or f"durum: {st or '?'}", False

    def zaman(self) -> float:
        if callable(self.k.zaman):
            try:
                return float(self.k.zaman())
            except Exception as e:
                _sessiz(e)
        return time.time()

    def ayar(self) -> dict:
        if callable(self.k.ayar):
            d = self._cagir("ayar", varsayilan=None)
            if isinstance(d, dict):
                return ayar_normalize(d)
        return ayar_oku(self.ayar_yol)


    @property
    def muhur_yol(self) -> Path:
        return self.veri_dizin / MUHUR_DOSYA

    @property
    def eski_muhur_yol(self) -> Path:
        return self.veri_dizin / ESKI_MUHUR_DOSYA

    @staticmethod
    def _eski_muhur_cevir(bk: str, v: dict) -> dict:
        kmp = v.get("kampanya") if isinstance(v.get("kampanya"), dict) else {}
        return {"pz": "ty", "kimlik": bk, "barkod": bk, "kod": None, "ad": v.get("ad"), "tarih": v.get("tarih"),
                "ilkTarih": v.get("tarih"),
                "eski": {"fiyat": _pf(v.get("eskiFiyat")),
                         "katman": {"tip": _s(kmp.get("tip")) or "normal", "seviye": None, "fiyat": _pf(kmp.get("fiyat"))}},
                "yeni": {"fiyat": _pf(v.get("yeniFiyat")), "katman": {"tip": "normal", "seviye": None}, "kaldirac": "normal"},
                "rakip": None, "rakipAd": None, "sira": None, "dogrulandi": None, "bekliyor": False,
                "not": _s(v.get("kampanyaNot")) or "eski kayıt (buybox_kirilanlar.json)", "eskiKayit": True}

    def muhur_oku(self) -> dict:

        with _DOSYA_KILIT:
            yeni = _json_oku(self.muhur_yol, {})
            eski = _json_oku(self.eski_muhur_yol, {})
        out: dict = {}
        if isinstance(eski, dict):
            for bk, v in eski.items():
                if isinstance(v, dict):
                    out["ty:" + _s(bk)] = self._eski_muhur_cevir(_s(bk), v)
        if isinstance(yeni, dict):
            for k, v in yeni.items():
                if isinstance(v, dict):
                    out[_s(k)] = v
        return out

    def muhur_yaz(self, d: dict) -> None:

        with _DOSYA_KILIT:
            yeni = {k: v for k, v in (d or {}).items() if isinstance(v, dict) and not v.get("eskiKayit")}
            _json_yaz(self.muhur_yol, yeni)
            eski = _json_oku(self.eski_muhur_yol, None)
            if isinstance(eski, dict) and eski:
                kalan = {bk: v for bk, v in eski.items() if ("ty:" + _s(bk)) in (d or {})}
                if len(kalan) != len(eski):
                    _json_yaz(self.eski_muhur_yol, kalan)

    def _muhur_koy(self, ak: str, kayit: dict) -> None:
        with _DOSYA_KILIT:
            d = self.muhur_oku()
            d[ak] = kayit
            self.muhur_yaz(d)

    def _muhur_sil(self, ak: str) -> dict | None:
        with _DOSYA_KILIT:
            d = self.muhur_oku()
            m = d.pop(ak, None)
            self.muhur_yaz(d)
            return m

    def muhur_dogrula(self, pz, kimlik, okunan_fiyat, bekliyor: bool | None = None) -> dict:

        ak = anahtar(pz, kimlik)
        with _DOSYA_KILIT:
            d = self.muhur_oku()
            m = d.get(ak)
            if not isinstance(m, dict):
                return {"status": "err", "hata": "kırma kaydı yok", "pz": _s(pz).lower(), "kimlik": _s(kimlik)}
            beklenen = _pf((m.get("yeni") or {}).get("fiyat"))
            okunan = _pf(okunan_fiyat)
            dogru = None if (beklenen is None or okunan is None) else bool(abs(beklenen - okunan) <= 0.01)
            m = dict(m, dogrulandi=dogru, okunanFiyat=okunan, dogrulamaZaman=self.zaman() * 1000.0)
            if bekliyor is not None:
                m["bekliyor"] = bool(bekliyor)
            m.pop("eskiKayit", None)
            d[ak] = m
            self.muhur_yaz(d)
        return {"status": "ok", "dogrulandi": dogru, "beklenen": beklenen, "okunan": okunan, "muhur": m}


    def red_oku(self) -> dict:
        with _DOSYA_KILIT:
            d = _json_oku(self.veri_dizin / RED_DOSYA, {})
        return d if isinstance(d, dict) else {}

    def red_yaz(self, d: dict) -> None:
        with _DOSYA_KILIT:
            _json_yaz(self.veri_dizin / RED_DOSYA, d)

    def kilit_oku(self) -> dict:
        with _DOSYA_KILIT:
            d = _json_oku(self.veri_dizin / KILIT_DOSYA, {})
        return d if isinstance(d, dict) else {}

    def kilit_kalan(self, ak: str) -> float:

        t = _f(self.kilit_oku().get(ak))
        if t is None:
            return 0.0
        kalan = KILIT_SN - (self.zaman() - t)
        return max(0.0, kalan)

    def kilit_koy(self, ak: str) -> None:
        simdi = self.zaman()
        with _DOSYA_KILIT:
            d = {k: v for k, v in self.kilit_oku().items() if _f(v) is not None and simdi - _f(v) < KILIT_SN}
            d[ak] = simdi
            _json_yaz(self.veri_dizin / KILIT_DOSYA, d)


    @staticmethod
    def _hedef(rakip, ayar: dict) -> float | None:

        r = _pf(rakip)
        if r is None:
            return None
        return round(r - max(r * float(ayar["esik_yuzde"]) / 100.0, float(ayar["esik_tl"])), 2)

    def _kar(self, b: _Baglam, pz: str, t: dict, fiyat, kom) -> float | None:
        f = _pf(fiyat)
        if f is None:
            return None
        if pz == "ty":
            if not t.get("barkod"):
                return None
            k = _f(kom) if _f(kom) is not None else 16.5
            v = self._cagir("kar_ty", t["barkod"], f, k, varsayilan=None, uyarilar=b.uyarilar)
            return _f(v)
        k = _f(kom)
        if k is None:

            rak = t.get("_rak") or {}
            return _f(rak.get("kar")) if _esit(rak.get("oneri"), f) else None
        v = self._cagir("kar_hb", t.get("kod") or "", f, k, varsayilan=None, uyarilar=b.uyarilar)
        return _f(v)


    def _ty_temel(self, b: _Baglam, barkod: str, rak: dict | None) -> dict | None:
        snap = b.snap(barkod)
        if snap is None and rak is None:
            return None
        snap = snap or {}
        rak = rak or {}
        ty = snap.get("ty") if isinstance(snap.get("ty"), dict) else {}
        aktif = ty.get("aktif") if isinstance(ty.get("aktif"), dict) else {}
        fiyat = _ilk(_pf(ty.get("fiyat")), _pf(rak.get("senin")), _pf(snap.get("fiyat")))

        sira = _ilk(rak.get("sira"), ty.get("buyboxSira"))
        rakip_f = _pf(rak.get("rakip"))
        rakip_kaynak = "rakip" if rakip_f is not None else ("snap" if _pf(ty.get("buyboxFiyat")) is not None else None)
        return {"barkod": barkod, "kod": _s(snap.get("kod") or rak.get("kod")),
                "ad": _s(snap.get("ad") or ty.get("urunAd") or rak.get("ad")),
                "img": _s(ty.get("img") or rak.get("img")) or None,
                "marka": _s(snap.get("marka") or ty.get("marka") or rak.get("marka")) or None,
                "contentId": _ilk(ty.get("contentId"), rak.get("contentId")),
                "fiyat": fiyat, "listeFiyat": _pf(ty.get("listeFiyat")),
                "rakip": _ilk(rakip_f, _pf(ty.get("buyboxFiyat"))), "rakipKaynak": rakip_kaynak,
                "rakipAd": rak.get("rakipAd"), "sira": int(sira) if _f(sira) is not None else None,
                "toplamSatici": rak.get("toplamSatici"), "fiyat2": _pf(rak.get("fiyat2")), "fiyat3": _pf(rak.get("fiyat3")),
                "komNormal": _ilk(_f(ty.get("komisyon")), _f(snap.get("komisyon")), _f(rak.get("kom"))),
                "panelAktif": aktif if aktif.get("fiyat") or aktif.get("tip") else None,
                "_rak": rak, "_snap": snap, "_ty": ty}

    def _hb_temel(self, b: _Baglam, sku: str, rak: dict | None) -> dict | None:
        av = b.hb_av_sku(sku)
        sep = b.hb_sepet_ic(sku)
        if rak is None and not av and not sep:
            return None
        rak = rak or {}
        ic0 = sep[0][1] if sep else {}
        kod = _s(rak.get("kod") or ic0.get("kod"))
        fiyat = _pf(rak.get("senin"))
        if fiyat is None and sep:
            fiyat = _pf(ic0.get("appliedFiyat")) if ic0.get("katildi") else _pf(ic0.get("fiyat"))
        if fiyat is None:
            for c in av:
                if c.get("katildi") and _pf(c.get("uygulananFiyat")):
                    fiyat = _pf(c.get("uygulananFiyat"))
                    break
        sira = rak.get("sira")
        kb = b.kod_barkod()
        barkod = _s(kb.get(kod.upper())) if kod else ""
        if not barkod and _s(rak.get("masterBarkod")):
            barkod = _s(rak.get("masterBarkod"))
        kom = _ilk(_f(rak.get("kom")), b.hb_kom(kod), _f(ic0.get("kom")))
        return {"barkod": barkod or None, "kod": kod, "sku": sku,
                "ad": _s(rak.get("ad") or ic0.get("ad") or (av[0].get("ad") if av else "")),
                "img": _s(rak.get("img")) or None, "marka": _s(rak.get("marka") or ic0.get("marka")) or None,
                "contentId": None, "fiyat": fiyat, "listeFiyat": None,
                "rakip": _pf(rak.get("rakip")), "rakipKaynak": "rakip" if _pf(rak.get("rakip")) is not None else None,
                "rakipAd": rak.get("rakipAd"), "sira": int(sira) if _f(sira) is not None else None,
                "toplamSatici": rak.get("toplamSatici"), "fiyat2": _pf(rak.get("fiyat2")), "fiyat3": _pf(rak.get("fiyat3")),
                "komNormal": kom, "panelAktif": None, "_rak": rak, "_av": av, "_sep": sep}

    def _mevcut_muhurden(self, b: _Baglam, t: dict, m: dict | None) -> float | None:

        if not isinstance(m, dict):
            return None
        yeni_f = _pf((m.get("yeni") or {}).get("fiyat"))
        if yeni_f is None or m.get("dogrulandi") is False:
            return None
        liste_f = _pf(t.get("fiyat"))
        if liste_f is not None and _esit(liste_f, yeni_f):
            return None
        tarih_ms = _f(m.get("tarih"))
        z = b.rakip_zaman()
        if z is not None and tarih_ms is not None:
            return yeni_f if tarih_ms > z * 1000.0 else None
        eski_f = _pf((m.get("eski") or {}).get("fiyat"))
        if liste_f is None or (eski_f is not None and _esit(liste_f, eski_f)):
            return yeni_f
        return None


    @staticmethod
    def _katman(tip: str, **ek) -> dict:
        k = {"tip": tip, "etiket": KATMAN_ETIKET.get(tip, tip), "fiyat": None, "seviye": None, "bitis": None,
             "kaynak": "program", "kom": None}
        k.update(ek)
        return k

    def _flash_bugun(self, b: _Baglam, it: dict) -> bool:
        fd = _f(it.get("flashDate"))
        return fd is not None and fd <= b.simdi_ms < fd + FLASH_PENCERE_MS

    def _ty_katman(self, b: _Baglam, t: dict) -> tuple[dict, dict | None]:

        bk = t["barkod"]

        for it in b.flash_approved():
            if not isinstance(it, dict):
                continue
            pro = it.get("product") or {}
            if _s(pro.get("barcode")) != bk or not self._flash_bugun(b, it):
                continue
            opt = (it.get("options") or [{}])[0] or {}
            fd = _f(it.get("flashDate")) or 0
            return self._katman("flash", fiyat=_pf(opt.get("price")), seviye=_s(it.get("id")), flashId=it.get("flashId"),
                                kom=_f(pro.get("commission")), bitis=fd + FLASH_PENCERE_MS, kaynak="panel-onay",
                                tarihStr=_dt.datetime.fromtimestamp(fd / 1000).strftime("%d.%m")), None

        for m in b.aktif_masalar("typlus"):
            u = b.masa_satir("typlus", m.get("donemId"), bk)
            if u and u.get("katildi") is True and u.get("cikti") is not True:
                tk = u.get("teklif") or {}
                ta = tk.get("tarihAralik") or [None, None]
                return self._katman("plus", fiyat=_ilk(_pf(u.get("islemFiyat")), _pf(tk.get("aday"))),
                                    seviye=_s(tk.get("grupId") or m.get("donemId")), kom=_f(tk.get("kom")),
                                    limit=_pf(tk.get("limit")) or _pf(tk.get("aday")),
                                    bitis=_ilk(_f(ta[1] if len(ta) > 1 else None), _f(m.get("bitis"))),
                                    donemId=_s(m.get("donemId"))), None

        for m in b.aktif_masalar("afe"):
            u = b.masa_satir("afe", m.get("donemId"), bk)
            if not u or not self._cagir("prog_katildi", u, varsayilan=False, uyarilar=b.uyarilar):
                continue
            tk = u.get("teklif") or {}
            yildiz = tk.get("yildiz") or {}
            aktif = tk.get("aktif") or {}
            sev = next((s for s in YILDIZ if aktif.get(s) and _pf(yildiz.get(s))), None)
            if sev is None and _pf(u.get("islemFiyat")):
                sev = next((s for s in YILDIZ if _esit(yildiz.get(s), u.get("islemFiyat"), 0.05)), None)
            fiyat = _pf(yildiz.get(sev)) if sev else _pf(u.get("islemFiyat"))
            return self._katman("afe", fiyat=fiyat, seviye=sev, kom=_f(u.get("kom")), bitis=_f(m.get("bitis")),
                                donemId=_s(m.get("donemId")), yildiz={s: _pf(yildiz.get(s)) for s in YILDIZ},
                                etiket=f"AFE {YILDIZ_ETIKET.get(sev, '?')}" if sev else "AFE (kademe bilinmiyor)"), None

        for m in b.aktif_masalar("ratecard"):
            u = b.masa_satir("ratecard", m.get("donemId"), bk)
            if not u or not self._cagir("prog_katildi", u, varsayilan=False, uyarilar=b.uyarilar):
                continue
            tk = u.get("teklif") or {}
            baremler = [x for x in (tk.get("baremler") or []) if isinstance(x, dict)]
            idx = next((i for i, x in enumerate(baremler) if x.get("scheduled")), None)
            isl = _pf(u.get("islemFiyat"))
            if idx is None and isl is not None:
                idx = next((i for i, x in enumerate(baremler) if self._baremde(isl, x)), None)
            brm = baremler[idx] if idx is not None and idx < len(baremler) else {}
            fiyat = _ilk(isl, _pf(brm.get("maks")), _pf(brm.get("min")))
            ta = tk.get("tarihAralik") or [None, None]
            return self._katman("komisyon", fiyat=fiyat, seviye=(BAREMLER[idx] if idx is not None and idx < 4 else None),
                                kom=_f(brm.get("kom")), bitis=_ilk(_f(ta[1] if len(ta) > 1 else None), _f(m.get("bitis"))),
                                grup=_s(m.get("donemId")), donemId=_s(m.get("donemId")),
                                etiket=f"Komisyon {BAREMLER[idx]}" if idx is not None and idx < 4 else "Komisyon"), None

        if callable(self.k.donem_katildi):
            r = self._cagir("donem_katildi", bk, varsayilan=None, uyarilar=b.uyarilar)
            if isinstance(r, dict) and r:
                return self._katman("donem", fiyat=_pf(r.get("fiyat") or r.get("kampanyaFiyat")), seviye=_s(r.get("kid") or r.get("id")),
                                    kom=_f(r.get("kom")), bitis=_f(r.get("bitis")), ad=r.get("ad")), None

        panel = None
        pa = t.get("panelAktif")
        if pa:
            panel = {"tip": _s(pa.get("tip") or pa.get("detay")), "fiyat": _pf(pa.get("fiyat")),
                     "mesaj": f"panelde '{_s(pa.get('tip'))[:40]}' işareti var, programda kayıt yok — yok sayıldı; "
                              "yazmadan önce teyit et"}
        return self._katman("normal", fiyat=t.get("fiyat"), kom=t.get("komNormal")), panel

    @staticmethod
    def _baremde(fiyat: float, brm: dict) -> bool:
        mn, mx = _f(brm.get("min")), _f(brm.get("maks"))
        return (mn is None or fiyat >= mn - 0.005) and (mx is None or fiyat <= mx + 0.005)

    def _hb_katman(self, b: _Baglam, t: dict) -> tuple[dict, dict | None]:

        sku = t["sku"]
        prog = b.hb_program()
        panel = None
        for c in t.get("_av") or []:
            if not c.get("katildi"):
                continue
            bantlar = [x for x in (c.get("bantlar") or []) if isinstance(x, dict)]
            secili = next((x for x in bantlar if x.get("secili")), None)
            fiyat = _ilk(_pf(c.get("uygulananFiyat")), _pf((secili or {}).get("fiyat")))
            if (_s(c.get("id")), sku) in prog:
                return self._katman("hb-av", fiyat=fiyat, seviye=_s(c.get("id")), kom=_ilk(_f(c.get("uygulananKom")), _f((secili or {}).get("kom"))),
                                    bitis=_f(c.get("bitisMs")), bantlar=bantlar, uygulananFiyat=_pf(c.get("uygulananFiyat")),
                                    ad=c.get("ad"), yildiz=(secili or {}).get("yildiz")), None
            panel = panel or {"tip": "hb-av", "fiyat": fiyat,
                              "mesaj": "panelde avantajlı teklif katılımı görünüyor, programda kayıt yok — yok sayıldı; "
                                       "yazmadan önce teyit et"}
        for k, ic in t.get("_sep") or []:
            if not ic.get("katildi"):
                continue
            kid = _s(k.get("barkod") or k.get("id"))
            fiyat = _ilk(_pf(ic.get("appliedFiyat")), _pf(ic.get("fiyat")))
            if (kid, sku) in prog:
                return self._katman("hb-sepet", fiyat=fiyat, seviye=kid, kom=_f(ic.get("kom")), bitis=_f(k.get("bitis")),
                                    appliedListingId=ic.get("appliedListingId"), ad=k.get("ad")), None
            panel = panel or {"tip": "hb-sepet", "fiyat": fiyat,
                              "mesaj": "panelde sepet kampanyası katılımı görünüyor, programda kayıt yok — yok sayıldı; "
                                       "yazmadan önce teyit et"}
        return self._katman("normal", fiyat=t.get("fiyat"), kom=t.get("komNormal")), panel


    def durum(self, pz, kimlik) -> dict:

        d = self._durum(pz, kimlik, _Baglam(self))
        d.pop("_temel", None)
        return d

    def _durum(self, pz, kimlik, b: _Baglam) -> dict:

        pz = _s(pz).lower()
        kimlik = _s(kimlik)
        if pz not in PAZARYERLERI:
            return {"status": "err", "hata": "pazaryeri 'ty' ya da 'hb' olmalı", "pz": pz, "kimlik": kimlik}
        if not kimlik:
            return {"status": "err", "hata": "kimlik (TY barkodu / HB SKU) zorunlu", "pz": pz, "kimlik": kimlik}
        n0 = len(b.uyarilar)
        rak = b.rakip_satir(pz, kimlik)
        t = self._ty_temel(b, kimlik, rak) if pz == "ty" else self._hb_temel(b, kimlik, rak)
        if t is None:
            return {"status": "err", "hata": f"ürün bulunamadı: {pz}:{kimlik}", "pz": pz, "kimlik": kimlik}
        ak = anahtar(pz, kimlik)
        muhur = b.muhur().get(ak)
        t["fiyatKaynak"] = "liste"
        mf = self._mevcut_muhurden(b, t, muhur)
        if mf is not None:
            t["fiyat"], t["fiyatKaynak"] = mf, "muhur"
        katman, panel = self._ty_katman(b, t) if pz == "ty" else self._hb_katman(b, t)
        normal, kaynak = b.normal(t.get("barkod") or "")
        kom_normal = t.get("komNormal")
        kar_normal = self._kar(b, pz, t, normal, kom_normal) if normal else None
        kar_mevcut = self._kar(b, pz, t, t.get("fiyat"), _ilk(katman.get("kom"), kom_normal))
        red = b.red().get(ak)
        rak0 = t.get("_rak") if isinstance(t.get("_rak"), dict) else {}
        reddedildi = red if isinstance(red, dict) and _esit(red.get("rakip"), t.get("rakip")) else None
        sira = t.get("sira")
        return {"status": "ok", "pz": pz, "kimlik": kimlik, "barkod": t.get("barkod"), "kod": t.get("kod"),
                "sku": t.get("sku") if pz == "hb" else None, "ad": t.get("ad"), "img": t.get("img"), "marka": t.get("marka"),
                "contentId": t.get("contentId"), "fiyat": t.get("fiyat"), "normalFiyat": normal, "normalKaynak": kaynak,
                "komNormal": kom_normal, "katman": katman, "panelUyari": panel,
                "buybox": {"rakip": t.get("rakip"), "rakipAd": t.get("rakipAd"), "sira": sira,
                           "toplamSatici": t.get("toplamSatici"), "fiyat2": t.get("fiyat2"), "fiyat3": t.get("fiyat3"),
                           "bizde": sira == 1},
                "kar": {"normal": kar_normal, "mevcut": kar_mevcut},
                "muhur": muhur, "reddedildi": reddedildi, "uyarilar": list(b.uyarilar[n0:]),
                "fiyatKaynak": t.get("fiyatKaynak"), "rakipKaynak": t.get("rakipKaynak"),
                **{x: rak0.get(x) for x in GECIS_ALANLARI},
                "_temel": t}


    @staticmethod
    def _aday(kaldirac: str, seviye, fiyat, kom, kar, hedef, etiket: str, **ek) -> dict:
        f = _pf(fiyat)
        a = {"kaldirac": kaldirac, "seviye": seviye, "fiyat": f, "kom": _f(kom), "kar": _f(kar),
             "buyboxAlir": bool(hedef is not None and f is not None and f <= hedef + 1e-9),
             "uygulanabilir": True, "neden": "", "varsayilan": False, "zorlaGerek": False, "nedenler": [], "uyarilar": [],
             "etiket": etiket, "yon": "kir", "mutlakTaban": False}
        a.update(ek)
        a["dogrulamaTuru"] = dogrulama_turu(kaldirac, a.get("yon"))
        return a

    @staticmethod
    def _engelle(a: dict, neden: str, fiyatla: bool = False) -> dict:

        if a["uygulanabilir"]:
            a["uygulanabilir"] = False
            a["neden"] = neden
            a["engelKaynak"] = "fiyat" if fiyatla else "yapisal"
        return a

    def _aday_denetle(self, a: dict, d: dict, ayar: dict, kirilabilir: bool, kir_neden: str) -> dict:

        if a.get("yon") == "cik":
            return a
        if not kirilabilir:
            return self._engelle(a, kir_neden)
        f, mevcut = a.get("fiyat"), _pf(d.get("fiyat"))
        if f is None:
            return self._engelle(a, "aday fiyatı yok", fiyatla=True)
        if mevcut is not None and f >= mevcut - 0.005:
            return self._engelle(a, f"hedef {_tl(f)} mevcut fiyattan ({_tl(mevcut)}) düşük değil", fiyatla=True)

        min_f = float(ayar["min_fiyat_tl"])
        if f < min_f - 0.005:
            a["mutlakTaban"] = True
            return self._engelle(a, f"mutlak taban: hedef {_tl(f)} asgari fiyatın ({_tl(min_f)}) altında — zorla ile aşılamaz", fiyatla=True)
        zorla_sinir = float(ayar["azami_dusus_zorla_yuzde"])
        ref = mevcut or _pf(d.get("normalFiyat"))
        if ref:
            dusus0 = (ref - f) / ref * 100.0
            if dusus0 > zorla_sinir + 1e-9:
                a["mutlakTaban"] = True
                return self._engelle(a, f"mutlak taban: tek adımda düşüş %{dusus0:.1f} > zorla sınırı %{zorla_sinir:g} "
                                        f"(mevcut {_tl(ref)} → {_tl(f)}) — zorla ile aşılamaz", fiyatla=True)


        bb = d.get("buybox") or {}
        hedef = self._hedef(bb.get("rakip"), ayar)
        if hedef is not None and not a.get("buyboxAlir"):
            return self._engelle(a, f"buybox alınmaz: {_tl(f)} hedefin ({_tl(hedef)} = rakip − eşik) üstünde", fiyatla=True)
        nedenler = []
        if a.get("kar") is None:
            nedenler.append("kâr hesaplanamıyor (maliyet/komisyon yok)")
        elif a["kar"] < float(ayar["min_kar_tl"]):
            nedenler.append(f"kâr {_tl(a['kar'])} < eşik {_tl(ayar['min_kar_tl'])}")
        if ref:
            dusus = (ref - f) / ref * 100.0
            if dusus > float(ayar["azami_dusus_yuzde"]) + 1e-9:
                nedenler.append(f"tek adımda düşüş %{dusus:.1f} > azami %{float(ayar['azami_dusus_yuzde']):g}")

        if a.get("kaldirac") == "normal" and _s(d.get("normalKaynak")) == "formul":
            taban = _pf(self._cagir("taban_tl", varsayilan=None)) if callable(self.k.taban_tl) else None
            if taban is not None and f < taban - 0.005:
                a.setdefault("uyarilar", []).append(f"hedef {_tl(f)} taban fiyatın ({_tl(taban)}) altında")
        if nedenler:
            a["zorlaGerek"] = True
            a["nedenler"] = nedenler
            if not a["neden"]:
                a["neden"] = "zorla gerekir: " + "; ".join(nedenler)
        return a

    def adaylar(self, d: dict, _b: _Baglam | None = None) -> list:

        if not isinstance(d, dict) or d.get("status") != "ok":
            return []
        b = _b or _Baglam(self)
        if "_temel" not in d:
            d = self._durum(d.get("pz"), d.get("kimlik"), b)
            if d.get("status") != "ok":
                return []
        ayar = b.ayar()
        pz, t = d["pz"], d.get("_temel") or {}
        katman = d.get("katman") or {}
        tip = katman.get("tip")
        bb = d.get("buybox") or {}
        rakip, sira = _pf(bb.get("rakip")), bb.get("sira")
        hedef = self._hedef(rakip, ayar)
        kirilabilir = rakip is not None and sira != 1
        kir_neden = "rakip fiyatı yok — kırma önerilmez" if rakip is None else "buybox bizde (1. sıra) — kırma önerilmez"
        out: list = []
        ayni_katman = f"ürün {KATMAN_ETIKET.get(tip, tip)} katmanında — başka kampanya üst üste önerilmez"

        if pz == "ty":
            bk = t.get("barkod") or d.get("kimlik")

            a = self._aday("normal", None, hedef, t.get("komNormal"), self._kar(b, pz, t, hedef, t.get("komNormal")), hedef,
                           "Normal fiyat")
            if tip != "normal":
                self._engelle(a, f"ürün kampanyada ({katman.get('etiket')}) — formül fiyatına dokunulmaz; fiyat kampanya katmanından verilir")
            out.append(a)

            for m in b.aktif_masalar("afe"):
                u = b.masa_satir("afe", m.get("donemId"), bk)
                if not u:
                    continue
                tk = u.get("teklif") or {}
                yildiz = tk.get("yildiz") or {}
                kom = _ilk(_f(u.get("kom")), t.get("komNormal"))
                for sev in YILDIZ:
                    fiyat = _pf(yildiz.get(sev))
                    if fiyat is None:
                        continue
                    a = self._aday("afe", sev, fiyat, kom, self._kar(b, pz, t, fiyat, kom), hedef,
                                   f"AFE {YILDIZ_ETIKET[sev]}", donemId=_s(m.get("donemId")))
                    if tip == "afe" and katman.get("donemId") == _s(m.get("donemId")) and katman.get("seviye") == sev:
                        self._engelle(a, "mevcut kademe")
                    elif tip not in ("normal", "afe"):
                        self._engelle(a, ayni_katman)
                    out.append(a)
                break

            for m in b.aktif_masalar("ratecard"):
                u = b.masa_satir("ratecard", m.get("donemId"), bk)
                if not u:
                    continue
                baremler = [x for x in ((u.get("teklif") or {}).get("baremler") or []) if isinstance(x, dict)]
                for i, brm in enumerate(baremler[:4]):
                    mn, mx = _pf(brm.get("min")), _pf(brm.get("maks"))
                    if hedef is None:
                        fiyat = _ilk(mx, mn)
                    elif mx is not None and mx < hedef:
                        fiyat = mx
                    elif mn is None or mn <= hedef:
                        fiyat = hedef
                    else:
                        fiyat = mn
                    kom = _f(brm.get("kom"))
                    a = self._aday("komisyon", BAREMLER[i], fiyat, kom, self._kar(b, pz, t, fiyat, kom), hedef,
                                   f"Komisyon {BAREMLER[i]}" + (f" (%{kom:g})" if kom is not None else ""),
                                   grup=_s(m.get("donemId")), donemId=_s(m.get("donemId")), min=mn, maks=mx)
                    if tip == "komisyon" and katman.get("grup") == _s(m.get("donemId")) and katman.get("seviye") == BAREMLER[i] \
                            and _esit(katman.get("fiyat"), fiyat):
                        self._engelle(a, "mevcut barem / fiyat")
                    elif tip not in ("normal", "komisyon"):
                        self._engelle(a, ayni_katman)
                    out.append(a)
                break

            for m in b.aktif_masalar("typlus"):
                u = b.masa_satir("typlus", m.get("donemId"), bk)
                if not u:
                    continue
                tk = u.get("teklif") or {}
                limit = _ilk(_pf(tk.get("limit")), _pf(tk.get("aday")))
                fiyat = min(hedef, limit) if (hedef is not None and limit is not None) else _ilk(hedef, limit)
                kom = _f(tk.get("kom"))
                a = self._aday("plus", _s(tk.get("grupId") or m.get("donemId")), fiyat, kom, self._kar(b, pz, t, fiyat, kom), hedef,
                               "Plus" + (f" (≤{_tl(limit)})" if limit else ""), limit=limit, donemId=_s(m.get("donemId")))
                if tip not in ("normal", "plus"):
                    self._engelle(a, ayni_katman)
                out.append(a)
                break

            if tip == "flash":

                normal_f = _pf(d.get("normalFiyat"))
                a = self._aday("flash", katman.get("seviye"), normal_f, t.get("komNormal"),
                               self._kar(b, pz, t, normal_f, t.get("komNormal")), hedef,
                               "Flaştan çık", yon="cik", neden="flaş fiyatı sabit; çıkınca normal fiyata dönülür",
                               flasFiyat=katman.get("fiyat"), flasKom=katman.get("kom"))
                if normal_f is None:
                    self._engelle(a, MESAJ_FLASH_NORMAL_YOK)
                out.append(a)
            else:
                bas = b.bugun_bas_ms()
                for it in b.flash_available():
                    if not isinstance(it, dict):
                        continue
                    pro = it.get("product") or {}
                    fd = _f(it.get("flashDate"))
                    if _s(pro.get("barcode")) != bk or fd is None or fd + FLASH_PENCERE_MS <= bas:
                        continue
                    opt = (it.get("options") or [{}])[0] or {}
                    fiyat, kom = _pf(opt.get("price")), _f(pro.get("commission"))
                    a = self._aday("flash", _s(it.get("id")), fiyat, kom, self._kar(b, pz, t, fiyat, kom), hedef,
                                   f"Flaşa gir ({_dt.datetime.fromtimestamp(fd / 1000).strftime('%d.%m')}, {_tl(fiyat)})",
                                   yon="gir", flashId=it.get("flashId"), tarih=fd)
                    if tip != "normal":
                        self._engelle(a, ayni_katman)
                    out.append(a)
        else:
            sku, kod = d["kimlik"], t.get("kod") or ""
            mevcut = _pf(d.get("fiyat"))

            a = self._aday("normal", None, hedef, t.get("komNormal"), self._kar(b, pz, t, hedef, t.get("komNormal")), hedef,
                           "Normal fiyat")
            if tip != "normal":
                self._engelle(a, f"ürün kampanyada ({katman.get('etiket')}) — fiyat kampanya katmanından verilir")
            elif ayar["hb_yazma"] == "kapali":
                self._engelle(a, MESAJ_HB_KAPALI)
            elif self._cagir("hb_duraklatildi", varsayilan=False, uyarilar=b.uyarilar):
                self._engelle(a, MESAJ_HB_DURAKLATILDI)
            out.append(a)

            for c in t.get("_av") or []:
                cid = _s(c.get("id"))
                bantlar = [x for x in (c.get("bantlar") or []) if isinstance(x, dict) and _pf(x.get("fiyat"))]
                uyg = _pf(c.get("uygulananFiyat"))
                katili = tip == "hb-av" and katman.get("seviye") == cid
                for x in bantlar:
                    fiyat, kom = _pf(x.get("fiyat")), _f(x.get("kom"))
                    a = self._aday("hb-av", cid, fiyat, kom, self._kar(b, pz, t, fiyat, kom), hedef,
                                   f"HB Avantajlı {x.get('yildiz') or ''}★ {_tl(fiyat)}".replace(" ★", " ") if x.get("yildiz") is not None
                                   else f"HB Avantajlı {_tl(fiyat)}", yildiz=x.get("yildiz"), teklifAd=c.get("ad"))
                    if katili:
                        if x.get("secili") or (uyg is not None and _esit(uyg, fiyat)):
                            self._engelle(a, "mevcut bant")
                        elif uyg is not None and fiyat > uyg + 0.005:
                            self._engelle(a, "HB yalnız AŞAĞI yön (hata 1021): yukarı bant için vazgeç + yeniden katıl gerekir")
                    elif tip != "normal":
                        self._engelle(a, ayni_katman)
                    elif c.get("katildi"):
                        self._engelle(a, "panelde katılım var ama programda kayıt yok — önce /api/katilim-devral ile devral")
                    elif mevcut is not None and fiyat >= mevcut - 0.005:
                        self._engelle(a, f"aday teklif bandı {_tl(fiyat)} HB satış fiyatından ({_tl(mevcut)}) düşük olmalı")
                    out.append(a)

            if tip == "hb-sepet":
                a = self._aday("hb-sepet", katman.get("seviye"), katman.get("fiyat"), katman.get("kom"),
                               self._kar(b, pz, t, katman.get("fiyat"), katman.get("kom")), hedef, "HB Sepet (bilgi)")
                self._engelle(a, MESAJ_HB_SEPET)
                out.append(a)
            elif t.get("_sep"):
                k0, ic0 = t["_sep"][0]
                ind = _f((k0.get("teklif") or {}).get("indirim"))
                fiyat = _pf(ic0.get("appliedFiyat")) or (round(_pf(ic0.get("fiyat")) * (1 - ind / 100), 2)
                                                          if _pf(ic0.get("fiyat")) and ind is not None else None)
                a = self._aday("hb-sepet", _s(k0.get("barkod") or k0.get("id")), fiyat, _f(ic0.get("kom")),
                               self._kar(b, pz, t, fiyat, _f(ic0.get("kom"))), hedef, f"HB Sepet {_s(k0.get('ad'))[:30]} (bilgi)")
                self._engelle(a, MESAJ_HB_SEPET)
                out.append(a)

        for a in out:
            self._aday_denetle(a, d, ayar, kirilabilir, kir_neden)

        secenek = [a for a in out if a["uygulanabilir"] and a["buyboxAlir"] and not a["zorlaGerek"] and a.get("kar") is not None
                   and a.get("yon") != "cik"]
        if secenek:
            max(secenek, key=lambda a: (a["kar"], a["fiyat"]))["varsayilan"] = True
        return out


    @staticmethod
    def _filtre_kume(v) -> set:
        if v is None or v == "":
            return set()
        if isinstance(v, str):
            return {x.strip().lower() for x in v.split(",") if x.strip()}
        return {_s(x).lower() for x in v if _s(x)}

    @staticmethod
    def kirma_alanlari(d: dict) -> dict:

        n = next((a for a in (d.get("adaylar") or []) if isinstance(a, dict) and a.get("kaldirac") == "normal"), None)
        if d.get("oneri"):
            u = "hemen"
        elif n is None:
            u = "yok"
        elif n.get("uygulanabilir") and n.get("zorlaGerek"):
            u = "zorla"
        else:
            u = "uygulanamaz"
        return {"kirmaFiyat": _pf(n.get("fiyat")) if n else None, "kirmaKar": _f(n.get("kar")) if n else None, "uygulanabilirlik": u}

    @staticmethod
    def _kar_sinifi(d: dict) -> str:
        k = d.get("kirmaKar")
        return "bilinmiyor" if k is None else ("karli" if k >= 0 else "zararli")

    @staticmethod
    def _buybox_sinifi(d: dict) -> str:
        bb = d.get("buybox") or {}
        return "bizde" if bb.get("sira") == 1 else ("rakipte" if bb.get("rakip") is not None else "tek")

    @staticmethod
    def _durum_sinifi(d: dict) -> str:
        return "kirik" if d.get("muhur") else ("reddedilen" if d.get("reddedildi") else "kirilmamis")

    @staticmethod
    def _muhur_satir(ak: str, m: dict) -> dict:

        pz, _, kimlik = ak.partition(":")
        yeni = m.get("yeni") or {}
        return {"status": "ok", "pz": pz, "kimlik": kimlik, "barkod": m.get("barkod"), "kod": m.get("kod"),
                "sku": kimlik if pz == "hb" else None, "ad": m.get("ad"), "img": None, "marka": None, "contentId": None,
                "fiyat": _pf(yeni.get("fiyat")), "normalFiyat": None, "normalKaynak": None, "komNormal": None,
                "katman": {"tip": "normal", "etiket": "Normal", "fiyat": _pf(yeni.get("fiyat")), "seviye": None, "bitis": None,
                           "kaynak": "program", "kom": None},
                "panelUyari": None, "buybox": {"rakip": m.get("rakip"), "rakipAd": m.get("rakipAd"), "sira": m.get("sira"),
                                               "toplamSatici": None, "fiyat2": None, "fiyat3": None, "bizde": m.get("sira") == 1},
                "kar": {"normal": None, "mevcut": None}, "muhur": m, "reddedildi": None,
                "fiyatKaynak": "muhur", "rakipKaynak": None, **{x: None for x in GECIS_ALANLARI},
                "uyarilar": ["ürün SNAP/rakip listesinde yok — yalnız mühür bilgisi"], "eksik": True}

    def liste(self, filtreler: dict | None = None) -> dict:

        f = filtreler or {}
        b = _Baglam(self)
        t0 = time.time()
        kimlikler: list = []
        gorulen: set = set()
        for r in b.rakip():
            if not isinstance(r, dict):
                continue
            pz, kimlik = (_s(r.get("pz")).lower() or "ty"), _s(r.get("barkod"))
            if pz in PAZARYERLERI and kimlik and (pz, kimlik) not in gorulen:
                gorulen.add((pz, kimlik))
                kimlikler.append((pz, kimlik))
        muhur = b.muhur()
        for ak in muhur:
            pz, _, kimlik = ak.partition(":")
            if pz in PAZARYERLERI and kimlik and (pz, kimlik) not in gorulen:
                gorulen.add((pz, kimlik))
                kimlikler.append((pz, kimlik))
        satirlar: list = []
        red = b.red()
        red_degisti = False
        for pz, kimlik in kimlikler:
            d = self._durum(pz, kimlik, b)
            ak = anahtar(pz, kimlik)
            if d.get("status") != "ok":
                if ak in muhur:
                    d = self._muhur_satir(ak, muhur[ak])
                else:
                    continue
            d["adaylar"] = self.adaylar(d, b) if not d.get("eksik") else []
            d["oneri"] = next((a for a in d["adaylar"] if a.get("varsayilan")), None)
            d["adaySayisi"] = sum(1 for a in d["adaylar"] if a.get("uygulanabilir"))
            d.update(self.kirma_alanlari(d))

            if isinstance(red.get(ak), dict) and not d.get("reddedildi") and not d.get("eksik"):
                red.pop(ak, None)
                red_degisti = True
            d.pop("_temel", None)
            satirlar.append(d)
        if red_degisti:
            self.red_yaz(red)

        pz_f, katman_f = self._filtre_kume(f.get("pz")), self._filtre_kume(f.get("katman"))
        bb_f, kar_f, durum_f = self._filtre_kume(f.get("buybox")), self._filtre_kume(f.get("kar")), self._filtre_kume(f.get("durum"))
        uyg_f = self._filtre_kume(f.get("uygulanabilir"))
        q = _s(f.get("q")).lower()

        def _gecer(d: dict) -> bool:
            if pz_f and d["pz"] not in pz_f:
                return False
            if katman_f and _s((d.get("katman") or {}).get("tip")).lower() not in katman_f:
                return False
            if bb_f and self._buybox_sinifi(d) not in bb_f:
                return False
            if kar_f and self._kar_sinifi(d) not in kar_f:
                return False
            if durum_f and self._durum_sinifi(d) not in durum_f:
                return False
            if uyg_f and d.get("uygulanabilirlik") not in uyg_f:
                return False
            if q:
                metin = " ".join(_s(d.get(x)) for x in ("ad", "kod", "barkod", "kimlik", "marka")).lower()
                if q not in metin:
                    return False
            return True

        suzulen = [d for d in satirlar if _gecer(d)]
        def _sira(d: dict) -> tuple:

            o, kk = d.get("oneri"), d.get("kirmaKar")
            kar_sira = (0, 0.0) if o else ((0 if kk is not None else 1), -(kk if kk is not None else 0.0))
            return (0 if o else 1, -((o or {}).get("kar") or 0.0), 0 if d.get("muhur") else 1, *kar_sira, _s(d.get("ad")))

        suzulen.sort(key=_sira)
        ozet = {"pz": {}, "katman": {}, "kirik": 0, "karli": 0, "potansiyelKar": 0.0, "aday": 0, "kampanyada": 0,
                "reddedilen": 0, "toplam": len(satirlar),
                "kar": dict.fromkeys(KAR_SINIFLARI, 0), "buybox": dict.fromkeys(BUYBOX_SINIFLARI, 0),
                "durum": dict.fromkeys(DURUM_SINIFLARI, 0), "uygulanabilir": dict.fromkeys(UYGULANABILIRLIK, 0)}
        for d in satirlar:
            ozet["pz"][d["pz"]] = ozet["pz"].get(d["pz"], 0) + 1
            kt = _s((d.get("katman") or {}).get("tip")) or "normal"
            ozet["katman"][kt] = ozet["katman"].get(kt, 0) + 1
            if d.get("muhur"):
                ozet["kirik"] += 1
            if d.get("reddedildi"):
                ozet["reddedilen"] += 1
            if kt != "normal":
                ozet["kampanyada"] += 1
            ks = self._kar_sinifi(d)
            ozet["kar"][ks] += 1
            ozet["buybox"][self._buybox_sinifi(d)] += 1
            ozet["durum"][self._durum_sinifi(d)] += 1
            ozet["uygulanabilir"][d["uygulanabilirlik"]] += 1
            if ks == "karli":
                ozet["karli"] += 1
            o = d.get("oneri")
            if o:
                ozet["aday"] += 1
                if (o.get("kar") or 0) >= 0:
                    ozet["potansiyelKar"] = round(ozet["potansiyelKar"] + float(o.get("kar") or 0), 2)
        try:
            boyut = max(1, min(LISTE_BOYUT_TAVAN, int(f.get("boyut") or 50)))
            sayfa = max(1, int(f.get("sayfa") or 1))
        except (TypeError, ValueError):
            boyut, sayfa = 50, 1
        bas = (sayfa - 1) * boyut
        return {"status": "ok", "satirlar": suzulen[bas:bas + boyut], "toplam": len(suzulen), "sayfa": sayfa, "boyut": boyut,
                "ozet": ozet, "guncellendi": time.strftime("%d.%m %H:%M"), "sure": round(time.time() - t0, 2),
                "uyarilar": list(dict.fromkeys(b.uyarilar))[:20]}


    def _aday_sec(self, d: dict, adaylar: list, b: _Baglam, kaldirac: str, seviye, fiyat) -> tuple[dict | None, str | None]:
        katman = d.get("katman") or {}
        sev = _s(seviye) if seviye is not None else ""
        fiyat_v = _pf(fiyat)
        if fiyat is not None and fiyat_v is None:
            return None, "fiyat geçersiz (pozitif sayı olmalı)"
        havuz = [a for a in adaylar if a["kaldirac"] == kaldirac]
        if not havuz:
            return None, f"'{kaldirac}' kaldıracı bu ürün için yok"
        if kaldirac == "normal":
            a = dict(havuz[0])
            if fiyat_v is not None:
                a["fiyat"] = round(fiyat_v, 2)
        elif kaldirac in ("afe", "komisyon"):
            if not sev:
                return None, "seviye zorunlu (" + ("one|two|three" if kaldirac == "afe" else "B1..B4") + ")"
            a = next((dict(x) for x in havuz if _s(x.get("seviye")) == sev), None)
            if a is None:
                return None, f"seviye bulunamadı: {sev}"
            if fiyat_v is not None:
                if kaldirac == "afe":
                    if not _esit(fiyat_v, a["fiyat"]):
                        return None, f"AFE kademe fiyatı sabittir ({_tl(a['fiyat'])}); keyfi fiyat yazılamaz"
                else:
                    mn, mx = a.get("min"), a.get("maks")
                    if (mn is not None and fiyat_v < mn - 0.005) or (mx is not None and fiyat_v > mx + 0.005):
                        return None, f"fiyat {_tl(fiyat_v)} {sev} baremi dışında ({_tl(mn)}–{_tl(mx)})"
                    a["fiyat"] = round(fiyat_v, 2)
        elif kaldirac == "plus":
            a = dict(havuz[0])
            if fiyat_v is not None:
                if a.get("limit") is not None and fiyat_v > a["limit"] + 0.005:
                    return None, f"Plus fiyatı limitin ({_tl(a['limit'])}) üstünde olamaz"
                a["fiyat"] = round(fiyat_v, 2)
        elif kaldirac == "flash":
            if sev:
                a = next((dict(x) for x in havuz if _s(x.get("seviye")) == sev), None)
                if a is None:
                    return None, f"flaş içeriği bulunamadı: {sev}"
            elif len(havuz) == 1:
                a = dict(havuz[0])
            else:
                return None, "seviye (flaş içerik id) zorunlu — birden çok tarih var"
            if fiyat_v is not None and a.get("fiyat") is not None and not _esit(fiyat_v, a["fiyat"]):
                return None, MESAJ_FLASH_SABIT
        elif kaldirac == "hb-av":
            if not sev:
                sev = _s(katman.get("seviye")) if katman.get("tip") == "hb-av" else ""
                if not sev and len({_s(x.get("seviye")) for x in havuz}) == 1:
                    sev = _s(havuz[0].get("seviye"))
            if not sev:
                return None, "seviye (teklif id) zorunlu — birden çok teklif var"
            bantlar = [x for x in havuz if _s(x.get("seviye")) == sev]
            if not bantlar:
                return None, f"teklif bulunamadı: {sev}"
            if fiyat_v is not None:
                a = next((dict(x) for x in bantlar if _esit(x.get("fiyat"), fiyat_v)), None)
                if a is None:
                    return None, f"fiyat {_tl(fiyat_v)} teklifin bant fiyatlarından biri değil: " + \
                        ", ".join(_tl(x.get("fiyat")) for x in bantlar)
            else:
                uyg = [x for x in bantlar if x["uygulanabilir"] and x["buyboxAlir"]]
                karli = [x for x in uyg if x.get("kar") is not None and not x["zorlaGerek"]]
                a = dict(max(karli, key=lambda x: x["kar"]) if karli else (uyg[0] if uyg else bantlar[0]))
        else:
            return None, MESAJ_HB_SEPET
        if fiyat_v is not None and kaldirac in ("normal", "komisyon", "plus"):

            t = d.get("_temel") or {}
            a["kar"] = self._kar(b, d["pz"], t, a["fiyat"], a.get("kom"))
            ayar = b.ayar()
            hedef = self._hedef((d.get("buybox") or {}).get("rakip"), ayar)
            a["buyboxAlir"] = bool(hedef is not None and a["fiyat"] <= hedef + 1e-9)
            a["zorlaGerek"], a["nedenler"], a["uyarilar"] = False, [], []
            if not a["uygulanabilir"] and a.get("engelKaynak") == "fiyat":


                a["uygulanabilir"], a["neden"], a["mutlakTaban"], a["engelKaynak"] = True, "", False, None
            if a["uygulanabilir"]:
                a["neden"] = ""
            bb = d.get("buybox") or {}
            self._aday_denetle(a, d, ayar, bb.get("rakip") is not None and bb.get("sira") != 1,
                               "rakip fiyatı yok — kırma önerilmez" if bb.get("rakip") is None else "buybox bizde (1. sıra) — kırma önerilmez")
        return a, None

    @staticmethod
    def _hb_msku(d: dict) -> str:

        kod = _s((d.get("_temel") or {}).get("kod"))
        return "" if not kod or kod.upper() == _s(d.get("kimlik")).upper() else kod

    def _tek_ucus(self, pz, kimlik, fn, *args) -> dict:

        ak = anahtar(pz, kimlik)
        with _DOSYA_KILIT:
            if ak in _UCUSTA:
                return {"status": "err", "hata": "bu ürün için bir yazım zaten sürüyor — bitince yeniden dene", "ucusta": True}
            _UCUSTA.add(ak)
        try:
            return fn(*args)
        finally:
            with _DOSYA_KILIT:
                _UCUSTA.discard(ak)

    def _calistir(self, d: dict, a: dict, zorla: bool) -> tuple[bool, str, bool, dict | None]:

        pz, kaldirac = d["pz"], a["kaldirac"]
        t = d.get("_temel") or {}
        bk = t.get("barkod") or d.get("kimlik")
        fiyat = a.get("fiyat")
        if kaldirac == "normal":
            if pz == "ty":
                r, hata = self._yaz("ty_fiyat_yaz", bk, fiyat)
            else:
                msku = self._hb_msku(d)
                if not msku:
                    return False, MESAJ_HB_MSKU_YOK, False, None
                r, hata = self._yaz("hb_fiyat_yaz", d["kimlik"], msku, fiyat)
        elif kaldirac == "afe":
            r, hata = self._yaz("afe_katil", bk, fiyat, a.get("seviye"))
            if r is not None and _s(r.get("status")).lower() == "ok":
                r = dict(r, status="bekliyor", mesaj=r.get("mesaj") or "AFE Excel katılımı kuyruğa alındı (~2 dk teyit)")
        elif kaldirac == "komisyon":
            r, hata = self._yaz("ratecard_fiyat", bk, fiyat, a.get("grup"))
        elif kaldirac == "plus":
            r, hata = self._yaz("plus_katil", bk, fiyat, False)
        elif kaldirac == "flash":
            if a.get("yon") == "cik":
                return self._flastan_cik(bk, d.get("normalFiyat"))
            r, hata = self._yaz("flash_katil", bk, a.get("seviye"))
        elif kaldirac == "hb-av":
            kalem = {"id": a.get("seviye"), "sku": d["kimlik"], "fiyat": fiyat}
            r, hata = self._yaz("hb_av_katil", [kalem], [f"{a.get('seviye')}|{d['kimlik']}"] if zorla else None)
        else:
            return False, MESAJ_HB_SEPET, False, None
        if hata:
            return False, hata, False, r
        ok, mesaj, bekliyor = self._sonuc_ok(r)
        return ok, mesaj, bekliyor, r

    def _flastan_cik(self, bk: str, normal) -> tuple[bool, str, bool, dict | None]:

        normal = _pf(normal)
        if normal is None:
            return False, MESAJ_FLASH_NORMAL_YOK, False, None
        r, hata = self._yaz("flash_cik", bk)
        if hata:
            return False, hata, False, {"cikis": r, "cikisOk": False, "normal": None}
        ok, mesaj, _ = self._sonuc_ok(r)
        if not ok:
            return False, mesaj or "flaştan çıkılamadı", False, {"cikis": r, "cikisOk": False, "normal": None}
        ham = {"cikis": r, "cikisOk": True, "normal": None}
        mesaj = mesaj or "flaştan çıkıldı"
        if r.get("fiyatYazildi") is True:
            return True, f"{mesaj} · normal fiyat çıkışla yazıldı: {_tl(normal)}", False, ham
        r2, hata2 = self._yaz("ty_fiyat_yaz", bk, normal)
        ham["normal"] = r2
        ok2, mesaj2, bekliyor2 = (False, hata2, False) if hata2 else self._sonuc_ok(r2)
        if not ok2:
            return False, f"flaştan çıkıldı ama normal fiyat yazılamadı: {mesaj2 or 'yazım başarısız'}", False, ham
        return True, f"{mesaj} · normal fiyat yazıldı: {_tl(normal)}", bekliyor2, ham

    def uygula(self, pz, kimlik, kaldirac="normal", seviye=None, fiyat=None, zorla: bool = False,
               panel_teyit: bool = False, onay: bool = False) -> dict:

        return self._tek_ucus(pz, kimlik, self._uygula_ic, pz, kimlik, kaldirac, seviye, fiyat, _bayrak(zorla), _bayrak(panel_teyit),
                              _bayrak(onay))

    def _uygula_ic(self, pz, kimlik, kaldirac, seviye, fiyat, zorla: bool, panel_teyit: bool, onay: bool = False) -> dict:
        b = _Baglam(self)
        d = self._durum(pz, kimlik, b)
        if d.get("status") != "ok":
            return d
        pz, kimlik = d["pz"], d["kimlik"]
        kaldirac = _s(kaldirac).lower() or "normal"
        if kaldirac == "otomatik":
            on = next((x for x in self.adaylar(d, b) if x.get("varsayilan")), None)
            if on is None:
                return {"status": "err", "hata": "uygulanabilir aday yok — buybox'ı kârlı alan kaldıraç bulunamadı", "adaySayisi": 0}
            if on["kaldirac"] != "normal" and not onay:
                ozet = {x: on.get(x) for x in ("kaldirac", "seviye", "fiyat", "kar", "etiket", "yon", "dogrulamaTuru")}
                return {"status": "err", "onayGerek": True, "aday": ozet,
                        "hata": f"onay gerekir: varsayılan aday '{on.get('etiket')}' ({_tl(on.get('fiyat'))}) normal fiyat değil — "
                                f"{KATMAN_ETIKET.get(on['kaldirac'], on['kaldirac'])} katmanı uygulanacak"}
            kaldirac, seviye = on["kaldirac"], _ilk(seviye, on.get("seviye"))
        if kaldirac not in KALDIRACLAR:
            return {"status": "err", "hata": f"kaldıraç tanınmıyor: {kaldirac}"}
        if kaldirac == "hb-sepet":
            return {"status": "err", "hata": MESAJ_HB_SEPET}
        ak = anahtar(pz, kimlik)
        kalan = self.kilit_kalan(ak)
        if kalan > 0:
            return {"status": "err", "hata": f"15 dk tekrar kilidi: bu ürüne {int(kalan // 60) + 1} dk sonra yeniden yazılabilir",
                    "kilit": True, "kalanSn": int(kalan)}
        if pz == "hb" and self._cagir("hb_duraklatildi", varsayilan=False, uyarilar=b.uyarilar):
            return {"status": "err", "hata": MESAJ_HB_DURAKLATILDI}
        a, hata = self._aday_sec(d, self.adaylar(d, b), b, kaldirac, seviye, fiyat)
        if hata:
            return {"status": "err", "hata": hata}
        if not a["uygulanabilir"]:
            return {"status": "err", "hata": a.get("neden") or "aday uygulanamaz", "aday": a}
        if a.get("zorlaGerek") and not zorla:
            return {"status": "err", "zorlaGerek": True, "nedenler": a.get("nedenler") or [],
                    "hata": "zorla onayı gerekir: " + "; ".join(a.get("nedenler") or []), "aday": a}
        if kaldirac == "normal" and d.get("panelUyari") and not panel_teyit:
            return {"status": "err", "panelUyari": d["panelUyari"], "panelTeyitGerek": True,
                    "hata": "panel teyidi gerekir: " + _s(d["panelUyari"].get("mesaj"))}
        if pz == "hb" and kaldirac == "normal" and b.ayar()["hb_yazma"] == "kapali":
            return {"status": "err", "hata": MESAJ_HB_KAPALI}
        ok, mesaj, bekliyor, ham = self._calistir(d, a, zorla)
        if not ok:
            if isinstance(ham, dict) and ham.get("cikisOk"):
                self._cagir("islem_kaydet", ISLEM_CIK, [kimlik], f"{pz.upper()} {kimlik} · flaştan çıkıldı, normal fiyat YAZILAMADI: {mesaj}",
                            {"pz": pz, "katman": "flash", "seviye": a.get("seviye"), "hata": mesaj, "normalFiyat": d.get("normalFiyat")},
                            varsayilan=None, uyarilar=b.uyarilar)
            return {"status": "err", "hata": mesaj or "uygulanamadı", "ham": ham}


        katman = d.get("katman") or {}
        t = d.get("_temel") or {}
        onceki = b.muhur().get(ak)
        yeni_tip = {"normal": "normal", "afe": "afe", "komisyon": "komisyon", "plus": "plus", "hb-av": "hb-av",
                    "flash": "normal" if a.get("yon") == "cik" else "flash"}[kaldirac]
        simdi_ms = b.simdi_ms
        kayit = {"pz": pz, "kimlik": kimlik, "barkod": t.get("barkod") or (kimlik if pz == "ty" else None), "kod": t.get("kod"),
                 "ad": d.get("ad"), "tarih": simdi_ms, "ilkTarih": (onceki or {}).get("ilkTarih") or (onceki or {}).get("tarih") or simdi_ms,
                 "eski": (onceki or {}).get("eski") or {"fiyat": d.get("fiyat"), "katman": {"tip": katman.get("tip"), "seviye": katman.get("seviye"),
                                                                                             "fiyat": katman.get("fiyat")}},
                 "yeni": {"fiyat": a.get("fiyat"), "katman": {"tip": yeni_tip, "seviye": a.get("seviye")}, "kaldirac": kaldirac},
                 "rakip": (d.get("buybox") or {}).get("rakip"), "rakipAd": (d.get("buybox") or {}).get("rakipAd"),
                 "sira": (d.get("buybox") or {}).get("sira"), "dogrulandi": None, "bekliyor": bool(bekliyor),
                 "dogrulamaTuru": a.get("dogrulamaTuru") or dogrulama_turu(kaldirac, a.get("yon")),
                 "zorla": bool(zorla), "kar": a.get("kar"), "not": mesaj or ""}
        try:
            self._muhur_koy(ak, kayit)
        except OSError as e:
            _sessiz(e)
            b.uyarilar.append(f"MÜHÜR YAZILAMADI ({type(e).__name__}) — fiyat yazıldı ama kırma kaydı tutulamadı; geri dön / SQL muafiyeti "
                              "bu ürün için çalışmaz, mevcut mühürlere dokunulmadı")
        try:
            self.kilit_koy(ak)
        except OSError as e:
            _sessiz(e)
            b.uyarilar.append(f"15 dk tekrar kilidi yazılamadı ({type(e).__name__}) — bu ürüne hemen yeniden yazılabilir")
        etiket = a.get("etiket") or kaldirac
        detay = (f"{pz.upper()} {kimlik} · {etiket} → {_tl(a.get('fiyat'))} (rakip {_tl(kayit['rakip'])}, sıra {kayit['sira']})"
                 + (" · zorla" if zorla else "") + (" · bekliyor" if bekliyor else ""))
        oid = self._cagir("islem_kaydet", ISLEM_KIR, [kimlik], detay,
                          {"pz": pz, "kaldirac": kaldirac, "seviye": a.get("seviye"), "fiyat": a.get("fiyat"), "kar": a.get("kar"),
                           "eski": kayit["eski"], "rakip": kayit["rakip"], "zorla": bool(zorla), "bekliyor": bool(bekliyor)},
                          varsayilan=None, uyarilar=b.uyarilar)
        return {"status": "ok", "mesaj": (mesaj or f"{etiket} uygulandı") + (" — sonuç bekleniyor" if bekliyor else ""),
                "yeniFiyat": a.get("fiyat"), "bekliyor": bool(bekliyor), "kaldirac": kaldirac, "seviye": a.get("seviye"),
                "dogrulamaTuru": kayit["dogrulamaTuru"], "muhur": kayit, "islemId": oid, "uyarilar": list(dict.fromkeys(b.uyarilar))}


    @staticmethod
    def _cikis_yolu(katman: dict) -> dict | None:
        tip = katman.get("tip")
        if tip == "afe":
            return {"tip": tip, "etiket": "AFE'den çık (tek kalem, senkron — normal fiyat çıkışla yazılır) → normal fiyat", "uyari": None,
                    "otomatik": True}
        if tip == "komisyon":
            return {"tip": tip, "etiket": "komisyon çizelgesi no-op (planlanan = normal fiyat) → normal fiyat", "uyari": None, "otomatik": True}
        if tip == "plus":
            return {"tip": tip, "etiket": "Plus tarifesi iptal → normal fiyat", "uyari": None, "otomatik": True}
        if tip == "flash":
            return {"tip": tip, "etiket": "flaş onayı iptal → normal fiyat", "uyari": None, "otomatik": True}
        if tip == "hb-av":
            return {"tip": tip, "etiket": "avantajlı tekliften vazgeç → normal fiyat (HB yazma kapısı)", "uyari": None, "otomatik": True}
        if tip == "hb-sepet":
            return {"tip": tip, "etiket": "sepet kampanyasından ürünü çıkar (appliedListingId) → normal fiyat",
                    "uyari": "tek seferlik kampanya: ürün başına çıkış appliedListingId ister, geri giriş garanti değil — onay gerekir",
                    "otomatik": False}
        if tip == "donem":
            return {"tip": tip, "etiket": "dönem kampanyası çıkışı bu turda otomatik değil", "uyari": "elle çıkış", "otomatik": False}
        return None

    def _eski_seviye_mevcut(self, d: dict, eski_k: dict) -> tuple[bool, float | None]:

        k = d.get("katman") or {}
        tip, sev, f = k.get("tip"), eski_k.get("seviye"), _pf(eski_k.get("fiyat"))
        if tip == "afe":
            y = k.get("yildiz") or {}
            if sev in YILDIZ and _pf(y.get(sev)):
                return True, _pf(y.get(sev))
            return False, None
        if tip == "komisyon":
            return (sev in BAREMLER and f is not None), f
        if tip == "plus":
            return f is not None and (k.get("limit") is None or f <= k["limit"] + 0.005), f
        if tip == "hb-av":
            if f is None:
                return False, None
            return any(_esit(x.get("fiyat"), f) for x in (k.get("bantlar") or [])), f
        if tip in ("flash", "hb-sepet", "donem"):
            return f is not None, f
        return False, None

    @staticmethod
    def _asenkron_engel(m, b: _Baglam) -> dict | None:

        if not isinstance(m, dict) or m.get("bekliyor") is not True or m.get("dogrulandi") is True:
            return None
        yeni = m.get("yeni") or {}
        tip = _s((yeni.get("katman") or {}).get("tip")).lower()
        if tip not in ASENKRON_KATMANLAR:
            tip = _s(yeni.get("kaldirac")).lower()
        if tip not in ASENKRON_KATMANLAR:
            return None
        t = _f(m.get("tarih"))
        if t is None:
            return None
        gecen = (b.simdi_ms - t) / 1000.0
        if gecen >= ASENKRON_ENGEL_SN or gecen < -ASENKRON_ENGEL_SN:
            return None
        etiket = KATMAN_ETIKET.get(tip, tip)
        return {"tip": tip, "etiket": etiket, "kalanSn": int(math.ceil(ASENKRON_ENGEL_SN - max(0.0, gecen))),
                "mesaj": f"{etiket} katılım işlemi sürüyor (~2 dk) — bitince tekrar dene"}

    def geri_don_onizle(self, pz, kimlik, _b: _Baglam | None = None, _d: dict | None = None) -> dict:

        b = _b or _Baglam(self)
        d = _d or self._durum(pz, kimlik, b)
        if d.get("status") != "ok":
            return d
        m = d.get("muhur")
        if not m:
            return {"status": "err", "hata": "kırma kaydı yok", "pz": d["pz"], "kimlik": d["kimlik"]}
        k = d.get("katman") or {}
        tip = k.get("tip") or "normal"
        eski_k = (m.get("eski") or {}).get("katman") or {}
        uyari: list = []
        onay_gerek, bilgi = False, False
        onay_nedenleri: list = []
        if tip != "normal":
            var, f = self._eski_seviye_mevcut(d, eski_k) if eski_k.get("tip") == tip else (False, None)
            sev_etiket = {"afe": YILDIZ_ETIKET.get(eski_k.get("seviye"), ""), "komisyon": _s(eski_k.get("seviye"))}.get(tip, "")
            if var and f is not None and not _esit(f, k.get("fiyat")):
                hedef = {"tip": tip, "seviye": eski_k.get("seviye"), "fiyat": f,
                         "etiket": f"Kampanya fiyatına {_tl(f)} ({KATMAN_ETIKET.get(tip, tip)}{(' ' + sev_etiket) if sev_etiket else ''})"}
            else:
                hedef = {"tip": tip, "seviye": k.get("seviye"), "fiyat": k.get("fiyat"),
                         "etiket": f"Kampanya fiyatı {_tl(k.get('fiyat'))} ({k.get('etiket')}) — değişiklik yok"}
                bilgi = True
                uyari.append("kırma öncesi kademe/barem bulunamadı ya da zaten o seviyede — kampanyanın şu anki seviyesi (fiilen değişiklik yok)")
            if tip == "flash":
                bilgi = True
                uyari.append("flaş fiyatını TY uygular — fiyat değişmez (bilgi)")
            elif tip == "hb-av":
                uyg = _pf(k.get("uygulananFiyat") or k.get("fiyat"))
                if hedef["fiyat"] is not None and uyg is not None and hedef["fiyat"] > uyg + 0.005:
                    onay_gerek, bilgi = True, False
                    uyari.append("HB avantajlıda yukarı yön YASAK (1021): 'vazgeç + yeniden katıl' gerekir — yalnız onayla ve "
                                 "teklifin son katılım tarihinden önce")
            elif tip in ("hb-sepet", "donem"):
                bilgi = True
                uyari.append(MESAJ_HB_SEPET if tip == "hb-sepet" else "dönem kampanyası kaldıracı bu turda yalnız bilgi")
        else:
            normal, kaynak = d.get("normalFiyat"), d.get("normalKaynak")
            if normal is None:
                hedef = {"tip": "normal", "seviye": None, "fiyat": None, "etiket": "Normal fiyat bulunamadı"}
                uyari.append("normal fiyat çözülemedi (formül/MASTER yok) — geri dönülemez")
            else:
                hedef = {"tip": "normal", "seviye": None, "fiyat": normal,
                         "etiket": f"Normal fiyata {_tl(normal)}" + (f" ({kaynak})" if kaynak else "")}
                eski_f = _pf((m.get("eski") or {}).get("fiyat"))
                if eski_f is not None and not _esit(eski_f, normal):
                    uyari.append(f"kırma öncesi fiyat {_tl(eski_f)} ≠ güncel normal fiyat {_tl(normal)} — formül güncellenmiş olabilir; "
                                 "normal fiyat yazılır")
                onay_nedenleri = self._geri_normal_onay_nedenleri(d, b, m, normal)
                if onay_nedenleri:
                    onay_gerek = True
                    uyari.extend(onay_nedenleri)
        cikis_onay: list = []
        if tip != "normal" and _pf(d.get("normalFiyat")) is not None:
            cikis_onay = self._geri_normal_onay_nedenleri(d, b, m, _pf(d.get("normalFiyat")), normal_katman=False)
        engel = self._asenkron_engel(m, b)
        if engel:
            uyari.insert(0, engel["mesaj"])
        return {"status": "ok", "pz": d["pz"], "kimlik": d["kimlik"], "hedef": hedef, "cikisYolu": self._cikis_yolu(k),
                "uyari": uyari, "onayGerek": onay_gerek, "onayNedenleri": onay_nedenleri, "bilgi": bilgi,
                "cikisOnayGerek": bool(cikis_onay), "cikisOnayNedenleri": cikis_onay,
                "bekliyor": engel is not None, "kalanSn": (engel or {}).get("kalanSn", 0),
                "katman": {x: k.get(x) for x in ("tip", "etiket", "fiyat", "seviye")},
                "normalFiyat": d.get("normalFiyat"), "eskiFiyat": _pf((m.get("eski") or {}).get("fiyat")), "mevcutFiyat": _pf(d.get("fiyat")),
                "muhur": m}

    def _geri_normal_onay_nedenleri(self, d: dict, b: _Baglam, m: dict, normal: float, normal_katman: bool = True) -> list:

        out: list = []
        azami = float(b.ayar()["azami_dusus_yuzde"])
        eski_normal = normal_katman or _s(((m.get("eski") or {}).get("katman") or {}).get("tip") or "normal") == "normal"
        referanslar = []
        if eski_normal:
            referanslar.append(("kırma öncesi fiyattan", _pf((m.get("eski") or {}).get("fiyat"))))
        if normal_katman:
            referanslar.append(("mevcut fiyattan", _pf(d.get("fiyat"))))
        for etiket, ref in referanslar:
            if ref is None:
                continue
            sapma = abs(float(normal) - ref) / ref * 100.0
            if sapma > azami + 1e-9:
                out.append(f"normal fiyat {_tl(normal)} {etiket} ({_tl(ref)}) %{sapma:.1f} sapıyor > azami %{azami:g}")
        mevcut_k = _pf(d.get("fiyat"))
        if not normal_katman and mevcut_k is not None and float(normal) < mevcut_k:


            dusus = (mevcut_k - float(normal)) / mevcut_k * 100.0
            if dusus > azami + 1e-9:
                out.append(f"normal fiyat {_tl(normal)} kampanya fiyatından ({_tl(mevcut_k)}) %{dusus:.1f} DÜŞÜK > azami %{azami:g} — "
                           "kampanyadan çıkınca fiyat artmalıydı (formül bozuk / yanlış eşleme kuşkusu)")
        if d.get("pz") == "hb" and not self._hb_msku(d):
            out.append("HB satıcı stok kodu çözülemedi (kod == SKU) — MASTER barkod eşlemesi yok; çözülen normal fiyat başka ürüne ait "
                       "olabilir (onay verilse de HB SKU ile yazım reddedilir)")
        return out

    def _normal_yaz(self, d: dict, b: _Baglam) -> tuple[bool, str, bool]:
        normal = _pf(d.get("normalFiyat"))
        if normal is None:
            return False, "normal fiyat çözülemedi (formül/MASTER yok)", False
        t = d.get("_temel") or {}
        if d["pz"] == "ty":
            r, hata = self._yaz("ty_fiyat_yaz", t.get("barkod") or d["kimlik"], normal)
        else:
            if b.ayar()["hb_yazma"] == "kapali":
                return False, MESAJ_HB_KAPALI, False
            msku = self._hb_msku(d)
            if not msku:
                return False, MESAJ_HB_MSKU_YOK, False
            r, hata = self._yaz("hb_fiyat_yaz", d["kimlik"], msku, normal)
        if hata:
            return False, hata, False
        ok, mesaj, bekliyor = self._sonuc_ok(r)
        return ok, mesaj or f"normal fiyat yazıldı: {_tl(normal)}", bekliyor

    def _kampanyadan_cik(self, d: dict, b: _Baglam) -> tuple[bool, str, bool]:

        k = d.get("katman") or {}
        t = d.get("_temel") or {}
        bk = t.get("barkod") or d["kimlik"]
        tip = k.get("tip")
        normal = _pf(d.get("normalFiyat"))
        if tip == "afe":
            if normal is None:
                return False, "AFE çıkışı için normal (hedef) fiyat gerekli — çözülemedi", False
            r, hata = self._yaz("afe_cik", [bk], normal)
        elif tip == "komisyon":
            if normal is None:
                return False, "komisyon çıkışı (no-op çizelge) için normal fiyat gerekli — çözülemedi", False
            r, hata = self._yaz("ratecard_fiyat", bk, normal, k.get("grup"))
        elif tip == "plus":
            r, hata = self._yaz("plus_katil", bk, None, True)
        elif tip == "flash":
            r, hata = self._yaz("flash_cik", bk)
        elif tip == "hb-av":
            r, hata = self._yaz("hb_av_cik", [k.get("seviye")])
        elif tip == "hb-sepet":
            if not k.get("appliedListingId"):
                return False, "HB sepet çıkışı için appliedListingId yok — birkaç dakika sonra yeniden dene", False
            r, hata = self._yaz("hb_sepet_cik", k.get("seviye"), [k.get("appliedListingId")])
        elif tip == "donem":
            return False, "dönem kampanyası çıkışı bu turda otomatik değil", False
        else:
            return True, "kampanyada değil", False
        if hata:
            return False, hata, False
        b.cikis_ham = r
        ok, mesaj, _ = self._sonuc_ok(r)
        yazildi = bool(ok and r.get("fiyatYazildi") is True)
        return ok, mesaj or f"{KATMAN_ETIKET.get(tip, tip)} kampanyasından çıkıldı", yazildi

    def geri_don(self, pz, kimlik, kampanyadan_cik: bool = False, onay: bool = False, zorla: bool = False) -> dict:

        return self._tek_ucus(pz, kimlik, self._geri_don_ic, pz, kimlik, _bayrak(kampanyadan_cik), _bayrak(onay), _bayrak(zorla))

    def _geri_don_ic(self, pz, kimlik, kampanyadan_cik: bool, onay: bool, zorla: bool) -> dict:
        b = _Baglam(self)
        d = self._durum(pz, kimlik, b)
        if d.get("status") != "ok":
            return d
        o = self.geri_don_onizle(pz, kimlik, b, d)
        if o.get("status") != "ok":
            return o
        engel = self._asenkron_engel(d.get("muhur"), b)
        if engel:
            return {"status": "err", "hata": engel["mesaj"], "bekliyor": True, "kalanSn": engel["kalanSn"]}
        pz, kimlik = d["pz"], d["kimlik"]
        ak = anahtar(pz, kimlik)
        if pz == "hb" and self._cagir("hb_duraklatildi", varsayilan=False, uyarilar=b.uyarilar):
            return {"status": "err", "hata": MESAJ_HB_DURAKLATILDI}
        k = d.get("katman") or {}
        tip = k.get("tip") or "normal"
        t = d.get("_temel") or {}
        bk = t.get("barkod") or kimlik
        hedef = dict(o["hedef"])
        bekliyor = False
        dogrulama: dict | None = None
        adimlar: list = []
        if kampanyadan_cik:
            if tip == "hb-sepet" and not onay:
                return {"status": "err", "onayGerek": True, "hata": "HB sepet çıkışı onay ister: " + _s((o.get("cikisYolu") or {}).get("uyari"))}

            if _pf(d.get("normalFiyat")) is None:
                return {"status": "err", "hata": "normal fiyat çözülemedi (formül/MASTER yok) — kampanyadan çıkılmadı"}
            if pz == "hb" and b.ayar()["hb_yazma"] == "kapali":
                return {"status": "err", "hata": MESAJ_HB_KAPALI + " — kampanyadan çıkılmadı (çıkınca normal fiyat yazılamazdı)"}
            if tip == "donem":
                return {"status": "err", "hata": "dönem kampanyası çıkışı bu turda otomatik değil — kampanyadan çıkılmadı"}
            cikis_nedenler = (o.get("onayNedenleri") if tip == "normal" else o.get("cikisOnayNedenleri")) or []
            if cikis_nedenler and not onay:
                neden = "; ".join(cikis_nedenler)
                return {"status": "err", "onayGerek": True, "neden": neden, "eskiFiyat": o.get("eskiFiyat"), "mevcutFiyat": o.get("mevcutFiyat"),
                        "hedef": {"tip": "normal", "seviye": None, "fiyat": _pf(d.get("normalFiyat")),
                                  "etiket": f"Normal fiyata {_tl(d.get('normalFiyat'))}"},
                        "hata": "onay gerekir: " + neden + " — kampanyadan çıkılmadı"}
            if pz == "hb" and not self._hb_msku(d):
                return {"status": "err", "hata": MESAJ_HB_MSKU_YOK + " — kampanyadan çıkılmadı"}
            fiyat_yazildi = False
            cikis_bekliyor = False
            if tip != "normal":
                b.cikis_ham = None
                ok, mesaj, fiyat_yazildi = self._kampanyadan_cik(d, b)
                if not ok:
                    return {"status": "err", "hata": f"kampanyadan çıkılamadı: {mesaj}"}
                adimlar.append(mesaj)
                cikis_ham = b.cikis_ham if isinstance(b.cikis_ham, dict) else {}
                if fiyat_yazildi and cikis_ham.get("bekliyor") is True:

                    cikis_bekliyor = bekliyor = True
                    dogrulama = {"tur": _s(cikis_ham.get("dogrulamaTuru")) or DOGRULAMA_SALEPRICE, "hedef": _pf(d.get("normalFiyat")), "barkod": bk}
                if not (fiyat_yazildi and cikis_ham.get("islemId")):

                    self._cagir("islem_kaydet", ISLEM_CIK, [kimlik], f"{pz.upper()} {kimlik} · {k.get('etiket')} kampanyasından çıkış (geri dön kutusu)"
                                + (f" · normal fiyat {_tl(d.get('normalFiyat'))} çıkışla yazıldı" if fiyat_yazildi else ""),
                                {"pz": pz, "katman": tip, "seviye": k.get("seviye"), "fiyatYazildi": fiyat_yazildi,
                                 "normalFiyat": _pf(d.get("normalFiyat"))}, varsayilan=None, uyarilar=b.uyarilar)
            if fiyat_yazildi:
                adimlar.append("normal fiyat çıkışla birlikte " + ("gönderildi (TY batch kabul etti; ~1 dk sonra geri okunup doğrulanır)" if cikis_bekliyor
                                                                  else "yazıldı") + f": {_tl(d.get('normalFiyat'))} (ikinci yazım yok)")
            else:
                ok, mesaj, bekliyor = self._normal_yaz(d, b)
                if not ok:
                    return {"status": "err", "hata": mesaj, "adimlar": adimlar}
                adimlar.append(mesaj)
            hedef = {"tip": "normal", "seviye": None, "fiyat": _pf(d.get("normalFiyat")), "etiket": f"Normal fiyata {_tl(d.get('normalFiyat'))}"}
        elif tip != "normal":
            if o.get("bilgi") and not o.get("onayGerek"):
                adimlar.append("kampanya seviyesi zaten hedefte / fiyatı pazaryeri uygular — yazma yok")
            elif tip == "afe":
                r, hata = self._yaz("afe_katil", bk, hedef["fiyat"], hedef.get("seviye"))
                ok, mesaj, _ = (False, hata, False) if hata else self._sonuc_ok(r)
                if not ok:
                    return {"status": "err", "hata": mesaj}
                bekliyor = True
                adimlar.append(mesaj or f"AFE {YILDIZ_ETIKET.get(hedef.get('seviye'), '')} bandına dönüş kuyruğa alındı (~2 dk teyit)")
            elif tip == "komisyon":
                r, hata = self._yaz("ratecard_fiyat", bk, hedef["fiyat"], k.get("grup"))
                ok, mesaj, _ = (False, hata, False) if hata else self._sonuc_ok(r)
                if not ok:
                    return {"status": "err", "hata": mesaj}
                adimlar.append(mesaj or f"komisyon baremi {hedef.get('seviye')} ({_tl(hedef['fiyat'])}) çizelgelendi")
            elif tip == "plus":
                r, hata = self._yaz("plus_katil", bk, hedef["fiyat"], False)
                ok, mesaj, _ = (False, hata, False) if hata else self._sonuc_ok(r)
                if not ok:
                    return {"status": "err", "hata": mesaj}
                adimlar.append(mesaj or f"Plus fiyatı {_tl(hedef['fiyat'])} yazıldı")
            elif tip == "hb-av":
                if o.get("onayGerek") and not onay:
                    return {"status": "err", "onayGerek": True, "hata": "; ".join(o.get("uyari") or []) or "onay gerekir"}
                kalem = {"id": k.get("seviye"), "sku": kimlik, "fiyat": hedef["fiyat"]}
                if o.get("onayGerek"):
                    r, hata = self._yaz("hb_av_cik", [k.get("seviye")])
                    ok, mesaj, _ = (False, hata, False) if hata else self._sonuc_ok(r)
                    if not ok:
                        return {"status": "err", "hata": f"vazgeç adımı başarısız: {mesaj}"}
                    adimlar.append("avantajlı tekliften vazgeçildi")
                r, hata = self._yaz("hb_av_katil", [kalem], [f"{k.get('seviye')}|{kimlik}"] if zorla else None)
                ok, mesaj, _ = (False, hata, False) if hata else self._sonuc_ok(r)
                if not ok:
                    return {"status": "err", "hata": mesaj, "adimlar": adimlar}
                adimlar.append(mesaj or f"avantajlı bant {_tl(hedef['fiyat'])} uygulandı")
            else:
                adimlar.append("bilgi: bu katmanda otomatik dönüş yok")
        else:
            if o.get("onayGerek") and not onay:
                neden = "; ".join(o.get("onayNedenleri") or o.get("uyari") or [])
                return {"status": "err", "onayGerek": True, "hedef": {x: hedef.get(x) for x in ("tip", "seviye", "fiyat", "etiket")},
                        "eskiFiyat": o.get("eskiFiyat"), "mevcutFiyat": o.get("mevcutFiyat"), "neden": neden,
                        "hata": "onay gerekir: " + neden}
            ok, mesaj, bekliyor = self._normal_yaz(d, b)
            if not ok:
                return {"status": "err", "hata": mesaj}
            adimlar.append(mesaj)
        try:
            m = self._muhur_sil(ak)
        except OSError as e:
            _sessiz(e)
            m = None
            b.uyarilar.append(f"MÜHÜR KAPATILAMADI ({type(e).__name__}) — geri dön yapıldı ama kırma kaydı dosyada kaldı; birkaç dk sonra yeniden dene")
        detay = f"{pz.upper()} {kimlik} · geri dön →{hedef.get('etiket') or _tl(hedef.get('fiyat'))}" + (" · kampanyadan çıkıldı" if kampanyadan_cik else "")
        oid = self._cagir("islem_kaydet", ISLEM_GERI, [kimlik], detay,
                          {"pz": pz, "hedef": {x: hedef.get(x) for x in ("tip", "seviye", "fiyat")}, "kampanyadanCik": bool(kampanyadan_cik),
                           "onay": bool(onay), "muhur": {x: (m or {}).get(x) for x in ("eski", "yeni", "tarih")}, "adimlar": adimlar},
                          varsayilan=None, uyarilar=b.uyarilar)
        yanit = {"status": "ok", "mesaj": " · ".join(adimlar), "hedef": {x: hedef.get(x) for x in ("tip", "seviye", "fiyat", "etiket")},
                 "bekliyor": bool(bekliyor), "kampanyadanCik": bool(kampanyadan_cik), "adimlar": adimlar, "islemId": oid,
                 "muhurKapandi": m is not None, "uyarilar": list(dict.fromkeys(b.uyarilar))}
        if dogrulama:
            yanit["dogrulama"] = dogrulama
        return yanit


    def reddet(self, pz, kimlik, kaldir: bool = False) -> dict:

        pz, kimlik = _s(pz).lower(), _s(kimlik)
        ak = anahtar(pz, kimlik)
        if kaldir:
            with _DOSYA_KILIT:
                red = self.red_oku()
                vardi = red.pop(ak, None) is not None
                self.red_yaz(red)
            return {"status": "ok", "mesaj": "ret kaldırıldı" if vardi else "ret kaydı yoktu", "kaldirildi": vardi}
        d = self.durum(pz, kimlik)
        if d.get("status") != "ok":
            return d
        rakip = (d.get("buybox") or {}).get("rakip")
        with _DOSYA_KILIT:
            red = self.red_oku()
            red[ak] = {"pz": pz, "kimlik": kimlik, "rakip": rakip, "tarih": self.zaman() * 1000.0, "ad": d.get("ad")}
            self.red_yaz(red)
        return {"status": "ok", "mesaj": f"reddedildi (rakip {_tl(rakip)} değişince yeniden görünür)", "reddedildi": red[ak]}


    MUAF_PZ = ("ty", "hb")

    def muaf_kumesi(self) -> dict:

        b = _Baglam(self)
        kirik: dict = {pz: set() for pz in self.MUAF_PZ}
        kamp: dict = {pz: set() for pz in self.MUAF_PZ}

        def _ekle(kume: set, *degerler):
            for v in degerler:
                v = _s(v).upper()
                if v:
                    kume.add(v)
        kb = b.kod_barkod()
        for ak, m in b.muhur().items():
            if not isinstance(m, dict):
                continue
            pz = _s(m.get("pz")).lower() or (_s(ak).split(":", 1)[0].lower() if ":" in _s(ak) else "")
            if pz not in kirik:
                pz = "ty"
            _ekle(kirik[pz], m.get("barkod"), m.get("kod"), m.get("kimlik"))
        for tip in ("afe", "ratecard", "typlus"):
            for mm in b.aktif_masalar(tip):
                d = b.masa(tip, mm.get("donemId")) or {}
                for u in d.get("urunler") or []:
                    if not isinstance(u, dict):
                        continue
                    if tip == "typlus":
                        katildi = u.get("katildi") is True and u.get("cikti") is not True
                    else:
                        katildi = bool(self._cagir("prog_katildi", u, varsayilan=False, uyarilar=b.uyarilar))
                    if katildi:
                        bk = _s(u.get("barkod"))
                        _ekle(kamp["ty"], bk, u.get("kod"), kb.get(bk.upper()))
        for it in b.flash_approved():
            if isinstance(it, dict) and self._flash_bugun(b, it):
                pro = it.get("product") or {}
                _ekle(kamp["ty"], pro.get("barcode"), pro.get("stockCode"), kb.get(_s(pro.get("barcode")).upper()))
        prog = b.hb_program()
        for c in b.hb_av():
            if not c.get("katildi"):
                continue
            for sku in {_s(x) for x in (c.get("skus") or [])} | {_s(c.get("hbSku"))}:
                if sku and (_s(c.get("id")), sku) in prog:
                    _ekle(kamp["hb"], sku)
        for k in b.hb_sepet():
            kid = _s(k.get("barkod") or k.get("id"))
            for ic in ((k.get("teklif") or {}).get("urunler") or []):
                if isinstance(ic, dict) and ic.get("katildi") and (kid, _s(ic.get("sku"))) in prog:
                    _ekle(kamp["hb"], ic.get("sku"), ic.get("kod"), kb.get(_s(ic.get("kod")).upper()))
        return {"kirik": kirik, "kampanya": kamp}


__all__ = ["Kaynaklar", "Motor", "anahtar", "ayar_oku", "ayar_yaz", "ayar_dogrula", "ayar_normalize", "dogrulama_turu",
           "AYAR_VARSAYILAN", "AYAR_SAYISAL", "KALDIRACLAR", "KATMANLAR", "KATMAN_ETIKET", "GECIS_ALANLARI", "LISTE_BOYUT_TAVAN",
           "DOGRULAMA_SALEPRICE", "DOGRULAMA_YOK", "MESAJ_HB_KAPALI", "MESAJ_HB_SEPET", "MESAJ_FLASH_SABIT", "MESAJ_HB_MSKU_YOK",
           "MESAJ_FLASH_NORMAL_YOK", "MUHUR_DOSYA", "RED_DOSYA", "KILIT_DOSYA", "KILIT_SN", "ISLEM_KIR", "ISLEM_GERI", "ISLEM_CIK"]
