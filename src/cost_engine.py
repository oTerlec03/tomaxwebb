from __future__ import annotations

import importlib.util
import json
import os
import re
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

import openpyxl


BASE = Path(__file__).resolve().parent.parent / "data"


_ONE_DRIVE = Path(os.environ.get("KOKPIT_ONEDRIVE_YEDEK")
                  or (Path.home() / "OneDrive" / "Masaüstü" / "Kokpit" / "YEDEK"))


def _ilk_varolan(*adaylar: Path) -> Path:
    for a in adaylar:
        if a.exists():
            return a
    return adaylar[0]


MASTER_PATH = _ilk_varolan(BASE / "MASTER_BIRLESIK.xlsx", _ONE_DRIVE / "MASTER_BIRLESIK.xlsx")


MASTER_EK_PATH = BASE / "MASTER_EK.xlsx"

SQL_SNAPSHOT_YOL = BASE / "sql_snapshot.json"
_SQL_HAM: dict = {"imza": None, "v": {}}


def _sql_ham(eski: str):

    try:
        imza = SQL_SNAPSHOT_YOL.stat().st_mtime_ns
    except OSError:
        return None
    if _SQL_HAM["imza"] != imza:
        v: dict = {}
        try:
            for u in json.loads(SQL_SNAPSHOT_YOL.read_text(encoding="utf-8")).get("urunler") or []:
                k = str(u.get("kod") or "").strip().upper()
                f = u.get("fiyat")
                if k and f:
                    v[k] = f
                    v.setdefault(k.replace("İ", "I"), f)
        except Exception as e:
            print(f"[cost] SQL anlık görüntüsü okunamadı ({e}) — SQL yedeği yok")
        _SQL_HAM.update(imza=imza, v=v)
    e = str(eski or "").strip().upper()
    if e.startswith("CLH"):
        e = e[3:]
    f = _SQL_HAM["v"].get(e) or _SQL_HAM["v"].get(e.replace("İ", "I"))
    try:
        return {"fiyat": Decimal(str(f))} if f and float(f) > 0 else None
    except Exception:
        return None
HAM_PATH = _ilk_varolan(BASE / "HAM_FIATLAR.xlsx", _ONE_DRIVE / "HAM_FIATLAR.xlsx")


HAM_KOPRU_YOL = Path(__file__).resolve().parent.parent / "config" / "ham_kopru.json"


def ham_kopru_oku() -> dict:
    try:
        return {str(k).strip().upper(): str(v).strip() for k, v in
                json.loads(HAM_KOPRU_YOL.read_text(encoding="utf-8")).items()
                if not str(k).startswith("_")}
    except Exception:
        return {}


def ham_bul(ham: dict, eski: str):

    if not eski:
        return None
    e = str(eski).strip()
    adaylar = [e]
    if e[:3].upper() == "CLH":
        adaylar.append(e[3:])
    for a in list(adaylar):
        if "İ" in a or "I" in a:
            adaylar.append(a.replace("İ", "I"))
            adaylar.append(a.replace("I", "İ"))
    for a in adaylar:
        h = lookup_ham(ham, a)
        if h:
            return h
        if a in ham:
            return ham[a]
    return None


def ham_guncel_yol() -> Path:

    od = _ONE_DRIVE / "HAM_FIATLAR.xlsx"
    if od.exists():
        return od
    return BASE / "HAM_FIATLAR.xlsx"
HB_SKILL_SCRIPT = _ilk_varolan(BASE.parent / "vendor" / "hb_kampanya_fiyat.py",
                               Path(__file__).resolve().parents[1] / "vendor"
                               / "scripts" / "hb_kampanya_fiyat.py")


try:
    from src.kargo_fiyat import VARSAYILAN_KARGO as KARGO_TL
except ImportError:
    try:
        from kargo_fiyat import VARSAYILAN_KARGO as KARGO_TL
    except ImportError:
        KARGO_TL = Decimal("115")


def _load_hb_module():

    import sys as _sys
    _eski = _sys.stderr
    try:
        _sys.stderr = getattr(_sys, "__stderr__", None) or _eski
        spec = importlib.util.spec_from_file_location("hb_kampanya_fiyat", HB_SKILL_SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        _sys.stderr = _eski
    return mod


_hb = _load_hb_module()
nk = _hb.nk
brand_key = _hb.brand_key
_hb_pack_qty = _hb.pack_qty


try:
    from src.paket import paket_fiyat as _paket_fiyat
except ImportError:
    from paket import paket_fiyat as _paket_fiyat


def pack_qty(ad: str, sql_ad: str | None = None) -> int:

    return _paket_fiyat(ad, sql_ad)
hesapla_net = _hb.hesapla_net
ISKONTO = _hb.ISKONTO
load_ham = _hb.load_ham
lookup_ham = _hb.lookup_ham


ISKONTO_YOL = Path(__file__).resolve().parent.parent / "config" / "marka_iskontolari.json"


def iskontolari_yukle() -> None:

    try:
        veri = json.loads(ISKONTO_YOL.read_text(encoding="utf-8"))
        for k, v in veri.items():
            if not k.startswith("_"):
                ISKONTO[k] = Decimal(str(v))
    except Exception as e:
        print(f"[cost] marka iskontoları okunamadı ({e}) — vendor tablosu geçerli")


def iskontolari_kaydet(veri: dict) -> None:

    temiz = {str(k).strip().upper(): v for k, v in veri.items()
             if not str(k).startswith("_")}
    ISKONTO_YOL.parent.mkdir(parents=True, exist_ok=True)
    ISKONTO_YOL.write_text(json.dumps(temiz, ensure_ascii=False, indent=2),
                           encoding="utf-8")
    iskontolari_yukle()


iskontolari_yukle()


def load_master_barcode_to_eski(path: Path | None = None) -> dict[str, dict[str, Any]]:

    ana = Path(path) if path else MASTER_PATH
    out = _master_harita_oku(ana)
    if ana == MASTER_PATH:
        try:
            if MASTER_EK_PATH.exists():
                for k, v in _master_harita_oku(MASTER_EK_PATH).items():
                    out.setdefault(k, v)
        except Exception as e:
            print(f"[cost] MASTER eki okunamadı ({e}) — yalnız temel MASTER")
    return out


def _master_harita_oku(path: Path) -> dict[str, dict[str, Any]]:

    if not path.exists():
        return {}
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    out: dict[str, dict[str, Any]] = {}
    for sn in wb.sheetnames:
        ws = wb[sn]
        rows = ws.iter_rows(values_only=True)
        header = list(next(rows, []) or [])
        if not header:
            continue
        try:
            i_kod = header.index("KOD")
            i_eski = header.index("ESKİ KOD")
            i_barkod = header.index("BARKOD")
        except ValueError:
            continue
        i_marka = header.index("Marka") if "Marka" in header else None
        i_ad = header.index("Ürün Adı") if "Ürün Adı" in header else None
        for r in rows:
            if not r or len(r) <= i_barkod or not r[i_barkod]:
                continue
            barkod = str(r[i_barkod]).strip()
            if not barkod:
                continue
            eski = str(r[i_eski] or "").strip() if i_eski < len(r) else ""
            kod = str(r[i_kod] or "").strip() if i_kod < len(r) else ""
            marka = str(r[i_marka] or "") if i_marka is not None and i_marka < len(r) else ""
            ad = str(r[i_ad] or "") if i_ad is not None and i_ad < len(r) else ""
            kayit = {"eski_kod": eski, "marka": marka, "kod": kod, "ad": ad}
            out[barkod] = kayit


            if eski and eski not in out:
                out[eski] = kayit
    wb.close()
    return out


class CostEngine:


    def __init__(
        self,
        master_path: Path | None = None,
        ham_path: Path | None = None,
        kargo: Decimal = KARGO_TL,
    ):
        self.master_path = master_path or MASTER_PATH
        self.ham_path = ham_path or ham_guncel_yol()
        self.kargo = kargo
        self.barcode_map = load_master_barcode_to_eski(self.master_path)


        import io as _io
        import sys as _sys

        def _saglam(s):
            try:
                s.write("")
                return s
            except Exception:
                return None


        _asil_out, _asil_err = _sys.stdout, _sys.stderr
        _out, _err = _saglam(_asil_out), _saglam(_asil_err)
        try:
            if _out is None:
                _sys.stdout = _io.StringIO()
            if _err is None:
                _sys.stderr = _io.StringIO()
            self.ham = load_ham(str(self.ham_path))
        finally:


            _sys.stdout = _asil_out if _out is not None else open(
                os.devnull, "w", encoding="utf-8")
            _sys.stderr = _asil_err if _err is not None else open(
                os.devnull, "w", encoding="utf-8")

    def base_cost(self, sku: str, qty: int = 1) -> tuple[Decimal | None, dict[str, Any]]:

        meta = self.barcode_map.get(str(sku).strip())
        if not meta:
            return None, {}
        eski = meta.get("eski_kod", "")
        h = ham_bul(self.ham, eski)
        if not h and eski:

            kopru = ham_kopru_oku().get(str(eski).strip().upper())
            if kopru:
                h = ham_bul(self.ham, kopru)
                if h:
                    meta = {**meta, "ham_kopru": f"{eski} → {kopru}"}
        if not h and eski:

            h = _sql_ham(eski)
            if h:
                meta = {**meta, "ham_kaynak": "sql"}
        if not h:
            return None, {**meta, "maliyet_yok": "ham"}
        bk = brand_key(meta.get("marka", ""), meta.get("ad", ""))
        iskonto = ISKONTO.get(bk, Decimal("0")) if bk else Decimal("0")
        pq = pack_qty(meta.get("ad", ""))


        maliyet = (h["fiyat"] * Decimal(pq)
                   * (Decimal("100") - iskonto) / Decimal("100")
                   * Decimal(int(qty or 1)))
        meta = {**meta, "ham_fiyat": h["fiyat"], "iskonto": iskonto, "pack_qty": pq, "brand": bk}
        return maliyet, meta

    def profit(
        self,
        sku: str,
        revenue: Decimal,
        commission_rate: Decimal,
        qty: int = 1,
    ) -> dict[str, Any]:

        maliyet, meta = self.base_cost(sku, qty)
        det = hesapla_net(revenue, commission_rate)
        net = det["net"]
        kar = (net - self.kargo - maliyet) if maliyet is not None else None
        return {
            "sku": sku,
            "revenue": revenue,
            "commission_rate": commission_rate,
            "net": net,
            "kargo": self.kargo,
            "maliyet": maliyet,
            "kar": kar,
            "meta": meta,
            "detay": det,
        }
