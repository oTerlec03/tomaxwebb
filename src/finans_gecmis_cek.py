import sys, json, time, os
from pathlib import Path
try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

import kokpit_server as ks

ARSIV = ROOT / "data" / "finans_arsiv"
ARSIV.mkdir(parents=True, exist_ok=True)


import datetime as dt
simdi = dt.datetime.now()
BU_YIL, BU_AY = simdi.year, simdi.month


GERI_AY = 36

print("=" * 60)
print("GERİYE DÖNÜK FİNANS VERİSİ ÇEKİCİ")
print(f"Bu ay atlanacak: {BU_YIL}-{BU_AY:02d}")
print(f"Geriye dönük: {GERI_AY} ay")
print("=" * 60)

basari, hata, bos = [], [], []

for i in range(1, GERI_AY + 1):

    ay_sayisi = BU_AY - i
    y = BU_YIL + (ay_sayisi - 1) // 12 if ay_sayisi <= 0 else BU_YIL + (ay_sayisi - 1) // 12

    toplam = BU_YIL * 12 + BU_AY - i
    y = toplam // 12
    m = toplam % 12
    if m == 0:
        m = 12
        y -= 1
    ay_k = f"{y}-{m:02d}"
    ay_etiket = f"{m:02d}.{y}"

    dosya = ARSIV / f"{ay_k}.json"
    if dosya.exists():
        try:
            mevcut = json.loads(dosya.read_text(encoding="utf-8"))
            if len(mevcut) > 5:
                print(f"  {ay_k}: zaten dolu ({len(mevcut)} kayıt) — ATLA")
                basari.append(f"{ay_k} (mevcut)")
                continue
        except Exception as _sh:
            _sessiz(_sh)

    print(f"\n--- {ay_k} çekiliyor ---")
    toplam_kayit = 0


    try:
        bas_ms = int(dt.datetime(y, m, 1).timestamp() * 1000)
        bit_ms = int((dt.datetime(y + (m == 12), 1 if m == 12 else m + 1, 1)
                      - dt.timedelta(milliseconds=1)).timestamp() * 1000)
        ty = ks.ty_siparis_kayitlari(bas_ms, bit_ms)
        if ty.get("status") == "ok":
            satirlar = ty.get("siparisler") or []
            ks.finans_arsiv_yaz(ay_k, "TY", satirlar)
            toplam_kayit += len(satirlar)
            print(f"  TY: {len(satirlar)} sipariş ✓")
        else:
            print(f"  TY: {ty.get('hata', '?')}")
    except Exception as e:
        print(f"  TY HATA: {str(e)[:80]}")


    try:
        hb = ks.hb_siparis_kayitlari(bas_ms, bit_ms)
        if hb.get("status") == "ok":
            satirlar = hb.get("siparisler") or []
            ks.finans_arsiv_yaz(ay_k, "HB", satirlar)
            toplam_kayit += len(satirlar)
            print(f"  HB: {len(satirlar)} sipariş ✓")
        else:
            print(f"  HB: {hb.get('hata', '?')}")
    except Exception as e:
        print(f"  HB HATA: {str(e)[:80]}")


    if i <= 6:
        try:
            n11 = ks.n11_siparis_kayitlari(bas_ms, bit_ms)
            if n11.get("status") == "ok":
                satirlar = n11.get("siparisler") or []
                ks.finans_arsiv_yaz(ay_k, "N11", satirlar)
                toplam_kayit += len(satirlar)
                print(f"  N11: {len(satirlar)} sipariş ✓")
        except Exception as e:
            print(f"  N11: {str(e)[:80]}")

    if toplam_kayit > 0:
        basari.append(f"{ay_k} ({toplam_kayit} kayıt)")
    else:
        bos.append(ay_k)


    time.sleep(1)

print("\n" + "=" * 60)
print(f"ÖZET:")
print(f"  Başarılı: {len(basari)} ay")
print(f"  Boş: {len(bos)} ay")
print(f"  Dosyalar: {sorted(ARSIV.glob('*.json'))}")
print("=" * 60)
for a in basari:
    print(f"  ✓ {a}")
if bos:
    print(f"  ○ Boş aylar: {', '.join(bos)}")
print("\nBu ayın verisi canlı akışta güncellenmeye devam ediyor.")
print("Ay kapandığında (ayın 1'inde ilk fetch) otomatik arşive yazılır.")
