from functools import lru_cache
import json
import re
from urllib.parse import urlsplit

import httpx


class YanitBelirsiz(RuntimeError):
    pass


def urun_baglantisi(url, alanlar):
    try:
        u = urlsplit(str(url or ''))
        if (u.scheme == 'https' and u.hostname in alanlar and not u.username
                and not u.password and u.port is None and u.path not in ('', '/')):
            return u.geturl()
    except ValueError:
        return None
    return None


def trendyol_urun(q):
    url = urun_baglantisi(q.get('webUrl') or q.get('productUrl'), {'trendyol.com', 'www.trendyol.com'})
    if url:
        return url
    cid = str(q.get('contentId') or '')
    return f'https://www.trendyol.com/ty/ty-p-{cid}' if cid.isascii() and cid.isdigit() else None


@lru_cache(maxsize=4)
def _katalog_linkleri(yol, _mtime, pz):
    kayit = {}
    for satir in json.loads(yol.read_bytes()).get('urunler', []):
        if pz == 'ptt':
            key = str(satir.get('urunId') or '')
            slug = str(satir.get('urunUrl') or '').lstrip('/')
            host = 'www.pttavm.com'
            if not key or not slug.endswith('-p-'+key):
                continue
        else:
            urun = satir.get('matchedProduct') or {}
            key = str(satir.get('barcode') or '')
            slug = str(urun.get('slug') or '')
            host = 'www.idefix.com'
            if not key or key != str(urun.get('barcode') or ''):
                continue
        if not re.fullmatch(r'[\w-]+-p-[0-9]+', slug):
            continue
        url = f'https://{host}/{slug}'
        kayit[key] = url if kayit.get(key, url) == url else None
    return kayit


def katalog_urunleri(sorular, yol, pz):
    try:
        urls = _katalog_linkleri(yol, yol.stat().st_mtime_ns, pz)
    except (OSError, ValueError):
        return sorular
    alan = 'barkod' if pz == 'idf' else 'kod'
    return [dict(s, urunUrl=urls.get(str(s.get(alan) or ''))) for s in sorular]


def resmi_yanit(soru_id, cevap):
    from src.pazaryeri_yazici import yazici

    istemci = yazici('TY')
    yol = f'{istemci.taban}/qna/sellers/{istemci._sid}/questions/{soru_id}'
    with istemci._http as http:
        try:
            r = http.post(yol + '/answers', headers=istemci._basliklar(), json={'text': cevap}, timeout=18)
        except httpx.RequestError:
            if kaydedilmis_mi(http, yol, istemci._basliklar(), cevap):
                return
            raise YanitBelirsiz('Trendyol yanıtın kaydını doğrulamadı. Tekrar göndermeden önce yanıt durumunu kontrol edin.') from None
        if r.is_success:
            return
        if (r.status_code in (400, 409) or r.status_code >= 500) and kaydedilmis_mi(http, yol, istemci._basliklar(), cevap):
            return
        if r.status_code >= 500:
            raise YanitBelirsiz('Trendyol geçici hata döndürdü. Tekrar göndermeden önce yanıt durumunu kontrol edin.')
        raise RuntimeError(f'Trendyol yanıtı kabul etmedi (HTTP {r.status_code}). {hata_mesaji(r.text)}'.strip())


def kaydedilmis_mi(http, yol, basliklar, cevap):
    try:
        r = http.get(yol, headers=basliklar, timeout=7)
        if r.is_success:
            d = r.json()
            return str((d.get('answer') or {}).get('text') or '').strip() == cevap
    except (httpx.RequestError, ValueError):
        return False
    return False


def hata_mesaji(metin):
    try:
        d = json.loads(metin)
    except (ValueError, TypeError):
        return ''
    if not isinstance(d, dict):
        return ''
    errors = d.get('errors')
    ilk = errors[0] if isinstance(errors, list) and errors and isinstance(errors[0], dict) else {}
    return str(d.get('message') or ilk.get('message') or '')[:160]
