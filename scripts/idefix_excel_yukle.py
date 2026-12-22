#!/usr/bin/env python3


import argparse, base64, json, sys
from pathlib import Path

MC = "https://mcapi.idefix.com/pim"
AZAMI = 10 * 1024 * 1024

JS = r"""async ([mc, ad, b64, uygula, mod, uid]) => {
  let kok = {};
  try { kok = JSON.parse(localStorage.getItem('persist:root') || '{}'); } catch (e) {}
  let auth = {};
  try { auth = JSON.parse(kok.auth || '{}'); } catch (e) {}
  const vid = (((auth.user || {}).vendor || {}).id) || '';
  const adaylar = [];
  const tara = (o, d) => { if (!o || d > 4 || typeof o !== 'object') return;
    for (const [k, v] of Object.entries(o)) {
      if (typeof v === 'string' && /token/i.test(k) && !/refresh/i.test(k) && v.length > 20) adaylar.push(v);
      else if (typeof v === 'object') tara(v, d + 1); } };
  tara(auth, 0);
  if (!vid) return {hata: 'vendor id bulunamadı — İdefix paneline giriş yapılmamış olabilir'};
  if (!adaylar.length) return {hata: 'oturum jetonu bulunamadı (persist:root.auth)'};
  const gecmisUrl = `${mc}/vendor/${vid}/bulk/excel-list?page=1&limit=5`;
  let T = null, gecmis = null, denemeler = [];
  for (const a of adaylar) {
    const r = await fetch(gecmisUrl, {headers: {token: a, Accept: 'application/json'}});
    denemeler.push(r.status);
    if (r.ok) { T = a; gecmis = await r.json().catch(() => ({})); break; }
  }
  if (!T) return {hata: 'yetki doğrulanamadı (oturum düşmüş olabilir)', denemeler};
  if (mod === 'sonuc') {
    if (uid) { const r = await fetch(`${mc}/vendor/${vid}/bulk/excel/show/${uid}`, {headers: {token: T}}); return {durum: r.status, govde: await r.json().catch(() => ({}))}; }
    return {gecmis};
  }
  if (!uygula) return {kuru: true, yetki: 'tamam', vendorId: vid, gecmis};
  const bayt = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
  const fd = new FormData();
  fd.append('file', new Blob([bayt], {type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}), ad);
  const r = await fetch(`${mc}/vendor/${vid}/inventory/bulk/excel/upload`, {method: 'POST', headers: {token: T, Accept: 'application/json'}, body: fd});
  const t = await r.text(); let j; try { j = JSON.parse(t); } catch (e) { j = {ham: t.slice(0, 500)}; }
  return {durum: r.status, govde: j};
}"""


def calistir(arg):
    from fs_panel_cdp import panel_baglan
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = panel_baglan(p)
        try:
            sayfa = next((pg for c in br.contexts for pg in c.pages
                          if "satici.idefix.com" in (pg.url or "") and "/auth/" not in (pg.url or "")), None)
            if sayfa is None:
                return {"hata": "açık İdefix panel sekmesi yok / giriş ekranında (satici.idefix.com)"}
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
        print(json.dumps(calistir([MC, "", "", False, "sonuc", a.id]), ensure_ascii=False, indent=1)[:4000]); return 0
    if not a.dosya:
        ap.error("dosya gerekli")
    f = Path(a.dosya)
    if not f.exists() or f.suffix.lower() != ".xlsx":
        print("HATA: .xlsx yok:", f); return 2
    ham = f.read_bytes()
    if len(ham) > AZAMI:
        print("HATA: dosya çok büyük", len(ham)); return 2
    from idefix_aktif_excel import aktif_barkodlar, aktif_excel
    try:
        ham, atlanan = aktif_excel(ham, aktif_barkodlar())
    except Exception as hata:
        print(json.dumps({'hata': f'İdefix canlı envanteri doğrulanamadı. Gönderim durduruldu ({type(hata).__name__}).'}, ensure_ascii=False))
        return 2
    s = calistir([MC, f.name, base64.b64encode(ham).decode(), bool(a.uygula), "yukle", ""])
    s["atlananKapali"] = atlanan
    print(json.dumps(s, ensure_ascii=False, indent=1)[:4000])
    return 0 if "hata" not in s else 1


if __name__ == "__main__":
    sys.exit(main())
