#!/usr/bin/env python3


import argparse, base64, json, sys
from pathlib import Path

API = "https://isortagimapi.pazarama.com/product"
TIP_FIYAT_STOK = 3
TAG_FIYAT_STOK = 10
AZAMI = 50 * 1024 * 1024

JS = r"""async ([api, ad, b64, uygula, mod, fid, tip, tag]) => {
  let tok = '';
  for (const k of Object.keys(localStorage)) if (k.startsWith('oidc.user:')) {
    try { tok = JSON.parse(localStorage.getItem(k)).access_token || ''; } catch (e) {} }
  if (!tok) return {hata: 'oturum jetonu yok (oidc.user) — Pazarama paneline giriş yapılmamış'};
  const H = {Authorization: 'Bearer ' + tok, Accept: 'application/json'};
  const j = async (r) => { const t = await r.text(); try { return JSON.parse(t); } catch (e) { return {ham: t.slice(0, 400)}; } };
  const gecmis = async () => { const r = await fetch(`${api}/sheet/state?pageSize=10&pageIndex=1&productFileTag=${tag}`, {headers: H}); return {durum: r.status, govde: await j(r)}; };
  if (mod === 'sonuc') {
    if (fid) { const r = await fetch(`${api}/sheet/information?productFileId=${fid}`, {headers: H}); return {durum: r.status, govde: await j(r)}; }
    return {gecmis: await gecmis()};
  }
  const g = await gecmis();
  if (g.durum !== 200) return {hata: 'yetki doğrulanamadı', gecmis: g};
  if (!uygula) return {kuru: true, yetki: 'tamam', gecmis: g.govde};
  const fileId = crypto.randomUUID();
  const ri = await fetch(`${api}/sheet/init`, {method: 'POST', headers: {...H, 'Content-Type': 'application/json'}, body: JSON.stringify({fileId})});
  const init = await j(ri);
  const url = init && init.data && init.data.uploadFileUrl;
  if (!url) return {hata: 'sheet/init yükleme adresi vermedi', durum: ri.status, init};
  const bayt = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
  const put = await fetch(url, {method: 'PUT', headers: {'x-ms-blob-type': 'BlockBlob',
    'Content-Type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}, body: bayt});
  if (!put.ok) return {hata: 'Azure PUT başarısız', durum: put.status};
  const rp = await fetch(`${api}/sheet/process`, {method: 'POST', headers: {...H, 'Content-Type': 'application/json'},
    body: JSON.stringify({fileId, fileName: ad, type: tip})});
  return {durum: rp.status, govde: await j(rp), fileId};
}"""


def calistir(arg):
    from fs_panel_cdp import panel_baglan
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = panel_baglan(p)
        try:
            sayfa = next((pg for c in br.contexts for pg in c.pages
                          if "isortagim.pazarama.com" in (pg.url or "") and "giris" not in (pg.url or "")), None)
            if sayfa is None:
                return {"hata": "açık Pazarama panel sekmesi yok (isortagim.pazarama.com)"}
            return sayfa.evaluate(JS, arg)
        finally:
            br.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dosya", nargs="?")
    ap.add_argument("--uygula", action="store_true")
    ap.add_argument("--sonuc", action="store_true")
    ap.add_argument("--id", default="")
    a = ap.parse_args()
    if a.sonuc:
        print(json.dumps(calistir([API, "", "", False, "sonuc", a.id, TIP_FIYAT_STOK, TAG_FIYAT_STOK]), ensure_ascii=False, indent=1)[:4000]); return 0
    if not a.dosya:
        ap.error("dosya gerekli")
    f = Path(a.dosya)
    if not f.exists() or f.suffix.lower() not in (".xlsx", ".xls"):
        print("HATA: .xlsx yok:", f); return 2
    ham = f.read_bytes()
    if len(ham) > AZAMI:
        print("HATA: dosya çok büyük", len(ham)); return 2
    s = calistir([API, f.name, base64.b64encode(ham).decode(), bool(a.uygula), "yukle", "", TIP_FIYAT_STOK, TAG_FIYAT_STOK])
    print(json.dumps(s, ensure_ascii=False, indent=1)[:4000])
    return 0 if "hata" not in s else 1


if __name__ == "__main__":
    sys.exit(main())
