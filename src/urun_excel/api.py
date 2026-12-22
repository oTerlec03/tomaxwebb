from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

from . import orkestra, yukle as _yukle
from .cozucu import fold, kategori_uyumsuz as _kategori_uyumsuz

ROOT = Path(__file__).resolve().parent.parent.parent
PAZARYERLERI = {
    "trendyol": "Trendyol", "hepsiburada": "Hepsiburada", "n11": "N11", "pazarama": "Pazarama",
    "idefix": "İdefix", "koctas": "Koçtaş", "ptt": "PTT AVM", "amazon": "Amazon",
}
MASTER_SAYFA = {"trendyol": "Trendyol", "hepsiburada": "Hepsiburada", "n11": "N11", "pazarama": "Pazarama",
                "idefix": "Idefix", "koctas": "Koctas", "ptt": "PTT", "amazon": "Amazon"}

YUKLEYICILI = set(_yukle.YUKLEYICI)

_ISLER: dict = {}
_KILIT = threading.Lock()


def kapsam() -> dict:

    from . import sablon
    dog = _yukle.dogrulama_durumu()
    out = {}
    for pz, ad in PAZARYERLERI.items():
        try:
            n = len(sablon.sablon_listesi(pz))
        except Exception:
            n = 0
        out[pz] = {"ad": ad, "sablon_sayisi": n, "yukleyici": pz in YUKLEYICILI,
                   "canli_dogrulandi": pz in dog, "ilk_basarili": (dog.get(pz) or {}).get("ilk_basarili"),
                   "pilot_azami": None if pz in dog else _yukle.PILOT_AZAMI}
    out["_yukleme_calisiyor"] = _yukle.calisiyor()
    try:
        out["_indeks"] = sablon.indeks_durumu()
    except Exception:
        out["_indeks"] = {"var": False, "bayat": True}
    return out


def _kayitlar(pz: str) -> list:

    from . import sablon
    idx = sablon.indeks_oku() or {}
    kayitlar = [k for k in idx.get("sablonlar", []) if k.get("pazaryeri") == pz
                and Path(k.get("dosya") or "").name.lower() not in sablon.KULLANILMAZ]
    en_yeni = {}
    for k in kayitlar:
        a = fold(k.get("kategori_adi") or k.get("slug"))
        if a not in en_yeni or (k.get("mtime") or 0) > (en_yeni[a].get("mtime") or 0):
            en_yeni[a] = k
    return [k for k in kayitlar if en_yeni[fold(k.get("kategori_adi") or k.get("slug"))] is k]


def sablonlar(pz: str) -> list:

    from . import sablon
    liste = []
    if pz == "koctas":
        for k in _kayitlar(pz)[:1]:
            sema = sablon.sablon_oku("koctas", k["slug"] if k.get("slug") else k["dosya"])
            for c in (sema.get("ek") or {}).get("kategoriler", []):
                liste.append({"slug": c.get("slug"), "ad": c.get("son_ad") or c.get("ad"), "yol": c.get("ad"),
                              "zorunlu_sayisi": len(c.get("zorunlu") or []),
                              "hedef": {"sablon": k.get("slug") or k["dosya"], "kategori": c.get("ad")}})
    elif pz == "amazon":
        for tip in sorted(sablon.amazon_urun_tipleri()):
            liste.append({"slug": tip.lower(), "ad": tip, "yol": tip, "zorunlu_sayisi": None,
                          "hedef": {"sablon": tip, "urun_tipi": tip}})
    else:
        for k in _kayitlar(pz):
            liste.append({"slug": k.get("slug"), "ad": k.get("kategori_adi"), "yol": k.get("kategori_adi"),
                          "kategori_id": k.get("kategori_id"), "zorunlu_sayisi": len(k.get("zorunlu") or []),

                          "hedef": {"sablon": Path(k.get("dosya") or "").name or k.get("slug")}})
    return sorted(liste, key=lambda x: fold(x.get("ad")))


def _kok_eslesir(a: str, b: str) -> bool:

    if a == b:
        return True
    n = min(len(a), len(b))
    if n < 4:
        return False
    ortak = 0
    for x, y in zip(a, b):
        if x != y:
            break
        ortak += 1
    return ortak >= 4 and ortak >= 0.8 * n


_GENEL_JETON = {"set", "seti", "takim", "takimi", "adet", "parca", "parcali", "metre", "paket", "li", "lu", "pro", "ve", "ile"}


def kategori_oner(pz: str, ad: str, *, master_yol: Path | None = None, k: int = 4) -> list:

    from . import sablon
    from .. import urun_yarat
    secenekler = sablonlar(pz)
    if not secenekler:
        return []
    if len(secenekler) == 1:
        return [dict(secenekler[0], skor=1.0, kaynak="tek şablon")]
    if pz == "amazon":
        try:
            from .kurallar import ptt_amazon as _pa
            v, g, _kaynak = _pa._amz_pt(ad)
        except Exception:
            v, g = None, 0.0
        if v and float(g or 0) >= 0.6:
            es = [s for s in secenekler if str(s.get("ad") or "").upper() == str(v).upper()]
            if es:
                return [dict(es[0], skor=round(float(g or 0.6), 3), kaynak="ürün adı kuralı")]
        return []
    jt = set(urun_yarat.jeton(ad)) - _GENEL_JETON
    disla = {s["slug"]: True for s in secenekler if _kategori_uyumsuz(pz, s.get("slug"), ad)}
    skor = {s["slug"]: [0.0, 0.0, s] for s in secenekler}
    uyum = None
    if pz == "koctas":
        try:
            from .kurallar import modul_yukle
            uyum = getattr(modul_yukle("koctas"), "kategori_uyumu", None)
        except Exception:
            uyum = None
    for s in secenekler:
        if disla.get(s["slug"]):
            continue
        hedef = set(urun_yarat.jeton(" ".join([str(s.get("ad") or ""), str(s.get("yol") or ""),
                                               str(s.get("slug") or "").replace("-", " ")]))) - _GENEL_JETON
        if jt and hedef:
            eslesen = sum(1 for h in hedef if any(_kok_eslesir(h, t) for t in jt))
            if eslesen:
                skor[s["slug"]][0] = eslesen / len(hedef) + 0.15 * eslesen
        if uyum is not None:
            try:
                if uyum(ad, s.get("yol")) is True:
                    skor[s["slug"]][0] += 1.0
            except Exception:
                pass
    by_fold = {fold(s["ad"]): s for s in secenekler}
    for s in secenekler:
        by_fold.setdefault(fold(s.get("yol")), s)
    sayfa = MASTER_SAYFA.get(pz)
    if master_yol and sayfa:
        try:
            oylar = urun_yarat.master_oner(ad, sayfa, Path(master_yol), k=k + 2)
            mx = max([o.get("oy", 0) for o in oylar] + [1e-9])
            for o in oylar:
                s = by_fold.get(fold(o["ad"]))
                if s is None and pz not in ("koctas", "amazon"):
                    try:
                        yol = sablon.sablon_bul(pz, o["ad"])
                    except ValueError:
                        yol = None
                    if yol is not None:
                        s = next((x for x in secenekler if x.get("slug") and yol.stem.lower().startswith(str(x["slug"])[:12])), None)
                if s is not None:
                    skor[s["slug"]][1] = max(skor[s["slug"]][1], o.get("oy", 0) / mx)
        except Exception:
            pass
    sirali = sorted(skor.values(), key=lambda v: -(1.2 * v[0] + 1.0 * v[1]))
    out = []
    for jeton_s, master_s, s in sirali:
        toplam = 1.2 * jeton_s + master_s
        if toplam <= 0 or len(out) >= k:
            break
        if disla.get(s["slug"]):
            continue
        kaynak = "ad + MASTER'dan öğrenen" if jeton_s and master_s else ("MASTER'dan öğrenen" if master_s else "ad eşleşmesi")
        out.append(dict(s, skor=round(toplam, 3), kaynak=kaynak))
    return out


IS_SAKLAMA_GUN = 30
IS_SAKLAMA_AZAMI = 200
URUN_AZAMI = 500


def _is_kaydet(is_id: str, **kw) -> None:
    with _KILIT:
        _ISLER.setdefault(is_id, {}).update(kw)


def _calistir(kayit_id, fn, *a, **kw):

    try:
        _is_kaydet(kayit_id, durum="calisiyor", asama="başladı", baslangic=time.time(), hata=None)
        fn(*a, **kw, ilerleme=lambda m: _is_kaydet(kayit_id, asama=m))
        _is_kaydet(kayit_id, durum="bitti", asama="bitti")
    except Exception as e:
        _is_kaydet(kayit_id, durum="hata", asama="hata", hata="%s: %s" % (type(e).__name__, _yukle.maskele(str(e), 300)))


def _mesgul_is(is_id: str):

    with _KILIT:
        c = _ISLER.get(is_id) or {}
        if c.get("durum") in ("sirada", "calisiyor"):
            return "iş şu an işleniyor (%s)" % (c.get("asama") or c.get("durum"))
        if c.get("yukleme") == "calisiyor":
            return "bu iş için yükleme sürüyor"
    return None


def temizle(*, gun: int = IS_SAKLAMA_GUN, azami: int = IS_SAKLAMA_AZAMI) -> int:

    import shutil
    kok = orkestra.IS_KOK
    if not kok.is_dir():
        return 0
    isler = []
    for d in kok.iterdir():
        if not d.is_dir():
            continue
        try:
            orkestra.is_yolu(d.name)
            isler.append((d.stat().st_mtime, d))
        except (ValueError, OSError):
            continue
    isler.sort(reverse=True)
    sinir = time.time() - gun * 86400
    silinecek = [d for i, (m, d) in enumerate(isler) if (m < sinir or i >= azami) and not _mesgul_is(d.name)]
    n = 0
    for d in silinecek:
        try:
            shutil.rmtree(d)
            n += 1
        except OSError:
            continue
    return n


def _urunler_dogrula(urunler):
    if not isinstance(urunler, list) or not urunler:
        return "ürün yok"
    if len(urunler) > URUN_AZAMI:
        return "bir işte en çok %d ürün (şu an %d): bölün" % (URUN_AZAMI, len(urunler))
    if not all(isinstance(u, dict) for u in urunler):
        return "ürünler nesne olmalı"
    return None


def _hedefler_dogrula(hedefler):
    if not isinstance(hedefler, dict) or not hedefler:
        return "pazaryeri/şablon seçilmedi"
    gecersiz = [pz for pz in hedefler if pz not in PAZARYERLERI]
    if gecersiz:
        return "bilinmeyen pazaryeri: %s" % ", ".join(str(g)[:20] for g in gecersiz)
    for pz, h in hedefler.items():
        if not isinstance(h, dict) or not isinstance(h.get("sablon"), str) or not h["sablon"].strip():
            return "%s için şablon seçilmedi" % pz
        for k in ("sablon", "kategori", "urun_tipi"):
            v = h.get(k)
            if v is not None and (not isinstance(v, str) or len(v) > 300):
                return "%s: %s geçersiz" % (pz, k)
        h["sablon"] = h["sablon"].strip()
        if not h["sablon"]:
            return "%s için şablon seçilmedi" % pz

        if re.search(r"[\\/]|^[A-Za-z]:|\.\.", h["sablon"]):
            return "%s: şablon adı geçersiz" % pz
    return None


def hazirla_baslat(govde: dict) -> dict:

    urunler = govde.get("urunler")
    hedefler = govde.get("hedefler")
    h = _urunler_dogrula(urunler) or _hedefler_dogrula(hedefler)
    if h:
        return {"status": "err", "hata": h}
    try:
        temizle()
    except Exception:
        pass
    is_id = orkestra.yeni_is_id()
    _is_kaydet(is_id, durum="sirada", asama="sırada")
    t = threading.Thread(target=_calistir, args=(is_id, orkestra.hazirla, {"urunler": urunler, "hedefler": hedefler,
                                                                            "kaynak": str(govde.get("kaynak", "form"))[:30]}),
                         kwargs={"is_id": is_id}, daemon=True)
    t.start()
    return {"status": "ok", "is_id": is_id}


def cevap_baslat(is_id: str, cevaplar: list) -> dict:
    orkestra.is_yolu(is_id)
    if orkestra.ozet_oku(is_id) is None:
        return {"status": "err", "hata": "iş bulunamadı"}
    try:
        temiz = orkestra.cevap_dogrula(is_id, cevaplar)
    except (ValueError, OSError) as e:
        return {"status": "err", "hata": _yukle.maskele(str(e), 200)}
    with _KILIT:
        c = _ISLER.get(is_id) or {}
        if c.get("durum") in ("sirada", "calisiyor") or c.get("yukleme") == "calisiyor":
            return {"status": "err", "hata": "iş şu an işleniyor — bitince tekrar deneyin"}
        _ISLER.setdefault(is_id, {}).update(durum="sirada", asama="sırada", hata=None)
    t = threading.Thread(target=_calistir, args=(is_id, orkestra.cevap_uygula, is_id, temiz), daemon=True)
    t.start()
    return {"status": "ok", "is_id": is_id}


def yukle_baslat(is_id: str, pazaryerleri: list, onay: bool, *, tekrar: bool = False, belirsizi_gec: bool = False,
                 mesgul=None) -> dict:
    orkestra.is_yolu(is_id)
    if onay is not True:
        return {"status": "err", "hata": "açık onay gerekli"}
    if orkestra.ozet_oku(is_id) is None:
        return {"status": "err", "hata": "iş bulunamadı"}
    bilinmeyen = [p for p in pazaryerleri if p not in YUKLEYICILI]
    if bilinmeyen:
        return {"status": "err", "hata": "yükleyici yok (elle yükleyin): %s" % ", ".join(str(b)[:20] for b in bilinmeyen)}
    kapi = _yukle.kapi_ozeti(is_id, pazaryerleri, tekrar=tekrar, belirsizi_gec=belirsizi_gec, mesgul=mesgul)
    if kapi["status"] != "ok":
        return kapi
    with _KILIT:
        c = _ISLER.get(is_id) or {}
        if c.get("durum") in ("sirada", "calisiyor") or c.get("yukleme") == "calisiyor":
            return {"status": "err", "hata": "bu iş şu an işleniyor / yükleme zaten sürüyor"}
        _ISLER.setdefault(is_id, {}).update(yukleme="calisiyor", yukleme_sonuc=None, hata=None)
    _yukle.calisiyor_say(+1)

    def _is():
        try:
            r = _yukle.yukle(is_id, kapi["uygun"], True, tekrar=tekrar, belirsizi_gec=belirsizi_gec, mesgul=mesgul,
                             ilerleme=lambda m: _is_kaydet(is_id, asama=m))
            _is_kaydet(is_id, yukleme="bitti", yukleme_sonuc=r)
        except Exception as e:
            _is_kaydet(is_id, yukleme="hata", hata="%s: %s" % (type(e).__name__, _yukle.maskele(str(e), 300)))
        finally:
            _yukle.calisiyor_say(-1)
    threading.Thread(target=_is, daemon=True).start()
    return {"status": "ok", "is_id": is_id, "baslayan": kapi["uygun"], "engellenen": kapi["engellenen"]}


def dogrulandi_isaretle(is_id: str, pz: str, onay: bool, not_: str = "") -> dict:

    orkestra.is_yolu(is_id)
    if onay is not True:
        return {"status": "err", "hata": "açık onay gerekli (panelde ürünlerin oluştuğunu kendiniz gördünüz mü?)"}
    if pz not in YUKLEYICILI:
        return {"status": "err", "hata": "bilinmeyen pazaryeri"}
    try:
        yuk = json.loads((orkestra.is_yolu(is_id) / "yukleme.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        yuk = {}
    if (yuk.get(pz) or {}).get("durum") not in ("ok", "bekliyor"):
        return {"status": "err", "hata": "bu işte %s için kabul edilmiş bir yükleme yok" % pz}
    return {"status": "ok", "dogrulama": _yukle.dogrulandi_isaretle(pz, is_id, not_=not_)}


def sorgu_baslat(is_id: str, pz: str) -> dict:
    orkestra.is_yolu(is_id)
    if pz not in YUKLEYICILI:
        return {"status": "err", "hata": "bilinmeyen pazaryeri"}
    if orkestra.ozet_oku(is_id) is None:
        return {"status": "err", "hata": "iş bulunamadı"}
    with _KILIT:
        c = _ISLER.get(is_id) or {}
        if c.get("sorgu") == "calisiyor":
            return {"status": "err", "hata": "sorgu zaten sürüyor"}
        _ISLER.setdefault(is_id, {})["sorgu"] = "calisiyor"

    def _is():
        try:
            _yukle.sonuc_sorgula(is_id, pz)
        finally:
            _is_kaydet(is_id, sorgu="bitti")
    threading.Thread(target=_is, daemon=True).start()
    return {"status": "ok", "is_id": is_id}


def _temiz_ozet(oz):

    if not isinstance(oz, dict):
        return oz
    oz = json.loads(json.dumps(oz, default=str))
    for pr in (oz.get("pazaryerleri") or {}).values():
        if isinstance(pr, dict):
            d = pr.pop("dosya", None)
            pr["dosya_adi"] = Path(d).name if d else None
            pr["dosya_var"] = bool(d)
            pr.pop("dosya_sha256", None)
            pr.pop("kolon_etiketleri", None)
    return oz


def durum(is_id: str) -> dict:
    orkestra.is_yolu(is_id)
    with _KILIT:
        calisma = dict(_ISLER.get(is_id) or {})
    oz = orkestra.ozet_oku(is_id)
    if oz is None and not calisma:
        return {"status": "err", "hata": "iş bulunamadı"}
    try:
        yuk = json.loads((orkestra.is_yolu(is_id) / "yukleme.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        yuk = {}
    return {"status": "ok", "is_id": is_id, "calisma": calisma, "ozet": _temiz_ozet(oz), "yukleme": yuk,
            "dogrulanan": sorted(_yukle.dogrulama_durumu()),

            "belirsiz_yukleme": [] if calisma.get("yukleme") == "calisiyor" else _yukle.yarim_kalan(is_id)}


def dosya_yolu(is_id: str, pz: str):

    oz = orkestra.ozet_oku(is_id)
    pr = ((oz or {}).get("pazaryerleri") or {}).get(pz) or {}
    if not pr.get("dosya"):
        return None
    yol = Path(pr["dosya"])
    try:
        yol.resolve().relative_to(orkestra.IS_KOK.resolve())
    except ValueError:
        return None
    return yol if yol.is_file() else None


def liste_ara(is_id: str, pz: str, kolon, q: str, *, limit: int = 40) -> dict:

    from . import sablon
    orkestra.is_yolu(is_id)
    try:
        isd = json.loads((orkestra.is_yolu(is_id) / "is.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"status": "err", "hata": "iş bulunamadı"}
    hedef = (isd.get("hedefler") or {}).get(pz)
    if not hedef:
        return {"status": "err", "hata": "bu işte %s hedefi yok" % pz}
    h_hata = _hedefler_dogrula({pz: hedef})
    if h_hata:
        return {"status": "err", "hata": h_hata}
    q = fold(q or "")
    if len(q) < 2:
        return {"status": "ok", "sonuc": [], "not": "en az 2 karakter"}
    try:
        kw = {k: hedef[k] for k in ("kategori", "urun_tipi") if hedef.get(k)}
        sema = sablon.sablon_oku(pz, hedef["sablon"], **kw)
        tum = sablon.liste_getir(sema, int(kolon), ayrintili=True)
    except Exception as e:
        return {"status": "err", "hata": "liste okunamadı: %s" % type(e).__name__}
    out = []
    for o in tum:
        d, e = (o.get("deger"), o.get("etiket")) if isinstance(o, dict) else (o, None)
        if q in fold(d) or (e and q in fold(e)):
            out.append({"deger": d, "etiket": e})
            if len(out) >= limit:
                break
    return {"status": "ok", "sonuc": out, "toplam": len(tum)}
