from __future__ import annotations

import time

try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

PARCA = 50
ARA_SN = 0.15
BUTCE_SN = 45.0
KUCUK_ISTEK = 300
GENEL_AD = "başka sepet kampanyası"
SEMSIYE_AD = "başka tür kampanya"
_CANLI = ("ongoing", "active", "available", "devam ediyor")


def canli(k) -> bool:

    d = str((k or {}).get("durum") or "").strip().lower()
    return (not d) or d in _CANLI


def satirlar(hd) -> list:
    return [k for k in ((hd or {}).get("urunler") or []) if isinstance(k, dict)]


def ic_listesi(k) -> list:
    return [ic for ic in (((k or {}).get("teklif") or {}).get("urunler") or []) if isinstance(ic, dict)]


def _sku(ic) -> str:
    return str(ic.get("sku") or "")


def _kume(skular) -> set:
    return {str(s) for s in (skular or ()) if s}


def _katilimli_diger(hd, sku: str, haric: set) -> str | None:

    for k in satirlar(hd):
        if str(k.get("barkod") or "") in haric or not canli(k):
            continue
        for ic in ic_listesi(k):
            if ic.get("katildi") and _sku(ic) == sku:
                return str(k.get("ad") or "") or GENEL_AD
    return None


def _satir_adi(hd, kid) -> str:
    for k in satirlar(hd):
        if str(k.get("barkod") or "") == str(kid):
            return str(k.get("ad") or "")
    return ""


def yay_katilim(hd: dict, kid, skular, kampanya_ad: str = "") -> int:

    kid = str(kid or "")
    hedef = _kume(skular)
    if not hedef:
        return 0
    ad = str(kampanya_ad or "") or _satir_adi(hd, kid) or GENEL_AD
    n = 0
    for k in satirlar(hd):
        if str(k.get("barkod") or "") == kid or not canli(k):
            continue
        for ic in ic_listesi(k):
            s = _sku(ic)
            if s not in hedef or ic.get("katildi"):
                continue
            if ic.get("cakisma") and not ic.get("yayildi"):
                continue
            if (ic.get("cakisma"), ic.get("cakismaAd"), ic.get("yayildi")) == ("sepet", ad, True):
                continue
            ic["cakisma"], ic["cakismaAd"], ic["yayildi"] = "sepet", ad, True
            n += 1
    return n


def yay_cikis(hd: dict, kid, skular) -> int:

    kid = str(kid or "")
    hedef = _kume(skular)
    if not hedef:
        return 0
    cikan_ad = _satir_adi(hd, kid)
    n = 0
    for k in satirlar(hd):
        okid = str(k.get("barkod") or "")
        if okid == kid or not canli(k):
            continue
        for ic in ic_listesi(k):
            s = _sku(ic)
            if s not in hedef or ic.get("katildi") or ic.get("cakisma") != "sepet":
                continue
            if not (ic.get("yayildi") or (cikan_ad and ic.get("cakismaAd") == cikan_ad)):
                continue
            kalan = _katilimli_diger(hd, s, {kid, okid})
            if kalan:
                if (ic.get("cakismaAd"), ic.get("yayildi")) != (kalan, True):
                    ic["cakismaAd"], ic["yayildi"] = kalan, True
                    n += 1
            else:
                ic["cakisma"] = ic["cakismaAd"] = None
                ic.pop("yayildi", None)
                n += 1
    return n


def yerel_tamamla(hd: dict, satirlar_out: set | None = None) -> int:

    canli_satirlar = [k for k in satirlar(hd) if canli(k)]
    katilimli: dict = {}
    for k in canli_satirlar:
        for ic in ic_listesi(k):
            if ic.get("katildi") and _sku(ic):
                katilimli.setdefault(_sku(ic), []).append((str(k.get("barkod") or ""), str(k.get("ad") or "") or GENEL_AD))
    n = 0
    for k in canli_satirlar:
        okid = str(k.get("barkod") or "")
        for ic in ic_listesi(k):
            s = _sku(ic)
            if not s or ic.get("katildi"):
                continue
            diger = [x for x in katilimli.get(s, ()) if x[0] != okid]
            gercek = bool(ic.get("cakisma")) and not ic.get("yayildi")
            if diger:
                if gercek:
                    continue
                if (ic.get("cakisma"), ic.get("cakismaAd"), ic.get("yayildi")) != ("sepet", diger[0][1], True):
                    ic["cakisma"], ic["cakismaAd"], ic["yayildi"] = "sepet", diger[0][1], True
                    n += 1
                    if satirlar_out is not None:
                        satirlar_out.add(okid)
            elif ic.get("yayildi") and ic.get("cakisma") == "sepet":
                ic["cakisma"] = ic["cakismaAd"] = None
                ic.pop("yayildi", None)
                n += 1
                if satirlar_out is not None:
                    satirlar_out.add(okid)
    return n


def iz_yaz(hd: dict, kid, cakisan: dict, gercek: bool = True) -> int:

    kid = str(kid or "")
    cakisan = {str(a): str(b or "") for a, b in (cakisan or {}).items() if a}
    if not cakisan:
        return 0
    n = 0
    for k in satirlar(hd):
        if str(k.get("barkod") or "") != kid:
            continue
        for ic in ic_listesi(k):
            s = _sku(ic)
            if s not in cakisan or ic.get("katildi"):
                continue
            if ic.get("cakisma") not in (None, "sepet"):
                continue
            if not gercek and ic.get("cakisma") and not ic.get("yayildi"):
                continue
            ad = cakisan[s] or ic.get("cakismaAd") or GENEL_AD
            eski = (ic.get("cakisma"), ic.get("cakismaAd"), bool(ic.get("yayildi")))
            ic["cakisma"], ic["cakismaAd"] = "sepet", ad
            if gercek:
                ic.pop("yayildi", None)
            else:
                ic["yayildi"] = True
            if eski != ("sepet", ad, bool(ic.get("yayildi"))):
                n += 1
    return n


def ch_haritasi(hd: dict, skular) -> dict:

    hedef = _kume(skular)
    sonuc: dict = {}
    for k in satirlar(hd):
        for ic in ic_listesi(k):
            s = _sku(ic)
            kod = str(ic.get("kod") or "")
            if s in hedef and s not in sonuc and kod and kod != s:
                sonuc[s] = kod
    return sonuc


def supheli_skular(hd: dict, kid, skular) -> list:

    kid = str(kid or "")
    hedef = _kume(skular)
    sayac: dict = {}
    for k in satirlar(hd):
        if not (canli(k) or str(k.get("barkod") or "") == kid):
            continue
        for s in {_sku(ic) for ic in ic_listesi(k)}:
            if s in hedef:
                sayac[s] = sayac.get(s, 0) + 1
    return [s for s in skular if sayac.get(str(s), 0) >= 2]


def on_kontrol_yerel(hd: dict, kid, skular, prog=None) -> dict:

    kid = str(kid or "")
    hedef = _kume(skular)
    sonuc: dict = {}
    if not hedef:
        return sonuc
    satir_idx = {str(k.get("barkod") or ""): k for k in satirlar(hd)}
    for okid, k in satir_idx.items():
        if okid == kid or not canli(k):
            continue
        for ic in ic_listesi(k):
            s = _sku(ic)
            if s in hedef and s not in sonuc and (ic.get("katildi") or ic.get("katildiPanel")):
                sonuc[s] = str(k.get("ad") or "") or GENEL_AD
    for okid, s in (prog or ()):
        okid, s = str(okid or ""), str(s or "")
        if okid == kid or s not in hedef or s in sonuc:
            continue
        k = satir_idx.get(okid)
        if k is None or not canli(k) or not k.get("katildi"):
            continue
        if any(_sku(ic) == s for ic in ic_listesi(k)) or k.get("eksik"):
            sonuc[s] = str(k.get("ad") or "") or GENEL_AD
    for ic in ic_listesi(satir_idx.get(kid)):
        s = _sku(ic)
        if s in hedef and s not in sonuc and ic.get("cakisma") and not ic.get("yayildi"):
            sonuc[s] = str(ic.get("cakismaAd") or "") or str(ic["cakisma"])
    return sonuc


def idler_coz(d, kid) -> tuple:

    kid = str(kid or "")
    r = (d or {}).get("result") or d or {}
    sepet: dict = {}
    for sku, idler in ((r.get("listingCampaignIds") or {}).items() if isinstance(r, dict) else ()):
        if isinstance(idler, (list, tuple)):
            ids = [str(x.get("id") if isinstance(x, dict) else x) for x in idler]
        elif isinstance(idler, dict):
            ids = [str(idler.get("id") or idler.get("campaignId") or "")]
        else:
            ids = [str(idler)] if idler else []
        ids = [x for x in ids if x and x != "None" and x != kid]
        if ids:
            sepet[str(sku)] = ids
    semsiye = {str(s) for s in ((r.get("listingCampaignIdsWithCommissionInfo") or {}).keys()
                                if isinstance(r, dict) else ())}
    return sepet, semsiye


def on_kontrol_canli(skular, idler_fn, kid, adlar: dict | None = None, kapali=None, parca: int = PARCA,
                     ara_sn: float = ARA_SN, butce_sn: float = BUTCE_SN, uyku=None, saat=None) -> tuple:

    sira = list(dict.fromkeys(str(s) for s in (skular or ()) if s))
    cakisan: dict = {}
    if not sira:
        return cakisan, True
    adlar = adlar or {}
    kapali = {str(x) for x in (kapali or ())}
    saat = saat or time.monotonic
    bas = saat()
    for i in range(0, len(sira), max(1, parca)):
        if i:
            (uyku or time.sleep)(ara_sn)
        if saat() - bas > butce_sn:
            return cakisan, False
        try:
            d = idler_fn(sira[i:i + parca])
            sepet, semsiye = idler_coz(d, kid)
        except Exception as _sh:
            _sessiz(_sh)
            return cakisan, False
        for sku, ids in sepet.items():
            gecerli = [x for x in ids if x not in kapali]
            if gecerli:
                cakisan[sku] = next((adlar[x] for x in gecerli if adlar.get(x)), GENEL_AD)
        for sku in semsiye:
            cakisan.setdefault(sku, SEMSIYE_AD)
    return cakisan, True
