#!/usr/bin/env python3


from __future__ import annotations

import argparse
import re
import shutil
import sys
from collections import Counter
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import openpyxl

if hasattr(sys.stdout, "buffer"):
    import io

    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


DESKTOPS = [
    Path.home() / "OneDrive" / "Desktop",
    Path.home() / "Desktop",
]
BASE = Path.home() / "Kokpit" / "Master"
MASTER = BASE / "MASTER_BIRLESIK.xlsx"
HAM_PREFERRED = BASE / "HAM_FIATLAR.xlsx"
KOMISYON_DIR = Path.home() / "Kokpit" / "Komisyon"

KARGO_TL = Decimal("110")
KDV_PCT = Decimal("20")
STOPAJ_PCT = Decimal("1")
PLATFORM_PCT = Decimal("1")

MAX_EPS = Decimal("0.5")


ISKONTO = {
    "TOMAX": Decimal("27"),
    "IZELTAS": Decimal("37"),
    "KARBOSAN": Decimal("42"),
    "CERPA": Decimal("30"),
    "MTE": Decimal("52"),
    "ESAS": Decimal("25"),
    "ESAS_MOTOR_EGE": Decimal("10"),
    "FISCO": Decimal("43"),
}


def desktop() -> Path:
    for d in DESKTOPS:
        if d.exists():
            return d
    return DESKTOPS[0]


def q2(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def to_dec(v) -> Optional[Decimal]:
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v).replace(",", ".").strip())
    except Exception:
        return None


def nk(s) -> str:
    if s is None:
        return ""
    s = str(s).strip().upper()
    return s.translate(
        str.maketrans(
            {
                "İ": "I",
                "ı": "I",
                "Ş": "S",
                "ş": "S",
                "Ğ": "G",
                "ğ": "G",
                "Ü": "U",
                "ü": "U",
                "Ö": "O",
                "ö": "O",
                "Ç": "C",
                "ç": "C",
            }
        )
    )


def brand_key(marka: str, ad: str = "") -> Optional[str]:
    m = nk(marka)
    a = nk(ad)
    if not m and not a:
        return None
    if "FISCO" in m:
        return "FISCO"
    if "TOMAX" in m:
        return "TOMAX"
    if "KARBOSAN" in m:
        return "KARBOSAN"
    if "CER" in m:
        return "CERPA"
    if "MTE" in m or "M.T.E" in m:
        return "MTE"
    if "ESAS" in m:

        if "MOTOR" in a and "EGE" in a:
            return "ESAS_MOTOR_EGE"
        if "MOTOR EGE" in a or "MOTOR_EGE" in a:
            return "ESAS_MOTOR_EGE"
        return "ESAS"
    if "ELTA" in m or "IZELTAS" in m:
        return "IZELTAS"
    return None


def pack_qty(ad: str) -> int:
    ad = ad or ""
    for pat in (
        r"\((\d+)\s*(?:Adet|ADET|adet)\b",
        r"\((\d+)\s*LU\b",
        r"\((\d+)\s*['']?l[iıuü]\b",
        r"\((\d+)\s*PAKET",
        r"\((\d+)\s*x\d",
    ):
        m = re.search(pat, ad, re.I)
        if m:
            return int(m.group(1))

    m = re.search(r"(\d+)\s*Adet\s*$", ad, re.I)
    if m:
        return int(m.group(1))
    return 1


def hesapla_net(
    fiyat: Decimal,
    komisyon_orani_yuzde: Decimal,
    kdv_yuzde: Decimal = KDV_PCT,
    stopaj_yuzde: Decimal = STOPAJ_PCT,
    platform_yuzde: Decimal = PLATFORM_PCT,
) -> Dict[str, Decimal]:

    komisyon = fiyat * komisyon_orani_yuzde / Decimal("100")
    kdv = fiyat * kdv_yuzde / Decimal("100")
    stopaj = fiyat * stopaj_yuzde / Decimal("100")
    platform = fiyat * platform_yuzde / Decimal("100")
    toplam = komisyon + kdv + stopaj + platform
    net = fiyat - toplam
    return {
        "fiyat": q2(fiyat),
        "komisyon": q2(komisyon),
        "kdv": q2(kdv),
        "stopaj": q2(stopaj),
        "platform": q2(platform),
        "toplam_kesinti": q2(toplam),
        "net": q2(net),
    }


def find_col(headers: List[Any], *names: str) -> Optional[int]:

    nh = [nk(h).replace(" ", "") for h in headers]
    targets = [nk(n).replace(" ", "") for n in names if n]

    for i, h in enumerate(nh):
        for t in targets:
            if t and h == t:
                return i + 1

    best: Optional[Tuple[int, int]] = None
    for i, h in enumerate(nh):
        if not h:
            continue

        if h.startswith("SKU(") or h.startswith("SKU"):

            if not any(t == "SKU" or t.startswith("SKU") for t in targets):
                continue
        for t in targets:
            if not t:
                continue
            if t in h or h in t:
                score = len(t) + (10 if t in h else 0)
                if best is None or score > best[0]:
                    best = (score, i + 1)
    return best[1] if best else None


def resolve_ham(path: Optional[str] = None) -> Path:
    if path:
        p = Path(path)
        if p.exists():
            return p
        raise FileNotFoundError(f"HAM dosyası yok: {p}")
    if HAM_PREFERRED.exists():
        return HAM_PREFERRED

    desk = desktop()
    cands = []
    for p in desk.glob("*.xlsx*"):
        if not p.is_file():
            continue
        name = p.name.upper()
        if "GUNCELLEME" in name or "RAPOR" in name or "KAMPANYA" in name:
            continue

        if any(x in name for x in ("TRENDYOL", "HEPSIBURADA", "N11", "PAZARAMA", "IDEFIX", "KOCTAS", "PTT")):
            continue
        cands.append(p)

    hamish = [p for p in cands if "HAM" in p.name.upper()]
    pool = hamish or cands
    if not pool:
        raise FileNotFoundError(
            f"HAM bulunamadı. Beklenen: {HAM_PREFERRED} veya masaüstü GG.AA.YYYY.xlsx"
        )
    pool.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return pool[0]


def resolve_campaign(path: Optional[str] = None) -> Path:
    if path:
        p = Path(path)
        if p.exists():
            return p
        raise FileNotFoundError(p)
    desk = desktop()

    cands = []
    for p in desk.glob("*.xlsx"):
        if not p.is_file():
            continue
        name = p.name.upper()
        if any(
            x in name
            for x in (
                "TRENDYOL",
                "HEPSIBURADA_FIYAT",
                "HEPSIBURADA_STOK",
                "N11",
                "PAZARAMA",
                "IDEFIX",
                "KOCTAS",
                "PTT",
                "MASTER",
                "HAM",
                "RAPOR",
            )
        ):
            continue

        cands.append(p)
    cands.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    for p in cands:
        try:
            wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
            if "Listelerim" in wb.sheetnames:
                ws = wb["Listelerim"]
                row1 = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), None)
                wb.close()
                if row1 and any(
                    "max" in str(c).lower() or "kampanya" in str(c).lower()
                    for c in row1
                    if c
                ):
                    return p
            else:
                wb.close()
        except Exception:
            continue
    raise FileNotFoundError(
        "HB kampanya Excel bulunamadı (Listelerim + Girebileceğiniz max. fiyat)."
    )


def load_ham(path: Path) -> Dict[str, Dict[str, Any]]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = ws.iter_rows(values_only=True)
    header = list(next(rows))
    c_kod = find_col(header, "KOD", "Stok Kodu")
    c_fiyat = find_col(header, "FİYAT", "Fiyat", "FIYAT")
    c_marka = find_col(header, "MARKA", "Marka")
    c_ad = find_col(header, "AD", "Ürün Adı", "URUN ADI", "AÇIKLAMA")
    if not c_kod or not c_fiyat:
        wb.close()
        raise ValueError(f"HAM header KOD/FİYAT yok: {header[:10]}")
    out: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        if not r or len(r) < max(c_kod, c_fiyat):
            continue
        kod = str(r[c_kod - 1] or "").strip()
        if not kod:
            continue
        f = to_dec(r[c_fiyat - 1])
        if f is None or f <= 0:
            continue
        marka = str(r[c_marka - 1] or "") if c_marka else ""
        ad = str(r[c_ad - 1] or "") if c_ad else ""
        out[nk(kod)] = {"fiyat": f, "marka": marka, "ad": ad, "kod": kod}
    wb.close()
    return out


def lookup_ham(ham: Dict[str, Dict[str, Any]], eski: Optional[str]) -> Optional[Dict[str, Any]]:

    if not eski:
        return None
    h = ham.get(eski)
    if h:
        return h
    h = ham.get(nk(eski))
    if h:
        return h
    if len(eski) >= 13 and eski.endswith("0"):
        shorter = eski[:-1]
        h = ham.get(shorter) or ham.get(nk(shorter))
        if h:
            return h
    return None


def load_master_ch_to_eski(path: Path) -> Dict[str, str]:

    if not path.exists():
        return {}
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    mapping: Dict[str, str] = {}
    for sn in wb.sheetnames:
        ws = wb[sn]
        rows = ws.iter_rows(values_only=True)
        header = list(next(rows, []) or [])
        if not header:
            continue
        try:
            i_kod = header.index("KOD")
            i_eski = header.index("ESKİ KOD")
        except ValueError:
            continue
        for r in rows:
            if not r or not r[i_kod]:
                continue
            kod = str(r[i_kod]).strip()
            eski = str(r[i_eski] or "").strip() if r[i_eski] else ""
            if kod and eski:
                mapping[kod] = eski
                mapping[nk(kod)] = eski
    wb.close()
    return mapping


def ham_for_ssk(
    ssk: str, ch_to_eski: Dict[str, str], ham: Dict[str, Dict[str, Any]]
) -> Optional[Dict[str, Any]]:
    ssk = (ssk or "").strip()
    if not ssk:
        return None
    for key in (ssk, ssk + "T", ssk.rstrip("T")):
        eski = ch_to_eski.get(key) or ch_to_eski.get(nk(key))
        if eski:
            h = lookup_ham(ham, eski)
            if h:
                return h
        if nk(key) in ham:
            return ham[nk(key)]
    return None


def process(
    campaign_path: Path,
    ham_path: Path,
    master_path: Path,
    dry_run: bool = False,
    kargo: Decimal = KARGO_TL,
    indirim_pct: Optional[Decimal] = None,
    skip_profit_check: bool = False,
    delete_skip_rows: bool = True,
) -> Tuple[Path, List[str]]:
    report: List[str] = []
    if skip_profit_check:
        ham = {}
        ch_to_eski = {}
        report.append("HAM: ATLANDI (skip-profit-check)")
        report.append("MASTER köprü: ATLANDI")
    else:
        ham = load_ham(ham_path)
        ch_to_eski = load_master_ch_to_eski(master_path)
        report.append(f"HAM: {ham_path.name} ({len(ham)} ürün)")
        report.append(f"MASTER köprü: {len(ch_to_eski)} KOD")
    report.append(f"Kampanya: {campaign_path.name}")
    report.append("Yazılan fiyat: Girebileceğiniz max. fiyat (birebir)")
    if indirim_pct is not None:
        report.append(
            f"Kâr hesabı indirimi: %{indirim_pct} → efektif = max × (1 - {indirim_pct}/100)"
        )
    else:
        report.append("Kâr hesabı indirimi: yok (efektif = max)")
    report.append(f"Kargo: {kargo} TL | KDV%{KDV_PCT} Stopaj%{STOPAJ_PCT} Platform%{PLATFORM_PCT}")
    if skip_profit_check:
        report.append("Kâr kontrolü: KAPALI")
    if delete_skip_rows:
        report.append("Fiyat yazılmayan satırlar: SİLİNİR (boş bırakılmaz)")
    else:
        report.append("Fiyat yazılmayan satırlar: boş bırakılır (--keep-skip-rows)")


    ts = datetime.now().strftime("%d.%m.%Y_%H%M")
    ind_tag = f"_ind{indirim_pct}" if indirim_pct is not None else ""
    out = desktop() / f"{ts}_HB_Kampanya_Fiyat_Dolu{ind_tag}.xlsx"
    if not dry_run:
        shutil.copy2(campaign_path, out)
        wb = openpyxl.load_workbook(out)
    else:
        wb = openpyxl.load_workbook(campaign_path)

    sheet_name = "Listelerim" if "Listelerim" in wb.sheetnames else wb.sheetnames[0]
    ws = wb[sheet_name]
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]

    c_ad = find_col(headers, "Ürün Adı", "Urun Adi")
    c_marka = find_col(headers, "Marka")
    c_ssk = find_col(headers, "Satıcı stok kodu", "Satici stok kodu", "Satıcı Stok Kodu")
    c_max = find_col(headers, "Girebileceğiniz max. fiyat", "Girebileceginiz max. fiyat", "max. fiyat")
    c_mevcut = find_col(headers, "Mevcut satış fiyatı", "Mevcut satis fiyati")
    c_kom = find_col(headers, "Güncel Komisyon Oranı", "Guncel Komisyon Orani")
    c_ind = find_col(headers, "İndirimli Komisyon Oranı", "Indirimli Komisyon Orani")
    c_kamp = find_col(
        headers,
        "Kampanyanın uygulanacağı fiyat",
        "Kampanyanin uygulanacagi fiyat",
        "Kampanyanın uygulanacağı fiyat (Bu fiyat ekran üzerinden hesaplanacaktır)",
        "uygulanacağı fiyat",
        "uygulanacagi fiyat",
    )

    if not c_kamp:
        for i, h in enumerate(headers, 1):
            hn = nk(h).replace(" ", "") if h else ""
            if "UYGULANACAGI" in hn or "UYGULANACAĞI" in hn:
                c_kamp = i
                break
    if not c_kamp:

        if headers and headers[-1] and "FIYAT" in nk(headers[-1]):
            c_kamp = len(headers)

    if not c_ssk or not c_max or not c_ind or not c_kamp:
        raise ValueError(
            f"Zorunlu kolon eksik. ssk={c_ssk} max={c_max} ind={c_ind} kamp={c_kamp} headers={headers}"
        )

    kamp_h = nk(headers[c_kamp - 1] if c_kamp <= len(headers) else "").replace(" ", "")
    if kamp_h.startswith("SKU"):
        raise ValueError(f"Kampanya kolonu yanlış SKU'ya denk geldi (col {c_kamp}): {headers[c_kamp-1]}")

    stats = Counter()
    written = 0
    details: List[str] = []
    rows_to_delete: List[int] = []

    for row in range(2, ws.max_row + 1):
        ssk = ws.cell(row, c_ssk).value
        if not ssk:
            continue
        ssk = str(ssk).strip()
        ad = str(ws.cell(row, c_ad).value or "") if c_ad else ""
        marka = str(ws.cell(row, c_marka).value or "") if c_marka else ""
        max_f = to_dec(ws.cell(row, c_max).value)
        ind = to_dec(ws.cell(row, c_ind).value)
        mevcut = to_dec(ws.cell(row, c_mevcut).value) if c_mevcut else None

        stats["rows"] += 1

        if max_f is None or max_f <= 0:
            stats["skip_no_max"] += 1
            if delete_skip_rows:
                rows_to_delete.append(row)
            continue


        kamp_yaz = q2(max_f)


        if indirim_pct is not None and indirim_pct > 0:
            efektif = q2(max_f * (Decimal("100") - indirim_pct) / Decimal("100"))
        else:
            efektif = kamp_yaz

        bk = brand_key(marka, ad)
        if not bk or bk not in ISKONTO:
            stats["skip_brand"] += 1
            if delete_skip_rows:
                rows_to_delete.append(row)
            continue
        iskonto = ISKONTO[bk]

        h = ham_for_ssk(ssk, ch_to_eski, ham)
        if not h:
            stats["skip_no_ham"] += 1
            if delete_skip_rows:
                rows_to_delete.append(row)
            continue

        qty = pack_qty(ad)

        maliyet = h["fiyat"] * Decimal(qty) * (Decimal("100") - iskonto) / Decimal("100")
        maliyet = q2(maliyet)


        kom_orani = ind
        if kom_orani is None and c_kom:
            kom_orani = to_dec(ws.cell(row, c_kom).value)
        if kom_orani is None:
            if skip_profit_check:
                kom_orani = Decimal("0")
            else:
                stats["skip_no_ind_kom"] += 1
                if delete_skip_rows:
                    rows_to_delete.append(row)
                continue


        det = hesapla_net(efektif, kom_orani)
        net = det["net"]
        net_kargo = q2(net - kargo)
        kar = q2(net_kargo - maliyet)

        if (not skip_profit_check) and kar < 0:
            stats["skip_zarar"] += 1
            if len(details) < 15:
                details.append(
                    f"ZARAR {ssk} {marka}: max={max_f} efektif={efektif} "
                    f"(ind%{indirim_pct}) net={net} -kargo={net_kargo} "
                    f"maliyet={maliyet} kar={kar} (ham={h['fiyat']}×{qty} iskonto%{iskonto})"
                )
            if delete_skip_rows:
                rows_to_delete.append(row)
            elif not dry_run:
                ws.cell(row, c_kamp).value = None
            continue


        if not dry_run:
            ws.cell(row, c_kamp).value = float(kamp_yaz)
        written += 1
        stats["written"] += 1
        stats[f"brand_{bk}"] += 1
        if len(details) < 20:
            details.append(
                f"OK {ssk} {bk}: max=yazılan={kamp_yaz} efektif={efektif} "
                f"ind%={indirim_pct} kom%{kom_orani} net={net} kar={kar} | {ad[:40]}"
            )


    deleted = 0
    if not dry_run and delete_skip_rows and rows_to_delete:
        for r in sorted(set(rows_to_delete), reverse=True):
            ws.delete_rows(r, 1)
            deleted += 1
        stats["deleted_rows"] = deleted

    if not dry_run:
        wb.save(out)
    wb.close()

    report.append(f"Yazılan kampanya fiyatı: {written}")
    if delete_skip_rows:
        report.append(f"Silinen satır (fiyat yazılmayan): {deleted}")
    report.append(f"İstatistik: {dict(stats)}")
    report.append("--- Örnekler ---")
    report.extend(details)
    if not dry_run:
        report.append(f"Çıktı: {out}")
    else:
        report.append("DRY-RUN: dosya yazılmadı")
    return out, report


def parse_indirim_from_text(text: str) -> Optional[Decimal]:

    if not text:
        return None
    m = re.search(r"%\s*(\d+(?:[.,]\d+)?)", text)
    if not m:
        m = re.search(r"(?:yuzde|yüzde|indirim(?:i)?)\s*%?\s*(\d+(?:[.,]\d+)?)", text, re.I)
    if not m:
        return None
    return Decimal(m.group(1).replace(",", "."))


def main():
    ap = argparse.ArgumentParser(
        description="HB kampanya şablonu doldur (%% indirim + komisyon + iskonto)"
    )
    ap.add_argument("--campaign", "--sablon", dest="campaign", help="HB kampanya Excel yolu")
    ap.add_argument("--ham", help="HAM fiyat Excel yolu")
    ap.add_argument("--master", default=str(MASTER), help="MASTER_BIRLESIK (CH→ESKİ KOD)")
    ap.add_argument("--kargo", type=float, default=float(KARGO_TL), help="Kargo TL (varsayılan 110)")
    ap.add_argument(
        "--indirim",
        type=str,
        default=None,
        help="Kampanya sepet/ürün indirim yüzdesi (örn 10). "
        "Şablona yazılmaz; sadece kâr hesabında efektif=max×(1-indirim/100) için.",
    )
    ap.add_argument(
        "--prompt",
        type=str,
        default=None,
        help='Doğal dil: "kampanyanın %%10 indirimi var, şablon: C:/..."',
    )
    ap.add_argument(
        "--skip-profit-check",
        action="store_true",
        help="Kâr kontrolünü atla (sadece indirimli fiyatı yaz)",
    )
    ap.add_argument(
        "--keep-skip-rows",
        action="store_true",
        help="Fiyat yazılmayan satırları silme, boş bırak (eski davranış). "
        "Varsayılan: sil → HB yüklemede eksik veri hatası olmaz.",
    )
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    print("=" * 60)
    print("HB KAMPANYA ŞABLONU DOLDUR — % indirim + komisyon + iskonto")
    print("=" * 60)


    indirim = None
    camp_arg = args.campaign
    if args.prompt:
        indirim = parse_indirim_from_text(args.prompt)

        mpath = re.search(
            r'([A-Za-z]:\\[^\n"\'<>|*?]+\.xlsx(?:\.xlsx)?)',
            args.prompt,
        )
        if not mpath:
            mpath = re.search(r'(/[^\n"\']+\.xlsx)', args.prompt)

        if not mpath:
            mpath = re.search(
                r'konumu?\s*[:=]\s*["\']?([A-Za-z]:\\[^\n"\']+\.xlsx)',
                args.prompt,
                re.I,
            )
        if mpath and not camp_arg:
            camp_arg = mpath.group(1).strip().strip('"').strip("'")

    if args.indirim is not None:
        indirim = Decimal(str(args.indirim).replace(",", ".").replace("%", "").strip())

    camp = resolve_campaign(camp_arg)
    ham = resolve_ham(args.ham)
    print(f"Kampanya şablonu: {camp}")
    print(f"İndirim %: {indirim if indirim is not None else '(yok → max-0.5)'}")
    print(f"HAM: {ham}")
    print(f"MASTER: {args.master}")
    print(f"KOMISYON formül: {KOMISYON_DIR / 'KOMISYON.py'}")

    out, report = process(
        camp,
        ham,
        Path(args.master),
        dry_run=args.dry_run,
        kargo=Decimal(str(args.kargo)),
        indirim_pct=indirim,
        skip_profit_check=args.skip_profit_check,
        delete_skip_rows=not args.keep_skip_rows,
    )
    for line in report:
        print(line)

    rap = desktop() / f"{datetime.now().strftime('%d.%m.%Y')}_HB_Kampanya_Raporu.txt"
    rap.write_text("\n".join(report), encoding="utf-8")
    print(f"Rapor: {rap}")
    if not args.dry_run:
        print(f"Dolu şablon: {out}")
    print("TAMAM")


if __name__ == "__main__":
    main()
