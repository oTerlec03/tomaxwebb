#!/usr/bin/env python3


from __future__ import annotations

import argparse
import base64
import contextlib
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

BFF = "https://apigw.trendyol.com/partner/seller-product-bff-service"
CDP = "http://127.0.0.1:9222"
BULK_URL = "https://partner.trendyol.com/bulk-update"
SECENEK_ID = "ProductV2ExcelOnBoarding"
BEKLENEN_SERVIS = "createProducts"
YENI_URUN_TURLERI = {"ProductV2ExcelOnBoarding", "ProductCreate", "GlobalProductCreateExcel"}
VERI_SAYFASI = "Ürünlerinizi Burada Listeleyin"
YARDIMCI_SAYFALAR = ("Urun_Ozellik_Bilgileri", "Menşei Ülke Kısaltmaları", "Ürün Denetim Bilgileri", "Yardım")
CEKIRDEK_BASLIKLAR = ("Barkod", "Model Kodu", "Marka", "Kategori", "Para Birimi", "Ürün Adı", "Ürün Açıklaması",
                      "Piyasa Satış Fiyatı (KDV Dahil)", "Trendyol'da Satılacak Fiyat (KDV Dahil)", "Ürün Stok Adedi",
                      "KDV Oranı")
ONDOLU_BASLIKLAR = ("Kategori", "Para Birimi")
AZAMI_BAYT = 1048576
AZAMI_KATEGORI = 8
AZAMI_TARAMA_SATIRI = 60000
XLSX_TIPI = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
VARSAYILAN_BEKLE_SN = 120
BARKOD_AZAMI_VARSAYILAN = 500
GIZLENDI = "<gizlendi>"

_OTURUM: dict = {"sayfa": None}
_MOD: dict = {"uygula": False}


_GONDERIM: dict = {"d": False}


def _gonderim(d) -> None:
    _GONDERIM["d"] = d


class PanelHatasi(Exception):


    def __init__(self, neden: str, yapilacak: str = ""):
        super().__init__(neden)
        self.neden = neden
        self.yapilacak = yapilacak


_JS_ON = r"""
  const ORTAK = 'culture=tr-TR&storeFrontCode=TR';
  const jetonAl = async () => {
    try {
      if (typeof window.getToken === 'function') {
        const t = await window.getToken();
        const j = (t && typeof t === 'object') ? (t.authToken || t.accessToken || '') : (typeof t === 'string' ? t : '');
        if (j) return j;
      }
    } catch (e) { /* getToken olmadı: çerez yoluna düş */ }
    return (document.cookie.match(/auth_token=([^;]+)/) || [])[1] || '';
  };
  const BASLIK = (tok) => ({accept: 'application/json', 'content-type': 'application/json', authorization: 'Bearer ' + tok,
    'x-parent-page': 'Product', 'x-page-name': 'Bulk Update', 'x-url-address': location.href});
  const J = async (r) => {
    const t = await r.text();
    try { const v = JSON.parse(t); return (v !== null && typeof v === 'object') ? v : {deger: v}; }
    catch (e) { return {ham: t.slice(0, 300)}; }
  };
  const ANAHTARLAR = (x) => (x && typeof x === 'object' && !Array.isArray(x)) ? Object.keys(x).slice(0, 30) : null;
  const HOST = (u) => { try { return new URL(u).host; } catch (e) { return null; } };
  const HATA = (g) => {
    if (!g || typeof g !== 'object') return null;
    const e0 = Array.isArray(g.errors) && g.errors[0] ? (g.errors[0].message || g.errors[0].key) : null;
    const m = g.message || e0 || g.error || g.ham || null;
    return m === null ? null : String(m).slice(0, 200);
  };
  const SATIR = (x) => ({
    batchRequestId: (x.batchRequestId === undefined || x.batchRequestId === null) ? null : String(x.batchRequestId),
    batchRequestType: x.batchRequestType === undefined ? null : x.batchRequestType,
    notes: x.notes === undefined ? null : x.notes,
    creationDate: x.creationDate === undefined ? null : x.creationDate,
    lastModification: x.lastModification === undefined ? null : x.lastModification,
    itemCount: x.itemCount === undefined ? null : x.itemCount,
    failedItemCount: x.failedItemCount === undefined ? null : x.failedItemCount,
    status: x.status === undefined ? null : x.status,
  });
"""


def _js(govde: str) -> str:
    return "async (a) => {\n" + _JS_ON + govde + "\n}"


JS: dict[str, str] = {

    "hazirlik": _js(r"""
  const rc = window.remoteConfig || {};
  const o = {};
  o.sayfa = location.host + location.pathname;
  const ust = rc.TEMPLATE_OPTIONS;
  const yuk = ust && ust.upload;
  const liste = Array.isArray(yuk) ? yuk : [];
  o.secenek_listesi_var = Array.isArray(yuk);
  o.secenek_idleri = liste.map((x) => x && x.id).filter(Boolean).slice(0, 60);
  const s = liste.find((x) => x && x.id === a.secenek_id) || null;
  const al = (k) => (s[k] === undefined ? null : s[k]);
  o.secenek = s ? {id: s.id, baseDirectory: al('baseDirectory'), serviceName: al('serviceName'), excelType: al('excelType'),
                   country: al('country'), gaEvent: al('gaEvent'), warning: al('warning')} : null;
  const d = rc.DIRECTORIES;
  const dir = {};
  if (d && typeof d === 'object' && !Array.isArray(d)) {
    for (const [k, v] of Object.entries(d)) { if (typeof v === 'string' && Object.keys(dir).length < 300) dir[k] = v; }
  }
  o.directories = dir;
  o.directories_tip = Array.isArray(d) ? 'dizi' : (d ? typeof d : 'yok');
  o.max_category_count = (rc.MAX_CATEGORY_COUNT === undefined) ? null : rc.MAX_CATEGORY_COUNT;
  o.is_max_category_count = (rc.IS_MAX_CATEGORY_COUNT === undefined) ? null : rc.IS_MAX_CATEGORY_COUNT;
  o.openstack = (typeof rc.IS_OPENSTACK_ENABLED === 'boolean') ? rc.IS_OPENSTACK_ENABLED : null;
  const u = window.user || {};
  o.kullanici = {supplier_id_var: !!u.supplierId,
                 store_front_id: (u.storeFrontId === undefined || u.storeFrontId === null) ? null : u.storeFrontId};
  o.ulke = ((document.cookie.match(/sc-country=([^;]+)/) || [])[1] || '').toUpperCase();
  o.jeton_var = !!(await jetonAl());
  return o;
"""),

    "preupload_kuru": _js(r"""
  const tok = await jetonAl();
  if (!tok) return {hata: 'jeton yok', gonderildi: false};
  const q = new URLSearchParams({fileName: a.ad, baseDirectory: a.base, storageProvider: a.saglayici});
  const r = await fetch(`${a.bff}/products/import/pre-upload?${q.toString()}&${ORTAK}`, {headers: BASLIK(tok), credentials: 'include'});
  const g = await J(r);
  return {durum: r.status, anahtarlar: ANAHTARLAR(g), upload_host: HOST(g.uploadUrl), object_key: g.objectKey || null, ayrinti: r.ok ? null : HATA(g)};
"""),

    "yukle_dosya": _js(r"""
  if (a.uygula !== true) return {hata: 'uygula=false: yazma adımı çalıştırılmadı', asama: 'kilit', gonderildi: false};
  const tok = await jetonAl();
  if (!tok) return {hata: 'jeton yok', asama: 'jeton', gonderildi: false};
  const q = new URLSearchParams({fileName: a.ad, baseDirectory: a.base, storageProvider: a.saglayici});
  const r = await fetch(`${a.bff}/products/import/pre-upload?${q.toString()}&${ORTAK}`, {headers: BASLIK(tok), credentials: 'include'});
  const g = await J(r);
  if (r.status < 200 || r.status >= 300 || !g.uploadUrl || !g.objectKey) {
    return {asama: 'pre_upload', durum_pre_upload: r.status, hata: 'pre-upload yanıtı geçersiz', ayrinti: HATA(g), anahtarlar: ANAHTARLAR(g)};
  }
  let bayt;
  try { bayt = Uint8Array.from(atob(a.b64), (c) => c.charCodeAt(0)); }
  catch (e) { return {asama: 'kodlama', hata: 'dosya çözülemedi: ' + String(e).slice(0, 80)}; }
  let p;
  try {
    p = await fetch(g.uploadUrl, {method: 'PUT', headers: {'content-disposition': 'inline; filename=' + encodeURIComponent(a.ad),
                                                            'content-type': a.tip}, body: bayt});
  } catch (e) { return {asama: 'put', hata: 'PUT ağ hatası: ' + String(e).slice(0, 120), object_key: g.objectKey}; }
  return {asama: 'put', durum_pre_upload: r.status, durum_put: p.status, put_ok: p.ok, object_key: g.objectKey, upload_host: HOST(g.uploadUrl)};
"""),

    "import_olustur": _js(r"""
  if (a.uygula !== true) return {hata: 'uygula=false: yazma adımı çalıştırılmadı', gonderildi: false};
  const tok = await jetonAl();
  if (!tok) return {hata: 'jeton yok', gonderildi: false};
  const u = window.user || {};
  if (!u.supplierId) return {hata: 'window.user.supplierId yok', gonderildi: false};
  if (u.storeFrontId === undefined || u.storeFrontId === null) return {hata: 'window.user.storeFrontId yok', gonderildi: false};
  const govde = {objectKey: a.object_key, supplierId: u.supplierId, storeFrontCode: a.ulke, storeFrontId: u.storeFrontId,
                 notes: a.ad, storageProvider: a.saglayici, culture: 'tr-TR'};
  let r;
  try {
    r = await fetch(`${a.bff}/products/import?${ORTAK}`, {method: 'POST', headers: BASLIK(tok), credentials: 'include', body: JSON.stringify(govde)});
  } catch (e) { return {hata: 'POST ağ hatası: ' + String(e).slice(0, 120), gonderildi: null}; }
  const g = await J(r);
  const id = (g.batchRequestId === undefined || g.batchRequestId === null) ? null : String(g.batchRequestId);
  return {gonderildi: true, durum: r.status, batch_request_id: id, anahtarlar: ANAHTARLAR(g), ayrinti: r.ok ? null : HATA(g)};
"""),

    "sonuc_listesi": _js(r"""
  const tok = await jetonAl();
  if (!tok) return {hata: 'jeton yok'};
  const u = window.user || {};
  const sf = (u.storeFrontId === undefined || u.storeFrontId === null) ? 1 : u.storeFrontId;
  const q = `page=${(a.sayfa | 0)}&size=10&name=upload&storeFrontCode=TR&storeFrontId=${sf}&culture=tr-TR`;
  const r = await fetch(`${a.bff}/batch-requests/excel?${q}`, {headers: BASLIK(tok), credentials: 'include'});
  const g = await J(r);
  const c = Array.isArray(g.content) ? g.content : [];
  return {durum: r.status, toplam: (g.totalElements === undefined ? null : g.totalElements), satirlar: c.map(SATIR),
          ayrinti: r.ok ? null : HATA(g)};
"""),

    "hata_raporu": _js(r"""
  const tok = await jetonAl();
  if (!tok) return {hata: 'jeton yok'};
  const q = new URLSearchParams({baseDirectory: a.dizin});
  const r = await fetch(`${a.bff}/upload-operations/${encodeURIComponent(a.id)}/${a.tur}?${q.toString()}&${ORTAK}`,
                        {headers: BASLIK(tok), credentials: 'include'});
  const g = await J(r);
  return {durum: r.status, url: g.url || null, url_host: HOST(g.url), anahtarlar: ANAHTARLAR(g), ayrinti: r.ok ? null : HATA(g)};
"""),

    "sablon_baslat": _js(r"""
  if (a.uygula !== true) return {hata: 'uygula=false: yazma adımı çalıştırılmadı', gonderildi: false};
  const tok = await jetonAl();
  if (!tok) return {hata: 'jeton yok', gonderildi: false};
  let r;
  try {
    r = await fetch(`${a.bff}/products/template?${ORTAK}`, {method: 'POST', headers: BASLIK(tok), credentials: 'include',
                    body: JSON.stringify({categoryIds: a.idler, culture: 'tr-TR', storeFrontCode: 'TR'})});
  } catch (e) { return {hata: 'POST ağ hatası: ' + String(e).slice(0, 120), gonderildi: null}; }
  const g = await J(r);
  return {gonderildi: true, durum: r.status, anahtarlar: ANAHTARLAR(g), ayrinti: r.ok ? null : HATA(g)};
"""),

    "sablon_liste": _js(r"""
  const tok = await jetonAl();
  if (!tok) return {hata: 'jeton yok'};
  const r = await fetch(`${a.bff}/products/template?page=0&size=10&name=download&storeFrontCode=TR&culture=tr-TR`,
                        {headers: BASLIK(tok), credentials: 'include'});
  const g = await J(r);
  const c = Array.isArray(g.content) ? g.content : [];
  return {durum: r.status, satirlar: c.map((x) => ({requestId: (x.requestId === undefined || x.requestId === null) ? null : String(x.requestId),
            type: x.type === undefined ? null : x.type, status: x.status === undefined ? null : x.status,
            createdDate: x.createdDate === undefined ? null : x.createdDate,
            kategoriler: Array.isArray(x.categories) ? x.categories.map((k) => k && k.categoryName).filter(Boolean).slice(0, 8) : []})),
          ayrinti: r.ok ? null : HATA(g)};
"""),

    "sablon_dosya": _js(r"""
  const tok = await jetonAl();
  if (!tok) return {hata: 'jeton yok'};
  const r = await fetch(`${a.bff}/products/template/file?templateRequestId=${encodeURIComponent(a.istek_id)}&${ORTAK}`,
                        {headers: BASLIK(tok), credentials: 'include'});
  const g = await J(r);
  return {durum: r.status, url: g.downloadUrl || null, url_host: HOST(g.downloadUrl), anahtarlar: ANAHTARLAR(g), ayrinti: r.ok ? null : HATA(g)};
"""),

    "barkod_kontrol": _js(r"""
  const tok = await jetonAl();
  if (!tok) return {hata: 'jeton yok'};
  const liste = Array.isArray(a.barkodlar) ? a.barkodlar : [];
  const sonuclar = {};
  let dur = null;
  let beklenmeyen = null;
  let i = 0;
  const isci = async () => {
    while (i < liste.length && dur === null) {
      const b = liste[i++];
      try {
        const r = await fetch(`${a.bff}/products/single-product/exists?barcode=${encodeURIComponent(b)}&${ORTAK}`,
                              {headers: BASLIK(tok), credentials: 'include'});
        if (r.status === 401 || r.status === 403 || r.status === 429) { dur = r.status; return; }
        const g = await J(r);
        if (r.ok && typeof g.exists === 'boolean') { sonuclar[b] = g.exists; }
        else { sonuclar[b] = null; if (beklenmeyen === null) beklenmeyen = {durum: r.status, anahtarlar: ANAHTARLAR(g)}; }
      } catch (e) { sonuclar[b] = null; }
    }
  };
  await Promise.all([isci(), isci(), isci(), isci()]);
  return {sonuclar: sonuclar, durdu_http: dur, beklenmeyen_yanit: beklenmeyen};
"""),
}


_RE_BEARER = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{8,}")
_RE_JWT = re.compile(r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]*")
_RE_URL_SORGU = re.compile(r"(https?://[^\s\"'?#]+)\?[^\s\"']*")
_RE_TOKEN_JSON = re.compile(r"(?i)(\\?\"token\\?\"\s*:\s*\\?\")[^\"\\]+")
_RE_ANAHTAR = re.compile(r"(?i)\b(signature|x-amz-[a-z\-]+|access[_-]?key|access[_-]?token|id[_-]?token|auth[_-]?token|refresh[_-]?token|"
                         r"jsessionid|session[_-]?id|set-cookie|cookie|authorization|password|secret|api[_-]?key)\b"
                         r"(\s*[=:]\s*|\\?\"\s*:\s*\\?\")[^\s&\"',;]+")


def _temizle(x):

    if isinstance(x, str):
        s = _RE_BEARER.sub("Bearer " + GIZLENDI, x)
        s = _RE_JWT.sub(GIZLENDI, s)
        s = _RE_URL_SORGU.sub(lambda m: m.group(1) + "?" + GIZLENDI, s)
        s = _RE_TOKEN_JSON.sub(lambda m: m.group(1) + GIZLENDI, s)
        return _RE_ANAHTAR.sub(lambda m: m.group(1) + (m.group(2) if '"' in m.group(2) else "=") + GIZLENDI, s)
    if isinstance(x, dict):
        return {k: _temizle(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_temizle(v) for v in x]
    return x


def cikti(durum: str, mesaj: str, *, yukleme_id=None, sonuc=None, hata: str | None = None) -> dict:
    d: dict = {"durum": durum, "mesaj": mesaj, "gonderildi": _GONDERIM["d"]}
    if yukleme_id is not None:
        d["yukleme_id"] = yukleme_id
    if sonuc is not None:
        d["sonuc"] = sonuc
    if hata:
        d["hata"] = hata
    return d


def _yaz(d: dict) -> None:
    sys.stdout.write(json.dumps(_temizle(d), ensure_ascii=False, indent=1) + "\n")
    sys.stdout.flush()


def _kayit(mesaj: str) -> None:

    sys.stderr.write("[trendyol_urun_yukle] " + mesaj + "\n")


def uyku(sn: float) -> None:
    time.sleep(sn)


def _cagir(adim: str, arg: dict | None = None) -> dict:

    return calistir(adim, {**(arg or {}), "uygula": bool(_MOD["uygula"])})


def _http_ok(kod) -> bool:
    return isinstance(kod, int) and 200 <= kod < 300


_HAZIR_JS = "typeof window.getToken === 'function' && !!window.remoteConfig && !!window.user"
_JETON_JS = r"""async () => {
  try {
    if (typeof window.getToken === 'function') {
      const t = await window.getToken();
      const j = (t && typeof t === 'object') ? (t.authToken || t.accessToken || '') : (typeof t === 'string' ? t : '');
      if (j) return true;
    }
  } catch (e) { /* çereze düş */ }
  return document.cookie.indexOf('auth_token=') >= 0;
}"""


def _sayfa_hazir_bekle(sayfa, deneme: int = 30) -> bool:
    for _ in range(deneme):
        try:
            if sayfa.evaluate(_HAZIR_JS):
                return True
        except Exception as e:
            _kayit(f"hazırlık denetimi: {type(e).__name__}")
        sayfa.wait_for_timeout(1000)
    return False


def _jeton_var(sayfa) -> bool:
    try:
        return bool(sayfa.evaluate(_JETON_JS))
    except Exception as e:
        _kayit(f"jeton denetimi: {type(e).__name__}")
        return False


def _jeton_bekle(sayfa) -> bool:

    for deneme in range(4):
        if _jeton_var(sayfa):
            return True
        if deneme == 0:
            sayfa.wait_for_timeout(8000)
            continue
        try:
            sayfa.bring_to_front()
            sayfa.reload(wait_until="domcontentloaded", timeout=45000)
        except Exception as e:
            _kayit(f"sayfa yenilenemedi: {type(e).__name__}")
        sayfa.wait_for_timeout(12000)
        _sayfa_hazir_bekle(sayfa, 10)
    return _jeton_var(sayfa)


def _sekme_sec(br):

    for c in br.contexts:
        for pg in c.pages:
            if "partner.trendyol.com/bulk-update" in (pg.url or ""):
                return pg, None
    if not br.contexts:
        raise PanelHatasi("Chrome'da tarayıcı bağlamı yok", "Chrome'u açık tutup Trendyol paneline giriş yapın")
    pg = br.contexts[0].new_page()
    try:
        pg.goto(BULK_URL, wait_until="domcontentloaded", timeout=45000)
    except Exception as e:
        _kayit(f"bulk-update açılışı: {type(e).__name__}")
    return pg, pg


@contextlib.contextmanager
def oturum_ac(cdp: str = CDP):

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise PanelHatasi("playwright yüklü değil", "pip install playwright (Chrome'a CDP ile bağlanır; tarayıcı indirmesi gerekmez)") from e
    with sync_playwright() as p:
        try:
            br = p.chromium.connect_over_cdp(cdp, timeout=15000)
        except Exception as e:
            raise PanelHatasi(f"Chrome CDP bağlantısı kurulamadı ({cdp}): {type(e).__name__}",
                              "Chrome'u --remote-debugging-port=9222 ile açık tutun") from e
        acilan = None
        try:
            sayfa, acilan = _sekme_sec(br)
            if not _sayfa_hazir_bekle(sayfa):
                raise PanelHatasi(f"panel sayfası hazır değil/oturum açık değil (adres: {urlparse(sayfa.url or '').netloc}"
                                  f"{urlparse(sayfa.url or '').path})",
                                  "Trendyol satıcı paneline giriş yapıp Toplu Ürün İşlemleri (/bulk-update) sayfasını açın")
            if not _jeton_bekle(sayfa):
                raise PanelHatasi("panel jetonu alınamadı (window.getToken / auth_token çerezi yok)",
                                  "Panelde oturumu yenileyin (çıkış-giriş) ve tekrar deneyin")
            _OTURUM["sayfa"] = sayfa
            yield
        finally:
            _OTURUM["sayfa"] = None
            if acilan is not None:
                try:
                    acilan.close()
                except Exception as e:
                    _kayit(f"açılan sekme kapatılamadı: {type(e).__name__}")
            br.close()


def calistir(adim: str, arg: dict | None = None) -> dict:

    sayfa = _OTURUM.get("sayfa")
    if sayfa is None:
        raise PanelHatasi("panel oturumu açık değil", "oturum_ac() bloğu içinde çağırın")
    try:
        r = sayfa.evaluate(JS[adim], arg or {})
    except Exception as e:
        return {"hata": f"sayfa içi çalıştırma hatası ({adim}): {type(e).__name__}: {str(e)[:160]}", "evaluate_hatasi": True}
    if not isinstance(r, dict):
        return {"hata": f"beklenmeyen yanıt biçimi ({adim})", "evaluate_hatasi": True}
    return r


def indir(url: str, hedef: Path, azami: int = 30_000_000) -> int:

    if urlparse(url).scheme != "https":
        raise ValueError("yalnız https adresinden indirilir")
    ist = urllib.request.Request(url, headers={"User-Agent": "TomaxWebb-trendyol_urun_yukle"})
    with urllib.request.urlopen(ist, timeout=90) as r:
        veri = r.read(azami + 1)
    if len(veri) > azami:
        raise ValueError(f"indirilen dosya {azami} baytı aşıyor")
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_bytes(veri)
    return len(veri)


def _n(x) -> str:
    return " ".join(str(x).split()).casefold()


def _dolu(v) -> bool:
    return v is not None and str(v).strip() != ""


def _barkod_metni(v) -> str:
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v).strip()


def _renk_rgb(c):

    if c is None or getattr(c, "type", None) != "rgb" or not isinstance(getattr(c, "rgb", None), str):
        return None
    h = c.rgb[-6:]
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return None


def _kirmizi_yazi(c) -> bool:

    if c is None:
        return False
    if getattr(c, "type", None) == "indexed":
        return getattr(c, "indexed", None) in (2, 10)
    rgb = _renk_rgb(c)
    return bool(rgb and rgb[0] >= 180 and rgb[1] <= 80 and rgb[2] <= 80)


def _isaretli_kolonlar(ws) -> tuple[dict, str | None]:

    try:
        satir = next(ws.iter_rows(min_row=1, max_row=1), ())
        sonuc: dict = {}
        for i, hucre in enumerate(satir):
            deger = getattr(hucre, "value", None)
            if deger is None or str(deger).strip() == "":
                continue
            if _kirmizi_yazi(getattr(getattr(hucre, "font", None), "color", None)):
                sonuc.setdefault(i, str(deger).strip())
        return sonuc, None
    except Exception as e:
        return {}, f"{type(e).__name__}: {str(e)[:80]}"


def _xlsx_tara(yol: Path) -> dict:

    import warnings
    with warnings.catch_warnings():

        warnings.filterwarnings("ignore", message="Data Validation extension", category=UserWarning)
        return _xlsx_tara_ic(yol)


def _xlsx_tara_ic(yol: Path) -> dict:
    import openpyxl
    yardimci = {_n(s) for s in YARDIMCI_SAYFALAR}
    cekirdek_n = {_n(b): b for b in CEKIRDEK_BASLIKLAR}
    ondolu_n = {_n(b) for b in ONDOLU_BASLIKLAR}
    wb = openpyxl.load_workbook(yol, read_only=True, data_only=True)
    try:
        ad_listesi = list(wb.sheetnames)
        veri: list[dict] = []
        veri_adi_basligi_bozuk: list[str] = []
        for ad in ad_listesi:
            if _n(ad) in yardimci:
                continue
            ws = wb[ad]
            if hasattr(ws, "reset_dimensions"):


                ws.reset_dimensions()
            isaretli, isaret_hatasi = _isaretli_kolonlar(ws)
            satirlar = ws.iter_rows(min_row=1, values_only=True)
            baslik_satiri = next(satirlar, None)
            basliklar = [str(h).strip() if _dolu(h) else "" for h in (baslik_satiri or [])]
            norm = [_n(h) for h in basliklar]
            if "barkod" not in norm or "kategori" not in norm:
                if _n(ad).startswith(_n(VERI_SAYFASI)):
                    veri_adi_basligi_bozuk.append(ad)
                continue
            konum = {n: i for i, n in enumerate(norm) if n}
            ondolu_idx = {konum[n] for n in ondolu_n if n in konum}
            zorunlu_idx = {cekirdek_n[n]: konum[n] for n in cekirdek_n if n in konum}
            for i, b in isaretli.items():
                if i not in zorunlu_idx.values():
                    zorunlu_idx.setdefault(b, i)
            bos_say: dict[str, int] = {b: 0 for b in zorunlu_idx}
            kategoriler: set[str] = set()
            barkodlar: list[str] = []
            sayisal = 0
            veri_satiri = 0
            kesildi = False
            for sira, satir in enumerate(satirlar, start=2):
                if sira > AZAMI_TARAMA_SATIRI:
                    kesildi = True
                    break
                hucre = list(satir or [])
                gercek = any(_dolu(v) for i, v in enumerate(hucre) if i not in ondolu_idx)
                if not gercek:
                    continue
                veri_satiri += 1
                for b, i in zorunlu_idx.items():
                    if i >= len(hucre) or not _dolu(hucre[i]):
                        bos_say[b] += 1
                ki = konum["kategori"]
                if ki < len(hucre) and _dolu(hucre[ki]):
                    kategoriler.add(_barkod_metni(hucre[ki]))
                bi = konum["barkod"]
                if bi < len(hucre) and _dolu(hucre[bi]):
                    v = hucre[bi]
                    if isinstance(v, (int, float)):
                        sayisal += 1
                    barkodlar.append(_barkod_metni(v))
            veri.append({
                "ad": ad, "basliklar": basliklar,
                "eksik_cekirdek": [b for b in CEKIRDEK_BASLIKLAR if _n(b) not in konum],
                "veri_satiri": veri_satiri, "kategori_idleri": sorted(kategoriler),
                "bos_zorunlu": {b: n for b, n in bos_say.items() if n}, "barkodlar": barkodlar,
                "sayisal_barkod": sayisal, "kesildi": kesildi,
                "zorunlu_isaretli": sorted(isaretli.values()), "isaret_hatasi": isaret_hatasi,
            })
        return {"sayfa_adlari": ad_listesi, "veri_sayfalari": veri, "baslik_bozuk": veri_adi_basligi_bozuk}
    finally:
        wb.close()


def dosya_dogrula(yol) -> dict:

    p = Path(str(yol))
    d: dict = {"ok": False, "ad": p.name, "hatalar": [], "uyarilar": []}
    h, u = d["hatalar"], d["uyarilar"]
    if not p.exists() or not p.is_file():
        h.append(f"dosya bulunamadı: {p}")
        return d
    if p.suffix.lower() != ".xlsx":
        h.append(f"yalnız .xlsx kabul edilir (verilen uzantı: {p.suffix or 'yok'})")
        return d
    try:
        boyut = p.stat().st_size
    except OSError as e:
        h.append(f"dosya okunamadı ({type(e).__name__})")
        return d
    d["boyut"] = boyut
    if boyut == 0:
        h.append("dosya boş (0 bayt)")
        return d
    if boyut > AZAMI_BAYT:
        h.append(f"dosya {boyut} bayt: panel dosya başına en çok {AZAMI_BAYT} bayt kabul ediyor; dosyayı parçalayın")
        return d
    try:
        ham = p.read_bytes()
    except OSError as e:
        h.append(f"dosya okunamadı ({type(e).__name__})")
        return d
    d["sha256"] = hashlib.sha256(ham).hexdigest()
    if ham[:4] != b"PK\x03\x04":
        h.append("geçerli bir .xlsx değil (zip imzası yok)")
        return d
    try:
        t = _xlsx_tara(p)
    except Exception as e:
        h.append(f"openpyxl ile açılamadı: {type(e).__name__}: {str(e)[:120]}")
        return d
    veri = t["veri_sayfalari"]
    if t["baslik_bozuk"]:
        h.append("veri sayfasında beklenen başlıklar (Barkod, Kategori) yok: " + ", ".join(t["baslik_bozuk"]))
    if not veri:
        h.append("şablon yapısı tanınmadı: 1. satırında 'Barkod' ve 'Kategori' başlıkları olan veri sayfası yok")
        return d
    if len(veri) > AZAMI_KATEGORI:
        h.append(f"{len(veri)} veri sayfası var; dosya başına en çok {AZAMI_KATEGORI} kategori sayfası yüklenebilir")
    toplam = sum(s["veri_satiri"] for s in veri)
    if toplam == 0:
        h.append("dosyada hiç ürün satırı yok (yalnız önceden dolu Kategori/Para Birimi): boş şablon yüklenmez")
    if VERI_SAYFASI not in t["sayfa_adlari"]:
        u.append(f"'{VERI_SAYFASI}' sayfası yok (çok kategorili şablonda ad farklı olabilir): {t['sayfa_adlari']}")
    eksik_yardimci = [s for s in YARDIMCI_SAYFALAR if s not in t["sayfa_adlari"]]
    if eksik_yardimci:
        u.append("şablon yardımcı sayfaları eksik: " + ", ".join(eksik_yardimci))
    tum_bar: list[str] = []
    kategoriler: set[str] = set()
    for s in veri:
        tum_bar.extend(s["barkodlar"])
        kategoriler.update(s["kategori_idleri"])
        if s["eksik_cekirdek"]:
            u.append(f"'{s['ad']}': çekirdek başlıklar eksik: " + ", ".join(s["eksik_cekirdek"]))
        for b, n in s["bos_zorunlu"].items():
            h.append(f"'{s['ad']}': zorunlu '{b}' sütununda {n} satır boş (Trendyol bu satırları reddeder)")
        if s.get("isaret_hatasi"):
            u.append(f"'{s['ad']}': şablonun zorunlu (kırmızı) başlık işaretleri okunamadı ({s['isaret_hatasi']}); "
                     "yalnız çekirdek başlıkların doluluğu denetlendi")
        if s["sayisal_barkod"]:
            u.append(f"'{s['ad']}': {s['sayisal_barkod']} barkod sayısal hücrede (metin olmalı; başa 0/bilimsel gösterim riski)")
        if s["kesildi"]:
            u.append(f"'{s['ad']}': ilk {AZAMI_TARAMA_SATIRI} satır tarandı")
    tekrar = sorted({b for b in tum_bar if tum_bar.count(b) > 1})
    if tekrar:
        u.append(f"dosyada tekrar eden {len(tekrar)} barkod var (örn: {', '.join(tekrar[:5])})")
    if len(kategoriler) > AZAMI_KATEGORI:
        u.append(f"{len(kategoriler)} farklı kategori kimliği var (panel sınırı {AZAMI_KATEGORI})")
    d.update({
        "veri_satiri": toplam, "kategori_idleri": sorted(kategoriler), "barkod_sayisi": len(tum_bar),
        "sayfalar": [{"ad": s["ad"], "veri_satiri": s["veri_satiri"], "kategori_idleri": s["kategori_idleri"]} for s in veri],
        "barkodlar": tum_bar, "_ham": ham,
    })
    d["ok"] = not h
    return d


def _dosya_ozeti(d: dict) -> dict:
    anahtarlar = ("ad", "boyut", "sha256", "veri_satiri", "kategori_idleri", "barkod_sayisi", "sayfalar", "uyarilar")
    return {k: d[k] for k in anahtarlar if k in d}


def cozumle(h: dict, base_arg: str | None = None, depolama_arg: str | None = None) -> dict:
    eksik: list[str] = []
    uyari: list[str] = []
    kaynak: dict = {}
    sec = h.get("secenek")
    kul = h.get("kullanici") or {}
    if not h.get("jeton_var"):
        eksik.append("panel jetonu alınamadı (window.getToken/auth_token): panelde oturum açıp /bulk-update sayfasını yenileyin")
    ulke = str(h.get("ulke") or "").upper()
    if not ulke:
        uyari.append("sc-country çerezi okunamadı; TR varsayıldı")
        ulke = "TR"
    elif ulke != "TR":
        eksik.append(f"panel ülkesi '{ulke}': bu betik yalnız TR mağazası içindir")
    if not kul.get("supplier_id_var"):
        eksik.append("window.user.supplierId yok: panel sayfası tam yüklenmemiş/oturum eksik")
    if kul.get("store_front_id") in (None, ""):
        eksik.append("window.user.storeFrontId yok: panel sayfası tam yüklenmemiş/oturum eksik")

    servis = None
    base = None
    if not isinstance(sec, dict):
        if not h.get("secenek_listesi_var"):
            eksik.append("window.remoteConfig.TEMPLATE_OPTIONS.upload bulunamadı: Toplu Ürün İşlemleri (/bulk-update) "
                         "sayfası açık/yüklenmiş olmalı")
        else:
            eksik.append(f"'{SECENEK_ID}' seçeneği TEMPLATE_OPTIONS.upload içinde yok (görülen kimlikler: "
                         f"{', '.join(map(str, h.get('secenek_idleri') or [])) or 'yok'})")
    else:
        servis = sec.get("serviceName")
        if servis != BEKLENEN_SERVIS:
            eksik.append(f"seçeneğin serviceName'i '{servis}' (beklenen '{BEKLENEN_SERVIS}'): bu betik yalnız "
                         "POST products/import hattını bilir; güncelleme hatları farklıdır, devam edilmedi")
        if sec.get("excelType"):
            eksik.append(f"seçenek excelType='{sec.get('excelType')}' taşıyor: genel Excel servisi hattı (excel/import) "
                         "kullanılır; bu betik products/import hattıdır, devam edilmedi")
        ulkeler = sec.get("country")
        if isinstance(ulkeler, list) and ulkeler and "tr" not in [str(x).lower() for x in ulkeler]:
            eksik.append(f"seçenek ülke listesi TR'yi içermiyor: {ulkeler}")
        cfg_base = sec.get("baseDirectory") if isinstance(sec.get("baseDirectory"), str) else ""
        arg_base = (base_arg or "").strip()
        if arg_base:
            base, kaynak["base_dizin"] = arg_base, "arguman"
            if cfg_base and cfg_base != arg_base:
                uyari.append(f"--base-dizin ('{arg_base}') panel yapılandırmasından ('{cfg_base}') farklı; argüman kullanıldı")
        elif cfg_base.strip():
            base, kaynak["base_dizin"] = cfg_base.strip(), "remoteConfig"
        else:
            eksik.append("seçenekte baseDirectory yok/boş: --base-dizin ile verin (panel konsolunda "
                         "window.remoteConfig.TEMPLATE_OPTIONS.upload içindeki değer)")

    depo = None
    if depolama_arg:
        depo, kaynak["depolama"] = depolama_arg.upper(), "arguman"
    elif h.get("openstack") is True:
        depo, kaynak["depolama"] = "OPENSTACK", "remoteConfig"
    elif h.get("openstack") is False:
        depo, kaynak["depolama"] = "ALIYUN", "remoteConfig"
    else:
        eksik.append("window.remoteConfig.IS_OPENSTACK_ENABLED yok: storageProvider belirsiz; --depolama OPENSTACK|ALIYUN ile verin")

    d = {"cozuldu": not eksik, "secenek_id": SECENEK_ID, "base_dizin": base, "servis_adi": servis, "depolama": depo,
         "ulke": ulke, "kaynak": kaynak, "dizinler_adet": len(h.get("directories") or {}),
         "eksikler": eksik, "uyarilar": uyari}
    if eksik:
        d["secenek_idleri"] = h.get("secenek_idleri")
    return d


def _yoklama_programi(bekle_sn: int) -> list[int]:
    prog: list[int] = []
    toplam = 0
    while toplam < bekle_sn:
        ara = 2 if len(prog) < 5 else 5
        prog.append(ara)
        toplam += ara
    return prog


def _satir_bul(satirlar: list, bid: str):
    for s in satirlar or []:
        if isinstance(s, dict) and str(s.get("batchRequestId")) == str(bid):
            return s
    return None


def barkod_onkontrol(barkodlar: list[str], azami: int) -> dict:
    tekil = list(dict.fromkeys(b for b in barkodlar if b))
    secili = tekil[:max(0, azami)]
    mevcut: list[str] = []
    yok = 0
    bilinmeyen = 0
    durdu = None
    beklenmeyen = None
    islenen = 0
    for i in range(0, len(secili), 100):
        dilim = secili[i:i + 100]
        r = _cagir("barkod_kontrol", {"bff": BFF, "barkodlar": dilim})
        if r.get("hata"):
            durdu = r.get("durdu_http") or r["hata"]
            break
        sonuclar = r.get("sonuclar") or {}
        for b in dilim:
            v = sonuclar.get(b, None)
            if v is True:
                mevcut.append(b)
            elif v is False:
                yok += 1
            else:
                bilinmeyen += 1
        islenen += len(dilim)
        beklenmeyen = beklenmeyen or r.get("beklenmeyen_yanit")
        if r.get("durdu_http"):
            durdu = r["durdu_http"]
            break
    return {"istenen_tekil": len(tekil), "kontrol_edilen": islenen, "atlanan": len(tekil) - islenen,
            "mevcut": mevcut, "yok": yok, "bilinmeyen": bilinmeyen, "durdu": durdu, "beklenmeyen_yanit": beklenmeyen}


def _barkod_engeli(bk: dict) -> str | None:
    if bk["mevcut"]:
        return f"{len(bk['mevcut'])} barkod Trendyol'da ZATEN VAR (örn: {', '.join(bk['mevcut'][:5])})"
    if bk["durdu"] or bk["bilinmeyen"]:

        return (f"barkod ön kontrolü tamamlanamadı (durdu: {bk['durdu']}, doğrulanamayan: {bk['bilinmeyen']}/{bk['kontrol_edilen']}): "
                "yeniden deneyin ya da ilgili satırları dosyadan çıkarın")
    if bk.get("atlanan"):
        return (f"barkod ön kontrolü {bk['atlanan']} barkodu KAPSAMADI (istenen {bk['istenen_tekil']}, sorgulanan "
                f"{bk['kontrol_edilen']}; sınır --barkod-azami): denetlenmemiş barkod var olan bir ürünün üzerine yazılabilir")
    return None


def hata_raporu_ozeti(yol: Path, azami: int = 20) -> dict:
    import openpyxl
    wb = openpyxl.load_workbook(yol, read_only=True, data_only=True)
    try:
        ws = wb[wb.sheetnames[0]]
        if hasattr(ws, "reset_dimensions"):
            ws.reset_dimensions()
        it = ws.iter_rows(values_only=True)
        bas = next(it, None) or []
        satirlar = []
        for satir in it:
            if not any(_dolu(v) for v in satir):
                continue
            satirlar.append([("" if v is None else str(v))[:200] for v in satir][:12])
            if len(satirlar) >= azami:
                break
        return {"sayfa": wb.sheetnames[0], "basliklar": [("" if v is None else str(v))[:80] for v in bas][:12], "ilk_satirlar": satirlar}
    finally:
        wb.close()


def hata_raporu_al(bid: str, dizin: str, cikti_dizin: Path | None) -> dict:
    r = _cagir("hata_raporu", {"bff": BFF, "id": bid, "dizin": dizin, "tur": "error-report"})
    o: dict = {"http": r.get("durum"), "dizin_kaynagi": dizin}
    if r.get("hata") or not _http_ok(r.get("durum")) or not r.get("url"):
        o["alindi"] = False
        o["neden"] = r.get("hata") or r.get("ayrinti") or "yanıtta rapor adresi yok"
        o["not"] = ("hata raporu adresi alınamadı; panelde Toplu Ürün İşlemleri > Yükleme Geçmişi > 'Hata Raporunu İndir' kullanın "
                    "(directory değeri keşifte doğrulanmamıştı; --base-dizin ile deneyebilirsiniz)")
        return o
    o["alindi"] = True
    o["adres_host"] = r.get("url_host")
    if cikti_dizin is None:
        o["indirme"] = "kapalı (--cikti-dizin verilmedi); rapor panelden de indirilebilir"
        return o
    hedef = cikti_dizin / f"trendyol_hata_raporu_{re.sub(r'[^A-Za-z0-9_-]', '_', str(bid))}.xlsx"
    try:
        boyut = indir(r["url"], hedef)
    except (urllib.error.URLError, OSError, ValueError) as e:
        o["indirme"] = f"başarısız: {type(e).__name__}: {str(e)[:120]}"
        return o
    o["indirme"] = {"dosya": str(hedef), "boyut": boyut}
    try:
        o["icerik"] = hata_raporu_ozeti(hedef)
    except Exception as e:
        o["icerik_hatasi"] = f"{type(e).__name__}: {str(e)[:120]}"
    return o


def _put_basarili(y: dict) -> bool:
    return bool(y.get("put_ok")) and _http_ok(y.get("durum_put")) and bool(y.get("object_key")) and not y.get("hata")


def _satir_ozeti(s: dict | None) -> dict | None:
    if not s:
        return None
    return {"batchRequestId": s.get("batchRequestId"), "tur": s.get("batchRequestType"), "notes": s.get("notes"),
            "olusturma": s.get("creationDate"), "son_degisiklik": s.get("lastModification"),
            "durum": s.get("status"), "itemCount": s.get("itemCount"), "failedItemCount": s.get("failedItemCount"),
            "yeni_urun": s.get("batchRequestType") in YENI_URUN_TURLERI}


def _hazirlik_ve_cozum(a, sonuc: dict):
    h = _cagir("hazirlik", {"secenek_id": SECENEK_ID})
    if h.get("hata"):
        return None, None, (cikti("hata", "Panel yapılandırması okunamadı; hiçbir şey gönderilmedi.", sonuc=sonuc,
                                  hata=f"{h['hata']} — /bulk-update sayfasını yenileyip tekrar deneyin"), 1)
    coz = cozumle(h, getattr(a, "base_dizin", None), getattr(a, "depolama", None))
    sonuc["cozumleme"] = coz
    if not coz["cozuldu"]:
        return h, coz, (cikti("hata", "Yapılandırma çözülemedi; hiçbir şey gönderilmedi.", sonuc=sonuc,
                              hata="; ".join(coz["eksikler"])), 1)
    return h, coz, None


def akis_yukle(a, d: dict) -> tuple[dict, int]:
    uyg = bool(a.uygula)
    _MOD["uygula"] = uyg
    cikti_dizin = Path(a.cikti_dizin) if a.cikti_dizin else None
    sonuc: dict = {"mod": "uygula" if uyg else "kuru", "dosya": _dosya_ozeti(d), "adimlar": []}
    adimlar = sonuc["adimlar"]
    h, coz, erken = _hazirlik_ve_cozum(a, sonuc)
    if erken:
        return erken
    adimlar.append({"adim": "panel_yapilandirma_oku", "durum": "ok"})
    uyarilar: list[str] = list(coz.get("uyarilar") or [])
    sonuc["uyarilar"] = uyarilar

    bk = None
    if a.barkodlar_kontrol:
        bk = barkod_onkontrol(d.get("barkodlar") or [], a.barkod_azami)
        sonuc["barkod_kontrol"] = bk
        adimlar.append({"adim": "barkod_onkontrol", "durum": "ok", "mevcut": len(bk["mevcut"])})

    g = _cagir("sonuc_listesi", {"bff": BFF, "sayfa": 0})
    gecmis_ok = _http_ok(g.get("durum")) and not g.get("hata")
    ayni = [s for s in (g.get("satirlar") or []) if s.get("notes") == d["ad"]] if gecmis_ok else []
    sonuc["ayni_adli_gecmis"] = [_satir_ozeti(s) for s in ayni]
    if not gecmis_ok:
        uyarilar.append(f"yükleme geçmişi okunamadı (HTTP {g.get('durum')}): yinelenme denetimi yapılamadı")
    elif ayni:
        uyarilar.append("aynı adlı dosya geçmişte var: --uygula için --tekrar gerekir")

    if not uyg:
        pu = _cagir("preupload_kuru", {"bff": BFF, "ad": d["ad"], "base": coz["base_dizin"], "saglayici": coz["depolama"]})
        pu_ok = _http_ok(pu.get("durum")) and bool(pu.get("upload_host")) and bool(pu.get("object_key")) and not pu.get("hata")
        sonuc["pre_upload_yoklama"] = {"http": pu.get("durum"), "kabul": pu_ok, "upload_host": pu.get("upload_host"),
                                       "object_key_var": bool(pu.get("object_key")), "ayrinti": pu.get("ayrinti") or pu.get("hata")}
        adimlar.append({"adim": "pre_upload_yokla", "durum": "ok" if pu_ok else "hata", "http": pu.get("durum")})
        if not pu_ok:
            return cikti("hata", "Kuru çalıştırma: pre-upload kabul edilmedi; --uygula çalıştırılmamalı.", sonuc=sonuc,
                         hata=f"pre-upload HTTP {pu.get('durum')} ({pu.get('ayrinti') or pu.get('hata') or 'yanıt eksik'}) — "
                              "baseDirectory/storageProvider değerlerini doğrulayın (--base-dizin / --depolama) "
                              "ya da panelde oturumu yenileyin"), 1
        engeller = []
        if bk:
            e = _barkod_engeli(bk)
            if e:
                engeller.append(e)
        if ayni:
            engeller.append("aynı adlı dosya geçmişte yüklenmiş (--tekrar gerekir)")
        sonuc["uygula_hazir"] = not engeller
        sonuc["uygula_engelleri"] = engeller
        sonuc["uygula_ne_yapar"] = [
            "GET products/import/pre-upload + PUT (dosya depoya yazılır)",
            "POST products/import  -> YENİ ÜRÜN OLUŞTURMA başlar (geri alınamaz, idempotent değil)",
            "GET pre-upload + PUT '<batchRequestId>.xlsx' kopyası",
            f"batch-requests/excel yoklaması (en çok {a.bekle} sn); hata varsa hata raporu",
        ]
        engel_metni = (" DİKKAT --uygula engelleri: " + "; ".join(engeller) + ".") if engeller else ""
        return cikti("kuru", f"KURU ÇALIŞTIRMA: {d['veri_satiri']} ürün satırı, {len(d['kategori_idleri'])} kategori; yapılandırma "
                             "çözüldü, pre-upload kabul edildi. Hiçbir ürün oluşturulmadı; yaratmak için --uygula." + engel_metni,
                     sonuc=sonuc), 0


    if ayni and not a.tekrar:
        return cikti("hata", "Aynı adlı dosya geçmişte var; yinelenen oluşturmayı önlemek için YÜKLENMEDİ.", sonuc=sonuc,
                     hata=f"batchRequestId={ayni[0].get('batchRequestId')} durum={ayni[0].get('status')} — yine de göndermek için "
                          "--tekrar ekleyin (ya da dosyayı yeniden adlandırın)"), 1
    if not gecmis_ok and not a.tekrar:
        return cikti("hata", "Yükleme geçmişi okunamadı; yinelenme denetimi yapılamadığı için YÜKLENMEDİ.", sonuc=sonuc,
                     hata=f"batch-requests/excel HTTP {g.get('durum')} ({g.get('ayrinti') or g.get('hata') or 'yanıt eksik'}) — "
                          "paneli yenileyip tekrar deneyin; denetimi bilerek atlamak için --tekrar"), 1
    if bk and not a.mevcut_barkoda_ragmen:
        e = _barkod_engeli(bk)
        if e:
            return cikti("hata", "Barkod ön kontrolü engelledi; YÜKLENMEDİ.", sonuc=sonuc,
                         hata=f"{e} — satırları dosyadan çıkarın (kapsam dışı kaldıysa --barkod-azami'yi benzersiz barkod sayısına "
                              "yükseltin) ya da bilerek devam için --mevcut-barkoda-ragmen"), 1

    b64 = base64.b64encode(d["_ham"]).decode()
    ortak = {"bff": BFF, "base": coz["base_dizin"], "saglayici": coz["depolama"], "tip": XLSX_TIPI, "b64": b64}
    y1 = _cagir("yukle_dosya", {**ortak, "ad": d["ad"]})
    adimlar.append({"adim": "dosya_yukle", "durum": "ok" if _put_basarili(y1) else "hata",
                    "http": [y1.get("durum_pre_upload"), y1.get("durum_put")]})
    if not _put_basarili(y1):
        return cikti("hata", "Dosya depoya yüklenemedi; ürün oluşturma İSTEĞİ GÖNDERİLMEDİ.", sonuc=sonuc,
                     hata=f"aşama={y1.get('asama')} pre-upload HTTP {y1.get('durum_pre_upload')} PUT HTTP {y1.get('durum_put')} "
                          f"({y1.get('ayrinti') or y1.get('hata') or 'ayrıntı yok'}) — hiçbir ürün oluşmadı; nedeni giderip "
                          "yeniden çalıştırmak güvenlidir"), 1

    _gonderim(None)
    im = _cagir("import_olustur", {"bff": BFF, "object_key": y1["object_key"], "ad": d["ad"], "ulke": coz["ulke"],
                                     "saglayici": coz["depolama"]})
    gonderildi = im.get("gonderildi")
    bid = im.get("batch_request_id")
    http = im.get("durum")
    adimlar.append({"adim": "import_olustur", "durum": "ok" if (_http_ok(http) and bid) else "hata", "http": http})
    if im.get("evaluate_hatasi") or gonderildi is None:
        return cikti("hata", "Oluşturma isteğinin gidip gitmediği BELİRSİZ; YENİDEN DENENMEDİ.", sonuc=sonuc,
                     hata=f"{im.get('hata')} — YENİDEN GÖNDERMEYİN: önce `--sonuc` ile yükleme geçmişinde "
                          f"'{d['ad']}' kaydı var mı bakın"), 1
    if gonderildi is False:
        _gonderim(False)
        return cikti("hata", "Oluşturma isteği gönderilmedi (sayfa ön koşulu eksik).", sonuc=sonuc,
                     hata=f"{im.get('hata')} — panel sayfasını yenileyip tekrar deneyin; hiçbir ürün oluşmadı"), 1
    if not _http_ok(http):
        kesin_red = isinstance(http, int) and 400 <= http < 500
        if kesin_red:
            _gonderim(False)
        return cikti("hata", "Panel ürün oluşturma isteğini reddetti." if kesin_red else
                     "Oluşturma isteği hata döndü; sonucu BELİRSİZ.", sonuc=sonuc,
                     hata=f"POST products/import HTTP {http} ({im.get('ayrinti') or 'ayrıntı yok'}) — otomatik yeniden deneme YAPILMADI; "
                          + ("dosyayı/başlıkları düzeltin" if kesin_red else "tekrar göndermeden önce `--sonuc` ile geçmişe bakın")), 1
    if not bid:
        return cikti("hata", "İstek 2xx döndü ama yanıtta batchRequestId yok; sonuç BELİRSİZ.", sonuc=sonuc,
                     hata=f"yanıt anahtarları: {im.get('anahtarlar')} — YENİDEN GÖNDERMEYİN; `--sonuc` ile geçmişe bakın"), 1

    _gonderim(True)
    sonuc["object_key"] = y1["object_key"]
    _kayit(f"ürün oluşturma isteği KABUL EDİLDİ: yukleme_id={bid} dosya={d['ad']} sha256={d.get('sha256', '')[:16]} "
           "(süreç kesilirse bu kimlikle --sonuc --id kullanın)")
    kopya_ok = False
    if re.fullmatch(r"[A-Za-z0-9_\-]{1,80}", str(bid)):
        y2 = _cagir("yukle_dosya", {**ortak, "ad": f"{bid}.xlsx"})
        kopya_ok = _put_basarili(y2)
        adimlar.append({"adim": "kopya_yukle", "durum": "ok" if kopya_ok else "hata",
                        "http": [y2.get("durum_pre_upload"), y2.get("durum_put")]})
        if not kopya_ok:
            uyarilar.append(f"'{bid}.xlsx' kopya yüklemesi başarısız (aşama={y2.get('asama')}; "
                            f"{y2.get('ayrinti') or y2.get('hata') or 'ayrıntı yok'}); oluşturma yine de başladı, POST TEKRARLANMADI")
    else:
        uyarilar.append("batchRequestId beklenmeyen karakter içeriyor; kopya yüklemesi atlandı")
        adimlar.append({"adim": "kopya_yukle", "durum": "atlandi"})
    sonuc["kopya_yuklendi"] = kopya_ok

    satir = None
    for sn in _yoklama_programi(a.bekle) or [0]:
        if sn:
            uyku(sn)
        r = _cagir("sonuc_listesi", {"bff": BFF, "sayfa": 0})
        satir = _satir_bul(r.get("satirlar"), bid) or satir
        if satir and satir.get("status") and str(satir["status"]).upper() != "IN_PROGRESS":
            break
    sonuc["batch"] = _satir_ozeti(satir)
    bitti = bool(satir and satir.get("status") and str(satir["status"]).upper() != "IN_PROGRESS")
    if not bitti:
        sonuc["sonraki_adim"] = f"python -X utf8 scripts/trendyol_urun_yukle.py --sonuc --id {bid}"
        return cikti("bekliyor", f"Dosya gönderildi, Trendyol işliyor (en çok {a.bekle} sn beklendi); sonuç henüz kesinleşmedi.",
                     yukleme_id=bid, sonuc=sonuc), 0
    return _bitis(a, coz, h, bid, satir, sonuc, cikti_dizin)


def _bitis(a, coz: dict, h: dict, bid: str, satir: dict, sonuc: dict, cikti_dizin: Path | None) -> tuple[dict, int]:
    durum = str(satir.get("status")).upper()
    item = satir.get("itemCount")
    fail = satir.get("failedItemCount") or 0
    if isinstance(fail, int) and fail > 0:
        dizin = (h.get("directories") or {}).get(satir.get("batchRequestType")) or coz["base_dizin"]
        if (h.get("directories") or {}).get(satir.get("batchRequestType")) is None:
            sonuc.setdefault("uyarilar", []).append("DIRECTORIES'te batchRequestType karşılığı yok; baseDirectory kullanıldı")
        sonuc["hata_raporu"] = hata_raporu_al(bid, dizin, cikti_dizin)
    if durum != "COMPLETED":
        return cikti("hata", f"Yükleme beklenmeyen durumla bitti: {satir.get('status')}.", yukleme_id=bid, sonuc=sonuc,
                     hata="durum COMPLETED değil — panelde Yükleme Geçmişi'ne bakın; aynı dosyayı körlemesine yeniden göndermeyin"), 1
    if isinstance(fail, int) and fail > 0 and isinstance(item, int) and item > 0 and fail >= item:
        return cikti("hata", f"Tüm satırlar reddedildi ({fail}/{item}); ürün oluşmadı.", yukleme_id=bid, sonuc=sonuc,
                     hata="hata raporundaki nedenleri giderip YENİ bir dosyayla yükleyin (aynı dosyayı olduğu gibi tekrar göndermeyin)"), 1
    if isinstance(fail, int) and fail > 0:
        sonuc["kismi"] = True
        return cikti("ok", f"Yükleme tamamlandı: {item} satırdan {fail} tanesi hatalı (kısmi). Diğerleri 'Onay Bekliyor'a düştü.",
                     yukleme_id=bid, sonuc=sonuc), 0
    sonuc["sonraki_adim"] = "Ürünler panelde 'Onay Bekliyor' durumuna düşer; onay Trendyol tarafındadır."
    return cikti("ok", f"Yükleme tamamlandı: {item} satır, hata yok. Ürünler 'Onay Bekliyor' durumuna düşer.",
                 yukleme_id=bid, sonuc=sonuc), 0


def akis_sonuc(a) -> tuple[dict, int]:
    _MOD["uygula"] = False
    cikti_dizin = Path(a.cikti_dizin) if a.cikti_dizin else None
    sonuc: dict = {"mod": "sonuc"}
    h, coz, erken = _hazirlik_ve_cozum(a, sonuc)
    if erken and h is None:
        return erken
    s = None
    satirlar: list = []
    taranan = 0
    for sayfa_no in range(5 if a.id else 1):
        g = _cagir("sonuc_listesi", {"bff": BFF, "sayfa": sayfa_no})
        if g.get("hata") or not _http_ok(g.get("durum")):
            return cikti("hata", "Yükleme geçmişi okunamadı.", sonuc=sonuc,
                         hata=f"batch-requests/excel HTTP {g.get('durum')} ({g.get('ayrinti') or g.get('hata') or 'ayrıntı yok'}) — "
                              "panel oturumunu/sayfayı yenileyip tekrar deneyin"), 1
        sayfa_satirlari = g.get("satirlar") or []
        satirlar.extend(sayfa_satirlari)
        taranan += len(sayfa_satirlari)
        if a.id:
            s = _satir_bul(sayfa_satirlari, a.id)
            if s is not None or len(sayfa_satirlari) < 10:
                break
    if not a.id:
        sonuc["son_yuklemeler"] = [_satir_ozeti(x) for x in satirlar]
        return cikti("ok", f"Son {len(satirlar)} yükleme listelendi (yeni ürün türleri 'yeni_urun': true).", sonuc=sonuc), 0
    if s is None:
        return cikti("hata", f"'{a.id}' son {taranan} yüklemede yok.", sonuc=sonuc,
                     hata="kimliği kontrol edin ya da paneldeki Yükleme Geçmişi'nde daha eski sayfaya bakın"), 1
    sonuc["batch"] = _satir_ozeti(s)
    durum = str(s.get("status") or "").upper()
    if durum == "IN_PROGRESS" or not durum:
        return cikti("bekliyor", "Yükleme hâlâ işleniyor.", yukleme_id=str(a.id), sonuc=sonuc), 0
    fail = s.get("failedItemCount") or 0
    if isinstance(fail, int) and fail > 0:

        dizin = ((h or {}).get("directories") or {}).get(s.get("batchRequestType")) or (coz or {}).get("base_dizin") or (a.base_dizin or "")
        if dizin:
            sonuc["hata_raporu"] = hata_raporu_al(str(a.id), dizin, cikti_dizin)
        else:
            sonuc["hata_raporu"] = {"alindi": False, "neden": "baseDirectory/DIRECTORIES çözülemedi; --base-dizin verin ya da paneldeki "
                                                              "'Hata Raporunu İndir' düğmesini kullanın"}
    if durum != "COMPLETED":
        return cikti("hata", f"Yükleme durumu: {s.get('status')}.", yukleme_id=str(a.id), sonuc=sonuc,
                     hata="COMPLETED değil — panelde Yükleme Geçmişi'ne bakın"), 1
    return cikti("ok", f"Yükleme tamamlandı: {s.get('itemCount')} satır, {fail} hatalı.", yukleme_id=str(a.id), sonuc=sonuc), 0


def akis_sablon(a) -> tuple[dict, int]:
    _MOD["uygula"] = True
    ids = a._sablon_idleri
    sonuc: dict = {"mod": "sablon_indir", "kategori_idleri": ids}
    cikti_dizin = Path(a.cikti_dizin)
    h = _cagir("hazirlik", {"secenek_id": SECENEK_ID})
    if h.get("hata") or not h.get("jeton_var"):
        return cikti("hata", "Panel oturumu/yapılandırması okunamadı; şablon istenmedi.", sonuc=sonuc,
                     hata=f"{h.get('hata') or 'jeton yok'} — paneli yenileyip tekrar deneyin"), 1
    ulke = str(h.get("ulke") or "TR").upper()
    if ulke != "TR":
        return cikti("hata", f"Panel ülkesi '{ulke}': yalnız TR desteklenir; şablon istenmedi.", sonuc=sonuc,
                     hata="TR mağazasıyla oturum açın"), 1
    sinir = AZAMI_KATEGORI
    mc = h.get("max_category_count")
    if h.get("is_max_category_count") and isinstance(mc, int) and mc > 0:
        sinir = min(sinir, mc)
    if len(ids) > sinir:
        return cikti("hata", f"Panel sınırı: en çok {sinir} kategori; şablon istenmedi.", sonuc=sonuc,
                     hata="kategorileri birden çok isteğe bölün"), 1
    once = _cagir("sablon_liste", {"bff": BFF})
    if once.get("hata") or not _http_ok(once.get("durum")):
        return cikti("hata", "Şablon geçmişi okunamadı; şablon istenmedi.", sonuc=sonuc,
                     hata=f"HTTP {once.get('durum')} ({once.get('ayrinti') or once.get('hata') or 'ayrıntı yok'})"), 1
    eski = {s.get("requestId") for s in once.get("satirlar") or []}
    b = _cagir("sablon_baslat", {"bff": BFF, "idler": ids})
    if b.get("evaluate_hatasi") or b.get("gonderildi") is None:
        return cikti("hata", "Şablon isteğinin gidip gitmediği belirsiz; yeniden denenmedi.", sonuc=sonuc,
                     hata=f"{b.get('hata')} — panelde İndirme Geçmişi'ne bakın"), 1
    if not _http_ok(b.get("durum")):
        return cikti("hata", "Panel şablon isteğini reddetti.", sonuc=sonuc,
                     hata=f"POST products/template HTTP {b.get('durum')} ({b.get('ayrinti') or 'ayrıntı yok'}) — "
                          "kategori kimliklerini kontrol edin; otomatik yeniden deneme yapılmadı"), 1
    hedef = None
    son_durum = None
    for sn in _yoklama_programi(a.bekle) or [0]:
        if sn:
            uyku(sn)
        r = _cagir("sablon_liste", {"bff": BFF})
        yeni = [s for s in (r.get("satirlar") or []) if s.get("requestId") and s.get("requestId") not in eski]
        if yeni:
            son_durum = str(yeni[0].get("status") or "").upper()
            if son_durum == "READY":
                hedef = yeni[0]
                break
            if son_durum in ("FAILED", "EXPIRED"):
                break
    if hedef is None:
        neden = f"şablon durumu {son_durum}" if son_durum else f"{a.bekle} sn içinde yeni şablon kaydı görünmedi"
        return cikti("hata", "Şablon hazırlanamadı/zamanında hazır olmadı.", sonuc=sonuc,
                     hata=f"{neden} — panelde İndirme Geçmişi'nden elle indirebilirsiniz; aynı isteği körlemesine tekrarlamayın"), 1
    f = _cagir("sablon_dosya", {"bff": BFF, "istek_id": hedef["requestId"]})
    if f.get("hata") or not _http_ok(f.get("durum")) or not f.get("url"):
        return cikti("hata", "Şablon hazır ama indirme adresi alınamadı.", sonuc=sonuc,
                     hata=f"HTTP {f.get('durum')} ({f.get('ayrinti') or f.get('hata') or 'adres yok'}) — panelden elle indirin"), 1
    ad = f"trendyol_sablon_{'-'.join(str(i) for i in ids)}_{time.strftime('%Y%m%d_%H%M%S')}.xlsx"
    yol = cikti_dizin / ad
    try:
        boyut = indir(f["url"], yol)
    except (urllib.error.URLError, OSError, ValueError) as e:
        return cikti("hata", "Şablon indirilemedi.", sonuc=sonuc, hata=f"{type(e).__name__}: {str(e)[:150]}"), 1
    sonuc["istek_id"] = hedef["requestId"]
    sonuc["kaydedilen"] = {"dosya": str(yol), "boyut": boyut}
    ozet: dict = {}
    try:
        ham = yol.read_bytes()
        ozet["zip_imzasi"] = ham[:4] == b"PK\x03\x04"
        t = _xlsx_tara(yol)
        ozet["sayfalar"] = t["sayfa_adlari"]
        ozet["veri_sayfalari"] = [{"ad": s["ad"], "baslik_sayisi": len(s["basliklar"]), "kategori_idleri": s["kategori_idleri"]}
                                  for s in t["veri_sayfalari"]]
    except Exception as e:
        ozet["inceleme_hatasi"] = f"{type(e).__name__}: {str(e)[:120]}"
    sonuc["sablon"] = ozet
    return cikti("ok", f"Şablon indirildi ({boyut} bayt). Ürün OLUŞTURULMADI; doldurduktan sonra bu betikle yükleyin.", sonuc=sonuc), 0


class _TrBicim(argparse.RawDescriptionHelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        return super().add_usage(usage, actions, groups, prefix if prefix is not None else "kullanım: ")


class _Ayrisim(argparse.ArgumentParser):
    def error(self, message):
        _yaz(cikti("hata", "Argüman hatası.", hata=f"{message} — kullanım için --help"))
        raise SystemExit(2)


def _ayrisim() -> argparse.ArgumentParser:
    ap = _Ayrisim(
        add_help=False, formatter_class=_TrBicim,
        description=("Trendyol 'Yeni Ürün Yükleme' (Excel): doldurulmuş kategori şablonunu panelin kendi uçlarıyla yükler ve YENİ ÜRÜN "
                     "OLUŞTURUR.\nVarsayılan DRY-RUN'dır: dosyayı doğrular, panel yapılandırmasını okuyup raporlar; ürün oluşturmaz.\n"
                     "Yaratma idempotent değildir: betik hiçbir adımı otomatik yeniden denemez."),
        epilog=("Çıktı: stdout'a tek JSON {durum: kuru|ok|hata|bekliyor, mesaj, gonderildi: true|false|null, yukleme_id?, sonuc?, hata?}.\n"
                "  ok = sonuç doğrulandı; bekliyor = kabul edildi, işleniyor; gonderildi false = hiçbir şey oluşmadı (tekrar güvenli).\n"
                "Çıkış kodu: 0 başarı/kuru/bekliyor, 1 çalışma hatası, 2 argüman/dosya reddi (çevrimdışı; hiçbir şey gönderilmedi).\n"
                "Önkoşul: Chrome CDP 9222'de Trendyol satıcı paneline giriş yapılmış olmalı. Örnekler:\n"
                "  python -X utf8 scripts/trendyol_urun_yukle.py dosya.xlsx\n"
                "  python -X utf8 scripts/trendyol_urun_yukle.py dosya.xlsx --barkodlar-kontrol\n"
                "  python -X utf8 scripts/trendyol_urun_yukle.py dosya.xlsx --uygula\n"
                "  python -X utf8 scripts/trendyol_urun_yukle.py --sonuc --id <batchRequestId> --cikti-dizin C:/gecici\n"
                "  python -X utf8 scripts/trendyol_urun_yukle.py --sablon-indir 2490,2517 --cikti-dizin C:/gecici"))
    ap._positionals.title = "argümanlar"
    ap._optionals.title = "seçenekler"
    ap.add_argument("-h", "--help", action="help", help="bu yardımı göster")
    ap.add_argument("dosya", nargs="?", help="yüklenecek doldurulmuş .xlsx (≤1.048.576 bayt, ≤8 kategori sayfası)")
    ap.add_argument("--uygula", action="store_true", help="GERÇEKTEN ürün oluştur (varsayılan: dry-run)")
    ap.add_argument("--sonuc", action="store_true", help="yükleme geçmişini göster (dosya gerekmez)")
    ap.add_argument("--id", help="--sonuc ile: belirli batchRequestId'nin sonucu (+ hata raporu)")
    ap.add_argument("--sablon-indir", metavar="KATEGORI_ID[,...]",
                    help="en çok 8 kategorinin boş şablonunu indir (ürün OLUŞTURMAZ; --cikti-dizin zorunlu)")
    ap.add_argument("--cikti-dizin", help="indirilen şablon/hata raporunun yazılacağı klasör (verilmezse hiçbir dosya indirilmez)")
    ap.add_argument("--barkodlar-kontrol", action="store_true",
                    help="dosyadaki barkodların Trendyol'da var olup olmadığını (salt okuma) denetle")
    ap.add_argument("--barkod-azami", type=int, default=BARKOD_AZAMI_VARSAYILAN,
                    help=f"ön kontrolde en çok kaç barkod sorgulansın (varsayılan {BARKOD_AZAMI_VARSAYILAN})")
    ap.add_argument("--mevcut-barkoda-ragmen", action="store_true",
                    help="--uygula: barkod ön kontrolü mevcut/belirsiz sonuç verse de yükle")
    ap.add_argument("--tekrar", action="store_true",
                    help="--uygula: aynı adlı dosya geçmişte olsa/geçmiş okunamasa da yükle")
    ap.add_argument("--bekle", type=int, default=VARSAYILAN_BEKLE_SN,
                    help=f"sonuç/şablon hazır olana dek en çok kaç sn beklensin (varsayılan {VARSAYILAN_BEKLE_SN}; aşılırsa 'bekliyor')")
    ap.add_argument("--base-dizin", help="TEMPLATE_OPTIONS baseDirectory değerini elle ver (remoteConfig'ten çözülemezse)")
    ap.add_argument("--depolama", choices=["OPENSTACK", "ALIYUN"], help="storageProvider'ı elle ver (IS_OPENSTACK_ENABLED yoksa)")
    ap.add_argument("--cdp", default=CDP, help=f"Chrome CDP adresi (varsayılan {CDP})")
    return ap


def _arg_kontrol(a) -> tuple[str | None, str]:

    if a.sablon_indir:
        if a.dosya or a.uygula or a.sonuc or a.id:
            return "--sablon-indir ile dosya/--uygula/--sonuc/--id birlikte kullanılamaz", "sablon"
        if not a.cikti_dizin:
            return "--sablon-indir için --cikti-dizin zorunlu (dosya yalnız oraya yazılır)", "sablon"
        parcalar = [p.strip() for p in a.sablon_indir.split(",")]
        if not parcalar or any(not re.fullmatch(r"\d{1,9}", p) for p in parcalar):
            return "--sablon-indir virgülle ayrılmış sayısal kategori kimlikleri bekler (örn 2490,2517)", "sablon"
        ids = list(dict.fromkeys(int(p) for p in parcalar))
        if len(ids) > AZAMI_KATEGORI:
            return f"en çok {AZAMI_KATEGORI} kategori istenebilir (verilen {len(ids)})", "sablon"
        a._sablon_idleri = ids
        return None, "sablon"
    if a.sonuc:
        if a.dosya or a.uygula:
            return "--sonuc ile dosya/--uygula birlikte kullanılamaz", "sonuc"
        return None, "sonuc"
    if a.id:
        return "--id yalnız --sonuc ile kullanılır", "yukle"
    if not a.dosya:
        return "dosya gerekli (ya da --sonuc / --sablon-indir)", "yukle"
    if a.bekle < 0 or a.barkod_azami < 0:
        return "--bekle ve --barkod-azami negatif olamaz", "yukle"
    return None, "yukle"


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    _gonderim(False)
    a = _ayrisim().parse_args(argv)
    hata, mod = _arg_kontrol(a)
    if hata:
        _yaz(cikti("hata", "Argüman hatası; hiçbir şey gönderilmedi.", hata=hata))
        return 2
    d = None
    if mod == "yukle":
        d = dosya_dogrula(a.dosya)
        if not d["ok"]:
            _yaz(cikti("hata", "Dosya doğrulaması başarısız; panele hiçbir istek atılmadı.",
                       sonuc={"dosya": _dosya_ozeti(d), "dosya_hatalari": d["hatalar"], "mod": "dosya_dogrulama"},
                       hata="; ".join(d["hatalar"]) + " — dosyayı düzeltip tekrar verin"))
            return 2
    try:
        with oturum_ac(a.cdp):
            if mod == "sablon":
                c, kod = akis_sablon(a)
            elif mod == "sonuc":
                c, kod = akis_sonuc(a)
            else:
                c, kod = akis_yukle(a, d)
    except PanelHatasi as e:
        c = cikti("hata", "Panele ulaşılamadı; hiçbir şey gönderilmedi.", hata=f"{e.neden} — {e.yapilacak}".rstrip(" —"))
        kod = 1
    except Exception as e:

        c = cikti("hata", "Beklenmeyen hata; işlem yarım kalmış olabilir.",
                  hata=f"{type(e).__name__}: {str(e)[:160]} — yeniden denemeden önce `--sonuc` ile yükleme geçmişine bakın")
        kod = 1
    _yaz(c)
    return kod


if __name__ == "__main__":
    sys.exit(main())
