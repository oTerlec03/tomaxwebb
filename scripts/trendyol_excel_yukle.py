#!/usr/bin/env python3


from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

BFF = "https://apigw.trendyol.com/partner/seller-product-bff-service"
ORTAK = "culture=tr-TR&storeFrontCode=TR"
TIP = "STOCK_PRICE"
AZAMI_BAYT = 1048576

JS = r"""async ([bff, ortak, tip, ad, b64, uygula, sadeceSonuc]) => {
  const tok = (document.cookie.match(/auth_token=([^;]+)/) || [])[1] || '';
  if (!tok) return {hata: 'auth_token çerezi yok — Trendyol paneline giriş yapılmamış'};
  const H = {accept: 'application/json', 'content-type': 'application/json', authorization: 'Bearer ' + tok};
  const j = async (r) => { const t = await r.text(); try { return JSON.parse(t); } catch (e) { return {ham: t.slice(0, 400)}; } };
  const sonuc = async () => {
    const r = await fetch(`${bff}/batch-requests/excel?page=0&size=10&name=upload&storeFrontCode=TR&storeFrontId=1&culture=tr-TR`, {headers: H, credentials: 'include'});
    return {durum: r.status, govde: await j(r)};
  };
  if (sadeceSonuc) return {sonuc: await sonuc()};
  const o = await fetch(`${bff}/excel/options?${ortak}`, {headers: H, credentials: 'include'});
  const opt = await j(o);
  if (!(opt.types || []).includes(tip)) return {hata: `tür '${tip}' seçeneklerde yok`, opt};
  const p = await fetch(`${bff}/excel/import/presigned-url?${ortak}`, {method: 'POST', headers: H, credentials: 'include', body: JSON.stringify({type: tip, fileName: ad})});
  const pre = await j(p);
  if (p.status !== 200 || !pre.uploadUrl) return {hata: 'presigned-url alınamadı', durum: p.status, pre};
  if (!uygula) return {kuru: true, secenekler: opt.types, fullPath: pre.fullPath};
  const bayt = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
  const put = await fetch(pre.uploadUrl, {method: 'PUT', headers: {'content-disposition': 'inline; filename=' + encodeURIComponent(ad),
      'content-type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}, body: bayt});
  if (!put.ok) return {hata: 'S3 PUT başarısız', durum: put.status};
  const im = await fetch(`${bff}/excel/import?${ortak}`, {method: 'POST', headers: H, credentials: 'include', body: JSON.stringify({type: tip, objectKey: pre.fullPath})});
  const imp = await j(im);
  return {durum: im.status, import: imp, fullPath: pre.fullPath, sonuc: await sonuc()};
}"""


def calistir(arg: list) -> dict:
    from fs_panel_cdp import panel_baglan
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = panel_baglan(p)
        try:
            sayfa = next((pg for c in br.contexts for pg in c.pages
                          if "partner.trendyol.com" in (pg.url or "") and "login" not in (pg.url or "")), None)
            if sayfa is None:
                return {"hata": "açık Trendyol panel sekmesi yok (partner.trendyol.com)"}


            def _token():
                try:
                    return bool(sayfa.evaluate("document.cookie.indexOf('auth_token=')>=0"))
                except Exception:
                    return False
            for deneme in range(4):
                if _token():
                    break
                if deneme == 0:
                    sayfa.wait_for_timeout(8000)
                    continue
                try:
                    sayfa.bring_to_front()
                    sayfa.reload(wait_until="domcontentloaded", timeout=45000)
                except Exception:
                    pass
                sayfa.wait_for_timeout(12000)
            return sayfa.evaluate(JS, arg)
        finally:
            br.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dosya", nargs="?")
    ap.add_argument("--uygula", action="store_true", help="GERÇEKTEN yükle (varsayılan: dry-run)")
    ap.add_argument("--sonuc", action="store_true", help="son yükleme sonuçlarını göster")
    a = ap.parse_args()
    if a.sonuc:
        print(json.dumps(calistir([BFF, ORTAK, TIP, "", "", False, True]), ensure_ascii=False, indent=1)[:4000])
        return 0
    if not a.dosya:
        ap.error("dosya gerekli")
    f = Path(a.dosya)
    if not f.exists() or f.suffix.lower() != ".xlsx":
        print("HATA: .xlsx dosyası bulunamadı:", f); return 2
    ham = f.read_bytes()
    if len(ham) > AZAMI_BAYT:
        print(f"HATA: dosya {len(ham)} bayt — panel dosya başına en çok {AZAMI_BAYT} bayt kabul ediyor; parçalayın"); return 2
    sonuc = calistir([BFF, ORTAK, TIP, f.name, base64.b64encode(ham).decode(), bool(a.uygula), False])
    print(json.dumps(sonuc, ensure_ascii=False, indent=1)[:4000])
    return 0 if "hata" not in sonuc else 1


if __name__ == "__main__":
    sys.exit(main())
