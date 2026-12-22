from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

from .cozucu import fold
from .dosya import atomik_yaz

ROOT = Path(__file__).resolve().parent.parent.parent
DEFTER_YOL = ROOT / "data" / "urun_ozellik_defteri.json"
_KILIT = threading.RLock()

GUVEN = {"urun": 1.0, "genel": 0.95, "kategori": 0.85}
KAPSAMLAR = tuple(GUVEN)


GENEL_ETIKETLER = {fold(x) for x in (
    "manufacturer", "importer_contact_information",
    "Üretici Adı", "Üretici Adres Bilgisi", "Üretici Mail Adresi", "Üretici Bilgisi",
    "Birincil İthalatçı Adı", "Birincil İthalatçı Adres Bilgisi", "Birincil İthalatçı Mail Adresi",
    "İkincil İthalatçı Adı", "İkincil İthalatçı Adres Bilgisi", "İkincil İthalatçı Mail Adresi",
    "Üçüncül İthalatçı Adı", "Üçüncül İthalatçı Adres Bilgisi", "Üçüncül İthalatçı Mail Adresi",
    "İthalatçı/ Yetkili Temsilci/ İfa Hizmet Sağlayıcı", "İthalatçı / Yetkili Temsilci / İfa Hizmet Sağlayıcı",
    "Garanti Veren Firma", "Kullanım Talimatı/Uyarıları", "Kullanım Talimatı / Uyarıları")}


_URUNE_OZGU = re.compile(
    r"gorsel|resim|foto|image|video|barkod|\bean\b|\bkod|kodu|aciklama|baslik|\burun adi|\bad$|\bname|kategori|renk|"
    r"model|fiyat|stok|desi|deci|beden|olcu|boyut|agirlik|uzunluk|kalinlik|cap\b|\bmiktar|adet|paket|set$|parca|"
    r"\bboy\b|agiz|\ben\b|genislik|yukseklik|derinlik|kapasite|\bguc|voltaj|hacim|numara|watt|\bnm\b|devir")


def urune_ozgu_mu(etiket) -> bool:
    return bool(_URUNE_OZGU.search(_taban(etiket)))


def _taban(etiket) -> str:

    t = fold(etiket)
    t = re.sub(r"\[[^\]]*\]", "", t)
    t = re.sub(r"#\d+(?:\.\w+)?$", "", t).strip()
    return t


KATEGORI_IZINLI = {fold(x) for x in (
    "Menşei", "country_of_origin", "Garanti Süresi", "Garanti Süresi (Ay)", "Garanti Veren Firma", "Garanti Tipi",
    "Sevkiyat Süresi", "Sevkiyat Tipi", "ÖTV Oranı", "Hazırlık Süresi", "Teslimat Şablonu İsmi", "Kargo Profili",
    "Tahmini Kargo Süresi", "Sepet Maksimum Adedi", "Aktif", "Tek Kutu", "Kargosuz Ürün", "Kargo Tedarikçiden",
    "CE Uygunluk Sembolü", "CE Uygunluk Sembolu", "manufacturer", "brand", "condition_type", "fulfillment_channel",
    "channel_code", "Demonte Ürün", "Tamir Edilebilirlik")}


def kapsam_izinli(etiket, kapsam: str) -> tuple:

    if kapsam not in GUVEN:
        return False, "kapsam urun|kategori|genel olmalı"
    if kapsam == "urun":
        return True, None
    if kapsam == "genel":
        if _taban(etiket) not in GENEL_ETIKETLER:
            return False, "yalnız firma bilgileri (üretici/ithalatçı/garanti veren/talimat) 'tüm ürünlerde' hatırlanır"
        return True, None
    if urune_ozgu_mu(etiket):
        return False, "ürüne özgü alan (görsel/kod/ad/renk/model/ölçü…) marka+kategori için hatırlanmaz"
    if _taban(etiket) not in KATEGORI_IZINLI:
        return False, "bu alan marka+kategori için hatırlanmaz (yalnız menşei/garanti/kargo/teslimat gibi sabit alanlar); yalnız bu ürün için hatırlanabilir"
    return True, None


def _norm_marka(m) -> str:
    return fold(m)


class Defter:
    def __init__(self, yol: Path | None = None):
        self.yol = Path(yol) if yol else DEFTER_YOL
        self._veri = None
        self._imza = None


    def _imza_al(self):
        try:
            st = self.yol.stat()
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def _yukle(self, taze: bool = False) -> dict:

        imza = self._imza_al()
        if self._veri is not None and not taze and imza == self._imza:
            return self._veri
        try:
            v = json.loads(self.yol.read_text(encoding="utf-8"))
            if not isinstance(v, dict) or not isinstance(v.get("kayitlar"), list):
                raise ValueError("defter şekli bozuk")
            v["kayitlar"] = [k for k in v["kayitlar"] if isinstance(k, dict)]
        except FileNotFoundError:
            v = {"surum": 2, "kayitlar": []}
        except OSError:

            if self._veri is not None:
                return self._veri
            raise
        except ValueError:

            try:
                os.replace(self.yol, self.yol.with_name("%s.bozuk-%s" % (self.yol.name, time.strftime("%Y%m%d-%H%M%S"))))
            except OSError:
                pass
            v = {"surum": 2, "kayitlar": []}
        self._veri, self._imza = v, self._imza_al()
        return v

    def _kaydet(self) -> None:
        atomik_yaz(self.yol, json.dumps(self._veri, ensure_ascii=False, indent=1))
        self._imza = self._imza_al()


    def bul(self, pz: str, slug: str | None, etiket: str, urun: dict | None = None):

        fe, kod = fold(etiket), str((urun or {}).get("kod") or "")
        marka = _norm_marka((urun or {}).get("marka"))
        urun_k = genel_k = kat_k = None
        with _KILIT:
            for k in self._yukle()["kayitlar"]:
                if k.get("pz") != pz or k.get("etiket") != fe:
                    continue
                kp = k.get("kapsam")
                if kp == "urun" and kod and k.get("kod") == kod and (k.get("slug") or None) == (slug or None):
                    urun_k = k
                elif kp == "genel":
                    genel_k = k
                elif kp == "kategori" and marka and k.get("marka") == marka and (k.get("slug") or None) == (slug or None):
                    kat_k = k
        for k, kp in ((urun_k, "urun"), (genel_k, "genel"), (kat_k, "kategori")):
            if k is not None:
                return k["deger"], GUVEN[kp]
        return None, 0.0

    def kaydet(self, pz: str, slug: str | None, etiket: str, deger, kapsam: str = "kategori", kod: str | None = None,
               marka: str | None = None) -> None:
        izin, neden = kapsam_izinli(etiket, kapsam)
        if not izin:
            raise ValueError(neden)
        if deger is None or str(deger).strip() == "":
            return
        if kapsam == "urun" and not kod:
            raise ValueError("ürün kapsamı ürün kodu ister")
        if kapsam == "kategori" and not _norm_marka(marka):
            raise ValueError("marka+kategori kapsamı marka ister")
        fe, mk = fold(etiket), _norm_marka(marka) if kapsam == "kategori" else None
        sl = (slug or None) if kapsam != "genel" else None

        def ayni(k):
            return (k.get("pz") == pz and k.get("etiket") == fe and k.get("kapsam") == kapsam
                    and (k.get("slug") or None) == sl and k.get("marka") == mk
                    and (kapsam != "urun" or k.get("kod") == kod))
        with _KILIT:
            v = self._yukle(taze=True)
            v["kayitlar"] = [k for k in v["kayitlar"] if not ayni(k)]
            v["kayitlar"].append({"pz": pz, "slug": sl, "etiket": fe, "etiket_ham": etiket, "deger": deger,
                                  "kapsam": kapsam, "kod": kod if kapsam == "urun" else None, "marka": mk,
                                  "tarih": time.strftime("%Y-%m-%d %H:%M")})
            self._kaydet()

    def sil(self, pz: str, slug: str | None, etiket: str) -> int:
        fe = fold(etiket)
        with _KILIT:
            v = self._yukle(taze=True)
            onceki = len(v["kayitlar"])
            v["kayitlar"] = [k for k in v["kayitlar"]
                             if not (k.get("pz") == pz and k.get("etiket") == fe
                                     and (k.get("kapsam") == "genel" or (k.get("slug") or None) == (slug or None)))]
            if len(v["kayitlar"]) != onceki:
                self._kaydet()
            return onceki - len(v["kayitlar"])

    def liste(self) -> list:
        with _KILIT:
            return list(self._yukle()["kayitlar"])
