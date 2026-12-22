from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path

try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

ROOT = Path(__file__).resolve().parent.parent
KULLANICI_YOL = ROOT / "config" / "kullanicilar.json"
OTURUM_YOL = ROOT / "data" / "oturumlar.json"
TUR = 600_000
OTURUM_SN = 30 * 86400
DENEME_PENCERE_SN = 15 * 60
DENEME_AZAMI = 5
KILIT_SN = 15 * 60
COOKIE = "kokpit_oturum"

_KILIT = threading.RLock()
_OTURUM: dict = {"v": None}
_DENEME: dict = {}
_KILITLI: dict = {}


def _kullanicilar() -> dict:
    try:
        return json.loads(KULLANICI_YOL.read_text(encoding="utf-8")).get("kullanicilar") or {}
    except FileNotFoundError:
        return {}
    except Exception as e:
        _sessiz(e)
        return {}


def _kaydet_kullanicilar(k: dict) -> None:
    KULLANICI_YOL.parent.mkdir(parents=True, exist_ok=True)
    gecici = KULLANICI_YOL.with_suffix(".tmp")
    gecici.write_text(json.dumps({"kullanicilar": k}, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(gecici, KULLANICI_YOL)


def aktif_mi() -> bool:
    if os.environ.get("KOKPIT_GIRIS", "").strip() == "0":
        return False
    return bool(_kullanicilar())


def _ozet(sifre: str, tuz: bytes, tur: int | None = None) -> str:
    return hashlib.pbkdf2_hmac("sha256", sifre.encode("utf-8"), tuz, tur or TUR).hex()


def _ad_norm(ad: str) -> str:
    return str(ad or "").strip().casefold()


def kullanici_ekle(ad: str, sifre: str) -> None:

    ad = _ad_norm(ad)
    if not ad or len(ad) > 64 or any(c.isspace() for c in ad):
        raise ValueError("kullanıcı adı boş/boşluklu olamaz")
    if len(sifre or "") < 8:
        raise ValueError("şifre en az 8 karakter olmalı")
    tuz = secrets.token_bytes(16)
    with _KILIT:
        k = _kullanicilar()
        k[ad] = {"tuz": tuz.hex(), "ozet": _ozet(sifre, tuz, TUR), "tur": TUR,
                 "degisim": time.strftime("%Y-%m-%d %H:%M")}
        _kaydet_kullanicilar(k)

        o = _oturumlar()
        for oz in [oz for oz, v in o.items() if v.get("kullanici") == ad]:
            o.pop(oz, None)
        _kaydet_oturumlar()


def kullanici_sil(ad: str) -> bool:
    ad = _ad_norm(ad)
    with _KILIT:
        k = _kullanicilar()
        if ad not in k:
            return False
        k.pop(ad)
        _kaydet_kullanicilar(k)
        o = _oturumlar()
        for oz in [oz for oz, v in o.items() if v.get("kullanici") == ad]:
            o.pop(oz, None)
        _kaydet_oturumlar()
        return True


def kullanici_listesi() -> list[str]:
    return sorted(_kullanicilar())


def dogrula(ad: str, sifre: str) -> bool:
    k = _kullanicilar().get(_ad_norm(ad))
    if not k:
        _ozet(sifre or "", b"\x00" * 16, TUR)
        return False
    try:
        return hmac.compare_digest(_ozet(sifre or "", bytes.fromhex(k["tuz"]), int(k.get("tur") or TUR)),
                                   k["ozet"])
    except Exception as e:
        _sessiz(e)
        return False


def kilitli_mi(ip: str) -> int:

    with _KILIT:
        bitis = _KILITLI.get(ip, 0)
        kalan = int(bitis - time.time())
        if kalan <= 0:
            _KILITLI.pop(ip, None)
            return 0
        return kalan


def _hatali(ip: str) -> None:
    with _KILIT:
        simdi = time.time()
        z = [t for t in _DENEME.get(ip, []) if simdi - t < DENEME_PENCERE_SN] + [simdi]
        _DENEME[ip] = z
        if len(z) >= DENEME_AZAMI:
            _KILITLI[ip] = simdi + KILIT_SN
            _DENEME.pop(ip, None)
            print(f"[giris] {ip}: {DENEME_AZAMI} hatalı deneme — {KILIT_SN // 60} dk kilit", flush=True)


def _oturumlar() -> dict:
    with _KILIT:
        if _OTURUM["v"] is None:
            try:
                _OTURUM["v"] = json.loads(OTURUM_YOL.read_text(encoding="utf-8"))
            except FileNotFoundError:
                _OTURUM["v"] = {}
            except Exception as e:
                _sessiz(e)
                _OTURUM["v"] = {}
        return _OTURUM["v"]


def _kaydet_oturumlar() -> None:
    with _KILIT:
        try:
            simdi = time.time()
            o = {k: v for k, v in _oturumlar().items() if v.get("bitis", 0) > simdi}
            _OTURUM["v"] = o
            OTURUM_YOL.parent.mkdir(parents=True, exist_ok=True)
            gecici = OTURUM_YOL.with_suffix(".tmp")
            gecici.write_text(json.dumps(o, ensure_ascii=False), encoding="utf-8")
            os.replace(gecici, OTURUM_YOL)
        except Exception as e:
            _sessiz(e)


def _belirtec_ozeti(belirtec: str) -> str:
    return hashlib.sha256(str(belirtec or "").encode("utf-8")).hexdigest()


def giris_yap(ad: str, sifre: str, ip: str) -> tuple[str | None, str]:

    kalan = kilitli_mi(ip)
    if kalan:
        return None, f"Çok fazla hatalı deneme. {kalan // 60 + 1} dk sonra tekrar deneyin."
    if not dogrula(ad, sifre):
        _hatali(ip)
        print(f"[giris] hatalı giriş: ip={ip}", flush=True)
        return None, "Kullanıcı adı veya şifre hatalı."
    belirtec = secrets.token_urlsafe(32)
    with _KILIT:
        _oturumlar()[_belirtec_ozeti(belirtec)] = {
            "kullanici": _ad_norm(ad), "bitis": time.time() + OTURUM_SN, "ip": ip,
            "olusturma": time.strftime("%Y-%m-%d %H:%M")}
        _DENEME.pop(ip, None)
        _kaydet_oturumlar()
    print(f"[giris] {_ad_norm(ad)} giriş yaptı (ip={ip})", flush=True)
    return belirtec, "ok"


def oturum_kullanici(belirtec: str | None) -> str | None:
    if not belirtec:
        return None
    with _KILIT:
        v = _oturumlar().get(_belirtec_ozeti(belirtec))
        if not v or v.get("bitis", 0) <= time.time():
            return None
        if v.get("kullanici") not in _kullanicilar():
            return None
        return v["kullanici"]


def cikis_yap(belirtec: str | None) -> None:
    if not belirtec:
        return
    with _KILIT:
        if _oturumlar().pop(_belirtec_ozeti(belirtec), None) is not None:
            _kaydet_oturumlar()
