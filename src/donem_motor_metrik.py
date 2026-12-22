from pathlib import Path
from collections import Counter
import json,time
from .donem_motor_veri import profit

def notice(pz,ref,code,title,action,detail,reason,view='katalog',**other):
    return dict(id=f'm-{pz}-{ref}',pz=pz,code=code,title=title,action=action,detail=detail,
                reason=reason,view=view,canApply=False,status='İncele',**other)

def watch(k,report):
    items=[]
    root=Path(k.ROOT)/'data'
    products=json.loads((root/'_kokpit_snapshot.json').read_text(encoding='utf-8-sig'))['products']
    counts=Counter(x.get('eskiKod') for x in products if x.get('ty'))
    stock={p.get('barkod'):p for p in products if p.get('masterVar')}
    for r in report["rows"]:
        if not r.get('official') or not r.get('code'):continue
        b,code,title=r['b'],r['code'],r['title']
        x=stock.get(b) or {}
        if r.get('stock') and r.get('fxPacks') is not None and r['stock']>r['fxPacks']>=0 and x.get('eskiKod') and counts[x['eskiKod']]==1 and x['eskiKod']=='CLH'+str(r.get('fxCode')) and x['paket']==r['pack']:
            target=r['fxPacks']
            if time.time()-(root/'sql_snapshot.json').stat().st_mtime<5400:
                a=notice('TY',f"qty-{b}-{r['stock']}-{target}",code,title,'Stoku FX kapasitesine düşür',
                    f"Panel {r['stock']} → {target} paket · FX {r['fx']:g} adet · paket {r['pack']}. Sadece stok azalır, fiyat değişmez.",'',
                    kind='control',_op='reduce',_b=b,_cid=r['content'],_fx=r['fxCode'],_pack=r['pack'],_before=r['stock'],_target=target)
                a.update(canApply=True,status='Öneri')
                items.append(a)
        if not r.get('extra') and r.get('qty') and r.get('fxPacks') is not None:
            packs=min(r['fxPacks'],r['stock'])
            if packs*30/r['qty']<14:
                items.append(notice('TY','need-'+b,code,title,'Stok bitmeden ikmal yap',f"Son 30 gün {r['qty']} paket. Bu hızla yaklaşık {packs*30/r['qty']:.1f} günlük stok var.",'Depo ve tedarik kontrolü gerekiyor.'))
        if r.get('plusPrice') and r.get('priceFloor') is not None and r['priceFloor']<report['limits']['min_kar_tl']:
            items.append(notice('TY','stack-'+b,code,title,'Komisyon tarifesi ve Plus çakışmasını kontrol et',
                f"Panel Plus fiyatı {r['plusPrice']:.2f} TL · bu fiyatta tahmini kâr {r['priceFloor']:.2f} TL.",
                'Mevcut indirimleri incele. Ek indirim uygulanmaz.','masa',profit=r['priceFloor']))
        if r.get('panel') and r['panel']!=r['seen']:
            items.append(notice('TY','seen-'+b,code,title,'Müşteri fiyatını doğrula',f"Katalog {r['panel']:.2f} TL · Trendyol {r['seen']:.2f} TL.",'Teklif bandına göre fiyat değişikliği yapma.'))
        traffic=r.get('traffic') or [0]*4
        if traffic[1]>=100 and traffic[3]*100<traffic[1]:
            items.append(notice('TY','conv-'+b,code,title,'Satışa dönüşü artır',f"{traffic[1]} satıcı görüntülenmesi, {traffic[2]} sepete ekleme, {traffic[3]} sipariş. Sipariş / görüntülenme %{traffic[3]*100/traffic[1]:.2f}.",'Görsel, paket adedi, teslim tarihi ve ürün açıklamasını gözden geçir.'))
        if r.get('rate') and r.get('cost') and r.get('freight') and r.get('plus') is not None:
            for o in r.get('offers') or []:
                if o.get('aktif') or not o.get('fiyat') or o['fiyat']>=r['official']:continue
                if o['detay'] not in ('oneStar','second','DAILY'):continue
                v=profit(r,o['fiyat'],r['plus']+r['seller'])
                label={'oneStar':'Avantajlı etiket','second':'Komisyon tarifesi','DAILY':'Flaş'}[o['detay']]
                items.append(notice('TY',o['detay']+'-'+b,code,title,label+' teklifini değerlendir',
                    'Mevcut yüksek komisyon ve satıcı indirimiyle tek paket tahmini. Dönem sepeti hariç.',
                    'Kâr sınırının altında.' if v<report['limits']['min_kar_tl'] else 'Açık teklif saatleri, kampanya çakışmaları ve güncel fiyat teyidi gerekli.',
                    'masa',profit=v,price=o['fiyat']))
    return items,f"{len(report['rows'])} ürünün satış hızı, fiyat, paket ve teklif karşılaştırması."

def other(k,report,pz):
    root=Path(k.ROOT)/'data'
    entries=[]
    stamp=''
    if pz=='KT':
        path=root/'donem_motor_kt.json'
        cache=json.loads(path.read_text(encoding='utf8')) if path.exists() else {}
        api=None
        from src import muhasebe_master as mm
        from src.cost_engine import MASTER_PATH,MASTER_EK_PATH
        with mm._DIZIN_KILIT:
            _,keys,_,ek=mm._dizin((mm._veri(MASTER_PATH),mm._veri(MASTER_EK_PATH)),mm._veri(Path(k.ROOT)/'config/trendyol_barkod_esleme.json'))
        aliases={}
        for key,candidates in keys.items():
            if str(key).startswith('CLH868') and len({x[0] for x in candidates})==1:
                aliases.setdefault(next(iter(candidates))[0],set()).add(key)
        seen=set()
        for code in sorted({r['code'] for r in report['rows'] if r.get('qty') and r.get('code')}):
          options=aliases.get(code,set())
          for sku in (code,*sorted(options)):
            if code in seen:break
            rec=cache.get(sku)
            if not rec or time.time()-rec['time']>10800:
                if api is not None:time.sleep(6.5)
                else:api=k._kt_api()
                try:
                    data=api.get_offers(sku=sku,limit=30)
                except Exception as exc:
                    if getattr(getattr(exc,'response',None),'status_code',None)!=429:raise
                    wait=int(exc.response.headers.get('Retry-After') or 65)
                    if not 0<wait<=90:raise
                    time.sleep(wait+1)
                    data=api.get_offers(sku=sku,limit=30)
                offers=data['offers']
                if len(offers)!=int(data['total_count']) or any(x.get('shop_sku')!=sku for x in offers):
                    raise ValueError('Tekil ürün kodu sorgusu eksik')
                rec=dict(time=time.time(),rows=[(sku,x.get('quantity'),x.get('active')) for x in offers])
                cache[sku]=rec
                tmp=path.with_suffix('.tmp')
                tmp.write_text(json.dumps(cache),encoding='utf8')
                tmp.replace(path)
            if rec['rows']:
                seen.add(code)
                entries.extend((code,row[1],row[2]) for row in rec['rows'])
        stamp='Tekil mağaza kodu ve MASTER eski barkodu · en çok 3 saatlik kayıt'
    elif pz=='PTT':
        offers=k.ptt.urunler()
        entries=[(o.get('barkod'),o.get('miktar'),o.get('aktif') and o.get('mevcut')) for o in offers]
        if (root/'_ptt_urun_cache.json').exists():stamp=time.strftime('%d.%m %H:%M',time.localtime((root/'_ptt_urun_cache.json').stat().st_mtime))
    else:
        path=root/('_idf_urun_cache.json' if pz=='IDF' else '_n11_urunler.json')
        stamp=time.strftime('%d.%m %H:%M',time.localtime(path.stat().st_mtime))
        o=json.loads(path.read_text(encoding='utf-8-sig'))['urunler']
        if pz=='IDF':
            entries=[(x.get('vendorStockCode'),x.get('inventoryQuantity'),x.get('status')=='ready_for_sale') for x in o]
        else:
            entries=[(x.get('stockCode'),x.get('quantity'),x.get('saleStatus')=='On_Sale') for x in o.values()]
    if not entries and pz!='KT':raise ValueError('Boş kanal listesi')
    idx={}
    for sku,q,enabled in entries:
        idx.setdefault(str(sku or '').strip().upper(),[]).append((q,enabled))
    items=[]
    for r in report['rows']:
        if not r.get('fxPacks') or not r.get('code') or not r.get('qty'):continue
        code=r['code'].upper()
        group=idx.get(code) or idx.get(r['b'])
        if not group or len(group)!=1:
            reason='Stok kodu veya barkod için tekil teklif bulunamadı. Alternatif kod ve arşivi kontrol et.'
        elif not group[0][1] or not group[0][0]:
            reason='Teklif pasif veya stok yok. Kapatma gerekçesi doğrulanmadan yeniden açılmaz.'
        elif float(group[0][0])>r['fxPacks']:
            reason=f"Panel {group[0][0]} paket. FX en fazla {r['fxPacks']} paket. Açık sipariş ve paylaşılan stok kontrolü gerekli."
        else:continue
        items.append(notice(pz,'channel-'+r['b'],code,r['title'],'Kanalda satış durumunu incele',
            f"Trendyol’da 30 günde {r['qty']} paket · FX {r['fxPacks']} paket. {stamp}",reason))
    return items,f"{len(entries)} teklif · {stamp or 'panel'} · {len(items)} stok veya eşleşme kontrolü. Pasif ürün otomatik açılmaz."

def questions(k):
    items=[]
    info=[]
    for market,attr in [('TY','SORU_CACHE'),('HB','HB_SORU_CACHE'),('N11','_N11_SORU_CACHE')]:
        c=getattr(k,attr,{})
        data=c.get('v') or {}
        counters=data.get('sayac') or {}
        n=counters.get('numberOfWaitingQuestions',counters.get('bekleyen'))
        if n is None or not c.get('z') or time.time()-c['z']>3600:
            info.append(market+' güncel sayaç yok')
            continue
        info.append(market+' '+str(n))
        if int(n)>0:
            items.append(notice(market,'q','',market,'Bekleyen ürün sorularına yanıt ver',f"{n} soru bekliyor.",'Yanıtı ürün kartıyla birlikte kontrol edin. Otomatik mesaj gönderilmez.','sorular'))
    return items,'Bekleyen sorular · '+' · '.join(info)

def sources(k,d):
    yield 'Kokpit',lambda:questions(k)
    yield 'TY',lambda:watch(k,d)
    for pz in ('IDF','N11','PTT','KT'):
        yield pz,lambda p=pz:other(k,d,p)

def apply(k,item):
    from src import sql_master
    blocked=('Engellendi','Stok veya ürün değişti. Tekrar kontrol edin.')
    if item.get('_op')!='reduce' or item.get('pz')!='TY':return blocked
    b=item['_b']
    root=Path(k.ROOT)/'data'
    if not 0<=time.time()-(root/'sql_snapshot.json').stat().st_mtime<5400:return blocked
    products=json.loads((root/'_kokpit_snapshot.json').read_text(encoding='utf-8-sig'))['products']
    group=[x for x in products if x.get('eskiKod')=='CLH'+item['_fx'] and x.get('ty')]
    if len(group)!=1:return blocked
    p=group[0]
    if p['barkod']!=b or not p.get('masterVar') or p['kod']!=item['code'] or p['paket']!=item['_pack']:return blocked
    fx=sql_master.urun_bul(p['eskiKod'],p['kod'],b)
    if not fx or fx['kod']!=item['_fx'] or fx['stok'] is None or int(fx['stok']//p['paket'])!=item['_target']:return blocked
    def read():
        o,e=k.ty_resmi_urun_al(b)
        if e or not o or o.get('contentId')!=item['_cid']:return None,None
        v=[x for x in o['variants'] if x.get('barcode')==b]
        if len(v)!=1:return None,None
        return v[0]['stock']['quantity'],v[0]['price']['salePrice']
    before,price=read()
    if not price or before!=item['_before'] or not 0<=item['_target']<before:return blocked
    k.urun_guncelle(b,{'stok':item['_target']})
    for _ in range(16):
        time.sleep(3)
        if read()==(item['_target'],price):return 'Doğrulandı',f"Stok {before} → {item['_target']}. Fiyat aynı kaldı."
    return 'Kontrol gerekli','Stok gönderildi. Sonuç doğrulanamadı.'
