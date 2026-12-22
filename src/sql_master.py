from __future__ import annotations
from os import getenv as _release_env

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

ROOT = Path(__file__).resolve().parent.parent
AYAR_YOL = ROOT / "config" / "sql.json"
SNAPSHOT_YOL = ROOT / "data" / "sql_snapshot.json"
KUYRUK_YOL = ROOT / "data" / "sql_fark_kuyrugu.json"
ALANLAR = ("kod", "barkod", "ad", "fiyat", "stok", "marka", "kdv",

           "aciklama", "kisaAciklama", "urunId", "resimPath", "resimBoyut")
KARSILASTIR = ("ad", "fiyat", "stok")

IZLENEN = KARSILASTIR + ("aciklama", "kisaAciklama", "resimPath", "resimBoyut")
RESIM_KOK = _release_env("KOKPIT_IMG_BASE_URL", 'https://example.invalid/images/')
RESIM_SORGU = "SELECT Resim1 FROM TUrunResimler WHERE UrunID=?"

_KILIT = threading.RLock()
_DURUM: dict[str, Any] = {"sonOkuma": None, "sonHata": None, "satir": 0,
                          "sure": None, "sonFark": None}


def ayar_yukle() -> dict:
    try:
        return json.loads(AYAR_YOL.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except Exception as e:
        _sessiz(e)
        return {}


def yapilandirildi_mi(ayar: dict | None = None) -> bool:
    a = ayar if ayar is not None else ayar_yukle()
    return bool(a.get("sunucu") and a.get("veritabani")
                and (a.get("sorgu") or (a.get("tablo") and a.get("alanlar"))))


def etkin_mi(ayar: dict | None = None) -> bool:

    a = ayar if ayar is not None else ayar_yukle()
    return a.get("etkin", True) is not False


def katalog_kaynak(ayar: dict | None = None) -> str:

    a = ayar if ayar is not None else ayar_yukle()
    istek = str(a.get("katalog_kaynak") or "").strip().lower()
    if istek == "excel":
        return "excel"
    return "sql" if (snapshot_oku().get("urunler") or []) else "excel"


def pyodbc_var_mi() -> bool:
    try:
        import pyodbc
        return True
    except Exception:
        return False


def durum() -> dict:
    a = ayar_yukle()
    snap = snapshot_oku()
    return {
        "yapilandirildi": yapilandirildi_mi(a),
        "etkin": etkin_mi(a),
        "katalogKaynak": katalog_kaynak(a),
        "pyodbc": pyodbc_var_mi(),
        "sunucu": a.get("sunucu"), "veritabani": a.get("veritabani"),
        "kimlik": a.get("kimlik") or ("windows" if not a.get("kullanici") else "sql"),
        "kaynak": "sorgu" if a.get("sorgu") else ("tablo" if a.get("tablo") else None),
        "snapshotSatir": len(snap.get("urunler") or []),
        "snapshotZaman": snap.get("zaman"),
        "kuyruk": kuyruk_ozet(),
        **_DURUM,
    }


def _sifre(a: dict) -> str | None:
    anahtar = a.get("sifre_vault_anahtari")
    if not anahtar:
        return os.environ.get("KOKPIT_SQL_SIFRE") or None
    try:
        from src import vault
        kim = vault.load_credentials()
        return (kim.get("sql") or {}).get(anahtar) or kim.get(anahtar)
    except Exception as e:
        _sessiz(e)
        return None


def baglanti_dizesi(a: dict, sunucu: str | None = None) -> str:
    surucu = a.get("surucu") or "ODBC Driver 18 for SQL Server"
    parca = [f"DRIVER={{{surucu}}}", f"SERVER={sunucu or a.get('sunucu')}",
             f"DATABASE={a.get('veritabani')}"]
    if (a.get("kimlik") or "windows") == "windows" and not a.get("kullanici"):
        parca.append("Trusted_Connection=yes")
    else:
        parca.append(f"UID={a.get('kullanici')}")
        parca.append(f"PWD={_sifre(a) or ''}")


    if surucu.strip().lower() != "sql server":
        if a.get("guven_ssl", True):
            parca.append("TrustServerCertificate=yes")
        parca.append("Encrypt=" + ("yes" if a.get("sifrele", False) else "no"))
    return ";".join(parca)


def baglan(a: dict | None = None, zaman_asimi: int = 30):

    import pyodbc
    a = a if a is not None else ayar_yukle()
    adaylar = [s for s in (a.get("sunucu"), a.get("sunucu_yedek")) if s]
    son = _DURUM.get("sunucuAktif")
    if son in adaylar:
        adaylar.sort(key=lambda s: s != son)
    hata: Exception | None = None
    for i, s in enumerate(adaylar):
        try:

            bag = pyodbc.connect(baglanti_dizesi(a, s),
                                 timeout=min(zaman_asimi, 8) if len(adaylar) > 1 and i == 0 else zaman_asimi)
            _DURUM["sunucuAktif"] = s
            return bag
        except Exception as e:
            hata = e
    raise hata if hata else RuntimeError("SQL sunucu adresi yok (config/sql.json)")


def sorgu_metni(a: dict) -> str:
    if a.get("sorgu"):
        return a["sorgu"]
    al = a["alanlar"]
    secim = ", ".join(f"[{al[k]}] AS [{k}]" for k in ALANLAR if al.get(k))
    kosul = f" WHERE {a['kosul']}" if a.get("kosul") else ""
    return f"SELECT {secim} FROM {a['tablo']}{kosul}"


def _satir_normalize(r: dict, kok: str | None = None) -> dict | None:
    def _f(v):
        try:
            return None if v is None or v == "" else float(v)
        except Exception:
            return None

    r = {str(k).lower(): v for k, v in r.items()}

    def _m(v):
        return "" if v is None else str(v).strip()
    kod = _m(r.get("kod"))
    barkod = _m(r.get("barkod"))
    if not kod and not barkod:
        return None
    yol = _m(r.get("resimpath"))
    boyut = _f(r.get("resimboyut"))
    return {"kod": kod, "barkod": barkod,
            "ad": " ".join(_m(r.get("ad")).split()),
            "fiyat": _f(r.get("fiyat")), "stok": _f(r.get("stok")),
            "marka": _m(r.get("marka")),
            "kdv": _f(r.get("kdv")),
            "aciklama": _m(r.get("aciklama")),
            "kisaAciklama": _m(r.get("kisaaciklama")),
            "urunId": _m(r.get("urunid")) or None,
            "resimPath": yol,
            "resimBoyut": int(boyut) if boyut else None,
            "resimUrl": resim_url(yol, kok)}


def resim_url(yol: str | None, kok: str | None = None) -> str | None:

    ad = str(yol or "").strip().replace("\\", "/").rsplit("/", 1)[-1]
    if not ad:
        return None
    if "." not in ad:
        ad += ".png"
    from urllib.parse import quote
    return (kok or RESIM_KOK).rstrip("/") + "/" + quote(ad)


def sql_oku(a: dict | None = None, zaman_asimi: int = 30) -> list[dict]:

    a = a if a is not None else ayar_yukle()
    if not yapilandirildi_mi(a):
        raise RuntimeError("SQL yapılandırılmadı (config/sql.json)")
    if not etkin_mi(a):
        raise RuntimeError("SQL bağlantısı kapalı (config/sql.json → etkin=false)")
    bag = baglan(a, zaman_asimi)
    try:
        cur = bag.cursor()
        cur.execute(sorgu_metni(a))
        kolonlar = [c[0] for c in cur.description]
        out = []
        for satir in cur.fetchall():
            d = dict(zip(kolonlar, satir))
            n = _satir_normalize(d, a.get("resim_kok"))
            if n:
                out.append(n)
        return out
    finally:
        try:
            bag.close()
        except Exception:
            pass


_SNAP_BELLEK: dict = {"imza": None, "v": {}, "dizin": None, "ad": None}


def snapshot_oku() -> dict:

    try:
        imza = (str(SNAPSHOT_YOL), SNAPSHOT_YOL.stat().st_mtime_ns)
    except OSError:
        return {}
    with _KILIT:
        if _SNAP_BELLEK["imza"] == imza:
            return _SNAP_BELLEK["v"]
    try:
        v = json.loads(SNAPSHOT_YOL.read_text(encoding="utf-8"))
    except Exception:
        return {}
    with _KILIT:
        _SNAP_BELLEK.update(imza=imza, v=v, dizin=None, ad=None)
    return v


def _ad_norm(t) -> str:
    return "".join(str(t or "").casefold().split())


def dizin() -> dict:

    snap = snapshot_oku()
    with _KILIT:
        if _SNAP_BELLEK["dizin"] is not None and _SNAP_BELLEK["v"] is snap:
            return _SNAP_BELLEK["dizin"]
    d: dict = {}
    urunler = snap.get("urunler") or []
    for u in urunler:
        if u.get("kod"):
            d.setdefault(str(u["kod"]).strip().upper(), u)
    for u in urunler:
        if u.get("barkod"):
            d.setdefault(str(u["barkod"]).strip().upper(), u)
    with _KILIT:
        if _SNAP_BELLEK["v"] is snap:
            _SNAP_BELLEK["dizin"] = d
    return d


def urun_bul(*adaylar) -> dict | None:

    d = dizin()
    if not d:
        return None
    for a in adaylar:
        k = str(a or "").strip().upper()
        if not k:
            continue
        u = d.get(k)
        if u is None and k.startswith("CLH") and len(k) > 3:
            u = d.get(k[3:])
        if u is not None:
            return u
    return None


def ad_bul(ad) -> dict | None:

    snap = snapshot_oku()
    with _KILIT:
        h = _SNAP_BELLEK["ad"] if _SNAP_BELLEK["v"] is snap else None
    if h is None:
        h = {}
        for u in snap.get("urunler") or []:
            n = _ad_norm(u.get("ad"))
            if n:
                h.setdefault(n, u)
        with _KILIT:
            if _SNAP_BELLEK["v"] is snap:
                _SNAP_BELLEK["ad"] = h
    return h.get(_ad_norm(ad)) if ad else None


def resim_baglanti(a: dict | None = None):

    a = a if a is not None else ayar_yukle()
    if not (a.get("sunucu") and a.get("veritabani")) or not etkin_mi(a) \
            or not pyodbc_var_mi():
        return None
    return baglan(a, 15)


def resim_bayt(urun_id, bag=None, a: dict | None = None) -> bytes | None:

    if urun_id in (None, ""):
        return None
    a = a if a is not None else ayar_yukle()
    kendi = bag is None
    if kendi:
        bag = resim_baglanti(a)
        if bag is None:
            return None
    try:
        cur = bag.cursor()
        cur.execute((a.get("resim") or {}).get("sorgu") or RESIM_SORGU, urun_id)
        satir = cur.fetchone()
        v = satir[0] if satir else None
        return bytes(v) if v else None
    finally:
        if kendi:
            try:
                bag.close()
            except Exception as e:
                _sessiz(e)


def snapshot_yaz(urunler: list[dict]) -> None:
    SNAPSHOT_YOL.parent.mkdir(parents=True, exist_ok=True)
    gecici = SNAPSHOT_YOL.with_suffix(".tmp")
    gecici.write_text(json.dumps({"zaman": time.strftime("%d.%m %H:%M:%S"),
                                  "adet": len(urunler), "urunler": urunler},
                                 ensure_ascii=False, separators=(",", ":")),
                      encoding="utf-8")
    os.replace(gecici, SNAPSHOT_YOL)


def _anahtar(u: dict) -> str:
    return u.get("kod") or u.get("barkod") or ""


def fark(onceki: list[dict], yeni: list[dict]) -> dict:

    o = {_anahtar(u): u for u in onceki if _anahtar(u)}
    y = {_anahtar(u): u for u in yeni if _anahtar(u)}
    degisen = []
    for k, u in y.items():
        e = o.get(k)
        if not e:
            continue
        for alan in IZLENEN:

            if alan not in KARSILASTIR and alan not in e:
                continue
            if _esit(e.get(alan), u.get(alan)):
                continue
            degisen.append({"kod": u.get("kod"), "barkod": u.get("barkod"),
                            "alan": alan, "eski": _kisa(e.get(alan)),
                            "yeni": _kisa(u.get(alan))})
    return {"yeni": [u for k, u in y.items() if k not in o],
            "silinen": [u for k, u in o.items() if k not in y],
            "degisen": degisen}


def _kisa(v):

    return v[:160] + "…" if isinstance(v, str) and len(v) > 160 else v


def _esit(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) < 0.005
    return (a or "") == (b or "")


def pazaryeri_farki(sql_urunler: list[dict], snap_urunler: list[dict],
                    alanlar=None, paket_bol: bool = False) -> list[dict]:

    alanlar = tuple(alanlar) if alanlar else KARSILASTIR
    sql_bk = {u["barkod"]: u for u in sql_urunler if u.get("barkod")}
    sql_kod = {u["kod"].upper(): u for u in sql_urunler if u.get("kod")}
    isler = []
    for p in snap_urunler or []:
        bk = str(p.get("barkod") or "")
        kod = str(p.get("kod") or "").upper()
        eski = str(p.get("eskiKod") or "").strip().upper()
        m = sql_bk.get(bk) or sql_kod.get(kod) or (
            (sql_kod.get(eski) or sql_kod.get(eski[3:] if eski.startswith("CLH") else eski))
            if eski else None)
        if not m:
            continue
        ty = p.get("ty") or {}
        pz_fiyat = (ty.get("aktif") or {}).get("fiyat") or ty.get("fiyat") or p.get("fiyat")
        pz_stok = ty.get("stok") if ty.get("stok") is not None else p.get("stok")
        pz_ad = p.get("ad")
        sql_stok = m.get("stok")
        if paket_bol and sql_stok is not None:
            try:
                sql_stok = float(max(0, int(sql_stok // max(1, int(p.get("paket") or 1)))))
            except Exception as e:
                _sessiz(e)
        for alan, pzv, sqlv in (("fiyat", pz_fiyat, m.get("fiyat")),
                                ("stok", pz_stok, sql_stok),
                                ("ad", pz_ad, m.get("ad"))):
            if alan not in alanlar:
                continue
            if sqlv is None or sqlv == "":
                continue
            if _esit(pzv, sqlv):
                continue
            is_ = {"barkod": bk, "kod": p.get("kod"), "pz": "TY", "alan": alan,
                   "pazaryeri": pzv, "sql": sqlv, "durum": "bekliyor"}
            is_["uyari"] = _koruma(alan, pzv, sqlv)
            isler.append(is_)
    return isler


def _koruma(alan: str, eski, yeni) -> str | None:

    try:
        if alan == "fiyat" and eski and yeni is not None and float(yeni) < float(eski) * 0.5:
            return "%50'den fazla fiyat düşüşü — onay gerekir"
        if alan == "stok" and yeni is not None and float(yeni) <= 0 and (eski or 0) > 0:
            return "stok sıfırlanıyor — onay gerekir"
        if alan == "ad" and not str(yeni or "").strip():
            return "boş ürün adı — uygulanmaz"
    except Exception:
        return None
    return None


def kuyruk_oku() -> dict:
    try:
        return json.loads(KUYRUK_YOL.read_text(encoding="utf-8"))
    except Exception:
        return {"zaman": None, "fark": {}, "isler": []}


def kuyruk_yaz(f: dict, isler: list[dict]) -> None:
    KUYRUK_YOL.parent.mkdir(parents=True, exist_ok=True)
    KUYRUK_YOL.write_text(json.dumps({"zaman": time.strftime("%d.%m %H:%M:%S"),
                                      "fark": {"yeni": len(f.get("yeni") or []),
                                               "silinen": len(f.get("silinen") or []),
                                               "degisen": len(f.get("degisen") or [])},
                                      "degisen": (f.get("degisen") or [])[:2000],
                                      "yeni": (f.get("yeni") or [])[:500],
                                      "silinen": (f.get("silinen") or [])[:500],
                                      "isler": isler[:5000], "mod": "dry-run"},
                                     ensure_ascii=False), encoding="utf-8")


def kuyruk_ozet() -> dict:
    k = kuyruk_oku()
    isler = k.get("isler") or []
    return {"zaman": k.get("zaman"), "is": len(isler),
            "onayBekleyen": sum(1 for i in isler if i.get("uyari")),
            "fark": k.get("fark") or {}}


def tur(snap_urunler: list[dict] | None = None, zorla: bool = False) -> dict:

    with _KILIT:
        a = ayar_yukle()
        if not yapilandirildi_mi(a):
            _DURUM["sonHata"] = "yapılandırılmadı"
            return {"status": "yapilandirilmadi"}
        if not etkin_mi(a):
            _DURUM["sonHata"] = "bağlantı kapalı (etkin=false)"
            return {"status": "kapali",
                    "snapshotSatir": len(snapshot_oku().get("urunler") or [])}
        t0 = time.time()
        try:
            yeni = sql_oku(a)
        except Exception as e:
            _DURUM["sonHata"] = f"{type(e).__name__}: {str(e)[:160]}"
            _sessiz(e)
            return {"status": "err", "hata": _DURUM["sonHata"],
                    "snapshotSatir": len(snapshot_oku().get("urunler") or [])}
        onceki = snapshot_oku().get("urunler") or []
        f = fark(onceki, yeni)
        isler = pazaryeri_farki(yeni, snap_urunler or [],
                                alanlar=a.get("pazaryeri_karsilastir"),
                                paket_bol=bool(a.get("stok_paket_bol")))
        snapshot_yaz(yeni)
        kuyruk_yaz(f, isler)
        _DURUM.update({"sonOkuma": time.strftime("%d.%m %H:%M:%S"), "sonHata": None,
                       "satir": len(yeni), "sure": round(time.time() - t0, 2),
                       "sonFark": {"yeni": len(f["yeni"]), "silinen": len(f["silinen"]),
                                   "degisen": len(f["degisen"]), "is": len(isler)}})
        print(f"[sql] tur: {len(yeni)} satır · fark +{len(f['yeni'])} −{len(f['silinen'])} "
              f"~{len(f['degisen'])} · pazaryeri işi {len(isler)} (dry-run)", flush=True)
        return {"status": "ok", **_DURUM}


def baglanti_test() -> dict:

    a = ayar_yukle()
    if not yapilandirildi_mi(a):
        return {"status": "err", "hata": "config/sql.json eksik ya da eksik alanlı"}
    if not etkin_mi(a):
        return {"status": "err", "hata": "bağlantı kapalı — config/sql.json içinde etkin=true yapınca açılır"}
    if not pyodbc_var_mi():
        return {"status": "err", "hata": "pyodbc kurulu değil: python -m pip install pyodbc"}
    t0 = time.time()
    try:
        bag = baglan(a, 10)
        cur = bag.cursor()
        cur.execute("SELECT TOP 1 * FROM (" + sorgu_metni(a) + ") t")
        kolon = [c[0] for c in cur.description]
        satir = cur.fetchone()
        bag.close()
        return {"status": "ok", "sure": round(time.time() - t0, 2), "kolonlar": kolon,
                "ornek": _satir_normalize(dict(zip(kolon, satir)), a.get("resim_kok")) if satir else None}
    except Exception as e:
        return {"status": "err", "hata": f"{type(e).__name__}: {str(e)[:300]}"}
