#!/usr/bin/env python3


from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

CDP = "http://127.0.0.1:9222"
PANEL_ONEK = "https://so.n11.com"

API = "/api/product-command/batches"
YOL_OTURUM = "/api/seller-status"
YOL_ONAY_DURUMU = "/api/seller-documents/check-approval-statuses"
YOL_TESLIMAT = "/api/endpoint-shipment/"
YOL_AYARLAR = "/api/seller-dashboard-query/configs"
YOL_YUKLE = API + "/product-excel-create/upload"
YOL_GECMIS_KISA = API + "/upload-history?page=0&size=5&type=CREATE"
YOL_GECMIS = API + "/upload-history?page=0&size=10&type=CREATE"
AYAR_ANAHTARI = "seller.office.new.bulk.product.management.show.enable"
ONAY_ANAHTARLARI = ("hobimDocumentApproved", "validSeller", "sppApproved")

AZAMI_BAYT = 15 * 1024 * 1024
SATIR_ONERISI = 500
SABLON_SAYFASI = "Toplu Ürün Ekle"
GUNLUK_VARSAYILAN = Path(__file__).resolve().parents[1] / "data" / "n11_urun_yukle_gunlugu.jsonl"


CEKIRDEK_BASLIK = ["Stok Kodu", "Model Kodu", "Marka", "Kategori", "Para Birimi", "Ürün Adı", "Ürün Açıklaması",
                   "Piyasa Satış Fiyatı (KDV Dahil)", "N11 Satış Fiyatı (KDV Dahil)", "Stok", "KDV Oranı", "Görsel 1",
                   "Hazırlık Süresi", "Teslimat Şablonu İsmi"]
EK_BASLIK = ["Görsel %d" % i for i in range(2, 13)] + ["Katalog ID", "Barkod (GTIN,EAN)", "Maksimum Satış Adedi"]

DURUM_BEKLIYOR = {"WAITING", "PROCESSING", "IN_QUEUE"}
DURUM_BITTI = {"PROCESSED", "FINISHED_SUCCESS"}
DURUM_RED = {"REJECT", "FINISHED_FAIL"}
GECMIS_ALANLARI = ("taskId", "taskBatchId", "taskSourceFile", "uploadDate", "totalCount", "successfulCount",
                   "warningCount", "failedCount", "taskStatus")

KIMLIK_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


JS = r"""async ([mod, arg]) => {
  const SINIR = 2000000, TOP_BAYT = 3000000;
  const guvenli = (u) => typeof u === 'string' && /^\/api\/[A-Za-z0-9_\-\/.?=&%]*$/.test(u) && u.indexOf('..') < 0;
  const oku = async (r, ikili) => {
    const o = {s: r.status, ct: r.headers.get('content-type') || ''};
    if (ikili) {
      const b = new Uint8Array(await r.arrayBuffer());
      o.bayt = b.length;
      if (b.length <= TOP_BAYT) {
        let s = '';
        for (let i = 0; i < b.length; i += 8192) s += String.fromCharCode.apply(null, b.subarray(i, i + 8192));
        o.b64 = btoa(s);
      }
      return o;
    }
    const t = await r.text();
    o.t = t.slice(0, SINIR);
    o.kesik = t.length > SINIR;
    return o;
  };
  const cagir = async (url, init, ikili) => {
    let r = await fetch(url, {credentials: 'include', ...init});
    let yenile = null;


    if ((r.status === 401 || r.status === 403) && String(init.method || 'GET').toUpperCase() === 'GET') {
      const y = await fetch('/api/login/refresh', {method: 'POST', credentials: 'include',
        headers: {Accept: 'application/json', 'Content-Type': 'application/json'}, body: '{}'});
      yenile = y.status;
      if (y.ok) r = await fetch(url, {credentials: 'include', ...init});
    }
    const o = await oku(r, ikili);
    o.yenile = yenile;
    return o;
  };
  try {
    if (mod === 'al') {                                                 // yalnız GET
      const out = [];
      for (const u of arg) {
        if (!guvenli(u)) return {hata: 'güvenli olmayan yol: ' + String(u).slice(0, 80), gonderilmedi: true};
        out.push(await cagir(u, {method: 'GET', headers: {Accept: 'application/json'}}, false));
      }
      return {sonuclar: out};
    }
    if (mod === 'rapor') {                                              // GET, ikili içerik (base64)
      if (!guvenli(arg)) return {hata: 'güvenli olmayan yol', gonderilmedi: true};
      return {sonuc: await cagir(arg, {method: 'GET', headers: {Accept: '*/*'}}, true)};
    }
    if (mod === 'dosya') {                                              // POST multipart: İNCELEME (ürün yaratmaz)
      if (!guvenli(arg.url)) return {hata: 'güvenli olmayan yol', gonderilmedi: true};
      const bayt = Uint8Array.from(atob(arg.b64), c => c.charCodeAt(0));
      const fd = new FormData();
      fd.append('file', new Blob([bayt], {type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}), arg.ad);
      return {sonuc: await cagir(arg.url, {method: 'POST', headers: {Accept: 'application/json'}, body: fd}, false)};
    }
    if (mod === 'onayla') {                                             // POST {}: işi BAŞLATIR (ürün yaratır)
      if (!guvenli(arg)) return {hata: 'güvenli olmayan yol', gonderilmedi: true};
      return {sonuc: await cagir(arg, {method: 'POST',
        headers: {Accept: 'application/json', 'Content-Type': 'application/json'}, body: '{}'}, false)};
    }
    return {hata: 'bilinmeyen kip', gonderilmedi: true};
  } catch (e) {
    return {ag_hatasi: String((e && e.message) || e).slice(0, 200)};
  }
}"""


class ArgumanHatasi(Exception):
    pass


class DosyaHatasi(Exception):


    def __init__(self, neden: str, cozum: str = ""):
        super().__init__(neden)
        self.neden, self.cozum = neden, cozum


class GunlukHatasi(Exception):
    pass


class Durdur(Exception):


    def __init__(self, cikti: dict, kod: int):
        super().__init__(cikti.get("mesaj", ""))
        self.cikti, self.kod = cikti, kod


_GONDERIM: dict = {"d": False}


def _gonderim(d) -> None:
    _GONDERIM["d"] = d


def cikti(durum: str, mesaj: str, yukleme_id=None, sonuc=None, hata=None) -> dict:

    return {"durum": durum, "mesaj": mesaj, "gonderildi": _GONDERIM["d"], "yukleme_id": yukleme_id, "sonuc": sonuc, "hata": hata}


def calistir(arg: list) -> dict:

    try:
        from playwright.sync_api import Error as PlaywrightHata
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        return {"hata": "playwright kurulu değil (%s) — `pip install playwright` gerekir" % e, "gonderilmedi": True}
    with sync_playwright() as p:
        try:
            br = p.chromium.connect_over_cdp(CDP, timeout=15000)
        except PlaywrightHata as e:
            return {"hata": "Chrome CDP 9222'ye bağlanılamadı (%s)" % str(e)[:160], "gonderilmedi": True}
        try:
            sayfa = next((pg for c in br.contexts for pg in c.pages
                          if str(pg.url or "").startswith(PANEL_ONEK) and "/login" not in str(pg.url or "")), None)
            if sayfa is None:
                return {"hata": "açık N11 panel sekmesi yok / giriş ekranında (so.n11.com)", "gonderilmedi": True}
            try:
                return sayfa.evaluate(JS, arg)
            except PlaywrightHata as e:
                return {"ag_hatasi": "tarayıcı istisnası: %s" % str(e)[:200]}
        finally:
            br.close()


def _al(yollar: list) -> list:

    r = calistir(["al", list(yollar)])
    if not isinstance(r, dict):
        raise Durdur(cikti("hata", "Tarayıcıdan beklenmeyen yanıt", hata="yanıt sözlük değil"), 1)
    if r.get("hata"):
        raise Durdur(cikti("hata", "N11 paneline ulaşılamadı", hata="%s. Ne yapılmalı: Chrome'u uzaktan hata ayıklama (9222) ile açıp "
                           "so.n11.com'a giriş yapın." % r["hata"]), 1)
    if r.get("ag_hatasi"):
        raise Durdur(cikti("hata", "N11 okuma isteği ağ/tarayıcı hatasıyla düştü", hata="%s. Ne yapılmalı: bağlantıyı kontrol edip "
                           "tekrar çalıştırın (okuma güvenlidir)." % r["ag_hatasi"]), 1)
    sonuclar = r.get("sonuclar")
    if not isinstance(sonuclar, list) or len(sonuclar) != len(yollar):
        raise Durdur(cikti("hata", "Tarayıcı yanıtı eksik", hata="beklenen %d yanıt" % len(yollar)), 1)
    return sonuclar


def _post(mod: str, arg) -> dict:

    r = calistir([mod, arg])
    if not isinstance(r, dict):
        return {"belirsiz": "tarayıcıdan beklenmeyen yanıt"}
    if r.get("hata"):
        return {"gonderilmedi": str(r["hata"])} if r.get("gonderilmedi") else {"belirsiz": str(r["hata"])}
    if r.get("ag_hatasi"):
        return {"belirsiz": str(r["ag_hatasi"])}
    if isinstance(r.get("sonuc"), dict):
        return {"yanit": r["sonuc"]}
    return {"belirsiz": "yanıt biçimi tanınmadı"}


def _govde(o: dict):

    t = (o or {}).get("t")
    if not isinstance(t, str) or not t.strip():
        return None
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        return None


def _ham(o: dict, n: int = 300) -> str:
    return str((o or {}).get("t") or "")[:n]


_TR = str.maketrans({"İ": "i", "I": "i", "ı": "i", "ç": "c", "Ç": "c", "ğ": "g", "Ğ": "g", "ö": "o", "Ö": "o",
                     "ş": "s", "Ş": "s", "ü": "u", "Ü": "u"})


def _norm(v) -> str:

    if v is None:
        return ""
    return " ".join(str(v).translate(_TR).lower().replace("*", " ").split())


def _bos(v) -> bool:
    return v is None or str(v).strip() == ""


def _gorsel_bos(v) -> bool:

    return _bos(v) or str(v).strip() in ("-", "—")


def _metin(v) -> str:
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _sayi(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).strip().replace("%", "").replace(",", "."))
    except ValueError:
        return None


def dosya_dogrula(yol) -> tuple[dict, bytes]:

    f = Path(str(yol))
    if not f.is_file():
        raise DosyaHatasi("dosya bulunamadı: %s" % f, "Yolu kontrol edin.")
    if f.suffix.lower() != ".xlsx":
        raise DosyaHatasi("yalnız .xlsx kabul edilir (verilen uzantı: %s)" % (f.suffix or "yok"),
                          "N11 kategori şablonunu .xlsx olarak kaydedin (panel .xls/.csv kabul etmez).")
    try:
        boyut = f.stat().st_size
    except OSError as e:
        raise DosyaHatasi("dosya okunamadı (%s)" % type(e).__name__, "Dosyanın açık/kilitli olmadığını ve erişim iznini kontrol edin.")
    if boyut == 0:
        raise DosyaHatasi("dosya boş (0 bayt)", "Doldurulmuş şablonu verin.")
    if boyut > AZAMI_BAYT:
        raise DosyaHatasi("dosya %.1f MB; panel sınırı 15 MB" % (boyut / 1048576),
                          "Dosyayı satır gruplarına bölüp ayrı ayrı yükleyin (öneri: en çok %d satır)." % SATIR_ONERISI)
    try:
        ham = f.read_bytes()
    except OSError as e:
        raise DosyaHatasi("dosya okunamadı (%s)" % type(e).__name__, "Dosyanın Excel'de açık/kilitli olmadığını ve erişim iznini kontrol edin.")
    if len(ham) > AZAMI_BAYT or not ham:
        raise DosyaHatasi("dosya okunurken boyutu değişti (%d bayt)" % len(ham), "Dosyayı kapatıp yeniden deneyin.")
    try:
        from openpyxl import load_workbook
    except ImportError as e:
        raise DosyaHatasi("openpyxl kurulu değil (%s)" % e, "`pip install openpyxl`")
    try:
        wb = load_workbook(io.BytesIO(ham), read_only=True, data_only=True)
    except Exception as e:
        raise DosyaHatasi("Excel dosyası açılamadı (%s) — bozuk ya da gerçek .xlsx değil" % type(e).__name__,
                          "Dosyayı Excel'de açıp .xlsx olarak yeniden kaydedin.")
    try:
        ad = next((s for s in wb.sheetnames if _norm(s) == _norm(SABLON_SAYFASI)), None)
        if ad is None:
            raise DosyaHatasi("'%s' sayfası yok (sayfalar: %s)" % (SABLON_SAYFASI, ", ".join(wb.sheetnames)[:200]),
                              "Bu bir N11 'Toplu Ürün Ekle' kategori şablonu değil; panelden kategori şablonunu indirip doldurun.")
        ws = wb[ad]
        if hasattr(ws, "reset_dimensions"):
            ws.reset_dimensions()
        bilgi = _sayfa_incele(ws)
    finally:
        wb.close()
    bilgi.update({"ad": _yukleme_adi(f), "bayt": len(ham), "sha256": hashlib.sha256(ham).hexdigest()})
    return bilgi, ham


def _yukleme_adi(f: Path) -> str:

    return f.stem + ".xlsx"


def _mor_dolgu(c) -> bool:

    dolgu = getattr(c, "fill", None)
    if dolgu is None or getattr(dolgu, "fill_type", None) != "solid":
        return False
    renk = getattr(dolgu, "fgColor", None)
    rgb = getattr(renk, "rgb", None) if getattr(renk, "type", None) == "rgb" else None
    if not isinstance(rgb, str):
        return False
    try:
        r, g, b = int(rgb[-6:][0:2], 16), int(rgb[-6:][2:4], 16), int(rgb[-6:][4:6], 16)
    except ValueError:
        return False
    return r >= 200 and g <= 60 and b >= 200


def _isaretli_kolonlar(hucreler) -> tuple[dict, str | None]:

    try:
        sonuc: dict = {}
        for i, h in enumerate(hucreler):
            deger = getattr(h, "value", None)
            if deger is None or str(deger).strip() == "":
                continue
            if _mor_dolgu(h):
                sonuc.setdefault(i, str(deger).strip())
        return sonuc, None
    except Exception as e:
        return {}, "%s: %s" % (type(e).__name__, str(e)[:80])


def _sayfa_incele(ws) -> dict:
    baslik, baslik_no, baslik_hucreleri = None, 0, ()
    for no, hucreler in enumerate(ws.iter_rows(min_row=1, max_row=10), start=1):
        satir = tuple(getattr(h, "value", None) for h in hucreler)
        kume = {_norm(v) for v in satir if v is not None}
        if "stok kodu" in kume and "kategori" in kume:
            baslik, baslik_no, baslik_hucreleri = satir, no, hucreler
            break
    it = iter(ws.iter_rows(min_row=baslik_no + 1, values_only=True)) if baslik is not None else iter(())
    if baslik is None:
        raise DosyaHatasi("başlık satırı bulunamadı (ilk 10 satırda 'Stok Kodu' + 'Kategori' yok)",
                          "Şablonun başlık satırı değiştirilmemelidir; orijinal N11 şablonundan doldurun.")
    idx: dict = {}
    for i, v in enumerate(baslik):
        k = _norm(v)
        if k and k not in idx:
            idx[k] = i
    eksik = [h for h in CEKIRDEK_BASLIK if _norm(h) not in idx]
    if eksik:
        raise DosyaHatasi("zorunlu şablon başlıkları yok: %s" % ", ".join(eksik),
                          "Şablon yapısı bozulmuş; orijinal N11 kategori şablonundan yeniden doldurun.")
    uyarilar = []
    eksik_ek = [h for h in EK_BASLIK if _norm(h) not in idx]
    if eksik_ek:
        uyarilar.append("şablonda beklenen opsiyonel başlıklar yok: %s" % ", ".join(eksik_ek))

    def kol(satir, ad):
        i = idx.get(_norm(ad))
        return satir[i] if i is not None and i < len(satir) else None

    i_kat = idx[_norm("Kategori")]
    gorsel_adlari = ["Görsel %d" % i for i in range(1, 13)]


    zorunlu: dict = {idx[_norm(h)]: h for h in CEKIRDEK_BASLIK}
    isaretli, isaret_hatasi = _isaretli_kolonlar(baslik_hucreleri)
    for i, b in isaretli.items():
        zorunlu.setdefault(i, b)
    if isaret_hatasi:
        uyarilar.append("şablonun zorunlu (macenta) başlık işaretleri okunamadı (%s); yalnız çekirdek başlıkların doluluğu denetlendi" % isaret_hatasi)
    bos_say: Counter = Counter()
    urun = 0
    stok_kodlari: Counter = Counter()
    kategoriler: Counter = Counter()
    teslimat: Counter = Counter()
    sayac: Counter = Counter()
    for satir in it:
        kod, urun_adi = kol(satir, "Stok Kodu"), kol(satir, "Ürün Adı")
        if _bos(kod) and _bos(urun_adi):
            if any(not _bos(v) for j, v in enumerate(satir) if j != i_kat):
                sayac["kimliksiz"] += 1
            continue
        urun += 1
        for i, b in zorunlu.items():
            v = satir[i] if i < len(satir) else None
            if (_gorsel_bos(v) if _norm(b) == _norm("Görsel 1") else _bos(v)):
                bos_say[b] += 1
        if not _bos(kod):
            stok_kodlari[_metin(kod)] += 1
        kat = kol(satir, "Kategori")
        if not _bos(kat):
            kategoriler[_metin(kat)] += 1
        ts = kol(satir, "Teslimat Şablonu İsmi")
        if not _bos(ts):
            teslimat[_metin(ts)] += 1
        pb = kol(satir, "Para Birimi")
        if not _bos(pb) and str(pb).strip().upper() not in ("TRY", "USD", "EUR"):
            sayac["para_birimi"] += 1
        kdv_ham = kol(satir, "KDV Oranı")
        kdv = _sayi(kdv_ham)
        if not _bos(kdv_ham) and (kdv is None or kdv not in (0.0, 1.0, 10.0, 20.0, 0.01, 0.1, 0.2)):
            sayac["kdv"] += 1
        fiyat_ham = kol(satir, "N11 Satış Fiyatı (KDV Dahil)")
        fiyat = _sayi(fiyat_ham)
        if not _bos(fiyat_ham) and (fiyat is None or fiyat <= 0):
            sayac["fiyat"] += 1
        stok_ham = kol(satir, "Stok")
        stok = _sayi(stok_ham)
        if not _bos(stok_ham) and (stok is None or stok < 0):
            sayac["stok"] += 1
        for g in gorsel_adlari:
            v = kol(satir, g)
            if not _gorsel_bos(v) and not str(v).strip().lower().startswith(("http://", "https://")):
                sayac["gorsel_url"] += 1
                break
    if urun == 0:
        raise DosyaHatasi("şablonda hiç ürün satırı yok (Stok Kodu / Ürün Adı dolu satır bulunamadı)",
                          "Boş şablon yüklenmez; ürün satırlarını doldurun.")
    if bos_say:
        raise DosyaHatasi("zorunlu hücre boş (N11 bu satırları reddeder): %s" % "; ".join(
                              "%d satırda '%s'" % (n, b) for b, n in sorted(bos_say.items(), key=lambda kv: list(zorunlu.values()).index(kv[0]))[:8]),
                          "Boş zorunlu hücreleri gerçek bilgiyle doldurun (değer uydurmayın); bilgi yoksa o ürün satırını dosyadan çıkarın.")
    etiket = {"para_birimi": "Para Birimi TRY/USD/EUR değil",
              "kdv": "KDV Oranı 0/1/10/20 değil", "fiyat": "N11 Satış Fiyatı sayı değil ya da ≤ 0",
              "stok": "Stok sayı değil ya da < 0",
              "gorsel_url": "http(s) olmayan görsel adresi", "kimliksiz": "Stok Kodu + Ürün Adı boş ama dolu hücre var"}
    for k, ad in etiket.items():
        if sayac[k]:
            uyarilar.append("%d satırda %s" % (sayac[k], ad))
    yineleyen = sorted(k for k, n in stok_kodlari.items() if n > 1)
    if yineleyen:
        uyarilar.append("%d Stok Kodu birden çok satırda: %s" % (len(yineleyen), ", ".join(yineleyen[:5])))
    if urun > SATIR_ONERISI:
        uyarilar.append("%d ürün satırı: N11 satır sınırı bilinmiyor, öneri en çok %d satır/dosya" % (urun, SATIR_ONERISI))
    return {"sayfa": SABLON_SAYFASI, "baslik_satiri": baslik_no, "urun_satiri": urun,
            "kategori_sayisi": len(kategoriler), "kategoriler": sorted(kategoriler)[:20],
            "teslimat_adlari": sorted(teslimat)[:20], "uyarilar": uyarilar[:20]}


class Gunluk:


    def __init__(self, yol):
        self.yol = Path(str(yol))

    def oku(self) -> tuple[list, int]:
        if not self.yol.exists():
            return [], 0
        try:
            metin = self.yol.read_text(encoding="utf-8")
        except OSError as e:
            raise GunlukHatasi("günlük okunamadı (%s): %s" % (self.yol, e))
        kayitlar, bozuk = [], 0
        for s in metin.splitlines():
            if not s.strip():
                continue
            try:
                k = json.loads(s)
            except json.JSONDecodeError:
                bozuk += 1
                continue
            if isinstance(k, dict):
                kayitlar.append(k)
            else:
                bozuk += 1
        return kayitlar, bozuk

    def ekle(self, **kayit) -> None:
        kayit["zaman"] = datetime.now().astimezone().isoformat(timespec="seconds")
        try:
            self.yol.parent.mkdir(parents=True, exist_ok=True)
            with self.yol.open("a", encoding="utf-8") as f:
                f.write(json.dumps(kayit, ensure_ascii=False) + "\n")
        except OSError as e:
            raise GunlukHatasi("günlük yazılamadı (%s): %s" % (self.yol, e))


def _gunluk_oku(g: Gunluk) -> list:
    try:
        kayitlar, _bozuk = g.oku()
    except GunlukHatasi as e:
        raise Durdur(cikti("hata", "Yerel günlük okunamadı — gönderim yapılmadı", hata="%s. Ne yapılmalı: --gunluk ile yazılabilir bir "
                           "yol verin (çift yükleme koruması günlüksüz çalışmaz)." % e), 1)
    return kayitlar


def _gunluk_yaz(g: Gunluk, **kayit) -> None:
    try:
        g.ekle(**kayit)
    except GunlukHatasi as e:
        raise Durdur(cikti("hata", "Yerel günlüğe yazılamadı — işlem yapılmadı", hata="%s. Ne yapılmalı: --gunluk ile yazılabilir bir "
                           "yol verin." % e), 1)


def _dosya_durumu(kayitlar: list, sha: str):

    durum, kimlik = None, None
    for k in kayitlar:
        if k.get("sha256") != sha:
            continue
        o = k.get("olay")
        if o == "gonderim_basladi" or o == "belirsiz":
            durum, kimlik = "belirsiz", k.get("yukleme_id") or kimlik
        elif o == "yuklendi":
            durum, kimlik = "yuklendi", k.get("yukleme_id")
        elif o == "reddedildi":
            durum, kimlik = None, None
        elif o == "onay_basladi" or o == "onay_belirsiz":
            durum, kimlik = "onay_belirsiz", k.get("yukleme_id") or kimlik
        elif o == "onaylandi":
            durum, kimlik = "onaylandi", k.get("yukleme_id") or kimlik
        elif o == "onay_reddedildi":
            durum, kimlik = "yuklendi", k.get("yukleme_id") or kimlik
    return durum, kimlik


def _kimlik_durumu(kayitlar: list, kimlik: str):

    durum = None
    for k in kayitlar:
        if k.get("yukleme_id") != kimlik:
            continue
        o = k.get("olay")
        if o == "yuklendi":
            durum = "yuklendi"
        elif o in ("onay_basladi", "onay_belirsiz"):
            durum = "onay_belirsiz"
        elif o == "onaylandi":
            durum = "onaylandi"
        elif o == "onay_reddedildi":
            durum = "yuklendi"
    return durum


def kimlik_cikar(metin: str):

    t = (metin or "").strip()
    if not t:
        return None, None, "yanıt gövdesi boş"
    try:
        v = json.loads(t)
    except json.JSONDecodeError:
        v = t
    if isinstance(v, bool) or isinstance(v, float):
        return None, None, "yanıt kimlik gibi görünmüyor"
    if isinstance(v, int):
        return str(v), "skaler", None
    if isinstance(v, str):
        s = v.strip()
        if KIMLIK_RE.match(s) and re.search(r"\d", s):
            return s, "skaler", None
        return None, None, "yanıt metni kimlik biçiminde değil (en az bir rakam içeren harf/rakam/'-'/'_' dizisi beklenir)"
    if isinstance(v, dict):
        for sar in ("data", "result", "body"):
            if isinstance(v.get(sar), dict):
                v = v[sar]
                break
        adaylar = {}
        for k in ("batchId", "taskBatchId", "id", "uploadId", "fileId"):
            x = v.get(k)
            if isinstance(x, (int, str)) and not isinstance(x, bool) and str(x).strip():
                adaylar[k] = str(x).strip()
        farkli = set(adaylar.values())
        if len(farkli) == 1:
            kim = next(iter(farkli))
            if KIMLIK_RE.match(kim) and re.search(r"\d", kim):
                return kim, "nesne", None
            return None, None, "aday kimlik biçimi geçersiz"
        if len(farkli) > 1:
            return None, None, "birden çok farklı kimlik adayı: %s" % ", ".join("%s=%s" % kv for kv in sorted(adaylar.items()))
        return None, None, "nesne içinde kimlik alanı yok"
    return None, None, "yanıt biçimi tanınmadı"


def _bool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and v.strip().lower() in ("true", "false"):
        return v.strip().lower() == "true"
    return None


def _ayar_bul(v, anahtar: str):

    if isinstance(v, dict):
        if anahtar in v:
            b = _bool(v[anahtar])
            if b is not None:
                return b
            if isinstance(v[anahtar], dict):
                for k in ("value", "enabled", "active"):
                    b = _bool(v[anahtar].get(k))
                    if b is not None:
                        return b
        if any(x == anahtar for x in v.values() if isinstance(x, str)):
            for k in ("value", "enabled", "active"):
                b = _bool(v.get(k))
                if b is not None:
                    return b
        for x in v.values():
            r = _ayar_bul(x, anahtar)
            if r is not None:
                return r
    elif isinstance(v, list):
        for x in v:
            r = _ayar_bul(x, anahtar)
            if r is not None:
                return r
    return None


def _teslimat_oku(gov):

    liste = None
    if isinstance(gov, dict):
        for k in ("shipmentTemplates", "templates", "data", "content"):
            if isinstance(gov.get(k), list):
                liste = gov[k]
                break
    elif isinstance(gov, list):
        liste = gov
    if liste is None:
        return None, set(), []
    tum, adlar = set(), []
    for e in liste:
        if isinstance(e, str) and e.strip():
            tum.add(e.strip())
            adlar.append(e.strip())
        elif isinstance(e, dict):
            ad_aday = []
            for k, v in e.items():
                if isinstance(v, str) and v.strip() and len(v) <= 120:
                    tum.add(v.strip())
                    if "name" in k.lower() or "title" in k.lower() or k.lower() in ("ad", "adi", "isim"):
                        ad_aday.append(v.strip())
            adlar.extend(ad_aday)
    return len(liste), tum, sorted(set(adlar))[:20]


def kapilari_degerlendir(onay: dict, teslimat: dict, ayar: dict, dosya_teslimat_adlari: list) -> dict:

    engeller, uyarilar = [], []

    onay_k = {"http": onay.get("s"), "durum": "belirsiz", "bayraklar": None}
    gov = _govde(onay) if onay.get("s") == 200 else None
    if isinstance(gov, dict):
        b = {k: _bool(gov.get(k)) for k in ONAY_ANAHTARLARI}
        onay_k["bayraklar"] = b
        kapali = [k for k, v in b.items() if v is False]
        if kapali:
            onay_k["durum"] = "kapali"
            engeller.append("KAPI KAPALI — belge/satıcı onayı: %s false (mağaza kısmen dondurulmuş olabilir; panel 'Toplu Ürün Ekle'yi açmaz)"
                            % ", ".join(kapali))
        elif all(v is True for v in b.values()):
            onay_k["durum"] = "acik"
    if onay_k["durum"] == "belirsiz":
        uyarilar.append("belge/satıcı onayı okunamadı veya biçimi tanınmadı (HTTP %s)" % onay.get("s"))

    ts_k = {"http": teslimat.get("s"), "durum": "belirsiz", "adet": None, "adlar": []}
    gov = _govde(teslimat) if teslimat.get("s") == 200 else None
    adet, tum, adlar = _teslimat_oku(gov)
    if adet is not None:
        ts_k["adet"], ts_k["adlar"] = adet, adlar
        if adet == 0:
            ts_k["durum"] = "kapali"
            engeller.append("KAPI KAPALI — hiç teslimat şablonu yok (panelde 'Teslimat Şablonu Oluştur' gerekir; dosya seçimi kilitli)")
        else:
            ts_k["durum"] = "acik"
            yok = [a for a in dosya_teslimat_adlari if a not in tum]
            if yok and tum:


                ts_k["durum"] = "uyumsuz"
                ts_k["eslesmeyen"] = yok[:20]
                engeller.append("KAPI KAPALI — dosyadaki Teslimat Şablonu İsmi canlı şablonlarla BİREBİR eşleşmiyor: %s (canlı: %s); "
                                "dosyadaki adı panelde tanımlı bir teslimat şablonu adıyla değiştirin"
                                % (", ".join(yok[:5]), ", ".join(adlar[:5]) or "adlar okunamadı"))
    else:
        uyarilar.append("teslimat şablonları okunamadı veya biçimi tanınmadı (HTTP %s)" % teslimat.get("s"))

    cfg_k = {"http": ayar.get("s"), "durum": "belirsiz"}
    gov = _govde(ayar) if ayar.get("s") == 200 else None
    b = _ayar_bul(gov, AYAR_ANAHTARI) if gov is not None else None
    if b is True:
        cfg_k["durum"] = "acik"
    elif b is False:
        cfg_k["durum"] = "kapali"
        uyarilar.append("özellik bayrağı '%s' kapalı görünüyor (panel rotayı kapatır; sunucu zorluyor mu bilinmiyor)" % AYAR_ANAHTARI)
    return {"onay": onay_k, "teslimat_sablonu": ts_k, "ayar_bayragi": cfg_k,
            "hepsi_acik": onay_k["durum"] == "acik" and ts_k["durum"] == "acik",
            "engeller": engeller, "uyarilar": uyarilar}


def _gecmis_ozet(gov):
    if not isinstance(gov, dict) or not isinstance(gov.get("uploadedFileHistoryDTOList"), list):
        return None
    return [{k: r.get(k) for k in GECMIS_ALANLARI} for r in gov["uploadedFileHistoryDTOList"] if isinstance(r, dict)]


def on_kontrol(bilgi: dict) -> dict:

    oturum = _al([YOL_OTURUM])[0]
    if oturum.get("s") != 200:
        raise Durdur(cikti("hata", "N11 oturumu kapalı veya yetkisiz", hata="seller-status HTTP %s (yenileme: %s). Ne yapılmalı: Chrome'da "
                           "so.n11.com paneline giriş yapıp tekrar çalıştırın." % (oturum.get("s"), oturum.get("yenile"))), 1)
    onay, ts, ayar, gecmis = _al([YOL_ONAY_DURUMU, YOL_TESLIMAT, YOL_AYARLAR, YOL_GECMIS_KISA])
    k = kapilari_degerlendir(onay, ts, ayar, bilgi.get("teslimat_adlari", []))
    g = _gecmis_ozet(_govde(gecmis)) if gecmis.get("s") == 200 else None
    uyarilar = list(k["uyarilar"])
    devam = [r for r in (g or []) if r.get("taskStatus") in DURUM_BEKLIYOR]
    if devam:
        uyarilar.append("%d CREATE işi hâlâ işleniyor; eşzamanlılık kısıtı bilinmiyor — bitmesini bekleyin" % len(devam))
    return {"oturum": "tamam", "kapilar": {k2: v for k2, v in k.items() if k2 not in ("engeller", "uyarilar")},
            "engeller": k["engeller"], "uyarilar": uyarilar, "son_yuklemeler": g,
            "get_istekleri": [YOL_OTURUM, YOL_ONAY_DURUMU, YOL_TESLIMAT, YOL_AYARLAR, YOL_GECMIS_KISA]}


def _dosya_ozeti(bilgi: dict) -> dict:
    return {k: bilgi[k] for k in ("ad", "bayt", "sha256", "sayfa", "baslik_satiri", "urun_satiri", "kategori_sayisi",
                                  "kategoriler", "teslimat_adlari", "uyarilar") if k in bilgi}


def akis_kuru(a) -> tuple[dict, int]:
    bilgi, _ham_bayt = dosya_dogrula(a.dosya)
    on = on_kontrol(bilgi)
    kayit_notu = None
    try:
        kayitlar, _b = Gunluk(a.gunluk or GUNLUK_VARSAYILAN).oku()
        d, kim = _dosya_durumu(kayitlar, bilgi["sha256"])
        if d:
            kayit_notu = {"durum": d, "yukleme_id": kim}
            on["uyarilar"].append("bu dosya yerel günlükte zaten kayıtlı (durum=%s, yukleme_id=%s) — --uygula yeniden göndermez" % (d, kim))
    except GunlukHatasi as e:
        on["uyarilar"].append("yerel günlük okunamadı: %s" % e)
    uygulanabilir = not on["engeller"]
    sonuc = {"dosya": _dosya_ozeti(bilgi), "uygulanabilir": uygulanabilir, "onceki_gonderim": kayit_notu, **on,
             "sonraki_adim": ("python -X utf8 scripts/n11_urun_yukle.py \"%s\" --uygula   (yalnız İNCELEME; ürün oluşmaz)" % a.dosya
                              if uygulanabilir else "Önce kapıları açın (engeller listesine bakın)")}
    if uygulanabilir:
        mesaj = ("KURU: %d ürün satırı hazır, kapılar engel çıkarmadı. Hiçbir şey gönderilmedi; --uygula yalnız incelemeye alır, "
                 "ürünleri --onayla yaratır." % bilgi["urun_satiri"])
    else:
        mesaj = "KURU: %s — bu haliyle --uygula engellenir." % "; ".join(on["engeller"])
    return cikti("kuru", mesaj, sonuc=sonuc), 0


def _tekrar_yok_notu() -> str:
    return "Dosyayı TEKRAR GÖNDERMEYİN; önce `--sonuc` ile Dosya Yükleme Geçmişi'ni kontrol edin."


def akis_yukle(a) -> tuple[dict, int]:
    bilgi, ham = dosya_dogrula(a.dosya)
    gunluk = Gunluk(a.gunluk or GUNLUK_VARSAYILAN)
    kayitlar = _gunluk_oku(gunluk)
    sha = bilgi["sha256"]
    onceki, onceki_id = _dosya_durumu(kayitlar, sha)
    if onceki and not a.tekrar:
        ozet = {"dosya": _dosya_ozeti(bilgi), "onceki_durum": onceki, "gunluk": str(gunluk.yol)}
        if onceki == "yuklendi":
            _gonderim(True)
            return cikti("bekliyor", "Bu dosya zaten incelemeye alınmış (kimlik %s); tekrar gönderilmedi. İşi başlatmak için --onayla %s."
                         % (onceki_id, onceki_id), yukleme_id=onceki_id, sonuc=ozet), 0
        neden = {"belirsiz": "önceki gönderimin sonucu BELİRSİZ", "onay_belirsiz": "önceki onayın sonucu BELİRSİZ",
                 "onaylandi": "bu dosya zaten gönderilip onaylandı"}.get(onceki, onceki)
        return cikti("hata", "Çift yükleme engellendi: aynı dosya daha önce gönderilmiş", yukleme_id=onceki_id, sonuc=ozet,
                     hata="%s (yukleme_id=%s). Ne yapılmalı: `--sonuc%s` ile durumu görün. Gerçekten yeniden göndermek için --tekrar "
                          "(ÇİFT ÜRÜN riski)." % (neden, onceki_id, " --id %s" % onceki_id if onceki_id else "")), 1
    on = on_kontrol(bilgi)
    if on["engeller"] and not a.kapi_atla:
        return cikti("hata", "Kapı kapalı — dosya gönderilmedi", sonuc={"dosya": _dosya_ozeti(bilgi), **on},
                     hata="; ".join(on["engeller"]) + ". Ne yapılmalı: kapıyı açın (panel/destek). Sunucunun kapıyı zorlayıp zorlamadığını "
                          "denemek isterseniz --kapi-atla."), 1
    ortak = {"sha256": sha, "ad": bilgi["ad"], "bayt": bilgi["bayt"]}
    _gunluk_yaz(gunluk, olay="gonderim_basladi", **ortak)
    _gonderim(None)
    p = _post("dosya", {"url": YOL_YUKLE, "ad": bilgi["ad"], "b64": base64.b64encode(ham).decode("ascii")})
    base = {"dosya": _dosya_ozeti(bilgi), "gunluk": str(gunluk.yol), "kapilar": on["kapilar"], "uyarilar": on["uyarilar"]}
    if "gonderilmedi" in p:
        _gonderim(False)
        _gunluk_yaz(gunluk, olay="reddedildi", neden="gönderilmedi: " + p["gonderilmedi"], **ortak)
        return cikti("hata", "Dosya GÖNDERİLMEDİ", sonuc=base,
                     hata="%s. Ne yapılmalı: sorunu giderip aynı komutu yeniden çalıştırabilirsiniz (hiçbir şey gitmedi)." % p["gonderilmedi"]), 1
    if "belirsiz" in p:
        _gunluk_yaz(gunluk, olay="belirsiz", neden=p["belirsiz"], **ortak)
        return cikti("hata", "Gönderim sonucu BELİRSİZ (istek sunucuya ulaşmış olabilir)", sonuc=base,
                     hata="%s. Ne yapılmalı: %s" % (p["belirsiz"], _tekrar_yok_notu())), 1
    y = p["yanit"]
    s = y.get("s")
    gov = _govde(y)
    hata_metni = gov.get("errorMessage") if isinstance(gov, dict) else None
    base["inceleme_http"], base["inceleme_yaniti"] = s, _ham(y)
    if hata_metni or (isinstance(s, int) and 400 <= s < 500):
        _gonderim(False)
        _gunluk_yaz(gunluk, olay="reddedildi", neden="HTTP %s %s" % (s, str(hata_metni or "")[:150]), http=s, **ortak)
        nedeni = str(hata_metni) if hata_metni else "HTTP %s (yenileme: %s)" % (s, y.get("yenile"))
        return cikti("hata", "N11 dosyayı REDDETTİ (inceleme aşaması)", sonuc=base,
                     hata="%s. Ne yapılmalı: bu aşamada ürün oluşmadı; dosyayı/oturumu düzeltip yeniden çalıştırabilirsiniz." % nedeni), 1
    if not (isinstance(s, int) and 200 <= s < 300):
        _gunluk_yaz(gunluk, olay="belirsiz", neden="HTTP %s" % s, http=s, **ortak)
        return cikti("hata", "N11 beklenmeyen HTTP yanıtı verdi — sonuç BELİRSİZ", sonuc=base,
                     hata="HTTP %s. Ne yapılmalı: %s" % (s, _tekrar_yok_notu())), 1
    kimlik, kaynak, neden = kimlik_cikar(y.get("t") or "")
    if not kimlik:
        _gunluk_yaz(gunluk, olay="belirsiz", neden="kimlik çıkarılamadı: %s" % neden, http=s, **ortak)
        return cikti("hata", "Dosya yüklendi ama yanıttan kimlik çıkarılamadı — ONAYLANMADI", sonuc=base,
                     hata="%s (yanıt: %s). Ne yapılmalı: %s Kimliği panelden/Network yanıtından alıp `--onayla <kimlik>` kullanın."
                          % (neden, _ham(y, 160), _tekrar_yok_notu())), 1
    _gonderim(True)
    _gunluk_yaz(gunluk, olay="yuklendi", yukleme_id=kimlik, http=s, **ortak)
    base["kimlik_kaynagi"] = kaynak
    if not a.onayla:
        base.update({"asama": "inceleme", "sonraki_adim": "python -X utf8 scripts/n11_urun_yukle.py --onayla %s" % kimlik})
        return cikti("bekliyor", "Dosya N11'e İNCELEME için alındı (kimlik %s). ÜRÜN HENÜZ OLUŞMADI; başlatmak için --onayla %s."
                     % (kimlik, kimlik), yukleme_id=kimlik, sonuc=base), 0
    if kaynak != "skaler":
        base.update({"asama": "inceleme", "sonraki_adim": "python -X utf8 scripts/n11_urun_yukle.py --onayla %s" % kimlik})
        return cikti("bekliyor", "Dosya incelemeye alındı ama yanıt kimlik DEĞİL nesneydi — otomatik ONAYLANMADI (kimlik adayı %s)." % kimlik,
                     yukleme_id=kimlik, sonuc=base,
                     hata="Panelin hangi alanı batches/{id}'ye koyduğu doğrulanmadı. Ne yapılmalı: yanıtı (sonuc.yanit) doğrulayıp "
                          "`--onayla %s` çalıştırın." % kimlik), 0
    o, kod = _onayla(kimlik, gunluk, sha, yukleme_gitti=True)
    o["sonuc"] = {**base, **(o.get("sonuc") or {})}
    return o, kod


def _onayla(kimlik: str, gunluk: Gunluk, sha=None, yukleme_gitti: bool = False) -> tuple[dict, int]:

    ortak = {"yukleme_id": kimlik}
    if sha:
        ortak["sha256"] = sha
    _gunluk_yaz(gunluk, olay="onay_basladi", **ortak)
    if not yukleme_gitti:
        _gonderim(None)
    p = _post("onayla", "%s/%s" % (API, kimlik))
    if "gonderilmedi" in p:
        if not yukleme_gitti:
            _gonderim(False)
        _gunluk_yaz(gunluk, olay="onay_reddedildi", neden="gönderilmedi: " + p["gonderilmedi"], **ortak)
        return cikti("hata", "Onay GÖNDERİLMEDİ", yukleme_id=kimlik,
                     hata="%s. Ne yapılmalı: sorunu giderip `--onayla %s` ile tekrar deneyebilirsiniz." % (p["gonderilmedi"], kimlik)), 1
    if "belirsiz" in p:
        _gunluk_yaz(gunluk, olay="onay_belirsiz", neden=p["belirsiz"], **ortak)
        return cikti("hata", "Onay sonucu BELİRSİZ (iş başlamış olabilir)", yukleme_id=kimlik,
                     hata="%s. Ne yapılmalı: TEKRAR ONAYLAMAYIN; `--sonuc --id %s` ile geçmişi kontrol edin." % (p["belirsiz"], kimlik)), 1
    y = p["yanit"]
    s = y.get("s")
    gov = _govde(y)
    hata_metni = gov.get("errorMessage") if isinstance(gov, dict) else None
    sonuc = {"asama": "onay", "onay_http": s, "onay_yaniti": _ham(y)}
    if hata_metni or (isinstance(s, int) and 400 <= s < 500):
        if not yukleme_gitti:
            _gonderim(False)
        _gunluk_yaz(gunluk, olay="onay_reddedildi", neden="HTTP %s %s" % (s, str(hata_metni or "")[:150]), http=s, **ortak)
        nedeni = str(hata_metni) if hata_metni else "HTTP %s (yenileme: %s)" % (s, y.get("yenile"))
        return cikti("hata", "N11 onayı REDDETTİ — iş başlamadı", yukleme_id=kimlik, sonuc=sonuc,
                     hata="%s. Ne yapılmalı: inceleme kaydı duruyor olabilir; birkaç saniye sonra `--onayla %s` ile bir kez daha "
                          "deneyin ya da panelde 'Dosyayı Sisteme Yükle'yi kullanın." % (nedeni, kimlik)), 1
    if not (isinstance(s, int) and 200 <= s < 300):
        _gunluk_yaz(gunluk, olay="onay_belirsiz", neden="HTTP %s" % s, http=s, **ortak)
        return cikti("hata", "Onay yanıtı beklenmedik — sonuç BELİRSİZ", yukleme_id=kimlik, sonuc=sonuc,
                     hata="HTTP %s. Ne yapılmalı: TEKRAR ONAYLAMAYIN; `--sonuc --id %s` ile kontrol edin." % (s, kimlik)), 1
    gorev = None
    if isinstance(gov, dict) and isinstance(gov.get("id"), (int, str)) and not isinstance(gov.get("id"), bool):
        gorev = str(gov["id"])
    _gonderim(True)
    _gunluk_yaz(gunluk, olay="onaylandi", gorev_id=gorev, http=s, **ortak)
    sonuc.update({"gorev_id": gorev, "sonraki_adim": "python -X utf8 scripts/n11_urun_yukle.py --sonuc --id %s" % (gorev or kimlik)})
    return cikti("bekliyor", "ONAYLANDI: iş başlatıldı (görev %s). Ürünler işlendikçe oluşur; sonucu --sonuc --id %s ile izleyin."
                 % (gorev or "?", gorev or kimlik), yukleme_id=kimlik, sonuc=sonuc), 0


def akis_onayla(a) -> tuple[dict, int]:
    kimlik = a.onayla
    gunluk = Gunluk(a.gunluk or GUNLUK_VARSAYILAN)
    kayitlar = _gunluk_oku(gunluk)
    d = _kimlik_durumu(kayitlar, kimlik)
    if d in ("onaylandi", "onay_belirsiz") and not a.tekrar:
        return cikti("hata", "Çift onay engellendi: bu kimlik daha önce onaylanmış", yukleme_id=kimlik,
                     sonuc={"gunluk": str(gunluk.yol), "onceki_durum": d},
                     hata="günlükte kimlik %s için onay durumu '%s'. Ne yapılmalı: `--sonuc --id %s` ile görün; gerçekten yeniden "
                          "onaylamak için --tekrar (ÇİFT İŞ riski)." % (kimlik, d, kimlik)), 1
    oturum = _al([YOL_OTURUM])[0]
    if oturum.get("s") != 200:
        raise Durdur(cikti("hata", "N11 oturumu kapalı veya yetkisiz — onay gönderilmedi", yukleme_id=kimlik,
                           hata="seller-status HTTP %s (yenileme: %s). Ne yapılmalı: Chrome'da so.n11.com paneline giriş yapıp `--onayla %s` "
                                "komutunu tekrar çalıştırın (hiçbir şey gitmedi)." % (oturum.get("s"), oturum.get("yenile"), kimlik)), 1)
    sha = next((k.get("sha256") for k in kayitlar if k.get("yukleme_id") == kimlik and k.get("sha256")), None)
    o, kod = _onayla(kimlik, gunluk, sha)
    o["sonuc"] = {**(o.get("sonuc") or {}), "gunluk": str(gunluk.yol), "gunlukte_kayitli": d is not None}
    return o, kod


def _detay_ozet(sayfalar: list) -> dict:
    sayim: Counter = Counter()
    sorunlu = []
    toplam = 0
    for g in sayfalar:
        liste = g.get("detailDTOList") if isinstance(g, dict) else None
        for r in liste or []:
            if not isinstance(r, dict):
                continue
            toplam += 1
            st = str(r.get("status"))
            sayim[st] += 1
            if st in ("FAIL", "WARNING") and len(sorunlu) < 25:
                sorunlu.append({"urun_kodu": r.get("productCode"), "durum": st, "mesaj": str(r.get("message") or "")[:200]})
    return {"okunan_satir": toplam, "durum_sayilari": dict(sayim), "sorunlu": sorunlu}


def _rapor_onizleme(o: dict) -> dict:
    s = o.get("s")
    if s != 200:
        return {"http": s, "not": "rapor alınamadı; iş henüz bitmemiş olabilir"}
    ct = o.get("ct")
    if not o.get("b64"):
        return {"http": s, "icerik_tipi": ct, "bayt": o.get("bayt"), "not": "rapor boş ya da çok büyük; panelden indirin"}
    ham = base64.b64decode(o["b64"])
    if ham[:2] == b"PK":
        try:
            from openpyxl import load_workbook
            wb = load_workbook(io.BytesIO(ham), read_only=True, data_only=True)
            try:
                ws = wb[wb.sheetnames[0]]
                satirlar = []
                for r in ws.iter_rows(values_only=True, max_row=30):
                    satirlar.append([("" if v is None else str(v))[:60] for v in r[:10]])
            finally:
                wb.close()
            return {"http": s, "icerik_tipi": ct, "bayt": len(ham), "biçim": "xlsx", "ilk_satirlar": satirlar}
        except Exception as e:
            return {"http": s, "icerik_tipi": ct, "bayt": len(ham), "not": "xlsx okunamadı (%s)" % type(e).__name__}
    return {"http": s, "icerik_tipi": ct, "bayt": len(ham), "metin": ham.decode("utf-8", errors="replace")[:1500]}


def akis_sonuc(a) -> tuple[dict, int]:
    gunluk = Gunluk(a.gunluk or GUNLUK_VARSAYILAN)
    try:
        kayitlar, _b = gunluk.oku()
    except GunlukHatasi:
        kayitlar = []
    g = _al([YOL_GECMIS])[0]
    if g.get("s") in (401, 403):
        raise Durdur(cikti("hata", "N11 oturumu kapalı veya yetkisiz", hata="upload-history HTTP %s. Ne yapılmalı: so.n11.com'a giriş "
                           "yapın." % g.get("s")), 1)
    satirlar = _gecmis_ozet(_govde(g)) if g.get("s") == 200 else None
    if satirlar is None:
        raise Durdur(cikti("hata", "Yükleme geçmişi okunamadı", sonuc={"http": g.get("s"), "yanit": _ham(g)},
                           hata="HTTP %s, biçim tanınmadı." % g.get("s")), 1)
    if not a.id:
        devam = [r for r in satirlar if r.get("taskStatus") in DURUM_BEKLIYOR]
        return cikti("ok", "Son %d CREATE yüklemesi (%d işleniyor)." % (len(satirlar), len(devam)),
                     sonuc={"son_yuklemeler": satirlar, "devam_eden": len(devam)}), 0
    adaylar = {a.id}
    adaylar.update(str(k["gorev_id"]) for k in kayitlar if k.get("yukleme_id") == a.id and k.get("gorev_id"))
    yerel = [k for k in kayitlar if a.id in (k.get("yukleme_id"), k.get("gorev_id"))][-5:]
    satir = next((r for r in satirlar if str(r.get("taskId")) in adaylar or str(r.get("taskBatchId")) in adaylar), None)
    gorev = str(satir["taskId"]) if satir and satir.get("taskId") is not None else a.id
    sonuc = {"gecmis_satiri": satir, "yerel_kayit": yerel}
    detay = None
    if KIMLIK_RE.match(gorev):
        d0 = _al([API + "/tasks/%s/details?page=0&size=50&type=ALL" % gorev])[0]
        if d0.get("s") == 200 and isinstance(_govde(d0), dict):
            sayfalar = [_govde(d0)]
            toplam_sayfa = ((sayfalar[0].get("pageable") or {}).get("totalPageCount")
                            if isinstance(sayfalar[0].get("pageable"), dict) else None)
            if isinstance(toplam_sayfa, int) and toplam_sayfa > 1:
                ekler = _al([API + "/tasks/%s/details?page=%d&size=50&type=ALL" % (gorev, p)
                             for p in range(1, min(toplam_sayfa, 4))])
                sayfalar += [x for x in (_govde(e) for e in ekler) if isinstance(x, dict)]
                if toplam_sayfa > 4:
                    sonuc["not"] = "ayrıntı yalnız ilk 200 satırı kapsar (%d sayfa var); sayaçlar geçmiş satırındadır" % toplam_sayfa
            detay = _detay_ozet(sayfalar)
            sonuc["ayrinti"] = detay
        else:
            sonuc["ayrinti_http"] = d0.get("s")
    if a.rapor:
        tb = str(satir.get("taskBatchId")) if satir and satir.get("taskBatchId") is not None else a.id
        if KIMLIK_RE.match(tb):
            r = calistir(["rapor", "%s/%s/report" % (API, tb)])
            if isinstance(r, dict) and isinstance(r.get("sonuc"), dict):
                sonuc["rapor"] = _rapor_onizleme(r["sonuc"])
            else:
                sonuc["rapor"] = {"not": "rapor okunamadı: %s" % (r.get("hata") or r.get("ag_hatasi") if isinstance(r, dict) else "?")}
    if satir is None and not (detay and detay["okunan_satir"]):
        return cikti("bekliyor", "Kimlik %s son 10 CREATE yüklemesinde yok ve ayrıntı dönmedi — iş henüz kuyrukta olabilir." % a.id,
                     yukleme_id=a.id, sonuc=sonuc), 0
    st = str((satir or {}).get("taskStatus") or "")
    sayac = ("toplam %s, başarılı %s, uyarı %s, hatalı %s" % tuple((satir or {}).get(k) for k in
             ("totalCount", "successfulCount", "warningCount", "failedCount"))) if satir else "geçmiş satırı yok"
    if st in DURUM_RED:
        return cikti("hata", "İş REDDEDİLDİ (%s): %s" % (st, sayac), yukleme_id=a.id, sonuc=sonuc,
                     hata="N11 işi reddetti. Ne yapılmalı: --rapor ile nedenini okuyun; düzeltilmiş dosyayı yeni dosya olarak gönderin."), 1
    if st in DURUM_BITTI:
        basarili, hatali = (satir or {}).get("successfulCount"), (satir or {}).get("failedCount")
        if isinstance(hatali, int) and hatali > 0 and isinstance(basarili, int) and basarili == 0:
            return cikti("hata", "İş bitti ama hiçbir ürün oluşmadı (%s): %s" % (st, sayac), yukleme_id=a.id, sonuc=sonuc,
                         hata="Tüm satırlar reddedildi. Ne yapılmalı: --rapor ile nedenini okuyun; düzeltilmiş dosyayı yeni dosya olarak gönderin "
                              "(aynı dosyayı olduğu gibi tekrar göndermeyin)."), 1
        return cikti("ok", "İş tamamlandı (%s): %s" % (st, sayac), yukleme_id=a.id, sonuc=sonuc), 0
    if st in DURUM_BEKLIYOR or not st:
        return cikti("bekliyor", "İş sürüyor (%s): %s" % (st or "durum bilinmiyor", sayac), yukleme_id=a.id, sonuc=sonuc), 0
    return cikti("bekliyor", "Tanınmayan iş durumu '%s' — başarı varsayılmadı: %s" % (st, sayac), yukleme_id=a.id, sonuc=sonuc), 0


class _Bicim(argparse.RawDescriptionHelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        return super().add_usage(usage, actions, groups, "Kullanım: " if prefix is None else prefix)


class _Ayristirici(argparse.ArgumentParser):
    def error(self, message):
        raise ArgumanHatasi(message)


def _ayristirici() -> argparse.ArgumentParser:
    ap = _Ayristirici(prog="n11_urun_yukle.py", description=__doc__, formatter_class=_Bicim, add_help=False, allow_abbrev=False)
    ap._positionals.title = "konumsal argümanlar"
    ap._optionals.title = "seçenekler"
    ap.add_argument("-h", "--help", action="help", help="bu yardım iletisini göster ve çık")
    ap.add_argument("dosya", nargs="?", help="doldurulmuş N11 'Toplu Ürün Ekle' kategori şablonu (.xlsx, en çok 15 MB)")
    ap.add_argument("--uygula", action="store_true",
                    help="dosyayı GERÇEKTEN yükle = yalnız İNCELEME aşaması (ürün oluşmaz); varsayılan kuru çalıştırmadır")
    ap.add_argument("--onayla", nargs="?", const=True, default=None, metavar="KİMLİK",
                    help="işi BAŞLAT (panel: 'Dosyayı Sisteme Yükle', ürünler oluşur). Kimlikle tek başına kullanılır; kimliksiz yalnız "
                         "'dosya --uygula --onayla' birlikte (yükle + hemen onayla)")
    ap.add_argument("--sonuc", action="store_true", help="son CREATE yüklemelerini göster (yalnız GET)")
    ap.add_argument("--id", metavar="KİMLİK", help="--sonuc ile: bu kimliğin (yükleme/görev) satır bazlı sonucunu getir")
    ap.add_argument("--rapor", action="store_true", help="--sonuc --id ile: işlem raporunu da oku (hata/uyarı satırları)")
    ap.add_argument("--tekrar", action="store_true",
                    help="günlükte kayıtlı aynı dosya/kimlik için yine de gönder/onayla (ÇİFT ÜRÜN riski; yalnız bilerek)")
    ap.add_argument("--kapi-atla", action="store_true", dest="kapi_atla",
                    help="'kapı kapalı' çıksa da yükle (sunucunun kapıyı zorlayıp zorlamadığı bilinmiyor; yalnız bilerek)")
    ap.add_argument("--gunluk", metavar="YOL", help="yerel günlük dosyası (varsayılan: data/n11_urun_yukle_gunlugu.jsonl)")
    return ap


def _arguman_kontrol(a) -> str:

    if a.sonuc:
        if a.dosya or a.uygula or a.onayla is not None:
            raise ArgumanHatasi("--sonuc ile dosya, --uygula veya --onayla birlikte verilmez")
        if a.id and not KIMLIK_RE.match(a.id):
            raise ArgumanHatasi("--id geçersiz (yalnız harf, rakam, '-' ve '_')")
        if a.rapor and not a.id:
            raise ArgumanHatasi("--rapor için --id gerekir")
        return "sonuc"
    if a.id or a.rapor:
        raise ArgumanHatasi("--id/--rapor yalnız --sonuc ile kullanılır")
    if a.onayla is not None and a.onayla is not True:
        if a.dosya or a.uygula:
            raise ArgumanHatasi("--onayla <kimlik> tek başına kullanılır; yükle+onayla için 'dosya --uygula --onayla' (kimliksiz) yazın")
        if not KIMLIK_RE.match(a.onayla):
            raise ArgumanHatasi("--onayla kimliği geçersiz: '%s' (dosya adı mı? kimliksiz --onayla'yı dosya adından SONRA yazın)" % a.onayla)
        return "onayla"
    if not a.dosya:
        raise ArgumanHatasi("dosya gerekli (ya da --onayla <kimlik> / --sonuc)")
    if a.onayla is True and not a.uygula:
        raise ArgumanHatasi("kimliksiz --onayla yalnız 'dosya --uygula --onayla' ile kullanılır (güvenlik için ayrı aşama istenir)")
    return "yukle" if a.uygula else "kuru"


GIZLENDI = "<gizlendi>"
_RE_JWT = re.compile(r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{4,}\.[A-Za-z0-9_\-]*")
_RE_BEARER = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=\-]{8,}")
_RE_URL_SORGU = re.compile(r"(https?://[^\s\"'?#]+)\?[^\s\"']*")
_RE_TOKEN_JSON = re.compile(r"(?i)(\\?\"token\\?\"\s*:\s*\\?\")[^\"\\]+")
_RE_ANAHTAR = re.compile(r"(?i)\b(access[_-]?token|refresh[_-]?token|id[_-]?token|auth[_-]?token|jsessionid|session[_-]?id|"
                         r"signature|x-amz-[a-z\-]+|set-cookie|cookie|authorization|password|secret|api[_-]?key)\b"
                         r"(\s*[=:]\s*|\\?\"\s*:\s*\\?\")[^\s&\"',;]+")
_GIZLI_ANAHTARLAR = {"authorization", "token", "cookie", "set-cookie", "access_token", "refresh_token", "id_token", "jwt", "password",
                     "secret", "api_key", "apikey"}


def _temizle(x):

    if isinstance(x, str):
        s = _RE_BEARER.sub(lambda m: m.group(1) + " " + GIZLENDI, x)
        s = _RE_JWT.sub(GIZLENDI, s)
        s = _RE_URL_SORGU.sub(lambda m: m.group(1) + "?" + GIZLENDI, s)
        s = _RE_TOKEN_JSON.sub(lambda m: m.group(1) + GIZLENDI, s)
        return _RE_ANAHTAR.sub(lambda m: m.group(1) + m.group(2) + GIZLENDI, s)
    if isinstance(x, dict):
        return {k: (GIZLENDI if str(k).lower() in _GIZLI_ANAHTARLAR and isinstance(v, (str, int)) else _temizle(v)) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_temizle(v) for v in x]
    return x


def _yaz(c: dict) -> None:
    c = _temizle(c)
    ascii_modu = False
    yaz = getattr(sys.stdout, "reconfigure", None)
    if callable(yaz):
        try:
            yaz(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            ascii_modu = True
    sys.stdout.write(json.dumps(c, ensure_ascii=ascii_modu, indent=1, default=str) + "\n")
    sys.stdout.flush()


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    _gonderim(False)
    try:
        a = _ayristirici().parse_args(argv)
        kip = _arguman_kontrol(a)
        akis = {"kuru": akis_kuru, "yukle": akis_yukle, "onayla": akis_onayla, "sonuc": akis_sonuc}[kip]
        c, kod = akis(a)
    except ArgumanHatasi as e:
        c, kod = cikti("hata", "Argüman hatası", hata="%s. Ayrıntı için --help." % e), 2
    except DosyaHatasi as e:
        c, kod = cikti("hata", "Dosya yüklemeye uygun değil — hiçbir istek atılmadı", hata="%s. Ne yapılmalı: %s" % (e.neden, e.cozum)), 2
    except Durdur as d:
        c, kod = d.cikti, d.kod
    except Exception as e:
        c, kod = cikti("hata", "Beklenmeyen iç hata", hata="%s: %s. Ne yapılmalı: gönderim aşamasından SONRA olduysa dosyayı TEKRAR "
                       "GÖNDERMEYİN; `--sonuc` ile geçmişi ve yerel günlüğü kontrol edin." % (type(e).__name__, str(e)[:200])), 1
    _yaz(c)
    return kod


if __name__ == "__main__":
    sys.exit(main())
