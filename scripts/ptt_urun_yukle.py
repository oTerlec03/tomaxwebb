#!/usr/bin/env python3


import argparse
import base64
import hashlib
import json
import math
import os
import re
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
BFF = "https://merchant-bff.pttavm.com/api/v1"
CDP = "http://127.0.0.1:9222"
AZAMI = 5 * 1024 * 1024
ONBELLEK_YOL = KOK / "data" / "_ptt_urun_cache.json"
IZ_YOL = KOK / "data" / "_ptt_urun_yukleme_izi.jsonl"
YOKLAMA_ARALIK = 2.5
YOKLAMA_UST = 300
SATIR_ONERI_UST = 2000
ONBELLEK_ESKI_GUN = 3
GERI_OKU_UST = 10
GERI_OKU_ARA_MS = 300
ORNEK_UST = 25
HATALI_SATIR_UST = 200
MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

_uyku = time.sleep
_saat = time.monotonic
_simdi_epoch = time.time


_GONDERIM = {"d": False}
_IZLE = object()


SUTUNLAR = [
    (1, "kategoriid", "Kategori id", "kategori", True),
    (2, "barkod(ean)", "Barkod(EAN)", "ean", True),
    (3, "saticistokkodu", "Satıcı Stok Kodu (Ürün Kodu)", "kod", True),
    (4, "urunadi", "Ürün Adı", "ad", True),
    (5, "urunaciklama", "Ürün Açıklama", "aciklama", False),
    (6, "marka", "Marka", "marka", False),
    (7, "stokmiktari", "Stok Miktarı", "stok", True),
    (8, "fiyat", "Fiyat (KDV Dahil)", "fiyat", True),
    (9, "kdvorani", "KDV Oranı", "kdv", True),
    (10, "desi", "Desi", "desi", True),
    (11, "resim1(", "resim 1 (Link olarak)", "resim1", True),
] + [(11 + i, f"resim{1 + i}(", f"resim {1 + i} (Link olarak)", f"resim{1 + i}", False) for i in range(1, 12)] + [
    (23, "aktif", "Aktif", "aktif", False),
    (24, "tekkutu", "Tek Kutu", "tekkutu", False),
    (25, "kargoprofili", "Kargo Profili", "kargoprofili", False),
    (26, "tahminikargosuresi", "Tahmini Kargo Süresi", "kargosuresi", False),
    (27, "garantisuresi", "Garanti Süresi", "garantisuresi", False),
    (28, "garantiverenfirma", "Garanti Veren Firma", "garantifirma", False),
    (29, "sepetmaksimumadedi", "Sepet Maksimum Adedi", "sepetmaks", False),
    (30, "kargosuzurun", "Kargosuz Ürün", "kargosuz", False),
    (31, "kargotedarikciden", "Kargo Tedarikçiden", "kargotedarikci", False),
]
SUTUN_SAYISI = 31
OKUNAN_SUTUN = 40
DIGER_SAYFALAR = ["varyant", "parcalar", "guvenlikgorselleri&belgeleri", "guvenlikfirmalari", "kategoriid", "markalistesi"]

_TR = str.maketrans({"ı": "i", "İ": "i", "I": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g",
                     "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "ç": "c", "Ç": "c"})

JS = r"""async (a) => {
  const bff = a.bff;
  const MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
  const jn = async (r) => { const t = await r.text(); try { return JSON.parse(t); } catch (e) { return {ham: t.slice(0, 400)}; } };
  const jeton = () => {
    const m = document.cookie.match(/(?:^|;\s*)accessToken=([^;]+)/);
    if (!m) return '';
    try { return decodeURIComponent(m[1]); } catch (e) { return m[1]; }
  };
  let csrf = '';
  const baslik = (ek) => {
    const h = Object.assign({Accept: 'application/json'}, ek || {});
    if (csrf) h['X-CSRF-Token'] = csrf;
    const t = jeton();
    if (t) h['Authorization'] = 'Bearer ' + t;
    return h;
  };
  const yenile = () => fetch(`${bff}/auth/refresh`, {method: 'POST', headers: baslik({'Content-Type': 'application/json'}), body: '{}', credentials: 'include'});
  const csrfAl = async () => {
    const al = () => fetch(`${bff}/csrf-token`, {headers: baslik(), credentials: 'include'});
    let r = await al();
    if (r.status === 401) { const rr = await yenile(); if (rr.ok) r = await al(); }
    const g = await jn(r);
    let t = (g && g.data && typeof g.data.csrf_token === 'string') ? g.data.csrf_token : '';
    if (!t) {   // yedek: ilk uzun, boşluksuz metin
      const bul = (o, d) => { if (t || !o || d > 3) return; if (typeof o === 'string') { if (o.length > 10 && !/\s/.test(o)) t = o; return; }
        if (typeof o === 'object') for (const v of Object.values(o)) bul(v, d + 1); };
      bul(g, 0);
    }
    return {durum: r.status, token: t};
  };




  const istek = async (yol, uret, okuma) => {
    let r = await fetch(`${bff}${yol}`, uret());
    const iz = {};
    if (!okuma) {
      if (r.status === 401 || r.status === 403) iz.yetki_reddi = r.status;
      return {r, iz};
    }
    if (r.status === 401) {
      const rr = await yenile();
      iz.yenile = rr.status;
      if (rr.ok) { r = await fetch(`${bff}${yol}`, uret()); iz.tekrar = r.status; }
    } else if (r.status === 403) {
      const c = await csrfAl();
      iz.yeni_jeton = c.durum;
      if (c.token) { csrf = c.token; r = await fetch(`${bff}${yol}`, uret()); iz.tekrar = r.status; }
    }
    return {r, iz};
  };
  try {
    const c0 = await csrfAl();
    csrf = c0.token;
    if (!csrf) return {hata: 'csrf jetonu alınamadı (PTT paneline giriş yapılmamış olabilir)', csrf_durum: c0.durum};
    if (a.mod === 'kuru' || a.mod === 'sonuc') {
      const {r, iz} = await istek(`/queues/progress?page=${a.sayfa || 1}&limit=${a.limit || 10}`, () => ({headers: baslik(), credentials: 'include'}), true);
      return {csrf_durum: c0.durum, kuyruk: {durum: r.status, govde: await jn(r), iz}};
    }
    if (a.mod === 'geri_oku') {   // ürün geri okuma: yalnız GET (merchantSku); hız sınırı/5xx'te kalanları sormayı bırakır
      const okumalar = [];
      for (const kod of (a.kodlar || [])) {
        const {r} = await istek(`/catalog/products?merchantSku=${encodeURIComponent(kod)}&pageNumber=1&pageSize=10`, () => ({headers: baslik(), credentials: 'include'}), true);
        okumalar.push({kod, durum: r.status, govde: await jn(r)});
        if (r.status === 429 || r.status >= 500) break;
        await new Promise((res) => setTimeout(res, a.ara_ms || 0));
      }
      return {csrf_durum: c0.durum, okumalar};
    }
    if (a.mod === 'yukle1') {
      const bayt = Uint8Array.from(atob(a.b64), (c) => c.charCodeAt(0));
      const uret = () => { const fd = new FormData(); fd.append('file', new Blob([bayt], {type: MIME}), a.ad);
        return {method: 'POST', headers: baslik(), body: fd, credentials: 'include'}; };
      const {r, iz} = await istek('/products/files', uret);
      return {durum: r.status, govde: await jn(r), iz};
    }
    if (a.mod === 'import') {
      const g = {file: a.file, platform: 'pttavm'};
      if (a.type !== null && a.type !== undefined) g.type = a.type;
      const uret = () => ({method: 'POST', headers: baslik({'Content-Type': 'application/json'}), body: JSON.stringify(g), credentials: 'include'});
      const {r, iz} = await istek('/products/import/xml', uret);
      return {durum: r.status, govde: await jn(r), iz};
    }
    return {hata: 'bilinmeyen mod: ' + a.mod};
  } catch (e) {
    return {hata: 'tarayıcı içi istek hatası: ' + String(e).slice(0, 200), belirsiz: true};
  }
}"""


def _norm(s):

    return re.sub(r"\s+", "", str(s if s is not None else "").translate(_TR).lower())


def _norm_ad(s):
    return re.sub(r"\s+", " ", str(s if s is not None else "").translate(_TR).lower()).strip()


def _cf(s):
    return str(s if s is not None else "").strip().casefold()


def _metin(v):

    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, float):
        if math.isfinite(v) and v == int(v):
            return str(int(v))
        return repr(v)
    if isinstance(v, datetime):
        return v.isoformat()
    return str(v).strip()


def _sayi(v):

    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        f = float(v)
        return f if math.isfinite(f) else None
    s = str(v).strip().replace(" ", "")
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    try:
        f = float(s)
    except ValueError:
        return None
    return f if math.isfinite(f) else None


def _tam_sayi(v):

    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        f = float(v)
        return int(f) if math.isfinite(f) and f == int(f) and f >= 0 else None
    s = str(v).strip()
    return int(s) if re.fullmatch(r"\d+", s) else None


def _ean_hane_gecerli(s):
    d = [int(c) for c in s]
    toplam = sum(v * (3 if i % 2 == 0 else 1) for i, v in enumerate(reversed(d[:-1])))
    return (10 - toplam % 10) % 10 == d[-1]


_GIZLI_ANAHTAR = re.compile(r"token|secret|passw|authorization|cookie|csrf|signature|credential|api[-_]?key|session", re.I)
_JWT = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*")
_URL_SORGU = re.compile(r"(https?://[^\s?#]+)\?[^\s#]*")


def gizle(o, d=0):

    if d > 6:
        return "<kısaltıldı>"
    if isinstance(o, dict):
        return {str(k): ("<gizli>" if _GIZLI_ANAHTAR.search(str(k)) else gizle(v, d + 1)) for k, v in list(o.items())[:50]}
    if isinstance(o, list):
        r = [gizle(v, d + 1) for v in o[:50]]
        return r + [f"<+{len(o) - 50} öğe>"] if len(o) > 50 else r
    if isinstance(o, str):
        s = _URL_SORGU.sub(r"\1?<sorgu-gizlendi>", _JWT.sub("<gizli>", o))
        return s[:400]
    return o


def _sekil(o, d=0):

    if d > 4:
        return "..."
    if isinstance(o, dict):
        return {str(k): _sekil(v, d + 1) for k, v in list(o.items())[:30]}
    if isinstance(o, list):
        return [f"{len(o)} öğe"] + ([_sekil(o[0], d + 1)] if o else [])
    return type(o).__name__


def _gorece(yol):

    p = Path(yol)
    try:
        return p.resolve().relative_to(KOK).as_posix()
    except (ValueError, OSError):
        return p.name


def _cikti(durum, mesaj, sonuc=None, yukleme_id=None, hata=None, gonderildi=_IZLE):
    c = {"durum": durum, "mesaj": mesaj, "gonderildi": _GONDERIM["d"] if gonderildi is _IZLE else gonderildi}
    if yukleme_id is not None:
        c["yukleme_id"] = yukleme_id
    c["sonuc"] = sonuc if sonuc is not None else {}
    if hata:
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


def _yaz(c):
    try:
        print(_sir_temizle(json.dumps(c, ensure_ascii=False, indent=1)))
    except UnicodeEncodeError:
        print(_sir_temizle(json.dumps(c, ensure_ascii=True, indent=1)))


def _bitir(c, kod=None):
    _yaz(c)
    if kod is not None:
        return kod
    return 1 if c.get("durum") == "hata" else 0


class DosyaHatasi(Exception):
    def __init__(self, neden, yapilacak=""):
        super().__init__(neden)
        self.neden = neden
        self.yapilacak = yapilacak


def on_kontrol(yol):

    if not yol.is_file():
        return (f"Dosya bulunamadı: {yol.name}", "Yolu kontrol edin.")
    if yol.suffix.lower() != ".xlsx":
        return (f"Desteklenmeyen uzantı '{yol.suffix}': yalnız .xlsx kabul edilir.",
                "Kategori şablonunu .xlsx olarak kaydedip verin.")
    boyut = yol.stat().st_size
    if boyut == 0:
        return ("Dosya boş (0 bayt).", "Doldurulmuş şablonu verin.")
    if boyut > AZAMI:
        return (f"Dosya {boyut / 1048576:.1f} MB: panel sınırı {AZAMI // 1048576} MB.",
                "Dosyayı <= 1.000-2.000 satırlık parçalara bölüp tek tek yükleyin.")
    return None


class _Bulgular:


    def __init__(self):
        self._h = {}

    def ekle(self, seviye, kural, mesaj, satir=None):
        k = (seviye, kural, mesaj)
        e = self._h.setdefault(k, {"kural": kural, "mesaj": mesaj, "adet": 0, "satirlar": []})
        e["adet"] += 1
        if satir is not None and len(e["satirlar"]) < ORNEK_UST:
            e["satirlar"].append(satir)

    def liste(self, seviye):
        return [v for (s, _, _), v in self._h.items() if s == seviye]


def _hucre_listesi(satir):
    h = list(satir) if satir is not None else []
    return (h + [None] * OKUNAN_SUTUN)[:OKUNAN_SUTUN]


def dosya_dogrula(yol):

    try:
        from openpyxl import load_workbook
    except ImportError as e:
        raise DosyaHatasi("openpyxl yüklü değil", "pip install openpyxl") from e
    try:
        wb = load_workbook(str(yol), read_only=True, data_only=True)
    except Exception as e:
        raise DosyaHatasi(f"xlsx açılamadı ({type(e).__name__})",
                          "Dosyayı Excel'de açıp .xlsx olarak yeniden kaydedin; bozuk/şifreli olmamalı.") from e
    try:
        return _dogrula_kitap(wb)
    except DosyaHatasi:
        raise
    except Exception as e:
        raise DosyaHatasi(f"Şablon okunurken hata ({type(e).__name__}: {str(e)[:120]})",
                          "Dosya bozuk olabilir; şablona yeniden doldurun.") from e
    finally:
        wb.close()


def _sayfa_bul(wb, anahtar):
    for ad in wb.sheetnames:
        if _norm(ad) == anahtar:
            return ad
    return None


def _dogrula_kitap(wb):
    b = _Bulgular()
    ad = _sayfa_bul(wb, "urunler")
    if ad is None:
        raise DosyaHatasi("'Ürünler' sayfası yok: PTT kategori şablonu değil.",
                          "PTT'nin orijinal şablonundan (Ürünler/Varyant/... 8 sayfa) doldurun.")
    ws = wb[ad]
    ws.reset_dimensions()
    basliklar, satirlar = None, []
    for no, h in enumerate(ws.iter_rows(min_row=1, max_col=OKUNAN_SUTUN, values_only=True), start=1):
        if no > 100000:
            raise DosyaHatasi("'Ürünler' sayfasında 100.000'den fazla satır var.", "Dosyayı parçalara bölün.")
        h = _hucre_listesi(h)
        if no == 1:
            basliklar = h
            continue
        if all(_metin(v) == "" for v in h[:SUTUN_SAYISI]):
            continue
        satirlar.append((no, h))
    if basliklar is None or all(_metin(v) == "" for v in basliklar):
        raise DosyaHatasi("'Ürünler' sayfasında başlık satırı yok.", "Şablonun 1. satırını (başlıklar) silmeyin.")


    eksik = []
    for konum, anahtar, insan, _, zorunlu in SUTUNLAR:
        if _norm(basliklar[konum - 1]).startswith(anahtar):
            continue
        if zorunlu:
            eksik.append(f"{insan} (sütun {konum})")
        else:
            b.ekle("uyari", "baslik", f"Başlık şablondakinden farklı: sütun {konum} '{insan}' bekleniyordu")
    if eksik:
        raise DosyaHatasi("Şablon yapısı bozuk, zorunlu başlıklar yerinde değil: " + "; ".join(eksik),
                          "Başlıkların yerini/sırasını değiştirmeyin, sütun silmeyin; orijinal şablondan yeniden doldurun.")
    fazla = [i + 1 for i in range(SUTUN_SAYISI, OKUNAN_SUTUN) if _metin(basliklar[i]) != ""]
    if fazla:
        b.ekle("uyari", "fazla_sutun", f"Şablon dışı başlıklar var (sütun {fazla}); panel yok sayabilir veya reddedebilir")
    if not satirlar:
        raise DosyaHatasi("Veri satırı yok: şablonda başlıktan başka dolu satır bulunamadı.", "Ürünleri 2. satırdan itibaren doldurun.")
    if len(satirlar) > SATIR_ONERI_UST:
        b.ekle("uyari", "satir_sayisi",
               f"{len(satirlar)} satır: önerilen üst sınır {SATIR_ONERI_UST} (sunucu satır sınırı bilinmiyor); parçalayın")

    diger = _diger_sayfalar(wb, b)
    markalar = diger.get("markalar")

    gor_kod, gor_ean, kayitlar = {}, {}, []
    for no, h in satirlar:
        al = {alan: h[konum - 1] for konum, _, _, alan, _ in SUTUNLAR}

        for konum, _, insan, alan, zorunlu in SUTUNLAR:
            if zorunlu and _metin(al[alan]) == "":
                b.ekle("hata", "zorunlu_bos", f"Zorunlu hücre boş: {insan}", no)
        kod, ean, ad_ = _metin(al["kod"]), _metin(al["ean"]), _metin(al["ad"])

        if _metin(al["kategori"]) != "":
            if _tam_sayi(al["kategori"]) is None:
                b.ekle("hata", "kategori_sayi_degil", "Kategori id sayı olmalı (Kategori ID sayfasındaki yaprak kategori kimliği)", no)

        if ean != "":
            if not re.fullmatch(r"\d+", ean):
                b.ekle("hata", "ean_rakam_degil", "Barkod(EAN) yalnız rakam olmalı (bilimsel gösterim/harf var)", no)
            elif len(ean) not in (8, 13):
                b.ekle("hata", "ean_uzunluk", f"Barkod(EAN) 8 veya 13 haneli olmalı (şu an {len(ean)})", no)
            elif not _ean_hane_gecerli(ean):
                b.ekle("uyari", "ean_kontrol_hanesi", "Barkod(EAN) kontrol hanesi uyuşmuyor", no)
            if isinstance(al["ean"], (int, float)) and not isinstance(al["ean"], bool):
                b.ekle("uyari", "ean_sayi_bicimi", "Barkod(EAN) hücresi sayı biçimli: metin biçiminde olmalı (baştaki sıfır/bilimsel gösterim riski)", no)

        if kod != "":
            if isinstance(al["kod"], (int, float)) and not isinstance(al["kod"], bool):
                b.ekle("uyari", "kod_sayi_bicimi", "Satıcı Stok Kodu sayı biçimli: baştaki sıfırlar kaybolmuş olabilir", no)
            if not re.fullmatch(r"[0-9A-Za-zÇĞİÖŞÜçğıöşü._-]+", kod):
                b.ekle("uyari", "kod_ozel_karakter", "Satıcı Stok Kodu'nda özel karakter/boşluk var (harf+rakam önerilir)", no)
            if ean != "" and kod == ean:
                b.ekle("uyari", "kod_ean_ayni", "Satıcı Stok Kodu barkodla aynı (kılavuz: barkod OLMAMALI)", no)

        if kod != "":
            gor_kod.setdefault(_cf(kod), []).append(no)
        if ean != "":
            gor_ean.setdefault(ean, []).append(no)

        if ad_ != "" and len(ad_) > 200:
            b.ekle("uyari", "ad_uzun", f"Ürün adı {len(ad_)} karakter (>200)", no)

        stok = _sayi(al["stok"])
        if _metin(al["stok"]) != "":
            if stok is None or stok != int(stok) or stok < 0:
                b.ekle("hata", "stok_gecersiz", "Stok Miktarı 0 veya pozitif TAM SAYI olmalı", no)
            elif stok > 9999:
                b.ekle("uyari", "stok_yuksek", "Stok Miktarı > 9999 (resmi API üst sınırı 9999)", no)
        fiyat = _sayi(al["fiyat"])
        if _metin(al["fiyat"]) != "" and (fiyat is None or fiyat <= 0):
            b.ekle("hata", "fiyat_gecersiz", "Fiyat (KDV Dahil) sayı ve > 0 olmalı", no)
        kdv = _sayi(al["kdv"])
        if _metin(al["kdv"]) != "":
            if kdv is None or kdv < 0 or kdv > 100:
                b.ekle("hata", "kdv_gecersiz", "KDV Oranı 0-100 arası sayı olmalı (20, 10, 1...)", no)
            elif kdv not in (0, 1, 10, 20):
                b.ekle("uyari", "kdv_olagan_disi", f"KDV Oranı {kdv:g}: olağan değerler 0/1/10/20", no)
        desi = _sayi(al["desi"])
        if _metin(al["desi"]) != "":
            if desi is None or desi < 0:
                b.ekle("hata", "desi_gecersiz", "Desi sayı ve >= 0 olmalı", no)
            elif desi == 0 and _metin(al["kargosuz"]) not in ("1", "True", "true"):
                b.ekle("uyari", "desi_sifir", "Desi 0 (kargosuz değilse desi doğrulaması reddedebilir)", no)

        for i in range(1, 13):
            u = _metin(al[f"resim{i}"])
            if u == "":
                continue
            if not re.fullmatch(r"https?://\S+", u, re.I):
                b.ekle("hata", "resim_url", f"resim {i}: doğrudan http(s) görsel bağlantısı olmalı", no)
            elif not re.search(r"\.(jpe?g|png|webp|gif)(\?.*)?$", u, re.I):
                b.ekle("uyari", "resim_uzanti", f"resim {i}: bağlantı .jpg/.png ile bitmiyor", no)

        marka = _metin(al["marka"])
        if marka == "":
            b.ekle("uyari", "marka_bos", "Marka boş: opsiyonel ama panelin tekil formu markayı zorunlu tutuyor; doldurun", no)
        elif markalar is not None and _norm_ad(marka) not in markalar:
            b.ekle("uyari", "marka_listede_yok", "Marka, şablonun 'Marka Listesi' sayfasında yok (PTT'ye ekletmek gerekebilir)", no)

        if _metin(al["aktif"]) not in ("", "0", "1"):
            b.ekle("uyari", "aktif_degeri", "Aktif 0 veya 1 olmalı", no)
        kayitlar.append({"satir": no, "kod": kod, "ean": ean, "ad": ad_, "kategori": _metin(al["kategori"]), "marka": marka})

    for k, nolar in gor_kod.items():
        if len(nolar) > 1:
            for n in nolar:
                b.ekle("hata", "kod_tekil_degil", "Satıcı Stok Kodu dosyada tekrar ediyor (tekil olmalı)", n)
    for k, nolar in gor_ean.items():
        if len(nolar) > 1:
            for n in nolar:
                b.ekle("hata", "ean_tekil_degil", "Barkod(EAN) dosyada tekrar ediyor (tekil olmalı)", n)
    return {"satir_sayisi": len(satirlar), "kayitlar": kayitlar, "hatalar": b.liste("hata"),
            "uyarilar": b.liste("uyari"), "marka_denetimi": markalar is not None}


def _diger_sayfalar(wb, b):

    cikti = {}
    var = {_norm(a): a for a in wb.sheetnames}
    eksik = [a for a in ("varyant", "parcalar", "kategoriid", "markalistesi") if a not in var]
    if eksik:
        b.ekle("uyari", "sayfa_eksik", "Şablon sayfaları eksik: " + ", ".join(eksik) + " (sağlam davranış için 8 sayfayı da bırakın)")
    for anahtar in ("varyant", "parcalar"):
        if anahtar in var:
            ws = wb[var[anahtar]]
            ws.reset_dimensions()
            dolu = any(any(_metin(v) != "" for v in satir)
                       for satir in ws.iter_rows(min_row=2, max_row=50, max_col=12, values_only=True))
            if dolu:
                b.ekle("uyari", "sayfa_dolu", f"'{var[anahtar]}' sayfası dolu: PTT mevcut varyant/parçaları silip yeniden oluşturur (tekli ürün için boş bırakın)")
    if "markalistesi" in var:
        ws = wb[var["markalistesi"]]
        ws.reset_dimensions()
        m = set()
        for satir in ws.iter_rows(min_row=1, max_col=1, values_only=True):
            v = _metin(satir[0] if satir else None)
            if v:
                m.add(_norm_ad(v))
        if m:
            cikti["markalar"] = m
    return cikti


def onbellek_yukle(yol=None):

    yol = Path(yol) if yol else ONBELLEK_YOL
    meta = {"durum": "yok", "yol": str(yol), "urun_sayisi": 0, "yas_gun": None, "kodlar": {}, "eanlar": {}}
    if not yol.is_file():
        return meta
    try:
        d = json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        meta["durum"] = "bozuk"
        meta["neden"] = f"{type(e).__name__}: {str(e)[:120]}"
        return meta
    liste = d.get("urunler") if isinstance(d, dict) else d
    if not isinstance(liste, list):
        meta["durum"] = "bozuk"
        meta["neden"] = "beklenen 'urunler' listesi yok"
        return meta
    for u in liste:
        if not isinstance(u, dict):
            continue
        kod = _metin(u.get("barkod") or u.get("urunKodu") or u.get("stok_kodu") or u.get("merchantSku"))
        if not kod:
            continue
        ean = _metin(u.get("gtin") or u.get("ean") or u.get("eanIsbnCode") or u.get("ean_isbn_code"))
        meta["kodlar"][_cf(kod)] = {"kod": kod, "ean": ean, "ad": _metin(u.get("urunAdi"))}
        if ean:
            meta["eanlar"].setdefault(ean, kod)
    meta["durum"] = "ok"
    meta["urun_sayisi"] = len(meta["kodlar"])
    z = d.get("z") if isinstance(d, dict) else None
    zaman = float(z) if isinstance(z, (int, float)) and not isinstance(z, bool) else None
    if zaman is None:
        try:
            zaman = yol.stat().st_mtime
        except OSError:
            zaman = None
    if zaman is not None:
        ham_yas = (_simdi_epoch() - zaman) / 86400.0
        if zaman > 1e11 or ham_yas < -0.01:
            meta["yas_gun"] = None
            meta["yas_uyari"] = "önbellek zaman damgası geçersiz (ms/gelecek)"
        else:
            meta["yas_gun"] = round(max(0.0, ham_yas), 1)
    if isinstance(d, dict) and d.get("tam") is False:
        meta["eksik"] = True
    return meta


def karsilastir(kayitlar, onb):

    o, g, c = [], [], []
    for k in kayitlar:
        kod, ean = k["kod"], k["ean"]
        canli = onb["kodlar"].get(_cf(kod))
        ean_sahibi = onb["eanlar"].get(ean) if ean else None
        ean_baska = ean_sahibi is not None and _cf(ean_sahibi) != _cf(kod)
        s = {"satir": k["satir"], "stok_kodu": kod, "ean": ean}
        if canli is not None:
            s["canli_ad"] = canli["ad"][:80]
            if canli["ean"] and ean and canli["ean"] != ean:
                s["neden"] = f"stok kodu canlıda başka EAN ile var ({canli['ean']})"
                c.append(s)
            elif ean_baska:
                s["neden"] = f"EAN canlıda başka stok koduna ait ({ean_sahibi})"
                c.append(s)
            else:
                g.append(s)
        elif ean_baska:
            s["neden"] = f"EAN canlıda başka stok koduna ait ({ean_sahibi})"
            c.append(s)
        else:
            o.append(s)
    return {"olusturulacak": o, "guncellenecek": g, "cakisma": c}


def _kars_ozet(kars, onb):
    uyar = []
    if onb["durum"] == "ok" and onb["yas_gun"] is not None and onb["yas_gun"] > ONBELLEK_ESKI_GUN:
        uyar.append(f"Yerel ürün önbelleği {onb['yas_gun']:g} gün eski (> {ONBELLEK_ESKI_GUN}): son günlerde canlıda oluşan ürünler "
                    "görünmeyebilir; çakışma denetimi için önbelleği tazeleyin. --uygula bu yüzden ENGELLENİR "
                    "(bilerek aşmak için --onbellek-yas-izin).")
    bilinen = onb["durum"] == "ok"
    if not bilinen:
        uyar.append(f"Yerel ürün önbelleği kullanılamıyor ({onb['durum']}): çakışma denetimi YAPILAMADI; "
                    "satırların canlıda var olup olmadığı bilinmiyor.")
    return {
        "onbellek": {"durum": onb["durum"], "urun_sayisi": onb["urun_sayisi"], "yas_gun": onb["yas_gun"],
                     **({"neden": onb["neden"]} if onb.get("neden") else {})},
        "olusturulacak": len(kars["olusturulacak"]) if bilinen else None,
        "guncellenecek": len(kars["guncellenecek"]) if bilinen else None,
        "cakisma": len(kars["cakisma"]) if bilinen else None,
        "ornekler": {"guncellenecek": kars["guncellenecek"][:ORNEK_UST], "cakisma": kars["cakisma"][:ORNEK_UST]},
        "uyarilar": uyar,
    }


def iz_oku(yol=None):

    yol = Path(yol) if yol else IZ_YOL
    kayit, bozuk = [], 0
    if not yol.is_file():
        return kayit, bozuk, None
    try:
        metin = yol.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return kayit, bozuk, f"{type(e).__name__}: {str(e)[:100]}"
    for s in metin.splitlines():
        s = s.strip()
        if not s:
            continue
        try:
            kayit.append(json.loads(s))
        except ValueError:
            bozuk += 1
    return kayit, bozuk, None


def iz_ekle(kayit, yol=None):
    yol = Path(yol) if yol else IZ_YOL
    yol.parent.mkdir(parents=True, exist_ok=True)
    kayit = dict(kayit, zaman=datetime.now().isoformat(timespec="seconds"))
    with open(yol, "a", encoding="utf-8") as f:
        f.write(json.dumps(kayit, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def onceki_gonderim(sha, yol=None):

    kayit, _, _ = iz_oku(yol)
    son = {}
    for k in kayit:
        if k.get("sha256") == sha and k.get("iz_no"):
            son[k["iz_no"]] = k
    for k in son.values():
        if k.get("asama") in ("import-basliyor", "import-gonderildi", "sonuc"):
            return k
    return None


def calistir(arg):

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {"hata": "playwright yüklü değil (pip install playwright)", "belirsiz": False}
    basladi = False
    try:
        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(CDP, timeout=15000)
            try:
                sayfa = next((pg for c in br.contexts for pg in c.pages
                              if "merchant.pttavm.com" in (pg.url or "") and "magaza-giris" not in (pg.url or "")), None)
                if sayfa is None:
                    return {"hata": "açık PTT panel sekmesi yok / giriş ekranında (merchant.pttavm.com)", "belirsiz": False}
                basladi = True
                return sayfa.evaluate(JS, arg)
            finally:
                br.close()
    except Exception as e:
        return {"hata": f"tarayıcı bağlantısı/çalıştırma hatası: {type(e).__name__}: {str(e)[:200]}", "belirsiz": basladi}


def kuyruk_ogeleri(govde):
    anahtarlar = ("items", "list", "rows", "queues", "results", "data")
    if isinstance(govde, list):
        return [x for x in govde if isinstance(x, dict)]
    if not isinstance(govde, dict):
        return []
    d = govde.get("data")
    if isinstance(d, list):
        return [x for x in d if isinstance(x, dict)]
    for kaynak in (d, govde):
        if isinstance(kaynak, dict):
            for k in anahtarlar:
                v = kaynak.get(k)
                if isinstance(v, list):
                    return [x for x in v if isinstance(x, dict)]
    return []


def kuyruk_toplam(govde):
    if not isinstance(govde, dict):
        return None
    d = govde.get("data")
    for kaynak in (govde.get("pagination"), d.get("pagination") if isinstance(d, dict) else None, govde, d):
        if isinstance(kaynak, dict):
            for k in ("totalCount", "total_count", "total"):
                v = kaynak.get(k)
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    return int(v)
    return None


def _yetki_neden(http):
    if http in (401, 403):
        return f"PTT oturumu düşmüş/yetkisiz (HTTP {http}); paneline yeniden giriş yapın (otomatik giriş akışını çalıştırın), sonra tekrar deneyin."
    return f"Kuyruk okunamadı (HTTP {http}); PTT paneli yanıt vermiyor olabilir, biraz sonra tekrar deneyin."


def kuyruk_oku(sayfa=1, limit=10, mod="sonuc"):

    r = calistir({"bff": BFF, "mod": mod, "sayfa": sayfa, "limit": limit})
    if not isinstance(r, dict):
        return {"ok": False, "http": None, "ogeler": [], "toplam": None, "neden": "tarayıcıdan yanıt gelmedi", "belirsiz": False}
    if r.get("hata"):
        return {"ok": False, "http": None, "ogeler": [], "toplam": None, "neden": str(r["hata"])[:300],
                "belirsiz": bool(r.get("belirsiz"))}
    k = r.get("kuyruk") or {}
    http = k.get("durum")
    if http != 200:
        return {"ok": False, "http": http, "ogeler": [], "toplam": None, "neden": _yetki_neden(http), "belirsiz": False}
    g = k.get("govde")
    return {"ok": True, "http": 200, "ogeler": kuyruk_ogeleri(g), "toplam": kuyruk_toplam(g), "neden": "", "belirsiz": False}


def _id_sayisi(i):
    try:
        return int(str(i))
    except (TypeError, ValueError):
        return None


def _en_yeni(ogeler):
    sayili = [(n, o) for o in ogeler if (n := _id_sayisi(o.get("id"))) is not None]
    if len(sayili) == len(ogeler) and sayili:
        return max(sayili, key=lambda t: t[0])[1]
    return ogeler[0]


def _temel_ad(ref):
    if not isinstance(ref, str) or not ref:
        return None
    t = ref.split("?")[0].split("#")[0].rstrip("/").rsplit("/", 1)[-1]
    return t if len(t) >= 6 else None


def once_ozet(ogeler, toplam):
    idler = {str(o.get("id")) for o in ogeler if o.get("id") is not None}
    en_yeni = _en_yeni(ogeler).get("id") if ogeler else None
    return {"idler": idler, "toplam": toplam, "en_yeni_id": en_yeni}


def is_sec(ogeler, once_idler, dosya_ref=None, import_id=None):

    if import_id is not None:
        for o in ogeler:
            if str(o.get("id")) == str(import_id):
                return o, "import-yaniti", False
    yeni = [o for o in ogeler if o.get("id") is not None and str(o.get("id")) not in once_idler]
    if not yeni:
        return None, None, False
    ref = _temel_ad(dosya_ref)
    if ref:
        es = [o for o in yeni if ref in str(o.get("url") or "")]
        if es:
            return _en_yeni(es), "dosya-url", False
    return _en_yeni(yeni), "en-yeni", len(yeni) > 1


def _is_durumu(o):
    st = _norm(o.get("status") if o.get("status") is not None else o.get("durum"))
    pr = _sayi(o.get("progress"))
    if st == "tamamlandi":
        return "bitti" if (pr is None or pr >= 100) else "suruyor"
    if st in ("beklemede", "isleniyor"):
        return "suruyor"
    if any(k in st for k in ("hata", "basarisiz", "iptal", "fail", "error")):
        return "basarisiz"
    return "bilinmiyor"


def hatalari_ayir(errors, satir_haritasi=None):
    out = []
    if not isinstance(errors, list):
        return out
    sh = satir_haritasi or {}
    for e in errors:
        if isinstance(e, dict):
            kod = _metin(e.get("barcode_id") or e.get("barcodeId") or e.get("barcode") or e.get("stock_code"))
            m = e.get("errors", e.get("messages", e.get("error")))
            if isinstance(m, str):
                m = [m]
            elif not isinstance(m, list):
                m = [] if m is None else [str(m)]
        else:
            kod, m = "", [str(e)]
        out.append({"stok_kodu": kod, "satir": sh.get(_cf(kod)), "hatalar": [str(x)[:300] for x in m[:5]]})
    return out


def is_ozet(o, tam=False, satir_haritasi=None):
    hatalar = hatalari_ayir(o.get("errors"), satir_haritasi)
    c = {"id": o.get("id"), "ad": gizle(o.get("name")), "durum": gizle(o.get("status")), "ilerleme": o.get("progress"),
         "olusma": gizle(o.get("created_at")), "dosya": _temel_ad(o.get("url")) or gizle(o.get("url")),
         "hata_sayisi": len(hatalar)}
    if tam:
        c["hatali_satirlar"] = hatalar[:HATALI_SATIR_UST]
        if len(hatalar) > HATALI_SATIR_UST:
            c["hatali_satirlar_kirpildi"] = len(hatalar) - HATALI_SATIR_UST
    return c


def _satir_haritasi(kayitlar):
    h = {}
    for k in kayitlar:
        if k["kod"]:
            h.setdefault(_cf(k["kod"]), k["satir"])
    for k in kayitlar:
        if k["ean"]:
            h.setdefault(_cf(k["ean"]), k["satir"])
    return h


def _id_ara(id_, ilk_ogeler):

    for o in ilk_ogeler:
        if str(o.get("id")) == str(id_):
            return o, None
    for sayfa in (2, 3):
        if len(ilk_ogeler) < 10:
            break
        k = kuyruk_oku(sayfa=sayfa)
        if not k["ok"]:
            return None, k["neden"]
        for o in k["ogeler"]:
            if str(o.get("id")) == str(id_):
                return o, None
        if len(k["ogeler"]) < 10:
            break
    return None, None


def yokla(once, dosya_ref, import_id, bekle_sn):

    t0 = _saat()
    hedef = None if import_id is None else str(import_id)
    son, yontem, belirsiz, ardisik, neden = None, None, False, 0, ""
    while True:
        k = kuyruk_oku(1, 10)
        if k["ok"]:
            ardisik = 0
            item = None
            if hedef is not None:
                item, ek = _id_ara(hedef, k["ogeler"])
                if ek:
                    neden = ek
                if item is None:
                    aday, yon, _ = is_sec(k["ogeler"], once["idler"], dosya_ref, None)
                    if aday is not None and yon == "dosya-url":
                        item, yontem, hedef = aday, yon, str(aday.get("id"))
            else:
                item, yontem, belirsiz = is_sec(k["ogeler"], once["idler"], dosya_ref, None)
                if item is not None:
                    hedef = str(item.get("id"))
            if item is not None:
                son = item
                if _is_durumu(item) in ("bitti", "basarisiz"):
                    break
        else:
            ardisik += 1
            neden = k["neden"]
            if ardisik >= 3:
                break
        if _saat() - t0 >= bekle_sn:
            break
        _uyku(YOKLAMA_ARALIK)
    return {"is": son, "hedef_id": hedef, "yontem": yontem, "belirsiz": belirsiz, "neden": neden,
            "gecen_sn": round(_saat() - t0, 1)}


def _dosya_bilgi(yol, ham, dogr=None):
    return {"ad": yol.name, "boyut_bayt": len(ham), "sha256": hashlib.sha256(ham).hexdigest(),
            **({"satir": dogr["satir_sayisi"]} if dogr else {})}


def _engeller(kars, onb, a, sha):

    n = []
    if not a.cakisma_izin:
        if onb["durum"] != "ok":
            n.append(f"Yerel ürün önbelleği kullanılamıyor ({onb['durum']}): çakışma denetimi yapılamadı. "
                     "Önbelleği tazeleyin ya da risk üstlenerek --cakisma-izin verin.")
        else:
            if kars["cakisma"]:
                n.append(f"{len(kars['cakisma'])} satır canlıdaki başka bir ürünle ÇAKIŞIYOR (EAN/stok kodu eşleşmesi tutarsız).")
            if kars["guncellenecek"]:
                n.append(f"{len(kars['guncellenecek'])} satırın stok kodu canlıda ZATEN VAR: yeni ürün olmaz, mevcut ürünün "
                         "üzerine YAZAR (ad/fiyat/stok/görsel).")
            if n:
                n.append("Bilerek yüklemek için --cakisma-izin verin; aksi halde bu satırları dosyadan çıkarın.")


    if onb["durum"] == "ok" and onb.get("eksik") and not getattr(a, "onbellek_yas_izin", False):
        n.append("Yerel ürün önbelleği YARIM çekilmiş (sayfalama hata/429 ile kesildi): çakışma denetimi eksik listeyle yapılamaz. "
                 "Önbelleği yeniden çekin (src.ptt_entegrasyon.urunler(force=True)).")
    if onb["durum"] == "ok" and not getattr(a, "onbellek_yas_izin", False):
        yas = onb.get("yas_gun")
        if yas is None:
            n.append("Yerel ürün önbelleğinin yaşı belirlenemedi: çakışma denetiminin güncel olduğu doğrulanamıyor. "
                     "Önbelleği yenileyin (src.ptt_entegrasyon.urunler(force=True)) ya da --onbellek-yas-izin verin.")
        elif yas > ONBELLEK_ESKI_GUN:
            n.append(f"Yerel ürün önbelleği {yas:g} gün eski (> {ONBELLEK_ESKI_GUN} gün): canlıda sonradan oluşan ürünler "
                     "görünmez; canlıda zaten var olan stok kodu 'yeni' sanılıp mevcut ürünün ÜZERİNE YAZILABİLİR. "
                     "Önbelleği yenileyin (src.ptt_entegrasyon.urunler(force=True) / Kokpit PTT ürün kartında yenile) "
                     "ve yeniden deneyin; bilerek aşmak için --onbellek-yas-izin verin.")
    if not a.tekrar_izin:
        _, _, okunamadi = iz_oku()
        if okunamadi:
            n.append(f"İz defteri okunamıyor ({okunamadi}): aynı dosyanın önceden gönderilip gönderilmediği doğrulanamadı. "
                     "Dosya erişimini düzeltin ya da --tekrar-izin verin.")
        o = onceki_gonderim(sha)
        if o:
            n.append(f"Aynı dosya (SHA-256) daha önce gönderilmiş: iz_no={o.get('iz_no')}, yukleme_id={o.get('yukleme_id')}, "
                     f"aşama={o.get('asama')}. Önce --sonuc ile bakın; yine de göndermek için --tekrar-izin verin.")
    return n


def _gor_ozet(ogeler):
    return [is_ozet(o) for o in ogeler[:10]]


_SKU_ANAHTARLARI = {"merchantsku", "stockcode", "sku", "barcodeid", "saticistokkodu", "urunkodu"}
_LISTE_ANAHTARLARI = ("items", "products", "rows", "list", "content", "records", "results", "data")


def _ornek_kodlar(kayitlar, ust=GERI_OKU_UST):

    kodlar = list(dict.fromkeys(k["kod"] for k in kayitlar if k.get("kod")))
    if len(kodlar) <= ust:
        return kodlar
    adim = (len(kodlar) - 1) / (ust - 1)
    return [kodlar[i] for i in sorted({round(j * adim) for j in range(ust)})]


def _sku_var(o, kod_cf, derinlik=0):

    if derinlik > 6:
        return False
    if isinstance(o, dict):
        for k, v in o.items():
            if re.sub(r"[^a-z0-9]", "", _norm(k)) in _SKU_ANAHTARLARI and isinstance(v, (str, int)) \
                    and not isinstance(v, bool) and _cf(v) == kod_cf:
                return True
        return any(_sku_var(v, kod_cf, derinlik + 1) for v in o.values() if isinstance(v, (dict, list)))
    if isinstance(o, list):
        return any(_sku_var(v, kod_cf, derinlik + 1) for v in o[:200])
    return False


def _liste_alani_var(o, derinlik=0):

    if isinstance(o, list):
        return True
    if isinstance(o, dict) and derinlik < 3:
        for k in _LISTE_ANAHTARLARI:
            v = o.get(k)
            if isinstance(v, list) or (isinstance(v, dict) and _liste_alani_var(v, derinlik + 1)):
                return True
    return False


def geri_oku(kodlar):

    kodlar = list(kodlar or [])
    if not kodlar:
        return {"durum": "yapilmadi", "sorgulanan": 0, "bulunan": 0, "bulunmayan": [], "neden": "kod listesi yok"}
    r = calistir({"bff": BFF, "mod": "geri_oku", "kodlar": kodlar, "ara_ms": GERI_OKU_ARA_MS})
    if not isinstance(r, dict) or r.get("hata"):
        neden = str(r.get("hata", "yanıt yok"))[:200] if isinstance(r, dict) else "tarayıcıdan yanıt gelmedi"
        return {"durum": "yapilamadi", "sorgulanan": 0, "bulunan": 0, "bulunmayan": kodlar[:ORNEK_UST], "neden": neden}
    okumalar = r.get("okumalar") if isinstance(r.get("okumalar"), list) else []
    bulunan, yok, yorumsuz, hatali, ilk_sekil = [], [], [], [], None
    for o in okumalar:
        kod = str(o.get("kod", "")) if isinstance(o, dict) else ""
        if not isinstance(o, dict) or o.get("durum") != 200:
            hatali.append(kod)
            continue
        g = o.get("govde")
        if _sku_var(g, _cf(kod)):
            bulunan.append(kod)
        elif _liste_alani_var(g):
            yok.append(kod)
        else:
            yorumsuz.append(kod)
        if ilk_sekil is None and not _sku_var(g, _cf(kod)):
            ilk_sekil = _sekil(g)
    sorgulanmayan = [k for k in kodlar if k not in {str(o.get("kod")) for o in okumalar if isinstance(o, dict)}]
    ozet = {"sorgulanan": len(okumalar), "bulunan": len(bulunan), "bulunmayan": (yok + yorumsuz + hatali + sorgulanmayan)[:ORNEK_UST]}
    if ilk_sekil is not None:
        ozet["yanit_sekli"] = ilk_sekil
    if yok:
        ozet.update(durum="eksik", neden=f"{len(yok)} örnek stok kodu katalogda bulunamadı (dizinleme gecikmesi olabilir)")
    elif yorumsuz:
        ozet.update(durum="yorumlanamadi", neden="katalog yanıtı beklenen biçimde değil (ürün listesi/merchantSku yok)")
    elif hatali or sorgulanmayan:
        ozet.update(durum="yapilamadi", neden=f"{len(hatali) + len(sorgulanmayan)} sorgu tamamlanamadı (HTTP hatası/hız sınırı)")
    else:
        ozet["durum"] = "dogrulandi"
    return ozet


def _iz_kodlari(yid, kayitlar):

    nolar = {k.get("iz_no") for k in kayitlar if k.get("iz_no") and str(k.get("yukleme_id")) == str(yid)}
    for k in kayitlar:
        if k.get("iz_no") in nolar and isinstance(k.get("kodlar_ornek"), list):
            return [str(x) for x in k["kodlar_ornek"]]
    return []


def _geri_okuma_hatasi(gk):
    return {"dogrulandi": "", "eksik": "Katalogda bulunamayan örnek stok kodları var",
            "yorumlanamadi": "Katalog geri okuması yorumlanamadı", "yapilamadi": "Katalog geri okuması tamamlanamadı",
            "yapilmadi": "Katalog geri okuması yapılmadı"}.get(gk["durum"], "Katalog geri okuması doğrulanamadı")


def akis_kuru(a, yol, ham, dogr, kars, onb):
    sha = hashlib.sha256(ham).hexdigest()
    sonuc = {"dosya": _dosya_bilgi(yol, ham, dogr), "dogrulama": {"hata": 0, "uyarilar": dogr["uyarilar"],
                                                                 "marka_denetimi": dogr["marka_denetimi"]},
             "karsilastirma": _kars_ozet(kars, onb), "uygula_engelleri": _engeller(kars, onb, a, sha)}
    if a.cevrimdisi:
        sonuc["ag"] = "atlandı (--cevrimdisi)"
        return _cikti("kuru", f"Çevrimdışı doğrulama tamam: {dogr['satir_sayisi']} satır, hata yok. Hiçbir istek atılmadı.", sonuc)
    k = kuyruk_oku(1, 10, mod="kuru")
    if not k["ok"]:
        sonuc["ag"] = "başarısız"
        return _cikti("hata", "Dosya doğrulandı ama PTT yetki/kuyruk okuması başarısız.", sonuc,
                      hata=k["neden"])
    sonuc["ag"] = "tamam"
    sonuc["yetki"] = "tamam"
    sonuc["kuyruk"] = {"toplam": k["toplam"], "son_isler": _gor_ozet(k["ogeler"])}
    eng = sonuc["uygula_engelleri"]
    oz = sonuc["karsilastirma"]
    mesaj = (f"KURU: {dogr['satir_sayisi']} satır doğrulandı, PTT oturumu ve kuyruk okundu; hiçbir şey yüklenmedi. "
             + (f"Oluşturulacak {oz['olusturulacak']}, güncellenecek {oz['guncellenecek']}, çakışma {oz['cakisma']}."
                if onb["durum"] == "ok" else "Önbellek yok/bozuk: çakışma denetimi yapılamadı."))
    if eng:
        mesaj += " --uygula şu an DURDURULUR (uygula_engelleri'ne bakın)."
    return _cikti("kuru", mesaj, sonuc)


def _import_id(govde):
    d = govde.get("data") if isinstance(govde, dict) else None
    for kaynak in (d, govde):
        if isinstance(kaynak, dict):
            for k in ("id", "queue_id", "queueId", "job_id", "jobId", "process_id"):
                v = kaynak.get(k)
                if isinstance(v, (str, int)) and not isinstance(v, bool) and str(v):
                    return str(v)
    return None


def _http_ok(d):
    return isinstance(d, int) and 200 <= d < 300


def adim1(yol, ham):

    r = calistir({"bff": BFF, "mod": "yukle1", "ad": yol.name, "b64": base64.b64encode(ham).decode()})
    if not isinstance(r, dict) or r.get("hata"):
        neden = str((r or {}).get("hata", "yanıt yok")) if isinstance(r, dict) else "tarayıcıdan yanıt gelmedi"
        return _cikti("hata", "Adım 1 (products/files) başarısız; hiçbir ürün oluşmadı.", {"adim": "yukle-1"},
                      hata=neden + " Oturumu/Chrome'u kontrol edip yeniden deneyin."), None
    g = r.get("govde")
    d = g.get("data") if isinstance(g, dict) and isinstance(g.get("data"), dict) else (g if isinstance(g, dict) else {})
    ref, tip = d.get("file"), d.get("type")
    bilgi = {"http": r.get("durum"), "file": gizle(ref), "type": gizle(tip), "yanit_sekli": _sekil(g),
             "yanit": gizle(g), "yetki_tekrari": gizle(r.get("iz"))}
    if not _http_ok(r.get("durum")) or not isinstance(ref, str) or not ref:
        return _cikti("hata", "Adım 1 (products/files) beklenen yanıtı vermedi; hiçbir ürün oluşmadı.",
                      {"adim": "yukle-1", "yukle_1": bilgi},
                      hata=f"HTTP {r.get('durum')}; data.file dönmedi. Yanıt şeklini (yanit_sekli) not edip dosya boyutu/biçimini kontrol edin."), None
    bilgi["_ref"], bilgi["_tip"] = ref, tip
    return None, bilgi


def akis_yukle1(a, yol, ham, dogr, kars, onb):
    sha = hashlib.sha256(ham).hexdigest()
    ref_kuru = kuyruk_oku(1, 10, mod="kuru")
    if not ref_kuru["ok"]:
        return _cikti("hata", "PTT yetki/kuyruk okuması başarısız; dosya yüklenmedi.", {"dosya": _dosya_bilgi(yol, ham, dogr)},
                      hata=ref_kuru["neden"])
    iz_no = uuid.uuid4().hex[:12]
    hata, bilgi = adim1(yol, ham)
    if hata:
        return hata
    uyar = []
    try:
        iz_ekle({"iz_no": iz_no, "asama": "yukle-1", "sha256": sha, "dosya": yol.name, "dosya_ref": gizle(bilgi["_ref"])})
    except OSError as e:
        uyar.append(f"İz defterine yazılamadı ({type(e).__name__}); yetim dosya kaydı yalnız bu çıktıda.")
    bilgi.pop("_ref"), bilgi.pop("_tip")
    sonuc = {"dosya": _dosya_bilgi(yol, ham, dogr), "yukle_1": bilgi,
             "iz": {"iz_no": iz_no, "dosya_sha256": sha}, "karsilastirma": _kars_ozet(kars, onb),
             "dogrulama_uyarilari": dogr["uyarilar"], "uyarilar": uyar}
    return _cikti("ok", "Adım 1 tamam: dosya PTT'ye yüklendi (products/files); ÜRÜN OLUŞMADI, import çağrılmadı. "
                        "Yanıt şekli kaydedildi.", sonuc)


def akis_uygula(a, yol, ham, dogr, kars, onb):
    sha = hashlib.sha256(ham).hexdigest()
    dosya = _dosya_bilgi(yol, ham, dogr)
    eng = _engeller(kars, onb, a, sha)
    ozet = _kars_ozet(kars, onb)
    if eng:
        return _cikti("hata", "Yükleme DURDURULDU (hiçbir istek atılmadı).",
                      {"dosya": dosya, "karsilastirma": ozet, "uygula_engelleri": eng},
                      hata=" ".join(eng))

    k0 = kuyruk_oku(1, 10, mod="kuru")
    if not k0["ok"]:
        return _cikti("hata", "PTT yetki/kuyruk okuması başarısız; yükleme yapılmadı.",
                      {"dosya": dosya, "karsilastirma": ozet}, hata=k0["neden"])
    once = once_ozet(k0["ogeler"], k0["toplam"])
    iz_no = uuid.uuid4().hex[:12]
    iz = {"iz_no": iz_no, "dosya_sha256": sha, "onceki_en_yeni_id": once["en_yeni_id"], "onceki_toplam": once["toplam"]}

    hata, bilgi = adim1(yol, ham)
    if hata:
        hata["sonuc"]["dosya"] = dosya
        return hata
    ref, tip = bilgi.pop("_ref"), bilgi.pop("_tip")
    iz["yukle_dosya"] = gizle(ref)
    kodlar_ornek = _ornek_kodlar(dogr["kayitlar"])
    try:
        iz_ekle({"iz_no": iz_no, "asama": "yukle-1", "sha256": sha, "dosya": yol.name, "dosya_ref": gizle(ref),
                 "once_en_yeni_id": once["en_yeni_id"]})
        iz_ekle({"iz_no": iz_no, "asama": "import-basliyor", "sha256": sha, "dosya": yol.name, "dosya_ref": gizle(ref),
                 "once_en_yeni_id": once["en_yeni_id"], "kodlar_ornek": kodlar_ornek})
    except OSError as e:
        return _cikti("hata", "İz defterine yazılamadı; ürün oluşturma BAŞLATILMADI (yalnız adım 1 yapıldı).",
                      {"dosya": dosya, "yukle_1": bilgi, "iz": iz},
                      hata=f"{type(e).__name__}: iz defteri yazılabilir olmalı ({_gorece(IZ_YOL)}). Düzeltip yeniden --uygula verin.")

    _GONDERIM["d"] = None
    r = calistir({"bff": BFF, "mod": "import", "file": ref, "type": tip})
    uyar = list(ozet["uyarilar"])
    belirsiz_hata = None
    if not isinstance(r, dict) or r.get("hata"):
        neden = str((r or {}).get("hata", "yanıt yok")) if isinstance(r, dict) else "tarayıcıdan yanıt gelmedi"
        if isinstance(r, dict) and r.get("belirsiz"):
            belirsiz_hata = neden
        else:
            _GONDERIM["d"] = False
            _iz_son(iz_no, sha, yol, "import-reddedildi", None, neden)
            return _cikti("hata", "Adım 2 (import) PTT'ye ulaşmadı; ürün oluşmadı.",
                          {"dosya": dosya, "yukle_1": bilgi, "iz": iz},
                          hata=neden + " Düzelince aynı komutu yeniden verebilirsiniz (iz: import gönderilmedi).")
    else:
        http, g = r.get("durum"), r.get("govde")
        if isinstance(http, int) and 400 <= http < 500 and http != 408:
            _GONDERIM["d"] = False
            _iz_son(iz_no, sha, yol, "import-reddedildi", None, f"HTTP {http}")
            return _cikti("hata", f"Adım 2 (import) PTT tarafından reddedildi (HTTP {http}); ürün oluşmadı.",
                          {"dosya": dosya, "yukle_1": bilgi, "iz": iz, "ice_aktar": {"http": http, "yanit": gizle(g)}},
                          hata=f"HTTP {http}: yanıt gövdesine (ice_aktar.yanit) bakın; sorunu giderip yeniden deneyebilirsiniz.")
        if not _http_ok(http) or (isinstance(g, dict) and g.get("success") is False):
            belirsiz_hata = f"import yanıtı HTTP {http}" + (" (success=false)" if isinstance(g, dict) and g.get("success") is False else "")
    if belirsiz_hata:
        _iz_son(iz_no, sha, yol, "import-gonderildi", None, "belirsiz: " + belirsiz_hata)
        return _cikti("hata", "Adım 2 (import) sonucu BELİRSİZ: iş kuyruğa alınmış olabilir.",
                      {"dosya": dosya, "yukle_1": bilgi, "iz": iz, "ice_aktar": {"http": (r or {}).get("durum") if isinstance(r, dict) else None,
                                                                                  "yanit": gizle((r or {}).get("govde")) if isinstance(r, dict) else None}},
                      hata=belirsiz_hata + ". ASLA aynı dosyayı tekrar göndermeyin: önce --sonuc ile kuyruğa bakın "
                           "(--tekrar-izin olmadan betik de engeller).")
    imp_id = _import_id(r.get("govde"))
    _GONDERIM["d"] = True
    ice = {"http": r.get("durum"), "yanit": gizle(r.get("govde")), "yetki_tekrari": gizle(r.get("iz"))}
    _iz_son(iz_no, sha, yol, "import-gonderildi", imp_id, "")

    y = yokla(once, ref, imp_id, a.bekle)
    sh = _satir_haritasi(dogr["kayitlar"])
    sonuc = {"dosya": dosya, "yukle_1": bilgi, "ice_aktar": ice, "iz": iz, "karsilastirma": ozet,
             "dogrulama_uyarilari": dogr["uyarilar"],
             "yoklama": {"gecen_sn": y["gecen_sn"], "bulma_yontemi": y["yontem"]}, "uyarilar": uyar}
    if y["belirsiz"]:
        uyar.append("Kuyrukta birden fazla yeni iş göründü (başka yükleme olabilir); en yeni/eşleşen seçildi: yukleme_id'yi doğrulayın.")
    item = y["is"]
    if item is None:
        return _cikti("bekliyor", "Dosya import'a iletildi ama kuyrukta işimiz henüz görünmedi/izlenemedi.", sonuc,
                      hata="Yoklama bitti: " + (y["neden"] or "iş görünmedi") + ". AYNI DOSYAYI TEKRAR GÖNDERMEYİN; "
                           "birkaç dakika sonra --sonuc ile kuyruğa bakın (dosya_sha256 iz defterinde).")
    yid = item.get("id")
    durum = _is_durumu(item)
    toplam = dogr["satir_sayisi"]
    oz = is_ozet(item, tam=True, satir_haritasi=sh)
    sonuc["is"] = oz
    try:
        iz_ekle({"iz_no": iz_no, "asama": "sonuc", "sha256": sha, "dosya": yol.name, "yukleme_id": yid,
                 "durum": gizle(item.get("status")), "hata_sayisi": oz["hata_sayisi"]})
    except OSError as e:
        uyar.append(f"Son durum iz defterine yazılamadı ({type(e).__name__}).")
    if durum == "bitti":
        h = oz["hata_sayisi"]
        if h == 0:
            gk = geri_oku(kodlar_ornek)
            sonuc["geri_okuma"] = gk
            if gk["durum"] == "dogrulandi":
                return _cikti("ok", f"Tamamlandı: {toplam} satır PTT'ye yüklendi, iş #{yid} hatasız bitti; "
                                    f"{gk['bulunan']}/{gk['sorgulanan']} örnek stok kodu katalogda geri okundu (merchantSku).",
                              sonuc, yukleme_id=yid)
            return _cikti("bekliyor", f"İş #{yid} kuyrukta hatasız TAMAMLANDI ama ürünler katalogda DOĞRULANAMADI "
                                      f"({gk['durum']}: {gk.get('neden', '')}); sonuç doğrulanana dek ok sayılmaz.",
                          sonuc, yukleme_id=yid,
                          hata=f"{_geri_okuma_hatasi(gk)}. AYNI DOSYAYI TEKRAR GÖNDERMEYİN; birkaç dakika sonra --sonuc --id {yid} ile "
                               "yeniden doğrulayın ya da panelde Ürünler listesinden stok kodlarına bakın.")
        sonuc["basarili_tahmini"] = max(0, toplam - h)
        return _cikti("hata", f"İş #{yid} tamamlandı ama {h}/{toplam} satır hatalı.", sonuc, yukleme_id=yid,
                      hata="Hatalı stok kodlarını (hatali_satirlar) düzeltip YALNIZ onları yeni dosyayla yükleyin; dosyayı olduğu "
                           "gibi tekrar göndermeyin (başarılı satırlar güncelleme olarak üzerine yazılır).")
    if durum == "basarisiz":
        return _cikti("hata", f"İş #{yid} başarısız durumda ({gizle(item.get('status'))}).", sonuc, yukleme_id=yid,
                      hata="Kuyruk hata bildirdi: ayrıntı için panelde İşlem Geçmişi'ne bakın; ürünler oluşmuş olabilir, dosyayı tekrar göndermeyin.")
    return _cikti("bekliyor", f"İş #{yid} henüz bitmedi ({gizle(item.get('status'))}, %{item.get('progress')}); {a.bekle:g} sn beklendi.",
                  sonuc, yukleme_id=yid,
                  hata="Süre doldu. AYNI DOSYAYI TEKRAR GÖNDERMEYİN; iş sürüyor: " + f"--sonuc --id {yid}" + " ile izleyin.")


def _iz_son(iz_no, sha, yol, asama, yid, not_):
    try:
        iz_ekle({"iz_no": iz_no, "asama": asama, "sha256": sha, "dosya": yol.name, "yukleme_id": yid, "not": _sir_temizle(str(not_))})
    except OSError:
        sys.stderr.write("UYARI: iz defterine yazılamadı: " + asama + "\n")


def akis_sonuc(a):
    _GONDERIM["d"] = None if a.id is not None else False
    k = kuyruk_oku(1, 10)
    if not k["ok"]:
        return _cikti("hata", "Kuyruk okunamadı.", {}, hata=k["neden"])
    sh, uyar, dosya_kayit = {}, [], []
    if a.dosya:
        yol = Path(a.dosya)
        n = on_kontrol(yol)
        if n:
            uyar.append("Dosya satır eşlemesi atlandı: " + n[0])
        else:
            try:
                dosya_kayit = dosya_dogrula(yol)["kayitlar"]
                sh = _satir_haritasi(dosya_kayit)
            except DosyaHatasi as e:
                uyar.append("Dosya satır eşlemesi atlandı: " + e.neden)
    kayit, bozuk, okunamadi = iz_oku()
    if okunamadi:
        uyar.append("İz defteri okunamadı: " + okunamadi)
    iz_son = [{x: y for x, y in k_.items() if x in ("zaman", "iz_no", "asama", "dosya", "yukleme_id")} for k_ in kayit[-5:]]
    sonuc = {"kuyruk_toplam": k["toplam"], "iz_defteri_son": iz_son, "uyarilar": uyar}
    if bozuk:
        uyar.append(f"İz defterinde {bozuk} bozuk satır var.")
    if a.id is not None:
        item, ek = _id_ara(a.id, k["ogeler"])
        if item is None:
            return _cikti("hata", f"İş #{a.id} son kuyruk sayfalarında bulunamadı.", sonuc,
                          hata=(ek or "Kimlik yanlış ya da iş çok eski") + "; panelde İşlem Geçmişi'ne bakın.")
        _GONDERIM["d"] = True
        oz = is_ozet(item, tam=True, satir_haritasi=sh)
        sonuc["is"] = oz
        d = _is_durumu(item)
        msg = f"İş #{oz['id']}: {oz['durum']} %{oz['ilerleme']}, {oz['hata_sayisi']} hatalı satır."
        durum = "ok" if d == "bitti" and oz["hata_sayisi"] == 0 else ("bekliyor" if d in ("suruyor", "bilinmiyor") else "hata")
        hata = None
        if durum == "ok":
            kodlar = _ornek_kodlar(dosya_kayit) if dosya_kayit else _iz_kodlari(oz["id"], kayit)
            gk = geri_oku(kodlar)
            sonuc["geri_okuma"] = gk
            if gk["durum"] == "dogrulandi":
                msg += f" {gk['bulunan']}/{gk['sorgulanan']} örnek stok kodu katalogda geri okundu (merchantSku)."
            elif gk["durum"] == "yapilmadi":
                msg += " Ürün geri okuması yapılmadı (kod listesi yok: dosya verin); sonuç kuyruğa dayanır."
            else:
                durum = "bekliyor"
                msg += f" Kuyruk tamam ama ürünler katalogda DOĞRULANAMADI ({gk['durum']}: {gk.get('neden', '')})."
                hata = _geri_okuma_hatasi(gk) + ". AYNI DOSYAYI TEKRAR GÖNDERMEYİN; birkaç dakika sonra yeniden sorgulayın."
        return _cikti(durum, msg, sonuc, yukleme_id=oz["id"], hata=hata)
    sonuc["son_isler"] = [is_ozet(o, satir_haritasi=sh) for o in k["ogeler"][:10]]
    return _cikti("ok", f"Kuyruk okundu: son {len(sonuc['son_isler'])} iş (toplam {k['toplam']}).", sonuc)


class _TrBicim(argparse.RawDescriptionHelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        return super().add_usage(usage, actions, groups, prefix="kullanım: ")


class _Ayristirici(argparse.ArgumentParser):
    def error(self, message):
        _yaz(_cikti("hata", "Argüman hatası.", {}, hata=message + " (kullanım için --help)"))
        sys.exit(2)


def _ayristirici():
    ap = _Ayristirici(prog="ptt_urun_yukle.py", add_help=False,
                      usage="ptt_urun_yukle.py [dosya.xlsx] [--cevrimdisi | --yukle-1 | --uygula | --sonuc [--id N]] [seçenekler]",
                      description=("PTT AVM Toplu Ürün Yükle ile YENİ ÜRÜN oluşturur (kategori şablonundan doldurulmuş .xlsx). "
                                   "Varsayılan DRY-RUN: yan etkisiz doğrulama + yetki/kuyruk okuma; gerçek oluşturma yalnız --uygula ile. "
                                   "Panel sekmesi açık Chrome (CDP 9222) gerekir; çıktı tek JSON."),
                      formatter_class=_TrBicim,
                      epilog=("Örnek:\n  python -X utf8 scripts/ptt_urun_yukle.py dosya.xlsx            (kuru)\n"
                              "  python -X utf8 scripts/ptt_urun_yukle.py dosya.xlsx --yukle-1  (yalnız adım 1)\n"
                              "  python -X utf8 scripts/ptt_urun_yukle.py dosya.xlsx --uygula   (gerçek)\n"
                              "  python -X utf8 scripts/ptt_urun_yukle.py --sonuc --id 123      (iş sonucu)\n"
                              "Çıkış kodu: 0 başarı/kuru/bekliyor, 1 çalışma hatası, 2 argüman ya da dosya/içerik hatası."))
    g1 = ap.add_argument_group("dosya")
    g1.add_argument("dosya", nargs="?", help="doldurulmuş PTT kategori şablonu (.xlsx, en çok 5 MB)")
    g2 = ap.add_argument_group("kip")
    g2.add_argument("--uygula", action="store_true", help="GERÇEK yükleme: adım 1 + adım 2 (ürünler oluşur), iş bitene dek yoklar")
    g2.add_argument("--yukle-1", dest="yukle_1", action="store_true",
                    help="yalnız adım 1 (products/files): ürün OLUŞMAZ, yanıt şekli kaydedilir")
    g2.add_argument("--cevrimdisi", action="store_true", help="yalnız çevrimdışı doğrulama ve önbellek karşılaştırması (ağ yok)")
    g2.add_argument("--sonuc", action="store_true", help="kuyruk geçmişini oku (dosya verilirse hatalı satır numaralarıyla)")
    g2.add_argument("--id", default=None, help="--sonuc ile: bu iş kimliğinin ayrıntısı ve hatalı satırları")
    g3 = ap.add_argument_group("güvenlik")
    g3.add_argument("--cakisma-izin", dest="cakisma_izin", action="store_true",
                    help="canlıda zaten var olan (güncellenecek) / çakışan satırlara ya da eksik önbelleğe rağmen yüklemeye izin ver")
    g3.add_argument("--tekrar-izin", dest="tekrar_izin", action="store_true",
                    help="aynı dosya (SHA-256) daha önce gönderilmiş olsa da yüklemeye izin ver")
    g3.add_argument("--onbellek-yas-izin", dest="onbellek_yas_izin", action="store_true",
                    help=f"yerel ürün önbelleği {ONBELLEK_ESKI_GUN} günden eski olsa da yüklemeye izin ver "
                         "(canlıda zaten var olan ürünün üzerine yazma riski; önce önbelleği yenileyin)")
    g4 = ap.add_argument_group("diğer")
    g4.add_argument("--onbellek", default=None, help="yerel ürün önbelleği yolu (varsayılan data/_ptt_urun_cache.json)")
    g4.add_argument("--bekle", type=float, default=YOKLAMA_UST,
                    help="iş bitişini yoklama süresi, sn (varsayılan 300; 0 = yoklamadan dön)")
    g4.add_argument("-h", "--help", action="help", help="bu yardımı göster ve çık")
    return ap


def main(argv=None):
    _GONDERIM["d"] = False
    try:
        return _main(argv)
    except Exception as e:
        return _bitir(_cikti("hata", f"Beklenmeyen hata: {type(e).__name__}: {str(e)[:200]}", {},
                             hata="Hiçbir yükleme tamamlandı varsayılmasın; --sonuc ile kuyruğa bakın."))


def _main(argv=None):
    ap = _ayristirici()
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
    kipler = [n for n, v in (("--uygula", a.uygula), ("--yukle-1", a.yukle_1), ("--cevrimdisi", a.cevrimdisi), ("--sonuc", a.sonuc)) if v]
    if len(kipler) > 1:
        return _bitir(_cikti("hata", "Argüman hatası.", {}, hata="Şu kipler birlikte kullanılamaz: " + ", ".join(kipler)), 2)
    if a.id is not None and not a.sonuc:
        return _bitir(_cikti("hata", "Argüman hatası.", {}, hata="--id yalnız --sonuc ile kullanılır."), 2)
    if a.bekle < 0:
        return _bitir(_cikti("hata", "Argüman hatası.", {}, hata="--bekle negatif olamaz."), 2)
    if a.sonuc:
        return _bitir(akis_sonuc(a))
    if not a.dosya:
        return _bitir(_cikti("hata", "Argüman hatası.", {}, hata="dosya (.xlsx) gerekli (kuyruk için --sonuc kullanın)."), 2)
    yol = Path(a.dosya)
    n = on_kontrol(yol)
    if n:
        return _bitir(_cikti("hata", "Dosya reddedildi: " + n[0], {"dosya": yol.name}, hata=n[0] + " " + n[1]), 2)
    try:
        dogr = dosya_dogrula(yol)
    except DosyaHatasi as e:
        return _bitir(_cikti("hata", "Dosya ön kontrolü başarısız: " + e.neden, {"dosya": yol.name},
                             hata=e.neden + ". " + e.yapilacak + " Hiçbir istek atılmadı."), 2)
    ham = yol.read_bytes()
    if dogr["hatalar"]:
        toplam = sum(h["adet"] for h in dogr["hatalar"])
        return _bitir(_cikti("hata", f"Dosya ön kontrolü başarısız: {toplam} hata ({len(dogr['hatalar'])} kural).",
                             {"dosya": _dosya_bilgi(yol, ham, dogr), "dogrulama": {"hatalar": dogr["hatalar"], "uyarilar": dogr["uyarilar"]}},
                             hata="Hataları düzeltip yeniden çalıştırın; hiçbir istek atılmadı."), 2)
    onb = onbellek_yukle(a.onbellek)
    kars = karsilastir(dogr["kayitlar"], onb)
    if a.uygula:
        c = akis_uygula(a, yol, ham, dogr, kars, onb)
    elif a.yukle_1:
        c = akis_yukle1(a, yol, ham, dogr, kars, onb)
    else:
        c = akis_kuru(a, yol, ham, dogr, kars, onb)
    return _bitir(c)


if __name__ == "__main__":
    sys.exit(main())
