#!/usr/bin/env python3


import argparse, base64, json, sys
from pathlib import Path

BFF = "https://merchant-bff.pttavm.com/api/v1"
AZAMI = 20 * 1024 * 1024

JS = r"""async ([bff, ad, b64, uygula, mod]) => {
  const j = async (r) => { const t = await r.text(); try { return JSON.parse(t); } catch (e) { return {ham: t.slice(0, 400)}; } };
  const rc = await fetch(`${bff}/csrf-token`, {credentials: 'include'});
  const cj = await j(rc);
  let csrf = '';
  const bul = (o, d) => { if (csrf || !o || d > 3) return; if (typeof o === 'string') { if (o.length > 10 && !/\s/.test(o)) csrf = o; return; }
    if (typeof o === 'object') for (const v of Object.values(o)) bul(v, d + 1); };
  bul(cj, 0);
  if (!csrf) return {hata: 'csrf token alınamadı — PTT paneline giriş yapılmamış olabilir', durum: rc.status, govde: cj};
  const H = {'x-csrf-token': csrf, Accept: 'application/json'};
  const kuyruk = async () => { const r = await fetch(`${bff}/queues/progress?page=1&limit=10`, {headers: H, credentials: 'include'}); return {durum: r.status, govde: await j(r)}; };
  if (mod === 'sonuc') return {kuyruk: await kuyruk()};
  let k = await kuyruk();
  let yenile = null;
  if (k.durum === 401) {   // panel de aynısını yapar: kısa ömürlü çerez jetonunu auth/refresh ile yeniler
    const rr = await fetch(`${bff}/auth/refresh`, {method: 'POST', headers: H, credentials: 'include'});
    yenile = rr.status;
    if (rr.ok) k = await kuyruk();
  }
  if (k.durum !== 200) return {hata: 'yetki doğrulanamadı (oturum düşmüş — PTT paneline yeniden giriş gerekir)', yenile, kuyruk: k};
  if (!uygula) return {kuru: true, yetki: 'tamam', kuyruk: k.govde};
  const bayt = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
  const fd = new FormData();
  fd.append('file', new Blob([bayt], {type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}), ad);
  const r1 = await fetch(`${bff}/products/files`, {method: 'POST', headers: H, body: fd, credentials: 'include'});
  const y = await j(r1);
  const d = (y && (y.data || y)) || {};
  if (r1.status >= 300 || !d.file) return {hata: 'products/files başarısız veya dosya adresi dönmedi', durum: r1.status, govde: y};
  const r2 = await fetch(`${bff}/products/import/xml`, {method: 'POST', headers: {...H, 'Content-Type': 'application/json'},
    body: JSON.stringify({file: d.file, platform: 'pttavm', type: d.type}), credentials: 'include'});
  return {yukle: {durum: r1.status}, ice_aktar: {durum: r2.status, govde: await j(r2)}, kuyruk: await kuyruk()};
}"""


def calistir(arg):
    from fs_panel_cdp import panel_baglan
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = panel_baglan(p)
        try:
            sayfa = next((pg for c in br.contexts for pg in c.pages
                          if "merchant.pttavm.com" in (pg.url or "") and "magaza-giris" not in (pg.url or "")), None)
            if sayfa is None:
                return {"hata": "açık PTT panel sekmesi yok / giriş ekranında (merchant.pttavm.com)"}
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
        print(json.dumps(calistir([BFF, "", "", False, "sonuc"]), ensure_ascii=False, indent=1)[:4000]); return 0
    if not a.dosya:
        ap.error("dosya gerekli")
    f = Path(a.dosya)
    if not f.exists() or f.suffix.lower() != ".xlsx":
        print("HATA: .xlsx yok:", f); return 2
    ham = f.read_bytes()
    if len(ham) > AZAMI:
        print("HATA: dosya çok büyük", len(ham)); return 2
    s = calistir([BFF, f.name, base64.b64encode(ham).decode(), bool(a.uygula), "yukle"])
    print(json.dumps(s, ensure_ascii=False, indent=1)[:4000])
    return 0 if "hata" not in s else 1


if __name__ == "__main__":
    sys.exit(main())
