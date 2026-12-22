#!/usr/bin/env python3


from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import re
import sys
import time
import warnings
import zipfile
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xml.etree.ElementTree import ParseError

ROOT = Path(__file__).resolve().parent.parent
TABAN = "https://koctas.mirakl.net/api"
IZ_DOSYASI = ROOT / "data" / "urun_yukleme" / "koctas_son_yukleme.json"

AZAMI_BAYT = 20 * 1024 * 1024
SINIR_SN = 15 * 60
GET_ARALIK_SN = 1.2
EAN_PARCA = 100
EAN_AZAMI_VARSAYILAN = 1000
CM11_AZAMI = 100
ZAMAN_ASIMI_GET = 30.0
ZAMAN_ASIMI_POST = 180.0
IZ_GECMIS_AZAMI = 100
ORNEK_SINIRI = 30
HATA_AZAMI = 20000
KUCUK_DOSYA_UYARI_SATIR = 5000

OPERATOR_FORMAT = True
CONVERSION_TYPE = "STANDARD"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
BLOKLAYAN_IZ_DURUMLARI = ("gonderiliyor", "kabul", "belirsiz")

ZORUNLU_ORTAK = ("category", "productIdentifier", "name [tr]", "ean", "brand", "image_1", "deci",
                 "demounted", "packageCount", "Europe1PriceFactory_PTG", "summary")
ACIKLAMA_AZAMI = 150
PAKET_AZAMI = 30
GORSEL_KOLONLARI = ["image_%d" % i for i in range(2, 11)] + ["descriptionImage"]
VARSAYILAN_LISTELER = {
    "demounted": {"Evet", "Hayır"},
    "Europe1PriceFactory_PTG": {"tr-vat-0", "tr-vat-1", "tr-vat-10", "tr-vat-20", "2", "3"},
}
COLUMNS_SABIT_BASLIK = {"kod", "etiket", "açıklama", "değer örneği"}


_GONDERIM: dict = {"d": False}
_IZLE = object()
_ANAHTAR: dict = {"v": ""}
_SON_ISTEK: dict = {"t": 0.0}
_uyku = time.sleep


class DosyaHatasi(Exception):


    def __init__(self, mesaj: str, ne_yapmali: str, cikis: int = 2):
        super().__init__(mesaj)
        self.mesaj, self.ne_yapmali, self.cikis = mesaj, ne_yapmali, cikis


class KimlikHatasi(Exception):
    pass


class IzHatasi(Exception):
    pass


def _simdi() -> float:
    return time.time()


def _maskele(metin: str) -> str:
    a = _ANAHTAR.get("v") or ""
    return metin.replace(a, "***") if len(a) >= 6 else metin


def _gorece(yol) -> str:

    p = Path(yol)
    try:
        return p.resolve().relative_to(ROOT).as_posix()
    except (ValueError, OSError):
        return p.name


def _cikti(durum: str, mesaj: str, *, yukleme_id=None, sonuc=None, hata=None, gonderildi=_IZLE) -> dict:
    c: dict = {"durum": durum, "mesaj": mesaj,
               "gonderildi": _GONDERIM["d"] if gonderildi is _IZLE else gonderildi}
    if yukleme_id is not None:
        c["yukleme_id"] = yukleme_id
    if sonuc is not None:
        c["sonuc"] = sonuc
    if hata:
        c["hata"] = hata
    return c


_SIR_DESENLERI = (
    (re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*"), "<jwt>"),
    (re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 ***"),
    (re.compile(r"(?i)([?&;](?:sig|signature|token|access_token|refresh_token|sas|api_?key|x-amz-signature|"
                r"x-amz-security-token|x-goog-signature)=)[^&\s\"'\\]+"), r"\1***"),
    (re.compile(r"(?i)((?:authorization|x-api-key|api[_-]?key|csrf[_-]?token|access[_-]?token|refresh[_-]?token|set-cookie|"
                r"cookie|password|passwd|secret)\"?\s*[:=]\s*\"?)[^\"\s,;}\\]{4,}"), r"\1***"),
)


def _sir_temizle(metin: str) -> str:
    for desen, yerine in _SIR_DESENLERI:
        metin = desen.sub(yerine, metin)
    return metin


def _yaz(c: dict) -> None:
    s = json.dumps(c, ensure_ascii=False, indent=1, default=str)
    sys.stdout.write(_sir_temizle(_maskele(s)) + "\n")
    sys.stdout.flush()


def _metin(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, float) and math.isfinite(v) and v.is_integer():
        return str(int(v))
    return str(v).replace(" ", " ").strip()


def _ondalik(v):

    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, int):
        return Decimal(v)
    if isinstance(v, float):
        return Decimal(repr(v)) if math.isfinite(v) else None
    s = str(v).strip().replace(" ", "").replace(",", ".")
    if not s:
        return None
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def _ondalik_basamak(d: Decimal) -> int:
    ust = d.as_tuple().exponent
    return max(0, -ust) if isinstance(ust, int) else 0


def _rakam(s: str) -> bool:
    return bool(s) and s.isascii() and s.isdigit()


def _gtin_gecerli(s: str) -> bool:
    if not _rakam(s) or len(s) not in (8, 12, 13, 14):
        return False
    toplam = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(s[:-1])))
    return (10 - toplam % 10) % 10 == int(s[-1])


def _katla(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower().replace("ı", "i")


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _tarih_epoch(s):
    if not isinstance(s, str) or not s.strip():
        return None
    try:
        d = datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.timestamp()


class _Toplayici:
    def __init__(self):
        self.hatalar: list[dict] = []
        self.uyarilar: list[dict] = []
        self.hata_sayisi = 0
        self.uyari_sayisi = 0
        self.kod_say: Counter = Counter()
        self.alan_say: Counter = Counter()
        self.hatali_satirlar: set = set()
        self.liste_disi: Counter = Counter()
        self.genel_uyarilar: list[str] = []

    def hata(self, satir, alan, kod, mesaj, ek=None):
        self.hata_sayisi += 1
        self.kod_say[kod] += 1
        self.alan_say[alan] += 1
        if satir:
            self.hatali_satirlar.add(satir)
        if len(self.hatalar) < HATA_AZAMI:
            k = {"satir": satir, "alan": alan, "kod": kod, "mesaj": mesaj}
            if ek:
                k.update(ek)
            self.hatalar.append(k)

    def uyari(self, satir, alan, kod, mesaj):
        self.uyari_sayisi += 1
        if len(self.uyarilar) < HATA_AZAMI:
            self.uyarilar.append({"satir": satir, "alan": alan, "kod": kod, "mesaj": mesaj})


def _dosya_oku(yol: Path):

    if not yol.is_file():
        raise DosyaHatasi(f"dosya bulunamadı: {yol}", "dosya yolunu kontrol edin", 2)
    if yol.suffix.lower() != ".xlsx":
        raise DosyaHatasi(f"yalnız .xlsx kabul edilir (verilen: {yol.suffix or 'uzantısız'})",
                          "Koçtaş kategori şablonundan (products-tr_TR-*.xlsx) doldurulmuş dosyayı verin", 2)
    boyut = yol.stat().st_size
    if boyut == 0:
        raise DosyaHatasi("dosya boş (0 bayt)", "şablonu yeniden doldurup kaydedin", 2)
    if boyut > AZAMI_BAYT:
        raise DosyaHatasi(f"dosya çok büyük ({boyut} bayt > {AZAMI_BAYT})",
                          "ürünleri birden çok dosyaya bölün (15 dk aralıkla yüklenir)", 2)
    return yol.read_bytes(), yol.name


def xlsx_dogrula(ham: bytes, liste_denetimi: str = "hata") -> dict:

    import openpyxl
    from openpyxl.utils.exceptions import InvalidFileException

    t = _Toplayici()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            wb = openpyxl.load_workbook(io.BytesIO(ham), read_only=True, data_only=True)
        except (zipfile.BadZipFile, InvalidFileException, OSError, KeyError, ValueError, TypeError, ParseError) as e:
            raise DosyaHatasi(f"xlsx açılamadı ({type(e).__name__})",
                              "dosya bozuk olabilir; Excel'de açıp yeniden kaydedin ya da şablonu baştan doldurun")
        try:
            return _sayfalari_denetle(wb, t, liste_denetimi)
        finally:
            wb.close()


def _sayfalari_denetle(wb, t: _Toplayici, liste_denetimi: str) -> dict:
    adlar = list(wb.sheetnames)
    veri_ad = next((a for a in adlar if a.strip().lower() == "data"), None)
    if veri_ad is None:
        raise DosyaHatasi(f"'Data' sayfası yok (sayfalar: {', '.join(adlar) or '-'})",
                          "Koçtaş'ın products-tr_TR şablonunu (Data/ReferenceData/Columns) başlıklara dokunmadan doldurun")
    satirlar = wb[veri_ad].iter_rows(values_only=True)
    r1, r2 = next(satirlar, None), next(satirlar, None)
    if r1 is None or r2 is None:
        raise DosyaHatasi("başlık satırları yok (R1 etiket, R2 kod bekleniyor)",
                          "şablonun ilk iki satırını silmeden doldurun")
    kodlar = [_metin(c) for c in r2]
    kolon: dict = {}
    for i, k in enumerate(kodlar):
        if k and k not in kolon:
            kolon[k] = i
    eksik = [k for k in ZORUNLU_ORTAK if k not in kolon]
    if eksik:
        r1_kodlar = {_metin(c) for c in r1}
        ipucu = (" (kod satırı 1. satırda görünüyor: şablonda R1=etiket, R2=kod olmalı)"
                 if any(k in r1_kodlar for k in ZORUNLU_ORTAK) else "")
        raise DosyaHatasi("şablon yapısı bozuk: 2. satırda zorunlu kolon kodu yok: " + ", ".join(eksik) + ipucu,
                          "Koçtaş şablonunun başlık satırlarına (R1 etiket, R2 kod) dokunmayın; veri R3'ten başlar")
    if not any(_metin(c) for c in r1):
        raise DosyaHatasi("1. satır (TR etiketler) boş", "şablonun etiket satırını silmeyin")


    listeler: dict = {}
    if liste_denetimi != "kapali":
        if "ReferenceData" in adlar:
            rws = wb["ReferenceData"].iter_rows(values_only=True)
            baslik = next(rws, ())
            kume = {i: set() for i, h in enumerate(baslik) if _metin(h) in kolon}
            adi = {i: _metin(baslik[i]) for i in kume}
            for r in rws:
                for i, k in kume.items():
                    if i < len(r):
                        v = _metin(r[i])
                        if v:
                            k.add(v)
            for i, k in kume.items():
                listeler.setdefault(adi[i], set()).update(k)
        else:
            t.genel_uyarilar.append("ReferenceData sayfası yok: marka/kategori liste denetimi yapılamadı")
        for kod, deger in VARSAYILAN_LISTELER.items():
            listeler.setdefault(kod, set(deger))
    else:
        t.genel_uyarilar.append("liste denetimi KAPALI (--liste-denetimi kapali)")

    zorunlu_kat = None
    if "Columns" in adlar:
        crows = wb["Columns"].iter_rows(values_only=True)
        ch = next(crows, ())
        kat_idx = {_metin(h): i for i, h in enumerate(ch)
                   if _metin(h) and _metin(h).lower() not in COLUMNS_SABIT_BASLIK}
        zorunlu_kat = {k: [] for k in kat_idx}
        for r in crows:
            kod = _metin(r[0]) if r else ""
            if not kod:
                continue
            for k, i in kat_idx.items():
                if i < len(r) and _metin(r[i]).upper() == "REQUIRED":
                    zorunlu_kat[k].append(kod)
    else:
        t.genel_uyarilar.append("Columns sayfası yok: kategoriye özel zorunlu alan denetimi yapılamadı")


    liste_kolonlari = [(k, kolon[k], listeler[k]) for k in listeler
                       if k in kolon and not (k == "category" and zorunlu_kat is not None)]
    liste_siniflari = "hata" if liste_denetimi == "hata" else "uyari"
    katla_onbellek: dict = {}

    def ipucu_bul(alan, deger, kume):
        anahtar = (alan, deger)
        if anahtar not in katla_onbellek:
            hedef = _katla(deger)
            katla_onbellek[anahtar] = next((x for x in kume if _katla(x) == hedef), None)
        return katla_onbellek[anahtar]

    def liste_ihlali(rn, alan, deger, kume):
        ip = ipucu_bul(alan, deger, kume)
        t.liste_disi[(alan, deger, ip)] += 1
        mesaj = f"'{deger[:60]}' izinli değerler listesinde yok" + (f" (yakın değer: '{ip}')" if ip else "")
        if liste_siniflari == "hata":
            t.hata(rn, alan, "LISTE", mesaj)
        else:
            t.uyari(rn, alan, "LISTE", mesaj)

    urunler: list = []
    kod_gordu: dict = {}
    ean_gordu: dict = {}
    kategori_say: Counter = Counter()
    marka_say: Counter = Counter()
    eksik_kolon_bildirildi: set = set()
    gtin_gecersiz = 0
    gtin_uzunluk = 0
    rn = 2

    def al(satir, ad):
        i = kolon.get(ad)
        return satir[i] if i is not None and i < len(satir) else None

    for satir in satirlar:
        rn += 1
        if not any(c is not None and _metin(c) for c in satir):
            continue
        kat = _metin(al(satir, "category"))
        kod = _metin(al(satir, "productIdentifier"))
        ean = _metin(al(satir, "ean"))
        marka = _metin(al(satir, "brand"))
        urunler.append({"satir": rn, "kod": kod, "ean": ean, "kategori": kat, "marka": marka})
        kategori_say[kat or "(boş)"] += 1
        marka_say[marka or "(boş)"] += 1


        for ad in ZORUNLU_ORTAK:
            if not _metin(al(satir, ad)):
                t.hata(rn, ad, "ZORUNLU", "zorunlu alan boş")


        if zorunlu_kat is not None and kat and liste_denetimi != "kapali":
            if kat not in zorunlu_kat:
                (t.hata if liste_siniflari == "hata" else t.uyari)(
                    rn, "category", "KATEGORI", f"'{kat[:80]}' şablonun kategori listesinde yok")
            else:
                for ad in zorunlu_kat[kat]:
                    if ad in ZORUNLU_ORTAK:
                        continue
                    if ad not in kolon:
                        if (kat, ad) not in eksik_kolon_bildirildi:
                            eksik_kolon_bildirildi.add((kat, ad))
                            t.hata(rn, ad, "KOLON_YOK", f"'{kat[:50]}' için zorunlu kolon şablonda yok")
                    elif not _metin(al(satir, ad)):
                        t.hata(rn, ad, "ZORUNLU_KATEGORI", f"'{kat[:50]}' kategorisinde zorunlu alan boş")


        for ad, i, kume in liste_kolonlari:
            v = _metin(satir[i]) if i < len(satir) else ""
            if not v or v in kume:
                continue
            if any(s in v for s in ("|", ";", ",")):
                parcalar = [p.strip() for p in re.split(r"[|;,]", v) if p.strip()]
                if parcalar and all(p in kume for p in parcalar):
                    continue
            liste_ihlali(rn, ad, v, kume)


        v = al(satir, "deci")
        if _metin(v):
            d = _ondalik(v)
            if d is None:
                t.hata(rn, "deci", "ONDALIK", f"sayı değil: '{_metin(v)[:30]}'")
            else:
                if d < 1:
                    t.hata(rn, "deci", "ASGARI", f"desi {d} < 1 (MCM-05004)")
                if _ondalik_basamak(d) > 4:
                    t.hata(rn, "deci", "ONDALIK", "4'ten fazla ondalık basamak (MCM-05009); yuvarlayın")
        v = al(satir, "packageCount")
        if _metin(v):
            d = _ondalik(v)
            if d is None or d != d.to_integral_value():
                t.hata(rn, "packageCount", "ONDALIK", f"tam sayı değil: '{_metin(v)[:30]}'")
            elif d < 1 or d > PAKET_AZAMI:
                t.hata(rn, "packageCount", "ARALIK", f"paket sayısı {d} (1..{PAKET_AZAMI} olmalı)")


        aciklama = _metin(al(satir, "description [tr]"))
        if len(aciklama) > ACIKLAMA_AZAMI:
            t.hata(rn, "description [tr]", "UZUNLUK",
                   f"{len(aciklama)} karakter > {ACIKLAMA_AZAMI} (MCM-05003); kısaltın")


        g1 = _metin(al(satir, "image_1"))
        if g1 and not re.match(r"^https?://", g1, re.I):
            t.hata(rn, "image_1", "BICIM", "http(s) görsel adresi değil")
        for ad in ["image_1"] + GORSEL_KOLONLARI:
            g = _metin(al(satir, ad))
            if not g:
                continue
            if not re.match(r"^https?://", g, re.I):
                if ad != "image_1":
                    t.uyari(rn, ad, "BICIM", "http(s) adresi değil")
            elif re.search(r"\s", g):
                t.uyari(rn, ad, "BICIM", "adreste boşluk var (%20 olarak kodlanmalı; görsel çekilemeyebilir)")


        if ean:
            if not _rakam(ean):
                t.hata(rn, "ean", "BICIM", f"EAN yalnız rakam olmalı: '{ean[:20]}'")
            else:
                if len(ean) not in (8, 12, 13, 14):
                    gtin_uzunluk += 1
                elif not _gtin_gecerli(ean):
                    gtin_gecersiz += 1
            if ean in ean_gordu:
                t.hata(rn, "ean", "TEKIL", f"EAN dosyada tekrar (ilk görüldüğü satır {ean_gordu[ean]})")
            else:
                ean_gordu[ean] = rn
        if kod:
            if kod in kod_gordu:
                t.hata(rn, "productIdentifier", "TEKIL", f"ürün kodu dosyada tekrar (ilk satır {kod_gordu[kod]})")
            else:
                kod_gordu[kod] = rn

    if not urunler:
        raise DosyaHatasi("veri satırı yok (3. satırdan itibaren ürün bulunamadı)",
                          "şablonun Data sayfasına en az bir ürün satırı yazın")
    if gtin_gecersiz:
        t.genel_uyarilar.append(f"{gtin_gecersiz} satırda EAN sağlama basamağı geçersiz (resmi GTIN olmayabilir; "
                                "Koçtaş kabul ediyorsa sorun değil)")
    if gtin_uzunluk:
        t.genel_uyarilar.append(f"{gtin_uzunluk} satırda EAN uzunluğu 8/12/13/14 dışında")
    if len(urunler) > KUCUK_DOSYA_UYARI_SATIR:
        t.genel_uyarilar.append(f"{len(urunler)} satır: Haziran'da 3.953 satır tek dosyada işlendi; daha büyük "
                                "dosya sınırı BİLİNMİYOR — bölmeyi düşünün")

    liste_disi = [{"alan": a, "deger": d, "adet": n, "yakin_deger": ip}
                  for (a, d, ip), n in t.liste_disi.most_common(15)]
    return {
        "urun_sayisi": len(urunler),
        "hatali_satir": len(t.hatali_satirlar),
        "hata_sayisi": t.hata_sayisi,
        "uyari_sayisi": t.uyari_sayisi + len(t.genel_uyarilar),
        "hata_dagilimi": dict(t.kod_say.most_common()),
        "alan_dagilimi": dict(t.alan_say.most_common(15)),
        "liste_disi_degerler": liste_disi,
        "ornek_hatalar": t.hatalar[:ORNEK_SINIRI],
        "ornek_uyarilar": t.uyarilar[:ORNEK_SINIRI // 2],
        "genel_uyarilar": t.genel_uyarilar,
        "kategoriler": dict(kategori_say.most_common(10)),
        "markalar": dict(marka_say.most_common(10)),
        "urunler": urunler,
        "tum_hatalar": t.hatalar,
        "tum_uyarilar": t.uyarilar,
    }


def _dogrulama_ozeti(dog: dict) -> dict:

    return {k: v for k, v in dog.items() if k not in ("urunler", "tum_hatalar", "tum_uyarilar")}


class _Yanit:
    __slots__ = ("kod", "govde", "metin", "basliklar", "hata", "gonderilmedi")

    def __init__(self, kod=None, govde=None, metin="", basliklar=None, hata=None, gonderilmedi=False):
        self.kod, self.govde, self.metin = kod, govde, metin
        self.basliklar, self.hata, self.gonderilmedi = basliklar or {}, hata, gonderilmedi


def _anahtar_al() -> str:

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from src.pazaryeri_yazici import kimlik_yukle
    try:
        kimlik = kimlik_yukle("KT")
    except (OSError, ValueError) as e:
        raise KimlikHatasi(f"Koçtaş API kimliği okunamadı ({type(e).__name__}): data/api_koctas_cred.json")
    anahtar = str((kimlik or {}).get("apiKey") or "").strip()
    if not anahtar:
        raise KimlikHatasi("data/api_koctas_cred.json içinde apiKey boş")
    _ANAHTAR["v"] = anahtar
    return anahtar


def _http(yontem: str, yol: str, *, params=None, files=None, zaman_asimi: float = ZAMAN_ASIMI_GET):

    import httpx
    basliklar = {"Authorization": _anahtar_al(), "Accept": "application/json"}
    return httpx.request(yontem, TABAN + yol, headers=basliklar, params=params, files=files,
                         timeout=zaman_asimi, follow_redirects=False)


def _aralik_bekle() -> None:
    if _SON_ISTEK["t"]:
        gecen = time.monotonic() - _SON_ISTEK["t"]
        if gecen < GET_ARALIK_SN:
            _uyku(GET_ARALIK_SN - gecen)
    _SON_ISTEK["t"] = time.monotonic()


def _cagri(yontem: str, yol: str, *, params=None, files=None, zaman_asimi: float = ZAMAN_ASIMI_GET) -> _Yanit:
    import httpx
    _aralik_bekle()
    try:
        r = _http(yontem, yol, params=params, files=files, zaman_asimi=zaman_asimi)
    except KimlikHatasi as e:
        return _Yanit(hata=str(e), gonderilmedi=True)
    except (httpx.ConnectError, httpx.ConnectTimeout) as e:
        return _Yanit(hata=_maskele(f"bağlantı kurulamadı ({type(e).__name__})"), gonderilmedi=True)
    except httpx.HTTPError as e:
        return _Yanit(hata=_maskele(f"ağ hatası ({type(e).__name__})"))
    metin = _maskele(r.text or "")
    govde = None
    if metin.strip():
        try:
            govde = json.loads(metin)
        except ValueError:
            govde = None
    return _Yanit(kod=r.status_code, govde=govde, metin=metin, basliklar=dict(r.headers or {}))


def _http_ozet(y: _Yanit, adim: str) -> tuple[str, str]:

    if y.kod is None:
        return (f"{adim}: {y.hata or 'yanıt yok'}",
                "ağ erişimini ve data/api_koctas_cred.json'u kontrol edip yeniden deneyin")
    if y.kod == 401:
        return (f"{adim}: API anahtarı reddedildi (401)",
                "Koçtaş/Mirakl panelinden API anahtarını yenileyip data/api_koctas_cred.json'a yazın")
    if y.kod == 403:
        return (f"{adim}: yetki yok (403)",
                "anahtara ürün içe aktarma rolü (ROLE_PARTNER_PRODUCT_WRITE ya da ROLE_SHOP_ADMIN) "
                "Koçtaş/Mirakl tarafında açtırılmalı; panel yolu henüz uygulanmadı")
    if y.kod == 429:
        bekle = y.basliklar.get("Retry-After") or y.basliklar.get("retry-after") or "?"
        return (f"{adim}: hız sınırı (429, Retry-After={bekle} sn)",
                "bekleyip elle yeniden çalıştırın (betik kendiliğinden yeniden denemez)")
    govde = (y.metin or "").strip().replace("\n", " ")[:300]
    return (f"{adim}: HTTP {y.kod}" + (f" — {govde}" if govde else ""),
            "yanıt metnine göre isteği/dosyayı düzeltin")


def _liste_cikar(govde, anahtarlar=("data", "imports", "items", "results", "products")) -> list:
    if isinstance(govde, list):
        return [x for x in govde if isinstance(x, dict)]
    if isinstance(govde, dict):
        for k in anahtarlar:
            if isinstance(govde.get(k), list):
                return [x for x in govde[k] if isinstance(x, dict)]
        for v in govde.values():
            if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
                return v
    return []


TARIH_ANAHTARLARI = ("date_created", "created_date", "dateCreated", "date", "import_date", "last_updated")


def _import_ozeti(e: dict) -> dict:
    tarih = next((e[k] for k in TARIH_ANAHTARLARI if e.get(k)), None)
    return {"import_id": e.get("import_id", e.get("id")),
            "durum": e.get("import_status", e.get("status")),
            "tarih": tarih,
            "_epoch": _tarih_epoch(tarih)}


def _iz_oku() -> tuple[dict, str | None]:
    try:
        metin = IZ_DOSYASI.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, None
    except OSError as e:
        return {}, f"yükleme izi okunamadı ({type(e).__name__})"
    try:
        d = json.loads(metin)
    except ValueError:
        return {}, "yükleme izi bozuk (JSON değil)"
    if not isinstance(d, dict):
        return {}, "yükleme izi beklenen biçimde değil"
    return d, None


def _iz_yaz(d: dict) -> None:
    try:
        IZ_DOSYASI.parent.mkdir(parents=True, exist_ok=True)
        gecici = IZ_DOSYASI.with_name(IZ_DOSYASI.name + ".tmp")
        gecici.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(gecici, IZ_DOSYASI)
    except OSError as e:
        raise IzHatasi(f"yükleme izi yazılamadı ({type(e).__name__}): {_gorece(IZ_DOSYASI)}")


def _iz_kaydet(onceki: dict, kayit: dict) -> None:
    gecmis = [g for g in (onceki.get("gecmis") or []) if isinstance(g, dict)]
    gecmis = [g for g in gecmis if g.get("epoch") != kayit.get("epoch")] + [kayit]
    _iz_yaz({**kayit, "gecmis": gecmis[-IZ_GECMIS_AZAMI:]})


def _iz_geri_al(onceki: dict) -> None:
    if onceki:
        _iz_yaz(onceki)
    else:
        try:
            IZ_DOSYASI.unlink()
        except FileNotFoundError:
            return
        except OSError as e:
            raise IzHatasi(f"yükleme izi silinemedi ({type(e).__name__})")


def _yerel_engeller(iz: dict, iz_uyari: str | None, sha: str, simdi: float, ayni_onay: bool) -> tuple[list, dict]:
    engeller: list = []
    sinir = {"son_yukleme": iz.get("zaman"), "son_import_id": iz.get("import_id"),
             "pencere_sn": SINIR_SN, "kalan_sn": 0}
    if iz_uyari:
        engeller.append({"kod": "IZ_BOZUK", "gecici": False,
                         "mesaj": iz_uyari + " — çift gönderim kilidi güvenilmez",
                         "ne": f"{_gorece(IZ_DOSYASI)} dosyasını kontrol edin; son yükleme için --sonuc ile P51 geçmişine bakın"})
    epoch = iz.get("epoch")
    if isinstance(epoch, (int, float)) and iz.get("durum") != "gonderilmedi":
        kalan = SINIR_SN - (simdi - float(epoch))
        if kalan > 0:
            sinir["kalan_sn"] = int(math.ceil(kalan))
            engeller.append({"kod": "SINIR_15DK", "gecici": True,
                             "mesaj": f"P41 en çok 15 dakikada 1: son yüklemeden bu yana süre dolmadı "
                                      f"(kalan ≈ {int(math.ceil(kalan))} sn)",
                             "ne": f"{int(math.ceil(kalan))} sn sonra yeniden çalıştırın (önerilen: saatte 1)"})
    if not ayni_onay:
        for g in [iz] + [x for x in (iz.get("gecmis") or []) if isinstance(x, dict)]:
            if g.get("sha256") == sha and g.get("durum") in BLOKLAYAN_IZ_DURUMLARI:
                engeller.append({"kod": "AYNI_DOSYA", "gecici": False,
                                 "mesaj": f"bu dosya daha önce gönderildi (import_id={g.get('import_id')}, "
                                          f"{g.get('zaman')}, durum={g.get('durum')})",
                                 "ne": "yinelenen ürün yaratmamak için --sonuc --id ile sonucu izleyin; bilerek "
                                       "yeniden göndermek için --ayni-dosya-onay"})
                break
    return engeller, sinir


def _magaza_durumu() -> tuple[dict, _Yanit]:
    y = _cagri("GET", "/account")
    ozet: dict = {"adim": "A01 GET /api/account", "http": y.kod}
    if y.kod == 200 and isinstance(y.govde, dict):
        ozet["shop_state"] = y.govde.get("shop_state")
        if y.govde.get("suspension_type"):
            ozet["suspension_type"] = y.govde.get("suspension_type")
    elif y.kod is None:
        ozet["hata"] = y.hata
    return ozet, y


def _import_gecmisi() -> tuple[dict, _Yanit, list]:
    y = _cagri("GET", "/products/imports", params={"sort": "dateCreated", "order": "desc", "max": 10})
    if y.kod == 400:
        y = _cagri("GET", "/products/imports")
    ozet: dict = {"adim": "P51 GET /api/products/imports", "http": y.kod}
    kayitlar: list = []
    if y.kod == 200:
        ham = _liste_cikar(y.govde)
        kayitlar = sorted((_import_ozeti(e) for e in ham), key=lambda x: x["_epoch"] or 0, reverse=True)
        ozet["kayit_sayisi"] = len(kayitlar)
        ozet["son_importlar"] = [{k: v for k, v in e.items() if k != "_epoch"} for e in kayitlar[:5]]
        if not kayitlar and y.metin.strip():
            ozet["ham_ornek"] = y.metin[:300]
    elif y.kod is None:
        ozet["hata"] = y.hata
    return ozet, y, kayitlar


def _ean_cakisma(eanlar: list, azami: int, kod_ean: dict) -> dict:
    sorgu = eanlar[:azami] if azami > 0 else []
    ozet: dict = {"adim": "P31 GET /api/products?product_references=EAN|…", "toplam_ean": len(eanlar),
                  "sorgulanan_ean": len(sorgu), "sorgulanmayan": len(eanlar) - len(sorgu), "istek": 0,
                  "durum": "tamam", "cakisan": [], "cakisan_sayisi": 0, "eslesmeyen_katalog_urunu": 0,
                  "uyarilar": []}
    if azami <= 0:
        ozet["durum"] = "kapali"
        ozet["uyarilar"].append("EAN çakışma sorgusu KAPALI (--ean-azami 0)")
        return ozet
    cakisan: list = []
    eslesmeyen = 0
    for i in range(0, len(sorgu), EAN_PARCA):
        parca = sorgu[i:i + EAN_PARCA]
        kume = set(parca)
        y = _cagri("GET", "/products", params={"product_references": ",".join("EAN|" + e for e in parca)})
        ozet["istek"] += 1
        if y.kod in (204, 404):
            if y.kod == 404:
                ozet["uyarilar"].append("P31 404 döndü: eşleşme yok varsayıldı (canlı ilk denemede doğrulayın)")
            continue
        if y.kod != 200:
            neden, ne = _http_ozet(y, "P31")
            ozet["durum"] = "yetkisiz" if y.kod == 403 else "eksik"
            ozet["hata"] = neden
            ozet["ne_yapmali"] = ne
            break
        urunler = _liste_cikar(y.govde, ("products", "data", "items"))
        toplam = y.govde.get("total_count") if isinstance(y.govde, dict) else None
        if isinstance(toplam, int) and toplam > len(urunler):
            ozet["uyarilar"].append(f"P31 yanıtı sayfalı ({len(urunler)}/{toplam}); çakışma listesi eksik olabilir")
            ozet["durum"] = "eksik"
        for p in urunler:
            refs = p.get("product_references") or p.get("references") or []
            eslesen = sorted({_metin(r.get("reference")) for r in refs if isinstance(r, dict)
                              and str(r.get("reference_type", "EAN")).upper() == "EAN"
                              and _metin(r.get("reference")) in kume})
            katalog = {"product_sku": p.get("product_sku"), "urun_adi": _metin(p.get("product_title"))[:80],
                       "category_code": p.get("category_code")}
            if not eslesen:
                eslesmeyen += 1
                continue
            for e in eslesen:
                cakisan.append({"ean": e, "urun_kodu": kod_ean.get(e), "katalogdaki_urun": katalog})
    ozet["cakisan_sayisi"] = len(cakisan)
    ozet["cakisan"] = cakisan[:50]
    ozet["eslesmeyen_katalog_urunu"] = eslesmeyen
    if ozet["sorgulanmayan"] and ozet["durum"] == "tamam":
        ozet["durum"] = "eksik"
        ozet["uyarilar"].append(f"{ozet['sorgulanmayan']} EAN sorgulanmadı (--ean-azami {azami}); artırın")
    return ozet


def _on_kontrol(urunler: list, ean_azami: int, cakisma_yok_say: bool, simdi: float) -> dict:

    engeller: list = []
    uyarilar: list = []
    api: dict = {}

    magaza, y = _magaza_durumu()
    api["magaza"] = magaza
    if y.kod is None or y.kod == 401:
        neden, ne = _http_ozet(y, "A01")
        engeller.append({"kod": "KIMLIK" if y.kod == 401 else "AG", "gecici": False, "mesaj": neden, "ne": ne})
        return {"api": api, "engeller": engeller, "uyarilar": uyarilar}
    if y.kod != 200:
        uyarilar.append(f"A01 mağaza durumu okunamadı (HTTP {y.kod}); anahtarda hesap okuma rolü olmayabilir")
    elif magaza.get("shop_state") and str(magaza["shop_state"]).upper() != "OPEN":
        uyarilar.append(f"mağaza durumu {magaza['shop_state']} (OPEN değil): kapalıyken ürün içe aktarmanın "
                        "çalışıp çalışmadığı BİLİNMİYOR")

    gecmis, y, kayitlar = _import_gecmisi()
    api["yetki"] = gecmis
    if y.kod != 200:
        neden, ne = _http_ozet(y, "P51")
        engeller.append({"kod": "YETKI" if y.kod in (401, 403) else "DOGRULANAMADI", "gecici": False,
                         "mesaj": "ürün içe aktarma yetkisi doğrulanamadı — " + neden, "ne": ne})
    else:
        son = max((e["_epoch"] for e in kayitlar if e["_epoch"]), default=None)
        if son is not None and simdi - son < SINIR_SN:
            kalan = int(math.ceil(SINIR_SN - (simdi - son)))
            engeller.append({"kod": "SINIR_15DK_PANEL", "gecici": True,
                             "mesaj": f"Koçtaş geçmişinde 15 dk içinde başlatılmış bir içe aktarma var "
                                      f"(kalan ≈ {kalan} sn)",
                             "ne": f"{kalan} sn sonra yeniden çalıştırın"})

    kod_ean = {u["ean"]: u["kod"] for u in urunler if u["ean"]}
    eanlar = list(dict.fromkeys(u["ean"] for u in urunler if _rakam(u["ean"])))
    ean = _ean_cakisma(eanlar, ean_azami, kod_ean)
    api["ean_cakisma"] = ean
    uyarilar.extend(ean.get("uyarilar") or [])
    if ean["durum"] in ("yetkisiz", "eksik"):
        e = {"kod": "EAN_DOGRULANAMADI", "gecici": False,
             "mesaj": "EAN çakışma sorgusu tamamlanamadı: " + (ean.get("hata") or "kısmi sonuç"),
             "ne": "P31 okuma yetkisini/yanıtı kontrol edin ya da riski bilerek --cakisma-yok-say verin"}
        (uyarilar.append(e["mesaj"]) if cakisma_yok_say else engeller.append(e))
    if ean["cakisan_sayisi"] or ean["eslesmeyen_katalog_urunu"]:
        n = ean["cakisan_sayisi"] + ean["eslesmeyen_katalog_urunu"]
        e = {"kod": "EAN_CAKISMA", "gecici": False,
             "mesaj": f"{n} EAN Koçtaş kataloğunda zaten var (sonuc.api.ean_cakisma.cakisan)",
             "ne": "çakışan satırları dosyadan çıkarın; mevcut ürünü bilerek güncelliyorsanız --cakisma-yok-say"}
        (uyarilar.append(e["mesaj"]) if cakisma_yok_say else engeller.append(e))
    return {"api": api, "engeller": engeller, "uyarilar": uyarilar}


def _dosya_bilgisi(ad: str, ham: bytes, sha: str, dog: dict) -> dict:
    return {"ad": ad, "bayt": len(ham), "sha256": sha, "urun_sayisi": dog["urun_sayisi"],
            "kategoriler": dog["kategoriler"], "markalar": dog["markalar"]}


def _engel_ozeti(engeller: list) -> tuple[str, str]:
    mesaj = "; ".join(e["mesaj"] for e in engeller)
    ne = " | ".join(dict.fromkeys(e["ne"] for e in engeller if e.get("ne")))
    return mesaj, ne


def _yukle_modu(arg: dict) -> tuple[dict, int]:
    uygula = bool(arg.get("uygula"))
    yol = Path(arg["dosya"])
    try:
        ham, ad = _dosya_oku(yol)
        sha = hashlib.sha256(ham).hexdigest()
        dog = xlsx_dogrula(ham, arg.get("liste_denetimi", "hata"))
    except DosyaHatasi as e:
        return _cikti("hata", f"Dosya reddedildi: {e.mesaj}. Yükleme YAPILMADI.", hata=e.ne_yapmali), e.cikis
    dosya = _dosya_bilgisi(ad, ham, sha, dog)
    rapor = arg.get("rapor_dosyasi")
    if rapor:
        try:
            Path(rapor).write_text(json.dumps({"hatalar": dog["tum_hatalar"], "uyarilar": dog["tum_uyarilar"],
                                               "ozet": _dogrulama_ozeti(dog)}, ensure_ascii=False, indent=1),
                                   encoding="utf-8")
        except OSError as e:
            dog["genel_uyarilar"].append(f"rapor dosyası yazılamadı ({type(e).__name__})")
    ozet = _dogrulama_ozeti(dog)
    if dog["hata_sayisi"]:
        return _cikti("hata",
                      f"Dosya doğrulaması başarısız: {dog['hata_sayisi']} hata ({dog['hatali_satir']} satır, "
                      f"{dog['urun_sayisi']} üründen). Yükleme YAPILMADI.",
                      sonuc={"dosya": dosya, "dogrulama": ozet},
                      hata="Hataları düzeltip şablonu yeniden doldurun (örnekler sonuc.dogrulama.ornek_hatalar; "
                           "tümü için --rapor-dosyasi <yol.json>)"), 2

    simdi = _simdi()
    iz, iz_uyari = _iz_oku()
    yerel, sinir = _yerel_engeller(iz, iz_uyari, sha, simdi, bool(arg.get("ayni_dosya_onay")))
    ok = _on_kontrol(dog["urunler"], int(arg.get("ean_azami", EAN_AZAMI_VARSAYILAN)),
                     bool(arg.get("cakisma_yok_say")), simdi)
    engeller = yerel + ok["engeller"]
    uyarilar = list(dog["genel_uyarilar"]) + ok["uyarilar"]
    sonuc = {"dosya": dosya, "dogrulama": ozet, "api": ok["api"], "sinir": sinir,
             "uyarilar": uyarilar, "engeller": [{k: e[k] for k in ("kod", "mesaj", "gecici")} for e in engeller],
             "gonderilecek": {"yontem": "POST", "yol": "/api/products/imports", "operator_format": OPERATOR_FORMAT,
                              "conversion_type": CONVERSION_TYPE, "urun_satiri": dog["urun_sayisi"]}}

    kalici = [e for e in engeller if not e["gecici"]]
    if uygula:
        if engeller:
            mesaj, ne = _engel_ozeti(engeller)
            return _cikti("hata", f"Yükleme YAPILMADI: {mesaj}", sonuc=sonuc, hata=ne), 1
        return _gonder(ham, ad, sha, dog, iz, sonuc, simdi)


    if kalici:
        mesaj, ne = _engel_ozeti(kalici)
        return _cikti("hata", f"Kuru çalıştırma: --uygula şu an REDDEDİLİR: {mesaj}", sonuc=sonuc, hata=ne), 1
    bekle = [e for e in engeller if e["gecici"]]
    ek = (" Dikkat: " + "; ".join(e["mesaj"] for e in bekle) + ".") if bekle else ""
    return _cikti("kuru", f"Kuru çalıştırma tamam: {dog['urun_sayisi']} ürün satırı doğrulandı, yalnız GET atıldı "
                          f"(A01/P51/P31); hiçbir ürün oluşmadı. Gerçek yükleme için --uygula.{ek}",
                  sonuc=sonuc), 0


def _gonder(ham: bytes, ad: str, sha: str, dog: dict, onceki: dict, sonuc: dict, simdi: float) -> tuple[dict, int]:

    simdi = _simdi()
    kayit = {"zaman": _iso(simdi), "epoch": simdi, "durum": "gonderiliyor", "import_id": None,
             "dosya": ad, "sha256": sha, "urun_sayisi": dog["urun_sayisi"]}
    try:
        _iz_kaydet(onceki, kayit)
    except IzHatasi as e:
        return _cikti("hata", f"Yükleme YAPILMADI: {e}", sonuc=sonuc,
                      hata="data/urun_yukleme dizinine yazma iznini kontrol edin"), 1

    dosyalar = {"file": (ad, ham, XLSX_MIME),
                "operator_format": (None, json.dumps(OPERATOR_FORMAT).encode(), "application/json"),
                "conversion_type": (None, json.dumps(CONVERSION_TYPE).encode(), "application/json")}
    _GONDERIM["d"] = None
    y = _cagri("POST", "/products/imports", files=dosyalar, zaman_asimi=ZAMAN_ASIMI_POST)

    def iz_guncelle(**ek):
        try:
            _iz_kaydet(onceki, {**kayit, **ek})
        except IzHatasi as e:
            return str(e)
        return None

    if y.gonderilmedi:
        _GONDERIM["d"] = False
        try:
            _iz_geri_al(onceki)
        except IzHatasi:
            iz_guncelle(durum="gonderilmedi")
        neden, ne = _http_ozet(y, "P41")
        return _cikti("hata", f"Yükleme GÖNDERİLMEDİ (istek karşıya ulaşmadı): {neden}", sonuc=sonuc, hata=ne), 1

    if y.kod in (200, 201, 202):
        govde = y.govde if isinstance(y.govde, dict) else {}
        imp = govde.get("import_id")
        konum = y.basliklar.get("Location") or y.basliklar.get("location") or ""
        if imp is None:
            m = re.search(r"/imports/(\d+)", konum)
            imp = int(m.group(1)) if m else None
        if imp is not None:
            _GONDERIM["d"] = True
            uyari_iz = iz_guncelle(durum="kabul", import_id=imp)
            sonuc["yukleme"] = {"import_id": imp, "http": y.kod, "durum_adresi": konum or None,
                                "izleme": f"python -X utf8 scripts/koctas_urun_yukle.py --sonuc --id {imp}",
                                "sonraki_yukleme_en_erken": _iso(simdi + SINIR_SN),
                                "izleme_en_erken_sn": 60}
            if uyari_iz:
                sonuc["uyarilar"].append(uyari_iz + f" — import_id={imp} not edin")
            return _cikti("bekliyor", f"Yükleme kabul edildi (import_id={imp}): {dog['urun_sayisi']} ürün satırı Koçtaş "
                                      f"içe aktarma kuyruğunda; işlem sonucu henüz doğrulanmadı. ~1 dk sonra --sonuc --id {imp} "
                                      "ile izleyin; AYNI dosyayı TEKRAR göndermeyin.", yukleme_id=imp, sonuc=sonuc), 0
        iz_guncelle(durum="belirsiz")
        return _cikti("hata", f"P41 {y.kod} döndü ama import_id yok. Yükleme KABUL EDİLMİŞ OLABİLİR.",
                      sonuc=sonuc,
                      hata="YENİDEN GÖNDERMEYİN; --sonuc ile P51 geçmişinden yeni import kaydını kontrol edin"), 1

    neden, ne = _http_ozet(y, "P41")
    if y.kod is None or not (400 <= y.kod < 500):
        iz_guncelle(durum="belirsiz")
        return _cikti("hata", f"Yükleme sonucu BELİRSİZ: {neden}. Kayıt oluşmuş olabilir.", sonuc=sonuc,
                      hata="YENİDEN GÖNDERMEYİN; önce --sonuc ile P51 geçmişini kontrol edin"), 1
    _GONDERIM["d"] = False
    iz_guncelle(durum="reddedildi")
    return _cikti("hata", f"Yükleme reddedildi: {neden}", sonuc=sonuc, hata=ne), 1


def _csv_ayristir(metin: str) -> tuple[list, list]:
    metin = (metin or "").lstrip("﻿")
    satirlar = [s for s in metin.splitlines() if s.strip()]
    if not satirlar:
        return [], []
    ayirac = ";" if satirlar[0].count(";") >= satirlar[0].count(",") else ","
    okuyucu = list(csv.reader(io.StringIO("\n".join(satirlar)), delimiter=ayirac))
    return [b.strip().lower() for b in okuyucu[0]], okuyucu[1:]


def _rapor_ozeti(y: _Yanit, adim: str) -> dict:
    if y.kod != 200:
        neden, ne = _http_ozet(y, adim)
        return {"adim": adim, "http": y.kod, "hata": neden, "ne_yapmali": ne}
    baslik, satirlar = _csv_ayristir(y.metin)
    ozet: dict = {"adim": adim, "http": 200, "satir_sayisi": len(satirlar), "kolonlar": baslik}
    kod_i = next((i for i, b in enumerate(baslik) if b in ("error-code", "error_code")), None)
    if kod_i is not None:
        ozet["hata_kodlari"] = dict(Counter(r[kod_i] for r in satirlar if len(r) > kod_i).most_common(10))
    ozet["ornek"] = [dict(zip(baslik, [h[:120] for h in r])) for r in satirlar[:20]] if baslik else []
    return ozet


def _kimlik_cikar(item: dict) -> str:
    for k in ("provider_unique_identifier", "product_id", "id"):
        if item.get(k):
            return str(item[k])
    for u in item.get("unique_identifiers") or []:
        if isinstance(u, dict) and u.get("value"):
            return str(u["value"])
    return ""


def _urun_durumu(kodlar: list) -> dict:
    sorgu = kodlar[:CM11_AZAMI]
    y = _cagri("GET", "/mcm/products/sources/status/export", params={"provider_unique_identifier": sorgu})
    ozet: dict = {"adim": "CM11 GET /api/mcm/products/sources/status/export", "http": y.kod,
                  "sorgulanan_kod": len(sorgu), "sorgulanmayan": len(kodlar) - len(sorgu)}
    if y.kod == 204:
        ozet["durum"] = "veri_yok"
        return ozet
    if y.kod != 200:
        ozet["hata"], ozet["ne_yapmali"] = _http_ozet(y, "CM11")
        return ozet
    ogeler = _liste_cikar(y.govde, ("data", "products", "items", "results"))
    if not ogeler and isinstance(y.govde, dict):
        ogeler = [y.govde]
    durumlar: Counter = Counter()
    urunler = []
    for o in ogeler:
        hatalar = [h for h in (o.get("errors") or []) if isinstance(h, dict)]
        durum = o.get("status") or o.get("product_status") or ("HATALI" if hatalar else None)
        durumlar[str(durum)] += 1
        urunler.append({"kod": _kimlik_cikar(o), "durum": durum,
                        "hatalar": [{"kod": h.get("code"), "mesaj": _metin(h.get("message"))[:160],
                                     "neden": _metin((h.get("rejection_details") or {}).get("reason_label"))[:100]}
                                    for h in hatalar[:3]]})
    ozet["durum_dagilimi"] = dict(durumlar)
    ozet["urunler"] = urunler[:50]
    if not urunler:
        ozet["ham_ornek"] = y.metin[:300]
    return ozet


def _sonuc_modu(arg: dict) -> tuple[dict, int]:
    import_id = arg.get("id")
    _GONDERIM["d"] = None if import_id is not None else False
    kodlar: list = list(arg.get("kodlar") or [])
    if arg.get("dosya"):
        try:
            ham, _ad = _dosya_oku(Path(arg["dosya"]))
            kodlar += [u["kod"] for u in xlsx_dogrula(ham, "kapali")["urunler"] if u["kod"]]
        except DosyaHatasi as e:
            return _cikti("hata", f"Dosya okunamadı: {e.mesaj}", hata=e.ne_yapmali), e.cikis
    kodlar = list(dict.fromkeys(kodlar))
    iz, iz_uyari = _iz_oku()

    if import_id is None:
        gecmis, y, kayitlar = _import_gecmisi()
        if y.kod != 200:
            neden, ne = _http_ozet(y, "P51")
            return _cikti("hata", f"İçe aktarma geçmişi okunamadı: {neden}", sonuc={"api": gecmis}, hata=ne), 1
        yerel = {k: iz.get(k) for k in ("zaman", "durum", "import_id", "dosya", "sha256", "urun_sayisi")} if iz else None
        sonuc: dict = {"yerel_iz": yerel, "p51": gecmis}
        if iz_uyari:
            sonuc["uyari"] = iz_uyari
        if kodlar:
            sonuc["urun_durumu"] = _urun_durumu(kodlar)
        return _cikti("ok", f"{gecmis.get('kayit_sayisi', 0)} içe aktarma kaydı okundu (en yeni "
                            f"{len(gecmis.get('son_importlar') or [])} özetlendi). Ayrıntı: --sonuc --id <import_id>.",
                      yukleme_id=iz.get("import_id") if iz else None, sonuc=sonuc), 0

    y = _cagri("GET", f"/products/imports/{import_id}")
    if y.kod == 404:
        return _cikti("hata", f"import_id={import_id} bulunamadı (404)",
                      hata="numarayı kontrol edin; --sonuc (id'siz) ile geçmişe bakın"), 1
    if y.kod != 200 or not isinstance(y.govde, dict):
        neden, ne = _http_ozet(y, "P42")
        return _cikti("hata", f"İçe aktarma durumu okunamadı: {neden}", yukleme_id=import_id, hata=ne), 1
    d = y.govde
    _GONDERIM["d"] = True
    st = str(d.get("import_status") or d.get("status") or "").upper()
    sayaclar = d.get("integration_details") if isinstance(d.get("integration_details"), dict) else {}
    kotu = sum(int(sayaclar.get(k) or 0) for k in (
        "rejected_products", "invalid_products", "products_with_wrong_identifiers", "products_not_accepted_in_time",
        "products_not_synchronized_in_time", "products_with_synchronization_issues"))
    donusum_hata = int(d.get("transform_lines_in_error") or 0)
    iyi = sayaclar.get("products_successfully_synchronized")
    alanlar = {k: (v[:200] if isinstance(v, str) else v) for k, v in d.items()
               if isinstance(v, (str, int, float, bool)) or v is None}
    sonuc = {"import_id": import_id, "import_durumu": st, "alanlar": alanlar, "sayaclar": sayaclar,
             "basarili_urun": iyi, "sorunlu_urun": kotu, "donusum_hatali_satir": donusum_hata}
    if d.get("has_error_report"):
        sonuc["hata_raporu"] = _rapor_ozeti(_cagri("GET", f"/products/imports/{import_id}/error_report"),
                                           "P44 error_report")
    if d.get("has_new_product_report"):
        sonuc["eklenen_raporu"] = _rapor_ozeti(_cagri("GET", f"/products/imports/{import_id}/new_product_report"),
                                              "P45 new_product_report")
    if kodlar:
        sonuc["urun_durumu"] = _urun_durumu(kodlar)

    if "FAILED" in st or st == "CANCELLED":
        return _cikti("hata", f"İçe aktarma BAŞARISIZ/İPTAL (import_id={import_id}, {st}).",
                      yukleme_id=import_id, sonuc=sonuc,
                      hata="sonuc.hata_raporu / --sonuc ile P44 ve P47 raporlarına bakın; düzeltilen dosya "
                           "15 dk sonra yeni yükleme olarak gönderilir"), 1
    if st == "COMPLETE":
        if kotu or donusum_hata:
            return _cikti("hata", f"İçe aktarma tamamlandı ama sorunlu: {iyi if iyi is not None else '?'} ürün "
                                  f"başarılı, {kotu} ürün reddedildi/entegre edilemedi, {donusum_hata} dönüşüm "
                                  f"satır hatası (import_id={import_id}).",
                          yukleme_id=import_id, sonuc=sonuc,
                          hata="sonuc.hata_raporu'ndaki satırları düzeltip YALNIZ hatalı ürünleri yeni dosyayla gönderin"), 1
        return _cikti("ok", f"İçe aktarma tamamlandı (import_id={import_id}): {iyi if iyi is not None else '?'} ürün "
                            "başarıyla entegre edildi. Ürün canlılığı için --kod/dosya ile CM11 durumuna bakın.",
                      yukleme_id=import_id, sonuc=sonuc), 0
    return _cikti("bekliyor", f"İçe aktarma sürüyor (import_id={import_id}, {st or 'durum yok'}). "
                              "En erken 1 dk sonra yeniden sorgulayın.", yukleme_id=import_id, sonuc=sonuc), 0


class _Ayristirici(argparse.ArgumentParser):
    def error(self, message):
        _yaz(_cikti("hata", "Geçersiz argüman", hata=message))
        raise SystemExit(2)


def calistir(arg: dict) -> tuple[dict, int]:

    if arg.get("sonuc"):
        return _sonuc_modu(arg)
    return _yukle_modu(arg)


def main(argv=None) -> int:
    ap = _Ayristirici(prog="koctas_urun_yukle.py", description=__doc__,
                      formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dosya", nargs="?", help="doldurulmuş Koçtaş kategori şablonu (.xlsx)")
    ap.add_argument("--uygula", action="store_true",
                    help="GERÇEK yükleme (varsayılan kuru çalıştırma). Otomatik yeniden deneme yoktur")
    ap.add_argument("--sonuc", action="store_true",
                    help="yükleme sonucunu oku (P51 geçmişi; --id ile P42/P44/P45)")
    ap.add_argument("--id", dest="import_id", help="--sonuc ile: içe aktarma numarası (import_id)")
    ap.add_argument("--kod", help="--sonuc ile: ürün durumu (CM11) için virgülle ayrılmış ürün kodları")
    ap.add_argument("--ean-azami", type=int, default=EAN_AZAMI_VARSAYILAN,
                    help=f"EAN çakışma sorgusunda en çok EAN (varsayılan {EAN_AZAMI_VARSAYILAN}; istek başına "
                         f"{EAN_PARCA}); 0 = sorguyu kapat (riskli)")
    ap.add_argument("--cakisma-yok-say", action="store_true",
                    help="katalogda var olan EAN'lar için engeli kaldır (bilerek güncelleme)")
    ap.add_argument("--ayni-dosya-onay", action="store_true",
                    help="daha önce gönderilmiş aynı dosyayı bilerek yeniden gönder")
    ap.add_argument("--liste-denetimi", choices=("hata", "uyari", "kapali"), default="hata",
                    help="ReferenceData liste/kategori ihlalleri: hata (varsayılan) | uyari | kapali")
    ap.add_argument("--rapor-dosyasi", help="tüm satır hatalarını bu JSON dosyasına yaz")
    _GONDERIM["d"] = False
    try:
        a = ap.parse_args(argv)
        if a.import_id is not None and not a.sonuc:
            ap.error("--id yalnız --sonuc ile kullanılır")
        if a.sonuc and a.uygula:
            ap.error("--sonuc ile --uygula birlikte kullanılamaz")
        if a.import_id is not None and not (a.import_id.isascii() and a.import_id.isdigit()):
            ap.error("--id sayı olmalı (import_id)")
        if not a.sonuc and not a.dosya:
            ap.error("dosya gerekli (ya da --sonuc)")
        if a.ean_azami < 0:
            ap.error("--ean-azami negatif olamaz")
    except SystemExit as e:
        return int(e.code or 0)

    arg = {"dosya": a.dosya, "uygula": a.uygula, "sonuc": a.sonuc,
           "id": int(a.import_id) if a.import_id is not None else None,
           "kodlar": [k for k in re.split(r"[,\s]+", a.kod or "") if k],
           "ean_azami": a.ean_azami, "cakisma_yok_say": a.cakisma_yok_say,
           "ayni_dosya_onay": a.ayni_dosya_onay, "liste_denetimi": a.liste_denetimi,
           "rapor_dosyasi": a.rapor_dosyasi}
    try:
        cikti, kod = calistir(arg)
    except Exception as e:
        cikti = _cikti("hata", f"Beklenmeyen hata: {type(e).__name__}: {str(e)[:200]}",
                       hata="çıktıyı olduğu gibi geliştiriciye iletin; hiçbir yükleme tamamlandı varsayılmasın "
                            "(--sonuc ile P51 geçmişini kontrol edin)")
        kod = 1
    _yaz(cikti)
    return kod


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
