from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

ROOT = Path(__file__).resolve().parent.parent
CIKTI = ROOT / "data" / "fiyat_stok_cikti"
KILIT = threading.Lock()


DOSYALAR = {
    "trendyol":          ("trendyol",    "_Trendyol_Fiyat_Stok_Guncelleme.xlsx",   "Trendyol",           "trendyol_excel_yukle.py", []),
    "hepsiburada_fiyat": ("hepsiburada", "_Hepsiburada_Fiyat_Guncelleme.xlsx",     "Hepsiburada · Fiyat", "hepsiburada_excel_yukle.py", ["--tur", "fiyat"]),
    "hepsiburada_stok":  ("hepsiburada", "_Hepsiburada_Stok_Guncelleme.xlsx",      "Hepsiburada · Stok",  "hepsiburada_excel_yukle.py", ["--tur", "stok"]),
    "n11":               ("n11",         "_N11_Fiyat_Stok_Guncelleme.xlsx",        "N11",                "n11_excel_yukle.py", []),
    "pazarama":          ("pazarama",    "_Pazarama_Fiyat_Stok_Guncelleme.xlsx",   "Pazarama",           "pazarama_excel_yukle.py", []),
    "idefix":            ("idefix",      "_Idefix_Fiyat_Stok_Guncelleme.xlsx",     "İdefix",             "idefix_excel_yukle.py", []),
    "koctas":            ("koctas",      "_Koctas_Fiyat_Stok_Guncelleme.xlsx",     "Koçtaş",             "koctas_excel_yukle.py", []),
    "ptt":               ("ptt",         "_PTT_Fiyat_Stok_Guncelleme.xlsx",        "PTT AVM",            "ptt_excel_yukle.py", []),
}

AZAMI_BAYT = {"trendyol": 1048576}
SAPMA_ESIK = 0.30


def _tam(v) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


MUAF_PZ = ("ty", "hb")
_YAZICI_PZ = {"trendyol": "ty", "hepsiburada": "hb"}
_PZ_ETIKET = {"ty": "Trendyol", "hb": "Hepsiburada", "*": "tüm pazaryerleri"}


def _kume(v) -> set:
    return {str(x).strip().upper() for x in (v or ()) if str(x).strip()}


def _muaf_coz(muaf) -> dict:

    out = {pz: (set(), set()) for pz in MUAF_PZ + ("*",)}
    if not isinstance(muaf, dict):
        return out
    kirik, kamp = muaf.get("kirik"), muaf.get("kampanya")
    if isinstance(kirik, dict) or isinstance(kamp, dict):
        for pz in MUAF_PZ:
            out[pz] = (_kume((kirik or {}).get(pz) if isinstance(kirik, dict) else ()),
                       _kume((kamp or {}).get(pz) if isinstance(kamp, dict) else ()))
        if isinstance(kirik, (set, frozenset, list, tuple)) or isinstance(kamp, (set, frozenset, list, tuple)):
            out["*"] = (_kume(kirik) if not isinstance(kirik, dict) else set(),
                        _kume(kamp) if not isinstance(kamp, dict) else set())
    else:
        out["*"] = (_kume(kirik), _kume(kamp))
    return out


def _muaf_kume(muaf, alan: str, pz: str | None = None) -> set:

    c = _muaf_coz(muaf)
    i = 0 if alan == "kirik" else 1
    if pz is not None:
        return set(c.get(pz, (set(), set()))[i]) | set(c["*"][i])
    return set().union(*(v[i] for v in c.values()))


def _gorunum(by_kod: dict, muaf_durum: dict, pz: str | None) -> dict:

    if not muaf_durum:
        return by_kod
    out: dict = {}
    for kod, p in by_kod.items():
        md = muaf_durum.get(kod)
        if md and ("*" in md or (pz and pz in md)):
            q = type(p)()
            for a in getattr(type(p), "__slots__", ()):
                setattr(q, a, getattr(p, a))
            q.fiyat = 0
            out[kod] = q
        else:
            out[kod] = p
    return out


def hazirla(master: dict, snap_urunler: list | None = None, tarih: str | None = None,
            pazaryerleri: list | None = None, cikti_kok: Path | None = None,
            azami_sapma_yuzde: float | None = None, muaf: dict | None = None,
            master_yolu: Path | None = None, yedek_dizin: Path | None = None) -> dict:

    from src import fiyat_carpan as fc
    from src import sql_master as sm
    from src import pazaryeri_fiyat_stok_motoru as E
    from src.paket import fiyat_paketi, paket_bilgisi

    with KILIT:
        t0 = time.time()
        snap = sm.snapshot_oku()
        sql_n = len(snap.get("urunler") or [])
        if not sql_n:
            return {"status": "err", "hata": "SQL anlık görüntüsü boş — önce SQL'den yenile (bağlantı/yapılandırma)"}
        ayar = fc.yukle()
        if not ayar.get("carpanlar"):
            return {"status": "err", "hata": "Fiyat çarpanı tablosu boş (Ayarlar → Fiyat Çarpanları)"}
        tarih = tarih or time.strftime("%d.%m.%Y")
        kok = Path(cikti_kok) if cikti_kok else CIKTI
        cikti = kok / tarih
        cikti.mkdir(parents=True, exist_ok=True)
        E.yapilandir(cikti=cikti, tmp=ROOT / "data" / "_fiyat_stok_tmp")

        paket_snap = {}
        ty_fiyat = {}
        for p in snap_urunler or []:
            bk = str(p.get("barkod") or "")
            if bk:
                paket_snap[bk] = int(p.get("paket") or 1)
                f = ((p.get("ty") or {}).get("fiyat")) or p.get("fiyat")
                if f:
                    ty_fiyat[bk] = float(f)

        by_kod: dict = {}
        by_barkod: dict = {}
        by_eski_barkod: dict = {}
        ist = {"master": len(master), "kodsuz": 0, "sqlEslesen": 0, "sqlYok": 0, "hamYok": 0, "carpanYok": 0,
               "tabanda": 0, "paketBolunen": 0, "sqlStokYok": 0, "fiyatli": 0, "sqlSatir": sql_n, "sapmaAtlanan": 0,
               "atlanan_kirik": 0, "atlanan_kampanya": 0, "metreBolunen": 0}
        carpansiz: dict = {}
        sapmalar: list = []
        metre_paket: list = []
        muaf_pz = _muaf_coz(muaf)
        muaf_var = any(k or m for k, m in muaf_pz.values())
        muaf_durum: dict = {}
        ist_pz = {pz: {"kirik": 0, "kampanya": 0} for pz in muaf_pz}
        muaf_atlanan: list = []
        for barkod, m in master.items():
            kod = E.norm_kod(m.get("kod"))
            if not kod:
                ist["kodsuz"] += 1
                continue
            p = E.Product()
            p.kod = kod
            p.eski_kod = E.norm_kod(m.get("eski_kod"))
            p.barkod = E.norm_barkod(barkod)
            p.eski_barkod = E.norm_barkod(m.get("eski_barkod"))
            p.ad = str(m.get("ad") or "").strip()
            u = sm.urun_bul(kod, p.barkod, p.eski_kod, p.eski_barkod)
            if not u:
                ist["sqlYok"] += 1
                continue
            ist["sqlEslesen"] += 1
            sql_ad = u.get("ad")
            pb = paket_bilgisi(p.ad, sql_ad)
            if pb["birim"] == "metre":
                ist["metreBolunen"] += 1
                metre_paket.append(f"{kod} {pb['n']} m")

            paket = fiyat_paketi(p.ad, sql_ad, paket_snap.get(str(barkod)))
            r = fc.fiyat(u.get("fiyat"), paket, m.get("marka"), kod, ayar)
            if r["fiyat"] is not None:
                p.fiyat = r["fiyat"]
                eski = ty_fiyat.get(str(barkod))
                if eski and eski > 0 and abs(p.fiyat - eski) / eski >= SAPMA_ESIK:
                    sapmalar.append({"kod": kod, "ad": p.ad[:60], "eski": eski, "yeni": p.fiyat,
                                     "oran": round((p.fiyat - eski) / eski * 100, 1)})
                    if azami_sapma_yuzde and abs(p.fiyat - eski) / eski * 100 > float(azami_sapma_yuzde):
                        p.fiyat = 0
                        ist["sapmaAtlanan"] += 1
                if p.fiyat and muaf_var:


                    kimlikler = {k.upper() for k in (kod, p.barkod, p.eski_kod, p.eski_barkod, str(barkod)) if k}
                    for pz, (mk, mkp) in muaf_pz.items():
                        if kimlikler & mk:
                            tur = "kirik"
                        elif kimlikler & mkp:
                            tur = "kampanya"
                        else:
                            continue
                        muaf_durum.setdefault(kod, {})[pz] = tur
                        ist_pz[pz][tur] += 1
                        muaf_atlanan.append(f"{kod}: {'kırık fiyat' if tur == 'kirik' else 'kampanya fiyatı'} korundu "
                                            f"[{_PZ_ETIKET.get(pz, pz)}] (hesaplanan {p.fiyat} yazılmadı)")
                    md = muaf_durum.get(kod)
                    if md:
                        ist["atlanan_kirik" if "kirik" in md.values() else "atlanan_kampanya"] += 1
                if p.fiyat and "*" not in (muaf_durum.get(kod) or {}):
                    ist["fiyatli"] += 1
                    if r["tabanda"]:
                        ist["tabanda"] += 1
            else:
                p.fiyat = 0
                if r["carpan"] is None and r["grup"]:
                    ist["carpanYok"] += 1
                    carpansiz[r["grup"]] = carpansiz.get(r["grup"], 0) + 1
                else:
                    ist["hamYok"] += 1

            st = u.get("stok")
            if st is None:
                ist["sqlStokYok"] += 1
                st = 0
            st = max(0, _tam(st))
            pk = E.pack_size_from_name(p.ad, sql_ad)
            if pk and pk >= 2:
                bol = st // pk
                if bol != st:
                    ist["paketBolunen"] += 1
                st = bol
            p.stok = st
            by_kod[kod] = p
            if p.barkod:
                by_barkod[p.barkod] = kod
            if p.eski_barkod:
                by_eski_barkod[p.eski_barkod] = kod
            if p.eski_kod:
                by_barkod.setdefault(p.eski_kod, kod)

        rapor: list = [f"SQL'den fiyat+stok — {tarih}", f"SQL satır: {sql_n} · eşleşen ürün: {len(by_kod)}", ""]
        if metre_paket:
            rapor.append(f"Metre paketi: {len(metre_paket)} ürün — fiyat × metre, stok ÷ metre (ör. {metre_paket[0]})")
        if ist["atlanan_kirik"] or ist["atlanan_kampanya"]:
            rapor.append(f"Fiyat Kırma muafiyeti: {ist['atlanan_kirik']} kırık + {ist['atlanan_kampanya']} kampanyadaki ürünün "
                         "fiyatı kendi pazaryerinde yazılmadı (stok yazıldı)")
            rapor.extend(muaf_atlanan[:20])
        E.apply_stock_overrides(by_kod, rapor)
        master_sonuc = None
        if master_yolu is not None:

            muaf_kod = {pz: {k for k, md in muaf_durum.items() if pz in md} for pz in list(MUAF_PZ) + ["*"]}
            try:
                master_sonuc = E.write_master_fiyat_stok(Path(master_yolu), by_kod, rapor, muaf_kod=muaf_kod,
                                                         yedek_dizin=Path(yedek_dizin) if yedek_dizin else None)
            except Exception as e:
                _sessiz(e)
                master_sonuc = {"hata": f"{type(e).__name__}: {str(e)[:160]}", "fiyat": 0, "stok": 0}
                rapor.append(f"MASTER yazılamadı: {master_sonuc['hata']}")

        secili = {s for s in (pazaryerleri or [d[0] for d in DOSYALAR.values()])}
        g = {pz: _gorunum(by_kod, muaf_durum, _YAZICI_PZ.get(pz)) for pz in ("trendyol", "hepsiburada", "n11", "pazarama",
                                                                            "idefix", "koctas", "ptt")}
        yazicilar = {
            "trendyol": lambda: E.write_trendyol(g["trendyol"], tarih, rapor),
            "hepsiburada": lambda: E.write_hepsiburada(g["hepsiburada"], tarih, rapor),
            "n11": lambda: E.write_n11(g["n11"], tarih, rapor),
            "pazarama": lambda: E.write_pazarama(g["pazarama"], tarih, rapor),
            "idefix": lambda: E.write_idefix(g["idefix"], by_barkod, by_eski_barkod, tarih, rapor),
            "koctas": lambda: E.write_koctas(g["koctas"], by_barkod, by_eski_barkod, tarih, rapor),
            "ptt": lambda: E.write_ptt(g["ptt"], by_barkod, by_eski_barkod, tarih, rapor),
        }
        hatalar: dict = {}
        for pz, f in yazicilar.items():
            if pz not in secili:
                continue
            try:
                f()
            except Exception as e:
                _sessiz(e)
                hatalar[pz] = f"{type(e).__name__}: {str(e)[:160]}"
                rapor.append(f"{pz}: HATA {hatalar[pz]}")
        tmp_temizlenen = E.tmp_temizle()
        if tmp_temizlenen:
            rapor.append(f"geçici klasör: {tmp_temizlenen} eski MASTER kopyası silindi")

        dosyalar = []
        for anahtar, (pz, sonek, etiket, betik, ek) in DOSYALAR.items():
            if pz not in secili:
                continue
            yol = cikti / f"{tarih}{sonek}"
            d = {"anahtar": anahtar, "etiket": etiket, "dosya": yol.name, "var": yol.exists(),
                 "yukleme": bool(betik), "boyut": yol.stat().st_size if yol.exists() else 0}
            if d["var"]:
                k = next((re.search(r"(\d+) satır", s) for s in rapor
                          if yol.name in s and re.search(r"(\d+) satır", s)), None)
                d["kalem"] = int(k.group(1)) if k else None
                if d["kalem"] is None:
                    try:
                        import openpyxl
                        wb = openpyxl.load_workbook(yol, read_only=True)
                        d["kalem"] = max(0, (wb.worksheets[0].max_row or 1) - 1)
                        wb.close()
                    except Exception as e:
                        _sessiz(e)
                if AZAMI_BAYT.get(anahtar) and d["boyut"] > AZAMI_BAYT[anahtar]:
                    d["uyari"] = f"dosya {d['boyut']} bayt — panel {AZAMI_BAYT[anahtar]} bayt sınırını aşıyor (parçalanmalı)"
            elif pz in hatalar:
                d["uyari"] = hatalar[pz]
            dosyalar.append(d)
        dokum_yas = {}
        for k, yol in E.DUMP.items():
            try:
                dokum_yas[k] = int((time.time() - yol.stat().st_mtime) / 86400)
            except OSError:
                dokum_yas[k] = None
        sapmalar.sort(key=lambda x: -abs(x["oran"]))
        ozet = {"status": "ok", "tarih": tarih, "cikti": str(cikti), "sure": round(time.time() - t0, 1),
                "sqlZaman": snap.get("zaman"), "istatistik": ist, "carpansizMarka": carpansiz,
                "sapma": {"esik": SAPMA_ESIK, "adet": len(sapmalar), "ilk": sapmalar[:12], "azamiYuzde": azami_sapma_yuzde},
                "atlanan_kirik": ist["atlanan_kirik"], "atlanan_kampanya": ist["atlanan_kampanya"],
                "atlananPz": ist_pz, "muafAtlanan": muaf_atlanan[:40], "tmpTemizlenen": tmp_temizlenen,
                "metrePaket": metre_paket[:40],
                "dosyalar": dosyalar, "dokumYasGun": dokum_yas, "rapor": rapor[-40:]}
        if master_yolu is not None:
            ozet["master"] = master_sonuc if isinstance(master_sonuc, dict) else {"hata": "sonuç yok", "fiyat": 0, "stok": 0}
        try:
            (cikti / "ozet.json").write_text(json.dumps(ozet, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as e:
            _sessiz(e)
        return ozet


def ozet_oku(tarih: str | None = None, cikti_kok: Path | None = None) -> dict | None:
    kok = Path(cikti_kok) if cikti_kok else CIKTI
    try:
        return json.loads((kok / (tarih or time.strftime("%d.%m.%Y")) / "ozet.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def yukle(anahtar: str, ozet: dict, betik_dizini: Path | None = None, zaman_asimi: int = 420) -> dict:

    d = DOSYALAR.get(anahtar)
    if not d or not d[3]:
        return {"status": "err", "hata": "bu pazaryeri için yükleme ucu henüz yok"}
    kayit = next((x for x in (ozet or {}).get("dosyalar", []) if x.get("anahtar") == anahtar), None)
    if not kayit or not kayit.get("var"):
        return {"status": "err", "hata": "dosya hazır değil — önce 'SQL'den yenile'"}
    if kayit.get("uyari") and "sınırını aşıyor" in kayit["uyari"]:
        return {"status": "err", "hata": kayit["uyari"]}
    yol = Path(ozet["cikti"]) / kayit["dosya"]
    betik = (betik_dizini or ROOT / "scripts") / d[3]
    if not yol.exists() or not betik.exists():
        return {"status": "err", "hata": "dosya ya da yükleyici betik bulunamadı"}
    cmd = [sys.executable, "-X", "utf8", str(betik), str(yol), *d[4], "--uygula"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=zaman_asimi, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return {"status": "err", "hata": f"yükleme {zaman_asimi} sn içinde bitmedi"}
    cikti = (r.stdout or "").strip()
    return {"status": "ok" if r.returncode == 0 else "err", "kod": r.returncode, "anahtar": anahtar,
            "etiket": d[2], "sonuc": cikti[-3500:], "hata": (r.stderr or "")[-400:] if r.returncode else ""}
