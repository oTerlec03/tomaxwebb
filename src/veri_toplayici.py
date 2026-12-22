from __future__ import annotations

import json
import random
import threading
import time
from pathlib import Path
try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

ROOT = Path(__file__).resolve().parent.parent
ARSIV_DIZIN = ROOT / "data" / "arsiv"
TOPLAMA_SAATI = 9
DENEME_ARALIKI_SN = 600

_DURUM: dict = {"calisiyor": False, "sonDeneme": 0.0, "kaynaklar": {},
                "sonrakiPlan": "", "hata": ""}
_KILIT = threading.Lock()


def _gun_dosyasi(gun=None) -> Path:
    import datetime as dt
    if isinstance(gun, str):
        ad = gun
    else:
        ad = (gun or dt.date.today()).isoformat()
    return ARSIV_DIZIN / f"{ad}.json"


def _arsiv_oku(gun=None) -> dict:
    f = _gun_dosyasi(gun)
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _arsiv_yaz(veri: dict) -> None:
    ARSIV_DIZIN.mkdir(parents=True, exist_ok=True)
    f = _gun_dosyasi()
    eski = _arsiv_oku()

    birlesik = {**eski, **veri, "kaynaklarTarihi": {**(eski.get("kaynaklarTarihi") or {}),
                                                    **(veri.get("kaynaklarTarihi") or {})}}
    import os as _os
    tmp = str(f) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(birlesik, ensure_ascii=False))
    _os.replace(tmp, f)


def ty_ziyaret_fav_topla() -> dict:

    import sys
    sys.path.insert(0, str(ROOT))
    from src import kokpit_server as ks
    d = ks.ty_ziyaret_fav_cek(force=True)
    return {"urun": d.get("toplam"),
            "kayitlar": d.get("urunler") or []}


def hb_metrik_topla() -> dict:

    import sys
    sys.path.insert(0, str(ROOT))
    from src import hepsiburada_api as hb
    liste = hb.urun_satis_listesi(30, limit=200)
    ozet = hb.rota_satis_ozeti(30)
    return {"urun": (liste.get("totalCount") or len(liste.get("items") or [])),
            "kayitlar": liste.get("items") or [],
            "magazaOzet": ozet}


KAYNAKLAR = {"ty_ziyaret_fav": ty_ziyaret_fav_topla, "hb_metrik": hb_metrik_topla}


def gunluk_topla(sadece_eksikler: bool = True) -> dict:

    mevcut = _arsiv_oku()
    sonuc = {"kaynaklarTarihi": {}}
    for ad, fonk in KAYNAKLAR.items():
        if sadece_eksikler and ad in mevcut:
            _DURUM["kaynaklar"][ad] = {"ok": True, "z": time.time(),
                                       "urun": len(mevcut.get(ad, {}).get("kayitlar") or []),
                                       "not": "arşivde"}
            continue
        try:
            with _KILIT:
                veri = fonk()
            sonuc[ad] = veri
            sonuc["kaynaklarTarihi"][ad] = time.time()
            _DURUM["kaynaklar"][ad] = {"ok": True, "z": time.time(),
                                       "urun": veri.get("urun")}
        except Exception as e:
            _DURUM["kaynaklar"][ad] = {"ok": False, "z": time.time(),
                                       "hata": str(e)[:120]}
    if any(k in sonuc for k in KAYNAKLAR):
        sonuc["toplandi"] = time.strftime("%d.%m.%Y %H:%M")
        _arsiv_yaz(sonuc)
    return _DURUM["kaynaklar"]


def _dongu() -> None:
    import datetime as dt
    _DURUM["calisiyor"] = True
    rastgele_dk = random.randint(0, 47)
    while True:
        try:
            simdi = dt.datetime.now()
            bugun = _arsiv_oku()
            eksik = [k for k in KAYNAKLAR if k not in bugun]
            hazir_mi = (simdi.hour > TOPLAMA_SAATI
                        or (simdi.hour == TOPLAMA_SAATI and simdi.minute >= rastgele_dk))
            if eksik and hazir_mi:
                _DURUM["sonDeneme"] = time.time()
                gunluk_topla(sadece_eksikler=True)
                rastgele_dk = random.randint(0, 47)
            _DURUM["sonrakiPlan"] = (f"bugün {TOPLAMA_SAATI:02d}:{rastgele_dk:02d}"
                                     if eksik else "yarın sabah")
        except Exception as e:
            _DURUM["hata"] = str(e)[:150]
        time.sleep(DENEME_ARALIKI_SN)


def baslat() -> None:

    if _DURUM.get("ipi"):
        return
    ip = threading.Thread(target=_dongu, daemon=True, name="gunluk-veri-toplayici")
    ip.start()
    _DURUM["ipi"] = ip
    ip2 = threading.Thread(target=_saatlik_dongu, daemon=True,
                           name="saatlik-goruntuleme-toplayici")
    ip2.start()
    _DURUM["ipi2"] = ip2

    ip3 = threading.Thread(target=_buybox_dongu, daemon=True,
                           name="hb-buybox-tarayici")
    ip3.start()
    _DURUM["ipi3"] = ip3


def _saatlik_dosya(gun=None):
    import datetime as dt
    ad = (gun or dt.date.today()).isoformat()
    return ARSIV_DIZIN / "saatlik" / f"{ad}.json"


def _saatlik_oku(gun=None) -> dict:
    try:
        return json.loads(_saatlik_dosya(gun).read_text(encoding="utf-8"))
    except Exception:
        return {}


def saatlik_topla() -> dict:

    import datetime as dt
    import sys
    sys.path.insert(0, str(ROOT))
    saat = dt.datetime.now().hour
    onceki = _saatlik_oku()
    kayit = {"z": time.strftime("%d.%m %H:%M")}

    try:
        from src import kokpit_server as ks
        d = ks.ty_ziyaret_fav_cek(force=True)
        toplam_z, toplam_s = 0, 0
        for u in (d.get("urunler") or []):
            toplam_z += int(u.get("ziyaret") or 0)
            toplam_s += int(u.get("sepet") or 0)
        esk = onceki.get(str(saat - 1)) if saat > 0 else None
        if esk and esk.get("_tyKum") is not None:
            kayit["tyZiyaret"] = max(0, toplam_z - esk["_tyKum"])
            kayit["tySepet"] = max(0, toplam_s - esk.get("_tyKumSepet", toplam_s))
        else:
            kayit["tyZiyaret"] = toplam_z
            kayit["tySepet"] = toplam_s
        kayit["_tyKum"] = toplam_z
        kayit["_tyKumSepet"] = toplam_s
    except Exception as e:
        kayit["tyHata"] = str(e)[:80]

    try:
        from src import hepsiburada_api as _hb
        canli = _hb.rota_canli()
        for h in (canli.get("todayHourlyCounts") or []):
            if int(h.get("hour", -1)) == saat:
                kayit["hbCiro"] = round(float(h.get("totalPrice") or 0), 2)
                kayit["hbSiparis"] = int(float(h.get("orderCount") or 0))
                kayit["hbGoruntuleme"] = int(float(h.get("viewCount") or 0))
                break
    except Exception as e:
        kayit["hbHata"] = str(e)[:80]
    onceki[str(saat)] = kayit
    _saatlik_dosya().parent.mkdir(parents=True, exist_ok=True)
    import os as _os
    f = _saatlik_dosya()
    tmp = str(f) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(onceki, ensure_ascii=False))
    _os.replace(tmp, f)
    _DURUM["sonSaatlik"] = kayit
    return kayit


def _saatlik_dongu() -> None:
    import datetime as dt
    yapildi = -1
    while True:
        try:
            simdi = dt.datetime.now()
            hedef_dk = _saatlik_dakika
            if simdi.minute >= hedef_dk and yapildi != simdi.hour:
                saatlik_topla()
                yapildi = simdi.hour
        except Exception as e:
            _DURUM["saatlikHata"] = str(e)[:120]
        time.sleep(120)


_saatlik_dakika = random.randint(5, 55)


_BUYBOX_DIZIN = ARSIV_DIZIN / "buybox"


def hb_buybox_tara() -> dict:

    import sys
    sys.path.insert(0, str(ROOT))
    from src import kokpit_server as ks
    ks._RAKIP_CACHE["_arkaPlan"] = True
    try:
        d = ks.rakip_fiyatlar(force=True)
    finally:
        ks._RAKIP_CACHE.pop("_arkaPlan", None)

    bugun = time.strftime("%Y-%m-%d")
    dosya = _BUYBOX_DIZIN / f"{bugun}.json"
    _BUYBOX_DIZIN.mkdir(parents=True, exist_ok=True)

    detay = []
    for u in (d.get("urunler") or []):
        detay.append({
            "pz": u.get("pz"), "kod": u.get("kod"),
            "barkod": u.get("barkod"), "ad": (u.get("ad") or "")[:40],
            "rakip": u.get("rakip"), "rakipAd": u.get("rakipAd"),
            "sira": u.get("sira"), "toplamSatici": u.get("toplamSatici"),
            "oneri": u.get("oneri"), "kar": u.get("kar"),
            "hot": u.get("hot"), "hotNeden": u.get("hotNeden"),
        })
    try:
        import os as _os
        tmp = str(dosya) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.strftime("%H:%M"), "urunler": detay},
                               ensure_ascii=False))
        _os.replace(tmp, dosya)
    except Exception as _sh:
        _sessiz(_sh)
    return {"toplam": len(detay),
            "hb": sum(1 for x in detay if x.get("pz") == "hb"),
            "rakipli": sum(1 for x in detay if x.get("rakip"))}


def _buybox_dongu() -> None:

    import datetime as dt
    time.sleep(180)
    while True:
        try:
            sonuc = hb_buybox_tara()
            _DURUM["sonBuybox"] = {"z": time.time(), **sonuc}
        except Exception as e:
            _DURUM["buyboxHata"] = str(e)[:120]

        bekle = 2 * 3600 + random.randint(-600, 600)
        time.sleep(max(300, bekle))


def saatlik_durum(gun: int = 30) -> dict:

    import datetime as dt
    saat_top: dict = {}
    gun_adet = 0
    for i in range(gun):
        g = dt.date.today() - dt.timedelta(days=i)
        d = _saatlik_oku(g)
        if not d:
            continue
        gun_adet += 1
        for h, v in d.items():
            if not isinstance(v, dict):
                continue
            kutu = saat_top.setdefault(int(h), {"tyZiyaret": 0, "tySepet": 0,
                                                "hbCiro": 0.0, "hbSiparis": 0,
                                                "hbGoruntuleme": 0, "olcum": 0})
            kutu["olcum"] += 1
            kutu["tyZiyaret"] += int(v.get("tyZiyaret") or 0)
            kutu["tySepet"] += int(v.get("tySepet") or 0)
            kutu["hbCiro"] += float(v.get("hbCiro") or 0)
            kutu["hbSiparis"] += int(v.get("hbSiparis") or 0)
            kutu["hbGoruntuleme"] += int(v.get("hbGoruntuleme") or 0)
    cizelge = [{"saat": h, **v} for h, v in sorted(saat_top.items())]
    hareketli = sorted(cizelge,
                       key=lambda x: -(x["tyZiyaret"] + x["hbSiparis"] * 10))[:5]
    bugun = _saatlik_oku()
    return {"status": "ok", "gun": gun_adet, "cizelge": cizelge,
            "enHareketli": hareketli,
            "sonOlcum": _DURUM.get("sonSaatlik"),
            "bugun": {k: {kk: vv for kk, vv in v.items() if not kk.startswith("_")}
                      for k, v in bugun.items() if isinstance(v, dict)}}


def arsiv_durum() -> dict:

    import datetime as dt
    gunler = sorted(ARSIV_DIZIN.glob("*.json")) if ARSIV_DIZIN.exists() else []
    liste = []
    for f in gunler[-90:]:
        d = _arsiv_oku(f.stem)
        liste.append({
            "gun": f.stem,
            "tyUrun": len((d.get("ty_ziyaret_fav") or {}).get("kayitlar") or []),
            "hbUrun": len((d.get("hb_metrik") or {}).get("kayitlar") or []),
            "hbCiro30": (d.get("hb_metrik") or {}).get("magazaOzet", {}).get("totalPrice")})

    trend = []
    dolu = [f for f in gunler
            if (_arsiv_oku(f.stem).get("ty_ziyaret_fav") or {}).get("kayitlar")]
    if len(dolu) >= 2:
        eski = {u.get("kod"): u for u in (_arsiv_oku(dolu[-2].stem)
                                          .get("ty_ziyaret_fav") or {}).get("kayitlar") or []}
        yeni = _arsiv_oku(dolu[-1].stem).get("ty_ziyaret_fav") or {}
        for u in (yeni.get("kayitlar") or []):
            e = eski.get(u.get("kod"))
            if not e:
                continue
            fark = (u.get("ziyaret") or 0) - (e.get("ziyaret") or 0)
            sfark = (u.get("siparis") or 0) - (e.get("siparis") or 0)
            if fark or sfark:
                trend.append({"kod": u.get("kod"), "ziyaretFark": fark,
                              "siparisFark": sfark,
                              "ziyaret": u.get("ziyaret"), "favori": u.get("favori"),
                              "sepet": u.get("sepet"), "cr": u.get("cr")})
        trend.sort(key=lambda x: -abs(x["ziyaretFark"]))
    return {"status": "ok", "gunSayisi": len(gunler),
            "gunler": liste[-14:], "trend": trend[:12],
            "toplayici": {"calisiyor": _DURUM["calisiyor"],
                          "sonrakiPlan": _DURUM.get("sonrakiPlan"),
                          "kaynaklar": _DURUM["kaynaklar"],
                          "hata": _DURUM.get("hata", "")}}
