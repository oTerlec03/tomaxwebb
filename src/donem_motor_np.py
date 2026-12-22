import time
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_FLOOR


def _date(s):
    return str(s or '—').replace('T',' ')[:16]


def _row(pz, op, uid, name, action, detail, reason='', code='', profit=None, price=None, **params):
    return dict(id=f'np-{op}-{uid}', pz=pz, code=code, title=name, action=action, detail=detail,
                profit=profit, price=price, canApply=not reason, reason=reason,
                status='İncele' if reason else 'Öneri', _op=op, **params)


def _pz(k):
    data=k.pz_kampanyalar(force=True)
    cards=data['kampanyalar']
    now=time.time()*1000
    result=[]
    for x in cards:
        cid=k._pz_cid(x.get('id'))
        if not cid or x.get('asama')=='bitti' or (x.get('bitisMs') or 0)<=now:
            continue
        joined=bool(x.get('katildim'))
        count=x.get('benimUrun' if joined else 'urunAdet') or 0
        reason=''
        if data.get('eksik'):
            reason='Katılım listesi eksik, yinelenen katılım engellendi.'
        elif joined:
            reason='Ürün seçimi zaten açık. Yeni ürünler için kâr ve fiyat doğrulaması gerekli.'
        elif not x.get('sonKatilimMs') or x['sonKatilimMs']<=now:
            reason='Katılım süresi geçti veya kapanış saati doğrulanamadı.'
        elif not count:
            reason='Pazarama uygun ürün göstermiyor.'
        details=(f"{_date(x.get('bas'))} – {_date(x.get('bitis'))} · {count} ürün · "
                 f"Satıcı payı %{x.get('paySatici') if x.get('paySatici') is not None else '?'} · "
                 f"Son katılım {_date(x.get('sonKatilim'))}. ")
        if not reason:
            details+='Uygula yalnız kampanyayı kabul edip ürün seçimini açar. Ürün göndermez ve fiyat değiştirmez.'
        result.append(_row('PZ','pz_open',cid,x.get('baslik') or cid,
                   'Katıldığın kampanyayı incele' if joined else 'Kampanyayı kabul et ve ürün seçimini aç',
                   details,reason,kind='control',_cid=cid,
                   _terms=[x.get(f) for f in ('basMs','bitisMs','sonKatilimMs','indirimYuzde','payPazarama','paySatici','kural')],
                   _joined=joined))
    return result, f"Pazarama {len(result)} dönem, {sum(r['canApply'] for r in result)} ürün seçimi açılabilir." + (' Liste eksik.' if data.get('eksik') else '')


def _deals(k):

    today=datetime.now().date()
    rows=[]
    for page in range(10):
        data=k._n11_kampanya_istemi('/sellerofficeapi/rest/product-deals',params={
            'startDate':str(today-timedelta(days=30))+' 00:00:00','finishDate':str(today+timedelta(days=200))+' 23:59:59',
            'searchCategoryIds':'','page':page,'pageSize':50})
        part=data['sellerProductDealPairDtos']
        rows.extend(x['dealDto'] for x in part)
        if len(part)<50 or len(rows)==data.get('totalRowCount'):break
    if len(rows)!=int(data.get('totalRowCount') or len(rows)) or len(rows)!=len({r['dealId'] for r in rows}):
        raise ValueError('N11 eksik veya yinelenen liste')
    return rows


def _stamp(s):
    return datetime.fromisoformat(s).timestamp()


def _num(n):
    x=Decimal(str(n))
    if not x.is_finite() or x<0:raise ValueError('Geçersiz sayı')
    return x


def _cost(src,code,stock):
    eng,codes,sql,freight,*_=src
    bk=codes.get(code)
    if not bk:raise ValueError('MASTER kaydı yok')
    raw,meta=eng.base_cost(bk,1)
    if meta.get('kod')!=code or not meta.get('eski_kod'):raise ValueError('Kod uyuşmazlığı')
    fx=sql.urun_bul(meta['eski_kod'])
    pack=_num(meta['pack_qty'])
    cost=_num(raw)
    if not cost or not fx or not pack or pack%1 or _num(stock)<1 or _num(fx.get('stok'))<pack:
        raise ValueError('Stok veya maliyet yetersiz')
    fee,desi,source=freight.kargo_katalog('n11',[bk,code])
    return cost,_num(fee),bool(source=='desi' and desi and _num(desi)>0 and fee),bk


_TIERS=('advantageousOffer','superOffer','shockingOffer')


def _commission(x,src,occupied):
    code=x['sellerStockCode']
    sale=_num(x['displayPrice'])
    start,finish=_stamp(x['startDate']),_stamp(x['finishDate'])
    if finish<=time.time() or start>=finish:return None
    if any((x.get(t) or {}).get('offerStatus')=='ACCEPTED' for t in _TIERS):return None
    cost,fee,real,bk=_cost(src,code,x['stockCount'])
    offers=[]
    for name in _TIERS:
        z=x.get(name) or {}
        if z.get('offerStatus')!='WAITING_FOR_ACCEPTANCE':continue
        p=min(_num(z['upperPrice']),sale-Decimal('0.01'))
        rate=_num(z['commission'])
        if not 0<p or p%Decimal('0.01') or p<_num(z['lowerPrice']) or rate>78:continue
        profit=(p*(78-rate)/100-cost-fee).quantize(Decimal('0.01'),rounding=ROUND_FLOOR)
        offers.append((profit,p,rate,name))
    if not offers:return None
    profit,price,rate,tier=max(offers)
    reasons=[]
    if profit<max(src[4],src[5]*price/100):reasons.append('Kâr eşiği altında')
    if not real:reasons.append('Sipariş desisi eksik. Kargo tahmini')
    if occupied is None or str(x['productId']) in occupied:reasons.append('Ek indirim kapsamı belirsiz veya çakışıyor')
    if not x.get('groupId') or not x.get('productId') or not x.get('dealId'):reasons.append('Ürün veya grup kimliği eksik')
    return _row('N11','deal',x['dealId'],x['productName'],'Ürün komisyon teklifini değerlendir' if reasons else 'Ürün komisyon teklifine katıl',
                f"Mevcut {sale} TL · en yüksek tahmini kârı veren kademe %{rate} komisyon · kargo {fee} TL · bitiş {_date(x['finishDate'])}",
                ' · '.join(reasons),code,float(profit),float(price),_deal=x['dealId'],_tier=tier,
                _terms=[x['productId'],x['groupId'],bk,str(cost),str(sale),str(rate),str(fee),start,finish])


def _period(k):
    d=k._N11_SEPET_SERVIS.donem()
    if d.get('status')!='ok':raise ValueError('Dönemler eksik')
    return [x for x in d['kampanyalar'] if _stamp(x['bitis'])>time.time()]


def _occupied(k,cards):
    if cards is None or any(c.get('katildi') for c in cards):return None
    z=k._N11_SEPET_SERVIS._magaza_oku()
    if z.get('kapsamDogrulandi') is not True or 'urunIdleri' not in z:return None
    return {str(i) for i in z['urunIdleri']}


def _period_rows(k,c,src,active):
    cid=c['id']
    name=c['ad']
    period=f"{_date(c['baslangic'])} – {_date(c['bitis'])}"
    if c['katildi']:
        return [_row('N11','period',cid,name,'Dönem katılımını incele',period,'N11 kampanyasına katılım var.')]
    try:
        d=k._N11_SEPET_SERVIS.urunler({'kampanya':cid})
        reason=next(iter(d.get('engeller') or []),'')
        products=d['urunler']
        terms=d['kampanya']
        if terms.get('kuponlaBirlesir') is not False:reason=reason or 'Kuponla birleşim veya ek maliyet kontrolü gerekli.'
        if not d.get('yazmaHazir'):reason=reason or 'Kokpit kâr ve çakışma kontrolü geçen ürün yok.'
        result=[]
        for p in products:
            if reason or not src or not p.get('uygun') or active is None or str(p['id']) in active:continue
            try:
                cost,fee,real,bk=_cost(src,p['stockCode'],p['stok'])
                price=_num(p['teklifFiyati'])
                m=_num(k._hb_maliyet(p['stockCode']))
                ship=_num(k._n11_sepet_kargo(p['stockCode']))
                profit=_num(p['kar'])
                if not real or fee!=ship or cost!=m or profit<max(src[4],price*src[5]/100) or not price:continue
                result.append(_row('N11','sepet',f"{cid}-{p['id']}",p['ad'],'N11 dönem kampanyasına katıl',
                    f"{name} · {period} · mevcut {p['mevcutFiyat']} TL · komisyon %{p['komisyon']} · kargo {fee} TL",
                    '',p['stockCode'],float(profit),float(price),_cid=cid,_pid=str(p['id']),
                    _terms=[bk,str(cost),str(fee),terms.get('saticiPayi'),terms.get('n11Payi')]))
            except (ArithmeticError,TypeError,ValueError,KeyError):
                continue
        return result or [_row('N11','period',cid,name,'Dönem teklifini incele',f'{period} · {len(products)} ürün',
                            reason or 'Doğrulanmış desi, kâr, stok ve çakışma kontrollerini geçen ürün yok.')]
    except Exception:
        return [_row('N11','period',cid,name,'Dönem teklifini incele',period,'Ürün listesi veya sepet şartları okunamadı.')]


def _active(deals):
    if deals is None:return None
    return {str(x['productId']) for x in deals if any((x.get(t) or {}).get('offerStatus')=='ACCEPTED' for t in _TIERS)}


def _saved_offers():
    from src import kampanya_snapshot as snapshot
    d=(snapshot.snapshot_oku('n11',[time.strftime('%Y-%m-%d')]) or {}).get('veri') or {}
    rows=[]
    for x in d.get('urunler') or []:
        if not x.get('dealId') or not x.get('bitis') or _stamp(x['bitis'])<=time.time():continue
        offers=[o for o in x.get('teklifler') or [] if o.get('kar') is not None and o.get('fiyat') and not o.get('katildi')]
        if not offers:continue
        best=max(offers,key=lambda t:float(t['kar']))
        rows.append(_row('N11','deal',x['dealId'],x.get('ad'),'Önceki komisyon teklifini incele',
                         f"Günlük kayıt {d.get('guncellendi') or '—'} · Bitiş {_date(x.get('bitis'))} · {best.get('ad')}",
                         'Güncel panel okunamadı. Kâr eski tahmin, uygulama kapalı.',x.get('kod'),
                         float(best['kar']),float(best['fiyat'])))
    return rows


def scan(k):
    from .donem_motor_hb import _sources
    items,notes=[],[]
    try:
        rows,msg=_pz(k)
        items+=rows
        notes.append(msg)
    except Exception:
        notes.append('Pazarama kampanya listesi okunamadı.')
    try:cards=_period(k)
    except Exception:
        cards=None
        notes.append('N11 dönemleri okunamadı.')
    try:deals=_deals(k)
    except Exception:
        deals=None
        notes.append('N11 güncel teklifler okunamadı. Panel oturumunu kontrol edin.')
        try:
            saved=_saved_offers()
            items.extend(saved)
            notes.append(f'Günlük teklif kaydı {len(saved)}.')
        except Exception:
            notes.append('Günlük teklif kaydı okunamadı.')
    try:src=_sources(k)
    except Exception:
        src=None
        notes.append('MASTER veya güncel FX maliyeti doğrulanamadı.')
    try:occupied=_occupied(k,cards)
    except Exception:occupied=None
    for x in deals or []:
        try:
            r=_commission(x,src,occupied)
            if r:items.append(r)
        except Exception:
            items.append(_row('N11','deal',x['dealId'],x.get('productName'),'Komisyon teklifini incele',
                'Bitiş '+_date(x.get('finishDate')),'Barkod, maliyet, stok veya fiyat doğrulanamadı.',x.get('sellerStockCode')))
    active=_active(deals)
    for c in cards or []:items.extend(_period_rows(k,c,src,active))
    if cards is not None:notes.append(f"N11 {len(cards)} dönem.")
    if deals is not None:notes.append(f"N11 {len(deals)} komisyon kaydı.")
    return items,' '.join(notes)


def apply(k,item):
    try:
        if item['_op']=='pz_open':
            current=next(x for x in _pz(k)[0] if x['id']==item['id'])
        else:
            from .donem_motor_hb import _sources
            cards,deals,src=_period(k),_deals(k),_sources(k)
            if item['_op']=='deal':
                raw=next(x for x in deals if x['dealId']==item['_deal'])
                current=_commission(raw,src,_occupied(k,cards))
                cached=next(x for x in k.n11_kampanyalar_cek(force=True)['urunler'] if x['dealId']==item['_deal'])
                if any(cached[key]!=raw[key] for key in ('productId','groupId')) or cached['kod']!=item['code']:
                    raise ValueError('Ürün değişti')
            elif item['_op']=='sepet':
                c=next(x for x in cards if x['id']==item['_cid'])
                current=next(x for x in _period_rows(k,c,src,_active(deals)) if x['id']==item['id'])
                preview=k._N11_SEPET_SERVIS.donem_onizleme({'kampanya':item['_cid'],'urunler':[item['_pid']]})
                p=preview['urunler'][0]
                if len(preview['urunler'])!=1 or str(p['id'])!=item['_pid'] or float(p['teklifFiyati'])!=item['price'] or float(p['kar'])!=item['profit']:
                    raise ValueError('Önizleme farklı')
            else:raise ValueError('İşlem geçersiz')
        if not current or not current['canApply'] or any(v!=item.get(key) for key,v in current.items()):
            raise ValueError('Koşullar değişti')
    except Exception:
        return 'Engellendi','Kimlik, koşul veya katılım değişti. Yeniden tarayın.'
    try:
        if item['_op']=='pz_open':
            k.pz_kampanya_kabul(item['_cid'])
            if any(x['_cid']==item['_cid'] and x['_joined'] for x in _pz(k)[0]):
                return 'Doğrulandı','Pazarama kampanya katılımı doğrulandı. Ürün gönderilmedi, fiyat değiştirilmedi.'
        elif item['_op']=='deal':
            k.n11_kampanya_katil(item['_deal'],fiyat=item['price'])
            r=next(x for x in _deals(k) if x['dealId']==item['_deal'])
            if r['productId']==item['_terms'][0] and r[item['_tier']]['offerStatus']=='ACCEPTED' and float(r['displayPrice'])==item['price']:
                return 'Doğrulandı','N11 komisyon kademesi ve fiyatı doğrulandı.'
        else:
            r=k._N11_SEPET_SERVIS.katil({'onay':True,'onayAnahtari':preview['onayAnahtari']})
            if r.get('status')=='ok' and r.get('uygulanan')==1 and str(r['urunler'][0]['id'])==item['_pid']:
                return 'Doğrulandı','N11 dönem teklifi panelde doğrulandı.'
    except Exception:
        return 'Kontrol gerekli','Gönderim sonucu belirsiz. Tekrar gönderilmedi.'
    return 'Kontrol gerekli','Panelde katılım henüz doğrulanamadı. Tekrar gönderilmedi.'
