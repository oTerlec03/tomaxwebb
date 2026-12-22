from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from . import orkestra
from .dosya import atomik_yaz

ROOT = Path(__file__).resolve().parent.parent.parent
DEFTER = ROOT / "data" / "urun_yukleme_defteri.jsonl"
DOGRULAMA = ROOT / "data" / "urun_yukleme" / "dogrulama.json"
PILOT_AZAMI = 3
_KILIT = threading.Lock()
_PZ_KILIT = {}
_CALISAN = {"n": 0}


YUKLEYICI = {
    "trendyol":    ("trendyol_urun_yukle.py",    ["--uygula", "--barkodlar-kontrol"], 600),
    "hepsiburada": ("hepsiburada_urun_yukle.py", ["--uygula"], 720),
    "n11":         ("n11_urun_yukle.py",         ["--uygula", "--onayla"], 720),
    "pazarama":    ("pazarama_urun_yukle.py",    ["--uygula"], 1200),
    "idefix":      ("idefix_urun_yukle.py",      ["--uygula"], 720),
    "koctas":      ("koctas_urun_yukle.py",      ["--uygula"], 720),
    "ptt":         ("ptt_urun_yukle.py",         ["--uygula"], 900),
}

SONUC_KIMLIK = {"trendyol": "--id", "hepsiburada": "--id", "n11": "--id", "pazarama": "--id", "idefix": "--id",
                "koctas": "--id", "ptt": "--id"}
ENGELLEYEN = ("basladi", "belirsiz", "bekliyor", "ok")
GONDERILMEDI = (False, "reddedildi")


def sha256(yol: Path) -> str:
    return orkestra.sha256_dosya(yol)


_RE_BEARER = re.compile(r"(?i)\b(?:bearer|basic)\s+[A-Za-z0-9._~+/=-]{6,}")
_RE_ANAHTAR = re.compile(r"(?i)\b(?:token|secret|password|passwd|pwd|cookie|set-cookie|authorization|api[_-]?key|apikey|"
                         r"x-[a-z-]*key|access[_-]?token|session[_-]?id)\s*[=:]\s*\S+")
_RE_UZUN = re.compile(r"[A-Fa-f0-9]{32,}|[A-Za-z0-9+/_-]{40,}={0,2}")


_RE_GIZLI_ANAHTAR_ADI = re.compile(r"(?i)token|secret|passw|pwd|cookie|authoriz|api[_-]?key|apikey|credential|bearer|session")


def maskele(metin, sinir: int = 300, son: bool = False) -> str:

    t = str(metin or "")
    for r in (_RE_BEARER, _RE_ANAHTAR, _RE_UZUN):
        t = r.sub("[gizli]", t)
    t = t.replace(str(ROOT), ".").replace(str(ROOT).replace("\\", "/"), ".")
    t = re.sub(r"[A-Za-z]:[\\/][^\s'\"]+", "[yol]", t)
    if len(t) <= sinir:
        return t
    return t[-sinir:] if son else t[:sinir]


def maskele_agac(v, derinlik: int = 0):

    if isinstance(v, str):
        return maskele(v, 2000)
    if isinstance(v, dict) and derinlik < 6:
        return {str(k)[:80]: ("[gizli]" if _RE_GIZLI_ANAHTAR_ADI.search(str(k)) and not isinstance(x, (dict, list)) else maskele_agac(x, derinlik + 1))
                for k, x in list(v.items())[:200]}
    if isinstance(v, (list, tuple)) and derinlik < 6:
        return [maskele_agac(x, derinlik + 1) for x in list(v)[:200]]
    if v is None or isinstance(v, (int, float, bool)):
        return v
    return maskele(str(v), 200)


def yarim_kalan(is_id: str) -> list:

    out = []
    try:
        kayitlar = _defter_son()
    except DefterHatasi:
        return []
    for k in kayitlar:
        if k.get("is_id") == is_id and k.get("durum") == "basladi" and k.get("pz") in YUKLEYICI:
            with _KILIT:
                kilit = _PZ_KILIT.get(k["pz"])
            if kilit is not None and kilit.locked():
                continue
            if k["pz"] not in out:
                out.append(k["pz"])
    return out


def dogrulama_durumu() -> dict:
    try:
        d = json.loads(DOGRULAMA.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def dogrulandi_isaretle(pz: str, is_id: str, *, not_: str = "") -> dict:

    if pz not in YUKLEYICI:
        raise ValueError("bu pazaryerinin yükleyicisi yok")
    with _KILIT:
        d = dogrulama_durumu()
        d[pz] = {"ilk_basarili": time.strftime("%Y-%m-%d %H:%M:%S"), "is_id": is_id, "yontem": "kullanici_onayi",
                 "not": maskele(not_, 200)}
        atomik_yaz(DOGRULAMA, json.dumps(d, ensure_ascii=False, indent=1))
        return d[pz]


class DefterHatasi(Exception):
    pass


def _defter_oku() -> list:
    son_hata = None
    for deneme in range(4):
        out = []
        try:
            with open(DEFTER, encoding="utf-8") as f:
                for s in f:
                    if s.strip():
                        try:
                            k = json.loads(s)
                        except ValueError:
                            continue
                        if isinstance(k, dict):
                            out.append(k)
            return out
        except FileNotFoundError:
            return []
        except OSError as e:
            son_hata = e
            time.sleep(0.05 * (deneme + 1))
    raise DefterHatasi("yükleme defteri okunamadı (%s)" % type(son_hata).__name__)


def _defter_son() -> list:

    son = {}
    for k in _defter_oku():
        son[k.get("kayit_id") or "%s|%s|%s" % (k.get("zaman"), k.get("pz"), k.get("sha256"))] = k
    return list(son.values())


def _defter_yaz(kayit: dict) -> None:
    with _KILIT:
        DEFTER.parent.mkdir(parents=True, exist_ok=True)
        onek = ""
        try:
            if DEFTER.stat().st_size > 0:
                with open(DEFTER, "rb") as f:
                    f.seek(-1, 2)
                    if f.read(1) != b"\n":
                        onek = "\n"
        except OSError:
            pass
        with open(DEFTER, "a", encoding="utf-8") as f:
            f.write(onek + json.dumps(kayit, ensure_ascii=False) + "\n")


def _betik_calistir(betik: str, args: list, zaman_asimi: int):
    cmd = [sys.executable, "-X", "utf8", str(ROOT / "scripts" / betik)] + args
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=zaman_asimi, cwd=str(ROOT))
    return p.returncode, p.stdout, p.stderr


def _json_cikar(metin: str):

    metin = (metin or "").strip()
    if not metin:
        return None
    try:
        v = json.loads(metin)
        return v if isinstance(v, dict) else None
    except ValueError:
        pass
    i = metin.rfind("\n{")
    for bas in ([i + 1] if i >= 0 else []) + [metin.find("{")]:
        if bas >= 0:
            try:
                v = json.loads(metin[bas:])
                return v if isinstance(v, dict) else None
            except ValueError:
                continue
    return None


def calisiyor_say(delta: int) -> None:

    with _KILIT:
        _CALISAN["n"] = max(0, _CALISAN["n"] + delta)


def calisiyor() -> bool:

    with _KILIT:
        return _CALISAN["n"] > 0


def _pz_kilidi(pz: str) -> threading.Lock:
    with _KILIT:
        return _PZ_KILIT.setdefault(pz, threading.Lock())


def _barkodlar(ozet: dict) -> list:
    return sorted({str(u.get("barkod")) for u in (ozet.get("urunler") or []) if u.get("barkod")})


def _kodlar(ozet: dict) -> list:
    return sorted({str(u.get("kod")) for u in (ozet.get("urunler") or []) if u.get("kod")})


def on_kontrol(ozet: dict, pz: str, *, tekrar: bool = False, belirsizi_gec: bool = False) -> tuple:

    if pz not in YUKLEYICI:
        return False, "bu pazaryeri için yükleyici yok (%s) — dosyayı indirip elle yükleyin" % pz
    pr = (ozet.get("pazaryerleri") or {}).get(pz)
    if not pr:
        return False, "iş bu pazaryerini içermiyor"
    if pr.get("hata"):
        return False, "dosya üretilemedi: %s" % pr["hata"]
    if ozet.get("eksik_girdi"):
        return False, "eksik/geçersiz ürün bilgisi var: %s" % ", ".join(sorted(ozet["eksik_girdi"])[:5])
    if (pr.get("sayim", {}).get("sor", 0) or pr.get("sayim", {}).get("oneri", 0)):
        return False, "yanıtlanmamış zorunlu alan / onaylanmamış öneri var"
    d = pr.get("dogrulama") or {}
    if d.get("hata_sayisi"):
        return False, "doğrulama hataları var (%d)" % d["hata_sayisi"]
    if pr.get("durum") not in (None, "hazir"):
        return False, "bu pazaryerinin durumu 'hazir' değil (%s)" % pr.get("durum")
    yol = Path(pr.get("dosya") or "")
    if not yol.is_file():
        return False, "dosya bulunamadı"
    h = sha256(yol)
    if pr.get("dosya_sha256") and pr["dosya_sha256"] != h:
        return False, "dosya hazırlıktan sonra DEĞİŞMİŞ — işi yeniden hazırlayın"
    barkodlar, kodlar = set(_barkodlar(ozet)), set(_kodlar(ozet))
    try:
        kayitlar = _defter_son()
    except DefterHatasi as e:
        return False, "%s — çift gönderim denetlenemediği için yükleme DURDURULDU; birkaç saniye sonra tekrar deneyin" % e
    for k in kayitlar:
        if k.get("pz") != pz:
            continue
        durum = k.get("durum")
        engelli = durum in ENGELLEYEN or (durum == "hata" and k.get("gonderildi") not in GONDERILMEDI)
        if not engelli:
            continue
        ayni_dosya = k.get("sha256") == h
        ortak = barkodlar & set(k.get("barkodlar") or [])
        ortak_kod = kodlar & set(k.get("kodlar") or [])
        if not (ayni_dosya or ortak or ortak_kod):
            continue
        belirsiz = durum in ("basladi", "belirsiz") or (durum == "hata" and k.get("gonderildi") not in GONDERILMEDI)
        if belirsiz and not belirsizi_gec:
            return False, ("aynı içerik daha önce gönderildi ama SONUCU BİLİNMİYOR (%s, iş %s, %s) — YENİDEN GÖNDERMEYİN; "
                           "önce pazaryeri panelinden/--sonuc ile kontrol edin. Gönderilmediğinden eminseniz ayrıca onaylayın."
                           % (k.get("zaman"), k.get("is_id"), durum))
        if not belirsiz and not tekrar:
            return False, ("%s zaten gönderildi (%s, iş %s)%s — bilinçli tekrar için onay gerekir"
                           % ("bu dosya" if ayni_dosya else ("bu barkodlar (%s…)" % ", ".join(sorted(ortak)[:2])) if ortak
                              else ("bu stok kodları (%s…)" % ", ".join(sorted(ortak_kod)[:2])),
                              k.get("zaman"), k.get("is_id"), ""))
    if pz not in dogrulama_durumu() and int(pr.get("satir") or 0) > PILOT_AZAMI:
        return False, ("bu pazaryerine canlı yükleme HENÜZ hiç doğrulanmadı: ilk seferde en çok %d ürün (pilot). "
                       "Şu an %d ürün var." % (PILOT_AZAMI, int(pr.get("satir") or 0)))
    return True, None


def kapi_ozeti(is_id: str, pazaryerleri: list, *, kok: Path | None = None, tekrar: bool = False,
               belirsizi_gec: bool = False, mesgul=None) -> dict:

    if mesgul and mesgul():
        return {"status": "err", "hata": "fiyat/stok güncellemesi sürüyor — bitince yükleyin (aynı panel sekmeleri)"}
    ozet = orkestra.ozet_oku(is_id, kok=kok)
    if not ozet:
        return {"status": "err", "hata": "iş bulunamadı"}
    if ozet.get("durum") == "hazirlaniyor":
        return {"status": "err", "hata": "iş hâlâ hazırlanıyor"}
    sirali = list(dict.fromkeys(pazaryerleri))
    uygun, engel = [], {}
    for pz in sirali:
        ok, neden = on_kontrol(ozet, pz, tekrar=tekrar, belirsizi_gec=belirsizi_gec)
        if ok:
            uygun.append(pz)
        else:
            engel[pz] = neden
    if not uygun:
        return {"status": "err", "hata": "hiçbir pazaryerine yüklenemez: " + "; ".join("%s: %s" % kv for kv in engel.items()),
                "engellenen": engel}
    return {"status": "ok", "uygun": uygun, "engellenen": engel}


def yukle(is_id: str, pazaryerleri: list, onay: bool, *, kok: Path | None = None, calistir=None, mesgul=None,
          tekrar: bool = False, belirsizi_gec: bool = False, ilerleme=None) -> dict:

    if onay is not True:
        return {"status": "err", "hata": "açık onay gerekli"}
    kapi = kapi_ozeti(is_id, pazaryerleri, kok=kok, tekrar=tekrar, belirsizi_gec=belirsizi_gec, mesgul=mesgul)
    if kapi["status"] != "ok":
        return kapi
    ozet = orkestra.ozet_oku(is_id, kok=kok)
    calistir = calistir or _betik_calistir
    sonuc, kilit = {}, threading.Lock()
    for pz, neden in kapi["engellenen"].items():
        sonuc[pz] = {"durum": "engellendi", "mesaj": neden}

    def _tek(pz):
        pk = _pz_kilidi(pz)
        if not pk.acquire(blocking=False):
            with kilit:
                sonuc[pz] = {"durum": "engellendi", "mesaj": "bu pazaryerine başka bir yükleme sürüyor"}
            return
        with _KILIT:
            _CALISAN["n"] += 1
        try:

            ozet_taze = orkestra.ozet_oku(is_id, kok=kok) or ozet
            ok, neden = on_kontrol(ozet_taze, pz, tekrar=tekrar, belirsizi_gec=belirsizi_gec)
            if not ok:
                with kilit:
                    sonuc[pz] = {"durum": "engellendi", "mesaj": neden}
                return
            pr = ozet_taze["pazaryerleri"][pz]
            yol = Path(pr["dosya"])
            betik, ek, zaman = YUKLEYICI[pz]
            kayit = {"kayit_id": uuid.uuid4().hex, "zaman": time.strftime("%Y-%m-%d %H:%M:%S"), "is_id": is_id, "pz": pz, "dosya": yol.name,
                     "sha256": sha256(yol), "satir": pr.get("satir"), "barkodlar": _barkodlar(ozet_taze),
                     "kodlar": sorted({str(u.get("kod")) for u in (ozet_taze.get("urunler") or []) if u.get("kod")}),
                     "durum": "basladi"}
            try:
                _defter_yaz(kayit)
            except Exception as e:
                with kilit:
                    sonuc[pz] = {"durum": "engellendi", "mesaj": "yükleme defterine yazılamadı (%s) — çift gönderim denetlenemediği için yükleme DURDURULDU" % type(e).__name__}
                return
            if ilerleme:
                ilerleme("%s yükleniyor" % pz)
            gonderildi = None
            try:
                rc, out, err = calistir(betik, [str(yol)] + ek, zaman)
                j = _json_cikar(out)
                if j is None:
                    r = {"durum": "belirsiz", "cikis_kodu": rc,
                         "mesaj": "betik geçerli sonuç vermedi (çıkış %s) — YENİDEN GÖNDERMEYİN, panelden kontrol edin. %s"
                                  % (rc, maskele(err, 300, son=True))}
                else:
                    durum = j.get("durum") if j.get("durum") in ("kuru", "ok", "hata", "bekliyor", "belirsiz") else "belirsiz"
                    gonderildi = j.get("gonderildi")
                    r = {"durum": durum, "mesaj": maskele(j.get("mesaj") or ""), "yukleme_id": (maskele(j.get("yukleme_id"), 80) or None) if isinstance(j.get("yukleme_id"), str) else j.get("yukleme_id"),
                         "sonuc": maskele_agac(j.get("sonuc")), "hata": maskele(j.get("hata") or "") or None, "cikis_kodu": rc}
                    if durum == "hata" and rc not in (0,) and gonderildi not in GONDERILMEDI:
                        r["mesaj"] = ((r["mesaj"] + " ") if r["mesaj"] else "") + "(gönderim durumu belirsiz: yeniden denemeden önce panele bakın)"
            except subprocess.TimeoutExpired:
                r = {"durum": "belirsiz", "mesaj": "betik zaman aşımına uğradı — YENİDEN GÖNDERMEYİN; önce panelden/--sonuc ile kontrol edin"}
            except Exception as e:
                r = {"durum": "belirsiz", "mesaj": "çalıştırma hatası (%s): yeniden göndermeden önce panelden kontrol edin" % type(e).__name__}
            try:
                _defter_yaz(dict(kayit, durum=r["durum"], yukleme_id=r.get("yukleme_id"), mesaj=str(r.get("mesaj"))[:300],
                                 gonderildi=gonderildi))
            except Exception as e:
                r["defter_uyari"] = "sonuç defterine yazılamadı (%s); 'basladi' izi çift göndermeyi engellemeye devam eder" % type(e).__name__
            r["canli_dogrulama"] = "bekliyor" if (r["durum"] == "ok" and pz not in dogrulama_durumu()) else None
            with kilit:
                sonuc[pz] = r
        finally:
            with _KILIT:
                _CALISAN["n"] -= 1
            pk.release()

    th = [threading.Thread(target=_tek, args=(pz,), daemon=True) for pz in kapi["uygun"]]
    for t in th:
        t.start()
    for t in th:
        t.join()
    def birlestir(onceki):
        zaman = time.strftime("%Y-%m-%d %H:%M:%S")
        for pz, v in sonuc.items():
            eski = onceki.get(pz) or {}
            if v.get("durum") in ("engellendi", "hata", "belirsiz") and eski.get("durum") in ("ok", "bekliyor"):

                onceki[pz] = dict(eski, son_engel=v.get("mesaj"), son_engel_zaman=zaman, son_deneme=dict(v, zaman=zaman))
            else:
                onceki[pz] = dict(v, zaman=zaman, **({"son_sorgu": eski["son_sorgu"]} if eski.get("son_sorgu") and v.get("durum") != "ok" else {}))
        return onceki
    yukleme_json_guncelle(orkestra.is_yolu(is_id, kok), birlestir)
    return {"status": "ok", "sonuc": sonuc}


_YUK_KILIT = threading.Lock()


def yukleme_json_guncelle(dizin, degistir) -> dict:

    with _YUK_KILIT:
        try:
            onceki = json.loads((dizin / "yukleme.json").read_text(encoding="utf-8"))
            if not isinstance(onceki, dict):
                onceki = {}
        except (OSError, ValueError):
            onceki = {}
        yeni = degistir(onceki)
        orkestra._atomik_yaz(dizin / "yukleme.json", yeni)
        return yeni


def sonuc_sorgula(is_id: str, pz: str, *, kok: Path | None = None, calistir=None) -> dict:

    if pz not in YUKLEYICI:
        raise ValueError("bu pazaryerinin yükleyicisi yok")
    dizin = orkestra.is_yolu(is_id, kok)
    try:
        yuk = json.loads((dizin / "yukleme.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        yuk = {}
    yid = (yuk.get(pz) or {}).get("yukleme_id")
    args = ["--sonuc"] + ([SONUC_KIMLIK[pz], str(yid)] if yid else [])
    calistir = calistir or _betik_calistir
    try:
        rc, out, err = calistir(YUKLEYICI[pz][0], args, 180)
        j = _json_cikar(out)
        r = ({"durum": j.get("durum") if j.get("durum") in ("kuru", "ok", "hata", "bekliyor", "belirsiz") else "belirsiz",
              "mesaj": maskele(j.get("mesaj") or ""), "sonuc": maskele_agac(j.get("sonuc"))}
             if j is not None else {"durum": "belirsiz", "mesaj": "sorgu geçerli sonuç vermedi: %s" % maskele(err, 300, son=True)})
    except subprocess.TimeoutExpired:
        r = {"durum": "belirsiz", "mesaj": "sorgu zaman aşımı"}
    r["zaman"] = time.strftime("%Y-%m-%d %H:%M:%S")
    r["yukleme_id"] = yid

    def yaz(yuk):
        yuk.setdefault(pz, {})["son_sorgu"] = r
        return yuk
    yukleme_json_guncelle(dizin, yaz)
    return r
