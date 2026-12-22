from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import openpyxl


ROLLER = {
    "kod": ["kod", "yeni kod", "model kodu", "model ıd", "urun kodu", "sku", "stok kodu",
            "satıcı stok kodu", "grup kodu", "merchant sku", "product code", "stock code"],
    "eski_kod": ["eski kod", "eski_kod"],
    "barkod": ["barkod", "barkodu", "barcode", "ean", "ean-13", "gtin", "urun barkodu",
               "urun barkodu (ean-13)", "barkod (ean-13)"],
    "eski_barkod": ["eski barkod"],
    "kategori": ["kategori", "category", "kategori adı", "pazaryeri kategorisi",
                 "kategori bilgisi", "ty kategorisi"],
    "marka": ["marka", "brand", "marka adı", "urun markasi"],
    "urun_adi": ["urun adı", "urun adi", "product name", "baslik", "title",
                 "urun basligi", "urun adı (başlık)", "product title"],
    "aciklama": ["urun açıklaması", "urun aciklamasi", "description", "aciklama",
                 "urun aciklamasi (html)", "detay"],
    "fiyat": ["fiyat", "satis fiyati", "satış fiyatı", "price", "list fiyat",
              "trendyol'da satılacak fiyat (kdv dahil)", "trendyolda satilacak fiyat",
              "piyasa satış fiyatı (kdv dahil)", "piyasa satis fiyati", "urun fiyati",
              "satis fiyat", "birim fiyat", "indirimli fiyat", "kampanyalı fiyat"],
    "stok": ["stok", "stock", "urun stok adedi", "adet", "quantity", "stok adedi",
             "available stock", "miktar"],
    "para_birimi": ["para birimi", "currency", "doviz"],
    "kdv": ["kdv", "kdv oranı", "kdv orani", "vat", "vat rate", "vergi"],
    "gorsel": ["gorsel", "görsel", "image", "resim", "media", "fotograf"],
}

ROL_PUAN = {"kod": 10, "eski_kod": 9, "barkod": 10, "eski_barkod": 9, "kategori": 10,
            "marka": 10, "urun_adi": 10, "aciklama": 10, "fiyat": 9, "stok": 9,
            "para_birimi": 6, "kdv": 8, "gorsel": 7}

_RX_BARKOD = re.compile(r"^\d{13}$")
_RX_KOD = re.compile(r"^CH\d{2,}", re.I)
_RX_ESKI = re.compile(r"^CLH", re.I)
_RX_URL = re.compile(r"^https?://", re.I)
_RX_HTML = re.compile(r"<[a-z]", re.I)


_TR_MAP = str.maketrans("İIıÜüÖöÇçĞğŞş", "iiiuuooccggss")


def _norm(s) -> str:

    return re.sub(r"[\s_]+", " ", str(s or "").strip().translate(_TR_MAP).lower())


def _baslik_puan(baslik: str):

    n = _norm(baslik)
    if not n:
        return None, 0
    m = re.match(r"^(gorsel|image|resim|media)\s*(\d+)$", n)
    if m:
        return f"gorsel_{m.group(2)}", ROL_PUAN["gorsel"] + min(int(m.group(2)), 8)
    for rol, esler in ROLLER.items():
        for es in esler:
            if n == _norm(es):
                return rol, ROL_PUAN[rol] + 2
    for rol, esler in ROLLER.items():
        for es in esler:
            e = _norm(es)
            if len(e) >= 4 and (e in n or n in e):
                return rol, ROL_PUAN[rol]
    return None, 0


def _icerik_tahmin(degerler):

    dolu = [str(d).strip() for d in degerler if d is not None and str(d).strip() != ""]
    if len(dolu) < 3:
        return None, 0.0
    n = min(len(dolu), 60)
    ornek = dolu[:n]

    def oran(rx):
        return sum(1 for d in ornek if rx.match(d)) / n

    if oran(_RX_BARKOD) > 0.8:
        return "barkod", round(oran(_RX_BARKOD), 2)
    if oran(_RX_KOD) > 0.7:
        return "kod", round(oran(_RX_KOD), 2)
    if oran(_RX_ESKI) > 0.7:
        return "eski_kod", round(oran(_RX_ESKI), 2)
    if oran(_RX_URL) > 0.8:

        return "url", round(oran(_RX_URL), 2)
    if oran(_RX_HTML) > 0.6:
        return "aciklama", round(oran(_RX_HTML), 2)
    kume = {_norm(d) for d in ornek}
    if kume <= {"try", "tl", "₺", "try "}:
        return "para_birimi", 1.0
    if kume <= {"1", "8", "10", "20", "%1", "%8", "%10", "%20"}:
        return "kdv", 1.0
    sayisal = sum(1 for d in ornek if re.match(r"^\d+([.,]\d+)?$", d)) / n
    if sayisal > 0.95:
        hepsi_tamsayi = all(re.match(r"^\d+$", d) for d in ornek)
        ortalama = sum(float(d.replace(",", ".")) for d in ornek if d) / n
        if hepsi_tamsayi and ortalama < 200000:
            return "stok", round(sayisal, 2)
        return "fiyat", round(sayisal, 2)

    buyuk = sum(1 for d in ornek if d.upper() == d and len(d) > 10) / n
    if buyuk > 0.7:
        return "urun_adi", round(buyuk, 2)
    return None, 0.0


def tanimla(yol) -> dict:

    yol = Path(yol)
    wb = openpyxl.load_workbook(yol, read_only=True, data_only=True)
    rapor: dict = {"dosya": yol.name, "sayfalar": []}
    for sh in wb.sheetnames:
        ws = wb[sh]
        satirlar = []
        for i, r in enumerate(ws.iter_rows(min_row=1, max_row=80, values_only=True)):
            satirlar.append(r)
            if i >= 79:
                break
        if not satirlar:
            rapor["sayfalar"].append({"sayfa": sh, "hata": "boş"})
            continue


        en_iyi, en_puan = 0, -1
        for i in range(min(5, len(satirlar))):
            p = sum(_baslik_puan(c)[1] for c in satirlar[i])
            if p > en_puan:
                en_iyi, en_puan = i, p
        baslik_satiri = satirlar[en_iyi]
        veri_satirlari = satirlar[en_iyi + 1:]

        kolonlar = []
        rol_sayaci: Counter = Counter()
        for ci, baslik in enumerate(baslik_satiri):
            rol, puan = _baslik_puan(baslik)
            yontem = "başlık"
            guven = min(0.99, 0.55 + puan / 30) if rol else 0.0
            if not rol:
                kol = [r[ci] if ci < len(r) else None for r in veri_satirlari]
                rol, icerik_g = _icerik_tahmin(kol)
                if rol:
                    yontem = "içerik"
                    guven = icerik_g * 0.8
            if rol == "url":
                rol = "gorsel_?"
            if yontem == "içerik" and rol in ("stok", "fiyat", "urun_adi", "aciklama"):
                rol = rol + "?"
            kolonlar.append({"kolon": ci + 1, "baslik": str(baslik or "")[:48],
                             "rol": rol, "guven": round(guven, 2), "yontem": yontem})
            if rol:
                rol_sayaci[re.sub(r"[_?]+$", "", rol)] += 1


        def rol_kolonu(r):
            for k in kolonlar:
                if k["rol"] in (r, r + "?"):
                    return k["kolon"] - 1
            return None

        kalite = {}
        for rol in ("barkod", "kod", "fiyat", "stok"):
            ci = rol_kolonu(rol)
            if ci is None:
                kalite[rol] = {"kolon": None}
                continue
            kol = [r[ci] if ci < len(r) else None for r in veri_satirlari]
            dolu = [str(d).strip() for d in kol if d is not None and str(d).strip() != ""]
            if rol == "barkod":
                gecerli = sum(1 for d in dolu if _RX_BARKOD.match(d))
                kalite[rol] = {"kolon": ci + 1, "dolu": len(dolu), "gecerli": gecerli,
                               "hatali": len(dolu) - gecerli}
            elif rol in ("fiyat", "stok"):
                gecerli = sum(1 for d in dolu if re.match(r"^\d+([.,]\d+)?$", d))
                kalite[rol] = {"kolon": ci + 1, "dolu": len(dolu), "gecerli": gecerli,
                               "hatali": len(dolu) - gecerli}
            else:
                kalite[rol] = {"kolon": ci + 1, "dolu": len(dolu)}


        kat_ci = rol_kolonu("kategori")
        kategoriler = []
        if kat_ci is not None:
            kategoriler = sorted({_norm(r[kat_ci]) for r in veri_satirlari
                                  if kat_ci < len(r) and r[kat_ci]})[:12]

        cekirdek = sum(1 for r in ("kod", "barkod", "kategori", "marka", "urun_adi",
                                   "aciklama", "fiyat", "stok") if rol_sayaci[r] > 0)
        rapor["sayfalar"].append({
            "sayfa": sh, "satir": ws.max_row, "kolon": len(baslik_satiri),
            "baslikSatiri": en_iyi + 1, "tur": ("master" if cekirdek >= 7 else
                                                ("kismi" if cekirdek >= 4 else "bilinmeyen")),
            "cekirdek": f"{cekirdek}/8",
            "kolonlar": kolonlar, "kalite": kalite, "kategoriler": kategoriler,
        })
    wb.close()
    return rapor


if __name__ == "__main__":
    import json
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    yol = sys.argv[1] if len(sys.argv) > 1 else (
        str(Path(__file__).resolve().parent.parent / "data" / "MASTER_BIRLESIK.xlsx"))
    r = tanimla(yol)
    for s in r["sayfalar"]:
        print(f"{s['sayfa']:14} {s.get('tur'):10} çekirdek={s.get('cekirdek')} "
              f"satır={s.get('satir')}")
        for k in (s.get("kolonlar") or [])[:13]:
            print(f"    {k['kolon']:>3} {k['baslik'][:26]:28} → {str(k['rol']):12} "
                  f"({k['yontem']}, {k['guven']})")
