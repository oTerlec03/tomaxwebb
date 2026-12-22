#!/usr/bin/env python3


import argparse, base64, json, sys
from pathlib import Path

LAPI = "https://listing-api.hepsiburada.com"
YOL = {"stok": "/inventory-uploads/stock-uploads", "fiyat": "/inventory-uploads/price-uploads"}
AZAMI = 10 * 1024 * 1024

JS = r"""async ([lapi, yol, ad, b64, uygula, mod, uid, taze]) => {
  const ck = (n) => (document.cookie.match(new RegExp('(?:^|; )' + n + '=([^;]*)')) || [])[1] || '';
  const mid = decodeURIComponent(ck('merchantId'));
  const tok = localStorage.getItem('token:listingservice') || '';
  if (!mid) return {hata: 'merchantId çerezi yok'};
  const basliklar = (v) => ({Authorization: v, Accept: 'application/json'});

  const aday = [];
  if (taze) aday.push(['taze', taze]);
  if (tok) { const y = /^token /i.test(tok) || /^eyJ/.test(tok) ? tok : 'Token ' + tok; if (!aday.some(x => x[1] === y)) aday.push(['panel', y]); }
  if (!aday.length) return {hata: "listing anahtarı yok — taze anahtar alınamadı ve panelde token:listingservice yok (HB oturumu düşmüş olabilir)"};

  let H = null, gecmis = null, denemeler = [], kaynak = null;
  for (const [k, a] of aday) {
    const r = await fetch(`${lapi}/inventory-uploads/merchantid/${mid}?offset=0&limit=20&type=InventoryUpload`, {headers: basliklar(a)});
    denemeler.push(k + ':' + r.status);
    if (r.ok) { H = basliklar(a); kaynak = k; const t = await r.text(); try { gecmis = JSON.parse(t); } catch (e) { gecmis = {ham: t.slice(0, 300)}; } break; }
  }
  if (!H) return {hata: 'HB yetkisi doğrulanamadı (' + denemeler.join(', ') + ') — HB oturumu düşmüş olabilir', denemeler};
  const kisalt = (g) => { const l = Array.isArray(g) ? g : (g && (g.data || g.items || g.uploads)) || []; return Array.isArray(l) ? l.slice(0, 5) : g; };
  if (mod === 'sonuc') {
    if (uid) { const r = await fetch(`${lapi}/inventory-uploads/id/${uid}`, {headers: H}); return {durum: r.status, govde: await r.json().catch(() => ({}))}; }
    return {son5: kisalt(gecmis)};
  }
  if (!uygula) return {kuru: true, yetki: 'tamam', anahtar: kaynak, merchantId_uzunluk: mid.length, son5: kisalt(gecmis)};
  const bayt = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
  const fd = new FormData();
  fd.append('merchantId', mid);
  fd.append('file', new Blob([bayt], {type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}), ad);
  const r = await fetch(lapi + yol, {method: 'POST', headers: {Authorization: H.Authorization, Accept: 'application/json'}, body: fd});
  const t = await r.text(); let j; try { j = JSON.parse(t); } catch (e) { j = {ham: t.slice(0, 500)}; }
  return {durum: r.status, govde: j, anahtar: kaynak};
}"""


def taze_anahtar():

    try:
        kok = str(Path(__file__).resolve().parent.parent)
        if kok not in sys.path:
            sys.path.insert(0, kok)
        from src import hepsiburada_api as hb
        v = hb._listing_token(force=True) or ""
        return v, ("taze" if v else "taze anahtar alınamadı")
    except Exception as e:
        return "", "taze anahtar alınamadı: " + str(e)[:160]


def calistir(arg):
    from fs_panel_cdp import panel_baglan
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = panel_baglan(p)
        try:
            sayfa = next((pg for c in br.contexts for pg in c.pages
                          if "merchant.hepsiburada.com" in (pg.url or "") and "login" not in (pg.url or "")), None)
            if sayfa is None:
                return {"hata": "açık Hepsiburada panel sekmesi yok (merchant.hepsiburada.com)"}
            return sayfa.evaluate(JS, arg)
        finally:
            br.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dosya", nargs="?")
    ap.add_argument("--tur", choices=["stok", "fiyat"])
    ap.add_argument("--uygula", action="store_true")
    ap.add_argument("--sonuc", action="store_true")
    ap.add_argument("--id", default="")
    a = ap.parse_args()
    if a.sonuc:
        taze, _not = taze_anahtar()
        print(json.dumps(calistir([LAPI, "", "", "", False, "sonuc", a.id, taze]), ensure_ascii=False, indent=1)[:4000]); return 0
    if not a.dosya or not a.tur:
        ap.error("dosya ve --tur gerekli")
    f = Path(a.dosya)
    if not f.exists() or f.suffix.lower() != ".xlsx":
        print("HATA: .xlsx yok:", f); return 2
    ham = f.read_bytes()
    if len(ham) > AZAMI:
        print("HATA: dosya çok büyük", len(ham)); return 2
    taze, taze_not = taze_anahtar()
    s = calistir([LAPI, YOL[a.tur], f.name, base64.b64encode(ham).decode(), bool(a.uygula), "yukle", "", taze])
    if isinstance(s, dict) and not taze:
        s["tazeAnahtar"] = taze_not
    print(json.dumps(s, ensure_ascii=False, indent=1)[:4000])
    return 0 if "hata" not in s else 1


if __name__ == "__main__":
    sys.exit(main())
