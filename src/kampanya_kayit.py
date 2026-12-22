from __future__ import annotations

import json
import time
from pathlib import Path
try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

ROOT = Path(__file__).resolve().parent.parent
DONEM_DIZIN = ROOT / "data" / "kampanya_donenleri"
KAYIT_DEFTERI = ROOT / "data" / "kampanya_defteri.json"


def donem_olustur(kanal: str, kampanya_adi: str, bas_ms: int, bitis_ms: int,
                  veri: dict) -> Path:

    DONEM_DIZIN.mkdir(parents=True, exist_ok=True)
    dosya_adi = f"{kanal}_{kampanya_adi}_{_kid_bas(bas_ms, bitis_ms)}.json"
    yol = DONEM_DIZIN / dosya_adi

    govde = {
        "kanal": kanal,
        "kampanya": kampanya_adi,
        "basMs": bas_ms,
        "bitisMs": bitis_ms,
        "bas": _ms_tarih(bas_ms),
        "bitis": _ms_tarih(bitis_ms),
        "cekildi": time.strftime("%d.%m.%Y %H:%M"),
        "veri": veri,
    }
    tmp = str(yol) + ".tmp"
    Path(tmp).write_text(json.dumps(govde, ensure_ascii=False, indent=1),
                         encoding="utf-8")
    import os as _os
    _os.replace(tmp, yol)


    defter = _defter_oku()
    defter[dosya_adi] = {"kanal": kanal, "kampanya": kampanya_adi,
                         "bas": _ms_tarih(bas_ms), "bitis": _ms_tarih(bitis_ms),
                         "bitisMs": bitis_ms, "dosya": dosya_adi}
    _defter_yaz(defter)
    return yol


def donem_oku(kanal: str, kampanya_adi: str, bas_ms: int, bitis_ms: int) -> dict | None:

    dosya_adi = f"{kanal}_{kampanya_adi}_{_kid_bas(bas_ms, bitis_ms)}.json"
    yol = DONEM_DIZIN / dosya_adi
    try:
        return json.loads(yol.read_text(encoding="utf-8")).get("veri")
    except Exception:
        return None


def donem_guncelle(kanal: str, kampanya_adi: str, bas_ms: int, bitis_ms: int,
                   guncelleyici) -> None:

    dosya_adi = f"{kanal}_{kampanya_adi}_{_kid_bas(bas_ms, bitis_ms)}.json"
    yol = DONEM_DIZIN / dosya_adi
    try:
        d = json.loads(yol.read_text(encoding="utf-8"))
        guncelleyici(d.get("veri") or {})
        tmp = str(yol) + ".tmp"
        Path(tmp).write_text(json.dumps(d, ensure_ascii=False, indent=1),
                             encoding="utf-8")
        import os as _os
        _os.replace(tmp, yol)
    except Exception as e:
        print(f"[kampanya-kayit] güncelleme hatası ({kanal}/{kampanya_adi}): {e}")


def suresi_dolanlari_sil() -> list:

    simdi = time.time() * 1000
    defter = _defter_oku()
    silinen = []
    for ad, bilgi in list(defter.items()):
        if (bilgi.get("bitisMs") or 0) < simdi:
            yol = DONEM_DIZIN / ad
            try:
                yol.unlink(missing_ok=True)
            except Exception as _sh:
                _sessiz(_sh)
            del defter[ad]
            silinen.append(ad)
    if silinen:
        _defter_yaz(defter)
        print(f"[kampanya-kayit] {len(silinen)} süresi dolan dönem silindi: {silinen}")
    return silinen


def afe_cikis_fiyati(urun: dict) -> float | None:

    vi = ((urun.get("variants") or [{}])[0].get("variantInfo") or {})
    return vi.get("prices", {}).get("sellingPrice")


def afe_katilim_fiyati(urun: dict, yildiz: str = "oneStar") -> float | None:

    bp = ((urun.get("variants") or [{}])[0].get("badgePrice") or {})
    return (bp.get(yildiz) or {}).get("maxPrice")


def _kid_bas(bas_ms: int, bitis_ms: int) -> str:

    import datetime as _dt
    b = _dt.datetime.fromtimestamp(bas_ms / 1000)
    s = _dt.datetime.fromtimestamp(bitis_ms / 1000)
    if b.month == s.month:
        return f"{b.day}-{s.day}_{_AYLAR[b.month - 1]}"
    return f"{b.day}_{_AYLAR[b.month - 1]}-{s.day}_{_AYLAR[s.month - 1]}"


_AYLAR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz",
          "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


def _ms_tarih(ms: int) -> str:
    import datetime as _dt
    try:
        return _dt.datetime.fromtimestamp(ms / 1000).strftime("%d.%m.%Y %H:%M")
    except Exception:
        return str(ms)


def _defter_oku() -> dict:
    try:
        return json.loads(KAYIT_DEFTERI.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _defter_yaz(d: dict) -> None:
    try:
        KAYIT_DEFTERI.write_text(json.dumps(d, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
    except Exception as e:
        print(f"[kampanya-kayit] defter yazılamadı: {e}")
