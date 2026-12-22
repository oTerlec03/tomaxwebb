from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal, ROUND_FLOOR
import json
import threading

from .donem_motor_hb import Block, _CENT, _dt, _num, _sources, _TR

_lock = threading.Lock()


def _listings(i, url):
    rows, count = [], None
    for page in range(1, 201):
        try:
            response = i._mcapi_oku([url(page)])
        except (RuntimeError, OSError) as exc:
            raise Block('İdefix satıcı paneli okunamadı. Tarayıcı ve oturum bağlantısını kontrol edin.') from exc
        if len(response) != 1 or response[0]['s'] != 200:
            raise Block('İdefix panelinin oturumu veya liste erişimi kontrol edilmeli.')
        data = json.loads(response[0]['b'])
        total = data.get('totalCount')
        if (type(total) is not int or total < 0 or (count is not None and total != count)
                or data.get('currentPage') != page or not isinstance(data.get('items'), list)):
            raise Block('İdefix sayfaları tutarsız.')
        count = total
        rows.extend(data['items'])
        if len(rows) == count:
            return rows
        if not data['items'] or len(rows)>count:
            break
    raise Block('İdefix listesi yarım kaldı.')


def _flash(i, path):
    return _listings(i, lambda page: i._flash_sayfa_url('', i._vid(), path, page))


def _joined(i):
    return (_flash(i, '/accepted-products?transition=active')
            + _flash(i, '/accepted-products?transition=waiting'))


def _other(i):
    groups = _listings(i, lambda page: f'/pim/vendor/{i._vid()}/group-buy-offer/list?page={page}&pageSize=50')
    return {str(r['barcode']) for r in groups if r.get('state') not in
            ('finished', 'canceled', 'rejected', 'expired', 'cancelled')}


def _inventory(i, barcode):

    r = i.httpx.get(f'{i.BASE}/pim/catalog/{i._vid()}/inventory/list',
                    params={'barcode':barcode, 'page':1, 'limit':1000}, headers=i._H(), timeout=20)
    r.raise_for_status()
    data = r.json()
    items = data['items']
    if data.get('totalCount') != 1 or len(items)!=1 or str(items[0].get('barcode'))!=barcode:
        raise Block('İdefix envanterinde benzersiz eşleşme yok')
    return items[0]


def _master(k):
    match = defaultdict(set)
    for b, row in k._idf_master_idx()['mst'].items():
        for raw in (b, row.get('eski_barkod')):
            value = str(raw or '').strip().upper()
            if value:
                match[value.removeprefix('CLH')].add(str(b))
    if not match:
        raise Block('MASTER barkodları okunamadı.')
    return match


def _quote(i, u, period, src, index, live, occupied):
    eng, _, sql, freight, floor, pct = src
    barcode = str(u['barcode'])
    end, accept = _dt(period['endAt']), _dt(period['lastAcceptTime'])
    now = datetime.now(_TR)
    if period.get('isPassed') is not False or min(end, accept) <= now or _dt(period['startAt']) >= end:
        raise Block('Katılım saati geçti veya dönem belirsiz')
    if barcode in occupied or period.get('acceptedPrice') is not None:
        raise Block('Etkin veya bekleyen teklif var')
    if period.get('simulationDiscountPrice') is not None:
        raise Block('Ek indirim kontrolü gerekli')
    if type(period['id']) is not int or period['id'] <= 0 or not u.get('productId'):
        raise Block('Ürün veya dönem kimliği eksik')
    matches = index.get(barcode.upper().removeprefix('CLH'), set())
    if len(matches)!=1:
        raise Block('MASTER barkodu tekil eşleşmedi')
    bk = next(iter(matches))
    cost, meta = eng.base_cost(bk,1)
    cost = _num(cost, _CENT)
    code = meta.get('kod')
    old = meta.get('eski_kod')
    pack = _num(meta.get('pack_qty'),1)
    if not code or not old or pack % 1:
        raise Block('MASTER paket bilgisi eksik')
    valid = {str(v).upper() for v in (code, old, bk, barcode)}
    if str(u.get('stockCode') or '').upper() not in valid:
        raise Block('Flaş stok kodu eşleşmedi')
    fx = sql.urun_bul(old)
    if not fx or _num(fx.get('stok')) < pack or _num(u['inventoryQuantity']) < 1:
        raise Block('FX veya İdefix stoku yetersiz')
    ship, desi, source = freight.kargo_katalog('idf', [bk, barcode, code])
    if source != 'desi' or not desi or _num(desi) <= 0:
        raise Block('Sipariş desisi doğrulanamadı')
    ship = _num(ship, _CENT)
    fee = _num(u['commission']['percentage'], _CENT)
    price = _num(period['suggestedPrice'],_CENT)
    sale = _num(u['price'],_CENT)
    if price >= sale or price % _CENT:
        raise Block('Öneri fiyatı geçersiz')
    profit = (price * (78-fee)/100 - ship - cost).quantize(_CENT,rounding=ROUND_FLOOR)
    if profit < max(floor, price*pct/100):
        raise Block('Kâr eşiği altı')
    if barcode not in live:
        live[barcode] = _inventory(i, barcode)
    listing = live[barcode]
    if (listing.get('active') is not True or listing.get('isZoneSale') is not False
            or _num(listing['price']) != sale or _num(listing['inventoryQuantity']) < 1
            or str(listing['stockCode']).upper() not in valid):
        raise Block('Canlı fiyat, stok, satış durumu veya kod değişti')
    start = _dt(period['startAt'])
    detail = (f'{barcode} · {int(pack)} adet · {start:%d.%m.%Y %H:%M} – {end:%d.%m.%Y %H:%M}'
              f' · Son kabul {accept:%d.%m %H:%M} · Mevcut {sale} TL · Komisyon %{fee} · Kargo {ship} TL')
    return dict(id=f"idf-{period['id']}",pz='IDF',code=code,title=u['title'],action=f"{period['title']} teklifine katıl",
                detail=detail,price=float(price),profit=float(profit),canApply=True,reason='',status='Onay bekliyor',
                _barcode=barcode,_product=u['productId'],_period=period['id'],_start=period['startAt'],
                _end=period['endAt'],_deadline=period['lastAcceptTime'],_cost=str(cost))


def _scan(k, only=None):
    i = k.idf
    rows = _flash(i, '/products')
    joined = _joined(i)
    occupied = {str(u['barcode']) for u in joined}
    if not rows:
        return [], f'Yeni teklif yok. {len(joined)} etkin veya bekleyen flaş kaydı var.'
    src, index = _sources(k), _master(k)
    seen, live, options, reasons = set(), {}, {}, Counter()
    blocked, periods = defaultdict(Counter), {}
    for u in rows:
        barcode = str(u['barcode'])
        if only and barcode!=only:
            continue
        if not barcode or not u.get('periodInfo'):
            raise Block('Flaş dönem listesi eksik.')
        for p in u['periodInfo']:
            if not p.get('id') or p['id'] in seen:
                raise Block('Flaş teklif kimliği tekrarlı veya eksik.')
            seen.add(p['id'])
            try:
                item = _quote(i, u, p, src, index, live, occupied)
            except Block as exc:
                reasons[str(exc)] += 1
                blocked[barcode][str(exc)] += 1
                periods[barcode] = u
                continue
            prev = options.get(barcode)
            if prev is None or item['profit']>prev['profit'] or (
                    item['profit']==prev['profit'] and item['_deadline']<prev['_deadline']):
                options[barcode] = item
    if options:
        for b in _other(i).intersection(options):
            del options[b]
            reasons['Grup Alışverişi teklifi'] += 1
            blocked[b]['Grup Alışverişi teklifi'] += 1
            periods[b] = next(r for r in rows if str(r['barcode']) == b)
    summary = (f'{len({r["barcode"] for r in rows})} barkod, {len(seen)} dönem teklifi. '
               f'{len(joined)} etkin veya bekleyen kayıt. {len(options)} uygun ürün.')
    if reasons:
        summary += ' Ayrılan teklifler — ' + ', '.join(f'{reason} ({n})' for reason,n in reasons.most_common())
    ready = sorted(options.values(),key=lambda r:(r['_deadline'],r['code']))

    for barcode, why in blocked.items():
        if barcode in options:
            continue
        u = periods[barcode]
        ready.append(dict(id='idf-check-'+barcode, pz='IDF', code=str(u.get('stockCode') or barcode),
                          title=str(u.get('title') or barcode), action='Flaş tekliflerini incele',
                          detail=f"{barcode} · {len(u['periodInfo'])} dönem · Mevcut fiyat {u.get('price', '—')} TL",
                          price=None, profit=None, canApply=False, status='İnceleme',
                          reason=', '.join(f'{reason} ({n})' for reason,n in why.most_common())))
    return ready, summary


def scan(k):
    try:
        return _scan(k)
    except Block as exc:
        return [], str(exc)
    except Exception:
        return [], 'İdefix kampanya, envanter veya kâr kontrolü tamamlanamadı.'


def apply(k, item):
    with _lock:
        try:
            if item.get('pz')!='IDF' or not item.get('canApply') or not item.get('_barcode'):
                raise Block('Öneri uygulanabilir değil.')
            rows, _ = _scan(k, item['_barcode'])
            if len(rows)!=1 or not rows[0].get('canApply') or any(item.get(a)!=b for a,b in rows[0].items() if a not in ('status','reason')):
                raise Block('İdefix fiyatı, teklif veya uygunluk değişti. Yeniden kontrol edin.')
            fresh = rows[0]
        except Block as exc:
            return 'Engellendi', str(exc)
        except Exception:
            return 'Engellendi', 'İdefix teklifi yeniden doğrulanamadı.'
        try:
            result = k.idf.flash_katil(str(fresh['_period']), fresh['price'])
        except Exception:
            result = {}
        try:
            for row in _joined(k.idf):
                if str(row['barcode'])!=fresh['_barcode'] or row['productId']!=fresh['_product']:
                    continue
                for period in row['periodInfo']:
                    if (period['id']==fresh['_period'] and period['startAt']==fresh['_start']
                            and period['endAt']==fresh['_end']
                            and _num(period.get('acceptedPrice'))==_num(fresh['price'])):
                        k._IDF_FLASH_KMP_CACHE['z']=0.0
                        with k._MASA_TABLO_KILIT:
                            k._MASA_TABLO_CACHE['anahtar']=None
                        k._idf_flash_tazele_baslat()
                        return 'Doğrulandı', 'İdefix panelinde ürün, dönem ve kabul fiyatı doğrulandı.'
            if str((result or {}).get('hata','')).startswith(('HTTP 400:', 'HTTP 403:', 'HTTP 422:')):
                return 'Reddedildi', 'İdefix bu teklifi reddetti.'
        except Exception:
            return 'Kontrol gerekli', 'Gönderim sonrası İdefix panel teyidi eksik. Tekrar gönderilmedi.'
        return 'Kontrol gerekli', 'İdefix etkin ve bekleyen kayıtlarında fiyat doğrulanmadı. Tekrar gönderilmedi.'
