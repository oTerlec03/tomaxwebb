#!/usr/bin/env python3


from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import re
import sys
import time
import uuid
import warnings
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

API = "https://isortagimapi.pazarama.com/product"
PANEL_ALAN = "isortagim.pazarama.com"
X_PLATFORM = "1"
TIP_URUN_OLUSTUR = 0
TAG_URUN_OLUSTUR = "0"
MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
AZAMI_BAYT = 200 * 1024 * 1024
VERI_SAYFASI = "Ürünlerinizi Burada Listeleyin"
BASLIK_TARAMA_SATIR = 10
KATALOG_PARCA = 100
VARSAYILAN_AZAMI_SN = 900

VARSAYILAN_ARALIK_SN = 3
ARDISIK_YOKLAMA_HATA = 3
CIKTI_KATALOG_LISTE = 100
ROOT = Path(__file__).resolve().parent.parent
IZ_YOL = ROOT / "data" / "pazarama_urun_yukle_izi.jsonl"
GUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


ZORUNLU_KOLON = {"barkod": "barkod", "ad": "urunadi", "kategori": "kategori"}
OPSIYONEL_KOLON = {"para": "parabirimi"}
STATE_ADI = {0: "kuyrukta", 1: "işleniyor", 2: "tamamlandı", 3: "başarısız",
             4: "belirsiz (4: UPLOAD_SELLER_FILE)", 5: "belirsiz (5: TO_BE_CONTINUE)"}
STATE_AD_SAYI = {"WILL_PROCESSED": 0, "PROCESSING": 1, "PROCESSED": 2, "FAILED": 3,
                 "UPLOAD_SELLER_FILE": 4, "TO_BE_CONTINUE": 5}
GIZLI_SORGU = {"sig", "signature", "token", "access_token", "x-amz-signature", "x-amz-security-token",
               "x-goog-signature", "sas"}

_uyku = time.sleep
_saat = time.monotonic


_GONDERIM: dict = {"d": False}
_IZLE = object()

JS = r"""async ([islem, a]) => {
  let adim = islem;
  let tok = '';
  for (const k of Object.keys(localStorage)) {
    if (!k.startsWith('oidc.user:')) continue;
    try { tok = JSON.parse(localStorage.getItem(k)).access_token || tok; } catch (e) { /* bozuk kayıt: sonrakine bak */ }
  }
  if (!tok) return {adim: 'yetki', hata: 'oturum jetonu yok (oidc.user) — Pazarama paneline giriş yapılmamış'};
  const H = {Authorization: 'Bearer ' + tok, Accept: 'application/json', 'X-Platform': a.xPlatform};
  const HJ = {...H, 'Content-Type': 'application/json'};
  const j = async (r) => { const t = await r.text(); try { return JSON.parse(t); } catch (e) { return {ham: t.slice(0, 400)}; } };
  const bekle = (ms) => new Promise(r => setTimeout(r, ms));
  try {
    if (islem === 'gecmis') {
      const r = await fetch(`${a.api}/sheet/state?pageSize=${a.adet}&pageIndex=1&productFileTag=${a.tag}`, {headers: H});
      return {durum: r.status, govde: await j(r)};
    }
    if (islem === 'bilgi') {
      const r = await fetch(`${a.api}/sheet/information?productFileId=${encodeURIComponent(a.id)}`, {headers: H});
      return {durum: r.status, govde: await j(r)};
    }
    if (islem === 'katalog') {
      const parcalar = [];
      for (let i = 0; i < a.kodlar.length; i += a.parca) {
        const r = await fetch(`${a.api}/checkCatalogProduct`, {method: 'POST', headers: HJ,
          body: JSON.stringify({codeList: a.kodlar.slice(i, i + a.parca)})});
        parcalar.push({durum: r.status, govde: await j(r)});
        if (!r.ok) break;
        await bekle(150);
      }
      return {parcalar};
    }
    if (islem === 'sablon') {
      const r = await fetch(`${a.api}/bulkProductDownload`, {method: 'POST', headers: HJ,
        body: JSON.stringify({categoryId: a.kategori})});
      const tur = r.headers.get('content-type') || '';
      const blob = await r.blob();
      const b64 = await new Promise((res, rej) => {
        const fr = new FileReader();
        fr.onload = () => res(String(fr.result).split(',')[1] || '');
        fr.onerror = () => rej(fr.error);
        fr.readAsDataURL(blob);
      });
      return {durum: r.status, tur, boyut: blob.size, b64};
    }
    if (islem === 'yukle') {
      adim = 'init';
      const ri = await fetch(`${a.api}/sheet/init`, {method: 'POST', headers: HJ, body: JSON.stringify({fileId: a.fileId})});
      const init = await j(ri);
      const url = init && init.data && init.data.uploadFileUrl;
      if (!url) return {adim, durum: ri.status, govde: {success: init.success, userMessage: init.userMessage, ham: init.ham}};
      adim = 'put';
      const bayt = Uint8Array.from(atob(a.b64), c => c.charCodeAt(0));
      const put = await fetch(url, {method: 'PUT', headers: {'x-ms-blob-type': 'BlockBlob', 'Content-Type': a.mime}, body: bayt});
      if (!put.ok) return {adim, durum: put.status};
      adim = 'process';
      const rp = await fetch(`${a.api}/sheet/process`, {method: 'POST', headers: HJ,
        body: JSON.stringify({fileId: a.fileId, fileName: a.ad, type: a.tip})});
      return {adim, durum: rp.status, govde: await j(rp)};
    }
    return {adim, hata: 'bilinmeyen işlem: ' + islem};
  } catch (e) {
    return {adim, hata: String(e).slice(0, 200)};
  }
}"""


def calistir(islem: str, arg: dict) -> dict:

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {"adim": "baglanti", "hata": "playwright kurulu değil (pip install playwright)"}
    with sync_playwright() as p:
        try:
            br = p.chromium.connect_over_cdp("http://127.0.0.1:9222", timeout=15000)
        except Exception as e:
            return {"adim": "baglanti", "hata": f"Chrome CDP 9222'ye bağlanılamadı ({type(e).__name__}) — "
                                                 "sunucudaki panel Chrome'u açık mı?"}
        try:
            sayfa = next((pg for c in br.contexts for pg in c.pages
                          if PANEL_ALAN in (pg.url or "") and "giris" not in (pg.url or "")), None)
            if sayfa is None:
                return {"adim": "sekme", "hata": f"açık Pazarama panel sekmesi yok ({PANEL_ALAN})"}
            return sayfa.evaluate(JS, [islem, arg])
        finally:
            br.close()


def _cagir(islem: str, arg: dict | None = None) -> dict:

    govde = {"api": API, "xPlatform": X_PLATFORM, "tag": TAG_URUN_OLUSTUR, "adet": 10}
    govde.update(arg or {})
    try:
        y = calistir(islem, govde)
    except Exception as e:
        return {"adim": "istisna", "hata": f"{type(e).__name__}: {str(e)[:200]}", "istisna": True}
    if not isinstance(y, dict):
        return {"adim": islem, "hata": "panelden beklenmeyen yanıt tipi", "istisna": True}
    return y


def gizle_url(u: str) -> str:

    try:
        p = urlsplit(u)
    except ValueError:
        return "<url>"
    if not p.query:
        return u
    q = [(k, "***" if k.lower() in GIZLI_SORGU else v) for k, v in parse_qsl(p.query, keep_blank_values=True)]
    return urlunsplit((p.scheme, p.netloc, p.path, urlencode(q, safe="*"), p.fragment))


def maskele(v, derinlik: int = 0):

    if isinstance(v, str):
        return gizle_url(v) if v.startswith(("http://", "https://")) else v[:300]
    if isinstance(v, (int, float, bool)) or v is None:
        return v
    if derinlik >= 4:
        return "<…>"
    if isinstance(v, list):
        return [maskele(x, derinlik + 1) for x in v[:20]]
    if isinstance(v, dict):
        return {str(k): maskele(x, derinlik + 1) for k, x in list(v.items())[:60]}
    return str(v)[:100]


_TR = str.maketrans("çÇğĞıİöÖşŞüÜ", "ccggiioossuu")


def _katla(v) -> str:
    if v is None:
        return ""
    s = str(v).translate(_TR).lower()
    return re.sub(r"[^a-z0-9]", "", s)


def _bos(v) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def barkod_norm(v) -> str:

    if v is None or isinstance(v, bool):
        return ""
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return str(int(v)) if math.isfinite(v) and v == int(v) else repr(v)
    s = str(v).strip()
    if s.startswith("'"):
        s = s[1:].strip()
    if re.fullmatch(r"\d+\.0+", s):
        s = s.split(".")[0]
    return s


def _state_int(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, str):
        s = v.strip()
        if s.isdigit():
            return int(s)
        return STATE_AD_SAYI.get(s.upper())
    return None


def _kimlik(v) -> str | None:

    if isinstance(v, dict):
        v = next((v[k] for k in ("productFileId", "id", "fileId") if v.get(k)), None)
    if isinstance(v, bool) or not isinstance(v, (str, int)):
        return None
    t = str(v).strip()
    return t or None


def _cikti(durum: str, mesaj: str, *, yukleme_id=None, sonuc=None, hata=None, gonderildi=_IZLE) -> dict:
    c: dict = {"durum": durum, "mesaj": mesaj,
               "gonderildi": _GONDERIM["d"] if gonderildi is _IZLE else gonderildi}
    if yukleme_id is not None:
        c["yukleme_id"] = yukleme_id
    c["sonuc"] = sonuc if sonuc is not None else {}
    if hata is not None:
        c["hata"] = hata
    return c


_SIR_DESENLERI = (
    (re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*"), "<jwt>"),
    (re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 ***"),
    (re.compile(r"(?i)([?&;](?:sig|signature|token|access_token|refresh_token|sas|api_?key|x-amz-signature|"
                r"x-amz-security-token|x-goog-signature)=)[^&\s\"'\\]+"), r"\1***"),
    (re.compile(r"(?i)((?:authorization|x-api-key|api[_-]?key|csrf[_-]?token|access[_-]?token|refresh[_-]?token|set-cookie|"
                r"cookie|password|passwd|secret)\"?\s*[:=]\s*\"?)[^\"\s,;}\\]{4,}"), r"\1***"),
)


def _sir_temizle(metin: str) -> str:
    for desen, yerine in _SIR_DESENLERI:
        metin = desen.sub(yerine, metin)
    return metin


def _yaz(c: dict) -> None:
    print(_sir_temizle(json.dumps(c, ensure_ascii=False, indent=1)))


def _gorece(yol) -> str:

    p = Path(yol)
    try:
        return p.resolve().relative_to(ROOT).as_posix()
    except (ValueError, OSError):
        return p.name


def _renk_kirmizi(renk) -> bool:

    tip = getattr(renk, "type", None)
    if tip == "indexed":
        return getattr(renk, "indexed", None) in (2, 10)
    if tip == "rgb":
        rgb = getattr(renk, "rgb", None)
        if isinstance(rgb, str) and len(rgb) >= 6:
            try:
                r, g, b = int(rgb[-6:-4], 16), int(rgb[-4:-2], 16), int(rgb[-2:], 16)
            except ValueError:
                return False
            return r >= 180 and g <= 80 and b <= 80
    return False


def _zorunlu_kolonlar(ws, baslik_no: int, idx: dict, uyarilar: list) -> dict:

    z = {idx["barkod"]: "Barkod", idx["ad"]: "Ürün Adı", idx["kategori"]: "Kategori"}
    try:
        baslik = next(ws.iter_rows(min_row=baslik_no, max_row=baslik_no), ())
        for i, h in enumerate(baslik):
            if i in z or _bos(getattr(h, "value", None)):
                continue
            if _renk_kirmizi(getattr(getattr(h, "font", None), "color", None)):
                z[i] = str(h.value).strip()[:60]
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as e:
        uyarilar.append(f"başlık yazı renkleri okunamadı ({type(e).__name__}): yalnız Barkod/Ürün Adı/Kategori zorunlu sayıldı")
    return z


def _baslik_bul(ws):

    for no, satir in enumerate(ws.iter_rows(min_row=1, max_row=BASLIK_TARAMA_SATIR, values_only=True), start=1):
        idx: dict = {}
        for i, h in enumerate(satir or ()):
            n = _katla(h)
            if not n:
                continue
            for anahtar, onek in {**ZORUNLU_KOLON, **OPSIYONEL_KOLON}.items():
                if anahtar not in idx and n.startswith(onek):
                    idx[anahtar] = i
        if all(k in idx for k in ZORUNLU_KOLON):
            return no, idx
    return None, {}


def dosya_incele(yol: Path) -> dict:

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        return _dosya_incele(yol)


def _dosya_incele(yol: Path) -> dict:
    s = {"sayfa": None, "sayfalar": [], "baslik_satiri": None, "urun_satiri": 0, "barkodlar": [],
         "barkodsuz_dolu_satir": 0, "kategoriler": [], "kategorisiz_satir": 0, "yinelenen": [],
         "sayisal_barkod": 0, "hatalar": [], "uyarilar": [], "zorunlu_bos": {}}
    try:
        import openpyxl
    except ImportError:
        s["hatalar"].append("openpyxl kurulu değil — dosya doğrulanamadı")
        return s
    try:
        wb = openpyxl.load_workbook(str(yol), read_only=True, data_only=True)
    except Exception as e:
        s["hatalar"].append(f"Excel (.xlsx) olarak açılamadı ({type(e).__name__}): dosya bozuk ya da .xlsx değil")
        return s
    try:
        s["sayfalar"] = list(wb.sheetnames)
        tercih = [n for n in s["sayfalar"] if _katla(n) == _katla(VERI_SAYFASI)]
        adaylar = tercih + [n for n in s["sayfalar"] if n not in tercih]
        secilen, baslik_no, idx = None, None, {}
        for ad in adaylar:
            no, ix = _baslik_bul(wb[ad])
            if no is not None:
                secilen, baslik_no, idx = ad, no, ix
                break
        if secilen is None:
            s["hatalar"].append(
                "Pazarama ürün şablonu yapısı bulunamadı: 'Barkod', 'Ürün Adı' ve 'Kategori' başlıklarını taşıyan "
                f"bir sayfa yok (sayfalar: {', '.join(s['sayfalar'])[:200]}). Dosyayı --sablon-indir ile alınan "
                "kategori şablonundan üretin.")
            return s
        s["sayfa"], s["baslik_satiri"] = secilen, baslik_no
        if _katla(secilen) != _katla(VERI_SAYFASI):
            s["uyarilar"].append(f"beklenen sayfa adı '{VERI_SAYFASI}' yok; '{secilen}' sayfası kullanıldı")
        gorulen, yinelenen, kategoriler = set(), [], []
        atla = {idx["kategori"]} | ({idx["para"]} if "para" in idx else set())
        zorunlu = _zorunlu_kolonlar(wb[secilen], baslik_no, idx, s["uyarilar"])
        for no, satir in enumerate(wb[secilen].iter_rows(min_row=baslik_no + 1, values_only=True), start=baslik_no + 1):
            satir = satir or ()
            ham_b = satir[idx["barkod"]] if idx["barkod"] < len(satir) else None
            bark = barkod_norm(ham_b)
            if bark:
                s["urun_satiri"] += 1
                for ci, kad in zorunlu.items():
                    if ci != idx["barkod"] and _bos(satir[ci] if ci < len(satir) else None):
                        s["zorunlu_bos"].setdefault(kad, []).append(no)
                if isinstance(ham_b, (int, float)) and not isinstance(ham_b, bool):
                    s["sayisal_barkod"] += 1
                if bark in gorulen:
                    if bark not in yinelenen:
                        yinelenen.append(bark)
                else:
                    gorulen.add(bark)
                    s["barkodlar"].append(bark)
                kat = satir[idx["kategori"]] if idx["kategori"] < len(satir) else None
                if _bos(kat):
                    s["kategorisiz_satir"] += 1
                else:
                    k = str(kat).strip()
                    if k not in kategoriler:
                        kategoriler.append(k)
            elif any(not _bos(v) for i, v in enumerate(satir) if i not in atla):
                s["barkodsuz_dolu_satir"] += 1
        s["kategoriler"], s["yinelenen"] = kategoriler, yinelenen
    except Exception as e:
        s["hatalar"].append(f"Excel okunamadı ({type(e).__name__}): {str(e)[:150]}")
        return s
    finally:
        wb.close()
    if s["urun_satiri"] == 0:
        s["hatalar"].append("dosyada barkodlu ürün satırı yok (boş şablon) — yüklenecek ürün yok")
    if len(s["kategoriler"]) > 1:
        s["hatalar"].append(f"dosyada {len(s['kategoriler'])} farklı kategori var; Pazarama yardımı: bir dosya = tek "
                            "kategori (her satıra aynı Kategori ID). Kategori başına ayrı dosya hazırlayın.")
    if s["barkodsuz_dolu_satir"]:
        s["uyarilar"].append(f"{s['barkodsuz_dolu_satir']} satırda veri var ama Barkod boş (panel reddeder)")
    if s["yinelenen"]:
        s["uyarilar"].append(f"{len(s['yinelenen'])} barkod dosyada birden çok kez geçiyor (ör. {', '.join(s['yinelenen'][:5])})")
    if s["sayisal_barkod"]:
        s["uyarilar"].append(f"{s['sayisal_barkod']} barkod sayı hücresi olarak saklı (baştaki sıfır/biçim kaybı riski); metin olmalı")
    if s["zorunlu_bos"]:
        ayrinti = "; ".join(f"{k} (satır {', '.join(str(n) for n in v[:5])}{' …' if len(v) > 5 else ''}: {len(v)} satır)"
                            for k, v in list(s["zorunlu_bos"].items())[:8])
        s["hatalar"].append("zorunlu (şablonda kırmızı başlıklı) kolon boş: " + ayrinti +
                            " — Pazarama bu satırları reddeder; boş zorunlu hücreyi doldurun")
    for k in s["kategoriler"]:
        if not GUID_RE.match(k):
            s["uyarilar"].append(f"Kategori değeri GUID biçiminde değil: {k[:60]}")
    return s


def _dosya_ozeti(f: Path, boyut: int, sha: str, inc: dict) -> dict:
    kat = inc["kategoriler"]
    return {"ad": f.name, "boyut_bayt": boyut, "sha256": sha, "sayfa": inc["sayfa"],
            "baslik_satiri": inc["baslik_satiri"], "urun_satiri": inc["urun_satiri"],
            "barkod_sayisi": len(inc["barkodlar"]), "kategori": kat[0] if len(kat) == 1 else kat,
            "uyarilar": inc["uyarilar"]}


def iz_oku(sha: str) -> list:
    try:
        metin = IZ_YOL.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    out = []
    for satir in metin.splitlines():
        if not satir.strip():
            continue
        try:
            k = json.loads(satir)
        except json.JSONDecodeError:
            continue
        if isinstance(k, dict) and k.get("sha256") == sha:
            out.append(k)
    return out


def iz_yaz(kayit: dict) -> str | None:

    try:
        IZ_YOL.parent.mkdir(parents=True, exist_ok=True)
        with IZ_YOL.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(kayit, ensure_ascii=False) + "\n")
    except OSError as e:
        return f"gönderim izi yazılamadı ({type(e).__name__}); yukleme_id/file_id değerlerini not edin"
    return None


ENGELLEYEN_IZ = ("gonderiliyor", "basliyor", "gonderildi", "belirsiz")


def _onceki_gonderim(sha: str) -> dict | None:

    son: dict = {}
    for n, k in enumerate(iz_oku(sha)):
        son[k.get("file_id") or f"_kimliksiz{n}"] = k
    for k in reversed(list(son.values())):
        if k.get("durum") in ENGELLEYEN_IZ:
            return k
    return None


def katalog_kontrol(barkodlar: list) -> dict:

    y = _cagir("katalog", {"kodlar": barkodlar, "parca": KATALOG_PARCA})
    if "hata" in y:
        return {"kontrol": "hata", "neden": y["hata"], "katalogda_olan": []}
    parcalar = y.get("parcalar")
    beklenen = math.ceil(len(barkodlar) / KATALOG_PARCA)
    if not isinstance(parcalar, list) or len(parcalar) < beklenen:
        durum = parcalar[-1].get("durum") if isinstance(parcalar, list) and parcalar else None
        return {"kontrol": "hata", "neden": f"katalog sorgusu tamamlanamadı (HTTP {durum})", "katalogda_olan": []}
    bulunan: list = []
    for n, p in enumerate(parcalar[:beklenen]):
        kodlar = barkodlar[n * KATALOG_PARCA:(n + 1) * KATALOG_PARCA]
        govde = p.get("govde") if isinstance(p, dict) else None
        if not isinstance(p, dict) or p.get("durum") != 200 or not isinstance(govde, dict) or govde.get("success") is False:
            return {"kontrol": "hata", "neden": f"katalog sorgusu HTTP {p.get('durum') if isinstance(p, dict) else '?'}",
                    "katalogda_olan": bulunan, "ham": maskele(govde)}
        liste = govde.get("result")
        if liste is None:
            liste = govde.get("data")
        if isinstance(liste, dict):
            liste = liste.get("result")
        if isinstance(liste, list) and all(isinstance(x, dict) for x in liste) and liste and \
                all(x.get("code") for x in liste) and not {str(x["code"]) for x in liste} <= {str(k) for k in kodlar}:
            return {"kontrol": "yorumlanamadi", "neden": "checkCatalogProduct yanıtında sorulmayan barkod var",
                    "katalogda_olan": bulunan, "ham": maskele(govde)}
        if not isinstance(liste, list) or not all(isinstance(x, dict) for x in liste) or \
                (liste and not any("isCatalog" in x for x in liste)):
            return {"kontrol": "yorumlanamadi", "neden": "checkCatalogProduct yanıtı beklenen biçimde değil "
                    "(result[].isCatalog)", "katalogda_olan": bulunan, "ham": maskele(govde)}
        for i, x in enumerate(liste):
            if x.get("isCatalog") not in (True, "true", "True", 1):
                continue
            kod = next((str(x[a]) for a in ("code", "barcode", "barkod", "Code", "Barcode") if x.get(a)), None)
            if kod is None:
                kod = kodlar[i] if len(liste) == len(kodlar) else "(barkod yanıtta yok)"
            if kod not in bulunan:
                bulunan.append(kod)
    return {"kontrol": "tamam", "katalogda_olan": bulunan}


def _katalog_ozeti(k: dict, kontrol_edilen: int) -> dict:
    liste = k.get("katalogda_olan", [])
    o = {"kontrol": k["kontrol"], "kontrol_edilen": kontrol_edilen, "katalogda_olan_sayisi": len(liste),
         "katalogda_olan": liste[:CIKTI_KATALOG_LISTE]}
    if len(liste) > CIKTI_KATALOG_LISTE:
        o["katalogda_olan_kisaltildi"] = True
    for a in ("neden", "ham"):
        if k.get(a) is not None:
            o[a] = k[a]
    return o


def _gecmis_kayitlari(y: dict):

    g = y.get("govde")
    if not isinstance(g, dict):
        return None, None
    veri = g.get("data")
    if isinstance(veri, dict):
        veri = veri.get("items") or veri.get("data") or veri.get("list")
    if not isinstance(veri, list):
        return None, g.get("totalCount")
    return veri, g.get("totalCount")


def kayit_bul(kayitlar, pid) -> dict | None:
    h = str(pid).strip().lower()
    for k in kayitlar or []:
        if isinstance(k, dict) and any(k.get(a) is not None and str(k.get(a)).strip().lower() == h
                                       for a in ("id", "productFileId", "fileId")):
            return k
    return None


def _yetki_hatasi(y: dict) -> str | None:

    if "hata" in y:
        return y["hata"]
    d = y.get("durum")
    if d in (401, 403):
        return f"panel oturumu geçersiz/süresi dolmuş (HTTP {d}) — Pazarama paneline yeniden giriş yapın"
    if d != 200 or not isinstance(y.get("govde"), dict) or y["govde"].get("success") is False:
        return f"yetki doğrulanamadı (HTTP {d}): {json.dumps(maskele(y.get('govde')), ensure_ascii=False)[:200]}"
    return None


def yokla(yukleme_id: str, azami_sn: float, aralik_sn: float) -> dict:

    t0, sayac, ardisik = _saat(), 0, 0
    son: dict = {"state": None, "bilgi": None}
    bitis = "zaman_asimi"
    while True:
        y = _cagir("bilgi", {"id": yukleme_id})
        sayac += 1
        govde = y.get("govde")
        if "hata" in y or y.get("durum") != 200 or not isinstance(govde, dict):
            ardisik += 1
            son["yoklama_hatasi"] = y.get("hata") or f"HTTP {y.get('durum')}"
            if ardisik >= ARDISIK_YOKLAMA_HATA:
                bitis = "yoklama_hatasi"
                break
        else:
            ardisik = 0
            veri = govde.get("data")
            bilgi = veri if isinstance(veri, dict) else govde
            son = {"state": _state_int(bilgi.get("state")), "bilgi": maskele(bilgi)}
            if son["state"] in (2, 3):
                bitis = "bitti"
                break
        if _saat() - t0 >= azami_sn:
            bitis = "zaman_asimi"
            break
        _uyku(aralik_sn)
    return {"bitis": bitis, "state": son.get("state"), "bilgi": son.get("bilgi"), "yoklama_sayisi": sayac,
            "gecen_sn": round(_saat() - t0, 1), "yoklama_hatasi": son.get("yoklama_hatasi")}


def _gecmis_kaydi(yukleme_id: str, adet: int = 10) -> dict:

    y = _cagir("gecmis", {"adet": adet})
    h = _yetki_hatasi(y)
    if h:
        return {"kayit": None, "eslesti": False, "hata": h}
    kayitlar, _ = _gecmis_kayitlari(y)
    k = kayit_bul(kayitlar, yukleme_id)
    return {"kayit": maskele(k) if k else None, "eslesti": k is not None,
            **({} if k else {"hata": "geçmişte bu yükleme kimliği bulunamadı"})}


def _hata_excel(kayit) -> str | None:
    if isinstance(kayit, dict):
        v = kayit.get("errorSheetUrl")
        if isinstance(v, str) and v:
            return v
    return None


def mod_sonuc(a) -> tuple[dict, int]:
    if a.id:
        _GONDERIM["d"] = None
        y = _cagir("bilgi", {"id": a.id})
        if "hata" in y:
            return _cikti("hata", "yükleme bilgisi okunamadı", yukleme_id=a.id, hata=y["hata"]), 1
        if y.get("durum") != 200 or not isinstance(y.get("govde"), dict):
            return _cikti("hata", f"sheet/information HTTP {y.get('durum')}", yukleme_id=a.id,
                          sonuc={"ham": maskele(y.get("govde"))},
                          hata="oturum süresi dolmuş olabilir; panele girip tekrar deneyin"), 1
        _GONDERIM["d"] = True
        veri = y["govde"].get("data")
        bilgi = veri if isinstance(veri, dict) else y["govde"]
        state = _state_int(bilgi.get("state"))
        gk = _gecmis_kaydi(a.id, a.adet)
        he = _hata_excel(gk.get("kayit"))
        sonuc = {"state": state, "state_adi": STATE_ADI.get(state, "bilinmiyor"), "bitti": state in (2, 3),
                 "bilgi": maskele(bilgi), "gecmis_kaydi": gk.get("kayit"), "hata_excel": he,
                 "kismi_basarili": state == 2 and bool(he)}
        if state in (4, 5):
            sonuc["ham_durum"] = state
        return _cikti("ok", f"yükleme durumu: {STATE_ADI.get(state, 'bilinmiyor')}", yukleme_id=a.id, sonuc=sonuc), 0
    y = _cagir("gecmis", {"adet": a.adet})
    h = _yetki_hatasi(y)
    if h:
        return _cikti("hata", "yükleme geçmişi okunamadı", hata=h), 1
    kayitlar, toplam = _gecmis_kayitlari(y)
    if kayitlar is None:
        return _cikti("hata", "geçmiş yanıtı yorumlanamadı", sonuc={"ham": maskele(y.get("govde"))},
                      hata="sheet/state yanıtında kayıt listesi (data) yok"), 1
    return _cikti("ok", f"{len(kayitlar)} kayıt (etiket {TAG_URUN_OLUSTUR} = ürün oluşturma)",
                  sonuc={"toplam": toplam, "kayitlar": maskele(kayitlar)}), 0


def _sablon_ozeti(yol: Path, kategori: str) -> dict:

    o: dict = {}
    try:
        import openpyxl
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            wb = openpyxl.load_workbook(str(yol), read_only=True, data_only=True)
            try:
                o["sayfalar"] = list(wb.sheetnames)
                for ad in wb.sheetnames:
                    no, ix = _baslik_bul(wb[ad])
                    if no is None:
                        continue
                    satirlar = list(wb[ad].iter_rows(min_row=no + 1, max_row=no + 1, values_only=True))
                    d2 = satirlar[0][ix["kategori"]] if satirlar and ix["kategori"] < len(satirlar[0]) else None
                    o["veri_sayfasi"] = ad
                    o["sablon_kategori"] = d2
                    o["kategori_eslesti"] = (str(d2).strip().lower() == kategori.lower()) if d2 else None
                    break
            finally:
                wb.close()
    except Exception as e:
        o["dogrulama_uyari"] = f"inen dosya openpyxl ile açılamadı ({type(e).__name__})"
    return o


def mod_sablon(a) -> tuple[dict, int]:
    hedef = Path(a.cikti_dizin)
    y = _cagir("sablon", {"kategori": a.sablon_indir})
    if "hata" in y:
        return _cikti("hata", "şablon indirilemedi", hata=y["hata"]), 1
    try:
        ham = base64.b64decode(y.get("b64") or "", validate=False)
    except ValueError:
        ham = b""
    if y.get("durum") != 200 or not ham.startswith(b"PK"):
        govde = ham[:300].decode("utf-8", "replace") if ham else ""
        return _cikti("hata", "şablon indirilemedi (xlsx dönmedi)",
                      sonuc={"http": y.get("durum"), "tur": y.get("tur"), "yanit": govde},
                      hata="kategori GUID'i ya da oturum yetkisi geçersiz olabilir; kategoriyi panelden doğrulayın"), 1
    try:
        hedef.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        return _cikti("hata", "çıktı dizini oluşturulamadı", hata=f"{type(e).__name__}: {str(e)[:150]}"), 1
    yol = hedef / f"pazarama_sablon_{a.sablon_indir}_{datetime.now().strftime('%Y%m%d-%H%M%S')}.xlsx"
    try:
        yol.write_bytes(ham)
    except OSError as e:
        return _cikti("hata", "şablon dosyası yazılamadı", hata=f"{type(e).__name__}: {str(e)[:150]}"), 1
    sonuc = {"kaydedilen": str(yol), "boyut_bayt": len(ham), "http": y.get("durum"), "tur": y.get("tur")}
    sonuc.update(_sablon_ozeti(yol, a.sablon_indir))
    return _cikti("ok", "kategori şablonu indirildi (yalnız çıktı dizinine kaydedildi; panelde hiçbir şey oluşmadı)",
                  sonuc=sonuc), 0


def mod_dosya(a) -> tuple[dict, int]:
    f = Path(a.dosya)
    if not f.is_file():
        return _cikti("hata", "dosya bulunamadı", hata=f"{f} yok; .xlsx yolunu kontrol edin"), 2
    if f.suffix.lower() != ".xlsx":
        return _cikti("hata", "yalnız .xlsx kabul edilir", hata=f"uzantı '{f.suffix}'; kategori şablonundan üretilmiş .xlsx verin"), 2
    boyut = f.stat().st_size
    if boyut == 0:
        return _cikti("hata", "dosya boş (0 bayt)", hata="boş dosya yüklenemez"), 2
    if boyut > AZAMI_BAYT:
        return _cikti("hata", "dosya çok büyük",
                      hata=f"{boyut} bayt > panel sınırı {AZAMI_BAYT} bayt; dosyayı bölün"), 2
    ham = f.read_bytes()
    sha = hashlib.sha256(ham).hexdigest()
    inc = dosya_incele(f)
    ozet = _dosya_ozeti(f, boyut, sha, inc)
    if inc["hatalar"]:
        return _cikti("hata", "dosya doğrulaması başarısız (hiçbir istek atılmadı)", sonuc={"dosya": ozet},
                      hata="; ".join(inc["hatalar"])), 2
    onceki = _onceki_gonderim(sha)
    tekrar_engel = onceki is not None and not a.tekrar_izin
    onceki_ozet = None
    if onceki:
        onceki_ozet = {"zaman": onceki.get("zaman"), "yukleme_id": onceki.get("yukleme_id"),
                       "file_id": onceki.get("file_id"), "durum": onceki.get("durum")}
    if tekrar_engel and a.uygula:
        return _cikti("hata", "bu dosya daha önce gönderilmiş; çift ürün oluşmaması için DURDURULDU",
                      yukleme_id=onceki.get("yukleme_id"),
                      sonuc={"dosya": ozet, "onceki_gonderim": onceki_ozet},
                      hata=("önce --sonuc --id <yukleme_id> ile önceki sonucu kontrol edin" if onceki.get("yukleme_id") else
                            "önceki gönderimin kimliği bilinmiyor (süreç gönderim sırasında kesilmiş olabilir): --sonuc ile "
                            "geçmişi listeleyip dosya adına bakın") + "; bilerek yeniden göndermek için --tekrar-izin ekleyin"), 1


    yy = _cagir("gecmis", {"adet": 10})
    h = _yetki_hatasi(yy)
    if h:
        return _cikti("hata", "panel yetkisi doğrulanamadı (hiçbir şey yüklenmedi)", sonuc={"dosya": ozet}, hata=h), 1
    kayitlar, toplam = _gecmis_kayitlari(yy)


    kat = katalog_kontrol(inc["barkodlar"])
    kat_o = _katalog_ozeti(kat, len(inc["barkodlar"]))
    var = kat["katalogda_olan"]

    if not a.uygula:
        mesaj = (f"Kuru çalıştırma: dosya geçerli ({len(inc['barkodlar'])} barkod, kategori tek), panel yetkisi tamam; "
                 "hiçbir şey yüklenmedi. Gerçek oluşturma için --uygula.")
        if var:
            mesaj += f" DİKKAT: {len(var)} barkod katalogda zaten var — --uygula bu haliyle DURUR."
        elif kat["kontrol"] != "tamam":
            mesaj += " DİKKAT: katalog ön kontrolü tamamlanamadı — --uygula bu haliyle DURUR."
        if tekrar_engel:
            mesaj += " DİKKAT: bu dosya daha önce gönderilmiş — --uygula DURUR (--tekrar-izin gerekir)."
        sonuc = {"dosya": ozet, "yetki": "tamam", "gecmis_toplam": toplam,
                 "gecmis_son": maskele((kayitlar or [])[:3]), "katalog": kat_o,
                 "uygulanirsa": {"adimlar": "sheet/init → PUT → sheet/process → sheet/information",
                                 "type": TIP_URUN_OLUSTUR, "productFileTag": TAG_URUN_OLUSTUR, "fileName": f.name}}
        if onceki_ozet:
            sonuc["onceki_gonderim"] = onceki_ozet
        return _cikti("kuru", mesaj, sonuc=sonuc), 0


    if var and not a.katalog_var_izin:
        return _cikti("hata", f"{len(var)} barkod katalogda zaten var; yükleme DURDURULDU (hiçbir şey yüklenmedi)",
                      sonuc={"dosya": ozet, "katalog": kat_o},
                      hata="bu satırları dosyadan çıkarın (Katalogtan Hızlı Ürün Ekle yolu); yine de göndermek "
                           "için --katalog-var-izin ekleyin"), 1
    if kat["kontrol"] != "tamam" and not a.katalog_var_izin:
        return _cikti("hata", "katalog ön kontrolü tamamlanamadı; oluşturma tekrar-denemesiz olduğu için DURDURULDU",
                      sonuc={"dosya": ozet, "katalog": kat_o},
                      hata="oturumu/panel sekmesini kontrol edip yeniden deneyin; kontrol atlanacaksa "
                           "--katalog-var-izin ekleyin"), 1


    file_id = str(uuid.uuid4())
    iz = {"zaman": datetime.now().isoformat(timespec="seconds"), "sha256": sha, "dosya": f.name,
          "boyut_bayt": boyut, "file_id": file_id, "yukleme_id": None, "katalog_izin": bool(a.katalog_var_izin)}


    iz["durum"] = "gonderiliyor"
    ic_uyari = iz_yaz(iz)
    if ic_uyari:
        return _cikti("hata", "gönderim izi yazılamadı: çift gönderim koruması kurulamadığı için YÜKLEME YAPILMADI",
                      sonuc={"dosya": ozet}, hata=ic_uyari), 1
    _GONDERIM["d"] = None
    y = _cagir("yukle", {"fileId": file_id, "ad": f.name, "b64": base64.b64encode(ham).decode("ascii"),
                         "tip": TIP_URUN_OLUSTUR, "mime": MIME_XLSX})
    adim = y.get("adim")
    govde = y.get("govde") if isinstance(y.get("govde"), dict) else {}
    pid = _kimlik(govde.get("data")) if adim == "process" else None
    iz["yukleme_id"] = pid
    ortak_sonuc = {"dosya": ozet, "file_id": file_id, "katalog": kat_o, "iz_dosyasi": _gorece(IZ_YOL)}
    durum_kodu = y.get("durum")

    if y.get("istisna") is True:

        iz["durum"] = "belirsiz"
        uyari = iz_yaz(iz)
        return _cikti("hata", "bağlantı koptu; gönderimin gerçekleşip gerçekleşmediği BELİRSİZ — tekrar GÖNDERMEYİN",
                      sonuc={**ortak_sonuc, "belirsiz": True, **({"iz_uyari": uyari} if uyari else {})},
                      hata=f"{y['hata']} — önce --sonuc ile geçmişi kontrol edin; yeniden göndermek için "
                           "--tekrar-izin gerekir", gonderildi=None), 1
    if adim != "process":

        uyari = iz_yaz({**iz, "durum": "gonderilmedi"})
        ek = {"iz_uyari": uyari + " — kapanmamış iz bu dosyayı engeller; bilerek yeniden göndermek için --tekrar-izin"} if uyari else {}
        if "hata" in y:
            return _cikti("hata", f"yükleme '{adim}' adımında başarısız (ürün oluşmadı)", sonuc={**ortak_sonuc, **ek},
                          hata=y["hata"], gonderildi=False), 1
        nedenler = {"init": "sheet/init yükleme adresi vermedi", "put": "Azure PUT başarısız"}
        return _cikti("hata", f"{nedenler.get(adim, 'yükleme adımı başarısız')} (HTTP {durum_kodu}); ürün oluşmadı",
                      sonuc={**ortak_sonuc, "ham": maskele(govde), **ek},
                      hata="oturumu kontrol edip yeniden çalıştırın", gonderildi=False), 1
    http_tamam = isinstance(durum_kodu, int) and 200 <= durum_kodu < 300
    kabul = bool(http_tamam and govde.get("success") is not False and pid)
    if not kabul:
        belirsiz = "hata" in y or (isinstance(durum_kodu, int) and durum_kodu >= 500) or (http_tamam and govde.get("success") is not False)
        iz["durum"] = "belirsiz" if belirsiz else "reddedildi"
        uyari = iz_yaz(iz)
        ek = {"iz_uyari": uyari} if uyari else {}
        ham_process = {"http": durum_kodu, "yanit": maskele(govde), "userMessage": govde.get("userMessage"),
                       "baglanti_hatasi": y.get("hata")}
        if belirsiz:
            return _cikti("hata", "sheet/process yanıtı belirsiz (kimlik alınamadı); gönderim yapılmış olabilir — "
                          "tekrar GÖNDERMEYİN", sonuc={**ortak_sonuc, "belirsiz": True, "process": ham_process, **ek},
                          hata="önce --sonuc ile geçmişi kontrol edin", gonderildi=None), 1
        return _cikti("hata", "Pazarama dosyayı kabul etmedi (sheet/process reddi; ürün oluşmadı)",
                      sonuc={**ortak_sonuc, "process": ham_process, **ek},
                      hata=str(govde.get("userMessage") or "ayrıntı: sonuc.process")[:300], gonderildi=False), 1


    _GONDERIM["d"] = True
    iz["durum"] = "gonderildi"
    uyari = iz_yaz(iz)
    ek = {"iz_uyari": uyari} if uyari else {}
    p = yokla(pid, a.azami_sure, a.yoklama_aralik)
    state = p["state"]
    sonuc = {**ortak_sonuc, **ek, "state": state, "state_adi": STATE_ADI.get(state, "bilinmiyor"),
             "yoklama_sayisi": p["yoklama_sayisi"], "gecen_sn": p["gecen_sn"], "bilgi": p["bilgi"]}
    if p["bitis"] == "bitti":
        gk = _gecmis_kaydi(pid)
        he = _hata_excel(gk.get("kayit"))
        sonuc.update({"gecmis_kaydi": gk.get("kayit"), "gecmis_eslesti": gk.get("eslesti"), "hata_excel": he,
                      "kismi_basarili": state == 2 and bool(he)})
        if gk.get("hata"):
            sonuc["gecmis_uyari"] = gk["hata"]
        if state == 2:
            if he:
                return _cikti("ok", "Yükleme tamamlandı — KISMİ BAŞARILI: bazı satırlar reddedildi; hata Excel'ine bakın "
                              "(panel: Dosya Yükleme Geçmişi > Hata Nedenleri). Oluşan ürünler panelde 'Onay Bekliyor'.",
                              yukleme_id=pid, sonuc=sonuc), 0
            return _cikti("ok", "Yükleme tamamlandı. Oluşan ürünler panelde 'Onay Bekliyor' durumuna düşer.",
                          yukleme_id=pid, sonuc=sonuc), 0
        return _cikti("hata", "Pazarama dosyayı işleyemedi (state 3: FAILED)", yukleme_id=pid, sonuc=sonuc,
                      hata="hata Excel'ine bakın (panel: Dosya Yükleme Geçmişi > Hata Nedenleri); düzeltmeden "
                           "tekrar göndermeyin, tekrar için --tekrar-izin gerekir"), 1
    if state in (4, 5):
        sonuc["ham_durum"] = state
    neden = {"zaman_asimi": f"azami süre ({a.azami_sure} sn) doldu",
             "yoklama_hatasi": "durum sorgusu art arda başarısız oldu"}[p["bitis"]]
    if p.get("yoklama_hatasi"):
        sonuc["yoklama_hatasi"] = p["yoklama_hatasi"]
    return _cikti("bekliyor", f"Gönderildi ama sonuç beklemede ({neden}); son durum: "
                  f"{STATE_ADI.get(state, 'bilinmiyor')}. TEKRAR GÖNDERMEYİN; --sonuc --id {pid} ile izleyin.",
                  yukleme_id=pid, sonuc=sonuc), 0


class _Ayristirici(argparse.ArgumentParser):
    def error(self, message):
        _yaz(_cikti("hata", "argüman hatası", hata=f"{message} — ayrıntı için --help"))
        raise SystemExit(2)


def _ayristirici() -> argparse.ArgumentParser:
    ap = _Ayristirici(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, add_help=False)
    ap._positionals.title = "konumsal argümanlar"
    ap._optionals.title = "seçenekler"
    ap.add_argument("-h", "--help", action="help", help="bu yardımı göster ve çık")
    ap.add_argument("dosya", nargs="?", help="kategori şablonundan doldurulmuş .xlsx (ürün oluşturma)")
    ap.add_argument("--uygula", action="store_true", help="GERÇEKTEN ürün oluştur (varsayılan: kuru çalıştırma)")
    ap.add_argument("--katalog-var-izin", action="store_true",
                    help="katalogda zaten olan (ya da denetlenemeyen) barkodlara rağmen gönder")
    ap.add_argument("--tekrar-izin", action="store_true",
                    help="aynı dosya (sha256) daha önce gönderilmiş olsa da gönder (çift ürün riski!)")
    ap.add_argument("--sonuc", action="store_true", help="yükleme geçmişini (etiket 0) göster; --id ile tek kayıt")
    ap.add_argument("--id", default="", help="--sonuc ile: yükleme kimliği (productFileId)")
    ap.add_argument("--adet", type=int, default=10, help="--sonuc/geçmiş kayıt sayısı (1-50, varsayılan 10)")
    ap.add_argument("--sablon-indir", metavar="KATEGORI_GUID", default="",
                    help="yaprak kategori için taze şablon indir (yalnız --cikti-dizin'e kaydeder; ürün oluşturmaz)")
    ap.add_argument("--cikti-dizin", default="", help="--sablon-indir için kayıt dizini")
    ap.add_argument("--azami-sure", type=int, default=VARSAYILAN_AZAMI_SN,
                    help=f"sonuç yoklaması üst süresi, sn (varsayılan {VARSAYILAN_AZAMI_SN}); dolunca durum 'bekliyor'")
    ap.add_argument("--yoklama-aralik", type=float, default=VARSAYILAN_ARALIK_SN,
                    help=f"yoklama aralığı, sn (varsayılan {VARSAYILAN_ARALIK_SN})")
    return ap


def main(argv=None) -> int:
    _GONDERIM["d"] = False
    ap = _ayristirici()
    a = ap.parse_args(argv)
    modlar = [bool(a.dosya), bool(a.sonuc), bool(a.sablon_indir)]
    if sum(modlar) == 0:
        ap.error("dosya, --sonuc ya da --sablon-indir verilmeli")
    if sum(modlar) > 1:
        ap.error("dosya, --sonuc ve --sablon-indir birlikte kullanılamaz")
    if a.id and not a.sonuc:
        ap.error("--id yalnız --sonuc ile kullanılır")
    if (a.uygula or a.katalog_var_izin or a.tekrar_izin) and not a.dosya:
        ap.error("--uygula/--katalog-var-izin/--tekrar-izin yalnız dosya yükleme modunda anlamlıdır")
    if a.sablon_indir and not GUID_RE.match(a.sablon_indir):
        ap.error("--sablon-indir bir kategori GUID'i olmalı (xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx)")
    if a.sablon_indir and not a.cikti_dizin:
        ap.error("--sablon-indir için --cikti-dizin zorunlu")
    if a.cikti_dizin and not a.sablon_indir:
        ap.error("--cikti-dizin yalnız --sablon-indir ile kullanılır")
    if not 1 <= a.adet <= 50:
        ap.error("--adet 1-50 arasında olmalı")
    if a.azami_sure < 1 or a.yoklama_aralik < 0:
        ap.error("--azami-sure >= 1 ve --yoklama-aralik >= 0 olmalı")
    try:
        if a.sonuc:
            c, kod = mod_sonuc(a)
        elif a.sablon_indir:
            c, kod = mod_sablon(a)
        else:
            c, kod = mod_dosya(a)
    except OSError as e:
        c, kod = _cikti("hata", "dosya sistemi hatası", hata=f"{type(e).__name__}: {str(e)[:200]}"), 1
    except Exception as e:
        c, kod = _cikti("hata", f"beklenmeyen hata: {type(e).__name__}: {str(e)[:200]}",
                        hata="hiçbir yükleme tamamlandı varsayılmasın; --sonuc ile geçmişi kontrol edin"), 1
    _yaz(c)
    return kod


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
