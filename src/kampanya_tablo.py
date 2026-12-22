from __future__ import annotations

import time
from typing import Any

DURUMLAR = ("Katıldım", "Katılabilirim", "Taslak", "Onay bekliyor", "Uygun değil")


def _f(v) -> float | None:
    try:
        if v is None or v == "":
            return None
        return float(v)
    except Exception:
        return None


def _temel(u: dict) -> dict:
    return {
        "barkod": str(u.get("barkod") or ""), "kod": u.get("kod") or "",
        "ad": u.get("ad") or "", "marka": u.get("marka") or "",
        "img": u.get("img"), "stok": u.get("stok"),
        "fiyat": _f(u.get("fiyat")), "kargo": _f(u.get("kargo")),
        "desi": u.get("desi"), "komNormal": _f(u.get("komNormal")),
        "buybox": u.get("buybox"),
    }


def _afe_satiri(u: dict, donemler: list[dict]) -> dict | None:
    y = u.get("yildiz") or {}
    if not y:
        return None
    ka = u.get("karYildiz") or {}
    akt = u.get("yildizAktif") or {}
    kademeler = []
    for ad, etiket in (("one", "1★"), ("two", "2★"), ("three", "3★")):
        if y.get(ad) is not None:
            kademeler.append({"kademe": etiket, "fiyat": _f(y.get(ad)),
                              "kar": _f(ka.get(ad)), "aktif": bool(akt.get(ad))})
    if not kademeler:
        return None
    aktif = [k for k in kademeler if k["aktif"]]
    katildi = bool(u.get("katildiAfe")) or bool(aktif)
    en_iyi = max((k for k in kademeler if k["kar"] is not None),
                 key=lambda k: k["kar"], default=None)
    secili = aktif[0] if aktif else en_iyi
    donem = next((d for d in donemler if d.get("kaynak") == "TY"), {})
    r = _temel(u)
    r.update({
        "pz": "TY", "tur": "AFE", "kampanya": donem.get("title") or "AFE",
        "bas": u.get("badgeBas") or donem.get("bas"),
        "bitis": u.get("badgeBitis") or donem.get("bitis"),
        "durum": "Katıldım" if katildi else "Katılabilirim",
        "kampanyaFiyat": secili["fiyat"] if secili else None,
        "kar": secili["kar"] if secili else None,
        "komisyon": _f(u.get("komBadge")) if u.get("komBadge") is not None else _f(u.get("komNormal")),
        "detay": {"kademeler": kademeler, "katilimZaman": u.get("katilimZaman"),
                  "cikisZaman": u.get("cikisZaman")},
    })
    return r


def _flash_satiri(u: dict) -> dict | None:
    fl = u.get("flash") or {}
    tarihler = fl.get("tarihler") or []
    if not fl or (not tarihler and not fl.get("aktif")):
        return None
    now = time.time() * 1000
    katilan = [t for t in tarihler if t.get("katildi")]
    gelecek = sorted((t for t in tarihler if (t.get("tarih") or 0) >= now - 86400000),
                     key=lambda t: t.get("tarih") or 0)
    secili = (katilan or gelecek or tarihler)[0]
    katildi = bool(fl.get("aktif")) or bool(katilan)
    r = _temel(u)
    r.update({
        "pz": "TY", "tur": "Flaş",
        "kampanya": "Flaş " + ("Günlük" if secili.get("tip") == "DAILY" else str(secili.get("tip") or "")),
        "bas": secili.get("tarih"), "bitis": secili.get("tarih"),
        "durum": "Katıldım" if katildi else "Katılabilirim",
        "kampanyaFiyat": _f(secili.get("fiyat")), "kar": _f(secili.get("kar")),
        "komisyon": _f(u.get("komFlash")) if u.get("komFlash") is not None else _f(u.get("komNormal")),
        "detay": {"tarihSayisi": len(tarihler), "katilanTarih": len(katilan),
                  "tarihler": [{"tarihStr": t.get("tarihStr"), "fiyat": t.get("fiyat"),
                                "kar": t.get("kar"), "katildi": bool(t.get("katildi"))}
                               for t in tarihler[:12]]},
    })
    return r


def _kom_satiri(u: dict) -> dict | None:
    tk = u.get("komTeklif") or []
    if not tk:
        return None
    sched = [t for t in tk if t.get("scheduled")]
    aktif = [t for t in tk if t.get("aktif")]
    en_iyi = max((t for t in tk if _f(t.get("kar")) is not None),
                 key=lambda t: _f(t.get("kar")), default=None)
    secili = (sched or en_iyi and [en_iyi] or aktif or tk)[0]
    ara = secili.get("tarihAralik") or [None, None]
    r = _temel(u)
    r.update({
        "pz": "TY", "tur": "Komisyon", "kampanya": "Komisyon teklifi " + str(secili.get("barem") or ""),
        "bas": ara[0] if len(ara) > 0 else None, "bitis": ara[1] if len(ara) > 1 else None,
        "durum": "Katıldım" if sched else "Katılabilirim",
        "kampanyaFiyat": _f(secili.get("fiyat")), "kar": _f(secili.get("kar")),
        "komisyon": _f(secili.get("kom")),
        "detay": {"baremler": [{"barem": t.get("barem"), "fiyat": t.get("fiyat"), "kom": t.get("kom"),
                                "kar": t.get("kar"), "aktif": bool(t.get("aktif")),
                                "scheduled": bool(t.get("scheduled"))} for t in tk]},
    })
    return r


def _plus_satiri(u: dict) -> dict | None:
    pl = u.get("plusListe") or []
    p = u.get("plus") or {}
    if not pl and not p:
        return None
    katilan = [x for x in pl if x.get("katildi")]
    secili = (katilan or pl or [p])[0]
    ara = secili.get("tarihAralik") or [None, None]
    r = _temel(u)
    r.update({
        "pz": "TY", "tur": "Plus", "kampanya": "Trendyol Plus",
        "bas": ara[0] if len(ara) > 0 else None, "bitis": ara[1] if len(ara) > 1 else None,
        "durum": "Katıldım" if (katilan or p.get("katildi")) else "Katılabilirim",
        "kampanyaFiyat": _f(secili.get("aday") or secili.get("fiyat")), "kar": _f(secili.get("kar")),
        "komisyon": _f(secili.get("kom")),
        "detay": {"grupId": secili.get("grupId"), "limit": secili.get("limit")},
    })
    return r


def _hb_satirlari(u: dict) -> list[dict]:
    ks = u.get("hbKampanyalar") or []
    if not ks:
        return []

    tekil: dict[tuple, dict] = {}
    for k in ks:
        anahtar = (str(k.get("id")), k.get("tip") or "sepet")
        if anahtar not in tekil or (k.get("katildi") and not tekil[anahtar].get("katildi")):
            tekil[anahtar] = k
    out = []
    for (_id, tip), k in tekil.items():
        katildi = bool(k.get("katildi")) or (tip != "avantajli" and bool(u.get("hbKatildi")))
        r = _temel(u)
        r.update({
            "pz": "HB", "tur": "Avantajlı" if tip == "avantajli" else "Sepet",
            "kampanya": k.get("ad") or ("Avantajlı" if tip == "avantajli" else "Sepet"),
            "bas": None, "bitis": k.get("bitis"),
            "durum": "Katıldım" if katildi else "Katılabilirim",
            "kampanyaFiyat": _f(k.get("appliedFiyat") if katildi and k.get("appliedFiyat") else k.get("kampanyaFiyat")),
            "kar": _f(k.get("kar")),
            "komisyon": _f(k.get("komKampanya")) if k.get("komKampanya") is not None else _f(k.get("komNormal")),
            "detay": {"indirim": k.get("indirim"), "komIndirim": k.get("komIndirim"),
                      "sku": k.get("sku"), "yildiz": k.get("yildiz"), "hbId": k.get("id")},
        })
        out.append(r)
    return out


def satirlar(masa: dict) -> list[dict]:

    donemler = masa.get("afeDonemler") or []
    out: list[dict] = []
    for u in masa.get("urunler") or []:
        for r in (_afe_satiri(u, donemler), _flash_satiri(u), _kom_satiri(u), _plus_satiri(u)):
            if r:
                out.append(r)
        out.extend(_hb_satirlari(u))
    for i, r in enumerate(out):
        r["sira"] = i
        f, kf = r.get("fiyat"), r.get("kampanyaFiyat")
        r["indirimYuzde"] = (round((1 - kf / f) * 100, 1) if f and kf and f > 0 else None)
        r["karYuzde"] = (round(r["kar"] / kf * 100, 1) if r.get("kar") is not None and kf else None)
    return out


def ozet(satir_listesi: list[dict]) -> dict:
    s: dict[str, Any] = {"toplam": len(satir_listesi), "pz": {}, "tur": {}, "durum": {}}
    for r in satir_listesi:
        s["pz"][r["pz"]] = s["pz"].get(r["pz"], 0) + 1
        s["tur"][r["tur"]] = s["tur"].get(r["tur"], 0) + 1
        s["durum"][r["durum"]] = s["durum"].get(r["durum"], 0) + 1
    return s
