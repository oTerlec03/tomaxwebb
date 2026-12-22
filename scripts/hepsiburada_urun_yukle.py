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

KOK = Path(__file__).resolve().parent.parent
TABAN = "https://mpop.hepsiburada.com"
CDP_ADRESI = "http://127.0.0.1:9222"
YOLLAR = {
    "kontrol": "/transformation-stream/api/excel/check-format",
    "yukle": "/file-cloud-api/api/imports/excels",
    "gecmis": "/file-cloud-api/api/histories",
    "hata_ozet": "/process/api/processes/{id}/error-details",
    "hata_liste": "/process/api/processes/v2/{id}/errors",
    "urun": "/product/api/products/v2/product-feed-page",
}
AZAMI_BAYT = 10 * 1024 * 1024
ARDISIK_BOS_SINIRI = 10
VARSAYILAN_AZAMI_SATIR = 500
SKU_SORGU_SINIRI = 200
HUCRE_AZAMI = 32767
BOS_SONRASI_TARAMA = 2000
DEFTER_YOLU = KOK / "data" / "hb_urun_yukle_defteri.jsonl"
DURAKLATMA_BAYRAGI = KOK / "data" / "hb_pause.flag"
VARSAYILAN_BEKLE_SN = 45
IZLEME_ARALIGI_MS = 3000
HATA_ORNEK_SINIRI = 20
LISTE_SINIRI = 40


JS = r"""async (a) => {
  const XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
  const TABAN = a.taban;
  const cerez = (n) => {
    const m = document.cookie.match(new RegExp('(?:^|; )' + n + '=([^;]*)'));
    if (!m) return '';
    try { return decodeURIComponent(m[1]); } catch (e) { return m[1]; }
  };
  const oku = async (r) => {
    const t = await r.text();
    try { return JSON.parse(t); } catch (e) { return {ham: t.slice(0, 400)}; }
  };
  const uyu = (ms) => new Promise((res) => setTimeout(res, ms));
  const git = async (url, ayar, ms) => {
    const c = new AbortController();
    const z = setTimeout(() => c.abort(), ms);
    try {
      const r = await fetch(url, Object.assign({}, ayar, {signal: c.signal}));
      return {durum: r.status, govde: await oku(r)};
    } finally { clearTimeout(z); }
  };
  const hatayaz = (e) => String((e && e.name) || 'Hata') + ': ' + String((e && e.message) || e).slice(0, 160);
  const liste = (g) => {
    const bak = (o, d) => {
      if (Array.isArray(o)) return o;
      if (!o || typeof o !== 'object' || d > 3) return null;
      if (Array.isArray(o.content)) return o.content;
      for (const k of ['data', 'items', 'results', 'histories']) { const r = bak(o[k], d + 1); if (r) return r; }
      return null;
    };
    return bak(g, 0) || [];
  };
  const kimlik = (r) => {
    if (!r) return '';
    const v = (r.id !== undefined && r.id !== null) ? r.id : r.processId;
    return (v === undefined || v === null) ? '' : String(v);
  };
  const gecmisUrl = (boyut) => TABAN + a.yol.gecmis + '?page=0&size=' + boyut + '&sort=createdAt,desc&type=IMPORT&fastListing=false';

  let jeton = '';
  let kaynak = '';
  const basliklar = () => ({Authorization: 'Bearer ' + jeton, Accept: 'application/json, text/plain, */*', 'Accept-Language': 'tr-TR,tr;q=0.9'});


  const getBas = () => Object.assign(basliklar(), {'Content-Type': 'application/json'});
  const jetonIste = async (taze) => {
    let t = taze ? '' : (localStorage.getItem('token:productappservice') || '');
    let k = 'localStorage';
    if (!t) {
      k = 'exchange';
      const h = {'hb-source-app': 'merchant-portal-root-app', Accept: 'application/json'};
      const tt = cerez('t_token');
      if (tt) h.Authorization = tt;
      try {
        const r = await git('/v2/token/productappservice', {headers: h, credentials: 'include'}, 20000);
        const j = r.govde || {};
        t = (typeof j['token:productappservice'] === 'string') ? j['token:productappservice'] : '';
      } catch (e) { t = ''; }
    }
    return {t: String(t).replace(/^Bearer\s+/i, ''), k: k};
  };

  const yetkiAl = async (boyut) => {
    const deneme = [];
    for (const taze of [false, true]) {
      const g = await jetonIste(taze);
      if (!g.t) { deneme.push({kaynak: g.k, sonuc: 'jeton yok'}); if (g.k === 'exchange') break; continue; }
      jeton = g.t; kaynak = g.k;
      let r;
      try { r = await git(gecmisUrl(boyut), {headers: getBas()}, 30000); }
      catch (e) { deneme.push({kaynak: g.k, sonuc: hatayaz(e)}); break; }
      if (r.durum >= 200 && r.durum < 300) return {ok: true, ilk: r};
      deneme.push({kaynak: g.k, durum: r.durum});
      if (g.k === 'exchange') break;
    }
    return {ok: false, deneme: deneme};
  };
  const dosyaFormu = () => {
    const bayt = Uint8Array.from(atob(a.b64), (c) => c.charCodeAt(0));
    const fd = new FormData();
    fd.append('file', new Blob([bayt], {type: XLSX}), a.ad);
    return fd;
  };
  const detayOku = async (id) => {
    const enc = encodeURIComponent(id);
    const cikti = {};
    const istekler = [['ozet', TABAN + a.yol.hata_ozet.replace('{id}', enc)],
                      ['hatalar', TABAN + a.yol.hata_liste.replace('{id}', enc) + '?page=0&size=50&sort=createdAt,desc']];
    for (const [ad, url] of istekler) {
      try { cikti[ad] = await git(url, {headers: getBas()}, 30000); }
      catch (e) { cikti[ad] = {hata: hatayaz(e)}; }
    }
    return cikti;
  };
  const urunleriOku = async (skular) => {
    const sonuclar = [];
    for (let i = 0; i < skular.length; i += 50) {
      const parca = skular.slice(i, i + 50);


      const govde = {combinedQueryFilterList: [{fieldName: 'merchantSku', forced: true, fieldValues: parca}],
                     shouldCombinedQueryFilter: [], rangeQueryFilterList: [], aggregationMap: {}};
      const url = TABAN + a.yol.urun + '?page=0&size=' + Math.max(parca.length, 10) + '&sort=createdAt,desc';
      try {
        sonuclar.push(await git(url, {method: 'POST', headers: Object.assign(basliklar(), {'Content-Type': 'application/json'}),
                                      body: JSON.stringify(govde)}, 45000));
      } catch (e) { sonuclar.push({hata: hatayaz(e)}); }
    }
    return sonuclar;
  };
  const bitti = (k) => { const s = String((k && (k.status || k.state)) || '').toUpperCase(); return s !== '' && s !== 'PROCESSING'; };

  const yet = await yetkiAl(a.boyut || 10);
  if (!yet.ok) return {hata: 'yetki doğrulanamadı', gonderildi: false, deneme: yet.deneme};
  const cikti = {yetki: {kaynak: kaynak}, gecmis: yet.ilk, gonderildi: false};

  if (a.mod === 'kuru' || a.mod === 'uygula') {
    let k;
    try { k = await git(TABAN + a.yol.kontrol, {method: 'POST', headers: basliklar(), body: dosyaFormu()}, 60000); }
    catch (e) { cikti.kontrol = {hata: hatayaz(e)}; return cikti; }
    cikti.kontrol = k;
    if (a.mod === 'kuru') return cikti;
    const g = k.govde;

    if (!(k.durum === 200 && g && typeof g === 'object' && g.allFieldsCorrect === true)) return cikti;

    const onceki = new Set(liste(yet.ilk.govde).map(kimlik));
    cikti.onceki_idler = Array.from(onceki);
    const h = basliklar();
    h['Content-Disposition'] = 'form-data; name="file"; filename="' + encodeURIComponent(a.ad) + '"';
    cikti.gonderildi = 'belirsiz';   // fetch'ten ÖNCE: istisna/zaman aşımında sonuç belirsiz sayılır
    let y;
    try { y = await git(TABAN + a.yol.yukle, {method: 'POST', headers: h, body: dosyaFormu()}, 180000); }
    catch (e) { cikti.yukleme = {hata: hatayaz(e)}; return cikti; }     // OTOMATİK YENİDEN DENEME YOK
    cikti.yukleme = y;
    if (y.durum >= 200 && y.durum < 300) cikti.gonderildi = true;
    else if (y.durum >= 400 && y.durum < 500) { cikti.gonderildi = 'reddedildi'; return cikti; }
    else return cikti;   // 5xx: belirsiz

    try {
      const bitis = Date.now() + (a.bekle_ms || 0);
      let kayit = null, belirsiz = false, deneme = 0, son = null;
      for (;;) {
        await uyu(a.aralik_ms || 0);
        deneme += 1;
        son = await git(gecmisUrl(10), {headers: getBas()}, 30000);
        if (son.durum === 401 || son.durum === 403 || son.durum === 429) break;   // oturum/kalkan: tekrar tekrar sorma
        if (son.durum >= 200 && son.durum < 300) {
          const yeni = liste(son.govde).filter((r) => r && !onceki.has(kimlik(r)));
          const ayni = yeni.filter((r) => r.fileName === a.ad);
          kayit = null; belirsiz = false;
          if (ayni.length >= 1) kayit = ayni[0];
          else if (yeni.length === 1) kayit = yeni[0];
          else if (yeni.length > 1) belirsiz = true;
          if (kayit && bitti(kayit)) break;
        }
        if (Date.now() >= bitis) break;
      }
      cikti.izleme = {deneme: deneme, kayit: kayit, belirsiz_eslesme: belirsiz, son_durum: son ? son.durum : null};
      if (kayit && bitti(kayit)) {
        cikti.detay = await detayOku(kimlik(kayit));
        if (a.skular && a.skular.length) cikti.urunler = await urunleriOku(a.skular);
      }
    } catch (e) { cikti.izleme_hatasi = hatayaz(e); }
    return cikti;
  }

  if (a.mod === 'sonuc') {
    if (a.id) {
      cikti.detay = await detayOku(a.id);
      if (a.skular && a.skular.length) cikti.urunler = await urunleriOku(a.skular);
    } else if (a.skular && a.skular.length) {
      cikti.urunler = await urunleriOku(a.skular);
    }
    return cikti;
  }
  return {hata: 'bilinmeyen mod: ' + a.mod, gonderildi: false};
}"""


_KOD_ACIKLAMA = {
    "sheet_not_found": "Şablondaki beklenen sayfa yok; sayfa adlarını/gizli sayfaları değiştirmeyin, paneldeki güncel şablonu indirip doldurun.",
    "headers_not_found": "Başlık satırı bulunamadı; şablon başlıklarına dokunmayın.",
    "headers_are_changed": "Şablon başlıkları değişmiş; başlıkları değiştirmeyin, güncel şablonu indirin.",
    "product_type_not_found": "Ürün tipi okunamadı; 'product-type-and-category' gizli sayfası silinmiş/bozuk ya da sayı biçimi Java (3373.0) olabilir.",
    "product_type_not_found_in_category": "Kategorinin ürün tipi değişmiş; paneldeki güncel şablonu indirin.",
    "deleted_product_type": "Ürün tipi artık yok; güncel şablonu indirin.",
    "old_excel_template": "Şablon eski sürüm; paneldeki güncel şablonu indirin.",
    "wrong_file_extension": "Dosya .xlsx olmalı.",
    "file_content_can_not_be_null": "Dosya içeriği boş.",
    "no_image": "Görsel1-5'ten en az biri dolu olmalı.",
    "empty_row": "Boş satır; art arda 10 boş satır okumayı durdurur.",
    "sequential_empty_sku_field": "Art arda boş Satıcı Stok Kodu; okuma durdu, sonraki satırlar işlenmedi.",
    "max_cell_size_exceeded": "Hücre 32.767 karakteri aşıyor.",
    "duplicate_merchant_sku": "Dosyada tekrarlayan Satıcı Stok Kodu.",
    "duplicate_merchant_sku_in_db": "Satıcı Stok Kodu hesapta zaten var.",
    "duplicate_barcode_excel": "Dosyada tekrarlayan barkod.",
    "duplicate_barcode_db": "Barkod hesapta zaten var.",
    "cant_update_this_state": "Ürün katalog sürecinde/eşleşmiş durumda; bu satır güncellenemez, aynı satırı tekrar yüklemeyin.",
    "not_added_product": "Ürün eklenemedi; hata dosyasındaki satır açıklamasına bakın.",
    "product_not_found": "Güncellenecek ürün bulunamadı.",
    "invalid_category": "Kategori geçersiz/değiştirilmiş.",
}
_KATALOG_IPUCU = ("prematch", "pre_match", "could_exist", "catalog")


_ESLESME_DURUMLARI = {"COULD_EXIST_IN_CATALOG", "PRE_MATCHED"}
_KATALOG_SURECI = {"IN_EXTERNAL_PROGRESS", "MATCHED_WITH_STAGED"}
_TAMAM = {"MATCHED", "CREATED", "TRANSFERRED_INVENTORY", "DONE"}
_DUZELTME = {"MISSING_INFO", "HAS_TASK", "WAITING_ACTIONS", "NEED_FIX"}
_KONTROL = {"IN_CONTROL"}

_TR_ASCII = str.maketrans({"ş": "s", "ğ": "g", "ü": "u", "ö": "o", "ç": "c", "â": "a", "î": "i", "û": "u"})
_JWT = re.compile(r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{4,}\.[A-Za-z0-9_\-]*")
_BEARER = re.compile(r"(?i)\b(bearer|token)\s+[A-Za-z0-9_\-\.=]{12,}")
_URL_SORGU = re.compile(r"(https?://[^\s\"'?#]+)\?[^\s\"']*")
_COOKIE = re.compile(r"(?i)\b(set-cookie|cookie|authorization|x-api-key)\s*[:=]\s*[^\r\n\"']+")
_TOKEN_JSON = re.compile(r"(?i)(\\?\"token\\?\"\s*:\s*\\?\")[^\"\\]+")
_ANAHTAR = re.compile(r"(?i)\b(access[_-]?token|refresh[_-]?token|id[_-]?token|auth[_-]?token|jsessionid|session[_-]?id|signature|"
                      r"x-amz-[a-z\-]+|password|secret|api[_-]?key)\b(\s*[=:]\s*|\\?\"\s*:\s*\\?\")[^\s&\"',;]+")
_GIZLI_ANAHTARLAR = {"authorization", "token", "cookie", "set-cookie", "access_token", "refresh_token", "jwt", "t_token"}


def _norm(v) -> str:
    t = "" if v is None else str(v)
    t = t.strip().replace("İ", "i").replace("I", "i").replace("ı", "i").lower().translate(_TR_ASCII)
    return re.sub(r"[^a-z0-9]+", "", t)


def _metin(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _sayi_kimlik(v):

    if v is None or isinstance(v, bool):
        return None, False
    if isinstance(v, int):
        return v, False
    if isinstance(v, float):
        return (int(v), True) if v.is_integer() and v > 0 else (None, False)
    t = str(v).strip()
    if re.fullmatch(r"\d+", t):
        return int(t), False
    try:
        f = float(t.replace(",", "."))
    except ValueError:
        return None, False
    return (int(f), True) if f.is_integer() and f > 0 else (None, False)


def _kisalt(liste: list, n: int = LISTE_SINIRI) -> list:
    if len(liste) <= n:
        return list(liste)
    return list(liste[:n]) + [f"(+{len(liste) - n} kayıt daha)"]


def _temizle(o, derinlik: int = 0):

    if derinlik > 8:
        return "[kısaltıldı]"
    if isinstance(o, dict):
        t = {}
        for k, v in o.items():
            ks = str(k)
            if ks.lower() in _GIZLI_ANAHTARLAR or ks.lower().startswith("token:"):
                t[ks] = "[gizlendi]"
            else:
                t[ks] = _temizle(v, derinlik + 1)
        return t
    if isinstance(o, (list, tuple)):
        return [_temizle(v, derinlik + 1) for v in o]
    if isinstance(o, str):
        s = _JWT.sub("[gizlendi]", o)
        s = _BEARER.sub(lambda m: m.group(1) + " [gizlendi]", s)
        s = _URL_SORGU.sub(lambda m: m.group(1) + "?[gizlendi]", s)
        s = _COOKIE.sub(lambda m: m.group(1) + ": [gizlendi]", s)
        s = _TOKEN_JSON.sub(lambda m: m.group(1) + "[gizlendi]", s)
        s = _ANAHTAR.sub(lambda m: m.group(1) + m.group(2) + "[gizlendi]", s)
        return s if len(s) <= 600 else s[:600] + "…"
    return o


def _yaz(cikti: dict) -> None:
    temiz = _temizle(cikti)
    try:
        print(json.dumps(temiz, ensure_ascii=False, indent=2))
    except UnicodeEncodeError:
        print(json.dumps(temiz, ensure_ascii=True, indent=2))


_GONDERIM: dict = {"d": False}
_CIKIS: dict = {"kod": None}


def _gonderim(d) -> None:
    _GONDERIM["d"] = d


def _gonderim_norm(v):

    if v is True:
        return True
    if v is False or v == "reddedildi":
        return False
    return None


def _cikti(durum: str, mesaj: str, sonuc: dict | None = None, yukleme_id=None, hata: str | None = None) -> dict:
    return {"durum": durum, "mesaj": mesaj, "gonderildi": _GONDERIM["d"], "yukleme_id": yukleme_id,
            "sonuc": sonuc if sonuc is not None else {}, "hata": hata}


def _hata_cikti(neden: str, ne_yapmali: str, sonuc: dict | None = None, yukleme_id=None, mesaj: str | None = None) -> dict:
    return _cikti("hata", mesaj or neden, sonuc, yukleme_id, f"{neden} Ne yapılmalı: {ne_yapmali}")


def _liste_cikar(govde) -> list:
    def bak(o, d):
        if isinstance(o, list):
            return o
        if not isinstance(o, dict) or d > 3:
            return None
        if isinstance(o.get("content"), list):
            return o["content"]
        for k in ("data", "items", "results", "histories"):
            r = bak(o.get(k), d + 1)
            if r is not None:
                return r
        return None
    return bak(govde, 0) or []


def _bul(o, anahtar: str, derinlik: int = 0):
    if derinlik > 4:
        return None
    if isinstance(o, dict):
        if anahtar in o:
            return o[anahtar]
        for v in o.values():
            r = _bul(v, anahtar, derinlik + 1)
            if r is not None:
                return r
    return None


def _kimlik(r) -> str:
    if not isinstance(r, dict):
        return ""
    v = r.get("id") if r.get("id") is not None else r.get("processId")
    return "" if v is None else str(v)


def _kayit_ozeti(r: dict) -> dict:
    return {"id": _kimlik(r), "durum": str(r.get("status") or "").upper(), "tur": r.get("type"),
            "dosya_adi": r.get("fileName"), "olusturma": r.get("createdAt"), "boyut": r.get("size")}


def _govdeden_id(govde):
    for kapsayici in (govde, (govde or {}).get("data") if isinstance(govde, dict) else None):
        if isinstance(kapsayici, dict):
            for k in ("id", "processId", "importId", "uploadId", "historyId", "trackingId"):
                v = kapsayici.get(k)
                if isinstance(v, (str, int)) and not isinstance(v, bool) and str(v):
                    return str(v)
    return None


def _kod_aciklama(mesaj) -> str | None:
    if not isinstance(mesaj, str):
        return None
    son = re.split(r"[./:]", mesaj.strip())[-1].lower()
    return _KOD_ACIKLAMA.get(son) or _KOD_ACIKLAMA.get(mesaj.strip().lower())


def _http_ipucu(durum) -> str:
    if durum == 401:
        return "Oturum/jeton geçersiz; HB panel sekmesinde Ürünler > Toplu ürün ekle sayfasını açıp oturumun açık olduğunu doğrulayın."
    if durum == 403:
        return "Yetki ya da Akamai kalkanı reddetti; panelde oturumun açık olduğunu doğrulayın, art arda denemeyin (engel riski)."
    if durum == 429:
        return "İstek sınırına takıldı; birkaç dakika bekleyin."
    if isinstance(durum, int) and durum >= 500:
        return "Panel sunucu hatası; bir süre sonra --sonuc ile geçmişe bakın."
    return "Yanıt gövdesine bakın."


_TEMEL_ZORUNLU = (("urunadi", "Ürün Adı"), ("saticistokkodu", "Satıcı Stok Kodu"), ("barkod", "Barkod"),
                  ("marka", "Marka"), ("kdv", "KDV"))
_GORSEL = ("gorsel1", "gorsel2", "gorsel3", "gorsel4", "gorsel5")


def _kolon_bul(norm_basliklar: dict, anahtar: str):
    for i, n in norm_basliklar.items():
        if n == anahtar:
            return i
    for i, n in norm_basliklar.items():
        if n.startswith(anahtar):
            return i
    return None


def yerel_dogrula(bayt: bytes, ad: str, azami_satir: int = VARSAYILAN_AZAMI_SATIR) -> dict:

    s = {"ad": ad, "boyut": len(bayt), "sha256": hashlib.sha256(bayt).hexdigest(), "sayfalar": [],
         "kategori_sayfasi": None, "baslik_satiri": None, "urun_tipi_id": None, "kategori_id": None,
         "urun_satiri": 0, "skular": [], "hatalar": [], "uyarilar": []}
    hatalar, uyarilar = s["hatalar"], s["uyarilar"]
    try:
        import openpyxl
    except ImportError:
        hatalar.append("openpyxl kurulu değil (pip install openpyxl); dosya doğrulanamadı.")
        return s
    try:
        wb = openpyxl.load_workbook(io.BytesIO(bayt), data_only=True)
    except Exception as e:
        hatalar.append(f"Dosya Excel (.xlsx) olarak açılamadı ({type(e).__name__}); bozuk ya da .xlsx değil.")
        return s
    s["sayfalar"] = [{"ad": ws.title, "durum": ws.sheet_state} for ws in wb.worksheets]


    tip_ws = next((ws for ws in wb.worksheets if _norm(ws.title) == "producttypeandcategory"), None)
    if tip_ws is None:
        hatalar.append("'product-type-and-category' gizli sayfası yok; şablonun gizli sayfaları silinmiş "
                       "(panel 'product_type_not_found' verir). Paneldeki güncel şablonu indirip yeniden doldurun.")
    else:
        tip, tip_java = _sayi_kimlik(tip_ws["A2"].value)
        kat, kat_java = _sayi_kimlik(tip_ws["B2"].value)
        if tip is None or kat is None:
            hatalar.append("'product-type-and-category' sayfasında A2 (ürün tipi) / B2 (kategori) sayısal değil.")
        else:
            s["urun_tipi_id"], s["kategori_id"] = tip, kat
            if tip_java or kat_java:
                uyarilar.append("Ürün tipi/kategori kimliği Java (POI) biçiminde (3373.0 / 6.0002654E7): şablon eski olabilir, "
                                "check-format 'product_type_not_found' verebilir; paneldeki güncel şablonu indirmeniz önerilir.")
    if not any(_norm(ws.title) == "attributemappings" for ws in wb.worksheets):
        uyarilar.append("'attribute-mappings' gizli sayfası yok; check-format reddedebilir.")


    ws_kat, baslik_satiri, norm_b, basliklar = None, None, {}, {}
    for ws in wb.worksheets:
        n = _norm(ws.title)
        if ws.sheet_state != "visible" or n.startswith("sablonbilgileri") or "standart" in n or n == "hiddenlookup":
            continue
        for r, row in enumerate(ws.iter_rows(min_row=1, max_row=8, values_only=True), start=1):
            nb = {i: _norm(c) for i, c in enumerate(row) if _metin(c)}
            if _kolon_bul(nb, "saticistokkodu") is not None and _kolon_bul(nb, "barkod") is not None:
                ws_kat, baslik_satiri = ws, r
                norm_b = nb
                basliklar = {i: _metin(row[i]) for i in nb}
                break
        if ws_kat is not None:
            break
    if ws_kat is None:
        hatalar.append("Başlık satırı bulunamadı (görünür kategori sayfasında 'Satıcı Stok Kodu' + 'Barkod' başlıkları yok); "
                       "şablon bozulmuş olabilir. Paneldeki güncel şablonu indirip doldurun.")
        return s
    s["kategori_sayfasi"], s["baslik_satiri"] = ws_kat.title, baslik_satiri

    idx = {}
    for anahtar in ("urunadi", "saticistokkodu", "barkod", "marka", "kdv", "gorsel1"):
        i = _kolon_bul(norm_b, anahtar)
        if i is None:
            hatalar.append(f"Zorunlu sütun başlığı yok: {anahtar} (şablon başlıkları değiştirilmiş olabilir).")
        idx[anahtar] = i
    if any(v is None for v in idx.values()):
        return s

    gorsel_i = [i for i, n in norm_b.items() if n in _GORSEL]
    zorunlu_i = {idx[k]: etiket for k, etiket in _TEMEL_ZORUNLU}
    if baslik_satiri > 1:
        etiket_satiri = next(ws_kat.iter_rows(min_row=baslik_satiri - 1, max_row=baslik_satiri - 1, values_only=True), ())
        for i, c in enumerate(etiket_satiri):
            nc = _norm(c)
            if i in basliklar and nc.startswith("zorunlu") and "degil" not in nc and norm_b[i] not in _GORSEL:
                zorunlu_i.setdefault(i, basliklar[i])

    genislik = max(basliklar) + 1
    sku_i, barkod_i = idx["saticistokkodu"], idx["barkod"]
    satir_hatalari: list[str] = []
    bos_seri, durdu, atlanan, taranan_sonrasi = 0, None, [], 0
    gorulen_sku: dict = {}
    gorulen_barkod: dict = {}
    barkod_sayi, kisa_barkod, bosluklu_barkod, kisa_sku, url_degil = 0, [], [], [], []
    urun_satiri, asildi = 0, False
    ilk = baslik_satiri + 1
    for r, row in enumerate(ws_kat.iter_rows(min_row=ilk, values_only=True), start=ilk):
        def hucre(i, _row=row):
            return _row[i] if i < len(_row) else None
        sku = _metin(hucre(sku_i))
        dolu = any(_metin(hucre(i)) for i in range(genislik))
        if durdu is not None:
            taranan_sonrasi += 1
            if dolu:
                atlanan.append(r)
            if taranan_sonrasi >= BOS_SONRASI_TARAMA:
                break
            continue
        if sku:
            bos_seri = 0
        else:
            bos_seri += 1
            if bos_seri >= ARDISIK_BOS_SINIRI:
                durdu = r
                if dolu:
                    atlanan.append(r)
                continue
        if not dolu:
            continue
        urun_satiri += 1
        if urun_satiri > azami_satir:
            asildi = True
            break
        eksik = [etiket for i, etiket in zorunlu_i.items() if not _metin(hucre(i))]
        if gorsel_i and not any(_metin(hucre(i)) for i in gorsel_i):
            eksik.append("Görsel1-5 (en az biri; no_image)")
        if eksik:
            satir_hatalari.append(f"satır {r}: eksik zorunlu alan: " + ", ".join(eksik))
        uzun = [basliklar[i] for i in range(genislik) if i in basliklar and len(_metin(hucre(i))) > HUCRE_AZAMI]
        if uzun:
            satir_hatalari.append(f"satır {r}: hücre {HUCRE_AZAMI} karakteri aşıyor: " + ", ".join(uzun))
        if sku:
            s["skular"].append(sku)
            if sku in gorulen_sku:
                satir_hatalari.append(f"satır {r}: Satıcı Stok Kodu '{sku}' dosyada tekrar (ilk: satır {gorulen_sku[sku]}; duplicate_merchant_sku)")
            else:
                gorulen_sku[sku] = r
            if len(sku) < 2:
                kisa_sku.append(r)
        brk = _metin(hucre(barkod_i))
        if brk:
            if brk in gorulen_barkod:
                satir_hatalari.append(f"satır {r}: barkod '{brk}' dosyada tekrar (ilk: satır {gorulen_barkod[brk]}; duplicate_barcode_excel)")
            else:
                gorulen_barkod[brk] = r
            if isinstance(hucre(barkod_i), (int, float)) and not isinstance(hucre(barkod_i), bool):
                barkod_sayi += 1
            if len(brk) < 5:
                kisa_barkod.append(r)
            if re.search(r"\s", brk):
                bosluklu_barkod.append(r)
        for i in gorsel_i:
            g = _metin(hucre(i))
            if g and not re.match(r"(?i)^https?://", g):
                url_degil.append(r)
                break

    s["urun_satiri"] = urun_satiri
    if urun_satiri == 0:
        hatalar.append("Dosyada ürün satırı yok (şablon boş); veri 4. satırdan itibaren olmalı, boş şablon yüklenmez.")
    if asildi:
        hatalar.append(f"Ürün satırı sayısı --azami-satir ({azami_satir}) sınırını aşıyor; dosyayı parçalara bölün "
                       f"(sunucu tavanı doğrulanmadı) ya da bilinçli olarak --azami-satir değerini yükseltin.")
    if atlanan:
        hatalar.append(f"{len(atlanan)} dolu satır art arda {ARDISIK_BOS_SINIRI} boş satırdan SONRA kalıyor (ilk: satır {atlanan[0]}); "
                       f"panel bunları OKUMAZ. Aradaki boş satırları silin.")
    hatalar.extend(satir_hatalari)
    if barkod_sayi:
        uyarilar.append(f"{barkod_sayi} satırda barkod sayı biçiminde kayıtlı (bilimsel gösterim riski); barkod sütunu METİN olmalı.")
    if kisa_barkod:
        uyarilar.append(f"Barkodu 5 karakterden kısa satırlar (ürün düzeyinde doğrulama hatası verir): {kisa_barkod[:10]}")
    if bosluklu_barkod:
        uyarilar.append(f"Barkodunda boşluk olan satırlar (barkod standardına aykırı): {bosluklu_barkod[:10]}")
    if kisa_sku:
        uyarilar.append(f"Satıcı Stok Kodu 2 karakterden kısa satırlar: {kisa_sku[:10]}")
    if url_degil:
        uyarilar.append(f"Görsel hücresi http(s) adresi değil: satırlar {url_degil[:10]}")
    s["toplam_hata"] = len(hatalar)
    s["hatalar"] = _kisalt(hatalar)
    s["uyarilar"] = _kisalt(uyarilar)
    return s


def _dosya_on_kontrol(yol: Path):

    if not yol.is_file():
        return f"dosya bulunamadı: {yol}", None
    if yol.suffix.lower() != ".xlsx":
        return f"yalnız .xlsx kabul edilir (panel kuralı), verilen: {yol.suffix or 'uzantısız'}", None
    boyut = yol.stat().st_size
    if boyut == 0:
        return "dosya boş (0 bayt)", None
    if boyut > AZAMI_BAYT:
        return f"dosya {boyut} bayt; panel sınırı {AZAMI_BAYT} bayt (10 MB)", None
    try:
        return None, yol.read_bytes()
    except OSError as e:
        return f"dosya okunamadı ({type(e).__name__})", None


def _simdi() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _defter_oku(yol: Path):

    if not yol.exists():
        return [], None
    try:
        metin = yol.read_text(encoding="utf-8")
    except OSError as e:
        return [], f"defter okunamadı ({type(e).__name__}: {e})"
    kayitlar = []
    for satir in metin.splitlines():
        if not satir.strip():
            continue
        try:
            k = json.loads(satir)
        except json.JSONDecodeError:
            continue
        if isinstance(k, dict):
            kayitlar.append(k)
    return kayitlar, None


def _defter_ekle(yol: Path, kayit: dict) -> str | None:
    try:
        yol.parent.mkdir(parents=True, exist_ok=True)
        with open(yol, "a", encoding="utf-8") as f:
            f.write(json.dumps(kayit, ensure_ascii=False) + "\n")
    except OSError as e:
        return f"{type(e).__name__}: {e}"
    return None


def _defter_engeli(kayitlar: list, sha: str):

    son = None
    for k in kayitlar:
        if k.get("sha256") == sha:
            son = k
    if son and son.get("olay") in ("basladi", "gonderildi", "belirsiz"):
        return son
    return None


def _duraklatildi() -> bool:
    return DURAKLATMA_BAYRAGI.exists()


def calistir(arg: dict) -> dict:

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {"hata": "playwright kurulu değil (pip install playwright)", "gonderildi": False}
    yurutuldu = False
    try:
        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(CDP_ADRESI, timeout=15000)
            try:
                sayfa = next((pg for c in br.contexts for pg in c.pages
                              if "merchant.hepsiburada.com" in (pg.url or "")
                              and not any(x in (pg.url or "") for x in ("login", "/v2/auth"))), None)
                if sayfa is None:
                    return {"hata": "açık Hepsiburada panel sekmesi yok ya da giriş ekranında (merchant.hepsiburada.com)",
                            "gonderildi": False}
                yurutuldu = True
                return sayfa.evaluate(JS, arg)
            finally:
                br.close()
    except Exception as e:
        belirsiz = yurutuldu and arg.get("mod") == "uygula"
        return {"hata": f"CDP/sayfa hatası: {type(e).__name__}: {str(e)[:160]}",
                "gonderildi": "belirsiz" if belirsiz else False}


def _calistir_guvenli(arg: dict) -> dict:
    try:
        r = calistir(arg)
    except Exception as e:
        return {"hata": f"beklenmeyen hata: {type(e).__name__}: {str(e)[:160]}",
                "gonderildi": "belirsiz" if arg.get("mod") == "uygula" else False}
    return r if isinstance(r, dict) else {"hata": "sayfadan geçersiz yanıt döndü",
                                          "gonderildi": "belirsiz" if arg.get("mod") == "uygula" else False}


def _js_arg(mod: str, ad: str = "", bayt: bytes = b"", **ek) -> dict:
    arg = {"mod": mod, "taban": TABAN, "yol": YOLLAR, "ad": ad,
           "b64": base64.b64encode(bayt).decode("ascii") if bayt else "",
           "aralik_ms": IZLEME_ARALIGI_MS, "bekle_ms": 0, "boyut": 10, "id": "", "skular": []}
    arg.update(ek)
    return arg


def _kontrol_yorumla(k) -> dict:

    if not isinstance(k, dict):
        return {"tamam": False, "neden": "check-format yanıtı alınamadı"}
    if k.get("hata"):
        return {"tamam": False, "neden": f"check-format isteği ağ düzeyinde başarısız ({k['hata']})"}
    durum, g = k.get("durum"), k.get("govde")
    if durum != 200:
        return {"tamam": False, "http": durum, "neden": f"check-format HTTP {durum}", "ipucu": _http_ipucu(durum),
                "govde": g}
    if not isinstance(g, dict) or "allFieldsCorrect" not in g:
        return {"tamam": False, "http": durum, "neden": "check-format yanıtı beklenen şekilde değil (allFieldsCorrect yok)",
                "govde": g}
    eksik = g.get("missingAndWrongFields") or {}
    aciklamalar = []
    if isinstance(eksik, dict):
        for alan, kod in list(eksik.items())[:HATA_ORNEK_SINIRI]:
            a = _kod_aciklama(kod)
            aciklamalar.append({"alan": alan, "kod": kod, "aciklama": a})
    a_msg = _kod_aciklama(g.get("message"))
    return {"tamam": g.get("allFieldsCorrect") is True, "tum_alanlar_dogru": g.get("allFieldsCorrect") is True,
            "mesaj": g.get("message"), "mesaj_aciklama": a_msg, "eksik_veya_yanlis": eksik,
            "aciklamalar": aciklamalar, "kategori_id": g.get("categoryId"), "urun_tipi_id": g.get("productTypeId")}


def _gecmis_ozeti(gecmis, n: int = 10) -> list:
    if not isinstance(gecmis, dict):
        return []
    return [_kayit_ozeti(r) for r in _liste_cikar(gecmis.get("govde")) if isinstance(r, dict)][:n]


def _detay_ozeti(detay) -> dict | None:

    if not isinstance(detay, dict):
        return None
    ozet, hatalar = detay.get("ozet") or {}, detay.get("hatalar") or {}
    cikti: dict = {}
    if isinstance(ozet, dict) and ozet.get("durum") == 200 and isinstance(ozet.get("govde"), dict):
        g = ozet["govde"]
        cikti["basarili_urun"] = _bul(g, "successProductCount")
        cikti["hatali_urun"] = _bul(g, "failedProductCount")
        yol = _bul(g, "filePath")
        if isinstance(yol, str) and yol:
            cikti["hata_dosyasi"] = TABAN + "/file-cloud-api/assets" + yol.split("?")[0]
    else:
        cikti["ozet_okunamadi"] = (ozet.get("hata") or f"HTTP {ozet.get('durum')}") if isinstance(ozet, dict) else "yok"
    if isinstance(hatalar, dict) and hatalar.get("durum") == 200:
        satirlar = [r for r in _liste_cikar(hatalar.get("govde")) if isinstance(r, dict)]
        sayac = Counter(str(r.get("message")) for r in satirlar)
        cikti["hata_sayisi"] = _bul(hatalar.get("govde"), "totalElements") or len(satirlar)
        cikti["hata_turleri"] = [{"mesaj": m, "adet": n, "aciklama": _kod_aciklama(m)} for m, n in sayac.most_common(HATA_ORNEK_SINIRI)]
        cikti["hata_ornekleri"] = [{"mesaj": r.get("message"), "parametreler": r.get("params")} for r in satirlar[:HATA_ORNEK_SINIRI]]
        cikti["katalog_eslesme_ipucu"] = any(any(i in str(r.get("message")).lower() for i in _KATALOG_IPUCU)
                                              and "cant_update_this_state" not in str(r.get("message")).lower()
                                              for r in satirlar)
        cikti["mevcut_urun_ipucu"] = any("cant_update_this_state" in str(r.get("message")).lower() for r in satirlar)
    else:
        cikti["hatalar_okunamadi"] = (hatalar.get("hata") or f"HTTP {hatalar.get('durum')}") if isinstance(hatalar, dict) else "yok"
    return cikti


def _urun_grubu(durum: str) -> str:
    d = (durum or "").upper()
    if d in _ESLESME_DURUMLARI:
        return "eslesme_onayi_bekliyor"
    if d in _KATALOG_SURECI:
        return "katalog_surecinde"
    if d in _DUZELTME:
        return "duzeltme_gerekli"
    if d in _KONTROL:
        return "kontrol_ediliyor"
    if d in _TAMAM:
        return "tamam"
    return "diger"


def _urun_durumlari(cevaplar, istenen: list) -> dict | None:

    if not cevaplar:
        return None
    kayitlar, okunamayan = [], []
    for c in cevaplar:
        if not isinstance(c, dict):
            okunamayan.append("geçersiz yanıt")
            continue
        if c.get("hata") or c.get("durum") != 200:
            okunamayan.append(c.get("hata") or f"HTTP {c.get('durum')}")
            continue
        kayitlar.extend(r for r in _liste_cikar(c.get("govde")) if isinstance(r, dict))
    if not kayitlar and okunamayan:
        return {"okunamadi": okunamayan[0], "sorgulanan_sku": len(istenen)}
    gruplar: dict = {}
    dagilim: Counter = Counter()
    bulunan = set()
    for r in kayitlar:
        sku = next((str(r[k]) for k in ("merchantSku", "merchantSKU", "merchant_sku", "sku", "stockCode") if r.get(k) not in (None, "")), "")
        durum = str(r.get("status") or r.get("productStatus") or "").upper() or "BILINMIYOR"
        dagilim[durum] += 1
        if sku:
            bulunan.add(sku)
        grup_adi = _urun_grubu(durum)
        g = gruplar.setdefault(grup_adi, {"sayi": 0, "skular": []})
        g["sayi"] += 1
        if sku and len(g["skular"]) < 50:
            g["skular"].append(sku)
        if grup_adi == "duzeltme_gerekli":
            v = r.get("validations")
            if isinstance(v, list) and v and len(g.setdefault("ornek_dogrulamalar", [])) < 5:
                ilk = v[0]
                g["ornek_dogrulamalar"].append(
                    (str(ilk.get("message") or ilk.get("code") or ilk.get("name") or ilk) if isinstance(ilk, dict) else str(ilk)))
    bulunamayan = [s for s in istenen if s not in bulunan]
    cikti = {"sorgulanan_sku": len(istenen), "bulunan": len(bulunan), "durum_dagilimi": dict(dagilim),
             "gruplar": gruplar, "bulunamayan_sku": _kisalt(bulunamayan, 20)}
    if okunamayan:
        cikti["kismen_okunamadi"] = okunamayan[0]
    return cikti


def _degerlendir(kayit: dict | None, detay: dict | None, urunler: dict | None, belirsiz_eslesme: bool = False):

    aksiyonlar: list[str] = []
    if kayit is None:
        if belirsiz_eslesme:
            return ("bekliyor", "Yükleme panele gönderildi; geçmişte birden çok yeni kayıt var, hangisi olduğu ayırt edilemedi. "
                    "TEKRAR GÖNDERMEYİN; panelde Yükleme geçmişi'ne ya da --sonuc çıktısına bakın.", None,
                    ["Yükleme geçmişinden bu dosyanın kaydını elle belirleyip --sonuc --id <id> ile okuyun"])
        return ("bekliyor", "Yükleme panele gönderildi ancak geçmişte kaydı henüz görünmüyor. TEKRAR GÖNDERMEYİN; "
                "birkaç dakika sonra --sonuc ile geçmişe bakın.", None,
                ["Birkaç dakika sonra: --sonuc [--id <id>]"])
    st = str(kayit.get("status") or kayit.get("durum") or "").upper()
    if st == "FAILED":
        ek = f" Hata dosyası: {detay['hata_dosyasi']}" if detay and detay.get("hata_dosyasi") else ""
        return ("hata", f"Yükleme işlenemedi (durum FAILED).{ek}",
                "Panel yüklemeyi FAILED işaretledi. Ne yapılmalı: hata dosyası/hata listesindeki nedene göre dosyayı düzeltip "
                "YENİ bir dosya olarak (tekrar-gonder bilinçli) yükleyin; aynı satırlar katalog sürecindeyse tekrar yüklemeyin.", [])
    if st in ("", "PROCESSING"):
        return ("bekliyor", "Yükleme panelde hâlâ işleniyor (PROCESSING). TEKRAR GÖNDERMEYİN; birkaç dakika sonra --sonuc --id ile okuyun.",
                None, ["Birkaç dakika sonra: --sonuc --id <yukleme_id>"])
    if st != "DONE":
        return ("bekliyor", f"Yükleme durumu beklenmeyen bir değerde: {st}. --sonuc ile panelden doğrulayın.", None,
                [f"Panelde Yükleme geçmişi'ni kontrol edin (durum: {st})"])

    basarili = (detay or {}).get("basarili_urun")
    hatali = (detay or {}).get("hatali_urun")
    if basarili is None and hatali is None:
        return ("bekliyor", "Yükleme DONE görünüyor ancak başarılı/hatalı ürün özeti okunamadı; sonuç doğrulanamadı. "
                "TEKRAR GÖNDERMEYİN; panelde Yükleme geçmişi'ni kontrol edin ya da --sonuc --id ile yeniden okuyun.", None,
                ["Hata özeti okunamadı: panelde Yükleme geçmişi'ni kontrol edin"])
    eslesme = ((urunler or {}).get("gruplar") or {}).get("eslesme_onayi_bekliyor", {}).get("sayi", 0)
    duzeltme = ((urunler or {}).get("gruplar") or {}).get("duzeltme_gerekli", {}).get("sayi", 0)
    if isinstance(hatali, int) and hatali > 0 and not (isinstance(basarili, int) and basarili > 0):
        ek = f" Hata dosyası: {detay['hata_dosyasi']}" if detay.get("hata_dosyasi") else ""
        return ("hata", f"Yükleme bitti ama hiçbir ürün eklenemedi ({hatali} satır hatalı).{ek}",
                f"{hatali} satırın hepsi reddedildi. Ne yapılmalı: hata dosyasındaki/hata listesindeki nedenlere göre düzeltilmiş "
                "yeni bir dosya hazırlayın; aynı dosyayı tekrar göndermeyin.", [])
    parcalar = []
    if isinstance(basarili, int):
        parcalar.append(f"{basarili} ürün eklendi")
    if isinstance(hatali, int) and hatali > 0:
        parcalar.append(f"{hatali} satır hatalı")
        aksiyonlar.append(f"{hatali} hatalı satırı düzeltip yeni dosyayla yükleyin" +
                          (f" (hata dosyası: {detay['hata_dosyasi']})" if detay.get("hata_dosyasi") else ""))
    if eslesme:
        parcalar.append(f"{eslesme} ürün 'Katalogda olabilecekler'de (eşleşme onayı gerekir)")
        aksiyonlar.append(f"{eslesme} ürünün katalog eşleşmesini panelde (Katalogda olabilecekler) onaylayın/reddedin; "
                          "otomatik onay yapılmaz")
    if duzeltme:
        parcalar.append(f"{duzeltme} ürün eksik bilgi/düzeltme bekliyor")
        aksiyonlar.append(f"{duzeltme} ürünün eksik bilgisini panelde tamamlayın")
    if (detay or {}).get("mevcut_urun_ipucu"):
        aksiyonlar.append("Bazı satırlar zaten katalog sürecinde/eşleşmiş (cant_update_this_state): tekrar yüklemeyin")
    if (detay or {}).get("katalog_eslesme_ipucu") and not eslesme:
        aksiyonlar.append("Hata iletilerinde katalog eşleşmesi ipucu var: panelde 'Katalogda olabilecekler' sekmesini kontrol edin")
    ozet = "Yükleme tamamlandı (DONE)" + (": " + "; ".join(parcalar) if parcalar else "") + "."
    return ("bekliyor" if aksiyonlar else "ok", ozet, None, aksiyonlar)


def _dosya_bilgisi(yerel: dict) -> dict:
    return {k: yerel[k] for k in ("ad", "boyut", "sha256", "kategori_sayfasi", "baslik_satiri", "urun_tipi_id",
                                  "kategori_id", "urun_satiri")}


def _yerel_bolum(yerel: dict) -> dict:
    return {"hatalar": yerel["hatalar"], "uyarilar": yerel["uyarilar"], "toplam_hata": yerel.get("toplam_hata", len(yerel["hatalar"]))}


def _yetki_hatasi(r: dict) -> dict:
    deneme = r.get("deneme") or []
    durumlar = [d.get("durum") for d in deneme if isinstance(d, dict) and d.get("durum")]
    ipucu = _http_ipucu(durumlar[-1]) if durumlar else (
        "HB panel sekmesinde Ürünler > Toplu ürün ekle sayfasını bir kez açın (token:productappservice yazılır), oturumun açık olduğunu doğrulayın.")
    return _hata_cikti("Panel yetkisi doğrulanamadı (mpop geçmiş okuma).", ipucu, {"yetki_denemeleri": deneme})


def _calistirma_hatasi(r: dict, sonuc: dict) -> dict:
    if r.get("deneme") is not None and "yetki" in str(r.get("hata")):
        c = _yetki_hatasi(r)
        c["sonuc"].update(sonuc)
        return c
    return _hata_cikti(str(r.get("hata")), "Chrome'un 9222 CDP portunda açık, oturumu açık bir Hepsiburada panel sekmesi olduğunu doğrulayın "
                       "(oturum düşmüşse elle giriş yapın; otomasyonla giriş denenmez).", sonuc)


def _dosya_reddi(yerel: dict, sonuc: dict) -> dict:

    _CIKIS["kod"] = 2
    return _hata_cikti(f"Yerel denetimde {yerel.get('toplam_hata', len(yerel['hatalar']))} engelleyici hata bulundu; panele HİÇ istek atılmadı.",
                       "hataları düzeltip dosyayı yeniden hazırlayın.", sonuc)


def kuru_calistir(yol: Path, bayt: bytes, yerel: dict, a) -> dict:
    sonuc = {"pazaryeri": "hepsiburada", "mod": "kuru", "dosya": _dosya_bilgisi(yerel), "yerel": _yerel_bolum(yerel),
             "yan_etki_notu": "Ürün OLUŞTURULMADI. Çağrılar: (gerekirse jeton değişimi GET) + yükleme geçmişi GET + check-format POST "
                              "(doğrulama; yan etkisiz olduğu MUHTEMEL, canlıda doğrulanmadı)."}
    if a.sadece_yerel:
        sonuc["yan_etki_notu"] = "Panele HİÇ bağlanılmadı; yalnız çevrimdışı dosya denetimi yapıldı. Ürün oluşturulmadı."
    kayitlar, _ = _defter_oku(Path(a.defter))
    onceki = _defter_engeli(kayitlar, yerel["sha256"])
    if onceki:
        yerel["uyarilar"].append(f"Bu dosya daha önce gönderilmiş görünüyor ({onceki.get('zaman')}, yükleme_id={onceki.get('yukleme_id')}); "
                                 "--uygula --tekrar-gonder olmadan reddedilecek.")
        sonuc["yerel"]["uyarilar"] = _kisalt(yerel["uyarilar"])
    if yerel["hatalar"]:
        return _dosya_reddi(yerel, sonuc)
    if a.sadece_yerel:
        return _cikti("kuru", f"Yerel denetim tamam ({yerel['urun_satiri']} ürün satırı, kategori {yerel['kategori_id']}, "
                      f"ürün tipi {yerel['urun_tipi_id']}). Panele istek ATILMADI (--sadece-yerel).", sonuc)
    if _duraklatildi():
        return _hata_cikti("HB trafiği duraklatılmış (data/hb_pause.flag var); panele istek atılmadı.",
                           "HB panelinde elle giriş yapın; oturum geri gelince bayrak kaldırılır (ya da elle silin), sonra yeniden deneyin.", sonuc)
    r = _calistir_guvenli(_js_arg("kuru", yerel["ad"], bayt, boyut=10))
    if r.get("hata"):
        return _calistirma_hatasi(r, sonuc)
    sonuc["yetki_kaynagi"] = (r.get("yetki") or {}).get("kaynak")
    sonuc["gecmis_son"] = _gecmis_ozeti(r.get("gecmis"), 5)
    k = _kontrol_yorumla(r.get("kontrol"))
    sonuc["kontrol"] = k
    if not k["tamam"]:
        if k.get("tum_alanlar_dogru") is False:
            return _hata_cikti("Panel doğrulaması (check-format) dosyayı reddetti: " + str(k.get("mesaj") or "allFieldsCorrect=false") + ".",
                               "missingAndWrongFields listesindeki alanları düzeltin (şablon başlık/gizli sayfalarına dokunmayın, "
                               "gerekirse paneldeki güncel şablonu indirin).", sonuc)
        return _hata_cikti(str(k.get("neden")), k.get("ipucu") or "ağ/oturumu doğrulayıp yeniden deneyin.", sonuc)
    uyum = []
    if k.get("kategori_id") not in (None, yerel["kategori_id"]) or k.get("urun_tipi_id") not in (None, yerel["urun_tipi_id"]):
        uyum.append("check-format'ın okuduğu kategori/ürün tipi dosyadakiyle farklı")
    if uyum:
        sonuc["uyari"] = uyum
    return _cikti("kuru", f"Kuru çalıştırma tamam: dosya yerel denetimden ve panel check-format doğrulamasından geçti "
                  f"({yerel['urun_satiri']} ürün satırı, kategori {yerel['kategori_id']}, ürün tipi {yerel['urun_tipi_id']}). "
                  "ÜRÜN OLUŞTURULMADI; check-format'ın yan etkisiz olduğu MUHTEMEL (canlıda doğrulanmadı). Gerçek yükleme için --uygula.",
                  sonuc)


def _uygula_yorumla(r: dict, yerel: dict, defter: Path, sonuc: dict) -> dict:

    ortak = {"dosya": yerel["ad"], "sha256": yerel["sha256"], "boyut": yerel["boyut"]}
    gonderildi = r.get("gonderildi", False)
    _gonderim(False if gonderildi is None else _gonderim_norm(gonderildi))

    def deftere(olay: str, yid=None) -> None:
        e = _defter_ekle(defter, dict(ortak, zaman=_simdi(), olay=olay, yukleme_id=yid))
        if e:
            sonuc["defter_uyarisi"] = f"defter son olay yazılamadı ({e}); aynı dosyayı elle takip edin."

    if r.get("hata"):
        if gonderildi in (False, None):
            deftere("gonderilmedi")
            return _calistirma_hatasi(r, sonuc)
        deftere("belirsiz")
        return _hata_cikti(f"Gönderim sonucu BELİRSİZ ({r.get('hata')}).",
                           "TEKRAR GÖNDERMEYİN; önce --sonuc ile yükleme geçmişine bakın (kayıt oluştuysa işlem başlamıştır).", sonuc)
    k = _kontrol_yorumla(r.get("kontrol"))
    sonuc["kontrol"] = k
    sonuc["yetki_kaynagi"] = (r.get("yetki") or {}).get("kaynak")
    if gonderildi in (False, None):
        deftere("gonderilmedi")
        if k.get("tum_alanlar_dogru") is False:
            return _hata_cikti("Panel doğrulaması (check-format) dosyayı reddetti: " + str(k.get("mesaj") or "allFieldsCorrect=false")
                               + ". Yükleme YAPILMADI.",
                               "missingAndWrongFields listesindeki alanları düzeltin (şablon başlık/gizli sayfalarına dokunmayın, "
                               "gerekirse paneldeki güncel şablonu indirin).", sonuc)
        return _hata_cikti(str(k.get("neden") or "check-format sonucu alınamadı") + ". Yükleme YAPILMADI.",
                           k.get("ipucu") or "ağ/oturumu doğrulayıp yeniden deneyin.", sonuc)

    y = r.get("yukleme") if isinstance(r.get("yukleme"), dict) else {}
    sonuc["yukleme"] = {"http": y.get("durum"), "govde": y.get("govde"), "hata": y.get("hata")}
    govde_id = _govdeden_id(y.get("govde"))
    if gonderildi == "reddedildi":
        deftere("reddedildi")
        return _hata_cikti(f"Panel yüklemeyi reddetti (HTTP {y.get('durum')}); ürün oluşturulmadı.", _http_ipucu(y.get("durum")), sonuc)
    if gonderildi == "belirsiz":
        deftere("belirsiz", govde_id)
        neden = y.get("hata") or f"HTTP {y.get('durum')}"
        return _hata_cikti(f"Gönderim sonucu BELİRSİZ ({neden}).",
                           "TEKRAR GÖNDERMEYİN; önce --sonuc ile yükleme geçmişine bakın (kayıt oluştuysa işlem başlamıştır).",
                           sonuc, yukleme_id=govde_id)


    izleme = r.get("izleme") if isinstance(r.get("izleme"), dict) else {}
    kayit = izleme.get("kayit") if isinstance(izleme.get("kayit"), dict) else None
    yid = _kimlik(kayit) if kayit else govde_id
    deftere("gonderildi", yid or None)
    sonuc["izleme"] = {"deneme": izleme.get("deneme"), "kayit": _kayit_ozeti(kayit) if kayit else None}
    if r.get("izleme_hatasi"):
        sonuc["izleme_hatasi"] = r["izleme_hatasi"]
    detay = _detay_ozeti(r.get("detay"))
    if detay is not None:
        sonuc["islem"] = detay
    urunler = _urun_durumlari(r.get("urunler"), yerel["skular"][:SKU_SORGU_SINIRI]) if r.get("urunler") else None
    if urunler is not None:
        sonuc["urunler"] = urunler
    durum, mesaj, hata, aksiyonlar = _degerlendir(kayit, detay, urunler, bool(izleme.get("belirsiz_eslesme")))
    sonuc["aksiyonlar"] = aksiyonlar
    if durum == "hata":
        return _cikti("hata", mesaj, sonuc, yid or None, hata)
    return _cikti(durum, f"Yükleme panele gönderildi (HTTP {y.get('durum')}). " + mesaj, sonuc, yid or None)


def uygula(yol: Path, bayt: bytes, yerel: dict, a) -> dict:
    sonuc = {"pazaryeri": "hepsiburada", "mod": "uygula", "dosya": _dosya_bilgisi(yerel), "yerel": _yerel_bolum(yerel)}
    if yerel["hatalar"]:
        return _dosya_reddi(yerel, sonuc)
    if _duraklatildi():
        return _hata_cikti("HB trafiği duraklatılmış (data/hb_pause.flag var); panele istek atılmadı.",
                           "HB panelinde elle giriş yapın; oturum geri gelince bayrak kaldırılır (ya da elle silin), sonra yeniden deneyin.", sonuc)
    defter = Path(a.defter)
    kayitlar, uyari = _defter_oku(defter)
    if uyari:
        return _hata_cikti(f"Çift gönderim defteri okunamadı: {uyari}. Gönderilmedi.",
                           "defter dosyasının erişimini düzeltin (ya da --defter ile başka yol verin).", sonuc)
    onceki = _defter_engeli(kayitlar, yerel["sha256"])
    if onceki and not a.tekrar_gonder:
        sonuc["onceki_gonderim"] = {k: onceki.get(k) for k in ("zaman", "olay", "yukleme_id", "dosya")}
        return _hata_cikti(f"Bu dosya (SHA-256 {yerel['sha256'][:12]}…) daha önce gönderilmiş/başlatılmış ({onceki.get('olay')}, {onceki.get('zaman')}). "
                           "Yaratma idempotent değil: tekrar yükleme duplicate/cant_update_this_state hataları üretir. Gönderilmedi.",
                           "önce --sonuc [--id <yukleme_id>] ile sonucu kontrol edin; yine de göndermek için --tekrar-gonder ekleyin.",
                           sonuc, yukleme_id=onceki.get("yukleme_id"))
    e = _defter_ekle(defter, {"zaman": _simdi(), "dosya": yerel["ad"], "boyut": yerel["boyut"], "sha256": yerel["sha256"],
                              "olay": "basladi", "yukleme_id": None})
    if e:
        return _hata_cikti(f"Kalıcı iz (defter) yazılamadı ({e}); çift gönderim koruması kurulamadığı için GÖNDERİLMEDİ.",
                           "data/ klasörünün yazılabilir olduğunu doğrulayın ya da --defter ile yazılabilir bir yol verin.", sonuc)
    arg = _js_arg("uygula", yerel["ad"], bayt, bekle_ms=int(a.bekle * 1000), skular=yerel["skular"][:SKU_SORGU_SINIRI])
    _gonderim(None)
    r = _calistir_guvenli(arg)
    return _uygula_yorumla(r, yerel, defter, sonuc)


def sonuc_oku(yol: Path | None, yerel: dict | None, a) -> dict:
    sonuc = {"pazaryeri": "hepsiburada", "mod": "sonuc"}
    skular: list = []
    if yerel is not None:
        skular = yerel["skular"][:SKU_SORGU_SINIRI]
        sonuc["dosya"] = _dosya_bilgisi(yerel)
        if not skular:
            sonuc["uyari"] = "Dosyadan SKU çıkarılamadı; ürün statüsü sorgulanmayacak."
    if _duraklatildi():
        return _hata_cikti("HB trafiği duraklatılmış (data/hb_pause.flag var); panele istek atılmadı.",
                           "HB panelinde elle giriş yapın; oturum geri gelince bayrak kaldırılır (ya da elle silin), sonra yeniden deneyin.", sonuc)
    boyut = 25 if a.id else 10
    r = _calistir_guvenli(_js_arg("sonuc", boyut=boyut, id=str(a.id or ""), skular=skular))
    if r.get("hata"):
        return _calistirma_hatasi(r, sonuc)
    sonuc["yetki_kaynagi"] = (r.get("yetki") or {}).get("kaynak")
    liste = _gecmis_ozeti(r.get("gecmis"), boyut)
    sonuc["gecmis"] = liste
    sonuc["isleniyor"] = sum(1 for k in liste if k["durum"] == "PROCESSING")
    if not a.id:
        urunler = _urun_durumlari(r.get("urunler"), skular) if r.get("urunler") else None
        if urunler is not None:
            sonuc["urunler"] = urunler
        return _cikti("ok", f"Son {len(liste)} yükleme listelendi ({sonuc['isleniyor']} tanesi işleniyor).", sonuc)
    kayit_ozeti = next((k for k in liste if k["id"] == str(a.id)), None)
    detay = _detay_ozeti(r.get("detay"))
    urunler = _urun_durumlari(r.get("urunler"), skular) if r.get("urunler") else None
    if detay is not None:
        sonuc["islem"] = detay
    if urunler is not None:
        sonuc["urunler"] = urunler
    if kayit_ozeti is None:
        okundu = detay is not None and "ozet_okunamadi" not in detay
        if not okundu:
            return _hata_cikti(f"{a.id} kimliği son 25 yüklemede ve hata özeti uçlarında bulunamadı.",
                               "kimliği panelde Yükleme geçmişi'nden doğrulayın (--sonuc ile listelenen id'lerden biri olmalı).",
                               sonuc, str(a.id))
        sonuc["uyari"] = ("Kimlik son 25 yükleme içinde görünmüyor (daha eski kayıt ya da farklı kimlik türü olabilir); "
                          "hata özeti okunabildiği için işlem bitmiş varsayılarak değerlendirildi.")
        durum, mesaj, hata, aksiyonlar = _degerlendir({"status": "DONE"}, detay, urunler)
        sonuc["aksiyonlar"] = aksiyonlar
        return _cikti(durum, mesaj, sonuc, str(a.id), hata)
    sonuc["kayit"] = kayit_ozeti
    ham_kayit = {"status": kayit_ozeti["durum"]}
    durum, mesaj, hata, aksiyonlar = _degerlendir(ham_kayit, detay, urunler)
    sonuc["aksiyonlar"] = aksiyonlar
    return _cikti(durum, mesaj, sonuc, str(a.id), hata)


class _TrBicim(argparse.RawDescriptionHelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        return super().add_usage(usage, actions, groups, prefix if prefix is not None else "kullanım: ")


class _Ayristirici(argparse.ArgumentParser):
    def error(self, message):
        _yaz(_hata_cikti(f"Argüman hatası: {message}.", "--help ile kullanımı görün."))
        raise SystemExit(2)


def _ayristirici() -> argparse.ArgumentParser:
    ap = _Ayristirici(
        prog="hepsiburada_urun_yukle.py", add_help=False, formatter_class=_TrBicim,
        usage="%(prog)s <dosya.xlsx> [--uygula | --sadece-yerel]\n       %(prog)s --sonuc [--id <yukleme_id>] [<dosya.xlsx>]",
        description=("Hepsiburada 'Toplu ürün ekle' ile kategori şablonundan doldurulmuş .xlsx dosyasından YENİ ÜRÜN oluşturur.\n"
                     "Varsayılan KURU çalıştırmadır (yerel denetim + yetki + geçmiş okuma + check-format; ürün oluşturmaz).\n"
                     "Gerçek oluşturma yalnız --uygula ile; otomatik yeniden deneme YOKTUR. Çıktı tek JSON'dur:\n"
                     "{durum: kuru|ok|hata|bekliyor, mesaj, gonderildi: true|false|null, yukleme_id, sonuc, hata}. ok = sonuç doğrulandı; bekliyor = kabul edildi;\n"
                     "gonderildi false = hiçbir şey oluşmadı (tekrar güvenli). Çıkış: 0 başarı/kuru/bekliyor, 1 çalışma hatası, 2 argüman/dosya reddi (çevrimdışı).\n"
                     "Gereksinim: HB panel sekmesi açık ve oturumu açık Chrome (CDP 9222); jeton/çerez çıktıya yazılmaz."))
    poz = ap.add_argument_group("argüman")
    poz.add_argument("dosya", nargs="?", help="doldurulmuş şablon (.xlsx, en çok 10 MB); --sonuc ile verilirse SKU'ların ürün statüsü de okunur")
    sec = ap.add_argument_group("seçenekler")
    sec.add_argument("-h", "--help", action="help", help="bu yardımı göster ve çık")
    sec.add_argument("--uygula", action="store_true", help="GERÇEK ürün oluşturur (check-format geçerse imports/excels'e gönderir)")
    sec.add_argument("--sonuc", action="store_true", help="yükleme geçmişini oku; --id ile tek yüklemenin hata/sonuç ayrıntısı")
    sec.add_argument("--id", default="", metavar="KIMLIK", help="--sonuc ile: yükleme (geçmiş kaydı) kimliği")
    sec.add_argument("--sadece-yerel", action="store_true", help="yalnız çevrimdışı dosya denetimi; panele hiç bağlanmaz")
    sec.add_argument("--azami-satir", type=int, default=VARSAYILAN_AZAMI_SATIR, metavar="N",
                     help=f"dosyadaki en çok ürün satırı (varsayılan {VARSAYILAN_AZAMI_SATIR}; sunucu tavanı doğrulanmadı)")
    sec.add_argument("--bekle", type=int, default=VARSAYILAN_BEKLE_SN, metavar="SN",
                     help=f"--uygula sonrası işlem bitişini en çok bu kadar saniye izle (varsayılan {VARSAYILAN_BEKLE_SN})")
    sec.add_argument("--tekrar-gonder", action="store_true", help="aynı dosya daha önce gönderilmiş olsa da yükle (bilinçli çift gönderim)")
    sec.add_argument("--defter", default=str(DEFTER_YOLU), metavar="YOL", help="çift gönderim defteri (varsayılan data/hb_urun_yukle_defteri.jsonl)")
    return ap


def main(argv: list | None = None) -> int:
    _gonderim(False)
    _CIKIS["kod"] = None
    ap = _ayristirici()
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2

    def arg_hata(m: str) -> int:
        _yaz(_hata_cikti(f"Argüman hatası: {m}.", "--help ile kullanımı görün."))
        return 2

    if a.sonuc and (a.uygula or a.sadece_yerel):
        return arg_hata("--sonuc, --uygula/--sadece-yerel ile birlikte kullanılamaz")
    if a.uygula and a.sadece_yerel:
        return arg_hata("--uygula ile --sadece-yerel birlikte kullanılamaz")
    if a.id and not a.sonuc:
        return arg_hata("--id yalnız --sonuc ile kullanılır")
    if a.tekrar_gonder and not a.uygula:
        return arg_hata("--tekrar-gonder yalnız --uygula ile kullanılır")
    if not a.sonuc and not a.dosya:
        return arg_hata("dosya gerekli (ya da --sonuc)")
    if a.azami_satir < 1:
        return arg_hata("--azami-satir en az 1 olmalı")
    if not 0 <= a.bekle <= 600:
        return arg_hata("--bekle 0-600 saniye arası olmalı")

    yol, bayt, yerel = None, b"", None
    try:
        if a.dosya:
            yol = Path(a.dosya)
            neden, bayt = _dosya_on_kontrol(yol)
            if neden:
                if a.sonuc:
                    yerel, bayt = None, b""
                else:
                    _yaz(_hata_cikti(f"Dosya reddedildi: {neden}.", "geçerli bir .xlsx (en çok 10 MB, boş değil) verin."))
                    return 2
            if bayt:
                yerel = yerel_dogrula(bayt, yol.name, a.azami_satir)
        if a.sonuc:
            c = sonuc_oku(yol, yerel, a)
            if a.dosya and yerel is None:
                c["sonuc"]["uyari"] = "Dosya okunamadığı için SKU statüsü sorgulanmadı."
        elif a.uygula:
            c = uygula(yol, bayt, yerel, a)
        else:
            c = kuru_calistir(yol, bayt, yerel, a)
    except Exception as e:
        c = _hata_cikti(f"Beklenmeyen hata: {type(e).__name__}: {str(e)[:160]}.",
                        "yükleme adımına ulaşılmış olabilir: yeniden denemeden önce --sonuc ile yükleme geçmişine bakın.", {"pazaryeri": "hepsiburada"})
    _yaz(c)
    return _CIKIS["kod"] or (1 if c["durum"] == "hata" else 0)


if __name__ == "__main__":
    sys.exit(main())
