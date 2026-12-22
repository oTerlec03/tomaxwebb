from contextlib import contextmanager
import time
from urllib.parse import urlencode, urlsplit

from playwright.sync_api import sync_playwright


SITE = "https://www.trendyol.com"
YORUMLAR = ("https://apigw.trendyol.com/discovery-storefront-trproductgw-service/"
            "api/review-read/product-reviews/detailed")
ARAMA = r"""async yol => {
    const r = await fetch(yol, {credentials:'include', signal:AbortSignal.timeout(15000)});
    if (!r.ok) return {http:r.status};
    const d = new DOMParser().parseFromString(await r.text(), 'text/html');
    const out = new Map();
    for (const a of d.querySelectorAll('a[href*="-p-"]')) {
        const u = new URL(a.getAttribute('href'), location.origin);
        const m = /^\/([\w-]+)\/[^/]*-p-(\d+)$/.exec(u.pathname);
        if (!m || u.origin !== location.origin || out.has(m[2])) continue;
        const img = a.querySelector('img');
        const text = a.textContent.replace(/\s+/g,' ').trim();
        const title = a.querySelector('h2,h3')?.textContent || img?.alt || a.title || text;
        if (title.trim()) out.set(m[2], {contentId:Number(m[2]), marka_slug:m[1],
            merchantId:Number(u.searchParams.get('merchantId') || 0), url:u.origin + u.pathname,
            metin:title.trim().slice(0,350), img:img?.getAttribute('src') || '',
            fiyat:text.match(/([\d.]+,\d{2}|[\d.]+)\s*TL/g)?.at(-1) || ''});
    }
    return {kartlar:[...out.values()]};
}"""
DETAY = r"""async ({yol, yorum}) => {
    const get = (url) => fetch(url, {credentials:'include', signal:AbortSignal.timeout(15000)});
    const r = await get(yol);
    if (!r.ok) return {http:r.status};
    const d = new DOMParser().parseFromString(await r.text(), 'text/html');
    function props(ad) {
        const isaret = 'window["'+ad+'"]=';
        const script = [...d.scripts].find(s=>s.textContent.includes(isaret));
        if (!script) return {};
        try { return JSON.parse(script.textContent.split(isaret)[1].trim().replace(/;\s*$/,'')); }
        catch { return {}; }
    }
    const p = props('__envoy__SHARED_PROPS').product;
    if (!p?.merchantListing) return {okunamadi:true};
    const ml = p.merchantListing, m = ml.merchant || {};
    const variant = ml.winnerVariant || ml.variants?.[0] || {};
    const fiyat = variant.price?.discountedPrice?.value ?? variant.price?.sellingPrice?.value ?? null;
    const diger = (ml.otherMerchants || []).filter(x=>x.id && x.inStock !== false);
    const saticilar = [m,...diger].filter(x=>x.id && x.inStock !== false)
        .map(x=>({id:Number(x.id),ad:x.name || String(x.id)}));
    const ozellik = (p.attributes || []).slice(0,40).map(x=>[x.key?.name,x.value?.name]);
    const gorseller = (p.images || []).map(x=>typeof x==='string'?x:x?.url).filter(Boolean).slice(0,5);
    const gorselYolu = (url) => {
        try { return new URL(url, 'https://cdn.dsmcdn.com').pathname.replace(/^\/mnresize\/[^/]+\/[^/]+\//, '/'); }
        catch { return ''; }
    };
    const ilkGorselYolu = gorselYolu(gorseller[0] || '');
    const img = [...d.querySelectorAll('link[as="image"][href], img[src]')]
        .map(e=>e.getAttribute('href') || e.getAttribute('src'))
        .find(src=>src?.includes('/mnresize/620/920/') && gorselYolu(src)===ilkGorselYolu);
    const dd = props('__envoy_product-detail__PROPS');
    const aciklama = [p.description,dd.description,dd.product?.description].find(x=>typeof x==='string') || '';
    const yorumlar = [];
    let yorumOkundu = true;
    const azami = p.brand?.name?.toLowerCase() === 'tomax' ? 6 : 2;
    for (let page=0; page<azami; page++) {
        try {
            const yr = await get(yorum + '&page=' + page);
            if (!yr.ok) { yorumOkundu=false; break; }
            const res = (await yr.json()).result;
            if (!Array.isArray(res?.reviews)) { yorumOkundu=false; break; }
            for (const x of res.reviews) {
                if (!x.comment || !x.seller?.id) continue;
                yorumlar.push({sid:Number(x.seller.id), tarih:x.createdAt?new Date(x.createdAt).toISOString().slice(0,10):null,
                    metin:x.comment.slice(0,750), puan:x.rate, gorsel:x.mediaFiles?.[0]?.url});
            }
            if (res.reviews.length < 50 || (res.summary?.totalPages && page+1 >= res.summary.totalPages)) break;
            await new Promise(r=>setTimeout(r,400));
        } catch { yorumOkundu=false; break; }
    }
    return {ad:p.name, urunKodu:p.productCode, marka:p.brand?.name, kategori:p.category?.name,
        barkod:variant.barcode, ozellik, aciklama:aciklama.replace(/<[^>]*>/g,' ').slice(0,1400),
        anaSatici:m.id?{id:Number(m.id),ad:m.name || String(m.id)}:null,
        saticilar:p.inStock===false?[]:saticilar, fiyat, img, gorseller, yorumOkundu, yorumlar};
}"""


def _gorsel(deger):
    u = urlsplit(str(deger or ""))
    if u.scheme == "https" and u.hostname and u.hostname.endswith(".dsmcdn.com"):
        return u.geturl()
    if not u.scheme and not u.netloc and u.path.startswith("/ty"):
        return "https://cdn.dsmcdn.com" + u.geturl()
    return None


class Kaynak:
    def __init__(self, sayfa, panel):
        self.sayfa, self.panel = sayfa, panel

    def kartlar(self, sorgu, sayfa):
        yanit = self.sayfa.evaluate(ARAMA, "/sr?" + urlencode({"q": sorgu, "pi": sayfa}))
        time.sleep(.9)
        if yanit.get("http") == 404:
            return []
        if "http" in yanit:
            raise ValueError(f"Trendyol araması okunamadı (HTTP {yanit['http']}).")
        return [{**k, "img": _gorsel(k.get("img"))} for k in yanit["kartlar"]]

    def ilan(self, kart):
        cid = kart["contentId"]
        yanit = self.sayfa.evaluate(DETAY, {
            "yol": urlsplit(kart["url"]).path,
            "yorum": YORUMLAR + "?" + urlencode({"contentId": cid, "pageSize": 50, "channelId": 1}),
        })
        time.sleep(.7)
        if yanit.get("http") in (403, 429):
            raise ValueError(f"Trendyol ilan detayı okunamadı (HTTP {yanit['http']}).")
        if yanit.get("http") or yanit.get("okunamadi"):
            return None
        if not yanit["anaSatici"]:
            return None
        panel = self.panel.icerik_saticilari(cid)
        if not isinstance(panel, list):
            raise ValueError("Trendyol satıcı listesi doğrulanamadı.")
        guncel = {int(x["sellerId"]) for x in panel if x.get("sellerId")}
        yanit["saticilar"] = [x for x in yanit["saticilar"] if x["id"] in guncel]
        yanit["gorseller"] = [u for g in yanit["gorseller"] if (u := _gorsel(g))]
        yanit["img"] = _gorsel(yanit.get("img")) or kart.get("img") or next(iter(yanit["gorseller"]), None)
        if not yanit["gorseller"] and yanit["img"]:
            yanit["gorseller"].append(yanit["img"])
        for yorum in yanit["yorumlar"]:
            yorum["gorsel"] = _gorsel(yorum.get("gorsel"))
        yanit["yorumlar"] = [y for y in yanit["yorumlar"] if y["puan"] and y["puan"] <= 3][:30]
        return yanit


@contextmanager
def tarayici(panel):
    with sync_playwright() as p:
        chrome = p.chromium.connect_over_cdp("http://127.0.0.1:9222", timeout=8000)
        if not chrome.contexts:
            raise ValueError("Kokpit Chrome oturumu hazır değil.")
        sayfa = chrome.contexts[0].new_page()
        try:
            yanit = sayfa.goto(SITE + "/sr?q=tomax", wait_until="domcontentloaded", timeout=18000)
            if not yanit or not yanit.ok:
                raise ValueError(f"Trendyol araması açılamadı (HTTP {yanit.status if yanit else '?'}).")
            yield Kaynak(sayfa, panel)
        finally:
            sayfa.close()
