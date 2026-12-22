#!/usr/bin/env python3


import argparse, base64, json, sys
from pathlib import Path

AZAMI = 20 * 1024 * 1024
IMPORT_TURU = "OFFERS"
IMPORT_MODU = "NORMAL"

JS = r"""async ([ad, b64, uygula, mod, tur, kip]) => {
  const sayfa = await fetch('/mmp/shop/import', {credentials: 'include', redirect: 'manual'});
  if (sayfa.type === 'opaqueredirect' || sayfa.status !== 200)
    return {hata: 'Koçtaş oturumu kapalı (içe aktarma sayfası girişe yönlendiriyor)', durum: sayfa.status};
  const html = await sayfa.text();
  if (html.indexOf('id="loginForm"') >= 0) return {hata: 'Koçtaş oturumu kapalı (giriş formu geldi)'};
  const m = html.match(/<meta[^>]*name="_csrf"[^>]*content="([^"]+)"/) || html.match(/<meta[^>]*content="([^"]+)"[^>]*name="_csrf"/);
  const csrf = m ? m[1] : '';
  if (!csrf) return {hata: '_csrf bulunamadı (sayfa değişmiş olabilir)'};
  if (html.indexOf('id="shop-import-form"') < 0) return {hata: 'içe aktarma formu bulunamadı (sayfa değişmiş olabilir)'};
  if (mod === 'sonuc') {

    const g = await fetch('/mmp/shop/offer/import/history', {credentials: 'include', redirect: 'manual'});
    if (g.type === 'opaqueredirect' || g.status !== 200) return {hata: 'geçmiş sayfası açılamadı', durum: g.status};
    const gh = (await g.text()).replace(/<script[\s\S]*?<\/script>/gi, ' ').replace(/<style[\s\S]*?<\/style>/gi, ' ');
    const satirlar = [...gh.matchAll(/<tr[\s\S]*?<\/tr>/gi)].map(x => x[0].replace(/<[^>]+>/g, ' ').replace(/&[a-z#0-9]+;/gi, ' ').replace(/\s+/g, ' ').trim()).filter(Boolean);
    return {satirlar: satirlar.slice(0, 8)};
  }
  const secenekler = [...html.matchAll(/<option[^>]*value="([^"]*)"/g)].map(x => x[1]);
  if (!uygula) return {kuru: true, yetki: 'tamam', csrf: 'var', form: 'tamam', secenekler, tur, kip};
  if (!secenekler.includes(tur)) return {hata: `içe aktarma türü '${tur}' sayfada yok`, secenekler};
  const bayt = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
  const fd = new FormData();
  fd.append('_csrf', csrf);
  fd.append('file', new Blob([bayt], {type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}), ad);
  fd.append('shopImportType', tur);
  fd.append('importMode', kip);
  const r = await fetch('/mmp/shop/import/import/internal-api/upload?_csrf=' + encodeURIComponent(csrf),
                        {method: 'POST', body: fd, credentials: 'include', headers: {'X-Requested-With': 'XMLHttpRequest'}});
  const t = await r.text(); let j; try { j = JSON.parse(t); } catch (e) { j = {ham: t.slice(0, 400)}; }
  return {durum: r.status, govde: j};
}"""


def calistir(arg):
    from fs_panel_cdp import panel_baglan
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = panel_baglan(p)
        try:
            sayfa = next((pg for c in br.contexts for pg in c.pages
                          if str(pg.url or "").startswith("https://koctas.mirakl.net")), None)
            if sayfa is None:
                return {"hata": "açık Koçtaş panel sekmesi yok (koctas.mirakl.net)"}
            return sayfa.evaluate(JS, arg)
        finally:
            br.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dosya", nargs="?")
    ap.add_argument("--uygula", action="store_true")
    ap.add_argument("--sonuc", action="store_true")
    a = ap.parse_args()
    if a.sonuc:
        print(json.dumps(calistir(["", "", False, "sonuc", IMPORT_TURU, IMPORT_MODU]), ensure_ascii=False, indent=1)[:4000]); return 0
    if not a.dosya:
        ap.error("dosya gerekli")
    f = Path(a.dosya)
    if not f.exists() or f.suffix.lower() != ".xlsx":
        print("HATA: .xlsx yok:", f); return 2
    ham = f.read_bytes()
    if len(ham) > AZAMI:
        print("HATA: dosya çok büyük", len(ham)); return 2
    from koctas_mevcut_excel import mevcut_excel, mevcut_teklifler
    try:
        ham, atlanan = mevcut_excel(ham, mevcut_teklifler())
    except Exception as hata:
        print(json.dumps({"hata": f"Koçtaş mevcut teklifleri doğrulanamadı ({type(hata).__name__})."}, ensure_ascii=False))
        return 2
    s = calistir([f.name, base64.b64encode(ham).decode(), bool(a.uygula), "yukle", IMPORT_TURU, IMPORT_MODU])
    s = {"atlananTeklif": atlanan, **s}
    print(json.dumps(s, ensure_ascii=False, indent=1)[:4000])
    return 0 if "hata" not in s else 1


if __name__ == "__main__":
    sys.exit(main())
