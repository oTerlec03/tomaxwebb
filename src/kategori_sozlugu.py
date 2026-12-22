from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import openpyxl
try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

sys.path.insert(0, str(Path(__file__).resolve().parent))

_KOK = Path(__file__).resolve().parent.parent / "data"

_ONEDRIVE_YEDEK = Path(__import__("os").environ.get("KOKPIT_ONEDRIVE_YEDEK")
                       or (Path.home() / "OneDrive" / "Masaüstü" / "Kokpit" / "YEDEK"))
MASTER = ((_KOK / "MASTER_BIRLESIK.xlsx").exists()
          and (_KOK / "MASTER_BIRLESIK.xlsx")
          or (_ONEDRIVE_YEDEK / "MASTER_BIRLESIK.xlsx"))
DOKUM_KOK = _ONEDRIVE_YEDEK / "YUKLU URUN DOKUMU"
CIKTI = Path(__file__).resolve().parent.parent / "data" / "_kategori_sozlugu.json"

PZ_KISA = {"Trendyol": "ty", "Hepsiburada": "hb", "N11": "n11", "Pazarama": "pz",
           "Idefix": "idf", "Koctas": "koc", "Amazon": "amb", "PTT": "ptt"}


def _temiz(s) -> str:
    return re.sub(r"\s+", " ", str(s or "").strip())


def olustur(master_yol: Path = MASTER) -> dict:
    sozluk: dict[str, dict] = {}
    kod_barkod: dict[str, str] = {}
    eski_yeni: dict[str, str] = {}
    wb = openpyxl.load_workbook(master_yol, read_only=True)
    for sh in wb.sheetnames:
        pz = PZ_KISA.get(sh)
        if not pz:
            continue
        ws = wb[sh]
        bas = None
        for i, r in enumerate(ws.iter_rows(min_row=1, max_row=1, values_only=True)):
            bas = [str(b or "").strip().lower() for b in r]
        ci = {ad: bas.index(ad) for ad in ("kod", "barkod", "kategori", "eski barkod")
              if ad in bas}
        if not {"kod", "barkod", "kategori"} <= set(ci):
            continue
        for r in ws.iter_rows(min_row=2, values_only=True):
            kod = _temiz(r[ci["kod"]]) if ci["kod"] < len(r) else ""
            barkod = _temiz(r[ci["barkod"]]) if ci["barkod"] < len(r) else ""
            kat = _temiz(r[ci["kategori"]]) if ci["kategori"] < len(r) else ""
            eski = _temiz(r[ci["eski barkod"]]) if "eski barkod" in ci and ci["eski barkod"] < len(r) else ""
            if not barkod:
                continue
            sozluk.setdefault(barkod, {})[pz] = kat
            if kod:
                kod_barkod[kod] = barkod
            if eski:
                eski_yeni[eski] = barkod
    wb.close()


    capraz: dict[str, dict[str, dict]] = defaultdict(lambda: defaultdict(Counter))
    for barkod, katlar in sozluk.items():
        ty = katlar.get("ty")
        if not ty:
            continue
        for pz, kat in katlar.items():
            if pz != "ty" and kat:
                capraz[ty][pz][kat] += 1
    capraz_sade = {}
    for ty, per in capraz.items():
        capraz_sade[ty] = {pz: say.most_common(3) for pz, say in per.items()}


    dogrulanmis: dict[str, int] = {}
    eslesen: dict[str, int] = {}
    if DOKUM_KOK.exists():
        for f in DOKUM_KOK.glob("*.xlsx"):
            ad = f.name.lower()
            try:
                if "idefix" in ad:
                    dz, ka = _dokum_oku(f, aranan={"barkod", "kategori"})
                    pz = "idf"
                elif "pazarama" in ad:
                    dz, ka = _dokum_oku(f, aranan={"ürün kodu (barkod)", "kategori"},
                                        buyukharf=True)
                    pz = "pz"
                elif "koctas" in ad:
                    dz, ka = _dokum_oku(f, aranan={"ean", "kategori"})
                    pz = "koc"
                elif "n11" in ad:
                    dz, ka = _dokum_oku(f, aranan={"stok kodu", "kategori"})
                    pz = "n11"
                else:
                    continue
            except Exception as _sh:
                _sessiz(_sh)
                continue
            if not dz:
                continue
            eslesen[pz] = 0
            dogrulanmis[pz] = len(dz)
            for k, v in dz.items():
                bk = k if k.isdigit() else (eski_yeni.get(k) or kod_barkod.get(k, ""))
                if bk and bk in sozluk:
                    eslesen[pz] += 1

    sonuc = {
        "urunSayisi": len(sozluk),
        "sozluk": sozluk,
        "kodBarkod": kod_barkod,
        "eskiYeni": eski_yeni,
        "capraz": capraz_sade,
        "dogrulanmis": dogrulanmis,
        "dogrulanmisEslesen": eslesen,
    }
    CIKTI.write_text(json.dumps(sonuc, ensure_ascii=False, separators=(",", ":")),
                     encoding="utf-8")
    return sonuc


def _dokum_oku(yol: Path, aranan: set, buyukharf: bool = False):

    wb = openpyxl.load_workbook(yol, read_only=True)
    ws = wb[wb.sheetnames[0]]
    satirlar = []
    for i, r in enumerate(ws.iter_rows(min_row=1, max_row=4, values_only=True)):
        satirlar.append(r)

    en_iyi, en_skor = 0, -1
    for i, r in enumerate(satirlar):
        kol = [_temiz(c).lower() for c in (r or [])]
        skor = sum(1 for a in aranan if a in kol)
        if skor > en_skor:
            en_iyi, en_skor = i, skor
    kol = [_temiz(c).lower() for c in (satirlar[en_iyi] or [])]
    idx = {}
    for a in aranan:
        if a in kol:
            idx[a] = kol.index(a)
    if len(idx) < len(aranan):
        wb.close()
        return {}, en_iyi + 1
    anahtar_k = sorted(idx)[0]
    deger_k = sorted(idx)[1]
    dz = {}
    for r in ws.iter_rows(min_row=en_iyi + 2, values_only=True):
        a = _temiz(r[idx[anahtar_k]]) if idx[anahtar_k] < len(r) else ""
        d = _temiz(r[idx[deger_k]]) if idx[deger_k] < len(r) else ""
        if a and d:
            dz[a] = d
    wb.close()
    return dz, en_iyi + 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    r = olustur()
    print(f"sözlük: {r['urunSayisi']} barkod · çapraz TY kategorisi: {len(r['capraz'])}")
    print("doğrulanan dökümler:", r["dogrulanmis"], "· eşleşen:", r["dogrulanmisEslesen"])
    for i, (ty, per) in enumerate(list(r["capraz"].items())[:6]):
        print(f"  {ty}: " + json.dumps({pz: v[0][0] for pz, v in list(per.items())[:4]},
                                       ensure_ascii=False))
