from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path

try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

ROOT = Path(__file__).resolve().parent.parent
YOL = ROOT / "data" / "kampanya_komisyon_defteri.json"


ONCELIK = {
    "hb-avantajli": 0,
    "hb-sepet": 1,
    "ty-flas": 0,
    "ty-plus": 1,
    "ty-komisyon-teklifi": 2,
}
FIYAT_TOLERANS = 1.01

_KILIT = threading.Lock()
_BELLEK: dict = {"v": None}


def kod_norm(kod) -> str:

    k = str(kod or "").strip().upper()
    return k[3:] if k.startswith("CLH") else k


def ms(deger, ref_ms=None):

    if deger is None or deger == "":
        return None
    if isinstance(deger, (int, float)):
        n = float(deger)
        return int(n if n > 10_000_000_000 else n * 1000)
    metin = str(deger).strip()
    try:
        return int(datetime.fromisoformat(metin.replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        pass
    for bicim in ("%d.%m.%Y %H:%M", "%d.%m.%Y"):
        try:
            return int(datetime.strptime(metin, bicim).timestamp() * 1000)
        except ValueError:
            pass
    try:
        gun = datetime.strptime(metin, "%d.%m %H:%M")
    except ValueError:
        return None
    ref = datetime.fromtimestamp((ref_ms or time.time() * 1000) / 1000)
    aday = gun.replace(year=ref.year)
    if (ref - aday).days > 180:
        aday = aday.replace(year=ref.year + 1)
    return int(aday.timestamp() * 1000)


def _anahtar(pz, kod, kaynak, kampanya_id, kom) -> str:
    return "|".join([str(pz), kod_norm(kod), str(kaynak), str(kampanya_id or ""),
                     "" if kom is None else f"{float(kom):g}"])


def _oku() -> dict:
    if _BELLEK["v"] is not None:
        return _BELLEK["v"]
    try:
        d = json.loads(YOL.read_text(encoding="utf-8"))
        if not isinstance(d, dict) or not isinstance(d.get("kayitlar"), dict):
            raise ValueError("defter biçimi bozuk")
    except FileNotFoundError:
        d = {"surum": 1, "kayitlar": {}}
    except Exception as e:

        print(f"[komisyon-defteri] okunamadı, yedeklenip boş başlanıyor: {e!r}",
              flush=True)
        try:
            YOL.replace(YOL.with_suffix(f".bozuk_{int(time.time())}.json"))
        except Exception as _sh:
            _sessiz(_sh)
        d = {"surum": 1, "kayitlar": {}}
    _BELLEK["v"] = d
    return d


def _yaz(d: dict) -> None:
    YOL.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(YOL) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(d, ensure_ascii=False))
    os.replace(tmp, YOL)


def senkronla(pz: str, kaynak: str, gozlenen: list, simdi_ms=None) -> dict:

    simdi = int(simdi_ms or time.time() * 1000)
    yeni = guncel = kapanan = 0
    with _KILIT:
        d = _oku()
        kayitlar = d["kayitlar"]
        gorulen = set()
        for g in gozlenen or []:
            kod = kod_norm(g.get("kod"))
            bas = ms(g.get("bas"))
            bitis = ms(g.get("bitis"))
            kom = g.get("kom")
            baremler = g.get("baremler") or None
            if not kod or bas is None or (kom is None and not baremler):
                continue
            a = _anahtar(pz, kod, kaynak, g.get("kampanyaId"), kom)
            gorulen.add(a)
            k = kayitlar.get(a)
            govde = {
                "pz": pz, "kod": kod, "kaynak": kaynak,
                "kampanyaId": g.get("kampanyaId"), "ad": g.get("ad") or "",
                "kom": None if kom is None else float(kom),
                "bas": bas, "bitis": bitis,
                "fiyatUst": g.get("fiyatUst"), "baremler": baremler,
            }
            if k is None:
                kayitlar[a] = {**govde, "ilkGorulme": simdi, "sonGorulme": simdi,
                               "kapandi": False}
                yeni += 1
            else:
                k.update(govde)
                k["sonGorulme"] = simdi
                k["kapandi"] = False
                guncel += 1
        for a, k in kayitlar.items():
            if (k.get("pz") != pz or k.get("kaynak") != kaynak or a in gorulen
                    or k.get("kapandi")):
                continue
            son = k.get("sonGorulme") or simdi
            if k.get("bitis") is None or k["bitis"] > son:
                k["bitis"] = son
            k["kapandi"] = True
            kapanan += 1
        if yeni or guncel or kapanan:
            d["guncellendi"] = simdi
            try:
                _yaz(d)
            except Exception as e:
                print(f"[komisyon-defteri] yazılamadı: {e!r}", flush=True)
    if yeni or kapanan:
        print(f"[komisyon-defteri] {pz}/{kaynak}: +{yeni} yeni · {kapanan} kapandı "
              f"· {guncel} güncel", flush=True)
    return {"yeni": yeni, "guncel": guncel, "kapanan": kapanan}


def _barem_kom(baremler: list, fiyat):
    if fiyat is None:
        return None
    for b in baremler or []:
        mn, mk = b.get("min"), b.get("maks")
        if (mn is None or fiyat >= float(mn) - 0.01) and \
                (mk is None or fiyat <= float(mk) + 0.01):
            return b.get("kom")
    return None


def bul(pz: str, kodlar, tarih_ms, birim_fiyat=None):

    if not tarih_ms:
        return None
    t = float(tarih_ms)
    istenen = {kod_norm(k) for k in (kodlar or []) if k}
    istenen.discard("")
    if not istenen:
        return None
    adaylar = []
    with _KILIT:
        for k in _oku()["kayitlar"].values():
            if k.get("pz") != pz or k.get("kod") not in istenen:
                continue
            if k.get("bas") is None or t < k["bas"]:
                continue
            if k.get("bitis") is not None and t > k["bitis"]:
                continue
            if k.get("baremler"):
                kom = _barem_kom(k["baremler"], birim_fiyat)
            else:
                ust = k.get("fiyatUst")
                if (ust is not None and birim_fiyat is not None
                        and float(birim_fiyat) > float(ust) * FIYAT_TOLERANS):
                    continue
                kom = k.get("kom")
            if kom is None:
                continue
            adaylar.append({**k, "komUygulanan": float(kom)})
    if not adaylar:
        return None
    adaylar.sort(key=lambda k: (ONCELIK.get(k.get("kaynak"), 9), -(k.get("bas") or 0)))
    return adaylar[0]


def ozet() -> dict:
    with _KILIT:
        kay = list(_oku()["kayitlar"].values())
    sayac: dict = {}
    for k in kay:
        a = f"{k.get('pz')}/{k.get('kaynak')}"
        sayac[a] = sayac.get(a, 0) + 1
    return {"toplam": len(kay), "kaynaklar": sayac,
            "acik": sum(1 for k in kay if not k.get("kapandi"))}
