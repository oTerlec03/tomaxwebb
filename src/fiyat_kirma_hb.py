from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from src.hata_log import sessiz as _sessiz
from src.pazaryeri_yazici.taban import TekrarKilidi, YaziciHatasi

ROOT = Path(__file__).resolve().parent.parent
VERI_DIZIN = ROOT / "data"
PILOT_DOSYA = "fiyat_kirma_hb_pilot.json"
PAUSE_DOSYA = "hb_pause.flag"
PILOT_GUNLUK = 3
PILOT_DENEME = 4
PILOT_BEKLE_SN = 0.05
KAPILAR = ("kapali", "pilot", "acik")
ISLEM_TIPI = "fiyat-kirma-hb"
BEKLE_SN_VARSAYILAN = 90.0
ARALIK_SN_VARSAYILAN = 3.0
KUYRUK_BEKLE_SN = 120.0
MESAJ_KAPALI = "HB fiyat yazma henüz açılmadı (pilot onayı bekliyor)"
MESAJ_PAUSE = "HB trafiği güvenlik nedeniyle duraklatıldı (data/hb_pause.flag)"

_HB_SKU_DESEN = re.compile(r"^HB[A-Z0-9]{3,40}$")
_MERCHANT_SKU_DESEN = re.compile(r"^[A-Za-z0-9._\-/]{1,100}$")

_YAZMA_KILIT = threading.Lock()
_YAZICI_KILIT = threading.Lock()
_YAZICI: dict = {"v": None}


HATA_TR = {
    "ProductNotFound": "HB bu satıcı stok kodunu tanımıyor (ProductNotFound)",
    "ListingNotFound": "HB listing bulunamadı (ListingNotFound)",
    "InvalidPrice": "HB fiyatı geçersiz saydı (InvalidPrice)",
    "MinLock": "HB fiyat kilidi: fiyat izin verilen ALT sınırın altında (MinLock)",
    "MaxLock": "HB fiyat kilidi: fiyat izin verilen ÜST sınırın üstünde (MaxLock)",
    "PriceIncreaseDisabled": "HB bu üründe fiyat artışına izin vermiyor (PriceIncreaseDisabled)",
    "Locked": "HB listing kilitli (Locked)",
    "Frozen": "HB listing dondurulmuş (Frozen)",
}


def _sonuc(status: str, mesaj: str, *, is_id=None, yeni_fiyat=None, dogrulandi=None, **ek) -> dict:
    d = {"status": status, "mesaj": mesaj, "is_id": is_id, "yeni_fiyat": yeni_fiyat,
         "dogrulandi": dogrulandi}
    d.update(ek)
    return d


def _kapi(ayar) -> str:
    v = (ayar or {}).get("hb_yazma") if isinstance(ayar, dict) else None
    return str(v or "kapali").strip().lower()


def _veri_dizin(kaynaklar: dict) -> Path:
    v = kaynaklar.get("veri_dizin")
    return Path(v) if v else VERI_DIZIN


def _simdi(kaynaklar: dict) -> datetime:
    f = kaynaklar.get("simdi")
    return f() if callable(f) else datetime.now()


def _pause_var(kaynaklar: dict) -> bool:
    return (_veri_dizin(kaynaklar) / PAUSE_DOSYA).exists()


def _fiyat_cozumle(fiyat) -> tuple[float | None, str | None]:

    if isinstance(fiyat, bool) or fiyat in (None, ""):
        return None, "fiyat zorunlu"
    try:
        if isinstance(fiyat, str):
            metin = fiyat.strip().replace(" ", "")
            if "," in metin and "." in metin:
                metin = metin.replace(".", "").replace(",", ".")
            else:
                metin = metin.replace(",", ".")
            d = Decimal(metin)
        elif isinstance(fiyat, (int, float, Decimal)):
            d = Decimal(str(fiyat))
        else:
            return None, f"fiyat türü geçersiz: {type(fiyat).__name__}"
    except (InvalidOperation, ValueError):
        return None, f"fiyat sayı değil: {fiyat!r}"
    if not d.is_finite():
        return None, f"fiyat sonlu değil: {fiyat!r}"
    if d <= 0:
        return None, f"fiyat 0'dan büyük olmalı: {fiyat!r}"
    if d > Decimal("10000000"):
        return None, f"fiyat 10.000.000 TL'yi aşıyor: {fiyat!r}"
    q = d.quantize(Decimal("0.01"))
    if abs(d - q) > Decimal("0.000001"):
        return None, f"fiyat en çok 2 ondalık olmalı: {fiyat!r}"
    return float(q), None


def _kalem_dogrula(sku, merchant_sku, fiyat) -> tuple[dict | None, str | None]:

    msku = str(merchant_sku).strip() if isinstance(merchant_sku, (str, int)) and not isinstance(merchant_sku, bool) else ""
    if not msku:
        return None, "merchantSku (satıcı stok kodu) zorunlu"
    if not _MERCHANT_SKU_DESEN.match(msku):
        return None, f"merchantSku biçimi geçersiz: {msku!r} (boşluk/virgül olamaz, en çok 100 karakter)"
    hb = ""
    if sku not in (None, ""):
        hb = str(sku).strip().upper() if isinstance(sku, str) else ""
        if not _HB_SKU_DESEN.match(hb):
            return None, f"HB SKU biçimi geçersiz: {sku!r} (HBCV… / HBV… beklenir)"
    f, hata = _fiyat_cozumle(fiyat)
    if hata:
        return None, hata
    return {"sku": hb, "merchantSku": msku, "fiyat": f}, None


def _govde(kalem: dict) -> list[dict]:

    it = {"merchantSku": kalem["merchantSku"]}
    if kalem.get("sku"):
        it["hepsiburadaSku"] = kalem["sku"]
    it["price"] = kalem["fiyat"]
    return [it]


def _yazici_al(kaynaklar: dict):
    y = kaynaklar.get("yazici")
    if y is not None:
        return y() if (callable(y) and not hasattr(y, "fiyat_stok")) else y
    with _YAZICI_KILIT:
        if _YAZICI["v"] is None:
            from src.pazaryeri_yazici import yazici
            _YAZICI["v"] = yazici("HB")
        return _YAZICI["v"]


def _hata_mesaji(kod: str) -> str:
    kod = str(kod or "").strip()
    return HATA_TR.get(kod) or f"HB hata kodu: {kod}"


def _kilit_mesaji(k: dict, fiyat: float) -> str:
    tip = str(k.get("tip") or "")
    parca = [_hata_mesaji(tip) if tip else "HB fiyat kilidi"]
    if k.get("min") is not None:
        parca.append(f"alt sınır ₺{float(k['min']):.2f}")
    if k.get("max") is not None:
        parca.append(f"üst sınır ₺{float(k['max']):.2f}")
    parca.append(f"gönderilen ₺{fiyat:.2f}")
    return " · ".join(parca)


def _gunluk(kaynaklar: dict, sonuc: dict, kalem: dict | None, sku=None, merchant_sku=None) -> None:

    k = kalem or {}
    kimlik = k.get("sku") or k.get("merchantSku") or str(sku or merchant_sku or "?")
    msku = k.get("merchantSku") or str(merchant_sku or "")
    fiyat = k.get("fiyat")
    fiyat_m = f"₺{fiyat:.2f}" if isinstance(fiyat, (int, float)) else "?"
    detay = f"HB {msku} → {fiyat_m}: {sonuc.get('status')} — {sonuc.get('mesaj')}"
    try:
        print(f"[fiyat-kirma-hb] {detay[:300]}", flush=True)
    except (OSError, ValueError) as e:
        _sessiz(e)
    kaydet = kaynaklar.get("islem_kaydet")
    if not callable(kaydet):
        return
    try:
        oid = kaydet(ISLEM_TIPI, [kimlik], detay[:300],
                     {"sku": k.get("sku") or (str(sku) if sku else ""), "merchantSku": msku,
                      "fiyat": fiyat, "status": sonuc.get("status"), "is_id": sonuc.get("is_id"),
                      "yeni_fiyat": sonuc.get("yeni_fiyat"), "dogrulandi": sonuc.get("dogrulandi"),
                      "kapi": sonuc.get("kapi")})
        if oid:
            sonuc["islem_id"] = oid
    except Exception as e:
        _sessiz(e)
        sonuc["islem_id"] = None


def _pilot_yol(kaynaklar: dict) -> Path:
    return _veri_dizin(kaynaklar) / PILOT_DOSYA


def _pilot_oku_ay(yol: Path) -> tuple[dict | None, str | None]:

    for deneme in range(PILOT_DENEME):
        try:
            d = json.loads(yol.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}, None
        except ValueError as e:
            _sessiz(e)
            return None, "bozuk"
        except OSError as e:
            if deneme == PILOT_DENEME - 1:
                _sessiz(e)
                return None, "okunamadi"
            time.sleep(PILOT_BEKLE_SN * (deneme + 1))
            continue
        return (d, None) if isinstance(d, dict) else (None, "bozuk")
    return None, "okunamadi"


def _pilot_oku(yol: Path) -> dict | None:

    return _pilot_oku_ay(yol)[0]


def _pilot_sayac(d: dict) -> int | None:

    v = d.get("sayac")
    if v in (None, ""):
        return 0
    if isinstance(v, bool):
        return None
    try:
        n = int(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return n if n >= 0 else None


def _pilot_yaz(yol: Path, d: dict) -> None:

    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_name(yol.name + ".tmp")
    veri = json.dumps(d, ensure_ascii=False, indent=1)
    son: OSError | None = None
    for deneme in range(PILOT_DENEME):
        try:
            gecici.write_text(veri, encoding="utf-8")
            os.replace(gecici, yol)
            return
        except PermissionError as e:
            son = e
            _sessiz(e)
            if deneme < PILOT_DENEME - 1:
                time.sleep(PILOT_BEKLE_SN * (deneme + 1))
        except OSError as e:
            son = e
            _sessiz(e)
            break
    try:
        gecici.unlink()
    except FileNotFoundError:
        pass
    except OSError as e:
        _sessiz(e)
    raise son if son is not None else OSError("pilot sayaç dosyası yazılamadı")


def _pilot_ayir(kaynaklar: dict, kalem: dict) -> tuple[dict | None, str | None]:

    yol = _pilot_yol(kaynaklar)
    gun = _simdi(kaynaklar).strftime("%Y-%m-%d")
    d, neden = _pilot_oku_ay(yol)
    if d is None:
        if neden == "okunamadi":
            return None, (f"HB pilot sayaç dosyası okunamadı ({yol.name}) — geçici dosya kilidi olabilir (antivirüs / başka süreç); "
                          "birkaç sn sonra yeniden dene (pilot hakkı harcanmadı, fiyat gönderilmedi)")
        return None, f"HB pilot sayaç dosyası okunamadı ({yol.name}) — dosyayı elle düzelt ya da sil"
    if d.get("gun") != gun:
        d = {"gun": gun, "sayac": 0, "kayitlar": []}
    sayac = _pilot_sayac(d)
    if sayac is None:
        return None, f"HB pilot sayaç dosyası okunamadı ({yol.name}): 'sayac' alanı geçerli bir sayı değil — dosyayı elle düzelt ya da sil"
    if sayac >= PILOT_GUNLUK:
        return None, (f"HB pilot günlük sınırı doldu ({sayac}/{PILOT_GUNLUK} kalem, {gun}) — "
                      "yarın yeniden ya da hb_yazma=acik ile")
    d["sayac"] = sayac + 1
    kayitlar = d.get("kayitlar") if isinstance(d.get("kayitlar"), list) else []
    kayitlar.append({"z": int(time.time() * 1000), "sku": kalem.get("sku"),
                     "merchantSku": kalem["merchantSku"], "fiyat": kalem["fiyat"], "sonuc": "belirsiz"})
    d["kayitlar"] = kayitlar[-50:]
    try:
        _pilot_yaz(yol, d)
    except OSError as e:
        _sessiz(e)
        return None, (f"HB pilot hakkı AYRILAMADI: sayaç dosyası yazılamadı ({type(e).__name__}: {str(e)[:120]}) — fiyat HB'ye "
                      "GÖNDERİLMEDİ, pilot hakkı harcanmadı; birkaç sn sonra yeniden dene")
    return {"gun": gun, "sayac": d["sayac"], "kalan": PILOT_GUNLUK - d["sayac"]}, None


def _pilot_sonuc_isle(kaynaklar: dict, sonuc: dict) -> str | None:

    yol = _pilot_yol(kaynaklar)
    d, neden = _pilot_oku_ay(yol)
    if d is None:
        return f"sayaç dosyası okunamadı ({neden})"
    kayitlar = d.get("kayitlar")
    if not isinstance(kayitlar, list) or not kayitlar or not isinstance(kayitlar[-1], dict):
        return "pilot kaydı bulunamadı"
    kayitlar[-1]["sonuc"] = sonuc.get("status")
    kayitlar[-1]["mesaj"] = str(sonuc.get("mesaj") or "")[:200]
    try:
        _pilot_yaz(yol, d)
    except OSError as e:
        _sessiz(e)
        return f"sayaç dosyası yazılamadı ({type(e).__name__})"
    return None


def _geri_oku(y, msku: str) -> tuple[float | None, str | None]:
    try:
        d = y.oku([msku]) or {}
    except Exception as e:
        return None, f"geri okuma başarısız: {type(e).__name__}: {str(e)[:160]}"
    v = d.get(msku) if isinstance(d, dict) else None
    if not v or v.get("fiyat") is None:
        return None, "HB listesinde bu merchantSku okunamadı"
    try:
        return float(v["fiyat"]), None
    except (TypeError, ValueError):
        return None, f"HB fiyat alanı sayı değil: {v.get('fiyat')!r}"


def _sonucu_yorumla(s: dict, kalem: dict, y, is_id: str, bekle_sn: float | None) -> dict:

    msku, fiyat = kalem["merchantSku"], kalem["fiyat"]
    durum = str((s or {}).get("durum") or "")
    ham = (s or {}).get("ham") or {}
    kilitler = [k for k in (ham.get("fiyatKilidi") or [])
                if isinstance(k, dict) and (not k.get("sku") or str(k.get("sku")) == msku)]
    if durum == "bekliyor":
        if bekle_sn is None:
            mesaj = (f"HB işi hâlâ işleniyor (iş {is_id}); biraz sonra hb_sonuc_kontrol ile "
                     "yeniden sorgula (fiyat yazılmış olabilir)")
        else:
            mesaj = (f"HB yükleme sonucu {int(bekle_sn)} sn içinde gelmedi; iş {is_id} "
                     "daha sonra hb_sonuc_kontrol ile sorgulanabilir (fiyat yazılmış olabilir)")
        return _sonuc("bekliyor", mesaj, is_id=is_id, gonderilen=fiyat)
    if durum == "hata":
        kalemler = (s or {}).get("kalem") or {}
        k = kalemler.get(msku) or {}
        kodlar = [x.strip() for x in str(k.get("neden") or "").split(";") if x.strip()]
        parcalar = [_hata_mesaji(x) for x in kodlar]
        for a, b in kalemler.items():
            if a != msku and isinstance(b, dict) and b.get("neden"):
                parcalar.append(f"{a}: {b['neden']}")
        for kl in kilitler:
            parcalar.append(_kilit_mesaji(kl, fiyat))
        if not parcalar:
            parcalar.append("HB yüklemeyi 'Failed' ile kapattı, ayrıntı vermedi")
        return _sonuc("err", "HB fiyatı yazmadı — " + " · ".join(parcalar), is_id=is_id,
                      dogrulandi=False, gonderilen=fiyat, hata_kodlari=kodlar,
                      fiyat_kilidi=kilitler or None)
    if durum != "tamam":
        return _sonuc("err", f"HB yükleme sonucu anlaşılamadı: {durum!r}", is_id=is_id,
                      gonderilen=fiyat)
    okunan, oku_hata = _geri_oku(y, msku)
    kilit_m = " · ".join(_kilit_mesaji(kl, fiyat) for kl in kilitler)
    if okunan is None:
        if kilitler:
            return _sonuc("err", f"HB fiyat kilidi bildirdi, geri okuma da yapılamadı — {kilit_m} · {oku_hata}",
                          is_id=is_id, dogrulandi=False, gonderilen=fiyat, fiyat_kilidi=kilitler)
        return _sonuc("ok", f"HB kabul etti (Done); geri okuma yapılamadı: {oku_hata}",
                      is_id=is_id, yeni_fiyat=fiyat, dogrulandi=None, gonderilen=fiyat)
    if abs(okunan - fiyat) < 0.005:
        mesaj = f"HB fiyatı yazdı ve geri okumada doğrulandı: ₺{fiyat:.2f}"
        if kilitler:
            mesaj += f" (HB ayrıca fiyat kilidi uyarısı verdi: {kilit_m})"
        return _sonuc("ok", mesaj, is_id=is_id, yeni_fiyat=fiyat, dogrulandi=True,
                      gonderilen=fiyat, okunan=okunan, fiyat_kilidi=kilitler or None)
    if kilitler:
        return _sonuc("err", f"HB fiyatı uygulamadı (fiyat kilidi) — {kilit_m} · geri okunan ₺{okunan:.2f}",
                      is_id=is_id, yeni_fiyat=okunan, dogrulandi=False, gonderilen=fiyat,
                      okunan=okunan, fiyat_kilidi=kilitler)
    return _sonuc("ok", f"HB kabul etti (Done) ama geri okunan fiyat ₺{okunan:.2f} ≠ gönderilen ₺{fiyat:.2f} "
                        "— yayılma gecikmesi olabilir; biraz sonra hb_sonuc_kontrol ile yeniden doğrula",
                  is_id=is_id, yeni_fiyat=okunan, dogrulandi=False, gonderilen=fiyat, okunan=okunan)


def _yaz_ve_dogrula(kalem: dict, kaynaklar: dict, ayar: dict) -> dict:

    try:
        y = _yazici_al(kaynaklar)
    except Exception as e:
        return _sonuc("err", f"HB yazıcısı kurulamadı (kimlik dosyası?): {type(e).__name__}: {str(e)[:160]}")
    kalem_y = {"anahtar": kalem["merchantSku"], "fiyat": kalem["fiyat"]}
    if kalem.get("sku"):
        kalem_y["hbSku"] = kalem["sku"]
    try:
        isler = y.fiyat_stok([kalem_y])
    except TekrarKilidi as e:
        return _sonuc("err", f"HB tekrar kilidi: {e}", gonderilen=kalem["fiyat"])
    except YaziciHatasi as e:
        return _sonuc("err", f"HB isteği reddedildi: {e}", gonderilen=kalem["fiyat"])
    except Exception as e:
        return _sonuc("err", f"HB'ye ulaşılamadı: {type(e).__name__}: {str(e)[:160]}",
                      gonderilen=kalem["fiyat"])
    finally:
        g = getattr(y, "gunluk", None)
        if isinstance(g, list) and len(g) > 200:
            del g[:-200]
    is_id = str((isler or [""])[0] or "")
    if not is_id:
        return _sonuc("err", "HB iş kimliği dönmedi (yükleme gönderilmedi)", gonderilen=kalem["fiyat"])
    try:
        bekle = float(ayar.get("hb_bekle_sn") or BEKLE_SN_VARSAYILAN)
        aralik = float(ayar.get("hb_aralik_sn") or ARALIK_SN_VARSAYILAN)
    except (TypeError, ValueError):
        bekle, aralik = BEKLE_SN_VARSAYILAN, ARALIK_SN_VARSAYILAN
    try:
        s = y.sonuc_bekle(is_id, azami_sn=bekle, aralik=aralik)
    except Exception as e:
        return _sonuc("bekliyor", f"HB yüklemeyi aldı (iş {is_id}) ama sonuç sorgusu hata verdi: "
                                  f"{type(e).__name__}: {str(e)[:160]} — hb_sonuc_kontrol ile yeniden sorgula",
                      is_id=is_id, gonderilen=kalem["fiyat"])
    return _sonucu_yorumla(s, kalem, y, is_id, bekle)


def hb_fiyat_yaz(sku, merchant_sku, fiyat, *, ayar: dict, kaynaklar: dict | None = None,
                 kuru: bool = False) -> dict:

    ayar = ayar if isinstance(ayar, dict) else {}
    kaynaklar = dict(kaynaklar or {})
    kapi = _kapi(ayar)
    kalem, dogrulama_hatasi = _kalem_dogrula(sku, merchant_sku, fiyat)

    if kuru:
        engeller = []
        if kapi not in KAPILAR:
            engeller.append(f"hb_yazma ayarı tanınmıyor: {kapi!r} (kapali|pilot|acik)")
        elif kapi == "kapali":
            engeller.append(MESAJ_KAPALI)
        if _pause_var(kaynaklar):
            engeller.append(MESAJ_PAUSE)
        if dogrulama_hatasi:
            engeller.append(dogrulama_hatasi)
        govde = _govde(kalem) if kalem else []
        mesaj = ("KURU: gönderilmez — " + " · ".join(engeller)) if engeller else (
            f"KURU: HB'ye gidecek gövde hazır (POST price-uploads, {kapi})")
        return _sonuc("kuru", mesaj, yeni_fiyat=(kalem or {}).get("fiyat"), kapi=kapi,
                      govde=govde, engeller=engeller, gonderilir=not engeller,
                      sku=(kalem or {}).get("sku"), merchantSku=(kalem or {}).get("merchantSku"))

    if kapi == "kapali":
        return _sonuc("kapali", MESAJ_KAPALI, kapi=kapi)

    def _red(mesaj: str) -> dict:
        r = _sonuc("err", mesaj, kapi=kapi)
        _gunluk(kaynaklar, r, kalem, sku, merchant_sku)
        return r

    if kapi not in KAPILAR:
        return _red(f"hb_yazma ayarı tanınmıyor: {kapi!r} (kapali|pilot|acik) — yazılmadı")
    if _pause_var(kaynaklar):
        return _red(MESAJ_PAUSE)
    if dogrulama_hatasi:
        return _red(f"kalem doğrulanamadı: {dogrulama_hatasi}")

    if kapi == "pilot":
        if not _YAZMA_KILIT.acquire(blocking=False):
            return _red("başka bir HB pilot yazımı sürüyor — pilotta aynı anda tek kalem")
    elif not _YAZMA_KILIT.acquire(timeout=KUYRUK_BEKLE_SN):
        return _red(f"HB yazma kuyruğu meşgul ({int(KUYRUK_BEKLE_SN)} sn) — sonra yeniden dene")
    try:
        pilot = None
        if kapi == "pilot":
            pilot, hata = _pilot_ayir(kaynaklar, kalem)
            if hata:
                return _red(hata)
        sonuc = _yaz_ve_dogrula(kalem, kaynaklar, ayar)
        sonuc["kapi"] = kapi
        sonuc["sku"], sonuc["merchantSku"] = kalem["sku"], kalem["merchantSku"]
        if pilot:
            sonuc["pilot"] = pilot
            kayit_hata = _pilot_sonuc_isle(kaynaklar, sonuc)
            if kayit_hata:
                sonuc["pilot_kayit_hatasi"] = kayit_hata
                uyari = f"UYARI: pilot kaydına sonuç işlenemedi ({kayit_hata}); kayıt 'belirsiz' kaldı — HB tarafını elle doğrula"
                sonuc["mesaj"] = f"{sonuc['mesaj']} · {uyari}" if sonuc.get("mesaj") else uyari
        _gunluk(kaynaklar, sonuc, kalem)
        return sonuc
    finally:
        _YAZMA_KILIT.release()


def hb_sonuc_kontrol(is_id: str, merchant_sku, fiyat, *, ayar: dict, kaynaklar: dict | None = None,
                     sku="") -> dict:

    ayar = ayar if isinstance(ayar, dict) else {}
    kaynaklar = dict(kaynaklar or {})
    kapi = _kapi(ayar)
    if kapi == "kapali":
        return _sonuc("kapali", MESAJ_KAPALI, kapi=kapi)
    if kapi not in KAPILAR:
        return _sonuc("err", f"hb_yazma ayarı tanınmıyor: {kapi!r} (kapali|pilot|acik)", kapi=kapi)
    if _pause_var(kaynaklar):
        return _sonuc("err", MESAJ_PAUSE, kapi=kapi)
    kalem, hata = _kalem_dogrula(sku, merchant_sku, fiyat)
    if hata:
        return _sonuc("err", f"kalem doğrulanamadı: {hata}", kapi=kapi)
    is_id = str(is_id or "").strip()
    if not is_id.startswith("price-uploads:") or len(is_id) <= len("price-uploads:"):
        return _sonuc("err", f"iş kimliği geçersiz: {is_id!r} ('price-uploads:<id>' beklenir)", kapi=kapi)
    try:
        y = _yazici_al(kaynaklar)
        s = y.sonuc(is_id)
    except Exception as e:
        return _sonuc("err", f"HB sonuç sorgusu başarısız: {type(e).__name__}: {str(e)[:160]}",
                      is_id=is_id, kapi=kapi)
    sonuc = _sonucu_yorumla(s, kalem, y, is_id, None)
    sonuc["kapi"] = kapi
    sonuc["sku"], sonuc["merchantSku"] = kalem["sku"], kalem["merchantSku"]
    if sonuc["status"] != "bekliyor":
        _gunluk(kaynaklar, sonuc, kalem)
    return sonuc


def hb_kapi(ayar) -> str:

    return _kapi(ayar)


def hb_pilot_durum(kaynaklar: dict | None = None) -> dict:

    kaynaklar = dict(kaynaklar or {})
    gun = _simdi(kaynaklar).strftime("%Y-%m-%d")
    d = _pilot_oku(_pilot_yol(kaynaklar))
    if d is None:
        return {"gun": gun, "sayac": None, "kalan": 0, "sinir": PILOT_GUNLUK, "kayitlar": [],
                "bozuk": True, "mesaj": f"HB pilot sayaç dosyası okunamadı ({PILOT_DOSYA})"}
    if d.get("gun") != gun:
        return {"gun": gun, "sayac": 0, "kalan": PILOT_GUNLUK, "sinir": PILOT_GUNLUK,
                "kayitlar": [], "bozuk": False}
    sayac = _pilot_sayac(d)
    if sayac is None:
        return {"gun": gun, "sayac": None, "kalan": 0, "sinir": PILOT_GUNLUK, "kayitlar": [],
                "bozuk": True, "mesaj": f"HB pilot sayaç dosyası okunamadı ({PILOT_DOSYA}): 'sayac' geçerli bir sayı değil"}
    kayitlar = d.get("kayitlar") if isinstance(d.get("kayitlar"), list) else []
    return {"gun": gun, "sayac": sayac, "kalan": max(0, PILOT_GUNLUK - sayac), "sinir": PILOT_GUNLUK,
            "kayitlar": kayitlar[-5:], "bozuk": False}


__all__ = ["hb_fiyat_yaz", "hb_sonuc_kontrol", "hb_pilot_durum", "hb_kapi", "PILOT_GUNLUK",
           "KAPILAR", "MESAJ_KAPALI", "MESAJ_PAUSE", "HATA_TR", "ISLEM_TIPI", "PILOT_DOSYA",
           "PAUSE_DOSYA"]
