from decimal import Decimal, ROUND_FLOOR

def money(value):
    return int((Decimal(str(value))*100).to_integral_value(rounding=ROUND_FLOOR))/100

def profit(row, price, percent=0, amount=0):
    if not price or any(row.get(field) is None for field in ("rate", "cost", "freight")):
        return None
    net = Decimal(str(price))*(Decimal(78)-Decimal(str(row["rate"]))-Decimal(str(percent)))/100
    net -= sum(Decimal(str(x)) for x in (row["cost"],row["freight"],amount))
    return money(net)

def qualified(row, price, value, limits):
    if row["flags"] or value is None or value <= 0:
        return False
    return value >= max(limits["min_kar_tl"],price*limits["min_kar_yuzde"]/100)

def panel_floor(row,limits):
    base=row.get("official")
    if not base or not row.get("seen") or not row.get("rate"):return
    seen=row["seen"]
    implied=base*(100-row["seller"])/100
    for campaign in row["regular"]:
        if campaign.get("price"):
            implied=min(implied,campaign["price"]*(1-(row["seller"]+(campaign.get("indirimYuzde") or 0))/100)-(campaign.get("indirimTl") or 0))
    hidden=seen+0.02<implied
    offer=row.get("plusPrice")
    if not hidden and not offer:return
    if offer:
        actual=profit(dict(row,rate=row.get("plusCommission") or row["rate"]),offer)
    else:
        actual=profit(row,seen,row["plus"])
    if hidden:
        msg="Ek fiyat indirimi var. Tarife ve kampanyanın tarihlerini kontrol et."
        if msg not in row["flags"]:row["flags"].append(msg)
        row["eligible"]=[]
        row["trial"]=None
        for x in row["options"]:
            if not x["reason"]:x["reason"]="Fiyat çakışması"
    if actual is not None and row["exposure"] is not None:
        row["exposure"]=min(row["exposure"],actual)
        row["risk"]=row["exposure"]<limits["min_kar_tl"]
        row["priceFloor"]=actual

def summarize(row, limits):
    row["flags"] = list(row["flags"])
    row["fxPacks"] = int(row["fx"]//row["pack"]) if row.get("pack") and row.get("fx") is not None else None
    if not row.get("stock") or not row.get("fxPacks"):
        row["flags"].append("İki kaynakta da satılabilir paket doğrulanamadı")
    if not row.get("official") or not row.get("seen"):
        row["flags"].append("Resmî müşteri fiyatı eksik")
    if not row.get("cost") or not row.get("commission"):
        row["flags"].append("Maliyet veya komisyon eksik")
    if not row.get("desi"):
        row["flags"].append("Siparişten desi doğrulanamadı. Kâr, varsayılan kargo bedeliyle tahmin edildi.")
    rates = [v for v in (row.get("commission"),row.get("cacheRate")) if v]
    rates.extend(x["komisyon"] for x in row.get("offers",[]) if x.get("aktif") and x.get("komisyon"))
    row["rate"] = max(rates, default=None)
    if not row.get("pack") or not row.get("fxCode") or not row.get("freight") or not row.get("content"):
        row["flags"].append("Paket, FX, kargo veya mağaza kartı eksik")
    approved = [c for c in row["active"] if c["status"]=="APPROVED" and not c["paused"] and not c["future"]]
    domestic = [c for c in approved if c["domestic"] and not c["export"]]
    regular = [c for c in domestic if not c["plus"]]
    plus = sum(c["plus"] or 0 for c in domestic)
    row.update(plus=plus, regular=regular, external=[c for c in approved if c["export"] or not c["domestic"]])
    if any(c["status"]=="PENDING" or c["future"] for c in row["active"]):
        row["flags"].append("Bekleyen veya ileri tarihli katılım var. Ek indirim kilitli.")
    if any(x["status"]=="approved" for x in row.get("flash",[])):
        row["flags"].append("Onaylı flaş fiyatı kontrol edilmeli")
    seller = 0
    for promo in row["promos"]:
        data = promo["data"]
        if len(data)!=1 or data[0].get("awardType")!="PERCENTAGE" or not data[0].get("awardValue"):
            row["flags"].append("Ek indirimin koşulları kontrol edilmeli")
        else:
            seller += data[0]["awardValue"]
    row["seller"] = seller
    row["coverage"] = "Dönem" if regular else "NETTO" if row["promos"] else "Yalnız Plus" if plus else "Kapsam dışı"
    base = row.get("official")
    row["normalProfit"] = profit(row, base)
    row["exposure"] = profit(row,base,plus+seller)
    if regular:
        values = []
        for c in regular:
            if not c.get("price") or not (c.get("indirimTl") or c.get("indirimYuzde")):
                row["flags"].append("Kayıtlı teklifin fiyat veya indirim bilgisi eksik")
                continue
            values.append(profit(row,c["price"],plus+seller+(c["indirimYuzde"] or 0),c["indirimTl"] or 0))
        row["exposure"]=min((v for v in values if v is not None),default=None)
    row["outside"]=not (regular or row["promos"])
    row["priceReject"]=any(x.get("cap") and not x.get("old") for x in row["refused"])
    row["oldReject"]=any(x.get("cap") and x.get("old") for x in row["refused"])
    row["options"]=[]
    for x in row["available"]:
        if x["future"] or not x["domestic"] or "Plus" in x["title"]:
            continue
        price=x["campaignMaxPrice"]
        if not price or not (x["indirimTl"] or x["indirimYuzde"]):
            continue
        result=profit(row,price,plus+seller+(x["indirimYuzde"] or 0),x["indirimTl"] or 0)
        reason = ""
        if not row["outside"]:
            reason="Zaten indirimde"
        elif not x.get("saleable") or any(x.get(k) for k in ("locked","restricted","archived","blacklisted","alreadyAdded","alreadyAddedOtherCampaign","addedToFlash")):
            reason="Panel kısıtı"
        elif not x.get("lid") or x.get("sellingPrice") != base or not x.get("quantity") or price>base:
            reason="Fiyat veya stok kontrolü"
        elif any(x["cid"]==r["cid"] for r in row["refused"]):
            reason="Önceki reddi kontrol et"
        elif row["flags"] or result is None:
            reason="Veri kontrolü"
        elif not qualified(row,price,result,limits):
            reason="Eşik altı"
        row["options"].append(dict(id=x["cid"],title=x["title"],price=price,
                     min=x["minSepet"],amount=x["indirimTl"],profit=result,reason=reason,deadline=x["deadline"]))
    row["options"].sort(key=lambda x:(bool(x["reason"]),-(x["profit"] if x["profit"] is not None else -1e6)))
    row["eligible"]=[x for x in row["options"] if not x["reason"]]
    row["trial"] = None
    if row["outside"] and not row["eligible"] and base and not row.get("multi") and row.get("seen")==base:
        for pct in range(15,4,-1):
            value=profit(row,base,plus+pct)
            if qualified(row,base,value,limits):
                row["trial"]=dict(pct=pct,profit=value,price=round(base*(100-pct)/100,2))
                break
    row["risk"]=row["exposure"] is not None and row["exposure"]<limits["min_kar_tl"]
    panel_floor(row,limits)
    return row

def analyze(data):
    included=[]
    for row in data["rows"]:
        if row.get("stock") is not None and row["stock"]<=0:
            continue
        if row.get("fx") is not None and row.get("pack") and row["fx"]<row["pack"]:
            continue
        if data.get("gaps"):
            row["flags"].append("Teklif taraması eksik. Yenileyip kontrol et.")
        included.append(summarize(row,data["limits"]))
    data["rows"]=included
    return data

import json
import time
from pathlib import Path
from datetime import datetime, timedelta

def traffic_read(k):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
     b=k.cdp_baglan(pw,zaman_asimi=12000)
     context=next(ctx for ctx in b.contexts if any("partner.trendyol.com" in p.url and "login" not in p.url for p in ctx.pages))
     page=context.new_page()
     try:
      page.goto("https://partner.trendyol.com/business-advisor/sales-enhancer/visit-fav",wait_until='domcontentloaded',timeout=30000)
      page.wait_for_function("document.body.innerText.includes('Model Kodu:')",timeout=25000)
      result=[]
      pager=page.locator("bl-pagination").first
      count=int(pager.get_attribute("total-items"))
      step=int(pager.get_attribute("items-per-page"))
      date=page.locator(".advisor-date-picker bl-input").first.get_attribute("value")
      for index in range(1,(count+step-1)//step+1):
       page.wait_for_function("""n => Number(document.querySelector('bl-pagination')?.getAttribute('current-page'))===n && document.querySelector('sc-product-info')""",arg=index,timeout=20000)
       items=page.evaluate(r"""()=>Array.from(document.querySelectorAll("bl-table-row:has(sc-product-info)"),tr=>{
          const info=tr.querySelector("sc-product-info");
          const values=Array.from(tr.querySelectorAll('bl-table-cell')).slice(1).map(cell=>cell.innerText.trim());
          return {url:info.getAttribute("href"),name:info.getAttribute("product-title"),values};
       })""")
       result.extend(items)
       if len(result)>=count:break
       first=items[0]['url']
       pager.locator("bl-button.next").click(timeout=8000)
       page.wait_for_function("""url=>document.querySelector('sc-product-info')?.getAttribute('href')!==url && document.querySelector('sc-product-info')""",arg=first,timeout=26000)
       page.wait_for_timeout(350)
      return {"items":result,"count":count,"period":date}
     finally:page.close()


def collect(k,EXTRAS=(),only=None,select=None):
    from src import sql_master
    now = datetime.now()
    start = now - timedelta(days=30)
    stamp = now.timestamp() * 1000
    gaps = []
    rows = {}
    listings = {}
    campaigns = {}
    registered = []
    access = []
    discounts = []

    def read(path):
        return (Path(k.ROOT, "data") / path).read_text(encoding="utf-8-sig")

    def date_str(ts):
        return datetime.fromtimestamp(ts / 1000).strftime("%d.%m.%Y %H:%M") if ts else None

    def subset(obj, keys):
        return {key: obj.get(key) for key in keys.split()}

    def orders():
        source = json.loads(read("_kokpit_siparisler.json"))
        seen = set()
        for order in source["siparisler"]:
            if order.get("pz", "TY") != "TY" or not start.timestamp()*1000 <= order["tarih"] <= stamp:
                continue
            if order["durum"] not in ("Delivered", "Shipped", "Created", "Picking", "Invoiced", "Awaiting"):
                continue
            uid = (order["no"], order.get("paketId"))
            if uid in seen:
                continue
            seen.add(uid)
            for item in order["satirlar"]:
                if (item.get("tutar") or 0) <= 0 or not item.get("barkod"):
                    continue
                b = str(item["barkod"]).strip().upper()
                row = rows.setdefault(b, dict(b=b, title=item["urun"].split(", one size")[0],
                    qty=0, gross=0, dates=[], active=[], promos=[], refused=[], available=[], flags=[]))
                row["qty"] += item["adet"]
                row["gross"] = round(row["gross"] + item["tutar"], 2)
                row["dates"].append(date_str(order["tarih"]))
        return source["updatedAt"], len(seen)

    def inventory():
        source = json.loads(read("_kokpit_snapshot.json"))
        catalog = {str(p["barkod"]).strip().upper():p for p in source["products"] if p.get("ty")}
        for content in EXTRAS:
            matches = [(b, p) for b,p in catalog.items() if p["ty"].get("contentId")==content]
            if len(matches)==1:
                b,p=matches[0]
                rows.setdefault(b,dict(b=b,title=p["ty"]["urunAd"],qty=0,gross=0,dates=[],
                                  active=[],promos=[],refused=[],available=[],flags=[],extra=True))
        costs = k._donem_kar_havuzlari()
        for b, row in rows.items():
            row.update(stock=None, fx=None, pack=None, code=b, flash=[],content=None,commission=None,price=None,seen=None,official=None)
            if not catalog.get(b,{}).get("masterVar") and not costs["kod_bk"].get(b):
                row["flags"].append("MASTER kaydı bulunamadı")
            p = catalog.get(b)
            if not p:
                row["flags"].append("Trendyol ürün kaydı bulunamadı")
                continue
            ty = p["ty"]
            key = costs["kod_bk"].get(b) or b
            master = costs["eng"].barcode_map.get(key, {})
            cost, meta = costs["eng"].base_cost(key, 1)
            fx = sql_master.urun_bul(master.get("eski_kod"), master.get("kod"), b)
            terms = k._donem_kar_satiri({}, costs, b, ty.get("fiyat"), cost)
            row.update(code=master.get("kod") or p.get("kod") or b, pack=meta.get("pack_qty"),
                       cost=float(cost) if cost is not None else None,
                       fx=(fx or {}).get("stok"), fxCode=(fx or {}).get("kod"), freight=terms["kargo"],
                       desi=terms["desi"], commission=ty.get("komisyon"), cacheRate=terms["kom"],
                       price=ty.get("listeFiyat"), discounted=ty.get("kampanyaliFiyat"),
                       panel=ty.get("fiyat"), stock=ty.get("stok"), content=ty.get("contentId"),
                       rank=ty.get("buyboxSira"), buybox=ty.get("buyboxFiyat"), offers=ty.get("kampanyalar") or [],
                       oldCode=master.get("eski_kod"), plusPrice=ty.get("musteriPlus"),plusCommission=ty.get("komPlus"),flash=[])
            official, error = k.ty_resmi_urun_al(b)
            variants = [v for v in (official or {}).get("variants", []) if str(v.get("barcode")) == b]
            if len(variants) != 1 or str(official.get("contentId")) != str(row["content"]):
                row["flags"].append("Resmî fiyat ve stok eşleşmesi eksik")
                continue
            variant = variants[0]
            prices = variant.get("price") or {}
            row.update(multi=len(official.get("variants",[]))!=1,seen=prices.get("priceSeenByCustomer"), official=prices.get("salePrice"),
                       stock=(variant.get("stock") or {}).get("quantity"), model=official.get("productMainId"))
            if meta.get("pack_qty") != (catalog.get(key,{}) if not p.get("masterVar") and key in catalog else p).get("paket") or not master:
                row["flags"].append("MASTER ve paket çarpanı birlikte doğrulanamadı")
            if row.get("desi"):
                verified=costs["kf"].firma_fiyati(costs["kf"].ayar_yukle()["firma"],row["desi"])
                if not verified or abs(float(verified)-row["freight"])>0.009:
                    row["flags"].append("Güncel kargo tarifesi doğrulanamadı")
            if row["official"] != row["price"]:
                row["flags"].append("Katalog ve canlı liste fiyatı farklı")
        return source.get("updatedAt")

    def pages(fetch, path, **params):
        seen = set()
        total = 0
        for page in range(60):
            for attempt in range(3):
                try:
                    result = fetch(path, dict(params, size=200, page=page))
                    break
                except RuntimeError:
                    if attempt==2:
                        raise
                    time.sleep(1 + 2*attempt)
            data = result["content"]
            if not isinstance(data, list):
                raise ValueError("Boş liste")
            if data:
                marker = (str(data[0].get("id") or data[0].get("productCode")), str(data[0].get("barcode")))
                if marker != ("None", "None") and marker in seen:
                    raise ValueError("Tekrarlanan sayfa")
                seen.add(marker)
            total += len(data)
            yield from data
            if page+1 >= int(result.get("totalPages") or 1):
                if result.get("totalElements") is not None and total != result["totalElements"]:
                    raise ValueError("Satır sayısı tutmuyor")
                return
            if not data:
                raise ValueError("Eksik sayfa")
        raise ValueError("Sayfa sınırı")

    def add_approved(fetch, c, status):
        cid = c["id"]
        n = 0
        for x in pages(fetch, "/campaign-products", campaignId=cid, statuses=status):
            n += 1
            b = str(x.get("barcode") or "").strip().upper()
            if b not in rows:
                continue
            listings[str(x["listingId"])] = b
            if status == "REJECTED":
                rows[b]["refused"].append(dict(cid=cid, title=c["baslik"], when=None,
                         reason=x.get("rejectReason") or "Panel reddi", source="panel", price=x.get("price")))
                continue
            stores = x.get("targetStorefrontIds") or c.get("stores") or []
            rows[b]["active"].append(dict(lid=str(x["listingId"]),cid=cid, title=c["baslik"], status=x.get("supplierCampaignProductStatus"),
                  domestic=1 in stores, stores=stores, export=c["export"],
                  paused=x.get("paused"), price=x.get("price"), sale=x.get("salePrice"), end=date_str(c["bitis"]),
                  future=bool(c["bas"] and c["bas"]>stamp), plus=k._netto_plus_yuzde(c["baslik"]),
                  **k._donem_baslik_parse(c["baslik"])))
        return n

    def add_options(fetch,c):
        cid = c["id"]
        n = 0
        for product in pages(fetch,"/campaign-products/available",campaignId=cid,approved="true",sortBy="BEST_SELLER"):
            for v in (product.get("listings") or []):
                b = str(v.get("barcode") or "").strip().upper()
                if b not in rows:
                    continue
                n += 1
                listings[str(v["id"])] = b
                row = subset(v,"campaignMaxPrice sellingPrice quantity saleable locked archived blacklisted restricted alreadyAdded alreadyAddedOtherCampaign addedToFlash campaignProductStatus addedCampaignId")
                stores=v.get("targetStorefrontIds") or c.get("stores") or []
                row.update(lid=str(v.get("id") or ""),cid=cid,title=c["baslik"],deadline=date_str(c.get("sonKatilim")),
                           begin=date_str(c.get("bas")),end=date_str(c.get("bitis")),
                           domestic=1 in stores and not c.get("export"),stores=stores,
                           future=c.get("bas",0)>stamp, **k._donem_baslik_parse(c["baslik"]))
                rows[b]["available"].append(row)
        return n

    def panel():
        for attempt in range(3):
            try:
                fetch, close = k._donem_fetch_fn()
                break
            except RuntimeError:
                if attempt==2:
                    raise
                time.sleep(21)
        try:
            raw = k._netto_kayitli_ham(fetch)
            meta = {str(v["id"]):v for v in raw}
            active = k._netto_bitmemis_kayitlar(raw)
            for c in active:
                description=meta.get(str(c["id"]), {})
                c.update(stores=description.get("targetStorefrontIds"),export=description.get("microExport"))
                counts = {}
                for status in ("APPROVED","PENDING","REJECTED"):
                    counts[status]=add_approved(fetch,c,status)
                registered.append(dict(id=c["id"],title=c["baslik"],**counts))
            available=fetch("/campaigns/available/grouped",dict(page=0,size=50,orderByField="SUGGESTED_SORTING",listingType="ALL",visibilityType="ALL"))
            for group in available["content"]:
                for x in group["campaigns"]:
                    meta[str(x["id"])]=x
            for group in k.donem_kampanyalar(force=True)["gruplar"]:
                for c in group["kampanyalar"]:
                    if only is not None and str(c["id"]) not in only:
                        continue
                    if (c.get("sonKatilim") or c["bitis"])<=stamp or c["bitis"]<=stamp:
                        continue
                    if c["bas"]>stamp+35*86400000:
                        continue
                    description=meta.get(str(c["id"]),{})
                    c.update(stores=description.get("targetStorefrontIds"),export=description.get("microExport"))
                    if c["export"] or (c["stores"] and 1 not in c["stores"]):
                        continue
                    campaigns[str(c["id"])]=c
            for cid,c in campaigns.items():
                try:
                    matches=add_options(fetch,c)
                    access.append([cid,matches])
                except Exception as error:
                    gaps.append([cid,c["baslik"],type(error).__name__])
        finally:
            close()
        for status in ("approved", "available"):
            for item in k._flash_liste(status):
                b=str((item.get("product") or {}).get("barcode"))
                if b in rows:
                    for offer in item.get("options") or []:
                        if (offer.get("endDate") or 0)>stamp:
                            rows[b]["flash"].append(dict(status=status,price=offer.get("price"),
                                start=date_str(offer.get("startDate")),end=date_str(offer.get("endDate")),
                                deadline=date_str(offer.get("lastJoinDate")),commission=offer.get("commission")))

    def promotion():
        http=k._netto_http()
        try:
            groups=k._netto.indirimleri_listele(http,en_cok_sayfa=k._NETTO_LISTE_AZAMI_SAYFA)
        finally:
            http.kapat()
        for g in groups:
            if k._netto_grup_kapali(g):
                continue
            end=k._netto_zaman_ms(g.get("endDate"))
            begin=k._netto_zaman_ms(g.get("startDate"))
            if end and end<=stamp:
                continue
            if not begin or not end:
                for row in rows.values():
                    row["flags"].append("Promosyon tarihleri doğrulanamadı.")
                continue
            contents=(g.get("condition") or {}).get("contents") or []
            ids={str(x.get("id") or x.get("contentId")) if isinstance(x,dict) else str(x) for x in contents}
            ids.update(str(i) for i in (k._netto.grup_urunleri(g) or []))
            details=[subset(x,"name awardType awardValue conditionOverValue currentOrderCount maxOrderCount") for x in g.get("promotions") or []]
            d=dict(id=g["id"],name=g["name"],end=date_str(end),count=len(ids),data=details)
            discounts.append(d)
            for row in rows.values():
                if str(row.get("content")) in ids:
                    if begin>stamp or g.get("status")!="INUSE":
                        row["flags"].append("Planlı veya doğrulanamayan satıcı indirimi: "+str(g.get("name","")))
                    else:
                        row["promos"].append(d)
        for b,d in k.netto_aktif_urunler().items():
            if b in rows and not any(p["name"]==d["ad"] for p in rows[b]["promos"]):
                rows[b]["flags"].append("NETTO defteri ve panel eşleşmesi kontrol edilmeli")

    def rejected():
        cache=Path(k.ROOT, "data/_donem_cache")
        files=list(cache.glob("tyred_*.json"))
        for f in cache.glob("urunler_*.json"):
            d=json.loads(f.read_text(encoding="utf-8-sig"))
            for r in d.get("urunler") or []:
                b=str(r.get("barkod") or "").upper()
                if b and r.get("listingId"):
                    listings[str(r["listingId"])]=b
        unresolved=0
        for f in files:
            cid=f.stem.split("_")[1]
            file=cache/f"urunler_{cid}.json"
            camp=json.loads(file.read_text(encoding="utf-8-sig"))["kampanya"] if file.exists() else {}
            for lid,x in json.loads(f.read_text(encoding="utf-8-sig")).items():
                b=listings.get(lid)
                if not b:
                    unresolved+=1
                    continue
                if b not in rows:
                    continue
                raw=str(x.get("z") or "")
                try:
                    day=datetime.strptime(f"{now.year} {raw}","%Y %d.%m %H:%M")
                    if day>now:
                        day=day.replace(year=now.year-1)
                    if (now-day).days>90:
                        continue
                except ValueError:
                    continue
                cap=k._donem_tavan090(x.get("fiyat"),x.get("kampanyaFiyat"))
                rows[b]["refused"].append(dict(cid=int(cid),title=camp.get("baslik") or cid,when=raw,old=day<start,
                       source="log",reason="Tavan %90" if cap else "Katılım reddi",cap=cap,
                       sale=x.get("fiyat"),price=x.get("kampanyaFiyat"),tries=x.get("sayi"),
                       expired=(camp.get("bitis") or 0)<stamp))
        return unresolved

    order_stamp, order_count=orders()
    if select is not None:
        rows={b:r for b,r in rows.items() if b in select}
    inventory_stamp=inventory()
    panel()
    promotion()
    other=rejected()
    limits=k.donem_ayar()
    limits["min_kar_tl"]=max(100.0,float(limits["min_kar_tl"]))
    for filename in ("sql_snapshot.json","_kokpit_snapshot.json","_kokpit_siparisler.json"):
        if time.time()-(Path(k.ROOT,"data")/filename).stat().st_mtime>5400:
            for r in rows.values():
                r["flags"].append("Stok, sipariş veya FX verisi 90 dakikadan eski")
            break
    return analyze(dict(rows=list(rows.values()),stamp=datetime.now().strftime("%d.%m.%Y %H:%M"),
        start=start.strftime("%d.%m.%Y %H:%M"),orders=order_count,registered=registered,access=access,gaps=gaps,
        unlinked=other,discounts=discounts,orderStamp=order_stamp,stockStamp=inventory_stamp,
        fxStamp=datetime.fromtimestamp(Path(k.ROOT,"data/sql_snapshot.json").stat().st_mtime).strftime("%d.%m %H:%M"),
        limits=limits))

def pages_for_check(fetch, path, **params):
    seen = set()
    total = 0
    for page in range(60):
        for attempt in range(3):
            try:
                result = fetch(path, dict(params, size=200, page=page))
                break
            except RuntimeError:
                if attempt==2:
                    raise
                time.sleep(1 + 2*attempt)
        data = result["content"]
        if not isinstance(data, list):
            raise ValueError("Boş liste")
        if data:
            marker = (str(data[0].get("id") or data[0].get("productCode")), str(data[0].get("barcode")))
            if marker != ("None", "None") and marker in seen:
                raise ValueError("Tekrarlanan sayfa")
            seen.add(marker)
        total += len(data)
        yield from data
        if page+1 >= int(result.get("totalPages") or 1):
            if result.get("totalElements") is not None and total != result["totalElements"]:
                raise ValueError("Satır sayısı tutmuyor")
            return
        if not data:
            raise ValueError("Eksik sayfa")
    raise ValueError("Sayfa sınırı")
