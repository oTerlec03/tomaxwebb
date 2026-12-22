from __future__ import annotations

import base64
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

API = "https://isortagimapi.pazarama.com"
MASTER = Path(__file__).resolve().parents[1] / "data" / "MASTER_BIRLESIK.xlsx"
CIKTI = ROOT / "data" / "pazarama_gorsel"
ONAYLI = 3


def master_satir(kod: str) -> dict:
    import openpyxl
    wb = openpyxl.load_workbook(MASTER, read_only=True, data_only=True)
    rows = wb["Pazarama"].iter_rows(values_only=True)
    h = [str(x or "").strip() for x in next(rows)]
    for r in rows:
        if str(r[h.index("KOD")] or "").strip().upper() == kod.upper():
            return {"kod": kod.upper(), "eskiKod": str(r[h.index("ESKİ KOD")] or "").strip(),
                    "barkod": str(r[h.index("BARKOD")] or "").strip(),
                    "ad": str(r[h.index("Ürün Adı")] or "").strip()}
    raise SystemExit(f"{kod}: MASTER Pazarama sayfasında yok")


def main() -> None:
    kodlar = [a for a in sys.argv[1:] if not a.startswith("--")]
    uygula = "--uygula" in sys.argv
    if not kodlar:
        raise SystemExit(__doc__)
    import httpx
    from src import sql_master as sm
    from src.pazaryeri_yazici import yazici
    H = {"Authorization": "Bearer " + yazici("PZ")._token_al(), "x-platform": "1"}
    sonuc = []
    with httpx.Client(headers=H, timeout=60) as c:
        for kod in kodlar:
            m = master_satir(kod)
            u = sm.urun_bul(m["eskiKod"], m["kod"], m["barkod"])
            ham = sm.resim_bayt(u["urunId"]) if u else None
            if not ham:
                raise SystemExit(f"{kod}: SQL'de görsel yok (ESKİ KOD {m['eskiKod']})")
            d = (c.post(API + "/product/getProductDetail", json={"code": m["barkod"]}).json().get("data")) or {}
            if not d:
                raise SystemExit(f"{kod}: Pazarama'da {m['barkod']} barkodlu ürün yok")
            eski = sorted(d.get("images") or [], key=lambda g: g.get("sortOrder") or 0)
            print(f"  {m['kod']} · barkod {m['barkod']} · {m['ad'][:45]}\n"
                  f"    durum: {d.get('stateDescription')} · mevcut görsel: {len(eski)}"
                  f" · SQL görseli {len(ham) // 1024} KB")
            if d.get("state") != ONAYLI:
                raise SystemExit(f"{kod}: ürün onaylı değil ({d.get('stateDescription')}) — bu yol yalnız onaylı ürün içindir")
            kayit = {**m, "sqlKod": u["kod"], "eskiGorseller": eski}
            if uygula:
                ad = f"{u['urunId']}_{int(time.time())}.png"
                y = c.post(API + "/sellerImage/addSellerImage",
                           json={"imageName": ad, "file": base64.b64encode(ham).decode()}).json()
                url = (y.get("data") or {}).get("imageCdnUrl")
                if not url:
                    raise SystemExit(f"{kod}: görsel yüklenemedi → {str(y)[:300]}")
                gorseller = [url] + [g["imageUrl"] for g in eski[1:]]
                govde = {"code": m["barkod"],
                         "productImages": [{"url": g, "sortOrder": i, "isDefault": i == 0}
                                           for i, g in enumerate(gorseller)]}
                t = c.post(API + "/product/submit-approved-product-to-change", json=govde).json()
                print(f"    yüklendi: {url}\n    onaya gönderildi: success={t.get('success')} {t.get('userMessage') or ''}")
                kayit.update(giden=govde, yanit=t)
            sonuc.append(kayit)
    if not uygula:
        print("DRY-RUN — hiçbir şey gönderilmedi. Göndermek için --uygula ekleyin.")
        return
    CIKTI.mkdir(parents=True, exist_ok=True)
    (CIKTI / f"sonuc_{time.strftime('%Y%m%d_%H%M%S')}.json").write_text(
        json.dumps(sonuc, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
