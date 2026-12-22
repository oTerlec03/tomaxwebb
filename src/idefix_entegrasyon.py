from __future__ import annotations
from os import getenv as _release_env

import base64
import json
import os
import threading
import time
from pathlib import Path

import httpx
try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz


SAYFA_WS_KILIT = threading.Lock()

ROOT = Path(__file__).resolve().parent.parent
CRED_YOL = ROOT / "data" / "api_idefix_cred.json"
BASE = "https://merchantapi.idefix.com"
PANEL_BASE = "https://mcapi.idefix.com"

_CACHE: dict = {"z": {}, "v": {}}
_TTL = 300


def _vid() -> str:
    try:
        return str(json.loads(CRED_YOL.read_text(encoding="utf-8"))["vendor_id"])
    except Exception:
        return _release_env("KOKPIT_IDEFIX_VENDOR_ID", '')


def _H() -> dict:
    d = json.loads(CRED_YOL.read_text(encoding="utf-8"))
    tok = base64.b64encode(
        f"{d['api_key']}:{d['api_secret']}".encode()).decode()
    return {"X-API-KEY": tok, "Accept": "application/json"}


def _oku(anahtar: str, yeniden=None):

    simdi = time.time()
    if (anahtar in _CACHE["v"] and simdi - _CACHE["z"].get(anahtar, 0) < _TTL):
        return _CACHE["v"][anahtar]
    v = yeniden() if yeniden else None
    if v:
        _CACHE["v"][anahtar] = v
        _CACHE["z"][anahtar] = simdi
    return v


DURUM_ADI = {
    "ready_for_sale": "Satışta",
    "waiting_vendor_approve": "Onay Bekliyor",
    "missing_info": "Bilgi Eksik",
    "locked": "Kilitli",
    "passive": "Satışa Kapalı",
}


_IDF_URUN_DISK = ROOT / "data" / "_idf_urun_cache.json"
_IDF_DISK_TTL = 3600


def urunler(force: bool = False) -> list:

    if force:
        _CACHE["v"].pop("urunler", None)
        try:
            _IDF_URUN_DISK.unlink()
        except FileNotFoundError:
            pass

    def _diskten():
        import time as _t
        try:
            d = json.loads(_IDF_URUN_DISK.read_text(encoding="utf-8"))
            if _t.time() - d.get("z", 0) < _IDF_DISK_TTL:

                return d.get("urunler") or None
        except Exception as _sh:
            _sessiz(_sh)
        return None

    def _ceki():

        vid = _vid()
        H = _H()
        tum, sayfa, tam = [], 1, True
        while sayfa <= 80:
            try:
                r = httpx.get(f"{BASE}/pim/pool/{vid}/list",
                              params={"page": sayfa, "limit": 100},
                              headers=H, timeout=40)
                if r.status_code != 200:
                    tam = False
                    break
                ps = r.json().get("products") or []
            except Exception as _sh:
                _sessiz(_sh)
                tam = False
                break
            if not ps:
                break
            tum += ps
            if len(ps) < 100:
                break
            sayfa += 1


        if tum and tam:
            try:
                _IDF_URUN_DISK.write_text(
                    json.dumps({"z": time.time(), "urunler": tum}, ensure_ascii=False),
                    encoding="utf-8")
            except Exception as _sh:
                _sessiz(_sh)
        return tum
    if "urunler" not in _CACHE["v"]:
        _disk = _diskten()
        if _disk is not None:
            _CACHE["v"]["urunler"] = _disk
            _CACHE["z"]["urunler"] = time.time()
    return _oku("urunler", _ceki) or []


def urun_ozet(force: bool = False) -> dict:
    from collections import Counter
    ps = urunler(force)
    dagilim = Counter(DURUM_ADI.get(str(p.get("status")), str(p.get("status")))
                      for p in ps)
    return {"toplam": len(ps), "durumlar": dict(dagilim)}


_DURUM_ROZET = {
    "created": "Created",


    "shipment_ready": "Created",
    "shipment_picking": "Picking",
    "shipment_invoiced": "Invoiced",
    "shipment_in_cargo": "Shipped",
    "shipment_delivered": "Delivered",
    "shipment_cancelled": "Cancelled",
    "shipment_unsupplied": "UnDelivered",
}


def _adres_kur(a: dict) -> str:

    parca = []
    mah = str(a.get("neighboorhood") or "").strip()
    if mah:
        parca.append(mah + (" Mh." if not mah.lower().endswith("mh") else ""))
    ad1 = str(a.get("address1") or "").strip()
    if ad1:
        parca.append(ad1)
    bina = str(a.get("buildingNumber") or "").strip()
    if bina and bina not in ("0", "null", "None"):
        parca.append("Bina No:" + bina)
    kapi = str(a.get("doorNumber") or "").strip()
    if kapi and kapi not in ("0", "null", "None"):
        parca.append("Daire No:" + kapi)
    kurulu = " ".join(parca).strip()
    if kurulu:
        return kurulu
    return str(a.get("fullAddress") or "").strip()


def _idf_sayi(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _idf_komisyon_alanlari(s: dict) -> dict:

    fiyat = _idf_sayi(s.get("price"))
    indirimli = _idf_sayi(s.get("discountedTotalPrice"))
    net_kom = _idf_sayi(s.get("commissionAmount"))
    satici_ind = _idf_sayi(s.get("vendorDiscount")) or 0.0
    plat_ind = _idf_sayi(s.get("platformDiscount"))
    if plat_ind is None and fiyat is not None and indirimli is not None:
        plat_ind = max(0.0, round(fiyat - indirimli - satici_ind, 2))
    kom_tl = oran = None
    kom_tabani = (fiyat or 0.0) - satici_ind
    if net_kom is not None and kom_tabani > 0:
        kom_tl = round(net_kom + (plat_ind or 0.0), 2)
        oran = round(kom_tl / kom_tabani * 100, 2)
    return {"komOran": oran, "komTl": kom_tl, "platformIndirim": plat_ind,
            "saticiIndirim": satici_ind or None,
            "hakEdis": _idf_sayi(s.get("earningAmount"))}


def _siparis_satir(it: dict) -> dict:

    ia = it.get("invoiceAddress") or {}
    sa = it.get("shippingAddress") or {}
    kurumsal = str(ia.get("isCommercial") or "") == "1"
    satirlar = []
    for s in (it.get("items") or []):

        bk_ham = str(s.get("barcode") or "")
        kod_goster = ""
        try:
            from src.kokpit_server import gosterim_kodu
            kod_goster = gosterim_kodu(bk_ham)
        except Exception as _sh:
            _sessiz(_sh)


        if kod_goster == bk_ham and bk_ham.upper().startswith("CLH") and len(bk_ham) > 3:
            kod_goster = bk_ham[3:]
        satirlar.append({
            "urun": (s.get("productName") or "")[:60],
            "adet": 1,
            "barkod": bk_ham,
            "kodGoster": kod_goster,


            "img": (s.get("image") or "").replace("{size}", "150/150/") or None,


            "satis": s.get("price"),
            "fiyat": s.get("discountedTotalPrice") or s.get("price"),
            "tutar": s.get("discountedTotalPrice") or s.get("price"),


            **_idf_komisyon_alanlari(s),
        })


    _kalem = {str(s.get("itemStatus") or "") for s in (it.get("items") or [])}
    _iade_kod = ("return_payment_refund" if "return_payment_refund" in _kalem
                 else "return_happened" if "return_happened" in _kalem
                 else "return_requested" if "return_requested" in _kalem
                 else "fraud_payment_refund" if "fraud_payment_refund" in _kalem
                 else "fraud_happened" if "fraud_happened" in _kalem
                 else "")
    _durum = _DURUM_ROZET.get(str(it.get("status") or ""),
                              it.get("statusDescription") or it.get("status") or "")
    _durum_kod = it.get("status") or ""
    if _iade_kod.startswith("return"):
        _durum = ("İade Sürecinde" if _iade_kod == "return_requested"
                  else "Returned")
        _durum_kod = _iade_kod
    elif _iade_kod:
        _durum, _durum_kod = "Returned", _iade_kod
    return {
        "pz": "idf",
        "no": str(it.get("orderNumber") or it.get("id") or ""),
        "siparisId": it.get("id"),
        "tarih": it.get("orderDate") or it.get("createdAt"),


        "tutar": it.get("discountedTotalPrice") or it.get("totalPrice"),
        "faturaTutari": it.get("discountedTotalPrice") or it.get("totalPrice"),
        "indirimToplam": it.get("totalPlatformDiscount") or 0,
        "durum": _durum,
        "durumKod": _durum_kod,
        "durumAciklama": it.get("statusDescription") or "",
        "musteri": it.get("customerContactName") or "",
        "eposta": it.get("customerContactMail") or "",
        "kurumsal": kurumsal,
        "eFatura": kurumsal,
        "vergiNo": str(ia.get("taxNumber") or "") if kurumsal else "",
        "vergiDairesi": str(ia.get("taxOffice") or "") if kurumsal else "",
        "tcNo": str(ia.get("identificationNumber") or "") if not kurumsal else "",
        "firmaAdi": str(ia.get("company") or "") if kurumsal else "",
        "adres": _adres_kur(sa)[:250],
        "faturaAdres": _adres_kur(ia)[:250],
        "teslimatAd": sa.get("fullName") or "",
        "teslimatAdres": _adres_kur(sa),
        "teslimatIlce": sa.get("county") or "",
        "teslimatSehir": sa.get("city") or "",
        "teslimatPK": sa.get("postalCode") or "",
        "telefon": sa.get("phone") or "",
        "kargo": it.get("cargoCompany") or "",
        "takip": str(it.get("cargoTrackingNumber") or ""),


        "kargoKodu": str(it.get("cargoKey") or ""),
        "kargoProfil": it.get("cargoProfileName") or "",
        "takipUrl": it.get("cargoTrackingUrl") or "",
        "desi": it.get("desi") if isinstance(it.get("desi"), (int, float)) else None,
        "satirlar": satirlar,
    }


def siparisler(force: bool = False, state: str | None = None) -> dict:

    if force:
        _CACHE["v"].pop("siparisler", None)

    def _cek():
        vid = _vid()
        H = _H()
        sayac = {"yeni": 0, "kargoda": 0, "teslim": 0, "iptal": 0,
                 "temin_edilemedi": 0, "diger": 0, "toplam": 0}
        tum, sayfa = [], 1
        while sayfa <= 40:
            try:
                r = httpx.get(f"{BASE}/oms/{vid}/list",
                              params={"vendor": vid, "page": sayfa, "limit": 50},
                              headers=H, timeout=40)
                d = r.json() if r.status_code == 200 else {}
            except Exception:
                break
            items = d.get("items") or []
            if not items:
                break
            tum += items
            if len(tum) >= int(d.get("totalCount") or 0):
                break
            sayfa += 1
        satirlar = []
        for it in tum:
            st = str(it.get("status") or "")
            if st in ("created", "shipment_ready", "shipment_picking",
                      "shipment_invoiced"):
                sayac["yeni"] += 1
            elif st == "shipment_in_cargo":
                sayac["kargoda"] += 1
            elif st == "shipment_delivered":
                sayac["teslim"] += 1
            elif st == "shipment_cancelled":
                sayac["iptal"] += 1
            elif st == "shipment_unsupplied":
                sayac["temin_edilemedi"] += 1
            else:
                sayac["diger"] += 1
            sayac["toplam"] += 1
            satir = _siparis_satir(it)
            satirlar.append(satir)


            if str(satir.get("durumKod") or "").startswith("return"):
                sayac["iade"] = sayac.get("iade", 0) + 1
        return {"sayac": sayac, "siparisler": satirlar}
    return _oku("siparisler", _cek) or {"sayac": {}, "siparisler": []}


def iptaller(force: bool = False) -> dict:

    if force:
        _CACHE["v"].pop("iptaller", None)

    def _cek():
        vid = _vid()
        H = _H()
        out = {}
        for kaynak, durum in (("musteri", "shipment_cancelled"),
                              ("benim", "shipment_unsupplied")):
            satirlar = []
            try:
                r = httpx.get(f"{BASE}/oms/{vid}/list",
                              params={"vendor": vid, "page": 1, "limit": 50,
                                      "state": durum},
                              headers=H, timeout=30)
                d = r.json() if r.status_code == 200 else {}
            except Exception:
                d = {}
            for it in (d.get("items") or []):
                satirlar.append(_siparis_satir(it))
            out[kaynak] = {"adet": int(d.get("totalCount") or len(satirlar)),
                           "siparisler": satirlar}
        return out
    return _oku("iptaller", _cek) or {}


def iadeler(force: bool = False) -> list:

    if force:
        _CACHE["v"].pop("iadeler", None)

    def _cek():
        vid = _vid()
        H = _H()
        satirlar = []
        try:
            r = httpx.get(f"{BASE}/oms/{vid}/claim-list",
                          params={"page": 1, "limit": 50},
                          headers=H, timeout=30)
            items = (r.json().get("items") or []) if r.status_code == 200 else []
        except Exception:
            items = []
        for c in items:
            urunler_, item_idler = [], []
            for s in (c.get("items") or []):
                item_idler.append(str(s.get("id") or s.get("orderItemId")))
                urunler_.append({
                    "ad": s.get("productName") or "",
                    "barkod": str(s.get("barcode") or s.get("productCode") or ""),


                    "sebep": str(s.get("customerReason")
                                 or s.get("customerReasonId") or ""),
                    "not": s.get("customerNote") or "",
                    "fiyat": s.get("totalPrice") or s.get("productPrice"),

                    "img": (s.get("productImage") or "").replace(
                        "{size}", "150/150/"),
                    "adet": 1,
                })
            ts = c.get("createdAt")
            try:
                from datetime import datetime
                tarih = int(datetime.fromisoformat(
                    str(ts).replace("Z", "+03:00")).timestamp() * 1000) if ts else 0
            except Exception:
                tarih = 0
            durum = ""
            for s in (c.get("items") or []):
                durum = s.get("stateName") or s.get("state") or ""
                break


            _dl = str(durum).lower()
            _kod = durum
            if ("waiting_vendor_approve" in _dl or "satıcı onayı" in _dl
                    or "satici onayi" in _dl):
                _kod = "Created"
            elif "declin" in _dl or "reject" in _dl:
                _kod = "Rejected"
            elif ("complet" in _dl or "tamamland" in _dl or "refund" in _dl
                    or "iade edildi" in _dl or "onayland" in _dl
                    or "approved" in _dl):


                _kod = "Accepted"
            satirlar.append({
                "pz": "idf", "claimId": str(c.get("id") or ""),
                "no": str(c.get("orderNumber") or ""),
                "tarih": tarih, "iadeTarihi": tarih,
                "musteri": c.get("customerName") or "",
                "durum": _kod,
                "durumAciklama": durum,
                "takip": str(c.get("cargoTrackingNumber") or ""),
                "tutar": sum(float(u.get("fiyat") or 0) for u in urunler_),
                "urunler": urunler_, "claimItemIds": item_idler,
            })
        return satirlar
    return _oku("iadeler", _cek) or []


def _ms_iso(t):

    try:
        from datetime import datetime
        return int(datetime.fromisoformat(str(t)).timestamp() * 1000)
    except Exception:
        return None


FLASH_YOLLARI = ("/products", "/accepted-products?transition=active",
                 "/accepted-products?transition=waiting")


def _flash_sayfa_url(taban: str, vid, yol: str, sayfa: int, limit: int = 50) -> str:

    ayrac = "&" if "?" in yol else "?"
    return f"{taban}/pim/flash-discount/{vid}{yol}{ayrac}page={sayfa}&limit={limit}"


def flash(force: bool = False) -> dict:

    if force:
        _CACHE["v"].pop("flash", None)
    if (not force and "flash" in _CACHE["v"]
            and time.time() - _CACHE["z"].get("flash", 0) < 60):
        return _CACHE["v"]["flash"]

    def _donustur(tum: list) -> dict:
        urunler_, aday, katili = [], 0, 0
        for u in tum:
            periyotlar = u.get("periodInfo") or []
            katildi = any(p.get("acceptedPrice") is not None for p in periyotlar)
            katili += 1 if katildi else 0
            aday += 0 if katildi else 1
            urunler_.append({
                "barkod": str(u.get("barcode") or u.get("stockCode") or ""),
                "kod": u.get("stockCode") or "",
                "ad": u.get("title") or "",
                "img": u.get("imageSrc") or "",
                "satis": u.get("price"),
                "stok": u.get("inventoryQuantity"),
                "kom": ((u.get("commission") or {}).get("percentage")),
                "katildi": katildi,
                "teklif": {"tarihler": [{


                    "id": (p.get("id") if p.get("id") is not None
                           else p.get("hashId")),
                    "periodTypeId": p.get("periodTypeId"),
                    "baslik": p.get("title") or "",
                    "tarihStr": str(p.get("startAt") or "")[:16],
                    "sonKabul": str(p.get("lastAcceptTime") or "")[:16],
                    "fiyat": p.get("suggestedPrice"),
                    "katildi": p.get("acceptedPrice") is not None,
                    "appliedFiyat": p.get("acceptedPrice"),
                    "endMs": (_ms_iso(p.get("endAt"))),
                } for p in periyotlar]},
            })
        return {"urunler": urunler_, "sayilar": {"aday": aday, "katili": katili}}

    def _cek_sayfa_ws() -> list:
        import asyncio as _aio
        import urllib.request as _ur
        import websockets as _ws
        hedefler = json.loads(_ur.urlopen(
            "http://127.0.0.1:9222/json/list", timeout=6).read())
        h = next((x for x in hedefler if x.get("type") == "page"
                  and "satici.idefix.com" in (x.get("url") or "")), None)
        if not h:
            raise RuntimeError("İdefix panel sekmesi yok (satici.idefix.com)")
        ifade = """(async () => {
          const [taban, vid, yollar] = %s;
          const tok = (()=>{try{const o=JSON.parse(localStorage.getItem('persist:root')||'{}');
              return (JSON.parse(o.auth||'{}').token)||''}catch(e){return ''}})();
          const tum = [];




          for (const yol of yollar) {
            let say = 0;
            for (let sn = 1; sn < 30; sn++) {
              const ayrac = yol.includes('?') ? '&' : '?';
              const r = await fetch(taban + '/pim/flash-discount/' + vid + yol + ayrac + 'page=' + sn + '&limit=50',
                {headers: {'Content-Type': 'application/json', 'token': tok}});


              if (r.status === 401) throw new Error('İdefix oturumu düşmüş (401 AUTH_NEED_RELOGIN)');
              if (r.status !== 200) break;
              let veri; try { veri = JSON.parse(await r.text()); } catch (e) { break; }
              const items = veri.items || [];
              tum.push(...items);
              say += items.length;
              if (say >= (veri.totalCount || 0) || items.length < 50) break;
            }
          }
          return JSON.stringify(tum);
        })()""" % json.dumps([PANEL_BASE, _vid(), list(FLASH_YOLLARI)])

        async def _calis():
            async with _ws.connect(h["webSocketDebuggerUrl"], open_timeout=8,
                                   max_size=64 * 1024 * 1024) as ws:
                await ws.send(json.dumps(
                    {"id": 1, "method": "Runtime.evaluate",
                     "params": {"expression": ifade, "awaitPromise": True,
                                "returnByValue": True}}))
                while True:
                    c = json.loads(await _aio.wait_for(ws.recv(), timeout=120))
                    if c.get("id") == 1:
                        sonuc = (c.get("result") or {}).get("result") or {}
                        if sonuc.get("type") == "string":
                            return json.loads(sonuc["value"])
                        istisna = ((c.get("result") or {})
                                   .get("exceptionDetails") or {}).get("text")
                        raise RuntimeError(f"flash sayfa js hatası: "
                                           f"{istisna or sonuc}")
        with SAYFA_WS_KILIT:
            return _aio.run(_calis())

    def _cek_playwright() -> list:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp("http://127.0.0.1:9222",
                                             timeout=15000)
            try:
                sayfa = next((pg for ctx in br.contexts for pg in ctx.pages
                              if "satici.idefix.com" in (pg.url or "")), None)
                if sayfa is None:
                    raise RuntimeError("İdefix panel sekmesi yok (satici.idefix.com)")
                vid = _vid()
                tum = []


                for yol in FLASH_YOLLARI:
                    for sayfa_no in range(1, 30):
                        js = """async ([u]) => {
                        const tok = (()=>{try{const o=JSON.parse(localStorage.getItem('persist:root')||'{}');
                            return (JSON.parse(o.auth||'{}').token)||''}catch(e){return ''}})();
                        const r = await fetch(u, {headers:{'Content-Type':'application/json','token':tok}});
                        return {s: r.status, b: await r.text()};
                    }"""
                        url = _flash_sayfa_url(PANEL_BASE, vid, yol, sayfa_no)
                        d = sayfa.evaluate(js, [url])
                        if d["s"] == 401:
                            raise RuntimeError("İdefix oturumu düşmüş (401 AUTH_NEED_RELOGIN)")
                        if d["s"] != 200:
                            break
                        try:
                            veri = json.loads(d["b"])
                        except Exception:
                            break
                        items = veri.get("items") or []
                        tum += items
                        if len(tum) >= int(veri.get("totalCount") or 0) or len(items) < 50:
                            break
            finally:
                br.close()
        return tum

    def _cek() -> dict:
        try:
            tum = _cek_sayfa_ws()
        except Exception:
            tum = _cek_playwright()
        return _donustur(tum)


    try:
        v = _cek()
    except Exception:
        return _CACHE["v"].get("flash") or {"urunler": [], "sayilar": {}}
    if v:
        _CACHE["v"]["flash"] = v
        _CACHE["z"]["flash"] = time.time()
    return v


def flash_katil(period_kayit_id: str, fiyat: float) -> dict:

    try:
        _fdid = int(str(period_kayit_id).strip())
    except (TypeError, ValueError):
        _fdid = str(period_kayit_id)
    d = _mcapi_aksiyon(f"/pim/flash-discount/{_vid()}/accept",
                       {"acceptedFlashDiscountId": _fdid,
                        "acceptedPrice": round(float(fiyat), 2)})
    if d.get("s") in (200, 201, 204):
        return {"status": "ok", "kanal": "flash-accept",
                "yanit": str(d.get("b"))[:160]}
    return {"status": "err",
            "hata": f"HTTP {d.get('s')}: {str(d.get('b'))[:180]}"}


def flash_cikis(flash_discount_ids: list) -> dict:

    d = _mcapi_aksiyon(f"/pim/flash-discount/{_vid()}/bulk-cancel",
                       {"flashDiscountIds": [
                           (int(str(x)) if str(x).strip().lstrip("-").isdigit()
                            else x)
                           for x in (flash_discount_ids or [])]})
    if d.get("s") in (200, 201, 204):
        return {"status": "ok", "kanal": "flash-bulk-cancel",
                "yanit": str(d.get("b"))[:160]}
    return {"status": "err",
            "hata": f"HTTP {d.get('s')}: {str(d.get('b'))[:180]}"}


def _mcapi_sayfa_ws(yol: str, govde: dict | None, method: str,
                    dosya_b64: str | None, dosya_ad: str) -> dict:

    import asyncio as _aio
    import urllib.request as _ur
    import websockets as _ws
    import json as _json
    try:
        hedefler = _json.loads(_ur.urlopen(
            "http://127.0.0.1:9222/json/list", timeout=6).read())
    except Exception as e:
        raise RuntimeError(f"CDP /json/list yok: {e}")
    h = next((x for x in hedefler if x.get("type") == "page"
              and "satici.idefix.com" in (x.get("url") or "")), None)
    if not h:
        raise RuntimeError("İdefix panel sekmesi yok (satici.idefix.com)")
    url = f"{PANEL_BASE}{yol}"

    ifade = """(async () => {
      const [u, m, g, ad, b64] = %s;
      const tok = (()=>{try{const o=JSON.parse(localStorage.getItem('persist:root')||'{}');
          return (JSON.parse(o.auth||'{}').token)||''}catch(e){return ''}})();
      let r;
      if (b64) {
        const bayt = Uint8Array.from(atob(b64), c=>c.charCodeAt(0));
        const fd = new FormData();
        fd.append('files[]', new Blob([bayt],{type:'application/pdf'}), ad);
        r = await fetch(u, {method:'POST', headers:{'token':tok}, body:fd});
      } else {
        r = await fetch(u, {method:m,
          headers:{'Content-Type':'application/json','token':tok},
          body:g?JSON.stringify(g):undefined});
      }
      return JSON.stringify({s:r.status, b:(await r.text()).slice(0,1500)});
    })()""" % _json.dumps([url, method, govde, dosya_ad, dosya_b64],
                          ensure_ascii=False)

    async def _calis():
        async with _ws.connect(h["webSocketDebuggerUrl"], open_timeout=8,
                               max_size=64 * 1024 * 1024) as ws:
            await ws.send(_json.dumps(
                {"id": 1, "method": "Runtime.evaluate",
                 "params": {"expression": ifade, "awaitPromise": True,
                            "returnByValue": True}}))
            while True:
                c = _json.loads(await _aio.wait_for(ws.recv(), timeout=90))
                if c.get("id") == 1:
                    sonuc = (c.get("result") or {}).get("result") or {}
                    if sonuc.get("type") == "string":
                        return _json.loads(sonuc["value"])
                    istisna = ((c.get("result") or {})
                               .get("exceptionDetails") or {}).get("text")
                    raise RuntimeError(f"sayfa js hatası: {istisna or sonuc}")
    with SAYFA_WS_KILIT:
        return _aio.run(_calis())


def _mcapi_aksiyon(yol: str, govde: dict | None = None, method: str = "POST",
                   dosya_b64: str | None = None,
                   dosya_ad: str = "fatura.pdf") -> dict:

    from playwright.sync_api import sync_playwright
    import time as _tz

    son_hata = None
    for _ in range(2):
        try:
            return _mcapi_sayfa_ws(yol, govde, method, dosya_b64, dosya_ad)
        except Exception as e:
            son_hata = e
            _tz.sleep(2)

    for deneme in range(3):
        try:
            br = p_chromium_baglan()
        except Exception as e:
            son_hata = e
            _tz.sleep(6)
            continue
        try:
            sayfa = next((pg for ctx in br.contexts for pg in ctx.pages
                          if "satici.idefix.com" in (pg.url or "")), None)
            if sayfa is None:
                raise RuntimeError("İdefix panel sekmesi yok (satici.idefix.com)")
            url = f"{PANEL_BASE}{yol}"
            return _mcapi_degerlendir(sayfa, url, govde, method, dosya_b64, dosya_ad)
        except Exception as e:
            son_hata = e
            _tz.sleep(6)
        finally:
            try:
                br.close()
            except Exception as _sh:
                _sessiz(_sh)
    raise RuntimeError(f"İD mcapi CDP hatası: {son_hata}")


def p_chromium_baglan():
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    br = pw.chromium.connect_over_cdp("http://127.0.0.1:9222", timeout=20000)
    return br


def _mcapi_degerlendir(sayfa, url, govde, method, dosya_b64, dosya_ad):
    if dosya_b64:
        js = """async ([u, ad, b64]) => {
            const tok = (()=>{try{const o=JSON.parse(localStorage.getItem('persist:root')||'{}');
                return (JSON.parse(o.auth||'{}').token)||''}catch(e){return ''}})();
            const bayt = Uint8Array.from(atob(b64), c=>c.charCodeAt(0));
            const fd = new FormData();
            fd.append('files[]', new Blob([bayt],{type:'application/pdf'}), ad);
            const r = await fetch(u, {method:'POST', headers:{'token':tok}, body:fd});
            return {s:r.status, b:(await r.text()).slice(0,1500)};
        }"""
        return sayfa.evaluate(js, [url, dosya_ad, dosya_b64])
    js = """async ([u, m, g]) => {
        const tok = (()=>{try{const o=JSON.parse(localStorage.getItem('persist:root')||'{}');
            return (JSON.parse(o.auth||'{}').token)||''}catch(e){return ''}})();
        const r = await fetch(u, {method:m,
            headers:{'Content-Type':'application/json','token':tok},
            body:g?JSON.stringify(g):undefined});
        return {s:r.status, b:(await r.text()).slice(0,300)};
    }"""
    return sayfa.evaluate(js, [url, method, govde])


def _shipment_id_bul(siparis_no: str):

    for s in (siparisler().get("siparisler") or []):
        if str(s.get("no")) == str(siparis_no):
            return s.get("siparisId") or s.get("id")
    return None


IDF_PICKING_VE_SONRASI = frozenset({
    "shipment_picking", "shipment_invoiced", "shipment_in_cargo",
    "shipment_delivered", "shipment_approved"})
_BASARI_KODLARI = frozenset({200, 201, 202, 204})
_RESMI_YEDEK_KODLARI = frozenset({401, 403, 404, 405})
_DOGRULA_DENEME = 2
_DOGRULA_ARA = 1.5


def _ozet(metin, n: int = 160) -> str:
    return " ".join(str(metin or "").split())[:n]


def _altyapi_kodu_mu(kod) -> bool:

    return kod is None or kod == 429 or (isinstance(kod, int) and kod >= 500)


def idf_sevkiyat_durumu(sid, no: str | None = None) -> str | None:

    vid = _vid()
    H = _H()
    sorgular = [{"ids": str(sid)}]
    if no and str(no) != str(sid):
        sorgular.append({"orderNumber": str(no)})
    for ek in sorgular:
        r = httpx.get(f"{BASE}/oms/{vid}/list",
                      params={"vendor": vid, "page": 1, "limit": 20, **ek},
                      headers=H, timeout=30)
        if r.status_code != 200:
            raise RuntimeError(f"statü sorgusu HTTP {r.status_code}: {_ozet(r.text, 120)}")
        for it in (r.json().get("items") or []):
            if str(it.get("id")) == str(sid):
                return str(it.get("status") or "")
    return None


def _guncelle_sonuc(ok: bool, kanal, t0: float, *, http=None, altyapi: bool = False,
                    hata=None, durum_kod=None, zaten: bool = False) -> dict:
    d = {"status": "ok" if ok else "err", "kanal": kanal, "http": http,
         "altyapi": bool(altyapi) and not ok, "hata": None if ok else hata,
         "durumKod": durum_kod, "sure": round(time.time() - t0, 1)}
    if zaten:
        d["zaten"] = True
    return d


def _zaten_islemde(sid, no) -> str | None:

    try:
        dk = idf_sevkiyat_durumu(sid, no)
    except Exception as e:
        _sessiz(e)
        return None
    return dk if dk in IDF_PICKING_VE_SONRASI else None


def idf_durum_guncelle(sid, durum: str = "picking", no: str | None = None) -> dict:

    if durum != "picking":
        raise ValueError("idf_durum_guncelle yalnız 'picking' içindir (fatura ayrı akış)")
    t0 = time.time()
    vid, sid = _vid(), str(sid)
    H = _H()
    kanal = http = None
    resmi_not = ""

    try:
        r = httpx.post(f"{BASE}/oms/{vid}/{sid}/update-shipment-status",
                       json={"status": durum},
                       headers={**H, "Content-Type": "application/json"},
                       timeout=30)
        http = r.status_code
        if http in _BASARI_KODLARI:
            kanal = "resmi"
        elif http in _RESMI_YEDEK_KODLARI:
            resmi_not = f"resmi HTTP {http}: {_ozet(r.text, 80)}"
        elif _altyapi_kodu_mu(http):
            return _guncelle_sonuc(False, "resmi", t0, http=http, altyapi=True,
                                   hata=f"resmi HTTP {http}: {_ozet(r.text)}")
        else:
            zaten = _zaten_islemde(sid, no)
            if zaten:
                return _guncelle_sonuc(True, "resmi", t0, http=http,
                                       durum_kod=zaten, zaten=True)


            resmi_not = f"resmi HTTP {http}: {_ozet(r.text, 80)}"
    except (httpx.HTTPError, OSError) as e:
        resmi_not = f"resmi bağlantı: {_ozet(repr(e), 100)}"

    if kanal is None:
        try:
            d = _mcapi_aksiyon(f"/oms/shipment/{vid}/{sid}/update-shipment-status",
                               {"status": durum})
        except Exception as e:
            return _guncelle_sonuc(False, "panel", t0, altyapi=True,
                                   hata=f"{resmi_not} · panel: {_ozet(str(e), 120)}")
        http = d.get("s")
        if http in _BASARI_KODLARI:
            kanal = "panel"
        elif http in (401, 403) or _altyapi_kodu_mu(http):

            return _guncelle_sonuc(False, "panel", t0, http=http, altyapi=True,
                                   hata=f"{resmi_not} · panel HTTP {http}: {_ozet(d.get('b'))}")
        else:
            zaten = _zaten_islemde(sid, no)
            if zaten:
                return _guncelle_sonuc(True, "panel", t0, http=http,
                                       durum_kod=zaten, zaten=True)
            return _guncelle_sonuc(False, "panel", t0, http=http,
                                   hata=f"panel HTTP {http}: {_ozet(d.get('b'))} ({resmi_not})")

    dk, sorgu_hata = None, None
    for i in range(_DOGRULA_DENEME):
        if i:
            time.sleep(_DOGRULA_ARA)
        try:
            dk = idf_sevkiyat_durumu(sid, no)
            sorgu_hata = None
        except Exception as e:
            sorgu_hata = _ozet(str(e), 120)
            continue
        if dk in IDF_PICKING_VE_SONRASI:
            return _guncelle_sonuc(True, kanal, t0, http=http, durum_kod=dk)

    if kanal == "resmi" and dk == "shipment_ready":
        try:
            d = _mcapi_aksiyon(f"/oms/shipment/{vid}/{sid}/update-shipment-status",
                               {"status": durum})
        except Exception as e:
            _sessiz(e)
            d = {}
        if d.get("s") in _BASARI_KODLARI:
            for i in range(_DOGRULA_DENEME):
                time.sleep(_DOGRULA_ARA)
                try:
                    dk = idf_sevkiyat_durumu(sid, no)
                except Exception as e:
                    _sessiz(e)
                    continue
                if dk in IDF_PICKING_VE_SONRASI:
                    return _guncelle_sonuc(True, "panel", t0, http=d.get("s"), durum_kod=dk)
    if sorgu_hata and dk is None:
        return _guncelle_sonuc(False, kanal, t0, http=http, altyapi=True,
                               hata=f"{kanal} HTTP {http} ama statü doğrulanamadı: {sorgu_hata}")
    return _guncelle_sonuc(False, kanal, t0, http=http, durum_kod=dk,
                           hata=f"{kanal} HTTP {http} döndü ama statü "
                                f"{dk or 'bulunamadı'} — işleme alınmadı sayıldı")


OTO_DEFTER_YOL = ROOT / "data" / "idf_oto_isleme.json"
OTO_AYAR_YOL = ROOT / "config" / "idefix_oto.json"
OTO_KADEME_DK = (2, 5, 15, 30, 60)
OTO_AZAMI_HATA = 8
OTO_TUR_AZAMI = 50
OTO_TUR_ARALIK = 60
OTO_ALTYAPI_BEKLE = 120
_OTO_DEFTER_AZAMI = 500
_OTO_DEFTER_KILIT = threading.Lock()
_OTO_TUR_KILIT = threading.Lock()
_OTO_DURUM: dict = {"sonraki_tur": 0.0, "son_tur": None, "son_detay": None,
                    "ayar_uyari": None}
_SID_KILITLER: dict = {}


def _sid_kilidi(sid) -> threading.Lock:

    with _OTO_DEFTER_KILIT:
        return _SID_KILITLER.setdefault(str(sid), threading.Lock())


def idf_oto_ayar() -> dict:

    try:
        ham = OTO_AYAR_YOL.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"oto_isleme_al": True, "kaynak": "varsayilan"}
    except OSError as e:
        return _oto_ayar_bozuk(f"okunamadı: {e}")
    try:
        d = json.loads(ham)
        if not isinstance(d, dict):
            raise ValueError("JSON nesnesi değil")
        deger = d.get("oto_isleme_al", True)
        if not isinstance(deger, bool):
            raise ValueError(f"oto_isleme_al true/false olmalı: {deger!r}")
    except ValueError as e:
        return _oto_ayar_bozuk(str(e))
    _OTO_DURUM["ayar_uyari"] = None
    return {"oto_isleme_al": deger, "kaynak": "dosya"}


def _oto_ayar_bozuk(neden: str) -> dict:
    neden = _ozet(neden, 160)
    if _OTO_DURUM.get("ayar_uyari") != neden:
        print(f"[idf-oto] {OTO_AYAR_YOL.name} bozuk ({neden}) — otomatik işleme alma AÇIK varsayıldı",
              flush=True)
        _OTO_DURUM["ayar_uyari"] = neden
    return {"oto_isleme_al": True, "kaynak": "bozuk", "hata": neden}


def _oto_defter_oku() -> dict:

    try:
        d = json.loads(OTO_DEFTER_YOL.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        print(f"[idf-oto] defter okunamadı ({_ozet(e, 120)}) — boş defterle devam", flush=True)
        try:
            os.replace(OTO_DEFTER_YOL, OTO_DEFTER_YOL.with_name(OTO_DEFTER_YOL.name + ".bozuk"))
        except OSError as e2:
            _sessiz(e2)
        return {}
    return d if isinstance(d, dict) else {}


def _oto_defter_yaz(d: dict) -> None:

    if len(d) > _OTO_DEFTER_AZAMI:
        tut = sorted(d.items(), key=lambda kv: (kv[1] or {}).get("son") or 0,
                     reverse=True)[:_OTO_DEFTER_AZAMI]
        d = dict(tut)
    OTO_DEFTER_YOL.parent.mkdir(parents=True, exist_ok=True)
    tmp = OTO_DEFTER_YOL.with_name(
        f"{OTO_DEFTER_YOL.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, OTO_DEFTER_YOL)


def _oto_defter_isle(sid: str, no: str, sonuc: dict, simdi: float,
                     elle: bool = False) -> dict:

    with _OTO_DEFTER_KILIT:
        d = _oto_defter_oku()
        k = dict(d.get(sid) or {"no": no, "ilk": int(simdi), "deneme": 0})
        k["no"] = no or k.get("no")
        k["son"] = int(simdi)
        k["kanal"] = sonuc.get("kanal")
        if sonuc.get("status") == "ok":
            k.update(durum="ok", hata=None, sonraki=None)
            if elle:
                k["elle"] = True
        elif sonuc.get("altyapi"):
            k.update(durum="ertelendi", hata=sonuc.get("hata"),
                     sonraki=int(simdi + OTO_ALTYAPI_BEKLE))
        else:
            k["deneme"] = int(k.get("deneme") or 0) + 1
            k["hata"] = sonuc.get("hata")
            if k["deneme"] >= OTO_AZAMI_HATA:
                k.update(durum="vazgecildi", sonraki=None)
            else:
                dk = OTO_KADEME_DK[min(k["deneme"], len(OTO_KADEME_DK)) - 1]
                k.update(durum="hata", sonraki=int(simdi + dk * 60))
        d[sid] = k
        _oto_defter_yaz(d)
        return k


def idf_hazir_sevkiyatlar(azami_sayfa: int = 10) -> list:

    vid = _vid()
    H = _H()
    tum, sayfa = [], 1
    while sayfa <= azami_sayfa:
        r = httpx.get(f"{BASE}/oms/{vid}/list",
                      params={"vendor": vid, "state": "shipment_ready",
                              "page": sayfa, "limit": 50},
                      headers=H, timeout=40)
        if r.status_code != 200:
            raise RuntimeError(f"İD hazır sevkiyat listesi HTTP {r.status_code}: "
                               f"{_ozet(r.text, 120)}")
        d = r.json() or {}
        items = d.get("items") or []
        tum += items
        if len(items) < 50 or len(tum) >= int(d.get("totalCount") or 0):
            break
        sayfa += 1
    hazir = [it for it in tum if str(it.get("status") or "") == "shipment_ready"
             and it.get("id") not in (None, "")]

    def _sira(it):
        try:
            return (0, int(it.get("id")))
        except (TypeError, ValueError):
            return (1, str(it.get("id")))
    return sorted(hazir, key=_sira)


def idf_oto_isleme_turu(simdi: float | None = None, uyari=None) -> str:

    if not _OTO_TUR_KILIT.acquire(blocking=False):
        return "önceki tur sürüyor — atlandı"
    try:
        simdi = time.time() if simdi is None else float(simdi)
        ayar = idf_oto_ayar()
        if not ayar["oto_isleme_al"]:
            _OTO_DURUM.update(son_tur=simdi, son_detay="kapalı (ayar)")
            return "kapalı — config/idefix_oto.json oto_isleme_al=false"
        if simdi < (_OTO_DURUM.get("sonraki_tur") or 0):
            return f"bekliyor — sonraki tur {int(_OTO_DURUM['sonraki_tur'] - simdi)} sn sonra"
        _OTO_DURUM["sonraki_tur"] = simdi + OTO_TUR_ARALIK
        hazir = idf_hazir_sevkiyatlar()
        with _OTO_DEFTER_KILIT:
            defter = _oto_defter_oku()
        adaylar, kademede, kapali = [], 0, 0
        for it in hazir:
            sid = str(it.get("id"))
            k = defter.get(sid) or {}
            if k.get("durum") in ("ok", "vazgecildi"):
                kapali += 1
                continue
            if (k.get("sonraki") or 0) > simdi:
                kademede += 1
                continue
            adaylar.append((sid, str(it.get("orderNumber") or sid)))
        sayi = {"ok": 0, "ertelendi": 0, "hata": 0, "vazgecildi": 0}
        for sid, no in adaylar[:OTO_TUR_AZAMI]:
            with _sid_kilidi(sid):
                with _OTO_DEFTER_KILIT:
                    elle_ok = (_oto_defter_oku().get(sid) or {}).get("durum") == "ok"
                if elle_ok:
                    kapali += 1
                    continue
                try:
                    sonuc = idf_durum_guncelle(sid, "picking", no=no)
                except Exception as e:
                    sonuc = {"status": "err", "altyapi": False, "kanal": None, "sure": 0.0,
                             "hata": f"beklenmeyen: {_ozet(repr(e), 180)}"}
                k = _oto_defter_isle(sid, no, sonuc, simdi)
            if sonuc.get("status") == "ok":
                sayi["ok"] += 1
                _CACHE["v"].pop("siparisler", None)
                print(f"[idf-oto] {no} sid={sid} picking ✓ ({sonuc.get('kanal')}, "
                      f"{sonuc.get('sure', 0)} sn)" + (" — zaten işlemdeydi"
                                                       if sonuc.get("zaten") else ""),
                      flush=True)
            elif sonuc.get("altyapi"):
                sayi["ertelendi"] += 1
                print(f"[idf-oto] {no} sid={sid} ertelendi: {sonuc.get('hata')}", flush=True)

                _OTO_DURUM["sonraki_tur"] = simdi + OTO_ALTYAPI_BEKLE
                break
            else:
                if k.get("durum") == "vazgecildi":
                    sayi["vazgecildi"] += 1
                    print(f"[idf-oto] {no} sid={sid} HATA: {sonuc.get('hata')} — "
                          f"{k.get('deneme')} denemede VAZGEÇİLDİ, elle işleme alın", flush=True)
                    if uyari:
                        try:
                            uyari(no, sid, str(sonuc.get("hata") or ""))
                        except Exception as e:
                            print(f"[idf-oto] uyarı kaydı düştü: {_ozet(repr(e), 160)}", flush=True)
                else:
                    sayi["hata"] += 1
                    dk = int(((k.get("sonraki") or simdi) - simdi) / 60)
                    print(f"[idf-oto] {no} sid={sid} HATA {sonuc.get('hata')} "
                          f"(deneme {k.get('deneme')}, sonraki {dk} dk)", flush=True)
        if not hazir:
            detay = "bekleyen (shipment_ready) sipariş yok"
        else:
            detay = (f"{len(hazir)} hazır · {sayi['ok']} işleme alındı · "
                     f"{sayi['ertelendi']} ertelendi · {sayi['hata']} hata")
            if sayi["vazgecildi"]:
                detay += f" · {sayi['vazgecildi']} vazgeçildi"
            if kademede:
                detay += f" · {kademede} kademede"
            if kapali:
                detay += f" · {kapali} defterde kapalı"
            if len(adaylar) > OTO_TUR_AZAMI:
                detay += f" · {len(adaylar) - OTO_TUR_AZAMI} sonraki tura"
        _OTO_DURUM.update(son_tur=simdi, son_detay=detay)
        return detay
    finally:
        _OTO_TUR_KILIT.release()


def _saat_yaz(z) -> str | None:
    if not z:
        return None
    return time.strftime("%d.%m %H:%M:%S", time.localtime(float(z)))


def idf_oto_durum(adet: int = 20) -> dict:

    from collections import Counter
    ayar = idf_oto_ayar()
    with _OTO_DEFTER_KILIT:
        d = _oto_defter_oku()
    son = sorted(d.items(), key=lambda kv: (kv[1] or {}).get("son") or 0,
                 reverse=True)[:max(1, int(adet))]
    return {
        "ayar": ayar,
        "sonTur": _saat_yaz(_OTO_DURUM.get("son_tur")),
        "sonDetay": _OTO_DURUM.get("son_detay"),
        "sonrakiTur": _saat_yaz(_OTO_DURUM.get("sonraki_tur")),
        "sayac": dict(Counter(str((k or {}).get("durum")) for k in d.values())),
        "toplam": len(d),
        "kayitlar": [{"sid": sid, **k, "ilkSaat": _saat_yaz(k.get("ilk")),
                      "sonSaat": _saat_yaz(k.get("son")),
                      "sonrakiSaat": _saat_yaz(k.get("sonraki"))} for sid, k in son],
    }


def idf_isleme_al(siparis_no: str) -> dict:

    sid = _shipment_id_bul(siparis_no)
    if not sid:
        return {"status": "err", "hata": "shipment id bulunamadı — İD sipariş "
                                          "listesi taze değilse Yenile'ye bas"}
    sid = str(sid)
    with _sid_kilidi(sid):
        with _OTO_DEFTER_KILIT:
            k = _oto_defter_oku().get(sid) or {}
        if k.get("durum") == "ok":
            return {"status": "ok", "zaten": True, "kanal": k.get("kanal")}
        sonuc = idf_durum_guncelle(sid, "picking", no=str(siparis_no))
        if sonuc.get("status") == "ok":
            _oto_defter_isle(sid, str(siparis_no), sonuc, time.time(), elle=True)
    if sonuc.get("status") == "ok":
        _CACHE["v"].pop("siparisler", None)
        print(f"[idf-oto] {siparis_no} sid={sid} picking ✓ ({sonuc.get('kanal')}, "
              f"{sonuc.get('sure', 0)} sn) — elle", flush=True)
        yanit = {"status": "ok", "kanal": sonuc.get("kanal"), "sure": sonuc.get("sure")}
        if sonuc.get("zaten"):
            yanit["zaten"] = True
        return yanit
    return {"status": "err", "hata": sonuc.get("hata") or "bilinmeyen hata",
            "kanal": sonuc.get("kanal"), "altyapi": sonuc.get("altyapi")}


def idf_fatura_gonder(siparis_no: str, fatura_no: str,
                      pdf_b64: str | None = None) -> dict:

    sid = _shipment_id_bul(siparis_no)
    if not sid:
        return {"status": "err",
                "hata": f"shipment id bulunamadı ({siparis_no}) — İD "
                        "sipariş listesi taze değilse Yenile'ye bas"}
    vid = _vid()
    yukleme_url = None
    if pdf_b64:
        dy = _mcapi_aksiyon(
            f"/oms/upload/shipment-invoice-document/{sid}",
            dosya_b64=pdf_b64,
            dosya_ad=f"{fatura_no or 'fatura'}.pdf")
        if dy.get("s") not in (200, 201, 204):
            return {"status": "err",
                    "hata": f"PDF yükleme HTTP {dy.get('s')}: "
                            f"{str(dy.get('b'))[:160]}"}


        try:
            veri = json.loads(dy.get("b") or "{}")
        except Exception:
            veri = {}
        adaylar = [veri.get("data"), veri.get("data", {}).get("data")
                   if isinstance(veri.get("data"), dict) else None, veri]
        for aday in adaylar:
            if isinstance(aday, dict):
                for k in ("url", "link", "path", "fileUrl", "documentUrl",
                          "filePath", "fileLink"):
                    if aday.get(k):
                        yukleme_url = aday[k]
                        break
            if yukleme_url:
                break

    govde_adaylari = []
    if yukleme_url:
        govde_adaylari.append({"invoiceLink": yukleme_url,
                               "invoiceNumber": str(fatura_no)})
        govde_adaylari.append({"invoiceLink": yukleme_url})
    if fatura_no:
        govde_adaylari.append({"invoiceNumber": str(fatura_no),
                                "invoiceLink": str(fatura_no)})
    for govde in govde_adaylari:
        d = _mcapi_aksiyon(f"/oms/shipment/{vid}/{sid}/invoice-link", govde)
        if d.get("s") in (200, 201, 204):
            return {"status": "ok", "kanal": "invoice-link",
                    "pdf": bool(pdf_b64), "yanit": str(d.get("b"))[:160]}

    if fatura_no:
        d = _mcapi_aksiyon(
            f"/oms/shipment/{vid}/update-shipments-status",
            {"shipments": [sid], "status": "invoiced",
             "invoiceNumber": str(fatura_no)})
        if d.get("s") in (200, 201, 204):
            return {"status": "ok", "kanal": "status-invoiced",
                    "pdf": bool(pdf_b64)}
        return {"status": "err",
                "hata": f"HTTP {d.get('s')}: {str(d.get('b'))[:160]}"}
    return {"status": "err",
            "hata": "invoice-link başarısız ve fatura no yok — PDF + fatura "
                    "no ile tekrar dene"}


def idf_fatura_link_gonder(siparis_no: str, link: str) -> dict:

    sid = _shipment_id_bul(siparis_no)
    if not sid:
        return {"status": "err",
                "hata": f"shipment id bulunamadı ({siparis_no}) — İD "
                        "sipariş listesi taze değilse Yenile'ye bas"}


    try:
        r = httpx.post(f"{BASE}/oms/{_vid()}/{sid}/invoice-link",
                       json={"invoiceLink": str(link)},
                       headers={**_H(), "Content-Type": "application/json"},
                       timeout=30)
        if r.status_code in (200, 201, 202, 204):
            return {"status": "ok", "kanal": "resmi-api",
                    "yanit": r.text[:160]}
        resmi_hata = f"resmi API HTTP {r.status_code}: {r.text[:120]}"
    except Exception as e:
        resmi_hata = f"resmi API bağlantı: {e}"[:140]
    d = _mcapi_aksiyon(f"/oms/shipment/{_vid()}/{sid}/invoice-link",
                       {"invoiceLink": str(link)})
    if d.get("s") in (200, 201, 204):
        return {"status": "ok", "kanal": "panel-bff",
                "yanit": str(d.get("b"))[:160]}
    hata = f"HTTP {d.get('s')}: {str(d.get('b'))[:160]}"
    if d.get("s") in (400, 422):
        hata += " — link gerçek bir .pdf ve herkese açık olmalı"
    return {"status": "err", "hata": f"{hata} ({resmi_hata})"}


def idf_etiket_damgasi(siparis_no: str) -> dict:

    sid = _shipment_id_bul(siparis_no)
    if not sid:
        return {"status": "err", "hata": "shipment id bulunamadı"}
    d = _mcapi_aksiyon(
        f"/oms/shipment/{_vid()}/set-sticker-print-dates",
        {"shipments": [sid]})
    if d.get("s") in (200, 201, 204):
        return {"status": "ok"}
    return {"status": "err", "hata": f"HTTP {d.get('s')}"}


SORU_SEKMELERI = ("tabUnansweredQuestion", "tabAnsweredQuestion", "tabAllQuestion")
SORU_CEVAP_ENAZ, SORU_CEVAP_ENCOK = 15, 999
_SORU_SAYFA = 50
_SORU_BEKLEYEN_SAYFA = 3
_SORU_TTL = 60
_SORU_HATA_TTL = 120
_SORU_BAYAT_AZAMI = 600
_SORU_CACHE: dict = {"z": 0.0, "v": None, "hz": 0.0, "hata": None, "zorla": False}
_SORU_SON_CEVAP: dict = {}
_SORU_SON_CEVAP_SN = 900


def _mcapi_oku(yollar: list) -> list:

    import asyncio as _aio
    import urllib.request as _ur
    import websockets as _ws
    try:
        hedefler = json.loads(_ur.urlopen("http://127.0.0.1:9222/json/list", timeout=6).read())
    except Exception as e:
        raise RuntimeError(f"CDP /json/list yok: {e}")
    h = next((x for x in hedefler if x.get("type") == "page"
              and "satici.idefix.com" in (x.get("url") or "")), None)
    if not h:
        raise RuntimeError("İdefix panel sekmesi yok (satici.idefix.com)")
    ifade = """(async () => {
      const adresler = %s;
      const tok = (()=>{try{const o=JSON.parse(localStorage.getItem('persist:root')||'{}');
          return (JSON.parse(o.auth||'{}').token)||''}catch(e){return ''}})();
      if (!tok) return JSON.stringify([{s: 401, b: ''}]);
      const cikti = [];
      for (const u of adresler) {
        const r = await fetch(u, {headers: {'Content-Type': 'application/json', 'token': tok}});
        cikti.push({s: r.status, b: await r.text()});
        if (r.status === 401) break;
      }
      return JSON.stringify(cikti);
    })()""" % json.dumps([PANEL_BASE + str(y) for y in yollar])

    async def _calis():
        async with _ws.connect(h["webSocketDebuggerUrl"], open_timeout=8,
                               max_size=64 * 1024 * 1024) as ws:
            await ws.send(json.dumps(
                {"id": 1, "method": "Runtime.evaluate",
                 "params": {"expression": ifade, "awaitPromise": True,
                            "returnByValue": True}}))
            while True:
                c = json.loads(await _aio.wait_for(ws.recv(), timeout=45))
                if c.get("id") == 1:
                    sonuc = (c.get("result") or {}).get("result") or {}
                    if sonuc.get("type") == "string":
                        return json.loads(sonuc["value"])
                    istisna = ((c.get("result") or {})
                               .get("exceptionDetails") or {}).get("text")
                    raise RuntimeError(f"sorular sayfa js hatası: {istisna or sonuc}")
    if not SAYFA_WS_KILIT.acquire(timeout=8):
        raise RuntimeError("İdefix sekmesi meşgul (başka okuma sürüyor)")
    try:
        return _aio.run(_calis())
    finally:
        SAYFA_WS_KILIT.release()


def _soru_govde(d) -> dict:

    kod = (d or {}).get("s")
    if kod == 401:
        raise RuntimeError("İdefix oturumu düşmüş (401 AUTH_NEED_RELOGIN)")
    if kod != 200:
        raise RuntimeError(f"İdefix sorular HTTP {kod}")
    try:
        v = json.loads((d or {}).get("b") or "")
    except Exception:
        raise RuntimeError("İdefix sorular yanıtı JSON değil")
    if not isinstance(v, dict):
        raise RuntimeError("İdefix sorular yanıtı beklenen biçimde değil")
    return v


def _soru_yolu(sekme: str, sayfa: int, limit: int = _SORU_SAYFA) -> str:
    return (f"/pim/product-question/byvendor/{_vid()}?page={int(sayfa)}&limit={int(limit)}"
            f"&tabName={sekme}&sort=newest")


def _soru_ms(t) -> int:
    return _ms_iso(str(t or "").replace("Z", "+00:00")) or 0


def _soru_satir(x: dict) -> dict:

    urun = x.get("product") or {}
    fiyat = x.get("price") or {}
    musteri = x.get("customer") or {}
    cevaplar = [c for c in (x.get("productQuestionAnswer") or [])
                if isinstance(c, dict) and not c.get("deletedAt")]
    son = cevaplar[-1] if cevaplar else {}
    gorseller = urun.get("images") or []
    img = gorseller[0].get("src") if gorseller and isinstance(gorseller[0], dict) else None
    tarih = _soru_ms(x.get("createdAt"))
    mesajlar = [{"kim": "musteri", "metin": x.get("questionBody") or "", "tarih": tarih}]
    for c in cevaplar:
        mesajlar.append({"kim": "biz", "metin": c.get("answerBody") or "",
                         "tarih": _soru_ms(c.get("createdAt"))})
    return {
        "id": x.get("id"), "pz": "idf",
        "soru": x.get("questionBody") or "", "cevap": son.get("answerBody") or "",
        "soruImg": None, "mesajlar": mesajlar,
        "urun": urun.get("title") or "", "kod": fiyat.get("stockCode") or "",
        "barkod": str(urun.get("barcode") or ""),
        "img": (img if str(img or "").startswith("http") else None),
        "soran": " ".join(p for p in (str(musteri.get("firstName") or "").strip(),
                                      str(musteri.get("lastName") or "").strip()) if p),
        "platform": "İdefix",
        "durum": ("yanıtlandı" if cevaplar else "bekliyor"),
        "tarih": tarih,
        "cevapTarih": (_soru_ms(son.get("createdAt")) if cevaplar else 0),
    }


def _soru_cevapli_kopya(s: dict, cevap: str, z: float) -> dict:

    ms = int(z * 1000)
    return {**s, "durum": "yanıtlandı", "cevap": cevap, "cevapTarih": ms, "yerel": True,
            "mesajlar": list(s.get("mesajlar") or []) + [{"kim": "biz", "metin": cevap, "tarih": ms}]}


def _soru_son_cevap_uygula(veri: dict) -> dict:

    simdi = time.time()
    for sid in [k for k, v in list(_SORU_SON_CEVAP.items()) if simdi - v["z"] > _SORU_SON_CEVAP_SN]:
        _SORU_SON_CEVAP.pop(sid, None)
    if not _SORU_SON_CEVAP or not isinstance(veri, dict):
        return veri
    sorular = list(veri.get("sorular") or [])
    sayac = dict(veri.get("sayac") or {})
    yer = {str(s.get("id")): i for i, s in enumerate(sorular)}
    for sid, k in list(_SORU_SON_CEVAP.items()):
        i = yer.get(sid)
        if i is None:
            if k.get("satir"):
                sorular.append(k["satir"])
            continue
        s = sorular[i]
        if s.get("durum") == "bekliyor":
            sorular[i] = k["satir"] = _soru_cevapli_kopya(s, k["cevap"], k["z"])
            sayac["bekleyen"] = max(0, int(sayac.get("bekleyen") or 0) - 1)
            sayac["yanitlanan"] = int(sayac.get("yanitlanan") or 0) + 1
        elif not s.get("yerel"):
            _SORU_SON_CEVAP.pop(sid, None)
    return {**veri, "sayac": sayac, "sorular": sorular}


def idf_sorular(force: bool = False, tab: str = "tabUnansweredQuestion",
                sayfa: int = 1, limit: int = _SORU_SAYFA) -> dict:

    if tab not in SORU_SEKMELERI:
        raise ValueError(f"geçersiz sekme: {tab}")
    sayfa = max(1, int(sayfa))
    limit = max(1, min(_SORU_SAYFA, int(limit)))
    v = _soru_govde((_mcapi_oku([_soru_yolu(tab, sayfa, limit)]) or [{}])[0])
    return {"sorular": [_soru_satir(x) for x in (v.get("items") or []) if isinstance(x, dict)],
            "toplam": int(v.get("totalCount") or 0), "sayfa": sayfa, "limit": limit}


def idf_sorular_cek(force: bool = False) -> dict:

    simdi = time.time()
    if not (force or _SORU_CACHE.get("zorla")):
        if _SORU_CACHE["v"] and simdi - _SORU_CACHE["z"] < _SORU_TTL:
            return _SORU_CACHE["v"]
        if _SORU_CACHE["hata"] and simdi - _SORU_CACHE["hz"] < _SORU_HATA_TTL:
            return _soru_hata_yaniti(simdi)
    try:
        ilk = _mcapi_oku([f"/pim/product-question/count/{_vid()}",
                          _soru_yolu("tabUnansweredQuestion", 1),
                          _soru_yolu("tabAnsweredQuestion", 1)])
        if ilk and (ilk[0] or {}).get("s") == 401:
            raise RuntimeError("İdefix oturumu düşmüş (401 AUTH_NEED_RELOGIN)")
        if len(ilk) < 3:
            raise RuntimeError("İdefix sorular: eksik yanıt")
        bek_v, yan_v = _soru_govde(ilk[1]), _soru_govde(ilk[2])
        bek_ham = [x for x in (bek_v.get("items") or []) if isinstance(x, dict)]
        bek_toplam = int(bek_v.get("totalCount") or len(bek_ham))
        son_sayfa = min(_SORU_BEKLEYEN_SAYFA, -(-bek_toplam // _SORU_SAYFA))
        if son_sayfa > 1:
            for d in _mcapi_oku([_soru_yolu("tabUnansweredQuestion", s)
                                 for s in range(2, son_sayfa + 1)]):
                bek_ham += [x for x in (_soru_govde(d).get("items") or []) if isinstance(x, dict)]
        yan_ham = [x for x in (yan_v.get("items") or []) if isinstance(x, dict)]
        try:
            say = _soru_govde(ilk[0])
            sayac = {"bekleyen": int(say.get("unAnswered") or 0),
                     "yanitlanan": int(say.get("answered") or 0),
                     "toplam": int(say.get("all") or 0)}
        except Exception as _sh:
            _sessiz(_sh)
            yan_toplam = int(yan_v.get("totalCount") or len(yan_ham))
            sayac = {"bekleyen": bek_toplam, "yanitlanan": yan_toplam,
                     "toplam": bek_toplam + yan_toplam}
        gorulen, sorular = set(), []
        for x in bek_ham + yan_ham:
            if x.get("id") in gorulen:
                continue
            gorulen.add(x.get("id"))
            sorular.append(_soru_satir(x))
    except Exception as e:
        _SORU_CACHE.update(hz=simdi, hata=str(e)[:200], zorla=False)
        return _soru_hata_yaniti(simdi)
    veri = _soru_son_cevap_uygula({"status": "ok", "sayac": sayac, "sorular": sorular,
                                   "guncellendi": time.strftime("%d.%m %H:%M")})
    _SORU_CACHE.update(z=simdi, v=veri, hz=0.0, hata=None, zorla=False)
    return veri


def _soru_hata_yaniti(simdi: float) -> dict:
    hata = _SORU_CACHE.get("hata") or "İdefix soruları okunamadı"
    son = _SORU_CACHE.get("v")
    if son and simdi - _SORU_CACHE["z"] < _SORU_BAYAT_AZAMI:
        return {**son, "bayat": True, "hata": hata}
    return {"status": "err", "hata": hata, "sayac": {}, "sorular": []}


def soru_bekleyen_onbellek() -> int:

    son = _SORU_CACHE.get("v") or {}
    if not son or time.time() - _SORU_CACHE["z"] > _SORU_BAYAT_AZAMI:
        return 0
    return int((son.get("sayac") or {}).get("bekleyen") or 0)


def idf_soru_cevapla(soru_id: str, cevap_metin: str) -> dict:

    import re as _re
    sid = str(soru_id or "").strip()
    metin = str(cevap_metin or "").strip()
    if not _re.fullmatch(r"[A-Za-z0-9_-]{1,64}", sid):
        return {"status": "err", "hata": "geçersiz soru kimliği"}
    if not (SORU_CEVAP_ENAZ <= len(metin) <= SORU_CEVAP_ENCOK):
        return {"status": "err", "hata": f"İdefix cevabı {SORU_CEVAP_ENAZ}–{SORU_CEVAP_ENCOK} karakter "
                                         f"olmalı (şu an {len(metin)})"}
    try:
        d = _mcapi_sayfa_ws(f"/pim/product-question/write-answer/{sid}",
                            {"answerBody": metin}, "POST", None, "")
    except Exception as e:
        ileti = str(e)
        if "sekmesi yok" in ileti or "/json/list yok" in ileti:
            return {"status": "err", "hata": f"cevap gönderilemedi: {ileti[:160]}"}
        return {"status": "belirsiz", "hata": "cevabın gidip gitmediği bilinmiyor — İdefix panelinden "
                                              f"kontrol edin ({ileti[:120]})"}
    kod = d.get("s")
    if kod in (200, 201, 204):


        _SORU_SON_CEVAP[sid] = {"z": time.time(), "cevap": metin, "satir": None}
        if _SORU_CACHE.get("v"):
            _SORU_CACHE["v"] = _soru_son_cevap_uygula(_SORU_CACHE["v"])
        _SORU_CACHE["zorla"] = True
        return {"status": "ok", "mesaj": "Cevap gönderildi"}
    if kod == 401:
        return {"status": "err", "hata": "İdefix oturumu düşmüş — cevap gönderilmedi"}
    try:
        g = json.loads(d.get("b") or "{}")
        ayrinti = (g.get("message") or g.get("detail") or "") if isinstance(g, dict) else ""
    except Exception:
        ayrinti = ""
    return {"status": "err", "hata": f"İdefix cevabı reddetti (HTTP {kod})"
                                     + (f": {str(ayrinti)[:160]}" if ayrinti else "")}


def idf_soru_kapat(soru_id: str) -> dict:

    return {"status": "err", "hata": "İdefix panelinde soru kapatma yok"}


def idf_soru_sil(soru_id: str) -> dict:

    return {"status": "err", "hata": "İdefix panelinde soru silme yok"}
