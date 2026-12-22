from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import openpyxl

from trendyol_catalog import (IMAGE_EXT, Panel, _panel_page, gallery_upload,
                              sanitize_name)
try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

KOLONLAR = ["Dosya", "Kod", "URL", "Durum"]


def varsa_oku(cikti: Path) -> dict:

    harita: dict = {}
    if not cikti.exists():
        return harita
    try:
        wb = openpyxl.load_workbook(cikti, read_only=True)
        ws = wb.active
        for row in ws.iter_rows(min_row=2, values_only=True):
            if row and row[0] and row[2] and "HATA" not in str(row[3] or ""):
                harita[str(row[0])] = str(row[2])
        wb.close()
    except Exception as e:
        print(f"[uyari] eski cikti okunamadi ({e}) — sifirdan baslaniyor")
    return harita


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    klasor = Path(sys.argv[1]).resolve()
    if not klasor.is_dir():
        print(f"HATA: klasor yok — {klasor}")
        return 1
    cikti = (Path(sys.argv[2]).resolve() if len(sys.argv) > 2
             else klasor / "gorsel_url_listesi.xlsx")

    dosyalar = sorted(p for p in klasor.iterdir()
                      if p.is_file() and p.suffix.lower() in IMAGE_EXT)
    if not dosyalar:
        print(f"HATA: klasorde gorsel yok (.jpg/.jpeg/.png/.webp/.gif) — {klasor}")
        return 1

    var = varsa_oku(cikti)
    kalan = [p for p in dosyalar if p.name not in var]
    print(f"{len(dosyalar)} gorsel bulundu · {len(dosyalar) - len(kalan)} zaten "
          f"yuklu (atlanacak) · {len(kalan)} yuklenecek")
    print(f"cikti: {cikti}")

    pw, br, page = _panel_page()
    try:
        panel = Panel(page)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Gorsel URL"
        ws.append(KOLONLAR)

        for p in dosyalar:
            if p.name in var:
                ws.append([p.name, p.stem, var[p.name], "onceki tur — atlandi"])
        ok = hata = 0
        for i, p in enumerate(kalan, start=1):
            ad = sanitize_name(p.stem) + p.suffix.lower()
            try:
                url = gallery_upload(panel, p, ad)
                ws.append([p.name, p.stem, url, "ok"])
                ok += 1
                print(f"[{i}/{len(kalan)}] {p.name} -> {url}")
            except Exception as e:
                ws.append([p.name, p.stem, "", f"HATA: {str(e)[:180]}"])
                hata += 1
                print(f"[{i}/{len(kalan)}] {p.name} HATA: {str(e)[:180]}")
            if i % 5 == 0:
                wb.save(cikti)
            time.sleep(0.4)
        wb.save(cikti)
        print(f"BİTTİ — {ok} yuklendi, {hata} hata, {len(var)} atlandi "
              f"→ {cikti}")
        return 0 if hata == 0 else 2
    finally:
        try:
            br.close()
            pw.stop()
        except Exception as _sh:
            _sessiz(_sh)


if __name__ == "__main__":
    sys.exit(main())
