from __future__ import annotations

from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_FLOOR
import json
import sqlite3
import threading
import time

_TR = timezone(timedelta(hours=3))
_lock = threading.Lock()
_CENT = Decimal('0.01')


class Block(ValueError):
    pass


def _num(v, smallest=0):
    try:
        n = Decimal(str(v))
    except InvalidOperation:
        raise Block('Sayısal alan eksik') from None
    if not n.is_finite() or n < smallest or n > 1_000_000_000:
        raise Block('Sayısal alan geçersiz')
    return n


def _dt(t):
    d = datetime.fromisoformat(t)
    if d.tzinfo is None:
        raise Block('Saat dilimi eksik')
    return d.astimezone(_TR)


def _check(k):
    if k.hb_duraklatildi_mi():
        raise Block('HB bağlantısı duraklatıldı.')


def _pages(k, read, field):

    out, count = [], None
    for page in range(1, 401):
        _check(k)
        r = read(page, 50)
        d = r.get('result') if isinstance(r, dict) and r.get('success') is True else None
        if not isinstance(d, dict) or not isinstance(d.get(field), list):
            raise Block('HB liste yanıtı eksik.')
        n = d.get('totalCount')
        if type(n) is not int or n < 0 or (count is not None and n != count):
            raise Block('HB ürün sayısı doğrulanamadı.')
        count = n
        out.extend(d[field])
        if len(out) == count:
            return out
        if not d[field] or len(out) > count:
            break
        time.sleep(.2)
    raise Block('HB sayfaları eksik veya tekrarlı.')


def _campaigns(k):
    active = {}
    for x in _pages(k, k.hb.katildigim_kampanyalar, 'umbrellaCampaigns'):
        if x.get('appliedCampaignStatus') == 'Ongoing' or _dt(x['endDateTime']) > datetime.now(_TR):
            active[str(x['id'])] = x
    choices = {}
    for x in _pages(k, k.hb.sepet_kampanyalari, 'umbrellaCampaigns'):
        kid = str(x.get('id') or '')
        if not kid or kid in choices:
            raise Block('HB kampanya kimliği tekrarlı veya eksik.')
        if kid not in active and _dt(x['endDateTime']) > datetime.now(_TR):
            choices[kid] = x
    return active, choices


def _sources(k):
    from src import kargo_fiyat, sql_master

    if not 0 <= time.time() - sql_master.SNAPSHOT_YOL.stat().st_mtime <= 5400:
        raise Block('FX stok kaydı 90 dakika içinde yenilenmemiş.')
    eng = k._kar_eng()
    if not eng:
        raise Block('Paket maliyetleri okunamadı.')
    floor = k.donem_ayar()
    return eng, k._kod_barkod_harita(), sql_master, kargo_fiyat, max(Decimal(100), _num(floor['min_kar_tl'])), _num(floor['min_kar_yuzde'])


def _candidate(row, src, discount):
    eng, codes, sql, freight, floor, pct = src
    code = str(row.get('merchantSku') or '').strip().upper()
    sku = row.get('hbSku')
    if not code or not sku or not row.get('listingId') or not row.get('productName'):
        raise Block('Ürün kimliği eksik')
    if row.get('isSalable') is not True or not row.get('stock'):
        raise Block('Satışa kapalı')
    barcode = codes.get(code)
    if not barcode:
        raise Block('MASTER barkodu yok')
    cost, meta = eng.base_cost(barcode, 1)
    if str(meta.get('kod') or '').strip().upper() != code or not meta.get('eski_kod'):
        raise Block('MASTER kodu eşleşmedi')
    unit = _num(cost, _CENT)
    pack = _num(meta.get('pack_qty'), 1)
    fx = sql.urun_bul(meta['eski_kod'])
    if not fx or _num(fx.get('stok')) < pack or _num(row['stock']) < 1 or pack % 1:
        raise Block('FX veya HB stoku yetersiz')
    shipping, desi, source = freight.kargo_katalog('hb', [barcode, code])
    if source != 'desi' or not desi or _num(desi) <= 0:
        raise Block('Sipariş desisi doğrulanamadı')
    shipping = max(_num(shipping, _CENT), _num(freight.hb_firma_fiyati('Sürat Kargo', desi), _CENT))
    cap = min(_num(row.get('maxPrice'), _CENT), _num(row.get('price'), _CENT)).quantize(_CENT, rounding=ROUND_FLOOR)
    fee = _num(row.get('commission'), _CENT)
    return dict(sku=sku, lid=row['listingId'], code=code, barcode=str(barcode), title=row['productName'],
                cost=unit, shipping=shipping, fee=fee, listed=_num(row['price']), price=cap,
                discount=discount, minimum=max(floor, cap*pct/100), pack=int(pack))


def _profit(c, fee):

    profit = (c['price'] * (78-max(fee, c['fee'])-c['discount']) / 100
              - c['cost'] - c['shipping']).quantize(_CENT, rounding=ROUND_FLOOR)
    if profit < c['minimum']:
        raise Block('Kâr eşiği altı')
    return profit


def _catalog(k):
    by_sku = {}
    def read(*args):
        page = k.hb.urun_listesi(*args)
        for row in page.get('listings', []):
            by_sku[row['sku']] = row
        return page
    live = k.hb_netto_katalog.katalog(read, k.hb_duraklatildi_mi)
    return {v['sku']: (v, by_sku[v['sku']]) for v in live}


def _identity(c, listing):
    if not listing:
        raise Block('Güncel HB ilanı bulunamadı')
    v, raw = listing
    barcodes = (raw.get('product') or {}).get('barcodes') or []
    if (v['kod'] != c['code'] or v['listingId'] != c['lid'] or not v['aktif']
            or c['barcode'] not in {str(x) for x in barcodes} or _num(v['stok']) < 1
            or _num(v['fiyat']) != c['listed'] or any(raw.get(key) for key in ('isLocked','isFrozen','isSuspended'))):
        raise Block('Canlı barkod, kod, fiyat veya stok eşleşmedi')
    profit = _profit(c, _num(v['komisyon'], _CENT))
    return dict(code=c['code'], title=c['title'], sku=c['sku'], barcode=c['barcode'],
                price=float(c['price']), profit=float(profit), pack=c['pack'])


def _conflicts(k, kid, products, begin, end):
    from src.hb_netto_panel import Panel

    _check(k)
    start, stop = begin.isoformat(), end.isoformat()
    busy = set(Panel(root=k.ROOT).kupon_kapsami(start, stop))
    dbpath = k.ROOT / 'data' / 'hb_netto.sqlite3'
    if dbpath.exists():
        with closing(sqlite3.connect(dbpath.resolve().as_uri()+'?mode=ro', uri=True)) as db:
            for row in db.execute("SELECT kapsam FROM hb_netto_kayit WHERE deneme=0 AND durum!='reddedildi' AND bas<? AND bit>?",
                                  ((end+timedelta(minutes=5)).isoformat(), (begin-timedelta(minutes=5)).isoformat())):
                busy.update(json.loads(row[0]))
    busy.update(k._hb_on_kontrol_yerel(kid, list(products)))
    ids = [dict(sku=sku, listingId=c['lid']) for sku,c in products.items() if sku not in busy]
    busy.update(k.hb_netto_katalog.kampanyadaki_skular(
        ids, start, stop, sepet_getir=k.hb.uygulanan_kampanya_idleri,
        teklif_getir=k._hb_netto_teklifleri, duraklatildi=k.hb_duraklatildi_mi))
    return busy


def _base(x):
    return dict(id='hb-'+str(x['id']), pz='HB', code='HB', title=x['campaignName'],
                action='Sepet kampanyasına katıl', detail='', price=None, profit=None,
                canApply=False, reason='', status='Engellendi', products=[], budgetRequired=True)


def _proposal(k, x, src, cache):
    kid = str(x['id'])
    item = _base(x)
    begin, end = _dt(x['startDateTime']), _dt(x['endDateTime'])
    award = x['award']
    discount = _num(award['discount'], _CENT)
    if end <= max(begin, datetime.now(_TR)) or award['discountType'] != 'DiscountRate' or discount >= 100:
        raise Block('Tarih veya indirim biçimi doğrulanamadı.')
    rows = _pages(k, lambda p, n: k.hb.sepet_kampanya_urunler(kid, p, n), 'searchApplicableListingsOutputs')
    counts = Counter()
    proposals, approved = {}, {}
    if any(len({r.get(key) for r in rows}) != len(rows) for key in ('listingId','hbSku')):
        raise Block('Aynı ürün birden fazla kez döndü.')
    if len(rows) == 1:
        item['code'] = str(rows[0].get('merchantSku') or 'HB')
    for row in rows:
        try:
            c = _candidate(row, src, discount)
            _profit(c, c['fee'])
            proposals[c['sku']] = c
        except Block as exc:
            counts[str(exc)] += 1
    if proposals:
        if 'catalog' not in cache:
            cache['catalog'] = _catalog(k)
        for sku, c in proposals.items():
            try:
                approved[sku] = _identity(c, cache['catalog'].get(sku))
            except Block as exc:
                counts[str(exc)] += 1
    if approved:
        conflicts = _conflicts(k, kid, {s:proposals[s] for s in approved}, begin, end)
        for sku in conflicts.intersection(approved):
            del approved[sku]
            counts['Başka kampanya veya kupon'] += 1
    products = [approved[s] for s in sorted(approved)]
    reasons = ', '.join(f'{name} ({count})' for name,count in counts.most_common())
    detail = f'{begin:%d.%m.%Y %H:%M} – {end:%d.%m.%Y %H:%M} · %{discount} · {len(products)}/{len(rows)} ürün uygun'
    if not products:
        return dict(item, detail=detail, reason=reasons or 'Uygun ürün yok.')
    detail += ' · Tek seferlik katılım. Bu ürünler birlikte gönderilir. Sonradan ekleme yapılamaz.'
    if reasons:
        detail += ' Ayrılanlar — '+reasons
    return dict(item, code=products[0]['code'] if len(products)==1 else f'{len(products)} ürün',
                profit=min(p['profit'] for p in products), price=products[0]['price'] if len(products)==1 else None,
                status='Onay bekliyor', detail=detail, products=products, canApply=True,
                _terms=[begin.isoformat(), end.isoformat(), award, x.get('budgetOwner'), x.get('conditionAmount'),
                        x.get('rules'), x.get('commissionInfo'), x.get('type')],
                _ids=[proposals[p['sku']]['lid'] for p in products])


def scan(k):
    try:
        active, choices = _campaigns(k)
        if not choices:
            return [], f'{len(active)} kayıtlı kampanya, yeni açık sepet kampanyası yok.'
        src = _sources(k)
    except Block as exc:
        return [], str(exc)
    except Exception:
        return [], 'HB kampanyaları veya maliyet havuzu okunamadı. Tekrar kontrol edin.'
    items, cache = [], {}
    for x in choices.values():
        try:
            items.append(_proposal(k, x, src, cache))
        except Block as exc:
            items.append(dict(_base(x), reason=str(exc)))
        except Exception:
            items.append(dict(_base(x), reason='HB ürün, kupon veya çakışma kontrolü eksik.'))
    ready = sum(i['canApply'] for i in items)
    return items, f'{len(active)} kayıtlı kampanya, {len(choices)} yeni kampanya, {ready} katılım önerisi.'


def _verified(k, kid, expected):
    active, _ = _campaigns(k)
    if kid not in active or active[kid].get('appliedCampaignStatus') in ('Finished','Cancelled','Canceled'):
        return False
    rows = _pages(k, lambda p, n: k.hb.katildigim_urunler(kid, p, n), 'listings')
    received = {}
    for row in rows:
        price = row.get('appliedPrice')
        if isinstance(price, dict):
            price = price.get('amount')
        received[row.get('hbSku')] = (row.get('merchantSku'), _num(price, _CENT))
    return len(rows)==len(expected) and received==expected


def apply(k, item):
    if not item.get('canApply') or item.get('pz') != 'HB':
        return 'Engellendi', 'Uygulanabilir bir HB teklifi seçin.'
    budget = item.get('_approvedBudget')
    if type(budget) not in (int, float) or not 1 <= budget <= 1_000_000 or int(budget) != budget:
        return 'Engellendi', 'Kampanya bütçesini tam TL olarak girin.'
    kid = item['id'].removeprefix('hb-')
    with _lock:
        try:
            active, choices = _campaigns(k)
            if kid in active or kid not in choices:
                raise Block('Kampanya zaten kayıtlı veya teklife kapandı.')
            fresh = _proposal(k, choices[kid], _sources(k), {})
            if not fresh['canApply'] or any(item.get(key)!=fresh[key] for key in
                                            ('id','title','products','_terms','_ids')):
                raise Block('HB ürünleri, kâr veya koşullar değişti. Tekrar kontrol edin.')
            prices = {p['sku']: p['price'] for p in fresh['products']}
            expected = {p['sku']: (p['code'], _num(p['price'])) for p in fresh['products']}
            _check(k)
        except Block as exc:
            return 'Engellendi', str(exc)
        except Exception:
            return 'Engellendi', 'HB katılım koşulları tekrar doğrulanamadı.'

        rejected = False
        try:
            r = k.hb.sepet_kampanya_katil(kid, int(budget), prices)
            rejected = isinstance(r, dict) and r.get('success') is False
        except Exception as exc:
            rejected = getattr(exc, 'status', None) in (400, 403, 422)
        try:
            if not _verified(k, kid, expected):
                if rejected:
                    return 'Reddedildi', 'HB katılımı reddetti. Kayıtlı ürünler panelden kontrol edilmeli.'
                return 'Kontrol gerekli', 'Gönderim yapıldı. HB’de ürün ve fiyat kümesi doğrulanamadı. Tekrar gönderilmedi.'
        except Exception:
            return 'Kontrol gerekli', 'Gönderim sonucunu HB panelinden doğrulayın. Tekrar gönderilmedi.'
        try:
            k.kmp_kayit_ekle('hb', list(prices), kid, 'HB SEPET KAMPANYASI')
            k._hb_katilim_isle(kid, prices)
            k._hb_yerel_katilim_isle(kid, prices, fresh['title'])
            k._hb_kampanya_sonrasi_tazele([kid])
        except Exception:
            return 'Kontrol gerekli', 'HB katılımı doğrulandı. Kokpit kaydı eksik, tekrar göndermeyin.'
        return 'Doğrulandı', f'HB panelinde {len(prices)} ürün ve fiyatı doğrulandı. Gönderilen bütçe {int(budget)} TL.'
