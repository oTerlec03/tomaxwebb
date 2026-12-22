from __future__ import annotations

import calendar
import json
import math
import os
import re
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    try:
        from hata_log import sessiz as _sessiz
    except ImportError:
        def _sessiz(hata=None, derinlik=1):
            return None

ROOT = Path(__file__).resolve().parent.parent
AYAR_YOL = ROOT / "config" / "donem_takip.json"
DURUM_YOL = ROOT / "data" / "donem_takip_durum.json"
OLAY_YOL = ROOT / "data" / "donem_takip_olay.jsonl"

AY_ADLARI = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim",
             "Kasım", "Aralık"]

AYAR_VARSAYILAN = {"acik": False, "normal_dk": 60, "ay_sonu_dk": 15, "ay_sonu_gun": 5}

_ARALIK = {"normal_dk": (5, 1440), "ay_sonu_dk": (5, 1440), "ay_sonu_gun": (0, 15)}
_DOGRU = ("1", "true", "evet", "on", "yes", "acik", "açık")
_YANLIS = ("0", "false", "hayir", "hayır", "off", "no", "kapali", "kapalı")
ILK_GORULME_SAKLA_GUN = 120

_KILIT = threading.Lock()
_AYAR_KILIT = threading.Lock()


def _zaman(simdi=None) -> datetime:

    if simdi is None:
        return datetime.now()
    if isinstance(simdi, datetime):
        return simdi
    return datetime.fromtimestamp(float(simdi))


def _ms(v):

    if v is None or isinstance(v, bool):
        return None
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _oku_json(yol: Path):
    try:
        return json.loads(Path(yol).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except Exception as e:
        _sessiz(e)
        return None


def _yaz_atomik(yol: Path, veri) -> None:

    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    tmp = yol.with_name(f"{yol.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        tmp.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")
        for deneme in range(5):
            try:
                os.replace(tmp, yol)
                return
            except PermissionError:
                if deneme == 4:
                    raise
                time.sleep(0.05)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except Exception as e:
                _sessiz(e)


def _olay_ekle(yol: Path, olaylar: list) -> None:
    if not olaylar:
        return
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    with open(yol, "a", encoding="utf-8") as f:
        for o in olaylar:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")


def _bool_coz(v):

    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)) and v in (0, 1):
        return bool(v)
    s = str(v).strip().casefold() if v is not None else ""
    if s in _DOGRU:
        return True
    if s in _YANLIS:
        return False
    return None


def _tamsayi_coz(v):

    if isinstance(v, bool) or v is None:
        return None
    try:
        f = float(str(v).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f) or f != int(f):
        return None
    return int(f)


def _ayar_normalize(ham) -> dict:

    a = ham if isinstance(ham, dict) else {}
    s = dict(AYAR_VARSAYILAN)
    b = _bool_coz(a.get("acik")) if "acik" in a else None
    s["acik"] = b is True
    for k, (alt, ust) in _ARALIK.items():
        n = _tamsayi_coz(a.get(k)) if k in a else None
        if n is not None and alt <= n <= ust:
            s[k] = n
    return s


def ayar_oku(yol=None) -> dict:

    return _ayar_normalize(_oku_json(Path(yol) if yol else AYAR_YOL))


def ayar_kaydet(g: dict, yol=None) -> dict:

    if not isinstance(g, dict):
        raise ValueError("ayar sözlük olmalı")
    hedef = Path(yol) if yol else AYAR_YOL
    with _AYAR_KILIT:
        yeni = ayar_oku(hedef)
        if "acik" in g:
            b = _bool_coz(g["acik"])
            if b is None:
                raise ValueError("acik true/false olmalı")
            yeni["acik"] = b
        for k, (alt, ust) in _ARALIK.items():
            if k not in g:
                continue
            n = _tamsayi_coz(g[k])
            if n is None or not alt <= n <= ust:
                raise ValueError(f"{k} {alt}–{ust} arası tam sayı olmalı")
            yeni[k] = n
        _yaz_atomik(hedef, yeni)
    return dict(yeni)


def hedef_ay(simdi=None) -> tuple:

    t = _zaman(simdi)
    return (t.year + 1, 1) if t.month == 12 else (t.year, t.month + 1)


def _ay_araligi_ms(yil: int, ay: int) -> tuple:

    bas = datetime(yil, ay, 1)
    son = datetime(yil + 1, 1, 1) if ay == 12 else datetime(yil, ay + 1, 1)
    return int(bas.timestamp() * 1000), int(son.timestamp() * 1000)


def aralik_sn(simdi, ayar) -> int:

    t = _zaman(simdi)
    a = _ayar_normalize(ayar)
    son_gun = calendar.monthrange(t.year, t.month)[1]
    if a["ay_sonu_gun"] > 0 and t.day > son_gun - a["ay_sonu_gun"]:
        return a["ay_sonu_dk"] * 60
    return a["normal_dk"] * 60


def degerlendir(gruplu: dict, kayitli_idler: set, simdi=None) -> dict:

    t = _zaman(simdi)
    yil, ay = hedef_ay(t)
    bas_ms, son_ms = _ay_araligi_ms(yil, ay)
    simdi_ms = int(t.timestamp() * 1000)
    kayitli = {str(x).strip() for x in (kayitli_idler or ())}
    gorulen: set = set()
    liste = []
    gruplar = (gruplu or {}).get("gruplar") if isinstance(gruplu, dict) else None
    for g in gruplar or []:
        for c in (g or {}).get("kampanyalar") or []:
            if not isinstance(c, dict) or c.get("id") is None:
                continue
            anahtar = str(c.get("id")).strip()
            bas = _ms(c.get("bas"))
            if anahtar in gorulen or bas is None or not (bas_ms <= bas < son_ms):
                continue
            gorulen.add(anahtar)
            sk = _ms(c.get("sonKatilim"))
            katildi = anahtar in kayitli
            liste.append({"id": c.get("id"), "baslik": c.get("baslik"), "bas": bas, "bitis": _ms(c.get("bitis")),
                          "sonKatilim": sk, "katildi": katildi,
                          "kapandi": (not katildi) and sk is not None and sk < simdi_ms})
    liste.sort(key=lambda k: (k["bas"], str(k.get("baslik") or ""), str(k["id"])))
    acik = [k for k in liste if not k["katildi"] and not k["kapandi"]]
    sk_list = [k["sonKatilim"] for k in acik if k["sonKatilim"] is not None]
    durum = "yok" if not liste else ("acik" if acik else "tamam")
    return {"yil": yil, "ay": ay, "ayAdi": AY_ADLARI[ay - 1], "kampanyalar": liste,
            "bekleyen": len(acik), "kapanan": sum(1 for k in liste if k["kapandi"]),
            "sonKatilim": min(sk_list) if sk_list else None, "durum": durum}


_YETKI_RE = re.compile(r"(?<!\d)401(?!\d)")


def _yetki_hatasi(e: BaseException) -> bool:

    if any("yetkisiz" in k.__name__.casefold() for k in type(e).__mro__):
        return True
    m = str(e).casefold()
    return ("oturum" in m or "auth_token" in m or "panel_token" in m or "cdp" in m
            or bool(_YETKI_RE.search(m)))


def _bos_durum(t: datetime) -> dict:
    yil, ay = hedef_ay(t)
    return {"durum": "yok", "yil": yil, "ay": ay, "ayAdi": AY_ADLARI[ay - 1], "kampanyalar": [], "bekleyen": 0,
            "kapanan": 0, "sonKatilim": None, "guncellendi": None, "guncellendiTs": None, "hata": None,
            "ilkGorulme": {}}


def tur(kampanya_getir, kayitli_getir, simdi=None, durum_yol=None, olay_yol=None) -> dict:

    t = _zaman(simdi)
    dyol = Path(durum_yol) if durum_yol else DURUM_YOL
    oyol = Path(olay_yol) if olay_yol else OLAY_YOL
    damga, damga_ts = t.strftime("%d.%m %H:%M"), t.timestamp()
    sonuc, hata = None, None
    try:
        gruplu = kampanya_getir()
        if not isinstance(gruplu, dict):
            raise RuntimeError(f"kampanya listesi beklenmeyen biçimde: {type(gruplu).__name__}")
        kayitli = {str(x).strip() for x in (kayitli_getir() or ())}
        sonuc = degerlendir(gruplu, kayitli, t)
    except Exception as e:
        hata = e
    with _KILIT:
        onceki = _oku_json(dyol)
        onceki = onceki if isinstance(onceki, dict) else None
        if hata is not None:

            yeni = dict(onceki) if onceki else _bos_durum(t)
            yeni["durum"] = "kor" if _yetki_hatasi(hata) else "hata"
            yeni["hata"] = f"{type(hata).__name__}: {str(hata)[:300]}"
            yeni["sonDeneme"], yeni["sonDenemeTs"] = damga, damga_ts
            _yaz_atomik(dyol, yeni)
            return yeni
        ilk = dict((onceki or {}).get("ilkGorulme") or {})
        olaylar = []
        for k in sonuc["kampanyalar"]:
            a = str(k["id"])
            if a not in ilk:
                ilk[a] = t.isoformat(timespec="seconds")
                olaylar.append({"tur": "yeni_kampanya", "zaman": ilk[a], "id": k["id"], "baslik": k["baslik"],
                                "bas": k["bas"], "sonKatilim": k["sonKatilim"], "katildi": k["katildi"],
                                "yil": sonuc["yil"], "ay": sonuc["ay"], "ayAdi": sonuc["ayAdi"]})
            k["ilkGorulme"] = ilk[a]

        guncel = {str(k["id"]) for k in sonuc["kampanyalar"]}
        sinir = t - timedelta(days=ILK_GORULME_SAKLA_GUN)
        for a, z in list(ilk.items()):
            if a in guncel:
                continue
            try:
                if datetime.fromisoformat(str(z)) < sinir:
                    del ilk[a]
            except ValueError:
                del ilk[a]
        yeni = dict(sonuc, hata=None, guncellendi=damga, guncellendiTs=damga_ts, sonDeneme=damga,
                    sonDenemeTs=damga_ts, ilkGorulme=ilk)
        _yaz_atomik(dyol, yeni)
        try:
            _olay_ekle(oyol, olaylar)
        except Exception as e:
            _sessiz(e)
    return yeni


def ozet(durum_yol=None, simdi=None, ayar_yol=None) -> dict:

    t = _zaman(simdi)
    takip_acik = ayar_oku(ayar_yol)["acik"]
    d = _oku_json(Path(durum_yol) if durum_yol else DURUM_YOL)
    if not isinstance(d, dict):
        yil, ay = hedef_ay(t)
        return {"durum": "bilinmiyor", "bekleyen": 0, "yil": yil, "ay": ay, "ayAdi": AY_ADLARI[ay - 1],
                "sonKatilim": None, "guncellendi": None, "kor": False, "hata": None, "takipAcik": takip_acik}
    durum = d.get("durum")
    bekleyen = d.get("bekleyen") if isinstance(d.get("bekleyen"), int) else 0
    try:
        bayat = (int(d.get("yil")), int(d.get("ay"))) < hedef_ay(t)
    except (TypeError, ValueError):
        bayat = True
    if bayat:
        bekleyen = 0
        if durum != "kor":
            durum = "eski"
    ay = d.get("ay")
    return {"durum": durum, "bekleyen": bekleyen, "yil": d.get("yil"), "ay": ay,
            "ayAdi": d.get("ayAdi") or (AY_ADLARI[ay - 1] if isinstance(ay, int) and 1 <= ay <= 12 else None),
            "sonKatilim": d.get("sonKatilim"), "guncellendi": d.get("guncellendi"), "kor": durum == "kor",
            "hata": d.get("hata"), "takipAcik": takip_acik}
