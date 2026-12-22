from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

ROOT = Path(__file__).resolve().parent.parent
LOG_YOL = ROOT / "data" / "panel_gozlem.jsonl"
DURUM_YOL = ROOT / "data" / "panel_gozlem_durum.json"
_KILIT = threading.Lock()
_LOG_AZAMI_BAYT = 1_500_000
_LOG_AZAMI_SATIR = 4000
_DURUM_OMUR_MS = 60 * 86400 * 1000

TIP_AD = {"afe": "AFE", "kom": "Komisyon teklifi", "hb-sepet": "HB sepet kampanyası",
          "hb-av": "HB avantajlı teklif"}


def _durum_oku() -> dict:
    try:
        d = json.loads(DURUM_YOL.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _durum_yaz(d: dict) -> None:
    DURUM_YOL.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(DURUM_YOL) + ".%d.tmp" % os.getpid()
    Path(tmp).write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, DURUM_YOL)


def _anahtar(tip, donem, anahtar) -> str:
    return "%s|%s|%s" % (tip, donem or "", anahtar)


def _mesaj(tur: str, g: dict) -> str:
    ad = TIP_AD.get(g.get("tip"), str(g.get("tip")))
    ayr = (" · " + str(g["ayrinti"])) if g.get("ayrinti") else ""
    ne = "%s %s%s" % (ad, g.get("anahtar"), ayr)
    if tur == "yok_sayildi":
        return ("%s — panel 'katıldın' gösteriyor ama Kampanyalar ekranından katılım yok "
                "(başka kampanyanın fiyatına denk geliyor olabilir) → katılım SAYILMADI" % ne)
    if tur == "devralindi":
        return "%s — kullanıcı onayıyla programın katılım kaydına DEVRALINDI (artık katıldı sayılır)" % ne
    return "%s — panelin 'katıldın' işareti kalktı (yok sayılan kayıt kapandı)" % ne


def _log_yaz(olaylar: list) -> None:
    if not olaylar:
        return
    LOG_YOL.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_YOL, "a", encoding="utf-8") as f:
        for o in olaylar:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    try:
        if LOG_YOL.stat().st_size > _LOG_AZAMI_BAYT:
            satirlar = LOG_YOL.read_text(encoding="utf-8").splitlines()[-_LOG_AZAMI_SATIR:]
            tmp = str(LOG_YOL) + ".%d.tmp" % os.getpid()
            Path(tmp).write_text("\n".join(satirlar) + "\n", encoding="utf-8")
            os.replace(tmp, LOG_YOL)
    except Exception as e:
        _sessiz(e)


def isle(gozlemler: list, kapsam: list, bildir=None) -> dict:

    simdi = time.time() * 1000
    etiket = time.strftime("%d.%m %H:%M")
    kapsam_set = {(str(t), str(d or "")) for t, d in (kapsam or [])}
    with _KILIT:
        durum = _durum_oku()
        simdiki: dict = {}
        hepsi: dict = {}
        for g in gozlemler or []:
            kk = _anahtar(g.get("tip"), g.get("donem"), g.get("anahtar"))
            hepsi[kk] = g
            if g.get("panel") and not g.get("program"):
                simdiki[kk] = g
        olaylar, yeni_bk, kalkan_bk = [], [], []
        degisti = False
        for k, g in simdiki.items():
            if k in durum:
                if durum[k].get("ayrinti") != g.get("ayrinti"):
                    durum[k]["ayrinti"] = g.get("ayrinti")
                    degisti = True
                continue
            durum[k] = {"tip": g.get("tip"), "donem": g.get("donem") or "", "anahtar": g.get("anahtar"),
                        "kimlik": g.get("kimlik"), "ayrinti": g.get("ayrinti"), "ilk": simdi}
            olaylar.append({"z": simdi, "zaman": etiket, "tur": "yok_sayildi", "tip": g.get("tip"),
                            "donem": g.get("donem") or "", "anahtar": g.get("anahtar"), "kimlik": g.get("kimlik"),
                            "ayrinti": g.get("ayrinti"), "mesaj": _mesaj("yok_sayildi", g)})
            yeni_bk.append(str(g.get("anahtar")))
        for k in list(durum.keys()):
            v = durum[k]
            if k in simdiki:
                continue
            if (str(v.get("tip")), str(v.get("donem") or "")) not in kapsam_set:
                if simdi - float(v.get("ilk") or simdi) > _DURUM_OMUR_MS:
                    del durum[k]
                    degisti = True
                continue
            g = hepsi.get(k) or {}
            tur = "devralindi" if (g.get("panel") and g.get("program")) else "isaret_kalkti"
            olaylar.append({"z": simdi, "zaman": etiket, "tur": tur, "tip": v.get("tip"),
                            "donem": v.get("donem") or "", "anahtar": v.get("anahtar"), "kimlik": v.get("kimlik"),
                            "ayrinti": v.get("ayrinti"), "mesaj": _mesaj(tur, v)})
            if tur == "isaret_kalkti":
                kalkan_bk.append(str(v.get("anahtar")))
            del durum[k]
        if olaylar or degisti:
            try:
                _log_yaz(olaylar)
                _durum_yaz(durum)
            except Exception as e:
                _sessiz(e)
        toplam = len(durum)
    if yeni_bk:
        print("[panel-gozlem] %d üründe panel 'katıldın' gösteriyor ama programdan katılım yok → SAYILMADI"
              % len(yeni_bk), flush=True)
    if kalkan_bk:
        print("[panel-gozlem] %d yok sayılan panel işareti kalktı" % len(kalkan_bk), flush=True)
    if bildir and (yeni_bk or kalkan_bk):
        try:
            parca = []
            if yeni_bk:
                parca.append("%d ürün: panel 'katıldın' diyor, programdan katılım yok → sayılmadı" % len(yeni_bk))
            if kalkan_bk:
                parca.append("%d işaret panelden kalktı" % len(kalkan_bk))
            bildir("; ".join(parca), (yeni_bk + kalkan_bk)[:200])
        except Exception as e:
            _sessiz(e)
    return {"yeni": len(yeni_bk), "kalkan": len(kalkan_bk), "toplam": toplam}


def oku(adet: int = 100, tip: str = "", anahtar: str = "", sonra_ms: float = 0) -> list:

    try:
        satirlar = LOG_YOL.read_text(encoding="utf-8").splitlines()
    except Exception:
        return []
    cikan = []
    for s in reversed(satirlar):
        try:
            o = json.loads(s)
        except Exception:
            continue
        if sonra_ms and float(o.get("z") or 0) <= float(sonra_ms):
            break
        if tip and o.get("tip") != tip:
            continue
        if anahtar and str(o.get("anahtar")) != str(anahtar):
            continue
        cikan.append(o)
        if len(cikan) >= max(1, min(int(adet or 100), 1000)):
            break
    return cikan


def yok_sayilanlar(tip: str = "") -> dict:

    d = _durum_oku()
    return {k: v for k, v in d.items() if not tip or v.get("tip") == tip}


def ozet() -> dict:
    sayim: dict = {}
    for v in _durum_oku().values():
        sayim[v.get("tip")] = sayim.get(v.get("tip"), 0) + 1
    return {"yokSayilan": sayim, "toplam": sum(sayim.values())}
