from datetime import datetime,timedelta
from pathlib import Path
import time
from . import donem_motor_veri as source

def item(r,action,kind,ref,price,profit,detail,reason='',**params):
    return dict(pz='TY',id=f'ty-{kind}-{ref}-{r["b"]}',code=r["code"],title=r["title"],action=action,
        kind=kind,price=price,profit=profit,detail=detail,reason=reason,canApply=not reason,
        status='Öneri' if not reason else 'İncele',_b=r['b'],_content=r['content'],_base=r['official'],
        _pack=r['pack'],_ref=ref,_rate=r['rate'],_cost=r['cost'],_freight=r['freight'],**params)

def proposals(report):
    result=[]
    for r in report['rows']:
        if r.get('extra') or not r.get('official') or not r.get('code'):continue
        allowed=not r['flags'] and not report['gaps'] and r.get('fxPacks') and r.get('stock')
        if allowed and r["eligible"]:
            x=r["eligible"][0]
            offer=next(a for a in r["available"] if a['cid']==x['id'])
            if offer.get('lid') and not offer.get('indirimYuzde') and x.get('amount'):
                result.append(item(r,'Dönem kampanyasına katıl','period',x['id'],x['price'],x['profit'],
                    f"{x['title']} · {offer.get('begin')} – {offer.get('end')} · Plus %{r['plus']:g} dahil · {r['qty']} paket satıldı.",
                    _lid=offer['lid'],_cut=x['amount'],_end=offer['end']))
        elif allowed and r['trial']:
            x=r['trial']
            result.append(item(r,'NETTO NET! satıcı indirimi oluştur','netto',datetime.now().strftime('%Y%m'),x['price'],x['profit'],
                f"Türkiye · tek ürün · %{x['pct']} · sonraki tam saatten itibaren 72 saat · Plus %{r['plus']:g} hesaba dahil.",
                _pct=x['pct']))
        if allowed and r['plus'] and source.qualified(r,r['official'],r['exposure'],report['limits']):
            for x in r["available"]:
                if not x.get("lid") or not (x['future'] and x['domestic'] and 'Plus' in x['title'] and x['indirimYuzde']==r['plus']):continue
                if not x.get('begin') or not any(c['plus']==r['plus'] and c['end']==x['begin'] and c['domestic'] and not c['paused'] and c['status']=='APPROVED' for c in r['active']):continue
                if not x['saleable'] or not x['quantity'] or x['sellingPrice']!=r['official'] or x['campaignMaxPrice']!=r['official']:continue
                if any(x.get(a) for a in ('locked','restricted','archived','blacklisted','alreadyAdded','alreadyAddedOtherCampaign','addedToFlash')):continue
                if any(z['cid']==x['cid'] for z in r['refused']):continue
                result.append(item(r,'Plus katılımını yenile','plus',x['cid'],r['official'],r['exposure'],
                    f"Ek %{r['plus']:g} · {x['begin']} – {x['end']} · mevcut sepet indirimleriyle birlikte hesaplandı.",
                    _lid=x['lid'],_cut=r['plus'],_end=x['end']))
                break
        if r['risk'] or r.get('priceReject') or (r['outside'] and not r['eligible'] and not r['trial']):
            label='Ek indirimden kaçın' if r['risk'] else 'Ret geçmişini incele' if r['priceReject'] else 'Fiyatı koru'
            why=' · '.join(r['flags']) or ('Güncel kâr eşik altında.' if r['risk'] else 'Eski reddi otomatik tekrarlama.' if r['priceReject'] else 'Genel teklif kâr eşiğini geçmiyor.')
            result.append(item(r,label,'review','v1',r['seen'],r['exposure'],f"Son 30 gün · {r['qty']} paket · {r['coverage']}",why))
    return result

def same(old,new):
    return bool(new and new.get('canApply') and new['profit'] is not None and new['profit']>=100 and
        all(old.get(key)==new.get(key) for key in ('id','price','profit','_b','_content','_base','_pack','_lid','_cut','_pct','_end','_rate','_cost','_freight')))

def active_price(k,i):
    o,error=k.ty_resmi_urun_al(i['_b'])
    if error or not o or str(o.get('contentId'))!=str(i['_content']):return False
    variants=[x for x in o['variants'] if str(x['barcode'])==i['_b']]
    if len(variants)!=1 or (i['kind']=='netto' and len(o['variants'])!=1):return False
    return variants[0]['price']['salePrice']==i['_base'] and variants[0]['stock']['quantity']>0

def check_join(k,i):
    get,close=k._donem_fetch_fn()
    try:
        for status in ('APPROVED','PENDING','REJECTED'):
            for x in source.pages_for_check(get,'/campaign-products',campaignId=i['_ref'],statuses=status):
                if str(x.get('listingId'))!=i['_lid'] or str(x.get('barcode'))!=i['_b']:continue
                if x.get('supplierCampaignProductStatus')!=status or x.get('paused') or 1 not in (x.get('targetStorefrontIds') or [1]):return 'Kontrol gerekli','Panel kaydı farklı veya duraklatılmış.'
                if status=='REJECTED':return 'Reddedildi','Trendyol başvuruyu reddetti.'
                if status=='PENDING':return 'Beklemede','Trendyol incelemesi sürüyor.'
                if x.get('price')!=i['price']:return 'Kontrol gerekli',f"Panelde fiyat farklı · {x.get('price')}"
                return 'Doğrulandı',f"Trendyol onaylı · {i['_ref']} · {i['price']:.2f} TL · {i['_end']} tarihine kadar."
        return 'Kontrol gerekli','Katılımcı listesinde henüz bulunamadı. Tekrar gönderilmedi.'
    finally:close()

def enroll(k,items):
    if not items or len({x['_ref'] for x in items})!=1 or len({x['_lid'] for x in items})!=len(items):
        raise ValueError("Tek kampanya ve benzersiz satırlar gerekli")
    cid=items[0]['_ref']
    data=k.donem_urunler(cid,force=True)
    choices={str(x.get('listingId')):x for x in data.get('urunler',[])}
    accepted=[]
    answers={}
    for i in items:
        x=choices.get(i['_lid']) or {}
        if (not x or x.get('kampanyaFiyat')!=i['price'] or x.get('kar') is None or x['kar']<100
             or not active_price(k,i) or not i['canApply'] or i['profit']<100 or i['kind'] not in ('period','plus')):
            answers[i['id']]=('Engellendi','Katılım anında fiyat, kâr, kimlik veya stok doğrulanamadı.')
        else:accepted.append(i)
    if accepted:
        ids=[i['_lid'] for i in accepted]
        out=k.donem_katil(cid,ids,netto_onay=ids)
        for i in accepted:
            if not out.get('gonderilen') and out.get('elenenAdet',0)+out.get('minKarAltindaAdet',0)>0:
                answers[i['id']]=('Engellendi','Kokpit ikinci kâr veya ürün kontrolünde eledi.')
            else:answers[i['id']]=check_join(k,i)
    return answers

def promo_ids(k,g):
    data=(g.get('condition') or {}).get('contents') or []
    ids=set(str(x.get('id') or x.get('contentId')) if isinstance(x,dict) else str(x) for x in data)
    return ids|{str(x) for x in (k._netto.grup_urunleri(g) or [])}

def discount(k,i):
    n=k._netto
    if not i['canApply'] or i['kind']!='netto' or i['profit']<100 or not 5<=i['_pct']<=15:
        return 'Engellendi','Kâr veya oran geçersiz.'
    http=k._netto_http()
    try:
        cid=int(i['_content'])
        excel=n.excel_indir(http)
        matches=[x for x in n.excel_oku(excel) if x['contentId']==cid]
        if len(matches)!=1 or matches[0]['barkod']!=i['_b'] or float(matches[0]['fiyat'] or 0)!=i['_base']:
            return 'Engellendi','Trendyol promosyon şablonunda tek ürün ve fiyat eşleşmedi.'
        checked=n.excel_dogrula(http,n.excel_evet_yaz(excel,[i['_b']]),'NETTO_NET_kontrol.xlsx')
        if set(checked['valid'])!={cid} or checked['invalid']:
            return 'Engellendi','Trendyol doğrulaması bu tek ürünü kabul etmedi.'
        start=n.baslangic_tarihi()
        end=(datetime.fromisoformat(start)+timedelta(hours=72)).isoformat(timespec='milliseconds')
        name=f"NETTO NET! - {i['code']} %{i['_pct']} {start[:10]}"
        def groups():return n.indirimleri_listele(http,en_cok_sayfa=k._NETTO_LISTE_AZAMI_SAYFA)
        for g in groups():
            if k._netto_grup_kapali(g):continue
            if (k._netto_zaman_ms(g.get('endDate')) or 0)<time.time()*1000:continue
            if g.get('name')==name or str(cid) in promo_ids(k,g) or not promo_ids(k,g):
                return 'Engellendi','Örtüşen veya ürün kapsamı belirsiz kampanya.'
        if not active_price(k,i):return 'Engellendi','Ürün veya fiyat değişti.'
        payload=n.govde_olustur(name,i['_pct'],[cid],start,end)
        if payload['storeFrontId']!=1 or payload['isCrossBorderEligible']:raise ValueError('Türkiye kapsamı')
        response=http.post_json('/promotion-groups',payload)
        gid=n._grup_id(response)
        record=dict(adim='olustur',sonuc='ok',id=gid,yuzde=i['_pct'],ad=name,baslangic=start,bitis=end,
            adet=1,contentIds=[cid],ts=int(time.time()*1000))
        plan=dict(imza=i['id'],kademeler=[dict(yuzde=i['_pct'],urunler=[dict(barkod=i['_b'],ad=i['title'],contentId=cid,fiyat=i['_base'],kar=i['profit'])])])
        k._netto_defter_yaz(record)
        k._netto_defter_yaz(k._netto_urunler_kaydi(plan,record))
        for attempt in range(4):
            if attempt:time.sleep(3)
            for g in groups():
                if not ((gid and str(g['id'])==str(gid)) or g.get('name')==name):continue
                if promo_ids(k,g)=={str(cid)} and not k._netto_grup_kapali(g) and any(x.get('awardValue')==i['_pct'] for x in g.get('promotions',[])):
                    return 'Doğrulandı',f"Panel {g['id']} · {g.get('status')} · %{i['_pct']} · {start[:16]} – {end[:16]}"
        return 'Kontrol gerekli','Talep iletildi, ürün kapsamı henüz doğrulanamadı.'
    finally:http.kapat()

def apply(k,i):
    report=source.collect(k,only={str(i['_ref'])},select={i['_b']})
    current=next((x for x in proposals(report) if x['id']==i['id']),None)
    if not same(i,current):return 'Engellendi','Fiyat, maliyet, kâr, stok veya kampanya değişti. Yeniden tarayın.'
    if i['kind']=='netto':return discount(k,current)
    return enroll(k,[current])[i['id']]
