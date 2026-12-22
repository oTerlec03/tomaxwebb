import json
import time
from pathlib import Path

import openpyxl
try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "db"
DB.mkdir(parents=True, exist_ok=True)
ARSIV = ROOT / "data" / "db" / "arsiv"
_SIG_YOL = ROOT / "data" / "db" / "_afe_sig.json"


def _t(ms) -> str:
    try:
        d = time.gmtime((ms or 0) / 1000)
        return time.strftime("%d%m%y", d)
    except Exception:
        return "000000"


def _sig_oku() -> dict:

    try:
        return json.loads(_SIG_YOL.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _sig_yaz(m: dict) -> None:
    try:
        _SIG_YOL.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    except Exception as _sh:
        _sessiz(_sh)


def afe_json_arsivle(dosya: Path) -> str | None:

    try:
        import hashlib
        import openpyxl
        ARSIV.mkdir(parents=True, exist_ok=True)
        wb = openpyxl.load_workbook(dosya, read_only=True, data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        wb.close()
        if len(rows) < 2:
            return None
        basliklar = [str(h or "").strip() for h in rows[0]]
        kayitlar = []
        for r in rows[1:]:
            if not r or not r[0]:
                continue
            k = dict(zip(basliklar, r))
            kayitlar.append({
                "barkod": str(k.get("BARKOD") or ""), "kod": k.get("KOD"),
                "ad": k.get("URUN") or "", "fiyat": k.get("SATIS_FIYAT"),
                "bant": {"one": k.get("BANT1_UST"), "two": k.get("BANT2_UST"),
                         "three": k.get("BANT3_UST")},
                "kar": {"one": k.get("KAR1"), "two": k.get("KAR2"),
                        "three": k.get("KAR3")},
                "katilimSeviye": k.get("KATILIM_SEVIYE") or "",
                "grup": k.get("GRUP"), "kom": k.get("KOM"),
            })
        parca = dosya.stem.split("_")
        veri = {"donem": {"basStr": parca[0] if parca else "",
                          "bitisStr": parca[1] if len(parca) > 1 else ""},
                "arsivZaman": time.time() * 1000, "kaynak": dosya.name,
                "urunler": kayitlar}
        hedef = ARSIV / (dosya.stem + ".json")
        hedef.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
        return hedef.name
    except Exception as e:
        print(f"[db] AFE json arşiv hatası: {e}")
        return None


def _yaz(dosya: Path, sayfa: str, satirlar: list, basliklar: list):
    if not satirlar:
        return None
    wb = openpyxl.Workbook(write_only=True)
    ws = wb.create_sheet(sayfa)
    ws.append(basliklar)
    for s in satirlar:
        ws.append([s.get(b) for b in basliklar])
    wb.save(dosya)
    return dosya.name


def afe_donem_yonetim(urunler: list) -> dict:

    simdi = time.time() * 1000
    silinen = []
    arsivlenen = []

    for f in list(DB.glob("*_AFE.xlsx")):
        parca = f.stem.split("_")
        if len(parca) >= 2:
            try:
                d = time.strptime(parca[1], "%d%m%y")
                bitis_ms = time.mktime(d) * 1000 + 86400000
                if bitis_ms < simdi:
                    a = afe_json_arsivle(f)
                    if a:
                        arsivlenen.append(a)
                    f.unlink()
                    silinen.append(f.name)
            except Exception as _sh:
                _sessiz(_sh)

    yazilan = afe_yaz(urunler, _simdi=simdi)
    return {"silinen": silinen, "arsivlenen": arsivlenen, "yazilan": yazilan}


def afe_yaz(urunler: list, _simdi=None, seviye_map: dict | None = None) -> list:

    import hashlib
    simdi = _simdi or time.time() * 1000
    seviye_map = seviye_map or {}
    donemler: dict = {}
    for u in urunler or []:
        bas, bitis = u.get("badgeBas"), u.get("badgeBitis")
        if not bas or not bitis:
            continue
        if bitis < simdi:
            continue
        donemler.setdefault((bas, bitis), []).append(u)
    yazilan = []
    sig = _sig_oku()

    def _seviye(u) -> str:
        bk = str(u.get("barkod") or "")
        s = seviye_map.get(bk)
        if s:
            return s
        return next((s for s, v in (u.get("yildizAktif") or {}).items() if v), "")

    for (bas, bitis), kayitlar in donemler.items():
        ad = f"{_t(bas)}_{_t(bitis)}_AFE.xlsx"
        yeni_sig = hashlib.md5("|".join(
            f"{u.get('barkod')}:{_seviye(u)}"
            for u in sorted(kayitlar, key=lambda x: str(x.get("barkod")))
        ).encode()).hexdigest()
        if (DB / ad).exists() and sig.get(ad) == yeni_sig:
            continue
        satir = [{
            "BARKOD": u.get("barkod"), "KOD": u.get("kod"),
            "URUN": (u.get("ad") or "")[:60],
            "SATIS_FIYAT": u.get("fiyat"),
            "BANT1_UST": (u.get("yildiz") or {}).get("one"),
            "BANT2_UST": (u.get("yildiz") or {}).get("two"),
            "BANT3_UST": (u.get("yildiz") or {}).get("three"),
            "KAR1": (u.get("karYildiz") or {}).get("one"),
            "KAR2": (u.get("karYildiz") or {}).get("two"),
            "KAR3": (u.get("karYildiz") or {}).get("three"),
            "KATILIM_SEVIYE": _seviye(u),
            "GRUP": u.get("badgeGrup"), "KOM": u.get("komNormal"),
        } for u in kayitlar]
        n = _yaz(DB / ad, f"AFE {_t(bas)}-{_t(bitis)}", satir,
                 ["BARKOD", "KOD", "URUN", "SATIS_FIYAT", "BANT1_UST", "BANT2_UST",
                  "BANT3_UST", "KAR1", "KAR2", "KAR3", "KATILIM_SEVIYE", "GRUP", "KOM"])
        if n:
            yazilan.append(n)
            sig[ad] = yeni_sig
    if yazilan:
        _sig_yaz(sig)
    return yazilan


def flas_yaz(flash_veri: dict) -> list:

    if not flash_veri:
        return []
    tum_tarihler = [t.get("tarih") for v in flash_veri.values()
                    for t in (v.get("tarihler") or []) if t.get("tarih")]
    if not tum_tarihler:
        return []
    bas, bitis = min(tum_tarihler), max(tum_tarihler)
    ad = f"{_t(bas)}_{_t(bitis)}_Flas.xlsx" if bas != bitis else f"{_t(bas)}_Flas.xlsx"
    satir = []
    for bk, v in flash_veri.items():
        for t in (v.get("tarihler") or []):
            satir.append({
                "BARKOD": bk, "KOD": v.get("kod"),
                "URUN": (v.get("ad") or "")[:60],
                "TARIH": t.get("tarihStr"), "TARIH_MS": t.get("tarih"),
                "FIYAT": t.get("fiyat"), "KAR": t.get("kar"),
                "KATILDI": 1 if t.get("katildi") else 0,
                "GECMIS": 1 if t.get("gecmis") else 0,
            })
    n = _yaz(DB / ad, f"Flas {_t(bas)}-{_t(bitis)}", satir,
             ["BARKOD", "KOD", "URUN", "TARIH", "TARIH_MS", "FIYAT", "KAR",
              "KATILDI", "GECMIS"])
    return [n] if n else []


def katalog_yaz(products: list) -> list:
    satir = []
    for p in products or []:
        ty = p.get("ty") or {}
        aktif = ty.get("aktif") or {}
        satir.append({
            "BARKOD": p.get("barkod"), "KOD": p.get("kod"),
            "URUN": (p.get("ad") or "")[:60],
            "SATIS_FIYAT": ty.get("fiyat") or aktif.get("fiyat"),
            "KOMISYON": ty.get("komisyon"),
            "BUYBOX": ty.get("buyboxFiyat"), "SIRA": ty.get("buyboxSira"),
            "STOK": p.get("stok"),
        })
    if not satir:
        return []
    ad = time.strftime("%d%m%y") + "_Katalog.xlsx"
    n = _yaz(DB / ad, "Katalog", satir,
             ["BARKOD", "KOD", "URUN", "SATIS_FIYAT", "KOMISYON", "BUYBOX",
              "SIRA", "STOK"])
    return [n] if n else []


def siparis_yaz(siparisler: list) -> list:
    satir = []
    for s in siparisler or []:
        urunler = "; ".join(
            f"{x.get('urun','')}x{x.get('adet')}" for x in (s.get("satirlar") or []))[:120]
        satir.append({
            "SIPARIS_NO": s.get("no"), "TARIH_MS": s.get("tarih"),
            "TARIH": time.strftime("%d.%m.%Y %H:%M", time.gmtime((s.get("tarih") or 0) / 1000)),
            "DURUM": s.get("durum"), "TUTAR": s.get("tutar"),
            "MUSTERI": s.get("musteri"), "KARGO": s.get("kargo"),
            "TAKIP": s.get("takip"), "URUNLER": urunler,
        })
    if not satir:
        return []
    ad = time.strftime("%d%m%y") + "_Siparisler.xlsx"
    n = _yaz(DB / ad, "Siparisler", satir,
             ["SIPARIS_NO", "TARIH", "TARIH_MS", "DURUM", "TUTAR", "MUSTERI",
              "KARGO", "TAKIP", "URUNLER"])
    return [n] if n else []


def liste() -> list:

    out = []
    for f in sorted(DB.glob("*.xlsx"), key=lambda x: x.stat().st_mtime, reverse=True):
        parca = f.stem.split("_")
        tip = parca[-1] if parca else "?"
        aralik = "_".join(parca[:-1])
        out.append({"dosya": f.name, "tip": tip, "aralik": aralik,
                    "kb": round(f.stat().st_size / 1024, 1),
                    "guncelleme": time.strftime("%d.%m %H:%M",
                                                time.localtime(f.stat().st_mtime))})
    return out
