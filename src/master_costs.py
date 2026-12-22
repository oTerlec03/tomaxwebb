from __future__ import annotations

from pathlib import Path
from typing import Any

from .costs import CostConfig


def _find_col(headers: list[Any], *names: str) -> int | None:

    for i, h in enumerate(headers):
        if h is None:
            continue
        hs = str(h).strip().lower()
        for n in names:
            if n.lower() in hs:
                return i
    return None


def load_master_costs(
    excel_path: str | Path,
    sheet: str = "Trendyol",
) -> dict[str, CostConfig]:

    import openpyxl

    wb = openpyxl.load_workbook(excel_path, read_only=True, data_only=True)
    if sheet not in wb.sheetnames:
        raise KeyError(f"Sheet '{sheet}' yok. Mevcut: {wb.sheetnames}")
    ws = wb[sheet]

    rows = ws.iter_rows(values_only=True)
    headers = next(rows, None)
    if headers is None:
        raise ValueError("Boş sheet")

    c_barkod = _find_col(headers, "BARKOD")
    c_maliyet = _find_col(headers, "Maliyet", "İskontolu")
    c_komisyon = _find_col(headers, "Komisyon")
    c_kargo = _find_col(headers, "Kargo Maliyeti")

    if c_barkod is None or c_maliyet is None:
        raise ValueError(
            f"Kolon bulunamadı: BARKOD={c_barkod}, Maliyet={c_maliyet}"
        )

    out: dict[str, CostConfig] = {}
    for row in rows:
        barkod = row[c_barkod] if c_barkod < len(row) else None
        if barkod is None:
            continue
        barkod = str(barkod).strip()
        if not barkod:
            continue

        def _f(idx: int | None) -> float:
            if idx is None or idx >= len(row) or row[idx] is None:
                return 0.0
            try:
                return float(row[idx])
            except (TypeError, ValueError):
                return 0.0

        maliyet = _f(c_maliyet)
        komisyon = _f(c_komisyon)
        kargo = row[c_kargo] if (c_kargo is not None and c_kargo < len(row)) else None
        kargo_val = None
        if kargo is not None:
            try:
                kargo_val = float(kargo)
            except (TypeError, ValueError):
                kargo_val = None

        out[barkod] = CostConfig(
            base_cost=maliyet,
            commission_rate=komisyon / 100.0 if komisyon else 0.0,
            cargo_cost=kargo_val,
        )

    wb.close()
    return out
