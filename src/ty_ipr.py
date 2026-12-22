from __future__ import annotations
from os import getenv as _release_env

import json
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABAN = "https://apigw.trendyol.com/partner/product-spm-sellercenterrewardbff-service/"
BIZIM_SATICI = int(_release_env("KOKPIT_TY_SELLER_ID", '0'))
MARKA_AD = "Tomax"
VERI = ROOT / "data" / "ipr"
DEFTER = VERI / "defter.jsonl"
TARAMA = VERI / "tarama.json"
GUVENLI = ROOT / "config" / "ipr_guvenli_saticilar.json"
AYAR = ROOT / "config" / "ipr.json"
YAKIN_GUN = 30
AZAMI_LINK = 10
VIOLATION_TYPE = "TRADEMARK_VIOLATION"
ALT_TUR = {"sahte": "PRODUCT_CONTENT", "marka": "BRAND"}
BEYAN_ONAY = "BEYAN EDİYORUM"
BEYAN_METNI = ("İşbu başvuru ile Trendyol ile paylaştığım bilgi ve belgelerin doğru, güncel ve gerçek olduğunu, yetkisiz başvuru "
               "yapmadığımı, aksi halde söz konusu olabilecek her türlü hukuki ve/veya cezai sorumluluğun tarafıma ait olacağını "
               "kabul, beyan ve taahhüt ederim. (Trendyol panelindeki 'Belge Beyanı ve Taahhüdü' metninin özeti)")
_KILIT = threading.Lock()


class Http:


    def __init__(self, token_fn, istemci=None, satici_id: int = BIZIM_SATICI):
        self.token_fn, self.satici_id = token_fn, satici_id
        if istemci is None:
            import httpx
            istemci = httpx.Client(timeout=30)
        self.c = istemci

    def _bas(self) -> dict:
        t = str(self.token_fn() or "")
        return {"Authorization": "Bearer " + (t[7:] if t.lower().startswith("bearer ") else t), "Accept": "application/json",
                "Content-Type": "application/json", "Accept-Language": "tr-TR"}

    def get(self, yol: str, params: dict | None = None):
        p = {"culture": "tr-TR", "storeFrontId": 1}
        p.update(params or {})
        r = self.c.get(TABAN + yol, headers=self._bas(), params=p)
        if r.status_code != 200:
            raise RuntimeError(f"GET {yol}: HTTP {r.status_code}")
        return r.json()

    def post(self, yol: str, govde: dict):

        r = self.c.post(TABAN + yol, headers=self._bas(), json=govde,
                        params={"culture": "tr-TR", "storeFrontId": 1, "storeFrontCode": "TR"})
        try:
            g = r.json()
        except Exception:
            g = {"ham": (getattr(r, "text", "") or "")[:300]}
        return r.status_code, g


def _oku(yol: Path, bos):
    try:
        return json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return bos


def _yaz(yol: Path, v) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    tmp = yol.with_suffix(yol.suffix + ".tmp")
    tmp.write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(yol)


def ayar() -> dict:
    a = _oku(AYAR, {})
    return {"gonderim": a.get("gonderim", "kapali"), "kip": a.get("kip", "canli"), "testOrtami": bool(a.get("test_ortami"))}


def _ms_tarih(ms) -> str:
    try:
        return datetime.fromtimestamp(int(ms) / 1000).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OSError):
        return ""


def tescil(http: Http) -> dict:

    g = http.get("trademarks", {"page": 0, "size": 50})
    out = {"kayitlar": [], "izinli": {}}
    for t in (g or {}).get("content") or []:
        b = t.get("brand") or {}
        out["kayitlar"].append({"kayitId": t.get("id"), "marka": b.get("name"), "markaId": b.get("id"),
                                "belgeTarihi": ((t.get("documentUploadInfo") or {}).get("uploadDate") or "")[:10]})
        for s in t.get("allowedSellers") or []:
            out["izinli"][str(s.get("sellerId"))] = [c.get("id") for c in s.get("categories") or []]
    tm = next((k for k in out["kayitlar"] if str(k["marka"] or "").lower() == MARKA_AD.lower()), None)
    out.update({"marka": tm and tm["marka"], "markaId": tm and tm["markaId"], "kayitId": tm and tm["kayitId"]})
    return out


def bildirimler(http: Http) -> list:

    out = []
    for d in ("PENDING_APPROVAL", "APPROVED", "REJECTED"):
        sayfa = 0
        while sayfa < 20:
            g = http.get("violation-declarations", {"page": sayfa, "size": 50, "documentStatus": d,
                                                    "orderByDirection": "desc", "orderByField": "createdTs"})
            for x in g.get("content") or []:
                out.append(bildirim_sade(x))
            if sayfa + 1 >= (g.get("totalPages") or 1):
                break
            sayfa += 1
    return out


def bildirim_sade(x: dict) -> dict:
    det = x.get("detail") or {}
    return {"id": x.get("id"), "durum": x.get("documentStatus"), "tur": x.get("violationType"), "altTur": x.get("violationSubType"),
            "urunAd": det.get("productTitle"), "contentId": det.get("contentId"), "url": det.get("productUrl"),
            "olusma": _ms_tarih(x.get("createdTs")), "olusmaMs": x.get("createdTs"),
            "saticilar": [{"id": (s.get("seller") or {}).get("id"), "ad": (s.get("seller") or {}).get("name"),
                           "durum": s.get("status"), "suresiDoldu": s.get("isExpired")} for s in x.get("violatorSellers") or []],
            "ret": [d.get("rejectReason") for r in x.get("rejectReasons") or [] for d in r.get("rejectReasonDetails") or []]}


class Kaynak:


    def bizim_icerikler(self) -> list:
        raise NotImplementedError

    def arama_kartlari(self) -> list:
        raise NotImplementedError

    def icerik_saticilari(self, content_id) -> list:
        raise NotImplementedError


class CanliKaynak(Kaynak):


    ARAMA = "https://www.trendyol.com/sr?q={q}&pi={pi}"

    def __init__(self, http: Http, bizim_fn, sorgu: str = "tomax", azami_sayfa: int = 80, bekle_sn: float = 1.2):
        self.http, self.bizim_fn, self.sorgu, self.azami, self.bekle = http, bizim_fn, sorgu, azami_sayfa, bekle_sn

    def bizim_icerikler(self):
        return [u for u in self.bizim_fn() if str(u.get("marka") or "").strip().lower() == MARKA_AD.lower()]

    def arama_kartlari(self):
        import re
        import httpx
        kartlar, bos = {}, 0
        ua = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36",
              "Accept-Language": "tr-TR,tr;q=0.9"}
        with httpx.Client(timeout=30, headers=ua, follow_redirects=True) as c:
            for pi in range(1, self.azami + 1):
                r = c.get(self.ARAMA.format(q=self.sorgu, pi=pi))
                if r.status_code != 200:
                    raise RuntimeError(f"arama sayfası {pi}: HTTP {r.status_code}")
                yeni = 0
                for m in re.finditer(r'href="/([^/"]+)/[^"?]*-p-(\d+)(?:\?([^"]*))?"', r.text):
                    cid = int(m.group(2))
                    if cid in kartlar:
                        continue
                    q = dict(x.split("=", 1) for x in (m.group(3) or "").replace("&amp;", "&").split("&") if "=" in x)
                    kartlar[cid] = {"contentId": cid, "marka_slug": m.group(1), "merchantId": int(q.get("merchantId") or 0),
                                    "url": f"https://www.trendyol.com/{m.group(1)}/x-p-{cid}", "metin": "", "fiyat": "", "img": ""}
                    yeni += 1
                bos = bos + 1 if yeni == 0 else 0
                if bos >= 2:
                    break
                time.sleep(self.bekle)
        return list(kartlar.values())

    def icerik_saticilari(self, content_id):
        time.sleep(0.25)
        return self.http.get("products/contents-sellers", {"contentId": content_id}) or []


def ad_temizle(metin: str) -> str:

    import re
    s = " ".join(str(metin or "").split())
    i = s.lower().find(MARKA_AD.lower())
    if i > 0:
        s = s[i:]
    m = re.search(r"\d[.,]\d\s*\(\d+\)|Kargo Bedava|Sepette|Kupon|Çok Al|Son \d+ Gün|\d+ Günün|Trendyol Plus|Yarın Kargoda|"
                  r"\d[\d.]*(?:,\d{2})?\s*TL|Hızlı Bakış|En Çok|\d+ Adede", s[len(MARKA_AD):])
    if m:
        s = s[:len(MARKA_AD) + m.start()]

    m = re.search(r"[a-zçğıöşü)][A-ZÇĞİÖŞÜ][a-zçğıöşü]|\)(?=\d)", s[12:])
    if m:
        s = s[:12 + m.start() + 1]
    return s.strip(" -·|")[:160]


def tara(kaynak: Kaynak, ilerle=lambda *a: None) -> dict:

    bizim = {int(u["contentId"]): u for u in kaynak.bizim_icerikler()}
    kartlar = [k for k in kaynak.arama_kartlari() if str(k.get("marka_slug", "tomax")).lower() == "tomax"]
    kart = {int(k["contentId"]): k for k in kartlar}
    for cid, u in bizim.items():
        if cid in kart:
            bizim[cid] = {**u, "url": kart[cid].get("url") or u.get("url"), "img": kart[cid].get("img") or u.get("img")}
    yabanci = {cid: k for cid, k in kart.items() if cid not in bizim}
    hepsi = [(cid, "bizim") for cid in bizim] + [(cid, "yabanci") for cid in yabanci]
    listelemeler, hata = {}, 0
    for i, (cid, tur) in enumerate(hepsi, 1):
        try:
            sat = [s for s in kaynak.icerik_saticilari(cid) or [] if int(s.get("sellerId") or 0) != BIZIM_SATICI]
        except Exception:
            sat, hata = None, hata + 1
        if sat:
            k = bizim.get(cid) or yabanci.get(cid) or {}
            listelemeler[str(cid)] = {"contentId": cid, "tur": tur, "ad": k.get("ad") or ad_temizle(k.get("metin")) or "",
                                      "url": k.get("url") or f"https://www.trendyol.com/x/x-p-{cid}",
                                      "fiyat": k.get("fiyat"), "img": k.get("img") or "",
                                      "kazanan": k.get("merchantId"),
                                      "saticilar": [{"id": int(s["sellerId"]), "ad": s.get("sellerName") or ""} for s in sat]}
        if i % 50 == 0:
            ilerle(i, len(hepsi))
    t = {"zaman": datetime.now().strftime("%Y-%m-%d %H:%M"), "bizimSayi": len(bizim), "yabanciSayi": len(yabanci),
         "hata": hata, "listelemeler": listelemeler}
    _yaz(TARAMA, t)
    return t


def guvenli() -> dict:
    return _oku(GUVENLI, {})


def guvenli_degistir(satici_id, ad: str = "", ekle: bool = True, not_: str = "") -> dict:
    with _KILIT:
        g = guvenli()
        k = str(int(satici_id))
        if ekle:
            g[k] = {"ad": ad, "not": not_[:200], "zaman": datetime.now().strftime("%Y-%m-%d %H:%M")}
        else:
            g.pop(k, None)
        _yaz(GUVENLI, g)
        return g


def adaylar(tarama_: dict, tescil_: dict, bildirimler_: list, guvenli_: dict | None = None) -> dict:

    guvenli_ = guvenli() if guvenli_ is None else guvenli_
    izinli = set((tescil_ or {}).get("izinli", {}).keys())
    simdi = datetime.now()
    yakin: dict = {}
    onceki: dict = {}
    for b in bildirimler_ or []:
        try:
            ts = datetime.fromtimestamp(int(b.get("olusmaMs") or 0) / 1000)
        except (TypeError, ValueError, OSError):
            ts = simdi
        for s in b.get("saticilar") or []:
            sid = str(s.get("id"))
            onceki.setdefault(sid, []).append({"bildirim": b.get("id"), "durum": b.get("durum"), "saticiDurum": s.get("durum"),
                                               "tarih": b.get("olusma")})
            if simdi - ts < timedelta(days=YAKIN_GUN) and b.get("contentId"):
                yakin[(sid, str(b["contentId"]))] = {"durum": b.get("durum"), "tarih": b.get("olusma")}
    for r in _defter_oku():
        if r.get("olay") == "sonuc" and r.get("basarili"):
            for sid in r.get("saticilar") or []:
                for cid in r.get("contentIdler") or []:
                    yakin[(str(sid), str(cid))] = {"durum": "Bildirildi " + str(r.get("zaman") or "")[:10], "tarih": r.get("zaman")}
    saticilar: dict = {}
    for cid, L in (tarama_ or {}).get("listelemeler", {}).items():
        for s in L["saticilar"]:
            sid = str(s["id"])
            a = saticilar.setdefault(sid, {"id": s["id"], "ad": s["ad"], "listelemeler": []})
            a["listelemeler"].append({"contentId": L["contentId"], "tur": L["tur"], "ad": L["ad"], "url": L["url"],
                                      "fiyat": L.get("fiyat"), "img": L.get("img"), "kazanan": L.get("kazanan") == s["id"],
                                      "satici_sayisi": len(L["saticilar"]), "yakinBildirim": yakin.get((sid, str(cid)))})
    liste = []
    for sid, a in saticilar.items():
        yab = sum(1 for x in a["listelemeler"] if x["tur"] == "yabanci")
        biz = len(a["listelemeler"]) - yab
        durum = "izinli" if sid in izinli else ("guvenli" if sid in guvenli_ else "aday")
        isaret = []
        if yab:
            isaret.append({"k": "kendi", "t": f"{yab} kendi listelemesi", "ipucu": "TOMAX adıyla kendi açtığı, kataloğumuzda olmayan listeleme"})
        if biz:
            isaret.append({"k": "binen", "t": f"{biz} listelememize biniyor", "ipucu": "bizim ürün sayfamızda satıcı olarak görünüyor"})
        if sid in onceki:
            kap = sum(1 for o in onceki[sid] if o["saticiDurum"] in ("CLOSED",) or o["durum"] == "APPROVED")
            isaret.append({"k": "onceki", "t": f"daha önce {len(onceki[sid])} kez bildirildi", "ipucu": f"{kap} onaylı"})
        if len(a["listelemeler"]) >= 20:
            isaret.append({"k": "cok", "t": "çok listeleme", "ipucu": "20+ TOMAX listelemesi"})
        acik = [x for x in a["listelemeler"] if not x["yakinBildirim"]]
        puan = yab * 3 + biz + (5 if sid in onceki else 0)
        liste.append({**a, "durum": durum, "yabanci": yab, "bizim": biz, "isaretler": isaret, "puan": puan,
                      "bildirilebilir": len(acik), "izinliKategoriler": (tescil_ or {}).get("izinli", {}).get(sid),
                      "guvenliNot": (guvenli_.get(sid) or {}).get("not")})
    liste.sort(key=lambda x: (x["durum"] != "aday", -x["puan"], -len(x["listelemeler"])))
    ozet = {"satici": len(liste), "aday": sum(1 for x in liste if x["durum"] == "aday"),
            "izinli": sum(1 for x in liste if x["durum"] == "izinli"), "guvenli": sum(1 for x in liste if x["durum"] == "guvenli"),
            "listeleme": len((tarama_ or {}).get("listelemeler", {}))}
    return {"ozet": ozet, "saticilar": liste}


def paketle(secim: list, aday_: dict, kayit_id, tur: str = "sahte") -> list:

    harita = {str(s["id"]): s for s in aday_.get("saticilar", [])}
    paketler, dusen = [], []
    for s in secim or []:
        sid = str(s.get("sellerId"))
        a = harita.get(sid)
        if not a:
            dusen.append({"sellerId": sid, "neden": "taramada yok"})
            continue
        if a["durum"] != "aday":
            dusen.append({"sellerId": sid, "ad": a["ad"], "neden": "yetkili satıcımız" if a["durum"] == "izinli" else "güvenli listede (bayi)"})
            continue
        istenen = {str(c) for c in s.get("contentIdler") or []}
        L = [x for x in a["listelemeler"] if str(x["contentId"]) in istenen]
        for x in [x for x in L if x["yakinBildirim"]]:
            dusen.append({"sellerId": sid, "ad": a["ad"], "contentId": x["contentId"], "neden": f"yakın zamanda bildirildi ({x['yakinBildirim']['durum']})"})
        L = [x for x in L if not x["yakinBildirim"]]
        for i in range(0, len(L), AZAMI_LINK):
            parca = L[i:i + AZAMI_LINK]
            paketler.append({"sellerId": int(sid), "saticiAd": a["ad"], "tur": tur, "kayitId": kayit_id,
                             "listelemeler": [{"contentId": x["contentId"], "url": x["url"], "ad": x["ad"]} for x in parca]})
    return {"paketler": paketler, "dusen": dusen}


def uygunluk_govdesi(p: dict, satici_id: int = BIZIM_SATICI) -> dict:
    return {"declaringSellerId": satici_id, "violationType": VIOLATION_TYPE, "violationSubType": ALT_TUR[p["tur"]],
            "productUrlViolatorSellerIds": [{"productUrl": x["url"], "violatorSellerIds": [p["sellerId"]]} for x in p["listelemeler"]],
            "storeFrontId": 1, "storeFrontCode": "TR", "culture": "tr-TR"}


def olusturma_govdesi(p: dict, satici_id: int = BIZIM_SATICI) -> dict:
    return {"declaringSellerId": satici_id, "violationType": VIOLATION_TYPE, "violationSubType": ALT_TUR[p["tur"]],
            "trademarkDetail": {"useApprovedTrademark": True, "approvedTrademarkId": int(p["kayitId"])},
            "detail": {"violatorSellerIds": [p["sellerId"]], "productUrls": [x["url"] for x in p["listelemeler"]],
                       "storeFrontId": 1, "storeFrontCode": "TR", "culture": "tr-TR"}}


def uygunluk(http: Http, paketler: list) -> list:

    out = []
    for p in paketler:
        try:
            kod, g = http.post("violation-declarations/availability", uygunluk_govdesi(p, http.satici_id))
        except Exception as e:
            out.append({**p, "uygun": None, "nedenler": [f"istek hatası: {type(e).__name__}"]})
            continue
        if kod not in (200, 201):
            out.append({**p, "uygun": None, "nedenler": [f"HTTP {kod}"], "ham": g})
            continue
        nedenler = _uygunluk_nedenleri(g)
        if not nedenler and not _uygunluk_dogrulandi(p, g):
            out.append({**p, "uygun": None, "nedenler": ["Trendyol tüm ilanlar için uygunluk döndürmedi."], "ham": g})
            continue
        out.append({**p, "uygun": not nedenler, "nedenler": nedenler, "ham": g})
    return out


def _uygunluk_dogrulandi(paket, govde):
    if not isinstance(govde, dict):
        return False
    from urllib.parse import urlsplit

    def yol(url):
        p = urlsplit(str(url or ""))
        return p.path.rstrip("/") if p.hostname == "www.trendyol.com" else ""

    detail = govde.get("detail")
    if isinstance(detail, dict):
        satirlar = [(url, x) for url, liste in detail.items() if isinstance(liste, list) for x in liste]
    elif isinstance(govde.get("items"), list):
        satirlar = [(x.get("productUrl"), x) for x in govde["items"] if isinstance(x, dict)]
    else:
        return False
    beklenen = {yol(l["url"]) for l in paket["listelemeler"]}
    uygun = {yol(url) for url, x in satirlar
             if isinstance(x, dict) and str(x.get("sellerId")) == str(paket["sellerId"])
             and isinstance(x.get("availabilityDetail"), dict) and x["availabilityDetail"].get("availability") is True}
    return bool(beklenen) and "" not in beklenen and beklenen == uygun


def _uygunluk_nedenleri(g) -> list:

    neden = []

    def gez(x, d=0):
        if d > 8:
            return
        if isinstance(x, dict):
            durum = x.get("availability")
            if durum in (False, "false") or (durum is None and x.get("reasonType")):
                r = x.get("reasonType") or x.get("reason")
                if r and r not in neden:
                    neden.append(r)
            for v in x.values():
                gez(v, d + 1)
        elif isinstance(x, list):
            for v in x:
                gez(v, d + 1)
    gez(g)
    return neden


def _tr_ust(s) -> str:

    s = " ".join(str(s or "").split())
    return s.replace("i", "İ").replace("ı", "I").upper()


def _defter_oku() -> list:
    try:
        return [json.loads(s) for s in DEFTER.read_text(encoding="utf-8").splitlines() if s.strip()]
    except (OSError, ValueError):
        return []


def _defter_yaz(k: dict) -> None:
    with _KILIT:
        DEFTER.parent.mkdir(parents=True, exist_ok=True)
        with open(DEFTER, "a", encoding="utf-8") as f:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")


def gonder(http: Http, paketler: list, onay: str, kip: str = "canli") -> dict:

    if _tr_ust(onay) != _tr_ust(BEYAN_ONAY):
        return {"status": "err", "hata": f"beyan onayı eksik: kutuya '{BEYAN_ONAY}' yazılmalı"}
    if kip == "canli" and ayar()["gonderim"] != "acik":
        return {"status": "err", "hata": "gönderim kapalı (config/ipr.json → \"gonderim\": \"acik\" yapılmadan canlı bildirim gitmez)"}
    uygun = [p for p in paketler if p.get("uygun") is True]
    sonuc = []
    for p in uygun:
        kimlik = f"{int(time.time() * 1000)}-{p['sellerId']}"
        ortak = {"kimlik": kimlik, "kip": kip, "saticilar": [p["sellerId"]], "saticiAd": p.get("saticiAd"),
                 "contentIdler": [x["contentId"] for x in p["listelemeler"]], "tur": p["tur"]}
        _defter_yaz({**ortak, "olay": "basladi", "zaman": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
        if kip == "test":
            kod, g = 200, {"id": "TEST-" + kimlik, "success": True}
        else:
            try:
                kod, g = http.post("violation-declarations", olusturma_govdesi(p, http.satici_id))
            except Exception as e:
                kod, g = None, {"hata": type(e).__name__}
        basarili = kod in (200, 201) and (not isinstance(g, dict) or g.get("success") is not False)
        belirsiz = kod is None or (isinstance(kod, int) and kod >= 500)
        _defter_yaz({**ortak, "olay": "sonuc", "zaman": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "http": kod,
                     "basarili": basarili, "belirsiz": belirsiz, "yanit": g if isinstance(g, dict) else str(g)[:300]})
        sonuc.append({"sellerId": p["sellerId"], "saticiAd": p.get("saticiAd"), "link": len(p["listelemeler"]),
                      "basarili": basarili, "belirsiz": belirsiz, "http": kod,
                      "kimlik": (g or {}).get("id") if isinstance(g, dict) else None})
    return {"status": "ok", "kip": kip, "gonderilen": sum(1 for s in sonuc if s["basarili"]), "atlanan": len(paketler) - len(uygun),
            "sonuc": sonuc}
