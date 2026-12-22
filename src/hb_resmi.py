from __future__ import annotations

import datetime as _dt
import json
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIMLIK_YOL = ROOT / "data" / "api_hepsiburada_cred.json"
OMS = "https://oms-external.hepsiburada.com"
ZAMAN_PENCERESI_SAAT = 720
_KILIT = threading.Lock()
_ISTEMCI: dict = {"imza": None, "c": None, "m": ""}


def kimlik() -> dict:
    try:
        return json.loads(KIMLIK_YOL.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def etkin_mi() -> bool:
    k = kimlik()
    return bool(k.get("merchant_id") and k.get("secret_key") and k.get("user_agent"))


def _istemci():
    import httpx
    k = kimlik()
    imza = (k.get("merchant_id"), k.get("secret_key"), k.get("user_agent"))
    with _KILIT:
        if _ISTEMCI["imza"] != imza or _ISTEMCI["c"] is None:
            _ISTEMCI.update(imza=imza, m=k.get("merchant_id") or "", c=httpx.Client(
                auth=(k.get("merchant_id") or "", k.get("secret_key") or ""),
                headers={"User-Agent": k.get("user_agent") or "", "Accept": "application/json"},
                timeout=40))
        return _ISTEMCI["c"], _ISTEMCI["m"]


def _get(yol: str, params: dict | None = None):
    c, m = _istemci()
    r = c.get(OMS + yol.replace("{m}", m), params=params)
    r.raise_for_status()
    return r.json() if r.text else None


def acik_paketler(azami: int = 500) -> list[dict]:

    out: list[dict] = []
    while len(out) < azami:
        sayfa = _get("/packages/merchantid/{m}", {"offset": len(out), "limit": 50,
                                                  "timespan": ZAMAN_PENCERESI_SAAT}) or []
        if not isinstance(sayfa, list) or not sayfa:
            break
        out += sayfa
        if len(sayfa) < 50:
            break
    return out


def faturasiz_paket_nolari() -> set[str] | None:

    try:
        j = _get("/packages/merchantid/{m}/missing-invoice", {"offset": 0, "limit": 100})
    except Exception:
        return None
    kalemler = j.get("items") if isinstance(j, dict) else j
    return {str(x.get("packageNumber") or x.get("PackageNumber") or "")
            for x in (kalemler or []) if isinstance(x, dict)}


def _utc(yerel: str | None) -> str:

    if not yerel:
        return ""
    s = str(yerel)
    if s.endswith("Z"):
        return s
    try:
        t = _dt.datetime.fromisoformat(s[:19]) - _dt.timedelta(hours=3)
        return t.strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return s


def _tutar(o) -> float:
    try:
        return float((o or {}).get("amount") or 0)
    except (TypeError, ValueError, AttributeError):
        return 0.0


def _para(v: float) -> dict:
    return {"CurrencyCode": "949", "Value": int(v) if float(v).is_integer() else v}


def _adres_sade(detay, *ekler) -> str:

    d = " ".join(str(detay or "").split())
    ek = " ".join(str(e).strip() for e in ekler if str(e or "").strip())
    def _k(s):
        return s.replace("İ", "i").replace("I", "ı").lower()
    if ek and _k(d).endswith(" " + _k(ek)):
        return d[:len(d) - len(ek) - 1].rstrip()
    return d


def panel_paketi(p: dict, faturasiz: set[str] | None = None) -> dict:

    kalemler = p.get("items") or []
    teslim_ad = " ".join(str(p.get("recipientName") or "").split())


    fatura_ad = " ".join(str(p.get("companyName") or "").split())
    fatura_pk = str(p.get("billingPostalCode") or "").strip()
    teslimat = {"AddressDetail": _adres_sade(p.get("shippingAddressDetail"), p.get("shippingDistrict"),
                                             p.get("shippingTown"), p.get("shippingCity")),
                "District": p.get("shippingDistrict") or "", "County": p.get("shippingTown") or "",
                "City": p.get("shippingCity") or "", "Name": teslim_ad, "UserName": teslim_ad,
                "PhoneNumber": p.get("phoneNumber") or "", "CountryCode": p.get("shippingCountryCode") or ""}
    fatura = {"AddressDetail": _adres_sade(p.get("billingAddress"), p.get("billingDistrict"),
                                           p.get("billingTown"), p.get("billingCity")),
              "District": p.get("billingDistrict") or "", "County": p.get("billingTown") or "",
              "City": p.get("billingCity") or "", "Name": fatura_ad, "UserName": fatura_ad,
              "PostalCode": fatura_pk,
              "TaxNumber": p.get("taxNumber") or "", "TaxOffice": p.get("taxOffice") or "",
              "IdentityNo": p.get("identityNo") or ""}


    def _ayni(s):
        return " ".join(str(s or "").split()).replace("İ", "i").replace("I", "ı").lower()
    teslimat["PostalCode"] = fatura_pk if all(
        _ayni(teslimat[a]) == _ayni(fatura[a]) for a in ("AddressDetail", "District", "County", "City")) else ""
    siparisler: dict[str, dict] = {}
    for i in kalemler:
        no = str(i.get("orderNumber") or "")
        s = siparisler.setdefault(no, {
            "OrderNumber": no, "UserFullName": p.get("customerName") or p.get("recipientName") or "",
            "Lines": [], "IsCargoChangable": bool(p.get("isCargoChangable")),
            "IsCustomerCorporateIconShowable": bool(fatura["TaxNumber"])})
        s["Lines"].append({
            "Id": str(i.get("lineItemId") or "").replace("-", "")[:24],
            "Name": i.get("productName") or "", "Sku": i.get("hbSku") or "",
            "MerchantSKU": i.get("merchantSku") or "", "Quantity": i.get("quantity") or 1,
            "SecureLinkFormat": i.get("productImageUrlFormat") or "",
            "VariantProperties": [{"Name": v.get("name"), "Value": v.get("value")}
                                  for v in (i.get("properties") or []) if isinstance(v, dict)],
            "ShippingAddress": teslimat, "BillingAddress": fatura,
            "UserEmail": p.get("email") or "",
            "UnitPriceBeforeLateInterest": _para(_tutar(i.get("price"))),
            "IsMicroExport": bool(i.get("isMicroExport")), "Deci": i.get("deci"),

            "KomisyonOran": (round(_tutar(i.get("commission")) / _tutar(i.get("totalPrice")) * 100.0, 2)
                             if _tutar(i.get("commission")) > 0 and _tutar(i.get("totalPrice")) > 0 else None),
            "CommissionRate": i.get("commissionRate"), "LineItemId": i.get("lineItemId")})
    odenen = _tutar(p.get("totalPrice")) or sum(_tutar(i.get("totalPrice")) for i in kalemler)
    hb_ind = sum(_tutar(i.get("totalHBDiscount")) for i in kalemler)
    no = str(p.get("packageNumber") or "")
    return {
        "Id": str(p.get("id") or "").replace("-", "")[:24], "Code": str(p.get("barcode") or ""),
        "Status": {"Open": "Created"}.get(str(p.get("status") or ""), p.get("status") or "Created"),
        "DeliveryNumber": no, "EstimatedShippingDate": _utc(p.get("dueDate")),
        "EstimatedArrivalDate": p.get("estimatedArrivalDate") or "",
        "OrderCreatedDateTime": _utc(p.get("orderDate")), "ShippedDate": None,
        "CargoCompany": {"Name": p.get("cargoCompany") or "", "ShortName": p.get("cargoCompany") or "",
                         "LogoUrl": ""},
        "Orders": list(siparisler.values()),
        "TotalPriceBeforeLateInterest": _para(odenen),
        "TotalListingPriceAmount": _para(odenen + hb_ind)["Value"],
        "TotalHBDiscountPriceWithTax": _para(hb_ind)["Value"],
        "TotalMerchantDiscountAmount": sum(_tutar(i.get("totalMerchantDiscount")) for i in kalemler),

        "TotalCommissionAmount": round(sum(_tutar(i.get("commission")) for i in kalemler) * 1.2, 2),

        "TotalDeci": p.get("totalDeci"), "Deci": p.get("totalDeci"),
        "TrackingNumber": "", "TrackingUrl": "",
        "HasInvoice": (no not in faturasiz) if faturasiz is not None else None,
        "Kaynak": "resmi-api"}


def fatura_link_gonder(siparis_no: str, link: str, paket_kod: str | None = None) -> dict:


    hedef = None
    sn, pk = str(siparis_no or "").strip(), str(paket_kod or "").strip()
    if sn and sn == pk:


        sn = ""
    for p in acik_paketler():
        kod_ok = bool(pk) and str(p.get("barcode") or "") == pk
        sip_ok = bool(sn) and any(
            str(i.get("orderNumber") or "") == sn for i in p.get("items") or [])
        if pk and sn:
            if kod_ok and not sip_ok:
                return {"status": "err", "uyusmazlik": True,
                        "hata": "paket kodu bu siparişe ait değil — fatura GÖNDERİLMEDİ "
                                "(sayfayı yenileyip tekrar deneyin)"}
            if kod_ok and sip_ok:
                hedef = p
                break
            continue
        if kod_ok or sip_ok:
            hedef = p
            break
    if not hedef:
        return {"status": "yok"}
    no = str(hedef.get("packageNumber") or "")
    c, m = _istemci()
    r = c.put(f"{OMS}/packages/merchantid/{m}/packagenumber/{no}/invoice", json={"invoiceLink": link})
    if r.status_code in (200, 201, 202, 204):
        return {"status": "ok", "paketNo": no, "paketId": str(hedef.get("barcode") or ""),
                "yanit": (r.text[:200] or "gönderildi ✓ (resmi API)")}
    return {"status": "err", "paketNo": no, "hata": f"HTTP {r.status_code}: {r.text[:180]}"}


def kargoya_hazir() -> dict:

    paketler = acik_paketler()
    faturasiz = faturasiz_paket_nolari() if paketler else set()
    return {"Data": [panel_paketi(p, faturasiz) for p in paketler],
            "TotalCount": len(paketler), "Kaynak": "resmi-api", "Zaman": time.time()}
