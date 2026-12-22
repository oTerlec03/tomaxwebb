from __future__ import annotations

import base64
import io
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PANEL = "https://mcapi.idefix.com"
ALAN = "addingProductVisuals"
MASTER = Path(__file__).resolve().parents[1] / "data" / "MASTER_BIRLESIK.xlsx"
CIKTI = ROOT / "data" / "idefix_gorsel"


def _sekme():
    hedefler = json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json/list", timeout=6).read())
    h = next((x for x in hedefler if x.get("type") == "page"
              and "satici.idefix.com" in (x.get("url") or "")), None)
    if not h:
        raise SystemExit("İdefix panel sekmesi açık değil (satici.idefix.com)")
    return h


def _sekmede(ifade: str, sure: int = 90):
    import websocket
    ws = websocket.create_connection(_sekme()["webSocketDebuggerUrl"], timeout=sure,
                                     origin="http://localhost:9222", suppress_origin=True)
    try:
        ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate",
                            "params": {"expression": ifade, "awaitPromise": True,
                                       "returnByValue": True}}))
        while True:
            c = json.loads(ws.recv())
            if c.get("id") == 1:
                break
    finally:
        ws.close()
    r = c.get("result") or {}
    if r.get("exceptionDetails"):
        raise RuntimeError(str(r["exceptionDetails"])[:300])
    return json.loads((r.get("result") or {}).get("value") or "null")


_ORTAK = """const o=JSON.parse(localStorage.getItem('persist:root')||'{}');
  const a=JSON.parse(o.auth||'{}');const tok=a.token||'';
  const vid=((a.user||{}).vendor||{}).id;"""


def sablon_indir() -> bytes:
    """Boş 'Ürün Görsel Ekleme' şablonu (İdefix'in verdiği adresten)."""
    d = _sekmede("""(async()=>{%s
      const r=await fetch('%s/pim/vendor/'+vid+'/inventory/download/excel/for/bulk/product/information/update/process?fieldToUpdate=%s&categoryId=',
        {headers:{token:tok,accept:'application/json'}});
      return JSON.stringify({s:r.status,vid:vid,b:await r.text()});})()""" % (_ORTAK, PANEL, ALAN))
    if d["s"] != 200:
        raise SystemExit(f"şablon adresi alınamadı: HTTP {d['s']} {d['b'][:200]}")
    url = json.loads(d["b"]).get("url")
    print(f"  satıcı no: {d['vid']} · şablon: {url}")
    return urllib.request.urlopen(url, timeout=30).read()


def master_satir(kod: str) -> dict:
    import openpyxl
    wb = openpyxl.load_workbook(MASTER, read_only=True, data_only=True)
    ws = wb["Idefix"]
    rows = ws.iter_rows(values_only=True)
    h = [str(x or "").strip() for x in next(rows)]
    for r in rows:
        if str(r[h.index("KOD")] or "").strip().upper() == kod.upper():
            return {"kod": kod.upper(), "eskiKod": str(r[h.index("ESKİ KOD")] or "").strip(),
                    "barkod": str(r[h.index("BARKOD")] or "").strip(),
                    "ad": str(r[h.index("Ürün Adı")] or "").strip()}
    raise SystemExit(f"{kod}: MASTER İdefix sayfasında yok")


def doldur(sablon: bytes, satirlar: list[tuple[str, list[str]]]) -> bytes:
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(sablon))
    ws = wb.worksheets[0]
    baslik = [str(c.value or "").strip() for c in ws[1]]
    if baslik[:2] != ["Barkod", "Görsel 1"]:
        raise SystemExit(f"şablon başlığı beklenenden farklı: {baslik}")
    for i, (barkod, gorseller) in enumerate(satirlar, start=2):
        ws.cell(i, 1).value = barkod
        ws.cell(i, 1).number_format = "@"
        for j, u in enumerate(gorseller[:8], start=2):
            ws.cell(i, j).value = u
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def yukle(dosya: bytes, ad: str) -> dict:
    arg = json.dumps([base64.b64encode(dosya).decode(), ad, ALAN])
    return _sekmede("""(async()=>{%s
      const [b64,ad,alan]=%s;
      const bayt=Uint8Array.from(atob(b64),c=>c.charCodeAt(0));
      const fd=new FormData();
      fd.append('file',new File([bayt],ad,{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}));
      fd.append('fieldToUpdate',alan);
      const r=await fetch('%s/pim/vendor/'+vid+'/inventory/update/excel/bulk/product/information',
        {method:'POST',headers:{token:tok,accept:'application/json'},body:fd});
      return JSON.stringify({s:r.status,b:(await r.text()).slice(0,4000)});})()""" % (_ORTAK, arg, PANEL), 180)


def main() -> None:
    kodlar = [a for a in sys.argv[1:] if not a.startswith("--")]
    uygula = "--uygula" in sys.argv
    if not kodlar:
        raise SystemExit(__doc__)
    from src import sql_master as sm
    satirlar, ozet = [], []
    for kod in kodlar:
        m = master_satir(kod)
        u = sm.urun_bul(m["eskiKod"], m["kod"], m["barkod"])
        if not u or not u.get("resimUrl"):
            raise SystemExit(f"{kod}: SQL'de görsel yok (ESKİ KOD {m['eskiKod']})")
        gorsel = u["resimUrl"]
        if "--buyut" in sys.argv:


            from src import gorsel_buyut as gb
            import httpx
            h = gb.hazirla(u["kod"], ham=sm.resim_bayt(u["urunId"]))
            if httpx.head(h["url"], timeout=20).status_code != 200:
                raise SystemExit(f"{kod}: büyütülmüş görsel yayında değil — önce {h['dosya']} "
                                 "dosyasını sitenin pazaryeri klasörüne kopyalayın")
            print(f"    büyütüldü: {h['kaynakBoyut']} → {h['boyut']}")
            gorsel = h["url"]
        satirlar.append((m["barkod"], [gorsel]))
        ozet.append({**m, "sqlKod": u["kod"], "gorsel": gorsel})
        print(f"  {m['kod']} · barkod {m['barkod']} · {m['ad'][:45]}\n    görsel: {gorsel}")
    print("1) şablon indiriliyor…")
    dolu = doldur(sablon_indir(), satirlar)
    CIKTI.mkdir(parents=True, exist_ok=True)
    damga = time.strftime("%Y%m%d_%H%M%S")
    yol = CIKTI / f"addingProductVisuals_{damga}.xlsx"
    yol.write_bytes(dolu)
    print(f"2) dolduruldu: {yol} ({len(satirlar)} satır)")
    if not uygula:
        print("DRY-RUN — yüklenmedi. Yüklemek için --uygula ekleyin.")
        return
    print("3) İdefix'e yükleniyor…")
    y = yukle(dolu, yol.name)
    print(f"   HTTP {y['s']}\n   yanıt: {y['b']}")
    (CIKTI / f"sonuc_{damga}.json").write_text(
        json.dumps({"zaman": damga, "urunler": ozet, "http": y["s"], "yanit": y["b"]},
                   ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
