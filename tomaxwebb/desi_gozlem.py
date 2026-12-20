"""Compare the most recent shipping volume reported by each marketplace."""

import math
import re
from datetime import datetime


_KANALLAR = {
    'TY': 'ty', 'HB': 'hb', 'N11': 'n11', 'PZ': 'pz', 'IDF': 'idf',
    'ID': 'idf', 'İD': 'idf', 'PTT': 'ptt', 'KT': 'kt',
}


def siparis_gozlemi(gozlem):
    """Accept a channel and a positive, finite order measurement."""
    if isinstance(gozlem.get('desi'), bool):
        return None
    no = str(gozlem.get('no') or '').strip()
    bildirilen = str(gozlem.get('pz') or '').strip().upper()
    if no.isascii() and no.isdigit():
        kanal = _KANALLAR.get(bildirilen or 'TY')
    else:
        onek, _, kimlik = no.upper().partition('-')
        kanal = _KANALLAR.get(onek) if re.fullmatch(r'[A-Z0-9][A-Z0-9-]*', kimlik) else None
        if bildirilen and _KANALLAR.get(bildirilen) != kanal:
            return None
    try:
        desi = float(gozlem.get('desi'))
    except (ValueError, TypeError, OverflowError):
        return None
    if not kanal or not math.isfinite(desi) or desi <= 0:
        return None
    return kanal, desi


def _tarih(gozlem, simdi):
    ts = gozlem.get('ts')
    if isinstance(ts, (float, int)) and math.isfinite(ts):
        return ts
    for yil in (simdi.year, simdi.year-1):
        try:
            t = datetime.strptime(f'{yil} {gozlem.get("t") or ""}', '%Y %d.%m %H:%M')
        except ValueError:
            continue
        if t <= simdi:
            return t.timestamp()
    return 0


def rapor(havuz, kimlik_coz):
    """Group by resolved ID, fall back to barcode on None, skip on False."""
    grup = {}
    simdi = datetime.now()
    for barkod, kayit in havuz.items():
        for g in kayit.get('desiler') or []:
            kaynak = siparis_gozlemi(g)
            if not kaynak:
                continue
            kanal, desi = kaynak
            kod = kimlik_coz(kanal, barkod)
            if kod is False:
                continue
            anahtar = ('kod', kod) if kod else ('barkod', barkod)
            urun = grup.setdefault(anahtar, {'barkod': barkod, 'kod': kod, 'son': {}, 'gozlemler': set()})
            urun['gozlemler'].add((kanal, g.get('no')))
            t = _tarih(g, simdi)
            son = urun['son'].get(kanal)
            if not son or t >= son[0]:
                urun['son'][kanal] = (t, {'desi': desi, 'siparis': g.get('no'), 'tarih': g.get('t')})

    cakisan, karsilastirilan = [], 0
    for urun in grup.values():
        son = {p: g[1] for p, g in urun['son'].items()}
        if len(son) < 2:
            continue
        karsilastirilan += 1
        pzler = {p: g['desi'] for p, g in son.items()}
        if len(set(pzler.values())) > 1:
            cakisan.append({'barkod': urun['barkod'], 'kod': urun['kod'], 'pzler': pzler,
                            'sonSiparisler': son, 'gozlem': len(urun['gozlemler'])})
    cakisan.sort(key=lambda x: (-x['gozlem'], str(x['kod'] or x['barkod'])))
    return {'toplam_urun': len(grup), 'karsilastirilan': karsilastirilan,
            'anlasan': karsilastirilan-len(cakisan), 'cakisan_adet': len(cakisan), 'cakisan': cakisan}
