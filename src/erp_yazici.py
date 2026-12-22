from __future__ import annotations

import time
from typing import Any

try:
    from src import sql_master as _sm
    from src.hata_log import sessiz as _sessiz
except ImportError:
    import sql_master as _sm
    from hata_log import sessiz as _sessiz

KOLONLAR = ("WebUrunAciklama", "WebUrunKisaAciklama", "Aciklama")
YEDEK_TABLO = "TUrunler_AciklamaYedek"


def yazma_acik(ayar: dict | None = None) -> bool:
    a = ayar if ayar is not None else _sm.ayar_yukle()
    return bool((a or {}).get("erp_yaz") is True)


def baglan(ayar: dict | None = None, zaman_asimi: int = 15):

    import pyodbc
    a = ayar if ayar is not None else _sm.ayar_yukle()
    if not (a.get("sunucu") and a.get("veritabani")):
        raise RuntimeError("config/sql.json: sunucu/veritabani yok")
    if (a.get("kimlik") or "sql") != "windows" and not _sm._sifre(a):
        raise RuntimeError("SQL şifresi kasada yok (credentials.json → sql → "
                           f"{a.get('sifre_vault_anahtari') or '?'})")
    bag = pyodbc.connect(_sm.baglanti_dizesi(a), timeout=zaman_asimi)
    bag.autocommit = False
    return bag


def kod_adaylari(kod: str) -> list[str]:
    k = str(kod or "").strip()
    if not k:
        return []
    ad = [k]
    if k.upper().startswith("CLH"):
        ad.append(k[3:])
    else:
        ad.append("CLH" + k)
    return ad


def kolon_var_mi(cur, kolon: str, tablo: str = "TUrunler") -> bool:
    cur.execute("SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME=? AND COLUMN_NAME=?",
                tablo, kolon)
    return cur.fetchone() is not None


def urun_bul(cur, kod: str) -> dict | None:

    for a in kod_adaylari(kod):
        cur.execute("SELECT TOP 2 UrunID, Kod, UrunAdi FROM TUrunler WHERE Kod = ?", a)
        rows = cur.fetchall()
        if len(rows) > 1:
            raise RuntimeError(f"Kod belirsiz ({a}): {len(rows)} satır")
        if len(rows) == 1:
            r = rows[0]
            return {"urunId": int(r[0]), "kod": str(r[1] or ""), "ad": str(r[2] or "")}
    return None


def aciklama_oku(kod: str, kolon: str = "WebUrunAciklama", bag=None) -> dict:

    if kolon not in KOLONLAR:
        return {"status": "err", "hata": f"kolon {kolon} desteklenmiyor"}
    kapat = bag is None
    bag = bag or baglan()
    try:
        cur = bag.cursor()
        if not kolon_var_mi(cur, kolon):
            return {"status": "err", "hata": f"TUrunler.{kolon} kolonu yok"}
        u = urun_bul(cur, kod)
        if not u:
            return {"status": "err", "hata": f"{kod} TUrunler.Kod ile bulunamadı "
                                              f"(denenen: {', '.join(kod_adaylari(kod))})"}
        cur.execute(f"SELECT [{kolon}] FROM TUrunler WHERE UrunID = ?", u["urunId"])
        mevcut = cur.fetchone()[0]
        yedek = None
        try:
            cur.execute("SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME=?", YEDEK_TABLO)
            if cur.fetchone():
                cur.execute(f"SELECT TOP 1 YedekID, Zaman FROM {YEDEK_TABLO} "
                            "WHERE UrunID=? AND Kolon=? ORDER BY YedekID DESC", u["urunId"], kolon)
                y = cur.fetchone()
                if y:
                    yedek = {"id": int(y[0]), "zaman": str(y[1])}
        except Exception as _sh:
            _sessiz(_sh)
        return {"status": "ok", **u, "kolon": kolon, "mevcut": mevcut,
                "mevcutUzunluk": len(mevcut or ""), "sonYedek": yedek,
                "yazmaAcik": yazma_acik()}
    finally:
        if kapat:
            try:
                bag.close()
            except Exception as _sh:
                _sessiz(_sh)


def _yedek_tablo_sagla(cur) -> None:
    cur.execute(f"""
IF OBJECT_ID('{YEDEK_TABLO}') IS NULL
CREATE TABLE {YEDEK_TABLO} (
  YedekID INT IDENTITY(1,1) PRIMARY KEY,
  UrunID INT NOT NULL, Kolon NVARCHAR(64) NOT NULL,
  EskiDeger NVARCHAR(MAX) NULL, Zaman DATETIME NOT NULL DEFAULT GETDATE())""")


def aciklama_yaz(kod: str, metin: str, kolon: str = "WebUrunAciklama",
                 apply: bool = False, bag=None) -> dict:

    on = aciklama_oku(kod, kolon, bag=bag) if bag else None
    kapat = bag is None
    bag = bag or baglan()
    try:
        if on is None:
            on = aciklama_oku(kod, kolon, bag=bag)
        if on.get("status") != "ok":
            return on
        metin = "" if metin is None else str(metin)
        plan = {"status": "ok", "urunId": on["urunId"], "kod": on["kod"], "ad": on["ad"],
                "kolon": kolon, "mevcut": on["mevcut"], "yeni": metin,
                "degisti": (on["mevcut"] or "") != metin, "uygulandi": False}
        if not plan["degisti"]:
            plan["mesaj"] = "yeni değer mevcutla aynı — yazma gerekmiyor"
            return plan
        if not apply:
            plan["mesaj"] = "dry-run — apply verilmedi, yazılmadı"
            return plan
        if not yazma_acik():
            plan["status"] = "err"
            plan["hata"] = "ERP yazma kapalı — config/sql.json → \"erp_yaz\": true"
            return plan
        cur = bag.cursor()
        _yedek_tablo_sagla(cur)
        cur.execute(f"INSERT INTO {YEDEK_TABLO} (UrunID, Kolon, EskiDeger) VALUES (?, ?, ?)",
                    on["urunId"], kolon, on["mevcut"])
        cur.execute(f"UPDATE TUrunler SET [{kolon}] = ? WHERE UrunID = ?", metin, on["urunId"])
        if cur.rowcount != 1:
            bag.rollback()
            plan["status"] = "err"
            plan["hata"] = f"etkilenen satır {cur.rowcount} ≠ 1 — geri alındı"
            return plan
        cur.execute(f"SELECT [{kolon}] FROM TUrunler WHERE UrunID = ?", on["urunId"])
        okunan = cur.fetchone()[0]
        if (okunan or "") != metin:
            bag.rollback()
            plan["status"] = "err"
            plan["hata"] = "geri okuma eşleşmedi — geri alındı"
            return plan
        bag.commit()
        plan["uygulandi"] = True
        plan["mesaj"] = f"TUrunler.{kolon} yazıldı ve doğrulandı (yedek: {YEDEK_TABLO})"
        plan["zaman"] = time.strftime("%d.%m.%Y %H:%M")
        return plan
    finally:
        if kapat:
            try:
                bag.close()
            except Exception as _sh:
                _sessiz(_sh)


def aciklama_geri_al(kod: str, kolon: str = "WebUrunAciklama", apply: bool = False,
                     bag=None) -> dict:

    kapat = bag is None
    bag = bag or baglan()
    try:
        on = aciklama_oku(kod, kolon, bag=bag)
        if on.get("status") != "ok":
            return on
        cur = bag.cursor()
        cur.execute("SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME=?", YEDEK_TABLO)
        if not cur.fetchone():
            return {"status": "err", "hata": "yedek tablosu yok"}
        cur.execute(f"SELECT TOP 1 YedekID, EskiDeger, Zaman FROM {YEDEK_TABLO} "
                    "WHERE UrunID=? AND Kolon=? ORDER BY YedekID DESC", on["urunId"], kolon)
        y = cur.fetchone()
        if not y:
            return {"status": "err", "hata": "bu ürün/kolon için yedek yok"}
        eski = y[1]
        sonuc = {"status": "ok", "urunId": on["urunId"], "kod": on["kod"], "ad": on["ad"],
                 "kolon": kolon, "mevcut": on["mevcut"], "yeni": eski,
                 "yedekId": int(y[0]), "yedekZaman": str(y[2]), "uygulandi": False}
        if not apply:
            sonuc["mesaj"] = "dry-run — apply verilmedi"
            return sonuc
        if not yazma_acik():
            return {**sonuc, "status": "err",
                    "hata": "ERP yazma kapalı — config/sql.json → \"erp_yaz\": true"}
        cur.execute(f"UPDATE TUrunler SET [{kolon}] = ? WHERE UrunID = ?", eski, on["urunId"])
        if cur.rowcount != 1:
            bag.rollback()
            return {**sonuc, "status": "err", "hata": f"etkilenen satır {cur.rowcount} ≠ 1"}
        cur.execute(f"SELECT [{kolon}] FROM TUrunler WHERE UrunID = ?", on["urunId"])
        if (cur.fetchone()[0] or "") != (eski or ""):
            bag.rollback()
            return {**sonuc, "status": "err", "hata": "geri okuma eşleşmedi — geri alındı"}
        bag.commit()
        sonuc["uygulandi"] = True
        sonuc["mesaj"] = f"yedek #{sonuc['yedekId']} geri yüklendi"
        return sonuc
    finally:
        if kapat:
            try:
                bag.close()
            except Exception as _sh:
                _sessiz(_sh)
