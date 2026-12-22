#!/usr/bin/env python3


import argparse, base64, json, sys
from hashlib import sha256
from pathlib import Path

AZAMI = 20 * 1024 * 1024
JS = r"""async ([ad, b64, uygula, mod]) => {
  const j = async (r) => { const t = await r.text(); try { return JSON.parse(t); } catch (e) { return {ham: t.slice(0, 400)}; } };
  const cagir = async (url, init) => {
    let r = await fetch(url, {credentials: 'include', ...init});
    if (r.status === 401 || r.status === 403) {                 // panelin kendi yenilemesi
      const y = await fetch('/api/login/refresh', {method: 'POST', credentials: 'include',
        headers: {Accept: 'application/json', 'Content-Type': 'application/json'}, body: '{}'});
      if (y.ok) r = await fetch(url, {credentials: 'include', ...init});
    }
    return r;
  };
  const durum = await cagir('/api/seller-status', {headers: {Accept: 'application/json'}});
  if (durum.status !== 200) return {hata: 'N11 oturumu kapalı (seller-status ' + durum.status + ')'};
  const gecmis = async () => { const r = await cagir('/api/product-command/batches/upload-history?page=0&size=5&type=UPDATE',
      {headers: {Accept: 'application/json'}}); return {durum: r.status, govde: await j(r)}; };
  if (mod === 'sonuc') return {gecmis: await gecmis()};
  if (!uygula) return {kuru: true, yetki: 'tamam', accountType: (await j(durum)).accountType || null};
  const bayt = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
  const fd = new FormData();
  fd.append('file', new Blob([bayt], {type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}), ad);
  const yol = '/api/product-command/batches/';
  const r = await cagir(yol + 'product-update/upload', {method: 'POST', body: fd});
  const dosya = await j(r);
  if (!r.ok || !/^\d+$/.test(String(dosya?.id ?? dosya)))
    return {hata: 'N11 fiyat-stok dosyası kabul edilmedi', durum: r.status, govde: dosya};
  const yuklemeId = String(dosya?.id ?? dosya);

  const onay = await fetch(yol + yuklemeId, {method:'POST', credentials:'include',
    headers:{Accept:'application/json', 'Content-Type':'application/json'}, body:'{}'});
  const is = await j(onay);
  if (!onay.ok || !/^\d+$/.test(String(is?.id)))
    return {hata: 'N11 dosya onayı doğrulanamadı', durum: onay.status, yuklemeId, govde: is};
  return {durum: onay.status, yuklemeId, gorevId: is.id, govde: is};
}"""


def kayitli_yukle(sayfa, arg, iz):
    iz.parent.mkdir(parents=True, exist_ok=True)
    try:
        log = iz.open('x', encoding='utf-8')
    except FileExistsError:
        satirlar = iz.read_text(encoding='utf-8').splitlines()
        if len(satirlar) == 2:
            return json.loads(satirlar[1])
        return {"hata": "N11 için önceki gönderimin sonucu belirsiz. Aynı dosya yeniden gönderilmedi."}
    with log:
        log.write('başladı\n')
        log.flush()
        sonuc = sayfa.evaluate(JS, arg)
        log.write(json.dumps(sonuc, ensure_ascii=False) + '\n')
    return sonuc


def calistir(arg, iz=None):
    from fs_panel_cdp import panel_baglan
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = panel_baglan(p)
        try:
            sayfa = next((pg for c in br.contexts for pg in c.pages
                          if str(pg.url or "").startswith("https://so.n11.com") and "/login" not in str(pg.url or "")), None)
            if sayfa is None:
                return {"hata": "açık N11 panel sekmesi yok / giriş ekranında (so.n11.com)"}
            return kayitli_yukle(sayfa, arg, iz) if iz else sayfa.evaluate(JS, arg)
        finally:
            br.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dosya", nargs="?")
    ap.add_argument("--uygula", action="store_true")
    ap.add_argument("--sonuc", action="store_true")
    a = ap.parse_args()
    if a.sonuc:
        print(json.dumps(calistir(["", "", False, "sonuc"]), ensure_ascii=False, indent=1)[:4000]); return 0
    if not a.dosya:
        ap.error("dosya gerekli")
    f = Path(a.dosya)
    if not f.exists() or f.suffix.lower() != ".xlsx":
        print("HATA: .xlsx yok:", f); return 2
    ham = f.read_bytes()
    if len(ham) > AZAMI:
        print("HATA: dosya çok büyük", len(ham)); return 2
    iz = None
    if a.uygula:
        kimlik = f"{f.stat().st_mtime_ns}-{sha256(ham).hexdigest()}"
        iz = Path(__file__).resolve().parents[1] / 'data' / 'fiyat_stok_n11' / (kimlik + '.log')
    s = calistir([f.name, base64.b64encode(ham).decode(), bool(a.uygula), "yukle"], iz)
    print(json.dumps(s, ensure_ascii=False, indent=1)[:4000])
    return 0 if "hata" not in s and (s.get("durum", 200) < 300) else 1


if __name__ == "__main__":
    sys.exit(main())
