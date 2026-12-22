import sys, json, time, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

import kokpit_server as ks
import httpx, io, openpyxl, warnings
warnings.filterwarnings('ignore')

DETAY_DIR = ROOT / "data" / "fatura_detay"
DETAY_DIR.mkdir(parents=True, exist_ok=True)

import datetime as dt
_n = dt.datetime.now()
BU_YIL, BU_AY = _n.year, _n.month
GERI_AY = 24

print("=" * 60)
print("TÜM FATURA DETAY İNDİRİCİ")
print(f"Bu ay atlanacak: {BU_YIL}-{BU_AY:02d}")
print(f"Geriye: {GERI_AY} ay")
print("=" * 60)

tok = ks.panel_token()
H = {"authorization": "Bearer " + tok, "accept": "application/json"}
B = "https://apigw.trendyol.com/partner/seller-finance-sfjsellerfinance-santral"

toplam_indirilen = 0
toplam_satir = 0
hatalar = []

for i in range(0, GERI_AY + 1):
    toplam = BU_YIL * 12 + BU_AY - i
    y = toplam // 12
    m = toplam % 12
    if m == 0:
        m = 12
        y -= 1
    ay_k = f"{y}-{m:02d}"

    if i == 0:
        print(f"\n--- {ay_k} (bu ay) — ATLA (canlı) ---")
        continue

    bas_ms = int(dt.datetime(y, m, 1).timestamp() * 1000)
    bit_ms = int((dt.datetime(y + (m == 12), 1 if m == 12 else m + 1, 1)
                  - dt.timedelta(milliseconds=1)).timestamp() * 1000)

    print(f"\n--- {ay_k} ---")


    faturalar = []
    sayfa = 0
    while sayfa < 30:
        try:
            r = httpx.get(f"{B}/invoices", headers=H, timeout=30,
                          params={"page": sayfa, "size": 20,
                                  "startCreatedDate": bas_ms,
                                  "endCreatedDate": bit_ms})
            if r.status_code != 200:
                break
            d = r.json()
            icerik = d.get("content") or []
            faturalar.extend(icerik)
            if len(icerik) < 20 or sayfa >= (d.get("totalPages") or 1) - 1:
                break
            sayfa += 1
        except Exception as e:
            print(f"  liste hatası: {e}")
            break

    if not faturalar:
        print(f"  fatura yok")
        continue

    print(f"  {len(faturalar)} fatura bulundu")


    ay_dosya = DETAY_DIR / f"{ay_k}.json"
    ay_veri = {}
    if ay_dosya.exists():
        try:
            ay_veri = json.loads(ay_dosya.read_text(encoding="utf-8"))
        except Exception:
            ay_veri = {}

    for f in faturalar:
        fid = f.get("id")
        fad = f.get("name") or "?"
        ftutar = f.get("amount") or 0


        if str(fid) in ay_veri:
            continue

        try:

            r2 = httpx.get(f"{B}/deduction-invoices/{fid}/download-url",
                           headers=H, timeout=30)
            if r2.status_code != 200:
                hatalar.append(f"{ay_k}:{fid}:{r2.status_code}")
                continue

            url = (r2.json() or {}).get("url")
            if not url:
                hatalar.append(f"{ay_k}:{fid}:no-url")
                continue


            r3 = httpx.get(url, timeout=60, follow_redirects=True)
            if r3.status_code != 200 or len(r3.content) < 100:
                hatalar.append(f"{ay_k}:{fid}:s3-{r3.status_code}")
                continue


            wb = openpyxl.load_workbook(io.BytesIO(r3.content), read_only=True)
            ws = wb[wb.sheetnames[0]]
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                continue

            basliklar = [str(x or "").strip() for x in (rows[0] or [])]
            satirlar = []
            for r_ in rows[1:]:
                if not r_ or not any(r_):
                    continue
                d = dict(zip(basliklar, [str(x) if x is not None else None
                                         for x in r_]))
                satirlar.append(d)

            ay_veri[str(fid)] = {
                "tip": fad, "tutar": ftutar,
                "tarih": f.get("createdDate"),
                "satirSayisi": len(satirlar),
                "satirlar": satirlar,
            }
            toplam_indirilen += 1
            toplam_satir += len(satirlar)
            print(f"    ✓ {fad} ({fid}) · {len(satirlar)} satır · {ftutar}₺")


            time.sleep(0.5)

        except Exception as e:
            hatalar.append(f"{ay_k}:{fid}:{str(e)[:60]}")
            continue


    if ay_veri:
        ay_dosya.write_text(
            json.dumps(ay_veri, ensure_ascii=False, indent=1),
            encoding="utf-8")

print("\n" + "=" * 60)
print(f"ÖZET:")
print(f"  İndirilen: {toplam_indirilen} fatura")
print(f"  Toplam satır: {toplam_satir}")
print(f"  Hata: {len(hatalar)}")
if hatalar:
    for h in hatalar[:10]:
        print(f"    ✗ {h}")
print(f"  Dosyalar: {sorted(DETAY_DIR.glob('*.json'))}")
print("=" * 60)
