from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_FLOOR
from pathlib import Path

ISTANBUL = timezone(timedelta(hours=3))
BUTCE_MIN, BUTCE_MAX = 1000, 1_000_000
ONIZLEME_SURESI = timedelta(minutes=15)
KAMPANYA_KAPANIS_FARKI = timedelta(minutes=5)
KURUS = Decimal("0.01")
OKUMA = {"/api/hb/netto/durum": "durum", "/api/hb/netto/kayitlar": "kayitlar"}
YAZMA = {"/api/hb/netto/onizleme": "onizleme", "/api/hb/netto/olustur": "olustur"}

_MESAJ = {
    "onaylandi": "Kupon kaydedildi.",
    "bekliyor": "Hepsiburada isteği aldı. Kuponun panel kaydı henüz doğrulanmadı.",
    "belirsiz": "Gönderimin sonucu doğrulanamadı. Tekrar göndermeden Kuponlarım ekranını kontrol edin.",
    "gonderiliyor": "Kupon için gönderim zaten başladı.",
    "reddedildi": "Hepsiburada kuponu reddetti.",
}


def _sayi(deger, *, negatif=False):
    try:
        sayi = Decimal(str(deger))
        return sayi if sayi.is_finite() and (negatif or sayi >= 0) else None
    except (ValueError, InvalidOperation):
        return None


def _tamsayi(deger, ad):
    sayi = _sayi(deger)
    if sayi is None or sayi > BUTCE_MAX or sayi != sayi.to_integral_value():
        raise ValueError(f"{ad} tam sayı olarak girilmeli.")
    return int(sayi)


def _tarih(deger):
    try:
        tarih = datetime.fromisoformat(deger)
        return (tarih if tarih.tzinfo else tarih.replace(tzinfo=ISTANBUL)).astimezone(ISTANBUL)
    except (ValueError, TypeError, OverflowError) as hata:
        raise ValueError("Kupon için geçerli başlangıç ve bitiş tarihi girin.") from hata


def _skular(deger):
    if not isinstance(deger, list) or any(
            not isinstance(s, str) or not s.strip() or len(s) > 128 for s in deger):
        raise ValueError("Ürün seçimi açık bir HB SKU listesi olmalı.")
    secim = sorted(set(deger))
    if len(secim) != len(deger):
        raise ValueError("Seçimde aynı ürün birden fazla kez var.")
    return secim


def _json(veri):
    return json.dumps(veri, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _imza(veri):
    return hashlib.sha256(_json(veri).encode("utf-8")).hexdigest()


def _kimlik_kumesi(veri):
    if not isinstance(veri, (list, set, frozenset, tuple)) or any(
            not isinstance(s, str) or not s for s in veri):
        raise ValueError("Hepsiburada ürün kapsamı doğrulanamadı.")
    return set(veri)


class Servis:
    def __init__(self, kayit_yolu, *, panel, katalog, kar, kapsam, ayarlar, deneme=False,
                 saat=None):
        self.yol = Path(kayit_yolu)
        self.panel, self.katalog, self.kar = panel, katalog, kar
        self.kapsam, self.ayarlar, self.deneme = kapsam, ayarlar, bool(deneme)
        self.saat = saat or (lambda: datetime.now(ISTANBUL))
        self.yol.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS hb_netto_ozet (
                    anahtar TEXT PRIMARY KEY, bitis REAL NOT NULL, parmak TEXT NOT NULL,
                    istek TEXT NOT NULL, denetim TEXT NOT NULL, deneme INTEGER NOT NULL,
                    deneme_no INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS hb_netto_kayit (
                    id INTEGER PRIMARY KEY, parmak TEXT NOT NULL, deneme INTEGER NOT NULL,
                    istek TEXT NOT NULL, kapsam TEXT NOT NULL, durum TEXT NOT NULL,
                    bas TEXT NOT NULL, bit TEXT NOT NULL, panel_id TEXT, mesaj TEXT,
                    gonderim_zamani REAL NOT NULL, deneme_no INTEGER NOT NULL,
                    UNIQUE(parmak, deneme)
                );
            """)

    @contextmanager
    def _db(self):
        with closing(sqlite3.connect(self.yol, timeout=20)) as db:
            db.row_factory = sqlite3.Row
            with db:
                yield db

    def _tabanlar(self):
        ayar = self.ayarlar()
        tabanlar = {}
        for alan in ("min_kar_tl", "min_kar_yuzde"):
            v = _sayi(ayar.get(alan))
            if v is None or (alan == "min_kar_yuzde" and v > 100):
                raise ValueError("Kokpit asgari kâr ayarları okunamadı.")
            tabanlar[alan] = v
        return tabanlar

    def durum(self, _=None):
        bas = (self.saat() + timedelta(hours=2)).replace(second=0, microsecond=0)
        ayar = {k: float(v) for k, v in self._tabanlar().items()}
        ayar.update(baslangic=bas.isoformat(timespec="minutes"),
                    bitis=(bas + timedelta(days=7)).isoformat(timespec="minutes"))
        return {"status": "ok", "deneme": self.deneme, "ayar": ayar, "butceMin": BUTCE_MIN,
                "butceMax": BUTCE_MAX, "limitler": self.panel.limitler()}

    def _kosullar(self, veri):
        bas, bit = _tarih(veri.get("baslangic")), _tarih(veri.get("bitis"))
        simdi = self.saat()
        if not simdi + timedelta(hours=1) <= bas <= simdi + timedelta(days=31):
            raise ValueError("Başlangıç en az bir saat, en çok 31 gün ileride olmalı.")
        if not timedelta(hours=1) <= bit - bas <= timedelta(days=30):
            raise ValueError("Kupon süresi bir saat ile 30 gün arasında olmalı.")
        butce = _tamsayi(veri.get("butce"), "Kupon bütçesi")
        alt, tutar = _tamsayi(veri.get("altLimit"), "Alt limit"), _tamsayi(veri.get("tutar"), "Kupon tutarı")
        if not BUTCE_MIN <= butce <= BUTCE_MAX or not 0 < tutar <= butce:
            raise ValueError("Bütçe 1.000 ile 1.000.000 TL arasında ve kupon tutarını karşılayacak düzeyde olmalı.")
        limitler = self.panel.limitler()
        if not any(s["altLimit"] == alt and tutar in s["tutarlar"] for s in limitler):
            raise ValueError("Bu alışveriş alt limiti ve kupon tutarı Hepsiburada seçeneklerinde yok.")
        kosullar = {"butce": butce, "altLimit": alt, "tutar": tutar,
                    "baslangic": bas.isoformat(), "bitis": bit.isoformat()}
        for alan, varsayilan in self._tabanlar().items():
            deger = _sayi(veri.get(alan, varsayilan))
            if deger is None or (alan == "min_kar_yuzde" and deger > 100):
                raise ValueError("Asgari kâr negatif olamaz ve kâr yüzdesi 100'ü geçemez.")
            kosullar[alan] = float(deger)
        return kosullar

    def _yerel_kapsam(self, db, kosullar):

        yeni_son = _tarih(kosullar["bitis"]) + KAMPANYA_KAPANIS_FARKI
        onceki_son_esigi = _tarih(kosullar["baslangic"]) - KAMPANYA_KAPANIS_FARKI
        kayitlar = db.execute(
            """SELECT kapsam FROM hb_netto_kayit
               WHERE deneme=? AND durum!='reddedildi' AND bas<? AND bit>?""",
            (int(self.deneme), yeni_son.isoformat(), onceki_son_esigi.isoformat()))
        return {sku for kayit in kayitlar for sku in json.loads(kayit["kapsam"])}

    def _urun(self, urun, secilebilir, cakisan, kosullar, gelirler):
        sku = urun["sku"]
        stok = _sayi(urun.get("stok"))
        fiyat = _sayi(urun.get("fiyat"))
        aile = urun.get("varyantlar") or []
        neden = None
        if urun.get("aktif") is not True or sku not in secilebilir:
            neden = "Kupona uygun satışta ürünler arasında yok."
        elif not stok or stok < 1:
            neden = "Stok yok."
        elif not aile or sku not in {v["sku"] for v in aile}:
            neden = "Varyant kapsamı doğrulanamadı."
        karlar = []
        kar_altinda = False
        for varyant in aile:
            if neden:
                break
            vs = varyant["sku"]
            if vs in cakisan:
                neden = "Aynı tarihlerde kampanya veya kupon kapsamında."
                break
            f = _sayi(varyant.get("fiyat"))
            kom = _sayi(varyant.get("komisyon"))
            if not f or kom is None or kom > 100 or not varyant.get("kod"):
                neden = "Varyant fiyatı, satıcı kodu veya komisyonu eksik."
                break
            if vs not in gelirler:
                gelirler[vs] = _sayi(self.kar(varyant), negatif=True)
            once = gelirler[vs]
            if once is None:
                neden = "Varyantın satış kârı doğrulanamadı."
                break
            son = (once - kosullar["tutar"]).quantize(KURUS, rounding=ROUND_FLOOR)
            karlar.append(son)
            alt = max(Decimal(str(kosullar["min_kar_tl"])), f * Decimal(str(kosullar["min_kar_yuzde"])) / 100)
            if son < alt:
                kar_altinda = True
        if neden is None and kar_altinda:
            neden = "En az bir varyant kupondan sonra asgari kârın altında."
        return {"sku": sku, "ad": urun.get("ad") or sku, "kod": urun.get("kod") or "",
                "stok": int(stok or 0), "fiyat": float(fiyat) if fiyat is not None else None,
                "kar": float(min(karlar)) if karlar and len(karlar) == len(aile) else None, "varyantAdedi": len(aile),
                "uygun": neden is None, "neden": neden}

    def _plan(self, veri, secim, *, yalniz_secim=False):
        kosullar = self._kosullar(veri)
        bas = kosullar["baslangic"]
        bit = (_tarih(kosullar["bitis"]) + KAMPANYA_KAPANIS_FARKI).isoformat()
        urunler, aileler, varyantlar = {}, {}, {}
        secili = set(secim)
        for u in self.katalog():
            sku = u["sku"]
            if not isinstance(sku, str) or not sku or sku in urunler:
                raise ValueError("Hepsiburada kataloğunda eksik veya yinelenen SKU var.")
            if yalniz_secim and sku not in secili:
                continue
            aile = u.get("varyantlar") or []
            if not isinstance(aile, list) or any(not isinstance(v, dict) or not v.get("sku") for v in aile):
                raise ValueError("Varyant kapsamı okunamadı.")
            urunler[sku] = u
            aileler[sku] = sorted({v["sku"] for v in aile})
            for v in aile:
                if v["sku"] in varyantlar and varyantlar[v["sku"]] != v:
                    raise ValueError("Aynı varyant için çelişen katalog verisi geldi.")
                varyantlar[v["sku"]] = v
        panel_uygun = _kimlik_kumesi(self.panel.uygun_skus())
        cakisan = _kimlik_kumesi(self.panel.kupon_kapsami(bas, kosullar["bitis"]))
        with self._db() as db:
            cakisan |= self._yerel_kapsam(db, kosullar)
        incelenecek = {vs for sku, u in urunler.items()
                       if u.get("aktif") is True and sku in panel_uygun and (_sayi(u.get("stok")) or 0) >= 1
                       and cakisan.isdisjoint(aileler[sku]) for vs in aileler[sku]}
        if incelenecek:
            cakisan |= _kimlik_kumesi(self.kapsam([varyantlar[s] for s in sorted(incelenecek)], bas, bit))
        gelirler = {}
        satirlar = [self._urun(u, panel_uygun, cakisan, kosullar, gelirler) for u in urunler.values()]
        secili_satirlar = [u for u in satirlar if u["sku"] in secili]
        eksikler = sorted(secili - urunler.keys())
        engeller = [f"Seçili SKU katalogda yok: {s}" for s in eksikler]
        engeller.extend(f"{u['sku']}: {u['neden']}" for u in secili_satirlar if not u["uygun"])
        ozet = dict(kosullar, skular=secim, kullanim=kosullar["butce"] // kosullar["tutar"])
        aile = sorted({v for sku in secim for v in aileler.get(sku, [])})
        denetim = {u["sku"]: [u["fiyat"], u["kar"], aileler[u["sku"]]] for u in secili_satirlar}
        return {"status": "ok", "deneme": self.deneme, "urunler": satirlar,
                "uygunAdet": sum(u["uygun"] for u in satirlar), "seciliAdet": len(secim),
                "onizlemeId": None, "ozet": ozet, "engeller": engeller}, aile, _imza(denetim)

    def onizleme(self, veri):
        secim = _skular(veri["skular"]) if "skular" in veri else []
        plan, _, denetim = self._plan(veri, secim, yalniz_secim=bool(secim))
        if secim and not plan["engeller"]:
            istek = plan["ozet"]
            parmak = _imza({k: istek[k] for k in ("baslangic", "bitis", "butce", "altLimit", "tutar", "skular")})
            anahtar = secrets.token_urlsafe(30)
            simdi = self.saat()
            with self._db() as db:
                db.execute("BEGIN IMMEDIATE")
                kayit = db.execute("SELECT deneme_no, durum FROM hb_netto_kayit WHERE parmak=? AND deneme=?",
                                   (parmak, int(self.deneme))).fetchone()
                deneme_no = 1 if not kayit else kayit["deneme_no"] + int(kayit["durum"] == "reddedildi")
                db.execute("DELETE FROM hb_netto_ozet WHERE bitis < ?", ((simdi - timedelta(days=1)).timestamp(),))
                db.execute("INSERT INTO hb_netto_ozet VALUES (?,?,?,?,?,?,?)", (anahtar,
                    (simdi + ONIZLEME_SURESI).timestamp(), parmak, _json(istek), denetim, int(self.deneme), deneme_no))
            plan["onizlemeId"] = anahtar
        return plan

    def _kayit(self, satir):
        kayit = json.loads(satir["istek"])
        durum = satir["durum"]
        if durum == "gonderiliyor" and self.saat().timestamp() - satir["gonderim_zamani"] > 600:
            durum = "belirsiz"
        kayit.update(id=str(satir["id"]), ad="NETTO NET!", adet=len(kayit["skular"]),
                     panelId=satir["panel_id"], durum=durum, deneme=bool(satir["deneme"]),
                     mesaj=satir["mesaj"] or _MESAJ[durum])
        return kayit

    def _sonuc(self, satir):
        kayit = self._kayit(satir)
        return {"status": "hata" if kayit["durum"] in ("belirsiz", "reddedildi") else "ok",
                "durum": kayit["durum"], "deneme": self.deneme, "kayit": kayit, "mesaj": kayit["mesaj"]}

    def kayitlar(self, _=None):
        with self._db() as db:
            bekleyen = db.execute("""SELECT id,panel_id,istek FROM hb_netto_kayit
                                     WHERE deneme=? AND (durum IN ('bekliyor','belirsiz')
                                       OR (durum='gonderiliyor' AND gonderim_zamani < ?))""",
                                  (int(self.deneme), self.saat().timestamp() - 600)).fetchall()
        for kayit in bekleyen:
            try:
                sonuc = self.panel.durum_sorgula(kayit["panel_id"], json.loads(kayit["istek"]))
            except Exception:
                break
            cid = str(sonuc.get("id") or "")
            if sonuc.get("durum") == "onaylandi" and cid and kayit["panel_id"] in (None, cid):
                with self._db() as db:
                    db.execute("""UPDATE hb_netto_kayit SET durum='onaylandi',panel_id=?,mesaj=NULL
                                  WHERE id=? AND durum IN ('bekliyor','belirsiz','gonderiliyor')""",
                               (cid, kayit["id"]))
        with self._db() as db:
            satirlar = db.execute("SELECT * FROM hb_netto_kayit WHERE deneme=? ORDER BY id DESC",
                                  (int(self.deneme),))
            return {"status": "ok", "deneme": self.deneme, "kayitlar": [self._kayit(r) for r in satirlar]}

    def olustur(self, veri):
        if self.deneme and getattr(self.panel, "deneme", False) is not True:
            raise ValueError("Önizleme ortamında yalnızca yerel deneme paneli kullanılabilir.")
        anahtar = veri.get("onizlemeId")
        if veri.get("onay") is not True or not isinstance(anahtar, str):
            raise ValueError("Kuponu oluşturmak için önizlemeyi açıkça onaylayın.")
        with self._db() as db:
            oniz = db.execute("SELECT * FROM hb_netto_ozet WHERE anahtar=? AND deneme=?",
                              (anahtar, int(self.deneme))).fetchone()
            if not oniz:
                raise ValueError("Onaylanacak kupon önizlemesi bulunamadı.")
            kimlik = (oniz["parmak"], int(self.deneme))
            bul = "SELECT * FROM hb_netto_kayit WHERE parmak=? AND deneme=?"
            once = db.execute(bul, kimlik).fetchone()
            if once and (once["durum"] != "reddedildi" or once["deneme_no"] >= oniz["deneme_no"]):
                return self._sonuc(once)
        if self.saat().timestamp() >= oniz["bitis"]:
            raise ValueError("Önizleme süresi doldu. Kuponu tekrar önizleyin.")
        istek = json.loads(oniz["istek"])
        try:
            plan, aile, denetim = self._plan(istek, istek["skular"], yalniz_secim=True)
        except ValueError:
            with self._db() as db:
                once = db.execute(bul, kimlik).fetchone()
                if once and (once["durum"] != "reddedildi" or once["deneme_no"] >= oniz["deneme_no"]):
                    return self._sonuc(once)
            raise
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            once = db.execute(bul, kimlik).fetchone()
            if once and (once["durum"] != "reddedildi" or once["deneme_no"] >= oniz["deneme_no"]):
                return self._sonuc(once)
            if (plan["engeller"] or denetim != oniz["denetim"]
                    or not set(aile).isdisjoint(self._yerel_kapsam(db, istek))):
                raise ValueError("Ürün uygunluğu, kârı veya kupon kapsamı değişti. Yeniden önizleyin.")
            if self.saat().timestamp() >= oniz["bitis"]:
                raise ValueError("Önizleme süresi doldu. Kuponu tekrar önizleyin.")
            db.execute("""INSERT INTO hb_netto_kayit (parmak, deneme, istek, kapsam, durum, bas, bit,
                                                       gonderim_zamani, deneme_no)
                          VALUES (?,?,?,?,'gonderiliyor',?,?,?,?)
                          ON CONFLICT(parmak,deneme) DO UPDATE SET istek=excluded.istek, kapsam=excluded.kapsam,
                              durum='gonderiliyor', panel_id=NULL, mesaj=NULL, gonderim_zamani=excluded.gonderim_zamani,
                              deneme_no=excluded.deneme_no""",
                       (*kimlik, _json(istek), _json(aile), istek["baslangic"], istek["bitis"],
                        self.saat().timestamp(), oniz["deneme_no"]))

        durum, panel_id, mesaj = "belirsiz", None, None
        try:
            sonuc = self.panel.olustur(skular=istek["skular"], butce=istek["butce"],
                                       alt_limit=istek["altLimit"], tutar=istek["tutar"],
                                       baslangic=istek["baslangic"], bitis=istek["bitis"])
            if isinstance(sonuc, dict) and sonuc.get("durum") in ("bekliyor", "onaylandi"):
                panel_id = str(sonuc["id"]) if sonuc.get("id") else None
                durum = "onaylandi" if panel_id and sonuc["durum"] == "onaylandi" else "bekliyor"
        except Exception as hata:

            from .hb_netto_panel import ReddedildiHatasi
            if isinstance(hata, ReddedildiHatasi):
                durum, mesaj = "reddedildi", str(hata)
        with self._db() as db:
            db.execute("UPDATE hb_netto_kayit SET durum=?, panel_id=?, mesaj=? WHERE parmak=? AND deneme=?",
                       (durum, panel_id, mesaj, *kimlik))
            return self._sonuc(db.execute(bul, kimlik).fetchone())
