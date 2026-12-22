from os import getenv as _release_env
#!/usr/bin/env python3


import argparse
import base64
import datetime
import hashlib
import io
import json
import os
import re
import sys
import unicodedata
import zipfile
from pathlib import Path

MC = "https://mcapi.idefix.com/pim"
CDP = "http://127.0.0.1:9222"
PANEL_ANAHTAR = "satici.idefix.com"
BEKLENEN_VENDOR = _release_env("KOKPIT_IDEFIX_VENDOR_ID", '')
ANA_SAYFA = "Ürünlerinizi Burada Listeleyin"
AZAMI_MB = 10.0
AZAMI_SATIR = 200
ONKONTROL_ARA_MS = 120
IZ_YOLU = Path(__file__).resolve().parents[1] / "data" / "idefix_urun_yukle_izi.json"
BLOKE_DURUMLAR = {"gonderiliyor", "kabul", "belirsiz"}
TAMAM_SONUCLARI = {"complated_process", "completed_process"}
GERI_ALMA_UYARISI = ("İdefix havuz ürünlerini silme/geri alma ucu YOKTUR: yanlış yüklenen ürün panelden/betikten "
                     "geri alınamaz, yalnız İdefix destek ile çözülür.")


CEKIRDEK = ["Ürün Adı", "Barkod", "Kategori", "Marka", "Ürün Açıklaması", "Satıcı Stok Kodu", "Varyant Grup Id",
            "Stok Adedi", "Idefix Satış Fiyatı", "KDV", "Görsel 1"]
DENETIM = ["Menşei", "Üretici Bilgisi", "İthalatçı / Yetkili Temsilci / İfa Hizmet Sağlayıcı", "CE Uygunluk Sembolü",
           "Kullanım Talimatı / Uyarıları Görseli", "Paket Görseli (Ön)", "Paket Görseli (Arka)",
           "Ürün Bilgi Formu Görseli", "Enerji Sınıfı Görseli", "Enerji ve Besin Değerleri Görseli"]
ZORUNLU_ORTAK = CEKIRDEK + DENETIM
GORSEL_KOLONLARI = [f"Görsel {i}" for i in range(1, 9)]
KDV_DEGERLERI = {"0", "1", "10", "20"}
BARKOD_AZ, STOK_KODU_AZ, AD_AZAMI = 6, 4, 200
RESULT_ACIKLAMA = {
    "draf_in_process": "taslak hazırlanıyor", "draft": "taslak", "waiting_process": "işlenmeyi bekliyor",
    "complated_process": "tamamlandı", "completed_process": "tamamlandı",
    "cancelled_process": "iptal edildi / yüklenmedi", "timeout": "zaman aşımı",
}
IS_ALANLARI = ("id", "fileName", "documentType", "result", "itemCount", "failedCount", "successCount",
               "createdAt", "complatedAt", "completedAt")


_GONDERIM = {"d": False}
_IZLE = object()

JS = r"""async (a) => {
  const mc = a.mc, mod = a.mod;
  const yok = (m, ek) => Object.assign({hata: m, gonderilmedi: true}, ek || {});
  let kok = {};
  try { kok = JSON.parse(localStorage.getItem('persist:root') || '{}'); } catch (e) { kok = {}; }
  let auth = {};
  try { auth = JSON.parse(kok.auth || '{}'); } catch (e) { auth = {}; }
  const vid = String((((auth.user || {}).vendor || {}).id) || '');
  const adaylar = [];
  const tara = (o, d) => {
    if (!o || d > 4 || typeof o !== 'object') return;
    for (const [k, v] of Object.entries(o)) {
      if (typeof v === 'string' && /token/i.test(k) && !/refresh/i.test(k) && v.length > 20) adaylar.push(v);
      else if (v && typeof v === 'object') tara(v, d + 1);
    }
  };
  tara(auth, 0);
  if (!vid) return yok('vendor id bulunamadı: İdefix paneline giriş yapılmamış olabilir; satici.idefix.com sekmesinde giriş yapın');
  if (!adaylar.length) return yok('oturum jetonu bulunamadı: panelde yeniden giriş yapın');
  const bekle = (ms) => new Promise((r) => setTimeout(r, ms));
  const getirT = async (tok, url, hamUzun) => {
    try {
      const r = await fetch(url, {headers: {token: tok, Accept: 'application/json'}});
      const t = await r.text();
      let j = null;
      try { j = JSON.parse(t); } catch (e) { j = null; }
      const c = {http: r.status, govde: j};
      if (j === null) c.ham = t.slice(0, hamUzun || 300);
      return c;
    } catch (e) {
      return {http: 0, ag_hatasi: String((e && e.message) || e).slice(0, 200)};
    }
  };
  let T = null; let ilk = null; const denemeler = [];
  for (const tok of adaylar) {
    const r = await getirT(tok, `${mc}/vendor/${vid}/bulk/excel-list?page=1&limit=5`);
    denemeler.push(r.http);
    if (r.http >= 200 && r.http < 300) { T = tok; ilk = r; break; }
  }
  if (!T) return yok('yetki doğrulanamadı: oturum düşmüş olabilir, panelde yeniden giriş yapın', {denemeler});
  const getir = (url, hamUzun) => getirT(T, url, hamUzun);
  const listeUrl = `${mc}/vendor/${vid}/bulk/excel-list?page=1&limit=10&documentType=product_pool`;

  if (mod === 'kuru') {
    const cikti = {yetki: 'tamam', vendorId: vid};
    const g = await getir(listeUrl);
    cikti.gecmis_http = g.http;
    cikti.gecmis = (g.http >= 200 && g.http < 300) ? g.govde : ilk.govde;
    if (a.kategoriler && a.kategoriler.length) {
      const k = await getir(`${mc}/${vid}/category/tree/list`);
      cikti.kategori_http = k.http;
      const alt = (n) => n.subs || n.children || n.categories;
      const dugumler = [];
      const topla = (l, d) => {
        if (!Array.isArray(l) || d > 12) return;
        for (const n of l) { if (!n || typeof n !== 'object') continue; dugumler.push(n); topla(alt(n), d + 1); }
      };
      let liste = k.govde;
      if (liste && !Array.isArray(liste)) liste = liste.items || liste.data || liste.categories || [];
      topla(liste, 0);
      cikti.kategori_dugum = dugumler.length;
      cikti.kategori = {};
      for (const id of a.kategoriler) {
        const n = dugumler.find((x) => String(x.id) === String(id));
        if (!n) { cikti.kategori[id] = {bulundu: false}; continue; }
        const s = alt(n);
        cikti.kategori[id] = {bulundu: true, ad: String(n.name || n.title || '').slice(0, 80),
                              yaprak: !(Array.isArray(s) && s.length > 0)};
      }
    }
    return cikti;
  }

  if (mod === 'onkontrol') {
    const sonuc = []; let durdu = null;
    const kesin = (h) => h === 0 || h === 401 || h === 403 || h === 429;
    for (const s of a.satirlar) {
      const b = await getir(`${mc}/${vid}/product/pool/${encodeURIComponent(s.barkod)}/check`);
      await bekle(a.ara_ms);
      const k = await getir(`${mc}/${vid}/product/pool/vendorStockCode/${encodeURIComponent(s.stok)}/check`);
      await bekle(a.ara_ms);
      sonuc.push({satir: s.satir, barkod: s.barkod, stok: s.stok, barkod_http: b.http, stok_http: k.http});
      if (kesin(b.http) || kesin(k.http)) { durdu = `HTTP ${b.http}/${k.http} (satır ${s.satir})`; break; }
    }
    return {vendorId: vid, sonuc, durdu};
  }

  if (mod === 'yukle') {
    if (a.uygula !== true) return yok('yükleme için uygula bayrağı yok (dry-run): hiçbir şey gönderilmedi');
    let fd;
    try {
      const bayt = Uint8Array.from(atob(a.b64), (c) => c.charCodeAt(0));
      fd = new FormData();
      fd.append('file', new Blob([bayt], {type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}), a.ad);
    } catch (e) {
      return yok('dosya yüklemeye hazırlanamadı: ' + String((e && e.message) || e).slice(0, 120));
    }

    try {
      const r = await fetch(`${mc}/${vid}/product/pool/bulk/excel/upload`,
                            {method: 'POST', headers: {token: T, Accept: 'application/json'}, body: fd});
      const t = await r.text();
      let j = null;
      try { j = JSON.parse(t); } catch (e) { j = null; }
      return {vendorId: vid, http: r.status, govde: j === null ? {ham: t.slice(0, 500)} : j};
    } catch (e) {
      return {vendorId: vid, ag_hatasi: String((e && e.message) || e).slice(0, 200)};
    }
  }

  if (mod === 'izle') {
    const bitis = Date.now() + (a.bekle_sn || 0) * 1000;
    const biter = ['complated_process', 'completed_process', 'cancelled_process', 'timeout'];
    let is = null;
    for (;;) {
      is = await getir(`${mc}/vendor/${vid}/bulk/excel/show/${encodeURIComponent(a.id)}`);
      const res = is.govde && is.govde.result;
      if (is.http !== 200 || biter.includes(res) || Date.now() >= bitis) break;
      await bekle(5000);
    }
    const onizleme = await getir(`${mc}/${vid}/product/pool/bulk/${encodeURIComponent(a.id)}/result`);
    return {vendorId: vid, is, onizleme};
  }

  if (mod === 'sonuc') {
    if (!a.id) {
      const g = await getir(listeUrl);
      return {vendorId: vid, gecmis_http: g.http, gecmis: (g.http >= 200 && g.http < 300) ? g.govde : ilk.govde};
    }
    const is = await getir(`${mc}/vendor/${vid}/bulk/excel/show/${encodeURIComponent(a.id)}`);
    const onizleme = await getir(`${mc}/${vid}/product/pool/bulk/${encodeURIComponent(a.id)}/result`);
    const cikti = {vendorId: vid, is, onizleme};
    if (a.excel) {
      cikti.excel = {};
      for (const t of ['success', 'fail']) {
        const e = await getir(`${mc}/${vid}/product/pool/bulk/${encodeURIComponent(a.id)}/result/excel-export/${t}`, 1500);
        cikti.excel[t] = {http: e.http, govde: e.govde, ham: e.ham};
      }
    }
    return cikti;
  }

  if (mod === 'sablon') {
    const s = await getir(`${mc}/${vid}/product/pool/bulk/excel/${encodeURIComponent(a.kategori)}/download`, 1500);
    return {vendorId: vid, http: s.http, govde: s.govde, ham: s.ham};
  }

  return yok('bilinmeyen mod: ' + mod);
}"""


class DogrulamaHatasi(Exception):


    def __init__(self, mesaj, nasil="", ayrinti=None):
        super().__init__(mesaj)
        self.mesaj, self.nasil, self.ayrinti = mesaj, nasil, ayrinti or {}


class IzHatasi(Exception):
    pass


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s)).replace("ı", "i").replace("İ", "I")
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", s).strip().casefold()


def _metin(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _sayi(s):

    s = str(s).replace(" ", "").replace("₺", "").replace("TL", "")
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _kisa(s, n=200):
    s = str(s)
    return s if len(s) <= n else s[:n - 1] + "…"


def _kirmizi_mi(hucre):
    renk = getattr(getattr(hucre, "font", None), "color", None)
    rgb = getattr(renk, "rgb", None)
    return isinstance(rgb, str) and rgb.upper() == "FFFF0000"


def _simdi():
    return datetime.datetime.now().isoformat(timespec="seconds")


def dosya_dogrula(yol, azami_mb=AZAMI_MB, azami_satir=AZAMI_SATIR):

    f = Path(yol)
    if f.suffix.lower() != ".xlsx":
        raise DogrulamaHatasi(f"dosya uzantısı .xlsx değil ({f.suffix or 'uzantısız'})",
                              "İdefix kategori şablonundan doldurulmuş .xlsx dosyası verin (.xls/.csv kabul edilmez).")
    if not f.is_file():
        raise DogrulamaHatasi(f"dosya bulunamadı: {f}", "Dosya yolunu kontrol edin.")
    boyut = f.stat().st_size
    if boyut == 0:
        raise DogrulamaHatasi("dosya boş (0 bayt)", "Doldurulmuş şablonu yeniden üretin.")
    if boyut > int(azami_mb * 1024 * 1024):
        raise DogrulamaHatasi(f"dosya çok büyük ({boyut} bayt, sınır {azami_mb:g} MB)",
                              "Dosyayı küçültün veya parçalara bölün (--azami-mb ile sınır elle yükseltilebilir).")
    ham = f.read_bytes()
    if not zipfile.is_zipfile(io.BytesIO(ham)):
        raise DogrulamaHatasi("dosya geçerli bir .xlsx (zip) değil", "Dosya bozuk veya uzantısı değiştirilmiş; Excel'den yeniden kaydedin.")
    sha = hashlib.sha256(ham).hexdigest()

    import openpyxl
    try:
        wb = openpyxl.load_workbook(io.BytesIO(ham), read_only=True, data_only=True)
    except Exception as e:
        raise DogrulamaHatasi(f"Excel dosyası açılamadı ({type(e).__name__})", "Dosya bozuk; Excel'de açıp yeniden kaydedin.") from e
    try:
        ozet = _sayfayi_dogrula(wb, f.name, boyut, sha, azami_satir)
    finally:
        wb.close()
    ozet["_ham"] = ham
    return ozet


_AYRI_KOLONLAR = {_norm(c) for c in ("Ürün Adı", "Barkod", "Kategori", "Marka", "Satıcı Stok Kodu", "Idefix Satış Fiyatı",
                                      "Stok Adedi", "Görsel 1")}
_ZORUNLU_NORM = {_norm(c) for c in ZORUNLU_ORTAK}
_GORSEL_BICIM = re.compile(r"^https://\S+\.(jpe?g|png)(\?\S*)?$", re.IGNORECASE)


def _sayfayi_dogrula(wb, ad_dosya, boyut, sha, azami_satir):
    ana = next((n for n in wb.sheetnames if _norm(n) == _norm(ANA_SAYFA)), None)
    if ana is None:
        raise DogrulamaHatasi(f"şablon ana sayfası yok ('{ANA_SAYFA}')",
                              "Dosyayı İdefix'ten indirilen kategori şablonundan üretin; sayfa adını değiştirmeyin.",
                              {"sayfalar": wb.sheetnames[:10]})
    ws = wb[ana]
    if hasattr(ws, "reset_dimensions"):
        ws.reset_dimensions()
    satirlar_it = ws.iter_rows()
    try:
        baslik_hucreleri = next(satirlar_it)
    except StopIteration:
        raise DogrulamaHatasi("ana sayfa boş (başlık satırı yok)", "Doldurulmuş şablonu yeniden üretin.") from None

    kolonlar = {}
    for i, h in enumerate(baslik_hucreleri):
        ad = _metin(h.value)
        if ad and _norm(ad) not in kolonlar:
            kolonlar[_norm(ad)] = (i, ad, _kirmizi_mi(h))
    eksik = [c for c in CEKIRDEK if _norm(c) not in kolonlar]
    if eksik:
        raise DogrulamaHatasi("şablon başlık satırında zorunlu kolonlar yok: " + ", ".join(eksik),
                              "Başlık satırı (1. satır) şablondaki gibi kalmalı; kolon adlarını/sırasını değiştirmeyin.",
                              {"eksik_kolonlar": eksik})
    kolon_yok = [c for c in DENETIM + ["Piyasa Satış Fiyatı"] if _norm(c) not in kolonlar]
    i_ad, i_barkod, i_kat, i_marka, i_stok, i_fiyat, i_adet, i_kdv, i_g1 = (
        kolonlar[_norm(c)][0] for c in ("Ürün Adı", "Barkod", "Kategori", "Marka", "Satıcı Stok Kodu", "Idefix Satış Fiyatı",
                                        "Stok Adedi", "KDV", "Görsel 1"))
    gorseller = [(c, kolonlar[_norm(c)][0]) for c in GORSEL_KOLONLARI if _norm(c) in kolonlar]
    genel_zorunlu = [(v[1], v[0]) for k, v in kolonlar.items()
                     if (k in _ZORUNLU_NORM or v[2]) and k not in _AYRI_KOLONLAR]

    kritik, uyarilar = [], {}
    satirlar, barkodlar, stoklar, kategoriler = [], {}, {}, []
    n_veri = 0
    for no, hucreler in enumerate(satirlar_it, start=2):
        deger = [c.value for c in hucreler]
        if all(_metin(v) == "" for v in deger):
            continue
        n_veri += 1
        if n_veri > azami_satir:
            raise DogrulamaHatasi(f"satır sayısı sınırı aşıldı (>{azami_satir})",
                                  "Dosyayı parçalara bölün (en fazla --azami-satir kadar ürün satırı; varsayılan 200).",
                                  {"azami_satir": azami_satir})

        def ham_al(i, deger=deger):
            return deger[i] if i < len(deger) else None

        def al(i, deger=deger):
            return _metin(ham_al(i, deger))

        def sorun(kod, kolon, mesaj, kritik_mi, no=no):
            if kritik_mi:
                kritik.append({"satir": no, "kolon": kolon, "kod": kod, "mesaj": mesaj})
            else:
                uyarilar.setdefault((kod, kolon, mesaj), []).append(no)

        barkod, stok, ad_ = al(i_barkod), al(i_stok), al(i_ad)
        if not ad_:
            sorun("ad_bos", "Ürün Adı", "ürün adı boş", True)
        elif len(ad_) > AD_AZAMI:
            sorun("ad_uzun", "Ürün Adı", f"ürün adı {AD_AZAMI} karakteri aşıyor", False)
        if not barkod:
            sorun("barkod_bos", "Barkod", "barkod boş", True)
        else:
            if len(barkod) < BARKOD_AZ:
                sorun("barkod_kisa", "Barkod", f"barkod {BARKOD_AZ} karakterden kısa: {barkod}", True)
            if barkod in barkodlar:
                sorun("barkod_tekrar", "Barkod", f"barkod dosyada tekrar (ilk satır {barkodlar[barkod]}): {barkod}", True)
            barkodlar.setdefault(barkod, no)
            if isinstance(ham_al(i_barkod), (int, float)):
                sorun("barkod_sayisal", "Barkod", "barkod sayısal hücre (baştaki sıfırlar/bilimsel gösterim kaybolabilir; metin yapın)", False)
        if not stok:
            sorun("stok_kodu_bos", "Satıcı Stok Kodu", "satıcı stok kodu boş", True)
        else:
            if len(stok) < STOK_KODU_AZ:
                sorun("stok_kodu_kisa", "Satıcı Stok Kodu", f"stok kodu {STOK_KODU_AZ} karakterden kısa: {stok}", True)
            if stok in stoklar:
                sorun("stok_kodu_tekrar", "Satıcı Stok Kodu", f"stok kodu dosyada tekrar (ilk satır {stoklar[stok]}): {stok}", True)
            stoklar.setdefault(stok, no)
        kat = al(i_kat)
        if not kat:
            sorun("kategori_bos", "Kategori", "kategori boş", True)
        elif not re.fullmatch(r"\d+", kat):
            sorun("kategori_sayi_degil", "Kategori", f"kategori sayısal yaprak ID değil: {_kisa(kat, 40)}", True)
        elif kat not in kategoriler:
            kategoriler.append(kat)
        marka = al(i_marka)
        if not marka:
            sorun("marka_bos", "Marka", "marka boş", True)
        elif not re.fullmatch(r"\d+", marka):
            sorun("marka_id_degil", "Marka", "marka sayısal ID değil (şablon marka ID bekler)", False)
        fiyat = _sayi(al(i_fiyat))
        if fiyat is None or fiyat <= 0:
            sorun("fiyat_gecersiz", "Idefix Satış Fiyatı", f"satış fiyatı sayı değil/≤0: {_kisa(al(i_fiyat), 40)}", True)
        adet = _sayi(al(i_adet))
        if adet is None or adet < 0 or int(adet) != adet:
            sorun("stok_adedi_gecersiz", "Stok Adedi", f"stok adedi negatif olmayan tam sayı değil: {_kisa(al(i_adet), 40)}", True)
        kdv = al(i_kdv)
        if kdv and kdv not in KDV_DEGERLERI:
            sorun("kdv_liste_disi", "KDV", f"KDV şablon listesi (0,1,10,20) dışında: {kdv}", False)
        if not al(i_g1):
            sorun("gorsel1_bos", "Görsel 1", "ilk görsel boş (görsel zorunlu)", True)
        for gad, gi in gorseller:
            if al(gi) and not _GORSEL_BICIM.match(al(gi)):
                sorun("gorsel_bicim", gad, "görsel https ve .jpg/.jpeg/.png olmalı", False)
        for kad, ki in genel_zorunlu:
            if al(ki) == "":
                sorun("zorunlu_bos", kad, "zorunlu (kırmızı) kolon boş", False)
        satirlar.append({"satir": no, "barkod": barkod, "stok": stok})

    if n_veri == 0:
        raise DogrulamaHatasi("dosyada ürün satırı yok (yalnız başlık)", "Doldurulmuş şablonu yeniden üretin.")
    uyari_listesi = [{"kod": k[0], "kolon": k[1], "mesaj": k[2], "adet": len(v), "satirlar": v[:10]} for k, v in uyarilar.items()]
    if kolon_yok:
        uyari_listesi.append({"kod": "kolon_yok", "kolon": ", ".join(kolon_yok), "mesaj": "şablon sürümünde bu kolonlar yok",
                              "adet": len(kolon_yok), "satirlar": []})
    if len(kategoriler) > 1:
        uyari_listesi.append({"kod": "coklu_kategori", "kolon": "Kategori", "mesaj": "dosyada birden çok kategori var (şablonlar tek kategoridir)",
                              "adet": len(kategoriler), "satirlar": []})
    ozet = {"ad": ad_dosya, "boyut_bayt": boyut, "sha256": sha, "ana_sayfa": ana, "satir_sayisi": n_veri,
            "kategori_idleri": kategoriler, "satirlar": satirlar, "kritik_toplam": len(kritik),
            "kritik": kritik[:50], "uyarilar": uyari_listesi[:50]}
    if kritik:
        raise DogrulamaHatasi(f"{len(kritik)} kritik satır sorunu (yükleme yapılmaz)",
                              "Dosyadaki satırları düzeltip yeniden deneyin (ayrıntı: sonuc.dogrulama.kritik).", ozet)
    return ozet


def iz_oku():
    if not IZ_YOLU.exists():
        return {}
    try:
        veri = json.loads(IZ_YOLU.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise IzHatasi(f"iz dosyası okunamadı ({type(e).__name__}): {_gorece(IZ_YOLU)}") from e
    if not isinstance(veri, dict) or not isinstance(veri.get("kayitlar"), dict):
        raise IzHatasi(f"iz dosyasının biçimi geçersiz: {_gorece(IZ_YOLU)}")
    return veri["kayitlar"]


def iz_yaz(sha, kayit):
    kayitlar = iz_oku()
    kayitlar[sha] = kayit
    gecici = IZ_YOLU.with_suffix(".tmp")
    try:
        IZ_YOLU.parent.mkdir(parents=True, exist_ok=True)
        gecici.write_text(json.dumps({"surum": 1, "kayitlar": kayitlar}, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(gecici, IZ_YOLU)
    except OSError as e:
        raise IzHatasi(f"iz dosyası yazılamadı ({type(e).__name__}): {_gorece(IZ_YOLU)}") from e


def calistir(arg):

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {"hata": "playwright kurulu değil: `pip install playwright` gerekli", "gonderilmedi": True}
    with sync_playwright() as p:
        try:
            br = p.chromium.connect_over_cdp(CDP, timeout=15000)
        except Exception as e:
            return {"hata": f"Chrome CDP 9222'ye bağlanılamadı ({type(e).__name__}): sunucudaki panel Chrome'unu başlatın",
                    "gonderilmedi": True}
        try:
            sayfa = next((pg for c in br.contexts for pg in c.pages
                          if PANEL_ANAHTAR in (pg.url or "") and "/auth/" not in (pg.url or "")), None)
            if sayfa is None:
                return {"hata": "açık İdefix panel sekmesi yok / giriş ekranında: satici.idefix.com'a giriş yapıp sekmeyi açık bırakın",
                        "gonderilmedi": True}
            try:
                return sayfa.evaluate(JS, arg)
            except Exception as e:
                return {"hata": f"sekme içi çalıştırma başarısız ({type(e).__name__}): {_kisa(e, 120)}"}
        finally:
            br.close()


def cikti(durum, mesaj, yukleme_id=None, sonuc=None, hata=None, gonderildi=_IZLE):
    return {"durum": durum, "mesaj": mesaj, "gonderildi": _GONDERIM["d"] if gonderildi is _IZLE else gonderildi,
            "yukleme_id": yukleme_id, "sonuc": sonuc if sonuc is not None else {}, "hata": hata}


def _gorece(yol):

    p = Path(yol)
    try:
        return p.resolve().relative_to(Path(__file__).resolve().parents[1]).as_posix()
    except (ValueError, OSError):
        return p.name


def _arg(a, mod, **ek):

    return dict({"mc": MC, "mod": mod, "uygula": bool(getattr(a, "uygula", False))}, **ek)


def _hata_cikti(neden, nasil, sonuc=None, yukleme_id=None):
    return cikti("hata", neden, yukleme_id, sonuc, f"{neden} → {nasil}" if nasil else neden)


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


def yaz(c):
    print(_sir_temizle(json.dumps(c, ensure_ascii=False, indent=1)))


def _is_ozet(govde):
    if not isinstance(govde, dict):
        return {}
    o = {k: govde[k] for k in IS_ALANLARI if k in govde}
    if o.get("result") in RESULT_ACIKLAMA:
        o["result_aciklama"] = RESULT_ACIKLAMA[o["result"]]
    return o


def _gecmis_ozet(govde, adet=10):
    liste = govde
    if isinstance(govde, dict):
        liste = govde.get("items")
        if not isinstance(liste, list):
            liste = govde.get("data") if isinstance(govde.get("data"), list) else []
    if not isinstance(liste, list):
        return []
    cikan = []
    for it in liste:
        if not isinstance(it, dict):
            continue
        if "documentType" in it and it.get("documentType") != "product_pool":
            continue
        cikan.append(_is_ozet(it))
        if len(cikan) >= adet:
            break
    return cikan


def _bul(satir, adaylar):
    norm = {_norm(k): v for k, v in satir.items()}
    for a in adaylar:
        if _norm(a) in norm and norm[_norm(a)] not in (None, ""):
            return _kisa(norm[_norm(a)], 60)
    return None


def ozetle_onizleme(veri):

    if isinstance(veri, dict):
        for k in ("items", "rows", "data", "result"):
            if isinstance(veri.get(k), list):
                veri = veri[k]
                break
    if not isinstance(veri, list):
        return {"okundu": False, "neden": f"beklenmeyen yanıt şekli ({type(veri).__name__})"}
    satirlar = [x for x in veri if isinstance(x, dict)]
    gecerli = sum(1 for r in satirlar if r.get("isValid") is True)
    hatali = [r for r in satirlar if r.get("isValid") is False]
    ornek = []
    for r in hatali[:20]:
        msg = r.get("errorMessage") or r.get("errorMessages") or r.get("message") or ""
        if isinstance(msg, list):
            msg = "; ".join(str(m) for m in msg)
        alan = r.get("failedFields")
        if isinstance(alan, str):
            alan = [alan]
        ornek.append({"barkod": _bul(r, ("Barkod", "barcode", "barkod")), "hata": _kisa(msg, 200),
                      "alanlar": [_kisa(x, 60) for x in alan[:10]] if isinstance(alan, list) else None})
    return {"okundu": True, "toplam": len(satirlar), "gecerli": gecerli, "hatali": len(hatali),
            "belirsiz": len(satirlar) - gecerli - len(hatali), "ornek_hatalar": ornek,
            "satir_anahtarlari": list(satirlar[0].keys())[:40] if satirlar else []}


def _http_sinifi(h):
    if isinstance(h, int) and 200 <= h < 300:
        return "mevcut"
    if h in (400, 404, 410, 422):
        return "yok"
    return "belirsiz"


def onkontrol_degerlendir(r, satirlar):
    if not isinstance(r, dict) or "hata" in r:
        neden = r.get("hata") if isinstance(r, dict) else "yanıt anlaşılamadı"
        return {"yapildi": False, "neden": neden, "temiz": False}
    kayit = r.get("sonuc") if isinstance(r.get("sonuc"), list) else []
    mevcut_barkod, mevcut_stok, belirsiz, dagilim = [], [], 0, {}
    for k in kayit:
        for alan, hedef in (("barkod_http", mevcut_barkod), ("stok_http", mevcut_stok)):
            h = k.get(alan)
            dagilim[str(h)] = dagilim.get(str(h), 0) + 1
            s = _http_sinifi(h)
            if s == "mevcut":
                hedef.append({"satir": k.get("satir"), "barkod": k.get("barkod"), "stok": k.get("stok")})
            elif s == "belirsiz":
                belirsiz += 1
    tamam = len(kayit) == len(satirlar) and not r.get("durdu")
    return {"yapildi": True, "kontrol_edilen": len(kayit), "toplam": len(satirlar),
            "barkod_havuzda": mevcut_barkod[:50], "stok_kodu_havuzda": mevcut_stok[:50], "belirsiz": belirsiz,
            "http_dagilimi": dagilim, "durdu": r.get("durdu"),
            "temiz": bool(tamam and not mevcut_barkod and not mevcut_stok and belirsiz == 0),
            "not": "200 = havuzda mevcut; 400/404/410/422 = yok; diğerleri belirsiz sayılır"}


def _panel_sorunu(r, beklenen):
    if not isinstance(r, dict):
        return "panel yanıtı anlaşılamadı", "Chrome oturumunu ve sekmeyi kontrol edip yeniden deneyin."
    if "hata" in r:
        return _kisa(r["hata"], 300), "Sunucudaki panel Chrome sekmesini (satici.idefix.com, CDP 9222) kontrol edin."
    vid = str(r.get("vendorId") or "")
    if beklenen and vid != str(beklenen):
        return (f"panel beklenen satıcı hesabına açık değil (beklenen {beklenen}, bulunan {vid or 'yok'})",
                "Doğru İdefix satıcı hesabıyla giriş yapın (başka hesaba ürün oluşturulmaz).")
    return None


def yukle_akisi(a):
    try:
        d = dosya_dogrula(a.dosya, a.azami_mb, a.azami_satir)
    except DogrulamaHatasi as e:
        return _hata_cikti(f"dosya doğrulanamadı: {e.mesaj}", e.nasil,
                           {"mod": "uygula" if a.uygula else "kuru", "dogrulama": e.ayrinti, "yapilmayanlar": ["ağa hiç çıkılmadı"]}), 2

    uyarilar = list(d["uyarilar"])
    iz_sorunu = None
    try:
        onceki = iz_oku().get(d["sha256"])
    except IzHatasi as e:
        onceki, iz_sorunu = None, str(e)
    if iz_sorunu:
        if a.uygula:
            return _hata_cikti("mükerrer iz dosyası kullanılamıyor", f"{iz_sorunu}; onarın/taşıyın (aynı dosyanın iki kez gönderilmesini önleyen koruma çalışamaz)",
                               {"mod": "uygula"}), 1
        uyarilar.append({"kod": "iz_bozuk", "kolon": "", "mesaj": iz_sorunu, "adet": 1, "satirlar": []})
    engel_iz = bool(onceki and onceki.get("durum") in BLOKE_DURUMLAR)
    if engel_iz:
        uyarilar.append({"kod": "daha_once_yuklendi", "kolon": "", "adet": 1, "satirlar": [],
                         "mesaj": f"aynı içerik daha önce gönderilmiş (durum {onceki.get('durum')}, id {onceki.get('yukleme_id')}, {onceki.get('zaman')})"})
        if a.uygula and not a.tekrar_yukle:
            return _hata_cikti("bu dosya daha önce gönderilmiş", f"yükleme kimliği {onceki.get('yukleme_id')}; önce `--sonuc --id` ile sonucu "
                               "kontrol edin; bilinçli tekrar için --tekrar-yukle", {"mod": "uygula", "onceki": onceki}), 1

    dosya_ozet = {k: d[k] for k in ("ad", "boyut_bayt", "sha256", "ana_sayfa", "satir_sayisi", "kategori_idleri")}
    sonuc = {"mod": "uygula" if a.uygula else "kuru", "dosya": dosya_ozet, "dogrulama": {"kritik": [], "uyarilar": uyarilar}}

    r = calistir(_arg(a, "kuru", kategoriler=d["kategori_idleri"][:10]))
    sorun = _panel_sorunu(r, a.vendor_id)
    if sorun:
        return _hata_cikti(sorun[0], sorun[1], sonuc), 1
    kat = {}
    for kid, k in (r.get("kategori") or {}).items():
        kat[kid] = k
        if not k.get("bulundu") and r.get("kategori_dugum"):
            uyarilar.append({"kod": "kategori_yetkisiz", "kolon": "Kategori", "adet": 1, "satirlar": [],
                             "mesaj": f"kategori {kid} yetkili kategori ağacında yok (VENDOR_CATEGORY_ACCESS_DENIED riski)"})
        elif k.get("bulundu") and not k.get("yaprak"):
            uyarilar.append({"kod": "kategori_yaprak_degil", "kolon": "Kategori", "adet": 1, "satirlar": [],
                             "mesaj": f"kategori {kid} yaprak değil (alt kategorisi var; ürün açılamaz)"})
    sonuc["panel"] = {"vendor_id": str(r.get("vendorId")), "yetki": r.get("yetki"), "kategori": kat,
                      "kategori_dugum": r.get("kategori_dugum"), "gecmis_son": _gecmis_ozet(r.get("gecmis"), 5)}

    if a.onkontrol_yok:
        onk = {"yapildi": False, "neden": "--onkontrol-yok ile atlandı", "temiz": None}
    else:
        onk = onkontrol_degerlendir(calistir(_arg(a, "onkontrol", satirlar=d["satirlar"], ara_ms=ONKONTROL_ARA_MS)), d["satirlar"])
    sonuc["onkontrol"] = onk
    mukerrer = bool(onk.get("barkod_havuzda") or onk.get("stok_kodu_havuzda"))

    onk_eksik = (not a.onkontrol_yok) and (not onk.get("yapildi") or bool(onk.get("belirsiz")) or bool(onk.get("durdu"))
                                          or onk.get("kontrol_edilen") != onk.get("toplam"))
    sonuc["uygulanabilir"] = not (engel_iz or mukerrer or onk_eksik)

    if not a.uygula:
        sonuc["yapilmayanlar"] = ["POST atılmadı", "ürün oluşturulmadı", "iz dosyasına yazılmadı"]
        sonuc["uygula_komutu"] = f'python -X utf8 scripts/idefix_urun_yukle.py "{a.dosya}" --uygula'
        sonuc["uyari"] = GERI_ALMA_UYARISI
        durum_notu = "" if sonuc["uygulanabilir"] else " DİKKAT: bu haliyle --uygula reddedilir (sonuc.onkontrol / dogrulama.uyarilar'a bakın)."
        return cikti("kuru", f"KURU ÇALIŞTIRMA: {d['satir_sayisi']} ürün satırı doğrulandı, hiçbir şey yüklenmedi. "
                     f"Gerçek yükleme için --uygula.{durum_notu}", None, sonuc), 0


    if mukerrer and not a.mukerrer_yoksay:
        return _hata_cikti("dosyadaki barkod/stok kodlarından bazıları havuzda ZATEN var",
                           "ayrıntı sonuc.onkontrol; satırları çıkarın veya bilinçli devam için --mukerrer-yoksay", sonuc), 1
    if onk_eksik:
        return _hata_cikti("havuz ön kontrolü tamamlanamadı/belirsiz",
                           "ağ/oturumu kontrol edip yeniden deneyin; atlamak için --onkontrol-yok (önerilmez)", sonuc), 1

    print("UYARI: " + GERI_ALMA_UYARISI, file=sys.stderr)
    kayit = {"dosya": d["ad"], "satir": d["satir_sayisi"], "durum": "gonderiliyor", "yukleme_id": None, "zaman": _simdi()}
    try:
        iz_yaz(d["sha256"], kayit)
    except IzHatasi as e:
        return _hata_cikti("kalıcı iz yazılamadı, yükleme YAPILMADI", f"{e}; izin/dizin sorununu giderin", sonuc), 1


    _GONDERIM["d"] = None
    y = calistir(_arg(a, "yukle", ad=d["ad"], b64=base64.b64encode(d["_ham"]).decode()))
    sinif, yid, aciklama = _yukleme_siniflandir(y)
    _GONDERIM["d"] = {"kabul": True, "belirsiz": None}.get(sinif, False)
    kayit.update({"durum": sinif, "yukleme_id": yid, "zaman": _simdi(), "not": _sir_temizle(str(aciklama))})
    iz_uyari = None
    try:
        iz_yaz(d["sha256"], kayit)
    except IzHatasi as e:
        iz_uyari = str(e)
    if iz_uyari:
        sonuc["iz_uyarisi"] = iz_uyari + " — yükleme kimliğini elle kaydedin"

    if sinif == "gonderilmedi":
        return _hata_cikti("yükleme GÖNDERİLMEDİ", f"{aciklama}; sorunu giderip yeniden deneyebilirsiniz", sonuc), 1
    if sinif == "reddedildi":
        return _hata_cikti("panel yüklemeyi REDDETTİ", f"{aciklama}; dosyayı düzeltip yeniden deneyebilirsiniz", sonuc), 1
    if sinif == "belirsiz":
        return _hata_cikti("yükleme sonucu BELİRSİZ — YENİDEN GÖNDERMEYİN",
                           f"{aciklama}; önce `--sonuc` ile panel geçmişine bakın (dosya adı {d['ad']})", sonuc), 1

    sonuc["yukleme"] = {"id": yid, "belge_turu": (y.get("govde") or {}).get("documentType"), "sonuc": (y.get("govde") or {}).get("result")}
    sonuc["uyari"] = GERI_ALMA_UYARISI
    if a.bekle <= 0:
        return cikti("bekliyor", f"Yükleme kabul edildi (id {yid}); sonuç için `--sonuc --id {yid}`.", yid, sonuc), 0
    iz = calistir(_arg(a, "izle", id=yid, bekle_sn=a.bekle))
    if not isinstance(iz, dict) or "hata" in iz or not isinstance(iz.get("is"), dict) or iz["is"].get("http") != 200:
        sonuc["izleme_uyarisi"] = "iş durumu okunamadı (yükleme kabul edilmişti)"
        return cikti("bekliyor", f"Yükleme kabul edildi (id {yid}) ama durum okunamadı; `--sonuc --id {yid}` ile bakın.", yid, sonuc), 0
    return _sonuc_degerlendir(yid, iz, sonuc)


def _yukleme_siniflandir(y):

    if not isinstance(y, dict):
        return "belirsiz", None, "panel yanıtı anlaşılamadı"
    if y.get("gonderilmedi"):
        return "gonderilmedi", None, _kisa(y.get("hata", "gönderim başlamadı"), 200)
    if y.get("ag_hatasi") or "hata" in y or not isinstance(y.get("http"), int):
        return "belirsiz", None, _kisa(y.get("ag_hatasi") or y.get("hata") or "yanıt yok", 200)
    http, govde = y["http"], y.get("govde") if isinstance(y.get("govde"), dict) else {}
    if 200 <= http < 300:
        yid = govde.get("id")
        if yid not in (None, "") and govde.get("documentType", "product_pool") == "product_pool":
            return "kabul", str(yid), "kabul edildi"
        return "belirsiz", None, f"HTTP {http} ama yükleme kimliği/türü beklenen gibi değil"
    msg = govde.get("message") or ""
    if not msg and isinstance(govde.get("violations"), list):
        msg = "; ".join(str(v.get("title", "")) for v in govde["violations"][:3] if isinstance(v, dict))
    msg = msg or govde.get("ham") or "ayrıntı yok"
    if 400 <= http < 500:
        return "reddedildi", None, f"HTTP {http}: {_kisa(msg, 160)}"
    return "belirsiz", None, f"HTTP {http}: {_kisa(msg, 160)}"


def _sonuc_degerlendir(yid, iz, sonuc):
    is_ = _is_ozet(iz["is"].get("govde"))
    oz = iz.get("onizleme") if isinstance(iz.get("onizleme"), dict) else {}
    onz = (ozetle_onizleme(oz.get("govde")) if oz.get("http") == 200
           else {"okundu": False, "neden": f"önizleme okunamadı (HTTP {oz.get('http')})"})
    sonuc["is"], sonuc["onizleme"] = is_, onz
    res = is_.get("result")
    aciklama = RESULT_ACIKLAMA.get(res, str(res))
    if res in TAMAM_SONUCLARI:


        def _sayi(v):
            try:
                return int(v)
            except (TypeError, ValueError):
                return None
        ic, fc = _sayi(is_.get("itemCount")), _sayi(is_.get("failedCount"))
        hatali = max(fc or 0, (onz.get("hatali") or 0) if onz.get("okundu") else 0)
        gecerli = onz.get("gecerli") if onz.get("okundu") else (ic - fc if ic is not None and fc is not None else None)
        sayac = (f" Toplam {ic if ic is not None else onz.get('toplam')}, geçerli {gecerli}, hatalı {hatali}."
                 if (ic is not None or onz.get("okundu")) else "")
        if hatali and gecerli == 0:
            return cikti("hata", f"İş tamamlandı ama TÜM satırlar reddedildi (id {yid}).{sayac} Ayrıntı sonuc.onizleme.ornek_hatalar.", yid,
                         sonuc, f"{hatali} satır başarısız → sonuç Excel'i için `--sonuc --id {yid} --excel-linki`; dosyayı düzeltin"), 1
        if hatali:
            sonuc["kismi_basarili"] = True
            return cikti("hata", f"İş tamamlandı ama KISMEN başarısız (id {yid}).{sayac}", yid, sonuc,
                         f"{hatali} satır düştü → `--sonuc --id {yid} --excel-linki` ile hatalı satırları alın; YALNIZ o satırları "
                         "düzeltip yeniden yükleyin (başarılı satırları tekrar göndermeyin)"), 1
        if fc is None and not onz.get("okundu"):
            return cikti("bekliyor", f"İş tamamlandı (id {yid}) ama satır sonucu DOĞRULANAMADI (sayaç yok, önizleme okunamadı); "
                         f"`--sonuc --id {yid} --excel-linki` ile bakın.", yid, sonuc), 0
        return cikti("ok", f"İş tamamlandı (id {yid}).{sayac} Sonraki adım: eşleşme onayı ve fiyat/stok.", yid, sonuc), 0
    if res in ("cancelled_process", "timeout"):
        return cikti("hata", f"İş {aciklama} (id {yid}).", yid, sonuc, f"panelde iş durumuna bakın; `--sonuc --id {yid}`"), 1
    return cikti("bekliyor", f"İş {aciklama} (id {yid}); işlenmeye devam ediyor. Kontrol: `--sonuc --id {yid}`.", yid, sonuc), 0


def sonuc_akisi(a):
    _GONDERIM["d"] = None if a.id else False
    try:
        yerel = iz_oku()
        iz_uyari = None
    except IzHatasi as e:
        yerel, iz_uyari = {}, str(e)
    son_yerel = sorted(yerel.values(), key=lambda k: str(k.get("zaman")), reverse=True)[:5]
    if a.id:
        son_yerel = [k for k in yerel.values() if str(k.get("yukleme_id")) == a.id]
    r = calistir(_arg(a, "sonuc", id=a.id, excel=bool(a.excel_linki)))
    sorun = _panel_sorunu(r, a.vendor_id)
    if sorun:
        return _hata_cikti(sorun[0], sorun[1], {"mod": "sonuc", "yerel_iz": son_yerel}), 1
    sonuc = {"mod": "sonuc", "yerel_iz": son_yerel}
    if iz_uyari:
        sonuc["iz_uyarisi"] = iz_uyari
    if not a.id:
        sonuc["gecmis"] = _gecmis_ozet(r.get("gecmis"), 10)
        return cikti("ok", f"Son {len(sonuc['gecmis'])} 'Yeni ürün yükle' işi listelendi.", None, sonuc), 0
    is_http = (r.get("is") or {}).get("http")
    if is_http != 200:
        return _hata_cikti(f"iş {a.id} okunamadı (HTTP {is_http})", "kimliği kontrol edin; geçmiş için `--sonuc`", sonuc), 1
    _GONDERIM["d"] = True
    if a.excel_linki:
        sonuc["excel_linkleri"] = {t: (v.get("govde") if isinstance(v.get("govde"), str) else v.get("ham"))
                                   for t, v in (r.get("excel") or {}).items() if v.get("http") == 200}
    return _sonuc_degerlendir(a.id, r, sonuc)


def sablon_akisi(a):
    r = calistir(_arg(a, "sablon", kategori=a.sablon))
    sorun = _panel_sorunu(r, a.vendor_id)
    if sorun:
        return _hata_cikti(sorun[0], sorun[1], {"mod": "sablon"}), 1
    govde = r.get("govde")
    url = govde.get("url") if isinstance(govde, dict) else None
    if r.get("http") != 200 or not isinstance(url, str) or not url:
        return _hata_cikti(f"şablon bağlantısı alınamadı (HTTP {r.get('http')})",
                           "kategori ID'sinin yaprak ve satıcıya yetkili olduğunu kontrol edin", {"mod": "sablon", "kategori_id": a.sablon}), 1
    ad = url.split("?")[0].rstrip("/").rsplit("/", 1)[-1]
    return cikti("ok", f"Kategori {a.sablon} için taze şablon bağlantısı alındı (indirilmedi).", None,
                 {"mod": "sablon", "kategori_id": a.sablon, "dosya_adi": ad, "url": url}), 0


class _JsonArgumanAyristirici(argparse.ArgumentParser):
    def error(self, message):
        yaz(cikti("hata", f"argüman hatası: {message}", None, {}, f"{message} → --help ile kullanımı görün"))
        sys.exit(2)


def _ayristirici():
    ap = _JsonArgumanAyristirici(
        prog="idefix_urun_yukle.py", add_help=False, formatter_class=argparse.RawDescriptionHelpFormatter,
        usage="idefix_urun_yukle.py [dosya.xlsx] [--uygula] [--sonuc [--id ID]] [--sablon KATEGORI_ID] [seçenekler]",
        description=("İdefix 'Yeni ürün yükle' (ürün havuzu) Excel yükleyicisi. Kategori şablonundan doldurulmuş .xlsx dosyasını "
                     "açık İdefix panel sekmesinin içinden yükler.\nVarsayılan DRY-RUN'dır: hiçbir ürün oluşturmaz; "
                     "gerçek yükleme yalnız --uygula ile yapılır.\n" + GERI_ALMA_UYARISI),
        epilog=("Örnekler:\n  idefix_urun_yukle.py dosya.xlsx            kuru çalıştırma (çevrimdışı doğrulama + yan etkisiz GET'ler)\n"
                "  idefix_urun_yukle.py dosya.xlsx --uygula   GERÇEK yükleme (geri alınamaz)\n"
                "  idefix_urun_yukle.py --sonuc --id ID    iş sonucu/önizleme\n"
                "Çıktı tek JSON: durum kuru|ok|hata|bekliyor. Çıkış kodu: 0 başarı/kuru/bekliyor, 1 hata, 2 argüman/dosya."))
    for baslik, ad in (("_positionals", "argümanlar"), ("_optionals", "seçenekler")):
        grup = getattr(ap, baslik, None)
        if grup is not None:
            grup.title = ad
    ap.add_argument("-h", "--help", action="help", help="bu yardım iletisini göster ve çık")
    ap.add_argument("dosya", nargs="?", help="doldurulmuş kategori şablonu (.xlsx)")
    ap.add_argument("--uygula", action="store_true",
                    help="GERÇEK yükleme yapar. Yaratma idempotent DEĞİLDİR, otomatik yeniden deneme yoktur ve havuz "
                         "ürünleri için silme/geri alma ucu YOKTUR; yanlış ürünler yalnız İdefix destek ile kaldırılır.")
    ap.add_argument("--sonuc", action="store_true", help="yükleme geçmişini (veya --id ile bir işin sonucunu) oku; yükleme yapmaz")
    ap.add_argument("--id", default="", help="--sonuc ile: yükleme kimliği (yalnız rakam)")
    ap.add_argument("--excel-linki", action="store_true", help="--sonuc --id ile: başarılı/başarısız satırların Excel bağlantılarını da getir")
    ap.add_argument("--sablon", metavar="KATEGORI_ID", default="", help="yaprak kategori için taze şablon bağlantısını yazdır (indirmez)")
    ap.add_argument("--azami-satir", type=int, default=AZAMI_SATIR, help=f"dosyadaki azami ürün satırı (varsayılan {AZAMI_SATIR})")
    ap.add_argument("--azami-mb", type=float, default=AZAMI_MB, help=f"azami dosya boyutu MB (varsayılan {AZAMI_MB:g}; panel sınırı bilinmiyor)")
    ap.add_argument("--bekle", type=int, default=60, help="--uygula sonrası iş bitişini en çok bu kadar saniye izle; 0 = izleme (varsayılan 60)")
    ap.add_argument("--vendor-id", default=BEKLENEN_VENDOR, help=f"beklenen satıcı kimliği; panel başka hesaba açıksa durur (varsayılan {BEKLENEN_VENDOR})")
    ap.add_argument("--onkontrol-yok", action="store_true", help="havuz ön kontrolünü (barkod/stok kodu GET'leri) atla — önerilmez")
    ap.add_argument("--mukerrer-yoksay", action="store_true", help="havuzda zaten var görünen barkod/stok kodlarına rağmen --uygula'ya izin ver")
    ap.add_argument("--tekrar-yukle", action="store_true", help="aynı içerik daha önce gönderilmiş olsa da --uygula'ya izin ver (bilinçli tekrar)")
    return ap


def _argumanlari_denetle(ap, a):
    if a.sonuc:
        if a.dosya or a.uygula or a.sablon:
            ap.error("--sonuc ile dosya/--uygula/--sablon birlikte verilmez")
    elif a.sablon:
        if a.dosya or a.uygula:
            ap.error("--sablon ile dosya/--uygula birlikte verilmez")
        if not re.fullmatch(r"\d{1,12}", a.sablon):
            ap.error("--sablon kategori kimliği yalnız rakam olmalı")
    else:
        if not a.dosya:
            ap.error("dosya gerekli (veya --sonuc / --sablon)")
        if a.id or a.excel_linki:
            ap.error("--id/--excel-linki yalnız --sonuc ile kullanılır")
    if a.id and not re.fullmatch(r"\d{1,12}", a.id):
        ap.error("--id yalnız rakam olmalı")
    if a.excel_linki and not a.id:
        ap.error("--excel-linki için --id gerekli")
    if a.azami_satir < 1 or a.azami_mb <= 0 or not 0 <= a.bekle <= 600:
        ap.error("--azami-satir>=1, --azami-mb>0, 0<=--bekle<=600 olmalı")


def main(argv=None):
    _GONDERIM["d"] = False
    ap = _ayristirici()
    try:
        a = ap.parse_args(argv)
        _argumanlari_denetle(ap, a)
    except SystemExit as e:
        return int(e.code or 0)
    try:
        if a.sonuc:
            c, kod = sonuc_akisi(a)
        elif a.sablon:
            c, kod = sablon_akisi(a)
        else:
            c, kod = yukle_akisi(a)
    except Exception as e:
        c, kod = _hata_cikti(f"beklenmeyen hata: {type(e).__name__}: {_kisa(e, 150)}",
                             "hiçbir yükleme tamamlandı varsayılmasın; `--sonuc` ile panel geçmişini kontrol edin"), 1
    yaz(c)
    return kod


if __name__ == "__main__":
    sys.exit(main())
