from __future__ import annotations

import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
TEMEL = ROOT / "data" / "MASTER_BIRLESIK.xlsx"
CIKTI = ROOT / "data" / "MASTER_EK.xlsx"
KAYNAK = ROOT / "data" / "MASTER_INCOMING.xlsx"


def _m(v) -> str:
    return "" if v is None else str(v).strip()


def _oku(yol: Path) -> dict:
    """{sayfa: (başlık, [satır…])} — yalnız KOD/ESKİ KOD/BARKOD başlıklı sayfalar."""
    wb = openpyxl.load_workbook(yol, read_only=True, data_only=True)
    out = {}
    for sn in wb.sheetnames:
        rows = wb[sn].iter_rows(values_only=True)
        h = [_m(c) for c in (next(rows, None) or [])]
        if not all(k in h for k in ("KOD", "ESKİ KOD", "BARKOD")):
            continue
        out[sn] = (h, [list(r) for r in rows if r and any(c not in (None, "") for c in r)])
    wb.close()
    return out


def uret(kaynak: Path = KAYNAK, temel: Path = TEMEL, cikti: Path = CIKTI) -> dict:
    t, k = _oku(temel), _oku(kaynak)
    t_kod, t_bk = set(), set()
    for h, satirlar in t.values():
        ik, ib = h.index("KOD"), h.index("BARKOD")
        for r in satirlar:
            if ik < len(r) and _m(r[ik]):
                t_kod.add(_m(r[ik]).upper())
            if ib < len(r) and _m(r[ib]):
                t_bk.add(_m(r[ib]).upper())
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    rapor = {"sayfa": {}, "atlanan": []}
    for sn, (h, satirlar) in k.items():
        ik, ib = h.index("KOD"), h.index("BARKOD")
        yeni = []
        for r in satirlar:
            kod = _m(r[ik]).upper() if ik < len(r) else ""
            bk = _m(r[ib]).upper() if ib < len(r) else ""
            if not kod or not bk:
                continue
            if kod not in t_kod and bk not in t_bk:
                yeni.append(r)
            elif (kod in t_kod) != (bk in t_bk) and len(rapor["atlanan"]) < 200:
                rapor["atlanan"].append((sn, kod, bk, "KOD temelde var, BARKOD farklı" if kod in t_kod
                                         else "BARKOD temelde var, KOD farklı"))
        ws = wb.create_sheet(sn)
        ws.append(h)
        for r in yeni:
            ws.append([(_m(c) if i in (ik, ib) else c) for i, c in enumerate(r)])
        rapor["sayfa"][sn] = len(yeni)
    cikti.parent.mkdir(parents=True, exist_ok=True)
    wb.save(cikti)
    return rapor


if __name__ == "__main__":
    kaynak = KAYNAK
    if "--kaynak" in sys.argv:
        kaynak = Path(sys.argv[sys.argv.index("--kaynak") + 1])
    if not kaynak.exists():
        raise SystemExit(f"kaynak MASTER yok: {kaynak}")
    r = uret(kaynak)
    print(f"kaynak: {kaynak}\ntemel : {TEMEL}\nçıktı : {CIKTI}")
    for sn, n in r["sayfa"].items():
        print(f"  {sn:<12} +{n} yeni satır")
    if r["atlanan"]:
        print(f"ALINMAYAN (kimlik çelişkisi — karar gerekli): {len(r['atlanan'])} satır")
        for a in r["atlanan"][:40]:
            print("   ", *a)
