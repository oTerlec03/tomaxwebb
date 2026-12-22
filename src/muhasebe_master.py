from collections import defaultdict
from functools import lru_cache
import json
import re
from threading import Lock

import openpyxl

from src.paket import paket_bilgisi


KANALLAR = {
    '': 'trendyol', 'ty': 'trendyol', 'hb': 'hepsiburada', 'pz': 'pazarama',
    'id': 'idefix', 'idf': 'idefix', 'kt': 'koctas', 'koc': 'koctas', 'pttavm': 'ptt',
}
_DIZIN_KILIT = Lock()


def _kimlik(deger):
    return str(deger or '').strip().upper()


def _eski_kimlik(kod):
    return re.sub(r'^CLH-?', '', kod)


def _paket_ici(ad):
    duzine = re.search(r'\(\s*(\d+)\s*d[üu]zine\s*\)', ad, re.I)
    karar = paket_bilgisi(ad)
    if karar['birim'] == 'adet' and karar['n'] > 1:
        return karar['n']
    return max(1, int(duzine[1]) * 12) if duzine else 1


def _oku(dosya, kanallar, genel):
    kitap = openpyxl.load_workbook(dosya, read_only=True, data_only=True)
    try:
        for sayfa in kitap:
            rows = sayfa.iter_rows(max_col=16, values_only=True)
            baslik = next(rows, ())
            gereken = ('KOD', 'BARKOD', 'ESKİ KOD', 'ESKİ BARKOD', 'Ürün Adı')
            if not all(ad in baslik for ad in gereken):
                continue
            sutun = tuple(baslik.index(ad) for ad in gereken)
            kanal = kanallar[sayfa.title.strip().lower()]
            for row in rows:
                kod, barkod, eski, eski_barkod = map(_kimlik, (row[i] for i in sutun[:4]))
                ad = str(row[sutun[4]] or '').strip()
                if not kod or not ad:
                    continue
                eski_goster = _eski_kimlik(eski)
                urun = (kod, eski_goster, _paket_ici(ad))
                for anahtar in {kod, barkod, eski, eski_goster, eski_barkod, _eski_kimlik(eski_barkod)} - {''}:
                    kanal[anahtar].add(urun)
                    genel[anahtar].add(urun)
    finally:
        kitap.close()


@lru_cache(maxsize=2)
def _dizin(imza, alias_imza):
    kanallar, genel = defaultdict(lambda: defaultdict(set)), defaultdict(set)
    ek_kanallar, ek_genel = defaultdict(lambda: defaultdict(set)), defaultdict(set)
    for i, (dosya, damga) in enumerate(imza):
        if damga is not None:
            _oku(dosya, kanallar if i == 0 else ek_kanallar, genel if i == 0 else ek_genel)
    alias_yolu, alias_damga = alias_imza
    if alias_damga is not None:
        trendyol = kanallar['trendyol']
        aliaslar = json.loads(alias_yolu.read_text(encoding='utf-8'))
        for kod, barkod in aliaslar.items():
            if barkod:
                anahtar = _kimlik(kod)
                trendyol[_kimlik(barkod)] = {u for u in trendyol.get(anahtar, ()) if u[0] == anahtar}
    return kanallar, genel, ek_kanallar, ek_genel


def _veri(dosya):
    try:
        return dosya, dosya.stat().st_mtime_ns
    except FileNotFoundError:
        return dosya, None


def _eslestir(anahtarlar, dizinler):


    for dizin in dizinler:
        kumeler = [dizin[a] for a in anahtarlar if a in dizin]
        if not kumeler:
            continue
        ortak = set.intersection(*kumeler)
        if len(ortak) != 1:
            return None
        kod, eski, paket = next(iter(ortak))
        return {'kod': kod, 'eskiKod': eski, 'paketAdedi': paket}
    return None


def desi_kimlik_cozucu(master, ek, trendyol_alias):

    with _DIZIN_KILIT:
        kanallar, genel, ek_kanallar, ek_genel = _dizin((_veri(master), _veri(ek)), _veri(trendyol_alias))

    def coz(pz, barkod):
        kanal = KANALLAR.get(pz, pz)
        dizinler = (kanallar.get(kanal, {}), genel, ek_kanallar.get(kanal, {}), ek_genel)
        anahtar = _kimlik(barkod)
        urun = _eslestir({anahtar}, dizinler)
        if urun is not None:
            return urun['kod']
        return False if any(anahtar in d for d in dizinler) else None

    return coz


def zenginlestir(siparisler, master, ek, trendyol_alias):
    with _DIZIN_KILIT:
        kanallar, genel, ek_kanallar, ek_genel = _dizin((_veri(master), _veri(ek)), _veri(trendyol_alias))
    sonuc = []
    for siparis in siparisler:
        pz = str(siparis.get('pz') or '').strip().lower()
        kanal = KANALLAR.get(pz, pz)
        dizinler = (kanallar.get(kanal, {}), genel, ek_kanallar.get(kanal, {}), ek_genel)
        satirlar = []
        for satir in siparis.get('satirlar') or []:


            keys = {_kimlik(satir.get(alan)) for alan in ('barkod', 'muhasebeStokKodu')} - {''}
            satirlar.append({**satir, 'muhasebeMaster': _eslestir(keys, dizinler)})
        sonuc.append({**siparis, 'satirlar': satirlar})
    return sonuc
