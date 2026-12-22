from __future__ import annotations
from os import getenv as _release_env

import json
import time
from pathlib import Path
try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz
try:
    from src.hb_sepet_hata import HBSepetHatasi
except ImportError:
    from hb_sepet_hata import HBSepetHatasi

ROOT = Path(__file__).resolve().parent.parent
CDP = "http://127.0.0.1:9222"
MERCHANT_ID = _release_env("KOKPIT_HB_MERCHANT_ID", '')


_HB_AUTH: dict = {"z": 0, "v": ""}
_HB_AUTH_KILIT = __import__("threading").Lock()


def _hb_pause_yolu():
    from pathlib import Path as _P
    return _P(__file__).resolve().parent.parent / "data" / "hb_pause.flag"


def _hb_sayfa_degerlendir(ifade: str, zaman_asimi: float = 6.0):

    import json as _json
    import urllib.request as _u
    try:
        import websocket as _ws
    except ImportError:
        return None
    for _deneme in range(2):
        try:
            hedefler = _json.load(_u.urlopen(CDP + "/json", timeout=4))
            hedef = next((x for x in hedefler if x.get("type") == "page"
                          and "merchant.hepsiburada.com" in (x.get("url") or "")),
                         None)
            if hedef is None:
                return ""
            ws = _ws.create_connection(hedef["webSocketDebuggerUrl"],
                                       timeout=zaman_asimi,
                                       origin="http://localhost:9222",
                                       suppress_origin=True)
            try:
                ws.send(_json.dumps({"id": 1, "method": "Runtime.evaluate",
                                     "params": {"expression": ifade,
                                                "returnByValue": True}}))
                son = time.time() + zaman_asimi
                while time.time() < son:
                    c = _json.loads(ws.recv())
                    if c.get("id") == 1:
                        return (c.get("result", {}).get("result", {}) or {}).get("value")
            finally:
                try:
                    ws.close()
                except Exception as _sh:
                    _sessiz(_sh)
        except Exception:
            time.sleep(0.4)
    return None


def hb_auth(force: bool = False) -> str:


    _flag = _hb_pause_yolu()
    if (_flag.exists() or force
            or not (_HB_AUTH["v"] and time.time() - _HB_AUTH["z"] < 1800)):


        _url = _hb_sayfa_degerlendir("location.href")
        if _url is None:
            from playwright.sync_api import sync_playwright as _sp
            try:
                with _sp() as _p:
                    _br = _p.chromium.connect_over_cdp(CDP, timeout=8000)
                    _pg = next((_x for _c in _br.contexts for _x in _c.pages
                                if "merchant.hepsiburada.com" in (_x.url or "")), None)
                    _url = (_pg.url or "") if _pg is not None else ""
                    _br.close()
            except Exception:
                _url = ""
        _auth_sayfasi = ("/v2/auth" in _url or "/login" in _url)
        if _flag.exists():
            if _url and not _auth_sayfasi:

                _flag.unlink(missing_ok=True)
            else:
                raise RuntimeError("HB DURAKLATILDI — oturum düşmüş/karanlık "
                                   "(data/hb_pause.flag). Elle giriş yapın; "
                                   "otomasyonla giriş DENENMEZ (shadow ban).")
        if _auth_sayfasi:
            _flag.touch()
            raise RuntimeError("HB oturum DÜŞMÜŞ (panel /v2/auth) — otomatik pause "
                               "yazıldı. Elle giriş gerekli; tekrar deneme YASAK.")
    if not force and _HB_AUTH["v"] and time.time() - _HB_AUTH["z"] < 1800:
        return _HB_AUTH["v"]
    from playwright.sync_api import sync_playwright
    with _HB_AUTH_KILIT:

        if not force and _HB_AUTH["v"] and time.time() - _HB_AUTH["z"] < 1800:
            return _HB_AUTH["v"]

        _tok_hizli = _hb_sayfa_degerlendir(
            r"document.cookie.match(/(?:^|;\s*)t_token=([^;]+)/)?.[1] || ''", 6)
        if _tok_hizli:
            _HB_AUTH.update(z=time.time(), v="Bearer " + _tok_hizli)
            return _HB_AUTH["v"]


        import threading as _th
        kutu: dict = {}

        def _cek():
            try:
                with sync_playwright() as p:
                    br = p.chromium.connect_over_cdp(CDP, timeout=15000)
                    pg = next((p_ for ctx in br.contexts for p_ in ctx.pages
                               if "merchant.hepsiburada.com" in (p_.url or "")), None)
                    if pg is None:
                        raise RuntimeError("HB sayfasi yok — login gerekir")
                    tok = pg.evaluate(
                        r"document.cookie.match(/(?:^|;\s*)t_token=([^;]+)/)?.[1] || ''")
                    br.close()
                    kutu["tok"] = tok
            except Exception as e:
                kutu["hata"] = str(e)[:120]

        ip = _th.Thread(target=_cek, daemon=True)
        ip.start()
        ip.join(timeout=25)
        if not ip.is_alive() and kutu.get("tok"):
            _HB_AUTH.update(z=time.time(), v="Bearer " + kutu["tok"])
            return _HB_AUTH["v"]
        hata = kutu.get("hata", "CDP zaman aşımı (25 sn)")
        if _HB_AUTH["v"]:
            return _HB_AUTH["v"]
        raise RuntimeError(f"HB auth: {hata}")


_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/152.0.0.0 Safari/537.36")


def _ls_token(anahtar: str) -> str:

    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(CDP, timeout=15000)
            pg = next((p_ for ctx in br.contexts for p_ in ctx.pages
                       if "merchant.hepsiburada.com" in (p_.url or "")), None)
            if pg is None: return ""
            val = pg.evaluate(f"localStorage.getItem('{anahtar}') || ''")
            br.close()
            if not val: return ""
            return ("Token " + val) if not val.startswith("eyJ") else val
    except Exception:
        return ""


_LS_TOK_CACHE: dict = {"z": 0.0, "v": ""}


_EXCHANGE_CACHE: dict = {"z": 0.0, "v": {}}
_EXCHANGE_KILIT = __import__("threading").Lock()


def _exchange_token(servis: str) -> str:

    import time as _t
    import httpx
    with _EXCHANGE_KILIT:
        kayit = _EXCHANGE_CACHE["v"].get(servis)
        if kayit and _t.time() - kayit["z"] < 900:
            return kayit["tok"]
        ham = hb_auth().replace("Bearer ", "").strip()
        r = httpx.get(f"https://merchant.hepsiburada.com/v2/token/{servis}",
                      headers={"authorization": ham, "accept": "application/json",
                               "user-agent": _UA,
                               "origin": "https://merchant.hepsiburada.com",
                               "referer": "https://merchant.hepsiburada.com/v2/listings"},
                      timeout=20)
        val = (r.json() or {}).get(f"token:{servis}", "")
        if val:
            _EXCHANGE_CACHE["v"][servis] = {"z": _t.time(), "tok": val}
            return val


        _EXCHANGE_CACHE["v"][servis] = {"z": _t.time(), "tok": ""}
        return ""


def _listing_token(force: bool = False) -> str:

    import time as _t
    if not force and _LS_TOK_CACHE["v"] and _t.time() - _LS_TOK_CACHE["z"] < 900:
        return _LS_TOK_CACHE["v"]
    val = _exchange_token("listingservice")
    if val:
        tok = "Token " + val
        _LS_TOK_CACHE.update(v=tok, z=_t.time())
        return tok
    return _ls_token("token:listingservice")


def _akamai_cookie(H: dict, taze: bool = False) -> None:

    try:
        _ck = _panel_cookies(taze=taze)
        if _ck:
            H["cookie"] = _ck
    except Exception as _sh:
        _sessiz(_sh)


def _get(url: str, params: dict = None, timeout: int = 25) -> dict:
    from urllib.parse import urlencode
    if params:
        url = url + "?" + urlencode(params)
    H = {"authorization": hb_auth(), "accept": "application/json",
         "origin": "https://merchant.hepsiburada.com",

         "referer": ("https://merchant.hepsiburada.com/v2/dashboard"
                     if "jiren.hepsiburada.com" in url
                     else "https://merchant.hepsiburada.com/"),
         "user-agent": _UA}
    _akamai_cookie(H)
    import httpx
    r = httpx.get(url, headers=H, timeout=timeout)
    if r.status_code in (401, 403):
        H["authorization"] = hb_auth(force=True)
        _akamai_cookie(H, taze=True)
        r = httpx.get(url, headers=H, timeout=timeout)
    r.raise_for_status()
    return r.json() if r.text else {}


def _post(url: str, govde: dict = None, timeout: int = 25) -> dict:
    H = {"authorization": hb_auth(), "accept": "application/json",
         "content-type": "application/json",
         "origin": "https://merchant.hepsiburada.com",
         "referer": "https://merchant.hepsiburada.com/",
         "user-agent": _UA}
    _akamai_cookie(H)
    import httpx
    r = httpx.post(url, json=govde or {}, headers=H, timeout=timeout)
    if r.status_code in (401, 403):
        H["authorization"] = hb_auth(force=True)
        _akamai_cookie(H, taze=True)
        r = httpx.post(url, json=govde or {}, headers=H, timeout=timeout)
    r.raise_for_status()
    return r.json() if r.text else {}


def urun_listesi(sekme: str = "onSale", offset: int = 0, limit: int = 50) -> dict:

    filtre = {"onSale": [{"key": "isSalable", "value": True}],
              "notOnSale": [{"key": "isSalable", "value": False}],
              }.get(sekme)
    govde = {"offset": offset, "limit": limit}
    if filtre:
        govde["filterBy"] = filtre
    import httpx
    H = {"authorization": _listing_token(), "accept": "application/json",
         "content-type": "application/json", "origin": "https://merchant.hepsiburada.com",
         "referer": "https://merchant.hepsiburada.com/v2/listings", "user-agent": _UA}
    r = httpx.post(f"https://listing-api.hepsiburada.com/listings/merchantid/{MERCHANT_ID}",
                   headers=H, json=govde, timeout=30)
    if r.status_code == 401:
        H["authorization"] = _listing_token(force=True)
        r = httpx.post(f"https://listing-api.hepsiburada.com/listings/merchantid/{MERCHANT_ID}",
                       headers=H, json=govde, timeout=30)
    r.raise_for_status()
    return r.json() if r.text else {}


def urun_detay(kod: str) -> dict:

    import time as _t
    for deneme in (1, 2):
        try:
            return _urun_detay_tek(kod)
        except Exception:
            if deneme == 2:
                raise
            _t.sleep(1.5)


def _urun_detay_tek(kod: str) -> dict:
    import httpx
    H = {"authorization": _listing_token(), "accept": "application/json",
         "content-type": "application/json", "origin": "https://merchant.hepsiburada.com",
         "referer": "https://merchant.hepsiburada.com/v2/listings", "user-agent": _UA}
    r = httpx.post(f"https://listing-api.hepsiburada.com/listings/merchantid/{MERCHANT_ID}",
                   headers=H, json={"offset": 0, "limit": 1,
                                    "filterBy": [{"key": "merchantSku", "value": str(kod)}]}, timeout=25)
    r.raise_for_status()
    lis = (r.json() or {}).get("listings") or []
    if not lis:
        return {"bulundu": False}
    l = lis[0]
    detay = {"bulundu": True, "kod": l.get("merchantSku"), "hbSku": l.get("sku"),
             "ad": (l.get("product") or {}).get("name"), "aktif": l.get("isActive"),
             "salable": l.get("isSalable"),
             "fiyat": ((l.get("price") or {}).get("amount")),
             "komisyon": ((l.get("commission") or {}).get("rate")),
             "komisyonTutar": (((l.get("commission") or {}).get("amount") or {}).get("amount")),
             "stok": l.get("availableStock"), "buybox": l.get("buyBoxOrder"),
             "sevkiyat": l.get("dispatchTime"), "img": None}
    try:
        pim = pim_urunler([l.get("sku")]) if l.get("sku") else {}
        detay["img"] = ((((pim.get("products") or [{}])[0]).get("images") or [{}])[0] or {}).get("url")
    except Exception as _sh:
        _sessiz(_sh)
    return detay


def pim_urunler(sku_listesi: list) -> dict:

    import httpx
    tok = _exchange_token("productcatalog")
    if not tok:
        tok = (_ls_token("token:productcatalog") or "").replace("Token ", "")
    if not tok:
        return {"products": []}
    r = httpx.get("https://pim.hepsiburada.com/products",
                  params={"skuList": ",".join(sku_listesi)},
                  headers={"authorization": "Token " + tok, "accept": "application/json",
                           "user-agent": _UA,
                           "origin": "https://merchant.hepsiburada.com",
                           "referer": "https://merchant.hepsiburada.com/v2/listings"}, timeout=30)
    r.raise_for_status()
    return r.json() if r.text else {}


def mpop_urun_detay(sku: str) -> dict:

    import httpx
    tok = _exchange_token("productappservice")
    if not tok:
        return {}
    r = httpx.get(f"https://mpop.hepsiburada.com/ticket-api/api/merchant/{MERCHANT_ID}/variant/{sku}/detail",
                  headers={"authorization": "Bearer " + tok, "accept": "application/json, text/plain, */*",
                           "user-agent": _UA,
                           "origin": "https://merchant.hepsiburada.com",
                           "referer": "https://merchant.hepsiburada.com/"}, timeout=25)
    if r.status_code != 200:
        return {}
    return r.json() if r.text else {}


def urun_satis_ozeti(sku: str, gun: int = 30) -> dict:

    import datetime as _dt
    bugun = _dt.date.today()
    bas = bugun - _dt.timedelta(days=gun)
    simdi = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S") + ".000Z"
    return _get("https://jiren.hepsiburada.com/api/v1/rota/merchant/summary/sales", params={
        "from": f"{bas.isoformat()}T00:00:00.000Z",
        "to": simdi,
        "sumTabName": "product", "skus": sku})


def urun_satis_listesi(gun: int = 30, limit: int = 200) -> dict:

    import datetime as _dt
    bugun = _dt.date.today()
    bas = bugun - _dt.timedelta(days=gun)
    simdi = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S") + ".000Z"
    return _get("https://jiren.hepsiburada.com/api/v1/rota/merchant/product/sales", params={
        "limit": limit, "offset": 0, "orderBy": "totalQuantity", "sortDirection": "DESC",
        "sumTabName": "product", "claimType": "",
        "from": f"{bas.isoformat()}T00:00:00.000Z",
        "to": simdi})


def urun_degerlendirmeleri(skus: list, gun: int = 60) -> dict:

    import datetime as _dt
    import httpx
    from urllib.parse import urlencode
    bugun = _dt.date.today()
    bas = bugun - _dt.timedelta(days=gun)
    url = ("https://glance.hepsiburada.com/api/v1/review/"
           f"{MERCHANT_ID}/products?" + urlencode({
               "limit": 50, "offset": 0, "skus": ",".join(skus),
               "startDate": bas.isoformat(), "endDate": bugun.isoformat()}))
    r = httpx.get(url, headers={"authorization": "Token " + hb_auth().replace("Bearer ", "").strip(),
                                "accept": "application/json", "user-agent": _UA,
                                "origin": "https://merchant.hepsiburada.com",
                                "referer": "https://merchant.hepsiburada.com/v2/reviewReport"},
                  timeout=25)
    r.raise_for_status()
    return r.json() if r.text else {}


def urun_sayaclari() -> dict:
    return _post(
        f"https://listing-api.hepsiburada.com/listings/merchantid/{MERCHANT_ID}/counts",
        {})


_CK_CACHE: dict = {"z": 0.0, "v": ""}
_CK_KILIT = __import__("threading").Lock()


def _ck_sayfa_ws() -> str:

    import asyncio as _aio
    import json as _json
    import urllib.request as _ur
    try:
        hedefler = _json.load(_ur.urlopen(f"{CDP}/json/list", timeout=6))
        h = next((x for x in hedefler if x.get("type") == "page"
                  and "merchant.hepsiburada.com" in (x.get("url") or "")), None)
        if not h:
            return ""
        import websockets

        async def _cek():
            async with websockets.connect(h["webSocketDebuggerUrl"],
                                          open_timeout=8, max_size=20 * 1024 * 1024) as ws:
                await ws.send(_json.dumps(
                    {"id": 1, "method": "Network.getCookies",
                     "params": {"urls": ["https://merchant.hepsiburada.com"]}}))
                cevap = _json.loads(await _aio.wait_for(ws.recv(), timeout=12))
                return (cevap.get("result") or {}).get("cookies") or []

        cookies = _aio.run(_cek())
        return "; ".join(c["name"] + "=" + c["value"] for c in cookies)
    except Exception:
        return ""


def _ck_playwright() -> str:

    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(CDP, timeout=15000)
            cookies = br.contexts[0].cookies(["https://merchant.hepsiburada.com"])
            br.close()
            return "; ".join(c["name"] + "=" + c["value"] for c in cookies)
    except Exception:
        return ""


def _panel_cookies(taze: bool = False) -> str:

    import time as _t
    with _CK_KILIT:
        if not taze and _CK_CACHE["v"] and _t.time() - _CK_CACHE["z"] < 60:
            return _CK_CACHE["v"]
        jar = _ck_sayfa_ws() or _ck_playwright()
        if jar:
            _CK_CACHE.update(z=_t.time(), v=jar)
        return jar


def _fulfilment_get(yol: str, params: dict = None, timeout: int = 25) -> dict:
    from urllib.parse import urlencode
    import httpx
    url = "https://merchant.hepsiburada.com/fulfilment/api/" + yol
    if params:
        url += "?" + urlencode(params)
    H = {"cookie": _panel_cookies(), "accept": "application/json", "user-agent": _UA,
         "referer": "https://merchant.hepsiburada.com/fulfilment"}
    r = httpx.get(url, headers=H, timeout=timeout)
    if r.status_code == 404:
        return {}
    if r.status_code == 401:


        _CK_CACHE.update(z=0.0)
    r.raise_for_status()
    return r.json() if r.text else {}


def siparisler(durum: str = "shipped", offset: int = 0, limit: int = 25) -> dict:

    if durum == "readytoship" and offset == 0:
        try:
            from src import hb_resmi as _hr
        except ImportError:
            import hb_resmi as _hr
        if _hr.etkin_mi():
            try:
                return _hr.kargoya_hazir()
            except Exception as _sh:
                _sessiz(_sh)
    return _fulfilment_get(f"v2/deliveries/{durum}", {"offset": offset, "limit": limit})


def iptal_siparisleri(offset: int = 0, limit: int = 25) -> dict:

    return _fulfilment_get("v2/orderlines/cancelled", {"offset": offset, "limit": limit})


def siparis_sayaclari() -> dict:

    return _fulfilment_get("v2/globalsearchcount")


def buybox_batch(skus: list, limit: int = 3) -> list:

    import httpx
    r = httpx.post("https://listing-app-ui.hepsiburada.com/buybox/enhanced-listings",
                   headers={"cookie": _panel_cookies(),
                            "content-type": "application/json",
                            "accept": "application/json", "user-agent": _UA,
                            "origin": "https://merchant.hepsiburada.com",
                            "referer": "https://merchant.hepsiburada.com/v2/listings"},
                   json={"sku": skus[:50], "limit": limit},
                   timeout=25)
    if r.status_code == 401:
        _CK_CACHE.update(z=0.0)
    r.raise_for_status()
    return r.json() if r.text else []


def urun_rakip_saticilar(sku: str) -> list:

    import httpx
    r = httpx.get(f"https://www.hepsiburada.com/api/v1/product/listings/{sku}",
                  headers={"accept": "application/json", "user-agent": _UA},
                  timeout=20)
    r.raise_for_status()
    cikis = []
    for i, l in enumerate((r.json().get("data") or {}).get("listings") or []):
        cikis.append({
            "sira": i + 1,
            "merchantId": l.get("merchantId"),
            "merchantName": l.get("merchantName"),
            "fiyat": ((l.get("price") or {}).get("value")),
            "puan": ((l.get("ratingSummary") or {}).get("lifetimeRating")),
            "kargoBedava": l.get("freeShipping"),
            "bizim": l.get("merchantId") == MERCHANT_ID,
        })
    return cikis


def rota_canli() -> dict:

    return _get("https://jiren.hepsiburada.com/api/v1/sales-assistant/live-performance/counts")


def rota_ozet() -> dict:

    return _get("https://jiren.hepsiburada.com/api/v1/rota/dashboard/overall", params={
        "overallPerformanceDateFilter": "weekly",
        "extensionSalesRateDateFilter": "weekly",
        "viewReportDateFilter": "weekly",
        "evaluationDateFilter": "weekly",
        "pageVisitDateFilter": "weekly"})


_ROTA_SATIS_CACHE: dict = {"z": 0.0, "v": None, "gun": 0}


def rota_satis_ozeti(gun: int = 30, dun_sonu: bool = False) -> dict:

    import datetime as _dt
    import time as _t
    anahtar = (gun, bool(dun_sonu))
    omur = 600 if dun_sonu else 60
    if (_ROTA_SATIS_CACHE["v"] is not None and _ROTA_SATIS_CACHE["gun"] == anahtar
            and _t.time() - _ROTA_SATIS_CACHE["z"] < omur):
        return _ROTA_SATIS_CACHE["v"]
    bugun = _dt.date.today()
    bas = bugun - _dt.timedelta(days=gun)

    simdi_dt = _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0)
    bit_dt = simdi_dt
    if dun_sonu:
        dun_sonu_dt = _dt.datetime.combine(bugun - _dt.timedelta(days=1), _dt.time(23, 59, 59), tzinfo=_dt.timezone.utc)
        bit_dt = min(simdi_dt, dun_sonu_dt)
    bit = bit_dt.strftime("%Y-%m-%dT%H:%M:%S") + ".000Z"
    v = _get("https://jiren.hepsiburada.com/api/v1/rota/merchant/summary/sales",
             params={"from": f"{bas.isoformat()}T00:00:00.000Z", "to": bit,
                     "sumTabName": "product"})
    _ROTA_SATIS_CACHE.update(v=v, z=_t.time(), gun=anahtar)
    return v


def sepet_kampanyalari(sayfa: int = 1, boyut: int = 50) -> dict:

    boyut = min(boyut, 50)
    return _post(
        "https://wolverine.hepsiburada.com/api/v1/umbrella-campaign/applicable-campaigns",
        {"conditionCategories": [], "listingCountRange": {},
         "page": sayfa, "pageSize": boyut, "sortBy": None, "sortDirection": None})


def sepet_kampanya_detay(kampanya_id: str) -> dict:
    return _get(
        f"https://wolverine.hepsiburada.com/api/v1/umbrella-campaign/{kampanya_id}/details")


def katildigim_kampanyalar(sayfa: int = 1, boyut: int = 50) -> dict:

    boyut = min(boyut, 50)
    return _post(
        "https://wolverine.hepsiburada.com/api/v1/umbrella-campaign/applied-campaigns",
        {"page": sayfa, "pageSize": boyut,
         "sortBy": "StartDateTime", "sortDirection": "Descending"})


_KATILI_BUTCE_CACHE: dict = {"z": 0.0, "v": None}


def katili_butce_harita(taze: bool = False) -> dict:

    import time as _t
    if (not taze and _KATILI_BUTCE_CACHE["v"]
            and _t.time() - _KATILI_BUTCE_CACHE["z"] < 300):
        return _KATILI_BUTCE_CACHE["v"]
    harita = {}
    sayfa = 1
    while sayfa <= 10:
        d = katildigim_kampanyalar(sayfa=sayfa)
        ks = ((d.get("result", {}) or {}).get("umbrellaCampaigns") or [])
        if not ks:
            break
        for k in ks:
            kid = str(k.get("id") or "")
            if kid:
                harita[kid] = {"butce": k.get("budgetTotal"),
                               "ad": k.get("campaignName"),
                               "durum": k.get("appliedCampaignStatus")}
        if len(ks) < 50:
            break
        sayfa += 1
    _KATILI_BUTCE_CACHE.update(z=_t.time(), v=harita)
    return harita


def uygulanan_kampanya_idleri(skular: list, bas: str | None = None, bitis: str | None = None) -> dict:

    govde = {"skus": [str(x) for x in (skular or []) if x]}
    if bas:
        govde["startDate"] = bas
    if bitis:
        govde["endDate"] = bitis
    return _post(
        "https://wolverine.hepsiburada.com/api/v1/umbrella-campaign/applied-campaign-ids",
        govde)


def sepet_kampanya_urunler(kampanya_id: str, sayfa: int = 1, boyut: int = 50) -> dict:

    return _post(
        f"https://wolverine.hepsiburada.com/api/v1/umbrella-campaign/{kampanya_id}/search/applicable-listings",
        {"page": sayfa, "pageSize": boyut})


def sepet_kampanya_katil(kampanya_id: str, butce: float, sku_fiyatlar: dict) -> dict:

    import httpx
    kw = {"timeout": 60} if len(sku_fiyatlar or {}) > 500 else {}
    try:
        return _post(
            f"https://wolverine.hepsiburada.com/api/v1/umbrella-campaign/{kampanya_id}/apply",
            {"budget": butce, "skuPrices": sku_fiyatlar}, **kw)
    except httpx.HTTPStatusError as e:
        mesaj = ""
        try:
            d = e.response.json()
            h = d.get("error") or {}
            mesaj = str(h.get("message") or d.get("message") or "")
            ek = [str(v) for v in (h.get("validationErrors")
                                   or d.get("validationErrors") or [])]
            if ek:
                mesaj = (mesaj + " — " + "; ".join(ek)).strip(" —")
        except Exception:
            mesaj = (e.response.text or "")[:200]
        ham = ""
        try:
            ham = e.response.text or ""
        except Exception as _sh:
            _sessiz(_sh)
        raise HBSepetHatasi(mesaj or f"HTTP {e.response.status_code}",
                            status=e.response.status_code, ham=ham)
    except httpx.TransportError as e:
        raise HBSepetHatasi(f"HB isteği zaman aşımı/taşıma hatası ({type(e).__name__}): {str(e)[:150]}".strip(),
                            status=None, ham=repr(e), sinif="gecici")


def katildigim_urunler(kampanya_id: str, sayfa: int = 1, boyut: int = 50) -> dict:

    return _post(
        f"https://wolverine.hepsiburada.com/api/v1/umbrella-campaign/{kampanya_id}/search/applied-listings",
        {"page": sayfa, "pageSize": boyut})


def kampanya_cik(kampanya_id: str, applied_listing_ids: list) -> dict:

    import httpx
    H = {"authorization": hb_auth(), "accept": "application/json",
         "content-type": "application/json",
         "origin": "https://merchant.hepsiburada.com",
         "referer": "https://merchant.hepsiburada.com/",
         "user-agent": _UA}
    url = f"https://wolverine.hepsiburada.com/api/v1/umbrella-campaign/{kampanya_id}/applied-listings"
    govde = json.dumps({"appliedListingIds": applied_listing_ids}, ensure_ascii=False).encode("utf-8")

    def _istek():
        return httpx.request("DELETE", url, headers=H, content=govde, timeout=30)
    r = _istek()
    if r.status_code in (401, 403):
        H["authorization"] = hb_auth(force=True)
        r = _istek()
    r.raise_for_status()
    return r.json() if r.text else {}


def soru_sayaci() -> dict:

    return _get("https://api-asktoseller-merchant.hepsiburada.com/api/v2.0/issues/count")


def sorular(durum: int = 1, sayfa: int = 1, boyut: int = 50) -> dict:

    import httpx
    from urllib.parse import urlencode
    url = ("https://api-asktoseller-merchant.hepsiburada.com/api/v2.0/issues?"
           + urlencode({"status": durum, "page": sayfa, "size": boyut,
                        "sortBy": 1, "desc": "true", "search": ""}))
    r = httpx.get(url, headers={"authorization": hb_auth(), "accept": "application/json",
                                "user-agent": _UA,
                                "origin": "https://merchant.hepsiburada.com",
                                "referer": "https://merchant.hepsiburada.com/"}, timeout=25)
    if r.status_code == 404:
        return {"data": [], "currentPage": sayfa, "totalPageCount": 0, "totalItemCount": 0}
    r.raise_for_status()
    return r.json() if r.text else {}


def soru_konusma(customer_id: str, sku: str) -> dict:

    import httpx
    url = (f"https://api-asktoseller-merchant.hepsiburada.com/api/v1.0/issues/"
           f"customers/{customer_id}/products/{sku}/merged-conversations")
    r = httpx.get(url, headers={"authorization": hb_auth(), "accept": "application/json",
                                "user-agent": _UA,
                                "origin": "https://merchant.hepsiburada.com",
                                "referer": "https://merchant.hepsiburada.com/"}, timeout=20)
    r.raise_for_status()
    return r.json() if r.text else {}


def soru_cevapla(issue_no, metin: str) -> dict:

    import httpx
    url = (f"https://api-asktoseller-merchant.hepsiburada.com/api/v2.0/issues/{issue_no}/answer")
    H = {"authorization": hb_auth(), "accept": "application/json", "user-agent": _UA,
         "origin": "https://merchant.hepsiburada.com",
         "referer": "https://merchant.hepsiburada.com/"}

    def _istek():
        return httpx.post(url, files={"Answer": (None, metin)}, headers=H, timeout=30)
    r = _istek()
    if r.status_code in (401, 403):
        H["authorization"] = hb_auth(force=True)
        r = _istek()
    if r.status_code in (200, 201, 204):
        try:
            return r.json()
        except Exception:
            return {"ok": True, "status_code": r.status_code}
    raise RuntimeError(f"answer POST → {r.status_code}: {r.text[:180]}")


def galeri(sayfa: int = 0, boyut: int = 20, arama: str = "") -> dict:
    return _get(
        "https://mpop.hepsiburada.com/file-cloud-api/api/images/search",
        {"size": boyut, "page": sayfa, "text": arama, "sort": "createTime,DESC"})
