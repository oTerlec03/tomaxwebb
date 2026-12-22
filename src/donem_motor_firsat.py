import json
from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_FLOOR, ROUND_CEILING
from pathlib import Path


_HISTORICAL = {}
_WATCH = ()
_MINIMUM = Decimal(100)
_CART_CUT = Decimal(100)
_BUNDLE_QTY = 4
_CENT = Decimal("0.01")


def _n(value):
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return dec if dec.is_finite() else None


def _money(value):
    return f"{value.quantize(_CENT, rounding=ROUND_FLOOR):,.2f}".translate(str.maketrans(",.", ".,")) + " TL"


def _read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _item(key, code, title, action, detail, reason, price=None):
    return dict(id="f-"+key, pz="TY", code=code, title=title, action=action, detail=detail,
                price=float(price) if price is not None else None, profit=None, canApply=False,
                reason=reason, status="Kontrol")


def _freight_history(root):
    from src.cost_engine import MASTER_PATH, MASTER_EK_PATH
    from src.muhasebe_master import desi_kimlik_cozucu
    from src.desi_gozlem import siparis_gozlemi

    identity = desi_kimlik_cozucu(MASTER_PATH, MASTER_EK_PATH, root / "config" / "trendyol_barkod_esleme.json")
    observed = defaultdict(dict)


    for barcode, entry in _read(root / "data" / "urun_desi.json").items():
        for event in entry.get("desiler") or []:
            result = siparis_gozlemi(event)
            if result:
                channel, desi = result
                code = identity(channel, barcode)
                if code:
                    key = (channel, str(event["no"]))
                    observed[code][key] = max(_n(desi), observed[code].get(key, Decimal(0)))
    by_qty = defaultdict(list)
    for order in _read(root / "data" / "_kokpit_siparisler.json").get("siparisler") or []:
        if (order.get("pz") or "TY") != "TY" or order.get("durum") != "Delivered":
            continue
        lines = order.get("satirlar") or []
        if len(lines) != 1:
            continue
        line = lines[0]
        code = identity("ty", line.get("barkod"))
        units = _n(line.get("adet"))
        if not code or not units or units <= 0 or units != int(units):
            continue
        seen = observed[code].get(("ty", str(order.get("no"))))
        desi = _n(order.get("desi"))
        if desi and desi > 0:
            by_qty[(code, int(units))].append(max(seen or Decimal(0), desi))
    return observed, by_qty, identity


def _cart(row, observations, by_qty, minimum, pct):
    code = row["code"]
    traffic = row.get("traffic") or []
    desc = [f"{traffic[2]} sepete ekleme, {traffic[3]} sipariş."] if len(traffic) >= 4 else []
    real = by_qty.get((code, 1))
    if real:
        desc.append(f"Tek paketli TY gönderilerinde en yüksek {max(real):g} desi.")
    elif observations.get(code):
        desc.append("Sipariş gözlemi var. Tek paketli TY gönderisi eşleştirilemedi.")
    else:
        desc.append("Pazaryerlerinin kayıtlı siparişlerinde doğrulanmış desi yok.")
    regular = row.get("regular") or []
    exposure, freight = _n(row.get("exposure")), _n(row.get("freight"))
    if len(regular) == 1 and exposure is not None and freight and _n(regular[0].get("price")):


        floor = max(minimum, _n(regular[0]["price"])*pct/100)
        ceiling = exposure + freight - _CART_CUT - floor
        if ceiling > 0:
            desc.append(f"Ek {_money(_CART_CUT)} indirimde azami kargo {_money(ceiling)}.")
        else:
            desc.append("Ek indirimde kargo öncesi bile kâr eşiği sağlanmıyor.")
    return _item(f"cart-{code}-{row['content']}", code, row["title"], "Sepette kalan ürünü incele", " ".join(desc),
                 "Önce tek paket kargosu, satılabilir stok ve indirimlerin birlikte kullanım koşulları doğrulanmalı.")


def _bundle(row, by_qty, minimum, pct, tariff):
    code = row["code"]
    single = by_qty.get((code, 1))
    rate, cost, price = (_n(row.get(key)) for key in ("rate", "cost", "official"))
    if not (single and cost and rate and price and cost > 0 and price > 0 and 0 < rate < 78):
        return None
    q = _BUNDLE_QTY
    real = by_qty.get((code, q))
    desi = (max(real) if real else q * max(single)).to_integral_value(rounding=ROUND_CEILING)
    shipping = _n(tariff(int(desi)))
    if not shipping or shipping <= 0:
        return None
    share = (78 - rate)/100
    fraction = Decimal(pct) / 100
    if share <= fraction:
        return None
    unit = max((cost + minimum + shipping/q)/share,
               (cost + shipping/q)/(share-fraction)).to_integral_value(rounding=ROUND_CEILING)
    if unit >= price:
        return None
    total = unit*q
    floor = max(minimum, pct*unit/100)
    left = total*share - cost*q - shipping
    source = ("Aynı adette gönderi bulundu." if real else
              f"{q} adetlik gerçek gönderi yok. Tekli gönderide en yüksek {max(single).normalize():f} desi üzerinden simülasyon.")
    detail = (f"{q} × {_money(unit)} = {_money(total)}. {source} {desi:g} desi için {_money(shipping)} kargo. "
              f"Ek paketleme öncesi adet başına {_money(left/q)} kalır. Toplam ek gider payı {_money(left-q*floor)}.")
    return _item(f"bundle-{code}-{row['content']}", code, row["title"], f"{q} adetlik sepeti değerlendir", detail,
                 "Birlikte gönderim, paketleme maliyeti ve diğer indirimler doğrulanmadan teklif gönderilmez.", total)


def _stock(product, fx):
    key = str(product.get("eskiKod") or "").upper().strip()
    stock = fx.get(key.removeprefix("CLH").lstrip("-"))
    pack = _n(product.get("paket"))
    if stock is None or not pack or pack < 1 or pack != int(pack):
        return None
    return int(max(stock, Decimal(0)) // pack)


def _catalog(products, fx_rows, identity, checked):
    by_content, master, families = defaultdict(list), {}, defaultdict(list)
    fx = {}
    for entry in fx_rows:
        key = str(entry.get("kod") or "").upper().strip()
        if key:
            fx[key] = _n(entry.get("stok")) if key not in fx else None
    for p in products:
        if p.get("kod") and p.get("eskiKod"):
            master[p["kod"]] = p
    for p in products:
        ty = p.get("ty") or {}
        if not ty.get("contentId"):
            continue


        fresh = checked.get((str(ty["contentId"]), p.get("barkod")))
        if fresh is not None:
            p = dict(p, ty=dict(ty, stok=fresh))
        code = identity("ty", p.get("barkod"))
        ref = master.get(code) if code and (not p.get("kod") or p["kod"] == code) else None
        by_content[str(ty["contentId"])].append((p, ref))
        if ref:
            families[ref["eskiKod"]].append((p, ref))
    return by_content, master, families, fx

def _watch_stock(watched, master, families, fx):
    emitted = set()
    for code in sorted(watched):
        ref = master.get(code)
        if not ref or ref["eskiKod"] in emitted:
            continue
        family = families.get(ref["eskiKod"], [])
        if not family:
            continue
        emitted.add(ref["eskiKod"])
        parts, over = [], False
        for p, linked in family:
            count = _stock(linked, fx)
            stock = _n(p["ty"].get("stok"))
            if count is None or stock is None:
                over = True
            elif stock > count:
                over = True
            parts.append(f"{linked['kod']} ({p['barkod']}, {linked['paket']} adet) TY "
                         f"{stock if stock is not None else '?'} / FX en çok {count if count is not None else '?'} paket")
        if over or len(family) > 1:
            reason = "Fizikî stok ve pazaryeri rezervasyonları tekrar okunmalı."
            if len(family) > 1:
                reason = "Aynı FX stoğu birden fazla ilanda. Paket kapasiteleri toplanamaz."
            yield _item("stock-"+code, code, ref["ad"], "Stok ve paket eşleşmesini kontrol et",
                        " · ".join(parts), reason)


def _visibility(v, by_content, master, fx, minimum, pct, commissions):
    content = str(v.get("content") or "")
    pairs = by_content.get(content, [])
    traffic = v["traffic"]
    desc = f"Kartta {traffic[0]}, satıcıda {traffic[1]} görüntülenme. "
    title = str(v.get("title") or "Trendyol "+content)
    if len(pairs) != 1 or not pairs[0][1]:
        code, barcode = _HISTORICAL.get(content, ("", ""))
        ref = master.get(code)
        if not pairs and ref and str(ref.get("barkod")) == barcode:
            capacity = _stock(ref, fx)
            desc += f"Önceki kayıtta kart {content} ve barkod {barcode}. "
            if capacity is not None:
                desc += f"FX kapasitesi {capacity} paket."
            reason = ("Stok yok. Yeniden ilan açma." if capacity == 0 else
                      "Güncel kart ve stok kontrol edilmeli. Eski kayıt tek başına yeterli değil.")
        else:
            code = content
            reason = "Tekil MASTER ve Trendyol bağlantısı doğrulanamadı."
        return _item("vis-"+content, code, title, "Kartın eşleşmesini kontrol et", desc, reason), False
    p, ref = pairs[0]
    ty = p["ty"]
    code = ref["kod"]
    stock = _stock(ref, fx)
    listed = _n(ty.get("stok"))
    leader = _n(ty.get("buyboxFiyat"))
    rate_values = [_n(ty.get("komisyon")), _n(commissions.get(p["barkod"])), _n(commissions.get(ref["barkod"]))]
    rate_values += [_n(x.get("komisyon")) for x in ty.get("kampanyalar") or [] if x.get("aktif")]
    rate = max((r for r in rate_values if r and r > 0), default=None)
    cost = _n(ref.get("maliyet"))
    desc += f"Paket {ref['paket']} adet. "
    below = False
    if stock is None or listed is None:
        reason = "Paketli stok doğrulanamadı."
    elif stock <= 0 or listed <= 0:
        reason = f"TY {listed} paket, FX en fazla {stock} paket. Ek indirim önerilmedi."
    elif not (leader and leader > 0 and cost and cost > 0 and rate and rate < 78):
        reason = "Güncel lider fiyat, maliyet veya komisyon eksik."
    else:
        gross = leader*(78-rate)/100 - cost
        below = gross < max(minimum, leader*pct/100)
        desc += (f"Satıcı sırası {ty.get('buyboxSira') or '—'}. Lider {_money(leader)}. "
                 f"Bu fiyatta kargo ve ek indirim öncesi {_money(gross)} kalır.")
        reason = ("Lider fiyat kâr eşiğinin altında." if below else
                  "Kargo, kampanya ve rakip paket adedi ayrıca doğrulanmalı.")
    single = master.get(code+"T")
    if ref.get("paket", 1)>1 and single and single.get("eskiKod")==ref.get("eskiKod") and single.get("paket")==1:
        desc += f" Tekli MASTER kartı {single['kod']} ({single['barkod']})."
        reason += " Rakipteki adet teyit edilmeden tekli ve çoklu fiyatı eşitleme."
    return _item("vis-"+content, code, title, "Satıcı görünürlüğünü incele", desc, reason), below


def scan(k, report):

    from src import kargo_fiyat
    root = Path(k.ROOT)
    data = root / "data"
    observed, by_qty, identity = _freight_history(root)
    catalog = _read(data / "_kokpit_snapshot.json")
    sql = _read(data / "sql_snapshot.json")
    rows = (report or {}).get("rows") or []
    checked = {(str(r["content"]), r["b"]): r["stock"] for r in rows
               if r.get("official") and r.get("b") and r.get("content") and r.get("stock") is not None}
    by_content, master, families, fx = _catalog(catalog["products"], sql["urunler"], identity, checked)
    commissions = _read(data / "_ty_kom_cache.json") if (data / "_ty_kom_cache.json").exists() else {}
    limits = (report or {}).get("limits") or {}
    minimum = max(_MINIMUM, _n(limits.get("min_kar_tl")) or _MINIMUM)
    pct = max(Decimal(0), _n(limits.get("min_kar_yuzde")) or Decimal(0))
    watched = set(_WATCH)
    extras, offers, inspected = [], [], []
    for row in rows:
        code = row.get("code")
        if not code or not row.get("content"):
            continue
        watched.add(code)
        signals = row.get("traffic") or []
        if row.get("extra"):
            extras.append(_cart(row, observed, by_qty, minimum, pct))
        elif (len(signals)>=3 and (_n(signals[2]) or 0) >= 2 and
              row.get("pack") == 1 and row.get("qty", 0) >= 2 and row.get("outside") and
              row.get("seen")==row.get("official") and
              not row.get("plus") and not row.get("seller") and not row.get("flags") and
              (row.get("stock") or 0) >= _BUNDLE_QTY and (row.get("fxPacks") or 0) >= _BUNDLE_QTY):
            firma = kargo_fiyat.ayar_yukle()["firma"]
            bundle = _bundle(row, by_qty, minimum, pct, lambda d: kargo_fiyat.firma_fiyati(firma, d))
            if bundle:
                offers.append(bundle)
    weak = ((report or {}).get("traffic") or {}).get("visibility")
    excluded = 0
    seen = set()
    for v in weak or []:
        cid = str(v.get("content") or "")
        signals = v.get("traffic") or []
        if not cid.isdigit() or cid in seen or len(signals) < 2:
            continue
        total, seller = map(_n, signals[:2])
        if total is None or seller is None or total < 100 or seller < 0 or seller * 10 > total:
            continue
        seen.add(cid)
        item, below = _visibility(v, by_content, master, fx, minimum, pct, commissions)
        inspected.append(item)
        excluded += int(below)
    stocks = list(_watch_stock(watched, master, families, fx))
    traffic_info = (f"Görünürlüğü düşük {len(inspected)} kart, lider fiyatta eşik altında {excluded}."
                    if weak is not None else "Güncel görünürlük raporu yok. Yalnız stok ve sepet kontrolleri gösteriliyor.")
    detail = (f"{traffic_info} Sepette {len(extras)}, çoklu alım hesaplaması {len(offers)}, "
              f"stok kontrolü {len(stocks)}. Katalog {catalog.get('updatedAt','—')} · FX {sql.get('zaman','—')}.")
    return stocks + extras + offers + inspected, detail
