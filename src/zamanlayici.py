from __future__ import annotations

import json
import os
import threading
import time
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
YEDEK = DATA / "yedek"
DURUM_YOL = DATA / "zamanlayici_durum.json"


YEDEK_HARIC_ON_EK = ("_", "kokpit_sunucu.log")
YEDEK_HARIC_KLASOR = {"yedek", "_donem_cache", "arsiv", "fonts", "etiketler"}

_DURUM: dict = {"baslangic": None, "isler": {}}
_KILIT = threading.Lock()


def _kaydet() -> None:
    try:
        DURUM_YOL.parent.mkdir(parents=True, exist_ok=True)
        DURUM_YOL.write_text(json.dumps(_DURUM, ensure_ascii=False, indent=1),
                             encoding="utf-8")
    except Exception as e:
        _sessiz(e)


def durum() -> dict:
    with _KILIT:
        return json.loads(json.dumps(_DURUM))


def _isaretle(ad: str, **k) -> None:
    with _KILIT:
        d = _DURUM["isler"].setdefault(ad, {"calisma": 0, "hata": 0})
        d.update(k)
    _kaydet()


def fs_ayar_normalize(ayar) -> dict:

    a = ayar if isinstance(ayar, dict) else {}
    try:
        periyot = int(float(a.get("otomatik_periyot_dk") or 0))
    except (TypeError, ValueError):
        periyot = 0
    y = a.get("otomatik_panele_yukle")
    yukle = y is True or (not isinstance(y, bool) and str(y).strip().lower() in ("1", "true", "evet", "on", "yes"))
    return {"periyotDk": max(0, periyot), "paneleYukle": bool(yukle)}


def is_fiyat_stok(fs_is, ayar: dict | None, suruyor=None) -> dict:

    n = fs_ayar_normalize(ayar)
    if n["periyotDk"] <= 0:
        return {"status": "ok", "atlandi": True, "mesaj": "otomatik tur kapalı (otomatik_periyot_dk = 0)"}
    if suruyor is not None and suruyor():
        return {"status": "ok", "atlandi": True, "mesaj": "atlandı: fiyat-stok işi zaten sürüyor"}
    if fs_is is None:
        return {"status": "err", "hata": "fiyat-stok işi bağlı değil"}
    return fs_is(yukle=n["paneleYukle"])


def _fs_tik(simdi: float, son_fs: float, fs_ayar=None, fs_is=None, fs_suruyor=None) -> float:

    ayar = {}
    try:
        ayar = fs_ayar() if fs_ayar else {}
    except Exception as e:
        _sessiz(e)
    n = fs_ayar_normalize(ayar)
    acik = n["periyotDk"] > 0
    with _KILIT:
        _DURUM.setdefault("ayar", {})["fiyatStok"] = {
            "periyotDk": n["periyotDk"], "paneleYukle": n["paneleYukle"], "acik": acik,
            "sonrakiTur": time.strftime("%d.%m %H:%M", time.localtime(son_fs + n["periyotDk"] * 60)) if acik else None}
    if acik and simdi - son_fs >= n["periyotDk"] * 60:
        _calistir("fiyat_stok", is_fiyat_stok, fs_is, ayar, fs_suruyor)
        return time.time()
    return son_fs


def is_donem_takip(donem_takip_is) -> dict:

    if donem_takip_is is None:
        return {"status": "err", "hata": "dönem takibi işi bağlı değil"}
    d = donem_takip_is()
    if not isinstance(d, dict):
        return {"status": str(d)}
    return {"status": "err" if d.get("durum") in ("kor", "hata") else "ok", "durum": d.get("durum"),
            "bekleyen": d.get("bekleyen"), "ay": d.get("ayAdi"), "hata": d.get("hata")}


def _dt_tik(simdi: float, son_dt: float, donem_takip_is=None) -> float:

    if donem_takip_is is None:
        return son_dt
    try:
        try:
            from src import donem_takip as _dtk
        except ImportError:
            import donem_takip as _dtk
        ayar = _dtk.ayar_oku()
        acik = ayar.get("acik") is True
        aralik = int(_dtk.aralik_sn(datetime.fromtimestamp(simdi), ayar)) if acik else 0
    except Exception as e:
        _sessiz(e)
        return son_dt
    with _KILIT:
        _DURUM.setdefault("ayar", {})["donemTakip"] = {
            "acik": acik, "aralikDk": aralik // 60 if acik else None,
            "sonrakiTur": time.strftime("%d.%m %H:%M", time.localtime(max(simdi, son_dt + aralik))) if acik else None}
    if acik and simdi - son_dt >= aralik:
        t0 = time.time()
        _calistir("donem_takip", is_donem_takip, donem_takip_is)
        return simdi + (time.time() - t0)
    return son_dt


def is_sql_fark(snap_getir=None) -> dict:
    from src import sql_master
    snap = []
    try:
        snap = snap_getir() if snap_getir else []
    except Exception as e:
        _sessiz(e)
    return sql_master.tur(snap)


def is_defter_yedek() -> dict:
    YEDEK.mkdir(parents=True, exist_ok=True)
    damga = time.strftime("%Y%m%d_%H%M")
    kopya = 0
    for ad in ("urun_desi.json", "kampanya_kayit.json", "kayit_defteri.json",
               "sql_fark_kuyrugu.json", "sql_snapshot.json", "katilim_plan.json"):
        k = DATA / ad
        if k.exists():
            (YEDEK / f"{damga}_{ad}").write_bytes(k.read_bytes())
            kopya += 1

    for ad in ("urun_desi.json", "kampanya_kayit.json", "kayit_defteri.json",
               "sql_fark_kuyrugu.json", "sql_snapshot.json", "katilim_plan.json"):
        eski = sorted(YEDEK.glob(f"*_{ad}"))
        for e in eski[:-28]:
            try:
                e.unlink()
            except Exception as x:
                _sessiz(x)
    return {"status": "ok", "kopya": kopya}


def is_gunluk_yedek() -> dict:
    YEDEK.mkdir(parents=True, exist_ok=True)
    hedef = YEDEK / f"data_{time.strftime('%Y%m%d')}.zip"
    adet = 0
    with zipfile.ZipFile(hedef, "w", zipfile.ZIP_DEFLATED) as z:
        for yol in DATA.rglob("*"):
            if not yol.is_file():
                continue
            rel = yol.relative_to(DATA)
            if rel.parts[0] in YEDEK_HARIC_KLASOR:
                continue

            if rel.parts[:2] == ("sablonlar", "kategori") or (rel.parts[0] == "urun_yukleme" and rel.name != "dogrulama.json"):
                continue
            if rel.name.startswith(YEDEK_HARIC_ON_EK):
                continue
            try:
                z.write(yol, str(rel))
                adet += 1
            except Exception as e:
                _sessiz(e)

    for e in sorted(YEDEK.glob("data_*.zip"))[:-14]:
        try:
            e.unlink()
        except Exception as x:
            _sessiz(x)
    return {"status": "ok", "dosya": adet, "zip": hedef.name,
            "boyutKB": hedef.stat().st_size // 1024}


def _sonraki_saat(saat: int) -> float:
    simdi = datetime.now()
    hedef = simdi.replace(hour=saat, minute=0, second=0, microsecond=0)
    if hedef <= simdi:
        hedef += timedelta(days=1)
    return hedef.timestamp()


def _calistir(ad: str, fn, *a):
    t0 = time.time()
    try:
        sonuc = fn(*a)
        d = _DURUM["isler"].get(ad, {})
        _isaretle(ad, son=time.strftime("%d.%m %H:%M:%S"),
                  sure=round(time.time() - t0, 2), calisma=d.get("calisma", 0) + 1,
                  sonuc=sonuc if isinstance(sonuc, dict) else {"status": str(sonuc)})
    except Exception as e:
        d = _DURUM["isler"].get(ad, {})
        _isaretle(ad, sonHata=f"{type(e).__name__}: {str(e)[:160]}",
                  hata=d.get("hata", 0) + 1, sonHataZaman=time.strftime("%d.%m %H:%M:%S"))
        _sessiz(e)
        print(f"[zamanlayici] {ad} hata: {e}", flush=True)


def baslat(snap_getir=None, gorsel_is=None, fs_ayar=None, fs_is=None, fs_suruyor=None,
           donem_takip_is=None) -> threading.Thread | None:

    if os.environ.get("KOKPIT_ZAMANLAYICI", "1") == "0":
        print("[zamanlayici] KOKPIT_ZAMANLAYICI=0 — kapalı", flush=True)
        return None
    sql_periyot = int(os.environ.get("KOKPIT_SQL_PERIYOT_SN") or 600)
    yedek_saat = int(os.environ.get("KOKPIT_YEDEK_SAAT") or 3)
    _DURUM["baslangic"] = time.strftime("%d.%m %H:%M:%S")
    gorsel_acik = bool(gorsel_is) and os.environ.get("KOKPIT_GORSEL_HASH", "0") == "1"
    gorsel_saat = int(os.environ.get("KOKPIT_GORSEL_HASH_SAAT") or 4)
    _DURUM["ayar"] = {"sqlPeriyotSn": sql_periyot, "yedekSaat": yedek_saat,
                      "defterYedekSn": 6 * 3600,
                      "gorselHash": gorsel_saat if gorsel_acik else None,
                      "fiyatStok": {"periyotDk": 0, "paneleYukle": False, "acik": False, "sonrakiTur": None},
                      "donemTakip": {"acik": False, "aralikDk": None, "sonrakiTur": None}}

    def _dongu():
        son_fs = time.time()
        son_dt = 0.0
        time.sleep(120)
        son_sql = 0.0
        son_defter = 0.0
        sonraki_gunluk = _sonraki_saat(yedek_saat)
        sonraki_gorsel = _sonraki_saat(gorsel_saat)
        while True:
            simdi = time.time()
            if simdi - son_sql >= sql_periyot:
                _calistir("sql_fark", is_sql_fark, snap_getir)
                son_sql = time.time()
            son_fs = _fs_tik(simdi, son_fs, fs_ayar, fs_is, fs_suruyor)
            son_dt = _dt_tik(simdi, son_dt, donem_takip_is)
            if simdi - son_defter >= 6 * 3600:
                _calistir("defter_yedek", is_defter_yedek)
                son_defter = time.time()
            if simdi >= sonraki_gunluk:
                _calistir("gunluk_yedek", is_gunluk_yedek)
                sonraki_gunluk = _sonraki_saat(yedek_saat)
            if gorsel_acik and simdi >= sonraki_gorsel:
                _calistir("gorsel_hash", gorsel_is)
                sonraki_gorsel = _sonraki_saat(gorsel_saat)
            _DURUM["sonrakiGunlukYedek"] = time.strftime(
                "%d.%m %H:%M", time.localtime(sonraki_gunluk))
            time.sleep(30)

    t = threading.Thread(target=_dongu, daemon=True, name="kokpit-zamanlayici")
    t.start()
    print(f"[zamanlayici] başladı: SQL fark {sql_periyot}s · fiyat+stok ayardan (config/fiyat_stok.json, 0 = kapalı) "
          "· dönem takibi ayardan (config/donem_takip.json, varsayılan kapalı) "
          f"· defter yedeği 6s · günlük yedek {yedek_saat:02d}:00", flush=True)
    return t
