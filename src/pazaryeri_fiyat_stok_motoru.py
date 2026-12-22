#!/usr/bin/env python3


from __future__ import annotations
from os import getenv as _release_env

import argparse
import json
import os
import re
import shutil
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import openpyxl

try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    def _sessiz(e=None, derinlik=1):
        return None


ROOT = Path(__file__).resolve().parent.parent


BASE = ROOT / "data" / "sablonlar" / "YEDEK"
DESKTOPS = [ROOT / "data" / "fiyat_stok_cikti"]
TMP = ROOT / "data" / "_fiyat_stok_tmp"
MASTER_BIRLESIK = BASE / "MASTER_BIRLESIK.xlsx"
TPL: dict = {}
DUMP: dict = {}
VALID_MARKETS = {"trendyol", "hepsiburada", "n11", "pazarama", "idefix", "koctas", "ptt"}


def yapilandir(base: Path | None = None, cikti: Path | None = None, tmp: Path | None = None) -> None:

    global BASE, DESKTOPS, TMP, MASTER_BIRLESIK, TPL, DUMP
    BASE = Path(base) if base else BASE
    if cikti:
        DESKTOPS = [Path(cikti)]
    if tmp:
        TMP = Path(tmp)
    MASTER_BIRLESIK = BASE / "MASTER_BIRLESIK.xlsx"
    PS = BASE / "Pazaryeri Sablonlari"
    TPL = {
        "trendyol": PS / "Trendyol Sablonlar/Price_And_Stock_Update.xlsx",
        "hb_fiyat": PS / "Hepsiburada Sablonlar/FiyatGuncellemeSablonu.xlsx",
        "hb_stok": PS / "Hepsiburada Sablonlar/StokGuncellemeSablonu.xlsx",
        "pazarama": PS / "Pazarama Sablonlar/Fiyat ve Stok Guncelleme.xlsx",
        "n11": PS / "n11.xlsx",
        "idefix": PS / "idefix Sablonlar/stok-fiyat-guncelleme.xlsx",
        "koctas": PS / "Koctas Sablonlar/YUKLU URUN DOKUMU/offers-import.xlsx",
        "ptt": PS / "ptt.xlsx",
    }
    DUMP = {
    "ptt": PS / "YUKLU URUN DOKUMU/ptt.xlsx",
    "hb": PS / "YUKLU URUN DOKUMU/hb.xlsx",
    "n11": PS / "YUKLU URUN DOKUMU/n11.xlsx",
    "idefix": PS / "YUKLU URUN DOKUMU/idefix.xlsx",
    "koctas": PS / "YUKLU URUN DOKUMU/koctas.xlsx",
    }


yapilandir()


def desktop() -> Path:
    for d in DESKTOPS:
        if d.exists():
            return d
    return DESKTOPS[0]


def master_fiyat_int(x: float) -> int:

    if x is None or x <= 0:
        return 0
    return int(round(float(x)))


y5_int = master_fiyat_int


def to_float(v) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        f = float(v)
        return f if f > 0 else None
    except (TypeError, ValueError):
        return None


def to_int_stok(v) -> int:
    if v is None or v == "":
        return 0
    try:
        return max(0, int(float(v)))
    except (TypeError, ValueError):
        return 0


try:
    from src.paket import paket_stok as _paket_stok
except ImportError:
    from paket import paket_stok as _paket_stok


def pack_size_from_name(ad: str, sql_ad: Optional[str] = None) -> Optional[int]:

    return _paket_stok(ad, sql_ad)


def norm_header(s) -> str:
    if s is None:
        return ""
    t = str(s).strip().replace("İ", "i").replace("I", "ı")
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().lower()


def norm_kod(v) -> str:
    if v is None:
        return ""
    return str(v).strip()


def norm_barkod(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        try:
            return str(int(v))
        except Exception:
            return str(v).strip()
    s = str(v).strip()
    if s.endswith(".0") and s[:-2].replace("-", "").isdigit():
        s = s[:-2]
    return s


def set_barkod_cell(cell, value: str):
    cell.value = str(value) if value is not None else ""
    cell.number_format = "0"


def find_col(headers: List[Any], *names: str) -> Optional[int]:

    nh = [norm_header(h) for h in headers]
    targets = [norm_header(n) for n in names]
    for i, h in enumerate(nh):
        for t in targets:
            if t and h == t:
                return i + 1
    for i, h in enumerate(nh):
        for t in targets:
            if t and t in h:
                return i + 1
    return None


def copy_to_tmp(src: Path, name: str) -> Path:
    TMP.mkdir(parents=True, exist_ok=True)
    dst = TMP / name
    shutil.copy2(src, dst)
    return dst


def save_out(tmp: Path, out: Path):
    if out.exists():
        try:
            out.unlink()
        except OSError:
            pass
    shutil.copy2(tmp, out)


def find_fx(date_str: str) -> Optional[Path]:

    candidates: List[Path] = []
    patterns = [
        f"{date_str}.xlsx",
        f"{date_str}.xlsx.xlsx",
        f"{date_str}.XLSX",
    ]
    for desk in DESKTOPS:
        if not desk.exists():
            continue
        for pat in patterns:
            p = desk / pat
            if p.exists():
                candidates.append(p)

        for p in desk.glob(f"{date_str}*.xlsx*"):
            if p.is_file() and "Rapor" not in p.name and "Guncelleme" not in p.name:
                candidates.append(p)


    seen = set()
    uniq = []
    for p in candidates:
        rp = p.resolve()
        if rp not in seen:
            seen.add(rp)
            uniq.append(p)

    for p in uniq:
        if _is_fx_file(p):
            return p

        print(f"  [atla] MASTER/şablon benzeri, FX değil: {p.name}")
    return None


def _is_fx_file(path: Path) -> bool:
    try:
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    except Exception:
        return False
    try:
        names = wb.sheetnames

        market_sheets = {"trendyol", "hepsiburada", "n11", "pazarama", "idefix", "koctas", "ptt"}
        lower = {n.lower() for n in names}
        if len(market_sheets & lower) >= 3:
            return False
        ws = wb[names[0]]
        row1 = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), None)
        if not row1:
            return False
        headers = [norm_header(h) for h in row1]
        has_miktar = any("miktar" in h or h == "stok" or h == "adet" for h in headers)
        has_kod = any(h in ("kod", "stok kodu", "urun kodu", "ürün kodu") or "kod" in h for h in headers)
        return has_miktar and has_kod
    finally:
        wb.close()


def load_fx_stock(path: Path) -> Dict[str, int]:

    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = ws.iter_rows(min_row=1, values_only=True)
    header = next(rows, None)
    if not header:
        wb.close()
        return {}
    headers = list(header)
    c_kod = find_col(headers, "KOD", "Stok Kodu", "Ürün Kodu", "URUN KODU")
    c_mik = find_col(headers, "MİKTAR", "Miktar", "MIKTAR", "Stok", "Adet")
    if not c_kod or not c_mik:

        c_kod, c_mik = 1, 2
        print("  [uyarı] FX header belirsiz — col1=KOD col2=MİKTAR varsayıldı")
    out: Dict[str, int] = {}
    for r in rows:
        if not r or len(r) < max(c_kod, c_mik):
            continue
        kod = norm_kod(r[c_kod - 1])
        if not kod:
            continue
        st = to_int_stok(r[c_mik - 1])
        keys = {kod, kod.upper(), kod.lower()}

        if not kod.upper().startswith("CLH") and not kod.upper().startswith("CH"):
            keys.add("CLH" + kod)
            keys.add("CLH" + kod.lstrip("0"))
        if kod.upper().startswith("CLH"):
            keys.add(kod[3:])
        for k in keys:
            if k:
                out[k] = st
    wb.close()
    return out


class Product:
    __slots__ = ("kod", "eski_kod", "barkod", "eski_barkod", "ad", "fiyat", "stok", "kategori")

    def __init__(self):
        self.kod = ""
        self.eski_kod = ""
        self.barkod = ""
        self.eski_barkod = ""
        self.ad = ""
        self.fiyat = 0
        self.stok = 0
        self.kategori = ""


def load_master_maps(paths: List[Path]) -> Tuple[Dict[str, Product], Dict[str, str], Dict[str, str]]:

    by_kod: Dict[str, Product] = {}
    by_barkod: Dict[str, str] = {}
    by_eski_barkod: Dict[str, str] = {}

    for mp in paths:
        if not mp.exists():
            print(f"  [uyarı] MASTER yok: {mp}")
            continue
        print(f"  MASTER okunuyor: {mp.name}")
        wb = openpyxl.load_workbook(mp, data_only=True, read_only=True)
        for sn in wb.sheetnames:
            ws = wb[sn]
            rows = ws.iter_rows(min_row=1, values_only=True)
            header = next(rows, None)
            if not header:
                continue
            headers = list(header)

            c_kod = find_col(headers, "KOD")
            c_eski = find_col(headers, "ESKİ KOD", "ESKI KOD")
            c_barkod = find_col(headers, "BARKOD")
            c_eski_b = find_col(headers, "ESKİ BARKOD", "ESKI BARKOD", "ESKİ_BARKOD")
            c_fiyat = find_col(headers, "Fiyat", "FIYAT")
            c_stok = find_col(headers, "Stok", "STOK")
            c_ad = find_col(headers, "Ürün Adı", "Urun Adi", "ÜRÜN ADI")
            c_kat = find_col(headers, "Kategori")
            if not c_kod or not c_fiyat:
                continue
            for r in rows:
                if not r or not r[c_kod - 1]:
                    continue
                kod = norm_kod(r[c_kod - 1])
                if not kod.upper().startswith("CH") and not kod.upper().startswith("CLH"):

                    pass
                p = by_kod.get(kod) or Product()
                p.kod = kod
                if c_eski and r[c_eski - 1]:
                    p.eski_kod = norm_kod(r[c_eski - 1])
                if c_barkod and r[c_barkod - 1]:
                    p.barkod = norm_barkod(r[c_barkod - 1])
                if c_eski_b and r[c_eski_b - 1]:
                    p.eski_barkod = norm_barkod(r[c_eski_b - 1])
                if c_ad and r[c_ad - 1]:
                    p.ad = str(r[c_ad - 1]).strip()
                if c_kat and r[c_kat - 1]:
                    p.kategori = str(r[c_kat - 1]).strip()
                f = to_float(r[c_fiyat - 1]) if c_fiyat <= len(r) else None
                if f:
                    p.fiyat = f
                if c_stok and c_stok <= len(r):

                    p.stok = to_int_stok(r[c_stok - 1])
                by_kod[kod] = p
                if p.barkod:
                    by_barkod[p.barkod] = kod
                if p.eski_barkod:
                    by_eski_barkod[p.eski_barkod] = kod
                if p.eski_kod:
                    by_barkod.setdefault(p.eski_kod, kod)
        wb.close()
    return by_kod, by_barkod, by_eski_barkod


def apply_fx_to_products(by_kod: Dict[str, Product], fx: Dict[str, int]) -> Tuple[int, int]:

    hit = 0
    pack_div = 0
    for kod, p in by_kod.items():
        st = None
        for key in (kod, p.eski_kod, p.barkod, p.eski_barkod):
            if key and key in fx:
                st = fx[key]
                break
            if key and key.upper() in fx:
                st = fx[key.upper()]
                break
        if st is None and p.eski_kod:

            e = p.eski_kod
            if e.upper().startswith("CLH") and e[3:] in fx:
                st = fx[e[3:]]
        if st is not None:
            pack = pack_size_from_name(p.ad)
            if pack and pack >= 2:
                divided = int(st) // pack
                if divided != int(st):
                    pack_div += 1
                p.stok = divided
            else:
                p.stok = st
            hit += 1
    return hit, pack_div


OVERRIDE_ZERO_STOCK = set(filter(None, _release_env("KOKPIT_BLOCKED_BARCODES", '').split(",")))


def apply_stock_overrides(by_kod: Dict[str, Product], report: List[str]) -> int:
    n = 0
    for p in by_kod.values():
        if not p:
            continue
        if (
            p.kod in OVERRIDE_ZERO_STOCK
            or p.eski_kod in OVERRIDE_ZERO_STOCK
            or p.barkod in OVERRIDE_ZERO_STOCK
            or p.eski_barkod in OVERRIDE_ZERO_STOCK
        ):
            if p.stok != 0:
                p.stok = 0
                n += 1
    if n:
        report.append(f"Stok istisnası nedeniyle {n} ürünün stoğu sıfırlandı.")
    return n


def write_master_stocks(master_path: Path, by_kod: Dict[str, Product], report: List[str]):

    if not master_path.exists():
        report.append(f"MASTER yazılamadı (yok): {master_path}")
        return
    tmp = copy_to_tmp(master_path, f"M_stok_{datetime.now().strftime('%H%M%S')}.xlsx")
    wb = openpyxl.load_workbook(tmp)
    n = 0
    for sn in wb.sheetnames:
        ws = wb[sn]
        headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
        c_kod = find_col(headers, "KOD")
        c_stok = find_col(headers, "Stok", "STOK")
        if not c_kod or not c_stok:
            continue
        for ri in range(2, ws.max_row + 1):
            kod = norm_kod(ws.cell(ri, c_kod).value)
            if not kod or kod not in by_kod:
                continue
            ws.cell(ri, c_stok).value = by_kod[kod].stok
            n += 1
    wb.save(tmp)
    wb.close()
    shutil.copy2(tmp, master_path)
    report.append(f"MASTER stok yazıldı: {master_path.name} ({n} hücre)")


MASTER_SAYFA_PZ = {"trendyol": "ty", "hepsiburada": "hb"}


def _tam_sayi(v):

    f = float(v)
    return int(f) if f == int(f) else f


def _sayi(v) -> Optional[float]:
    if v is None or v == "" or isinstance(v, bool):
        return None
    try:
        return float(str(v).replace(",", ".")) if isinstance(v, str) else float(v)
    except (TypeError, ValueError):
        return None


def master_sayfa_pz(sayfa_adi) -> Optional[str]:
    ad = norm_header(sayfa_adi)
    for parca, pz in MASTER_SAYFA_PZ.items():
        if parca in ad:
            return pz
    return None


def write_master_fiyat_stok(master_path: Path, by_kod: Dict[str, Product], report: List[str],
                            muaf_kod: Optional[Dict[str, set]] = None, yedek_dizin: Optional[Path] = None) -> dict:

    master_path = Path(master_path)
    out: dict = {"fiyat": 0, "stok": 0, "sayfa": 0, "satir": 0, "degisti": False, "yedek": None, "hata": None,
                 "kilitli": False, "dosya": master_path.name}
    if not master_path.exists():
        out["hata"] = f"MASTER yok: {master_path}"
        report.append(f"MASTER yazılamadı (yok): {master_path}")
        return out
    muaf_kod = muaf_kod or {}
    genel = {str(k).strip().upper() for k in (muaf_kod.get("*") or ()) if str(k).strip()}
    try:
        wb = openpyxl.load_workbook(master_path)
    except Exception as e:
        _sessiz(e)
        out["hata"] = f"MASTER okunamadı: {type(e).__name__}: {str(e)[:120]}"
        report.append(out["hata"])
        return out
    tmp = None
    try:
        for sn in wb.sheetnames:
            ws = wb[sn]
            headers = [ws.cell(1, c).value for c in range(1, (ws.max_column or 1) + 1)]
            c_kod = find_col(headers, "KOD")
            c_stok = find_col(headers, "Stok", "STOK")
            c_fiyat = find_col(headers, "Fiyat", "FIYAT")
            if not c_kod or not (c_stok or c_fiyat):
                continue
            out["sayfa"] += 1
            pz = master_sayfa_pz(sn)
            pz_muaf = {str(k).strip().upper() for k in (muaf_kod.get(pz) or ()) if str(k).strip()} if pz else set()
            for ri in range(2, (ws.max_row or 1) + 1):
                kod = norm_kod(ws.cell(ri, c_kod).value)
                if not kod or kod not in by_kod:
                    continue
                p = by_kod[kod]
                out["satir"] += 1
                if c_stok:
                    yeni_stok = to_int_stok(p.stok)
                    h = ws.cell(ri, c_stok)
                    eski = _sayi(h.value)
                    if eski is None or int(eski) != yeni_stok:
                        h.value = yeni_stok
                        out["stok"] += 1
                if c_fiyat and p.fiyat and float(p.fiyat) > 0:
                    ku = kod.upper()
                    if ku in genel or ku in pz_muaf:
                        continue
                    yeni_fiyat = _tam_sayi(p.fiyat)
                    h = ws.cell(ri, c_fiyat)
                    eski = _sayi(h.value)
                    if eski is None or abs(eski - float(yeni_fiyat)) >= 0.005:
                        h.value = yeni_fiyat
                        out["fiyat"] += 1
        if not (out["fiyat"] or out["stok"]):
            report.append(f"MASTER değişiklik yok: {master_path.name} ({out['satir']} satır eşleşti, dosyaya dokunulmadı)")
            return out
        if yedek_dizin is not None:
            yd = Path(yedek_dizin)
            yedek = yd / f"MASTER_{datetime.now().strftime('%Y%m%d')}.xlsx"
            try:
                yd.mkdir(parents=True, exist_ok=True)
                if not yedek.exists():
                    shutil.copy2(master_path, yedek)
                    out["yedek"] = str(yedek)
            except OSError as e:
                _sessiz(e)
                out["hata"] = f"MASTER yedeği alınamadı ({yedek.name}: {str(e)[:100]}) — yazılmadı"
                report.append(out["hata"])
                out["fiyat"] = out["stok"] = 0
                return out
        TMP.mkdir(parents=True, exist_ok=True)
        tmp = TMP / f"M_fs_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.xlsx"
        wb.save(tmp)
    finally:
        wb.close()
    gecici = master_path.with_name(master_path.name + ".yeni")
    try:
        shutil.copy2(tmp, gecici)
        os.replace(gecici, master_path)
    except OSError as e:
        _sessiz(e)
        out["kilitli"] = isinstance(e, PermissionError)
        out["hata"] = ("MASTER kilitli (Excel'de açık?) — yazılamadı" if out["kilitli"]
                       else f"MASTER yazılamadı: {type(e).__name__}: {str(e)[:120]}")
        out["fiyat"] = out["stok"] = 0
        try:
            if gecici.exists():
                gecici.unlink()
        except OSError as e2:
            _sessiz(e2)
        report.append(out["hata"])
        return out
    out["degisti"] = True
    report.append(f"MASTER fiyat+stok yazıldı: {master_path.name} ({out['fiyat']} fiyat, {out['stok']} stok, "
                  f"{out['sayfa']} sayfa)" + (f" · yedek {Path(out['yedek']).name}" if out["yedek"] else ""))
    return out


def tmp_temizle(desen: str = "M_fs_*.xlsx", tut: int = 3) -> int:

    try:
        dosyalar = sorted(TMP.glob(desen), key=lambda p: p.stat().st_mtime)
    except OSError as e:
        _sessiz(e)
        return 0
    silinen = 0
    for p in (dosyalar[:-tut] if tut > 0 else dosyalar):
        try:
            p.unlink()
            silinen += 1
        except OSError as e:
            _sessiz(e)
    return silinen


def write_trendyol(by_kod: Dict[str, Product], date_str: str, report: List[str]) -> Optional[Path]:

    alias_path = ROOT / "config" / "trendyol_barkod_esleme.json"
    aliases = json.loads(alias_path.read_text(encoding="utf-8")) if alias_path.is_file() else {}
    if not isinstance(aliases, dict) or any(
        barcode is not None and (not isinstance(barcode, str) or not re.fullmatch(r"6[0-9]{12}", barcode))
        for barcode in aliases.values()
    ):
        raise ValueError("Trendyol barkod eşleşme dosyası geçersiz")
    reserved = {barcode: code for code, barcode in aliases.items() if barcode is not None}
    if len(reserved) != sum(barcode is not None for barcode in aliases.values()):
        raise ValueError("Trendyol barkod eşleşmesinde bir barkod birden çok koda verilmiş")
    src = TPL["trendyol"]
    if not src.exists():
        report.append(f"Trendyol: şablon yok {src}")
        return None
    out = desktop() / f"{date_str}_Trendyol_Fiyat_Stok_Guncelleme.xlsx"
    tmp = copy_to_tmp(src, out.name)
    wb = openpyxl.load_workbook(tmp)
    ws = wb["Güncelleme Bilgileri"] if "Güncelleme Bilgileri" in wb.sheetnames else wb.active


    c_barkod = c_fiyat = c_stok = None
    for c in range(1, (ws.max_column or 1) + 1):
        h = ws.cell(1, c).value
        if not h:
            continue
        s = str(h).lower()
        if c_barkod is None and s.startswith("barkod"):
            c_barkod = c
        if c_fiyat is None and ("satış fiyatı" in s or "tsf" in s) and "stok" not in s:
            c_fiyat = c
        if c_stok is None and "stok" in s and "adedi" in s:
            c_stok = c
    c_barkod = c_barkod or 1
    c_fiyat = c_fiyat or 2
    c_stok = c_stok or 3
    ncol = max(c_barkod, c_fiyat, c_stok)

    if ws.max_row > 1:
        for ri in range(2, ws.max_row + 1):
            for c in range(1, ncol + 1):
                ws.cell(ri, c).value = None
    ri = 2
    n = 0
    seen_barkods: set = set()
    skipped_dups = 0
    for kod, p in by_kod.items():
        barkod = aliases.get(kod, p.barkod)
        if not barkod or not barkod.startswith("6"):
            continue
        if (barkod in reserved and reserved[barkod] != kod) or barkod in seen_barkods:
            skipped_dups += 1
            continue
        seen_barkods.add(barkod)
        f = y5_int(p.fiyat)
        if f <= 0:
            continue
        set_barkod_cell(ws.cell(ri, c_barkod), barkod)
        ws.cell(ri, c_fiyat).value = f
        ws.cell(ri, c_stok).value = int(p.stok)
        ri += 1
        n += 1
    wb.save(tmp)
    wb.close()
    save_out(tmp, out)
    msg = f"Trendyol: {n} satır → {out.name}"
    if skipped_dups:
        msg += f" (duplicate barkod atlandı: {skipped_dups})"
    report.append(msg)
    return out


def _hb_rows() -> List[Tuple[str, str]]:

    p = DUMP["hb"]
    if not p.exists():
        return []
    wb = openpyxl.load_workbook(p, data_only=True, read_only=False)
    ws = wb["Listelerim"] if "Listelerim" in wb.sheetnames else wb.active
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    c_ssk = find_col(headers, "Satıcı Stok Kodu")
    c_sku = find_col(headers, "SKU")
    rows: List[Tuple[str, str]] = []
    seen = set()
    if not c_ssk or not c_sku:
        wb.close()
        return rows
    for ri in range(2, ws.max_row + 1):
        ssk = norm_kod(ws.cell(ri, c_ssk).value)
        sku = norm_kod(ws.cell(ri, c_sku).value)
        if not ssk or not sku or ssk in seen:
            continue
        seen.add(ssk)
        rows.append((ssk, sku))
    wb.close()
    return rows


def _resolve_product(by_kod: Dict[str, Product], ssk: str) -> Optional[Product]:
    p = by_kod.get(ssk)
    if p:
        return p
    if ssk.endswith("T"):
        return by_kod.get(ssk[:-1])
    return by_kod.get(ssk + "T")


def write_hepsiburada(by_kod: Dict[str, Product], date_str: str, report: List[str]):
    hb_rows = _hb_rows()
    if not hb_rows:
        report.append("Hepsiburada: yüklü döküm/SKU map yok — atlandı")
        return

    def fill(kind: str, tpl_key: str, is_fiyat: bool):
        src = TPL[tpl_key]
        if not src.exists():
            report.append(f"HB {kind}: şablon yok")
            return
        out = desktop() / f"{date_str}_Hepsiburada_{kind}_Guncelleme.xlsx"
        tmp = copy_to_tmp(src, out.name)
        wb = openpyxl.load_workbook(tmp)
        ws = wb["Listelerim"] if "Listelerim" in wb.sheetnames else wb.active
        if ws.max_row > 1:
            for ri in range(2, ws.max_row + 1):
                for c in range(1, 4):
                    ws.cell(ri, c).value = None
        ri = 2
        n = 0
        for ssk, sku in hb_rows:
            p = _resolve_product(by_kod, ssk)
            if not p:
                continue
            ws.cell(ri, 1).value = sku
            ws.cell(ri, 2).value = ssk
            if is_fiyat:
                f = y5_int(p.fiyat)
                if f <= 0:
                    continue
                ws.cell(ri, 3).value = f
            else:
                ws.cell(ri, 3).value = int(p.stok)
            ri += 1
            n += 1
        wb.save(tmp)
        wb.close()
        save_out(tmp, out)
        report.append(f"Hepsiburada {kind}: {n} satır → {out.name}")

    fill("Fiyat", "hb_fiyat", True)
    fill("Stok", "hb_stok", False)


def write_n11(by_kod: Dict[str, Product], date_str: str, report: List[str]):
    src = TPL["n11"]
    if not src.exists():
        report.append("N11: şablon yok")
        return
    out = desktop() / f"{date_str}_N11_Fiyat_Stok_Guncelleme.xlsx"
    tmp = copy_to_tmp(src, out.name)
    wb = openpyxl.load_workbook(tmp)
    ws = wb.active
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    c_kod = find_col(headers, "Stok Kodu")
    c_piyasa = find_col(headers, "Piyasa Satış Fiyatı")
    c_n11 = find_col(headers, "N11 Satış Fiyatı")
    c_stok = find_col(headers, "Stok")
    c_para = find_col(headers, "Para Birimi")
    if not c_kod:
        report.append("N11: Stok Kodu kolonu yok")
        wb.close()
        return


    dump = DUMP["n11"]
    kod_list: List[str] = []
    if dump.exists():
        wbd = openpyxl.load_workbook(dump, data_only=True)
        if "Ürün Bilgileri Güncelle" in wbd.sheetnames:
            wsd = wbd["Ürün Bilgileri Güncelle"]
        else:
            wsd = wbd.active
        hd = [wsd.cell(1, c).value for c in range(1, wsd.max_column + 1)]
        cd = find_col(hd, "Stok Kodu")
        if cd:
            seen = set()
            for ri in range(2, wsd.max_row + 1):
                k = norm_kod(wsd.cell(ri, cd).value)
                if k and k not in seen:
                    seen.add(k)
                    kod_list.append(k)
        wbd.close()

    if ws.max_row > 1:
        for ri in range(2, ws.max_row + 1):
            for c in range(1, ws.max_column + 1):
                ws.cell(ri, c).value = None
    n = 0
    ri = 2
    for k in kod_list:
        p = by_kod.get(k) or by_kod.get(k[:-1] if k.endswith("T") else k + "T")
        if not p:
            continue
        f = y5_int(p.fiyat)
        ws.cell(ri, c_kod).value = k
        if c_piyasa:
            ws.cell(ri, c_piyasa).value = f
        if c_n11:
            ws.cell(ri, c_n11).value = f
        if c_stok:
            ws.cell(ri, c_stok).value = int(p.stok)
        if c_para:
            ws.cell(ri, c_para).value = "TRY"
        ri += 1
        n += 1
    wb.save(tmp)
    wb.close()
    save_out(tmp, out)
    report.append(f"N11: {n} satır güncellendi → {out.name}")


def write_pazarama(by_kod: Dict[str, Product], date_str: str, report: List[str]):
    src = TPL["pazarama"]
    if not src.exists():
        report.append("Pazarama: şablon yok")
        return
    out = desktop() / f"{date_str}_Pazarama_Fiyat_Stok_Guncelleme.xlsx"
    tmp = copy_to_tmp(src, out.name)
    wb = openpyxl.load_workbook(tmp)
    ws = wb.active

    if ws.max_row > 1:
        for ri in range(2, ws.max_row + 1):
            for c in range(1, 8):
                ws.cell(ri, c).value = None
    ri = 2
    n = 0
    seen_barkods: set = set()
    skipped_dups = 0
    for kod, p in by_kod.items():
        if not p.barkod:
            continue
        if p.barkod in seen_barkods:
            skipped_dups += 1
            continue
        seen_barkods.add(p.barkod)
        f = y5_int(p.fiyat)
        if f <= 0:
            continue
        ws.cell(ri, 1).value = p.ad or ""
        set_barkod_cell(ws.cell(ri, 2), p.barkod)
        ws.cell(ri, 3).value = p.kategori or ""
        ws.cell(ri, 4).value = f
        ws.cell(ri, 5).value = f
        ws.cell(ri, 6).value = int(p.stok)
        ws.cell(ri, 7).value = kod
        ri += 1
        n += 1
    wb.save(tmp)
    wb.close()
    save_out(tmp, out)
    msg = f"Pazarama: {n} satır → {out.name}"
    if skipped_dups:
        msg += f" (duplicate barkod atlandı: {skipped_dups})"
    report.append(msg)


def resolve_idefix_dump() -> Optional[Path]:

    fixed = DUMP["idefix"]
    if fixed.exists():
        return fixed

    dirs = [
        BASE / "Pazaryeri Sablonlari/idefix Sablonlar/YUKLU URUN DOKUMU",
    ]
    cands: List[Path] = []
    for d in dirs:
        if not d.exists():
            continue
        for p in d.glob("*.xlsx"):
            name = p.name.upper()
            if "IDEFIX" in name or "URUNLERIM" in name or "ENVANTER" in name:
                cands.append(p)
    if not cands:
        return None
    cands.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return cands[0]


def write_idefix(
    by_kod: Dict[str, Product],
    by_barkod: Dict[str, str],
    by_eski_barkod: Dict[str, str],
    date_str: str,
    report: List[str],
):

    src = TPL["idefix"]
    dump = resolve_idefix_dump()
    if not src.exists():
        report.append("İdefix: şablon yok")
        return
    if not dump or not dump.exists():
        report.append("İdefix: yüklü döküm yok (Urunlerim-Listesi / YUKLU URUN DOKUMU)")
        return
    out = desktop() / f"{date_str}_Idefix_Fiyat_Stok_Guncelleme.xlsx"
    tmp = copy_to_tmp(src, out.name)
    wb = openpyxl.load_workbook(tmp)
    ws = wb["Ürün Listesi"] if "Ürün Listesi" in wb.sheetnames else wb.active
    if ws.max_row > 1:
        for ri in range(2, ws.max_row + 1):
            for c in range(1, 6):
                ws.cell(ri, c).value = None

    wbd = openpyxl.load_workbook(dump, data_only=True, read_only=True)
    wsd = wbd.active

    hd_row = next(wsd.iter_rows(min_row=1, max_row=1, values_only=True), None)
    if not hd_row:
        wbd.close()
        report.append(f"İdefix: dump boş header → {dump.name}")
        return
    hd = list(hd_row)
    c_bark = find_col(hd, "Barkod")
    c_ssk = find_col(hd, "Satıcı Stok Kodu", "Satici Stok Kodu", "Stok Kodu", "Seller Stock Code")
    if not c_bark:
        wbd.close()
        report.append(f"İdefix: dump'te Barkod kolonu yok → {dump.name}")
        return

    ri = 2
    n = 0
    miss = 0
    via_ssk = 0
    via_barkod = 0
    via_eski = 0
    seen_bark: set = set()

    for row in wsd.iter_rows(min_row=2, values_only=True):
        if not row:
            continue
        idefix_barkod = ""
        if c_bark and c_bark <= len(row):
            idefix_barkod = norm_barkod(row[c_bark - 1])
        if not idefix_barkod:
            continue

        if idefix_barkod in seen_bark:
            continue
        seen_bark.add(idefix_barkod)

        ssk = ""
        if c_ssk and c_ssk <= len(row) and row[c_ssk - 1] is not None:
            ssk = norm_kod(row[c_ssk - 1])

        p: Optional[Product] = None

        if ssk and ssk in by_kod:
            p = by_kod[ssk]
            via_ssk += 1

        if not p and idefix_barkod in by_barkod:
            p = by_kod.get(by_barkod[idefix_barkod])
            if p:
                via_barkod += 1

        if not p and idefix_barkod in by_eski_barkod:
            p = by_kod.get(by_eski_barkod[idefix_barkod])
            if p:
                via_eski += 1

        if not p:
            miss += 1
            continue

        f = y5_int(p.fiyat)

        set_barkod_cell(ws.cell(ri, 1), idefix_barkod)
        ws.cell(ri, 2).value = f
        ws.cell(ri, 3).value = f
        ws.cell(ri, 4).value = int(p.stok)
        ri += 1
        n += 1

    wbd.close()
    wb.save(tmp)
    wb.close()
    save_out(tmp, out)
    report.append(
        f"İdefix: {n} satır (dump={dump.name}; eşleşmeyen={miss}; "
        f"ssk={via_ssk} barkod={via_barkod} eski={via_eski}) → {out.name}"
    )


def write_koctas(by_kod: Dict[str, Product], by_barkod: Dict[str, str], by_eski_barkod: Dict[str, str], date_str: str, report: List[str]) -> Optional[Path]:

    src = TPL["koctas"]
    if not src.exists():
        report.append("Koçtaş: offers-import şablon yok")
        return None
    out = desktop() / f"{date_str}_Koctas_Fiyat_Stok_Guncelleme.xlsx"
    tmp = copy_to_tmp(src, out.name)
    wb = openpyxl.load_workbook(tmp)
    ws = wb["offers-import"] if "offers-import" in wb.sheetnames else wb.active


    hdr = [ws.cell(1, c).value for c in range(1, (ws.max_column or 1) + 1)]
    c_sku = find_col(hdr, "sku")
    c_price = find_col(hdr, "price")
    c_qty = find_col(hdr, "quantity")
    if not c_sku or not c_price or not c_qty:
        wb.close()
        report.append(f"Koçtaş: kolon bulunamadı (sku/price/quantity) → {out.name}")
        return None

    n = 0
    hit = 0
    miss = 0
    for ri in range(2, ws.max_row + 1):
        sku = norm_kod(ws.cell(ri, c_sku).value)
        if not sku:
            continue

        p: Optional[Product] = None
        if sku in by_eski_barkod:
            p = by_kod.get(by_eski_barkod[sku])
        if not p and sku in by_kod:
            p = by_kod[sku]
        if not p and sku.startswith("CLH") and sku[3:] in by_eski_barkod:
            p = by_kod.get(by_eski_barkod[sku[3:]])
        if not p and not sku.startswith("CLH") and ("CLH" + sku) in by_eski_barkod:
            p = by_kod.get(by_eski_barkod["CLH" + sku])
        if not p:
            miss += 1
            continue
        hit += 1
        f = y5_int(p.fiyat)
        if f > 0:
            ws.cell(ri, c_price).value = f
        ws.cell(ri, c_qty).value = int(p.stok)
        n += 1

    wb.save(tmp)
    wb.close()
    save_out(tmp, out)
    report.append(f"Koçtaş offers: {n} güncellendi (hit={hit} miss={miss}) → {out.name}")
    return out


def write_ptt(
    by_kod: Dict[str, Product],
    by_barkod: Dict[str, str],
    by_eski_barkod: Dict[str, str],
    date_str: str,
    report: List[str],
) -> Optional[Path]:

    src = TPL["ptt"]
    dump = DUMP["ptt"]
    if not src.exists():
        report.append("PTT: şablon yok")
        return None
    if not dump.exists():
        report.append("PTT: yüklü döküm yok (pttavm_urun_listesi)")
        return None
    out = desktop() / f"{date_str}_PTT_Fiyat_Stok_Guncelleme.xlsx"
    tmp = copy_to_tmp(src, out.name)
    wb = openpyxl.load_workbook(tmp)
    ws = wb["Ürünler"] if "Ürünler" in wb.sheetnames else wb.active

    if ws.max_row > 1:
        for ri in range(2, ws.max_row + 1):
            for c in range(1, 26):
                ws.cell(ri, c).value = None


    sh = [ws.cell(1, c).value for c in range(1, (ws.max_column or 1) + 1)]
    s_katid = find_col(sh, "Kategori id", "Kategori Id", "Kategori")
    s_ean = find_col(sh, "Barkod(EAN)", "Barkod (EAN)", "Barkod", "EAN")
    s_ssk = find_col(sh, "Satıcı Stok Kodu")
    s_ad = find_col(sh, "Ürün Ad", "Urun Ad")
    s_marka = find_col(sh, "Marka")
    s_stok = find_col(sh, "Stok Miktarı", "Stok Miktari", "Stok")
    s_fiyat = find_col(sh, "Fiyat (KDV Dahil)", "Fiyat (Kdv Dahil)")
    s_kdv = find_col(sh, "KDV Oran", "Kdv Oran")
    s_desi = find_col(sh, "Desi")
    s_resim1 = find_col(sh, "resim 1", "Resim 1")


    wbd = openpyxl.load_workbook(dump, data_only=True)
    wsd = wbd["Ürünler"] if "Ürünler" in wbd.sheetnames else wbd.active
    hd = [c.value for c in next(wsd.iter_rows(min_row=1, max_row=1))]
    c_uid = find_col(hd, "Ürün Id", "Urun Id", "Urun ID")
    c_ad = find_col(hd, "Ürün Ad", "Urun Ad")
    c_ean = find_col(hd, "Ean", "EAN", "Barkod")
    c_ssk = find_col(hd, "Satıcı Stok Kodu", "Satici Stok Kodu")
    c_marka = find_col(hd, "Marka")
    c_katid = find_col(hd, "Kategori Id", "Kategori id", "Kategori")
    c_kdv = find_col(hd, "KDV Oran", "Kdv Oran")
    c_desi = find_col(hd, "Desi")


    gorsel_map: Dict[str, str] = {}
    if "Görseller" in wbd.sheetnames:
        wg = wbd["Görseller"]
        gh = [c.value for c in next(wg.iter_rows(min_row=1, max_row=1))]
        g_uid = find_col(gh, "Ürün Id", "Urun Id")
        g_url = find_col(gh, "Görsel", "Gorsel") or 2
        for r in wg.iter_rows(min_row=2, values_only=True):
            if r and g_uid and g_uid <= len(r) and r[g_uid - 1] is not None:
                url = r[g_url - 1] if g_url and g_url <= len(r) else None
                gorsel_map[str(r[g_uid - 1]).strip()] = url

    ri = 2
    n = 0
    miss = 0
    via_ssk = 0
    via_eski_kod = 0
    via_ean = 0
    via_eski_ean = 0
    seen: set = set()

    for row in wsd.iter_rows(min_row=2, values_only=True):
        if not row:
            continue
        uid = str(row[c_uid - 1]).strip() if c_uid and c_uid <= len(row) else ""
        ssk = norm_kod(row[c_ssk - 1]) if c_ssk and c_ssk <= len(row) else ""
        ean = norm_barkod(row[c_ean - 1]) if c_ean and c_ean <= len(row) else ""
        if not ssk and not ean:
            continue
        key = ssk or ean
        if key in seen:
            continue
        seen.add(key)

        p: Optional[Product] = None

        if ssk and ssk in by_kod:
            p = by_kod[ssk]
            via_ssk += 1

        if not p and ssk and ssk in by_barkod:
            p = by_kod.get(by_barkod[ssk])
            if p:
                via_eski_kod += 1

        if not p and ean and ean in by_barkod:
            p = by_kod.get(by_barkod[ean])
            if p:
                via_ean += 1

        if not p and ean and ean in by_eski_barkod:
            p = by_kod.get(by_eski_barkod[ean])
            if p:
                via_eski_ean += 1

        if not p:
            miss += 1
            continue

        f = y5_int(p.fiyat)

        if s_katid and c_katid and c_katid <= len(row):
            ws.cell(ri, s_katid).value = row[c_katid - 1]
        set_barkod_cell(ws.cell(ri, s_ean), p.barkod or ean)
        if s_ssk:
            ws.cell(ri, s_ssk).value = ssk
        if s_ad and c_ad and c_ad <= len(row):
            ws.cell(ri, s_ad).value = row[c_ad - 1]

        if s_marka and c_marka and c_marka <= len(row):
            ws.cell(ri, s_marka).value = row[c_marka - 1]
        if s_stok:
            ws.cell(ri, s_stok).value = int(p.stok)
        if s_fiyat:
            ws.cell(ri, s_fiyat).value = f
        if s_kdv and c_kdv and c_kdv <= len(row):
            ws.cell(ri, s_kdv).value = row[c_kdv - 1]
        if s_desi and c_desi and c_desi <= len(row):
            ws.cell(ri, s_desi).value = row[c_desi - 1]
        if s_resim1 and uid:
            ws.cell(ri, s_resim1).value = gorsel_map.get(uid)

        ri += 1
        n += 1

    wbd.close()
    wb.save(tmp)
    wb.close()
    save_out(tmp, out)
    report.append(
        f"PTT: {n} satır (eşleşmeyen={miss}; ssk={via_ssk} eski_kod={via_eski_kod} "
        f"ean={via_ean} eski_ean={via_eski_ean}) → {out.name}"
    )
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Pazaryeri fiyat+stok sync (Hermes)")
    ap.add_argument("--date", help="GG.AA.YYYY (varsayılan bugün)")
    ap.add_argument(
        "--markets",
        default="all",
        help="trendyol,hepsiburada,n11,pazarama,idefix,koctas veya all",
    )
    ap.add_argument(
        "--no-write-master",
        action="store_true",
        help="MASTER_BIRLESIK stok kolonuna yazma",
    )
    ap.add_argument(
        "--fx",
        help="FX dosya yolu (otomatik bulmayı ezer)",
    )
    args = ap.parse_args(argv)

    date_str = args.date or datetime.now().strftime("%d.%m.%Y")
    if args.markets.lower() == "all":
        markets = list(VALID_MARKETS)
    else:
        markets = [m.strip().lower() for m in args.markets.split(",") if m.strip() in VALID_MARKETS]

    report: List[str] = [
        f"Pazaryeri Fiyat+Stok Sync — {date_str}",
        f"Markets: {', '.join(markets)}",
        "",
    ]

    print("=" * 60)
    print(f"PAZARYERI FIYAT+STOK SYNC — {date_str}")
    print("=" * 60)


    print("\n[1] FX stok dökümü...")
    if args.fx:
        fx_path = Path(args.fx)
    else:
        fx_path = find_fx(date_str)
    fx_map: Dict[str, int] = {}
    if fx_path and fx_path.exists():
        print(f"  FX: {fx_path}")
        fx_map = load_fx_stock(fx_path)
        print(f"  FX stok key: {len(fx_map)}")
        report.append(f"FX: {fx_path} ({len(fx_map)} key)")
    else:
        msg = (
            f"FX bulunamadı (masaüstü {date_str}.xlsx). "
            "MASTER stokları kullanılacak. FX koyup tekrar çalıştır."
        )
        print(f"  [UYARI] {msg}")
        report.append("FX: YOK — master stok")


    print("\n[2] MASTER_BIRLESIK (yekpare)...")
    by_kod, by_barkod, by_eski_barkod = load_master_maps([MASTER_BIRLESIK])
    print(f"  ürün: {len(by_kod)} barkod: {len(by_barkod)} eski_barkod: {len(by_eski_barkod)}")
    report.append(f"MASTER ürün: {len(by_kod)}")

    if fx_map:
        hit, pack_div = apply_fx_to_products(by_kod, fx_map)
        print(f"  FX→ürün stok eşleşen: {hit}")
        report.append(f"FX stok eşleşen ürün: {hit}")
        if pack_div:
            print(f"  paket bölmesi (adet→paket): {pack_div} ürün")
            report.append(f"Paketli stok bölmesi: {pack_div} ürün (FX adet/paket adedi floor)")


    apply_stock_overrides(by_kod, report)

    if not args.no_write_master and fx_map:
        print("\n[3] MASTER_BIRLESIK stok yaz...")
        write_master_stocks(MASTER_BIRLESIK, by_kod, report)
    else:
        print("\n[3] MASTER stok yaz atlandı")


    print("\n[4] Şablonlar...")
    if "trendyol" in markets:
        write_trendyol(by_kod, date_str, report)
    if "hepsiburada" in markets:
        write_hepsiburada(by_kod, date_str, report)
    if "n11" in markets:
        write_n11(by_kod, date_str, report)
    if "pazarama" in markets:
        write_pazarama(by_kod, date_str, report)
    if "idefix" in markets:
        write_idefix(by_kod, by_barkod, by_eski_barkod, date_str, report)
    if "koctas" in markets:
        write_koctas(by_kod, by_barkod, by_eski_barkod, date_str, report)
    if "ptt" in markets:
        write_ptt(by_kod, by_barkod, by_eski_barkod, date_str, report)

    report_path = desktop() / f"{date_str}_Pazaryeri_Fiyat_Stok_Raporu.txt"
    report_path.write_text("\n".join(report), encoding="utf-8")
    print(f"\nRapor: {report_path}")
    print("TAMAM")
    for line in report:
        print(" ", line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
