from __future__ import annotations

import hashlib
import json
import math
import re
import threading
import time
from pathlib import Path

from . import cozucu
from .cozucu import sayi_ayikla
from .defter import Defter, kapsam_izinli
from .dosya import atomik_yaz

ROOT = Path(__file__).resolve().parent.parent.parent
IS_KOK = ROOT / "data" / "urun_yukleme"
_KILIT = threading.Lock()


PRATIK_ZORUNLU = {


    "trendyol": ["Desi", "Görsel 1", "Üretici Adı", "Üretici Adres Bilgisi", "Üretici Mail Adresi",
                 "Kullanım Talimatı/Uyarıları"],
    "pazarama": ["Grup Kodu", "Stok Kodu"],
    "hepsiburada": ["Ürün Açıklaması", "Desi", "Garanti Süresi (Ay)"],
    "ptt": ["Ürün Açıklama", "Marka", "Aktif", "Tek Kutu", "Kargo Profili", "Tahmini Kargo Süresi",
            "Garanti Süresi", "Garanti Veren Firma", "Sepet Maksimum Adedi", "Kargosuz Ürün", "Kargo Tedarikçiden"],
}

GEREKLI_URUN_ALANLARI = ("kod", "barkod", "ad", "marka", "fiyat", "stok", "kdv")
KDV_ORANLARI = (0, 1, 10, 20)
FIYAT_MAKS = 10_000_000
STOK_MAKS = 1_000_000
DESI_MAKS = 1000


SATIR_SINIRI = {"hepsiburada": 500, "idefix": 200, "trendyol": 500}
BAYT_SINIRI = {"trendyol": 1048576, "hepsiburada": 10 * 1024 * 1024, "n11": 15 * 1024 * 1024,
               "idefix": 10 * 1024 * 1024, "koctas": 20 * 1024 * 1024}
KAPSAM_IS = (None, "", "is")


def _slug_ad(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", cozucu.fold(s)).strip("-") or "sablon"


def _atomik_yaz(yol: Path, veri) -> None:
    atomik_yaz(yol, json.dumps(veri, ensure_ascii=False, indent=1, default=str))


def sha256_dosya(yol) -> str:
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def is_yolu(is_id: str, kok: Path | None = None) -> Path:
    if not re.fullmatch(r"[0-9]{8}-[0-9]{6}(?:-[0-9]+)?", str(is_id)):
        raise ValueError("geçersiz iş kimliği")
    return (Path(kok) if kok else IS_KOK) / str(is_id)


def yeni_is_id(kok: Path | None = None) -> str:
    kok = Path(kok) if kok else IS_KOK
    with _KILIT:
        taban = time.strftime("%Y%m%d-%H%M%S")
        n, cand = 0, taban
        while (kok / cand).exists():
            n += 1
            cand = "%s-%d" % (taban, n)
        (kok / cand).mkdir(parents=True, exist_ok=True)
        return cand


def _bos(v) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "") or (isinstance(v, float) and math.isnan(v))


def _kimlik(v) -> str:

    if v is None or isinstance(v, bool):
        return ""
    if isinstance(v, float):
        if not math.isfinite(v):
            return ""
        return str(int(v)) if v == int(v) else str(v)
    s = str(v).strip()
    if s.lower() in ("nan", "none", "null"):
        return ""
    if re.fullmatch(r"\d+\.0+", s):
        s = s.split(".")[0]
    return s


def urun_normalle(u: dict) -> dict:

    gec = {}
    g = u.get("gorseller")
    if isinstance(g, str):
        g = re.split(r"[|\n\r;\s]+", g)
    gorseller, atilan = [], []
    for x in (g or []):
        t = "" if x is None or (isinstance(x, float) and math.isnan(x)) else str(x).strip()
        if t and t.lower() not in ("nan", "none", "null"):
            if re.match(r"^https?://[^\s,;|]+\.[^\s,;|]+", t, re.I):
                gorseller.append(t)
            else:
                atilan.append(t[:60])

    def sayi(ad, ham, *, alt=None, ust=None, tam=False, kapali_alt=True):
        if _bos(ham):
            return None
        f = sayi_ayikla(ham)
        if f is None:
            gec[ad] = "sayı değil / belirsiz biçim: %r" % (str(ham)[:30],)
            return None
        if not tam and f == f and abs(f) < 0.005:
            f = 0.0
        if alt is not None and (f < alt or (f == alt and not kapali_alt)):
            gec[ad] = "geçersiz değer: %s" % (str(ham)[:30],)
            return None
        if ust is not None and f > ust:
            gec[ad] = "çok büyük: %s" % (str(ham)[:30],)
            return None
        if tam and f != int(f):
            gec[ad] = "tam sayı olmalı: %s" % (str(ham)[:30],)
            return None
        return int(f) if tam else round(f, 2)

    fiyat = sayi("fiyat", u.get("fiyat"), alt=0, ust=FIYAT_MAKS, kapali_alt=False)
    stok = sayi("stok", u.get("stok"), alt=0, ust=STOK_MAKS, tam=True)
    desi = sayi("desi", u.get("desi"), alt=0, ust=DESI_MAKS, kapali_alt=False)
    kdv = sayi("kdv", u.get("kdv"), tam=True)
    if kdv is not None and kdv not in KDV_ORANLARI:
        gec["kdv"] = "KDV oranı %s olamaz (izinli: %s)" % (kdv, ", ".join("%%%d" % x for x in KDV_ORANLARI))
        kdv = None
    kod = _kimlik(u.get("kod") or u.get("modelKodu") or u.get("stokkodu"))
    barkod = _kimlik(u.get("barkod"))
    if barkod and not re.fullmatch(r"\d{8,20}", barkod):
        gec["barkod"] = "barkod yalnız rakam olmalı (8-20 hane): %r" % (barkod[:24],)
    ad = "" if _bos(u.get("ad")) else str(u.get("ad")).strip()
    return {
        "kod": kod, "barkod": barkod, "ad": ad,
        "aciklama": "" if _bos(u.get("aciklama")) else u.get("aciklama"),
        "marka": "" if _bos(u.get("marka")) else str(u.get("marka")).strip(),
        "fiyat": fiyat, "stok": stok, "kdv": kdv, "desi": desi, "gorseller": gorseller,
        "kategori_adi": u.get("kategori_adi") or u.get("kategori"), "master": u.get("master"), "gecersiz": gec,
        "gorsel_atilan": atilan,
    }


def _yinelenenleri_isle(urunler: list) -> None:
    for alan, etiket in (("kod", "kod"), ("barkod", "barkod")):
        sayac = {}
        for u in urunler:
            if u.get(alan):
                sayac[u[alan]] = sayac.get(u[alan], 0) + 1
        for u in urunler:
            if u.get(alan) and sayac[u[alan]] > 1:
                u["gecersiz"][etiket] = "bu iş içinde %d ürün aynı %s'u taşıyor" % (sayac[u[alan]], etiket)


def _kategori_uyumu(pz: str, u: dict, hedef: dict, sema: dict):

    if cozucu.kategori_uyumsuz(pz, sema.get("slug"), u.get("ad")):
        return False
    if pz != "koctas":
        return None
    try:
        from .kurallar import modul_yukle
        m = modul_yukle("koctas")
        f = getattr(m, "kategori_uyumu", None)
        return f(u.get("ad"), hedef.get("kategori") or sema.get("kategori_adi")) if f else None
    except Exception:
        return None


def eksik_girdi(u: dict) -> list:

    gec = u.get("gecersiz") or {}
    out = [a for a in GEREKLI_URUN_ALANLARI if u.get(a) in (None, "") and a not in gec]
    out += ["%s (%s)" % (a, n) for a, n in gec.items()]
    if not u.get("gorseller"):
        out.append("gorsel")
    return out


def hazirla(is_dict: dict, *, is_id: str | None = None, kok: Path | None = None, **kw) -> dict:

    is_id = is_id or yeni_is_id(kok)
    try:
        return _hazirla(is_dict, is_id=is_id, kok=kok, **kw)
    except Exception as e:
        try:
            _atomik_yaz(is_yolu(is_id, kok) / "ozet.json", {"is_id": is_id, "durum": "hata", "pazaryerleri": {},
                                                           "hata": "hazırlık beklenmeyen hatayla durdu: %s: %s" % (type(e).__name__, str(e)[:200])})
        except Exception:
            pass
        raise


def _hazirla(is_dict: dict, *, is_id: str | None = None, kok: Path | None = None, sablon_oku=None, yaz=None,
             kural_cikar=None, dogrula=None, defter: Defter | None = None, ilerleme=None, liste_getir=None) -> dict:

    if sablon_oku is None or yaz is None:
        from . import sablon as _s, yazici as _y
        sablon_oku = sablon_oku or _s.sablon_oku
        yaz = yaz or _y.yaz
        liste_getir = liste_getir or _s.liste_getir
    if kural_cikar is None:
        from .kurallar import cikar as kural_cikar
    if dogrula is None:
        from .dogrula import dogrula as _d
        dogrula = _d
    defter = defter if defter is not None else Defter()
    is_id = is_id or yeni_is_id(kok)
    dizin = is_yolu(is_id, kok)
    dizin.mkdir(parents=True, exist_ok=True)
    _atomik_yaz(dizin / "ozet.json", {"is_id": is_id, "durum": "hazirlaniyor", "pazaryerleri": {},
                                      "olusturma": time.strftime("%Y-%m-%d %H:%M:%S")})
    try:
        from .kurallar import uyarilari_temizle
        uyarilari_temizle()
    except Exception:
        pass


    ham = is_dict.get("urunler_ham") if is_dict.get("urunler_ham") is not None else is_dict.get("urunler", [])
    urunler = [urun_normalle(u) for u in ham]
    _yinelenenleri_isle(urunler)
    hedefler = is_dict.get("hedefler") or {}
    cevaplar = is_dict.get("cevaplar") or {}
    ozet = {"is_id": is_id, "durum": "hazirlaniyor", "olusturma": time.strftime("%Y-%m-%d %H:%M:%S"),
            "pazaryerleri": {}, "eksik_girdi": {}, "uyarilar": [],
            "urunler": [{"kod": u["kod"], "barkod": u["barkod"], "ad": u["ad"], "marka": u["marka"], "fiyat": u["fiyat"],
                         "stok": u["stok"], "kdv": u["kdv"], "desi": u["desi"]} for u in urunler]}
    for u in urunler:
        e = eksik_girdi(u)
        if e:
            ozet["eksik_girdi"][u["kod"] or u["barkod"] or u["ad"][:30] or "?"] = e
        if u.get("gorsel_atilan"):
            ozet["uyarilar"].append({"kaynak": "girdi", "mesaj": "%s: geçersiz görsel adresi atıldı (yalnız http/https): %s"
                                     % (u["kod"] or u["ad"][:20], "; ".join(u["gorsel_atilan"][:3])), "adet": len(u["gorsel_atilan"])})

    for pz, hedef in hedefler.items():
        if ilerleme:
            ilerleme("%s şablonu okunuyor" % pz)
        pr = {"sablon": hedef.get("sablon"), "dosya": None, "dosya_sha256": None, "satir": 0,
              "sayim": {"otomatik": 0, "oneri": 0, "sor": 0, "bos": 0},
              "inceleme": [], "dogrulama": None, "hata": None, "uyarilar": [], "dislanan": [], "durum": "hata"}
        ozet["pazaryerleri"][pz] = pr
        try:
            if re.search(r"[\\/]|^[A-Za-z]:|^\.\.", str(hedef.get("sablon") or "")):
                raise ValueError("şablon adı yol içeremez (yalnız şablon deposundaki adlar)")
            kw = {k: hedef[k] for k in ("kategori", "urun_tipi") if hedef.get(k)}
            sema = sablon_oku(pz, hedef["sablon"], **kw)
        except Exception as e:
            pr["hata"] = "şablon okunamadı: %s: %s" % (type(e).__name__, str(e)[:200])
            continue
        from .sablon import KULLANILMAZ
        _dn = Path(str(sema.get("dosya") or "")).name.lower()
        if _dn in KULLANILMAZ:
            pr["hata"] = "şablon kullanılamaz: %s" % KULLANILMAZ[_dn]
            continue
        if len(urunler) > SATIR_SINIRI.get(pz, 10 ** 9):
            pr["hata"] = "%s tek dosyada en çok %d ürün alır (şu an %d): işi parçalara bölün" % (
                pz, SATIR_SINIRI[pz], len(urunler))
            continue
        pr["uyarilar"].extend(sema.get("uyarilar") or [])
        pr["slug"] = sema.get("slug")
        pr["sablon_adi"] = sema.get("kategori_adi") or sema.get("slug")
        pr["kolon_etiketleri"] = sorted({cozucu.fold(k["etiket"]) for k in sema.get("kolonlar", [])})
        satirlar, liste_onbellek, satir_urun = [], {}, []
        for u in urunler:
            cv = (cevaplar.get(u["kod"]) or {}).get(pz) or {}
            kayit = cozucu.coz_urun(pz, sema, u, kural_cikar=kural_cikar, defter=defter, cevaplar=cv,
                                    pratik_zorunlu=PRATIK_ZORUNLU.get(pz), liste_getir=liste_getir,
                                    liste_onbellek=liste_onbellek)
            uyum = _kategori_uyumu(pz, u, hedef, sema)
            cvf = {cozucu.fold(k): v for k, v in cv.items()}
            uyum_cevap = cozucu.fold(cvf.get("kategori uyumu", ""))
            if uyum_cevap.startswith("hayir"):
                pr["dislanan"].append({"kod": u["kod"], "ad": u["ad"], "neden": "kategori uyumsuz: kullanıcı 'Hayır' dedi"})
                continue
            satirlar.append({k["kolon"]: k["deger"] for k in kayit if k["deger"] is not None})
            satir_urun.append(u)
            if uyum is False and not uyum_cevap.startswith("evet"):
                pr["sayim"]["sor"] = pr["sayim"].get("sor", 0) + 1
                pr["inceleme"].append({
                    "kod": u["kod"], "ad": u["ad"], "pz": pz, "kolon": 0, "etiket": "Kategori uyumu", "sinif": "sor",
                    "soru": "Ürün adı seçilen kategoriye (%s) uymuyor görünüyor. Yine de bu kategoriye mi yüklensin?"
                            % (sema.get("kategori_adi") or hedef.get("kategori") or hedef.get("sablon")),
                    "secenekler": ["Evet, bu kategoriye yükle", "Hayır (bu ürünü bu pazaryerine yükleme)"],
                    "liste_boyut": 2, "oneri": None, "oneri_guven": 0.0,
                    "neden": "kategori-ürün uyumsuzluğu şüphesi (kural modülü)"})
            for k in kayit:
                pr["sayim"][k["sinif"]] = pr["sayim"].get(k["sinif"], 0) + 1
                if k["sinif"] in ("sor", "oneri"):
                    pr["inceleme"].append({
                        "kod": u["kod"], "ad": u["ad"], "pz": pz, "kolon": k["kolon"], "etiket": k["etiket"],
                        "sinif": k["sinif"], "soru": k.get("soru") or ("%s nedir?" % k["etiket"]),
                        "secenekler": k.get("secenekler"), "liste_boyut": k.get("liste_boyut", 0),

                        "oneri": k["deger"] if k["sinif"] == "oneri" else None,
                        "oneri_guven": k["guven"] if k["sinif"] == "oneri" else 0.0,
                        "ipucu": k.get("oneri") if k["sinif"] == "sor" else None,
                        "ipucu_guven": k.get("oneri_guven", 0.0) if k["sinif"] == "sor" else 0.0,
                        "kaynak": k.get("kaynak"), "neden": k.get("neden"),
                    })
        if not satirlar:
            pr["hata"] = "yazılacak ürün kalmadı (hepsi dışlandı)"
            continue
        cikti = dizin / pz / ("%s-%s%s" % (_slug_ad(sema.get("slug") or hedef.get("sablon") or "sablon")[:50], is_id,
                                          Path(sema["dosya"]).suffix))
        try:
            if ilerleme:
                ilerleme("%s dosyası yazılıyor" % pz)
            y = yaz(sema, satirlar, str(cikti))
            pr["dosya"], pr["satir"] = str(cikti), y.get("yazilan_satir", len(satirlar))
            pr["uyarilar"].extend(y.get("uyarilar") or [])
            pr["yapi"] = y.get("dogrulama")
            ek = [x for x in (PRATIK_ZORUNLU.get(pz) or [])]
            d = dogrula(sema, cikti, zorunlu_ek=ek, liste_getir=liste_getir)
            pr["dogrulama"] = {"hata_sayisi": len(d["hatalar"]), "uyari_sayisi": len(d["uyarilar"]),
                               "hatalar": d["hatalar"][:200], "uyarilar": d["uyarilar"][:100]}
            _dogrulama_hatalarini_soruya_cevir(pr, sema, d["hatalar"], satir_urun)
            try:
                pr["dosya_sha256"] = sha256_dosya(cikti)
                boyut = Path(cikti).stat().st_size
            except FileNotFoundError:
                pr["uyarilar"].append("çıktı dosyası diskte bulunamadı")
                boyut = 0
            if boyut > BAYT_SINIRI.get(pz, 10 ** 12):
                pr["hata"] = "çıktı dosyası %d bayt: %s tek dosyada en çok %d bayt alır — işi bölün" % (boyut, pz, BAYT_SINIRI[pz])
            yp = pr.get("yapi") or {}
            if yp and (yp.get("yapi_tamam") is False or yp.get("acilir") is False) and not pr["hata"]:
                pr["hata"] = "çıktı dosyasının yapı doğrulaması başarısız (açılamıyor / şablon yapısı bozuk): %s" % "; ".join(
                    str(x) for x in (yp.get("uyarilar") or [])[:3])
        except Exception as e:
            pr["hata"] = "dosya yazılamadı: %s: %s" % (type(e).__name__, str(e)[:200])


    bekleyen = 0
    for pz, pr in ozet["pazaryerleri"].items():
        sor_oneri = pr["sayim"].get("sor", 0) + pr["sayim"].get("oneri", 0)
        bekleyen += sor_oneri
        dg = pr["dogrulama"] or {}
        if pr["hata"]:
            pr["durum"] = "hata"
        elif sor_oneri or dg.get("hata_sayisi") or ozet["eksik_girdi"]:
            pr["durum"] = "inceleme_bekliyor"
        else:
            pr["durum"] = "hazir"
    try:
        from .kurallar import uyarilar as _ku
        ozet["uyarilar"] = (list(ozet.get("uyarilar") or []) + [dict(x) for x in (_ku() or [])])[:50]
    except Exception:
        pass
    ozet["bekleyen_inceleme"] = bekleyen
    durumlar = [pr["durum"] for pr in ozet["pazaryerleri"].values()]
    ozet["durum"] = "hazir" if durumlar and all(x == "hazir" for x in durumlar) else "inceleme_bekliyor"
    _atomik_yaz(dizin / "is.json", {"is_id": is_id, "urunler": urunler, "urunler_ham": ham, "hedefler": hedefler, "cevaplar": cevaplar,
                                    "kaynak": is_dict.get("kaynak", "form")})
    _atomik_yaz(dizin / "ozet.json", ozet)
    return ozet


def _dogrulama_hatalarini_soruya_cevir(pr: dict, sema: dict, hatalar: list, satir_urun: list) -> None:

    kolon_ad = {k["etiket"]: k for k in sema.get("kolonlar", [])}
    vs = int(sema.get("veri_satiri") or 2)
    for h in hatalar:
        et = h.get("kolon")
        idx = int(h.get("satir") or 0) - vs
        if not et or et in ("kod", "barkod") or not (0 <= idx < len(satir_urun)) or et not in kolon_ad:
            continue
        u = satir_urun[idx]
        if any(q.get("kod") == u["kod"] and q.get("etiket") == et for q in pr["inceleme"]):
            continue
        kol = kolon_ad[et]
        liste = kol.get("liste") or []
        pr["inceleme"].append({
            "kod": u["kod"], "ad": u["ad"], "pz": sema.get("pazaryeri"), "kolon": kol["no"], "etiket": et, "sinif": "sor",
            "soru": kol.get("soru") or ("%s nedir?" % et), "secenekler": list(liste[:cozucu.SECENEK_GOSTER]) or None,
            "liste_boyut": len(liste) or int(kol.get("liste_boyut") or 0), "oneri": None, "oneri_guven": 0.0,
            "ipucu": None, "ipucu_guven": 0.0, "kaynak": None, "neden": "doğrulama: %s" % h.get("sorun")})
        pr["sayim"]["sor"] = pr["sayim"].get("sor", 0) + 1
        if pr["sayim"].get("otomatik", 0) > 0:
            pr["sayim"]["otomatik"] -= 1


_KAPSAMLAR = ("is", "urun", "kategori", "genel")


def cevap_dogrula(is_id: str, cevaplar, *, kok: Path | None = None) -> list:

    if not isinstance(cevaplar, list) or not cevaplar:
        raise ValueError("cevap yok")
    if len(cevaplar) > 5000:
        raise ValueError("çok fazla cevap (en çok 5000)")
    isd = json.loads((is_yolu(is_id, kok) / "is.json").read_text(encoding="utf-8"))
    kodlar = {str(u.get("kod")) for u in isd.get("urunler", [])}
    pzler = set((isd.get("hedefler") or {}))
    out = []
    for i, c in enumerate(cevaplar):
        if not isinstance(c, dict):
            raise ValueError("cevap %d nesne değil" % (i + 1))
        kod, pz, et, dv = str(c.get("kod", "")), str(c.get("pz", "")), c.get("etiket"), c.get("deger")
        if kod not in kodlar:
            raise ValueError("cevap %d: bu işte böyle bir ürün yok (%s)" % (i + 1, kod[:30]))
        if pz not in pzler:
            raise ValueError("cevap %d: bu işte %s hedefi yok" % (i + 1, pz[:20]))
        if not isinstance(et, str) or not et.strip() or len(et) > 200:
            raise ValueError("cevap %d: alan adı geçersiz" % (i + 1))
        if dv is not None and (not isinstance(dv, (str, int, float)) or isinstance(dv, bool)):
            raise ValueError("cevap %d: değer metin/sayı olmalı" % (i + 1))
        if isinstance(dv, float) and not math.isfinite(dv):
            raise ValueError("cevap %d: değer sayı değil" % (i + 1))
        if dv is not None and len(str(dv)) > 5000:
            raise ValueError("cevap %d: değer çok uzun" % (i + 1))
        kp = c.get("kapsam")
        if kp not in KAPSAM_IS and kp not in _KAPSAMLAR:
            raise ValueError("cevap %d: kapsam is|urun|kategori|genel olmalı" % (i + 1))
        out.append({"kod": kod, "pz": pz, "etiket": et.strip(), "deger": dv, "kapsam": kp or "is"})
    return out


def _cevap_gecerli_mi(sema, etiket, deger):

    if not sema:
        return False, "şablon okunamadı"
    kol = next((k for k in sema.get("kolonlar", []) if cozucu.fold(k["etiket"]) == cozucu.fold(etiket)), None)
    if kol is None:
        return False, "şablonda böyle bir alan yok"
    liste = kol.get("liste")
    if liste and cozucu._liste_uyumu(deger, liste) is None:
        return False, "izinli listede yok"
    if kol.get("veri_tipi") in ("decimal", "whole") and cozucu.sayi_ayikla(deger) is None:
        return False, "sayı değil"
    return True, None


def cevap_uygula(is_id: str, cevaplar: list, *, kok: Path | None = None, defter: Defter | None = None, **enj) -> dict:

    dizin = is_yolu(is_id, kok)
    isd = json.loads((dizin / "is.json").read_text(encoding="utf-8"))
    defter = defter if defter is not None else Defter()
    try:
        onceki = json.loads((dizin / "ozet.json").read_text(encoding="utf-8"))
        slug_of = {pz: (v or {}).get("slug") for pz, v in (onceki.get("pazaryerleri") or {}).items()}
    except (OSError, ValueError):
        slug_of = {pz: _slug_ad((h or {}).get("sablon") or "") for pz, h in (isd.get("hedefler") or {}).items()}
    marka_of = {str(u.get("kod")): u.get("marka") for u in isd.get("urunler", [])}
    notlar = []
    semalar = {}

    def sema_al(pz):
        if pz not in semalar:
            h = (isd.get("hedefler") or {}).get(pz) or {}
            try:
                oku = enj.get("sablon_oku")
                if oku is None:
                    from . import sablon as _s
                    oku = _s.sablon_oku
                kw = {k: h[k] for k in ("kategori", "urun_tipi") if h.get(k)}
                semalar[pz] = oku(pz, h["sablon"], **kw)
            except Exception:
                semalar[pz] = None
        return semalar[pz]
    for c in cevaplar:
        kod, pz, et, dv = str(c["kod"]), c["pz"], c["etiket"], c.get("deger")
        if dv is None or str(dv).strip() == "":
            continue
        isd.setdefault("cevaplar", {}).setdefault(kod, {}).setdefault(pz, {})[et] = dv
        kp = c.get("kapsam") or "is"
        if kp in KAPSAM_IS or cozucu.fold(et) == "kategori uyumu":
            continue
        slug = c.get("slug") or slug_of.get(pz)
        gecerli, neden_g = _cevap_gecerli_mi(sema_al(pz), et, dv)
        if not gecerli:
            notlar.append("'%s' (%s) hatırlanmadı: %s (bu iş için kullanıldı)" % (et, kod, neden_g))
            continue
        for deneme in {"genel": ("genel", "kategori", "urun"), "kategori": ("kategori", "urun"), "urun": ("urun",)}[kp]:
            izin, _neden = kapsam_izinli(et, deneme)
            if not izin:
                continue
            try:
                defter.kaydet(pz, slug, et, dv, deneme, kod if deneme == "urun" else None, marka_of.get(kod))
            except ValueError:
                continue
            if deneme != kp:
                notlar.append("'%s' (%s) %r kapsamında istendi; yalnız %r kapsamında hatırlandı" % (et, kod, kp, deneme))
            break
        else:
            notlar.append("'%s' (%s) hatırlanamadı (bu iş için kullanıldı)" % (et, kod))
    ozet = hazirla(isd, is_id=is_id, kok=kok, defter=defter, **enj)
    if notlar:
        ozet["uyarilar"] = list(ozet.get("uyarilar") or []) + [{"kaynak": "defter", "mesaj": n, "adet": 1} for n in notlar]
        _atomik_yaz(dizin / "ozet.json", ozet)
    return ozet


def ozet_oku(is_id: str, *, kok: Path | None = None) -> dict | None:
    yol = is_yolu(is_id, kok) / "ozet.json"
    son = None
    for deneme in range(5):
        try:
            return json.loads(yol.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (PermissionError, ValueError, OSError) as e:
            son = e
            time.sleep(0.04 * (deneme + 1))
    raise son
