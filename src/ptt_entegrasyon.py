from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

ROOT = Path(__file__).resolve().parent.parent
CRED_YOL = ROOT / "data" / "api_ptt_cred.json"
_CACHE: dict = {"z": {}, "v": {}}
_TTL = 300


_SIP_OK: dict = {"z": 0.0}


def _H() -> dict:
    d = json.loads(CRED_YOL.read_text(encoding="utf-8"))
    return {"Api-Key": d["api_key"], "access-token": d["access_token"],
            "X-Correlation-Id": str(uuid.uuid4()),
            "Content-Type": "application/json"}


def _B() -> str:
    return json.loads(CRED_YOL.read_text(encoding="utf-8"))["baseUrl"]


def _oku(anahtar: str, yeniden=None):
    simdi = time.time()
    if anahtar in _CACHE["v"] and simdi - _CACHE["z"].get(anahtar, 0) < _TTL:
        return _CACHE["v"][anahtar]
    v = yeniden() if yeniden else None


    if v:
        _CACHE["v"][anahtar] = v
        _CACHE["z"][anahtar] = simdi
    return v


def _ms(t):
    try:
        return int(datetime.fromisoformat(str(t)).timestamp() * 1000)
    except Exception:
        return 0


def _siparis_satir(s: dict) -> dict:
    kalemler = s.get("siparisUrunler") or []

    def _f(v):
        try:
            return float(v or 0)
        except (TypeError, ValueError):
            return 0.0

    def _musteri(k):

        dahil = _f(k.get("kdvDahilToplamTutar"))
        if dahil > 0:
            return round(dahil - _f(k.get("indirimToplam")), 2)
        return None

    def _liste_fiyat(k):

        dahil = _f(k.get("kdvDahilToplamTutar"))
        if dahil <= 0:
            return None
        return round(dahil / 0.95, 2)
    _mus = [_musteri(k) for k in kalemler]
    if kalemler and all(x is not None for x in _mus):
        tutar = round(sum(_mus), 2)
    else:
        tutar = sum(float(k.get("kdvHaricToplam") or k.get("kdvHaricTutar") or 0)
                    for k in kalemler) or s.get("kargoTutari")
    _ptt_ind = round(sum(_f(k.get("indirimPttavm")) for k in kalemler), 2)
    _etiket = any(b.get("type") == "KARGO" and b.get("barcode") for b in (s.get("barcodes") or []))
    _fatura = bool(kalemler) and all(bool(k.get("isInvoice")) for k in kalemler)


    _dr = [str(k.get("siparisDurumu") or "") for k in kalemler
           if k.get("siparisDurumu")]
    durum = ""


    for _onc in ("hazirlaniyor", "kargo_yapilmasi_bekleniyor", "kargoda", "gonderilmis",
                 "yolda", "tamamlandi", "teslim", "iptal"):
        if _onc in _dr:
            durum = _onc
            break
    if not durum and _dr:
        durum = _dr[0]


    _dl = (durum or "").lower()
    if "iptal" in _dl:
        _durum_ad = "İptal"
    elif "iade" in _dl:
        _durum_ad = "İade Sürecinde"
    elif "edilemedi" in _dl:
        _durum_ad = "UnDelivered"
    elif _dl in ("tamamlandi", "teslim", "teslim_edildi") or "tamam" in _dl or _dl.startswith("teslim"):
        _durum_ad = "Tamamlandı"
    elif any(x in _dl for x in ("kargoda", "gonderilmis", "yolda", "kargoya_verildi", "kargo_verildi", "dagitim",
                                "transfer")):
        _durum_ad = "Shipped"
    else:


        _durum_ad = "Created"
    return {
        "pz": "ptt",
        "no": str(s.get("siparisNo") or ""),
        "tarih": _ms(s.get("islemTarihi")),
        "tutar": tutar,


        "eposta": str(s.get("eposta") or "").strip(),
        "tcNo": str(s.get("tckn") or "").strip(),
        "kurumsal": str(s.get("faturaTip") or "").strip().lower() == "kurumsal",
        "firmaAdi": str(s.get("firmaUnvani") or "").strip(),
        "vergiNo": str(s.get("vergiNo") or "").strip(),
        "vergiDairesi": str(s.get("vergiDaire") or "").strip(),
        "faturaAdres": " ".join(x for x in (str(s.get("faturaAdresi") or "").strip(),
                                            str(s.get("faturaIlce") or "").strip(),
                                            str(s.get("faturaIli") or "").strip()) if x),
        "faturaPk": str(s.get("postaKodu") or "").strip(),
        "faturaMusteri": (str(s.get("faturaMusteriAdi") or "").strip() + " "
                          + str(s.get("faturaMusteriSoyadi") or "").strip()).strip(),
        "pttDetay": {k: v for k, v in s.items()
                     if k not in ("siparisUrunler", "barcodes") and not isinstance(v, (dict, list))},
        "pttKalemler": [{k: v for k, v in kk.items() if not isinstance(v, (dict, list))} for kk in kalemler],
        "pttIndirim": _ptt_ind,
        "faturaTutari": tutar,
        "listeTutar": (round(sum(x for x in (_liste_fiyat(k) for k in kalemler) if x), 2) or None),
        "etiketBasildi": _etiket,
        "faturalandi": _fatura,
        "durum": _durum_ad,
        "durumKod": durum,
        "musteri": ((s.get("musteriAdi") or "") + " " +
                    (s.get("musteriSoyadi") or "")).strip(),


        "adres": str(s.get("siparisAdresi") or "").strip(),
        "teslimatIlce": str(s.get("siparisIlce") or "").strip().lstrip("	 "),
        "teslimatSehir": str(s.get("siparisIli") or "").strip(),
        "telefon": str(s.get("telefonNo") or "").strip(),
        "kargo": "PTT Kargo",


        "takip": str(next((b.get("barcode") for b in (s.get("barcodes") or [])
                           if b.get("type") == "KARGO" and b.get("barcode")),
                          s.get("kargoBarkod") or "") or ""),
        "satirlar": [{"urun": (k.get("urunAdi") or "")[:60],
                      "adet": 1,


                      "barkod": str(k.get("urunBarkod") or k.get("variantBarkod")
                                    or ""),
                      "img": None,
                      "komisyon": k.get("komisyon"),


                      "fiyat": (_musteri(k) if _musteri(k) is not None else k.get("kdvHaricTutar")),
                      "pttIndirim": round(_f(k.get("indirimPttavm")), 2),

                      "tutar": _liste_fiyat(k),
                      "listeTutar": _liste_fiyat(k),
                      "kdvDahilTutar": round(_f(k.get("kdvDahilToplamTutar")), 2)}
                     for k in kalemler],

        "urunler": [{"ad": (k.get("urunAdi") or "")[:60],
                     "barkod": str(k.get("urunBarkod") or ""),
                     "adet": 1} for k in kalemler],
    }


_KOM_MAP: dict = {}


def komisyon_harita() -> dict:

    return dict(_KOM_MAP)


def _siparis_pencereleri():

    simdi = datetime.now(timezone.utc)
    pencereler = []
    for gun_geri in (120, 80, 40):
        bas = (simdi - timedelta(days=gun_geri)).strftime("%Y-%m-%dT%H:%M:%S")
        if gun_geri == 40:
            bit_dt = simdi + timedelta(days=1)
        else:
            bit_dt = simdi - timedelta(days=gun_geri - 39)
        pencereler.append((bas, bit_dt.strftime("%Y-%m-%dT%H:%M:%S")))
    return pencereler


def siparisler(force: bool = False) -> dict:

    if force:
        _CACHE["v"].pop("ptt_siparis", None)

    def _cek():
        B = _B()
        sayac = {"yeni": 0, "teslim": 0, "iptal": 0, "diger": 0, "toplam": 0}
        satirlar = []
        hata = 0
        for bas, bit in _siparis_pencereleri():
            try:
                r = httpx.get(f"{B}/orders/search",
                              params={"startDate": bas, "endDate": bit,
                                      "isActiveOrders": "false"},
                              headers=_H(), timeout=20)
                if r.status_code != 200:
                    hata += 1
                veri = r.json() if r.status_code == 200 else []
            except Exception:
                hata += 1
                veri = []
            for s in (veri or []):
                for _k in (s.get("siparisUrunler") or []):
                    _bk = str(_k.get("urunBarkod") or "")
                    if _bk and _k.get("komisyon") is not None:
                        _KOM_MAP[_bk] = _k["komisyon"]
                satir = _siparis_satir(s)
                kod = satir["durumKod"]
                if kod == "iptal":
                    sayac["iptal"] += 1
                elif kod == "tamamlandi":
                    sayac["teslim"] += 1
                elif kod in ("kargo_yapilmasi_bekleniyor", "hazirlaniyor"):
                    sayac["yeni"] += 1
                else:
                    sayac["diger"] += 1
                sayac["toplam"] += 1
                satirlar.append(satir)

        gorulen, tek = set(), []
        for s in satirlar:
            if s["no"] in gorulen:
                continue
            gorulen.add(s["no"])
            tek.append(s)
        sayac["toplam"] = len(tek)
        if not hata:
            _SIP_OK["z"] = time.time()
        return {"sayac": sayac, "siparisler": tek}
    return _oku("ptt_siparis", _cek) or {"sayac": {}, "siparisler": []}


def iptaller(force: bool = False) -> dict:

    veri = siparisler(force)
    satirlar = [s for s in (veri.get("siparisler") or []) if s["durumKod"] == "iptal"]
    return {"adet": len(satirlar), "siparisler": satirlar}


_PTT_URUN_DISK = ROOT / "data" / "_ptt_urun_cache.json"
_PTT_DISK_TTL = 3600


def urunler(force: bool = False) -> list:

    if force:
        _CACHE["v"].pop("ptt_urun", None)
        try:
            _PTT_URUN_DISK.unlink()
        except FileNotFoundError:
            pass

    def _diskten():
        try:
            d = json.loads(_PTT_URUN_DISK.read_text(encoding="utf-8"))
            if time.time() - d.get("z", 0) < _PTT_DISK_TTL:
                return d.get("urunler") or []
        except Exception as _sh:
            _sessiz(_sh)
        return None

    if "ptt_urun" not in _CACHE["v"]:
        _disk = _diskten()
        if _disk:
            _CACHE["v"]["ptt_urun"] = _disk
            _CACHE["z"]["ptt_urun"] = time.time()
            return _disk

    def _cek():
        B = _B()
        tum, sayfa, tam = [], 0, False
        while sayfa < 20:
            try:
                r = httpx.get(f"{B}/products/search",
                              params={"categoryId": 0, "subCategoryId": 0,
                                      "isActive": True, "isInStock": False,
                                      "merchantCategoryId": 0, "searchPage": sayfa},
                              headers=_H(), timeout=30)
                if r.status_code != 200:
                    break
                veri = r.json()
            except Exception:
                break
            if not veri:
                tam = True
                break
            tum += veri
            if len(veri) < 1000:
                tam = True
                break
            sayfa += 1
        if tum and tam:

            try:
                _PTT_URUN_DISK.write_text(
                    json.dumps({"z": time.time(), "tam": True, "urunler": tum},
                               ensure_ascii=False), encoding="utf-8")
            except Exception as _sh:
                _sessiz(_sh)
        return tum
    return _oku("ptt_urun", _cek) or []


def urun_ozet(force: bool = False) -> dict:
    from collections import Counter
    ps = urunler(force)
    dagilim = Counter(("Aktif" if p.get("aktif") else "Pasif")
                      for p in ps)
    return {"toplam": len(ps), "durumlar": dict(dagilim)}


def fatura_link_gonder(siparis_no: str, url: str) -> dict:

    ham = None
    for bas, bit in _siparis_pencereleri():
        try:
            r = httpx.get(f"{_B()}/orders/search",
                          params={"startDate": bas, "endDate": bit,
                                  "isActiveOrders": "false"},
                          headers=_H(), timeout=20)
            if r.status_code != 200:
                print(f"[ptt] fatura arama HTTP {r.status_code} {bas} → {bit}",
                      flush=True)
            veri = r.json() if r.status_code == 200 else []
        except Exception as e:
            print(f"[ptt] fatura arama hata {type(e).__name__} {bas} → {bit}",
                  flush=True)
            veri = []
        ham = next((s for s in (veri or [])
                    if str(s.get("siparisNo")) == str(siparis_no)), None)
        if ham:
            break
    if not ham:
        print(f"[ptt] fatura arama sipariş yok: {siparis_no}", flush=True)
        raise RuntimeError(
            f"PTT siparişi bulunamadı ({siparis_no}) — son 120 günde yok")
    ids = [k["lineItemId"] for k in (ham.get("siparisUrunler") or [])
           if k.get("lineItemId")]
    if not ids:
        raise RuntimeError(f"PTT kalemlerinde lineItemId yok ({siparis_no})")
    try:
        r = httpx.post(f"{_B()}/orders/{siparis_no}/invoice",
                       headers=_H(),
                       json={"lineItemId": ids, "content": None,
                             "url": str(url)}, timeout=40)
    except Exception as e:
        return {"status": "err", "hata": f"PTT fatura bağlantı: {e}"[:200]}
    try:
        d = r.json()
    except Exception:
        d = {}
    if r.status_code == 200 and d.get("success") is True:
        return {"status": "ok", "kanal": "ptt-rest", "kalem": len(ids),
                "yanit": json.dumps(d, ensure_ascii=False)[:200]}
    return {"status": "err", "hata": f"HTTP {r.status_code}: "
            f"{str(d.get('error_Message') or r.text)[:200]}"}
