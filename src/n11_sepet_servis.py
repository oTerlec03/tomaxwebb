from __future__ import annotations

import re
import secrets
import threading
import time
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_FLOOR

from src import n11_donem_teklif as donem
from src import n11_sepet_netto as netto
from src.n11_donem_katilim import tarayicida_katil
from src.n11_sepet_magaza import indirim_formunu_kontrol_et, mevcut_indirimleri_oku
from src.n11_sepet_paneli import Panel, urun_katalogu

ISTANBUL = timezone(timedelta(hours=3))
KURUS = Decimal("0.01")
KESINTI = Decimal("22")
OZET_GECERLILIGI = 15 * 60
MAGAZA_YAZMA_ENGELI = (
    "N11 mağaza indiriminin kaydı ve paneldeki sonucu henüz doğrulanmadı. Canlı kayıt kapalı."
)

OKUMA = {
    "/api/n11/sepet/donem": "donem",
    "/api/n11/sepet/donem/urunler": "urunler",
    "/api/n11/sepet/donem/netto-indirimler": "netto_indirimler",
    "/api/n11/sepet/donem/netto-indirim-urunler": "netto_indirim_urunler",
    "/api/n11/sepet/netto/durum": "netto_durum",
}
YAZMA = {
    "/api/n11/sepet/donem/onizleme": "donem_onizleme",
    "/api/n11/sepet/donem/katil": "katil",
    "/api/n11/sepet/netto/onizleme": "netto_onizleme",
    "/api/n11/sepet/netto/olustur": "netto_olustur",
}


def _sayi(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        n = Decimal(str(value))
        return n if n.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def _tutar(value):
    return format(value, "f") if isinstance(value, Decimal) else value


def _kampanya_id(value):
    code = str(value or "")
    if not re.fullmatch(r"[1-9][0-9]{0,18}", code):
        raise ValueError("Geçerli N11 kampanya veya ürün kimliği gerekli.")
    return code


def _iso(milis):
    if milis is None:
        return None
    return datetime.fromtimestamp(milis / 1000, ISTANBUL).isoformat(timespec="minutes")


def _tarih_ms(text):
    try:
        return int(datetime.strptime(text, "%d.%m.%Y %H:%M").replace(
            tzinfo=ISTANBUL).timestamp() * 1000)
    except (TypeError, ValueError):
        return None


def _magaza_tarihi(deger):
    if not isinstance(deger, str):
        return None
    for desen in ("%d.%m.%Y %H:%M", "%d/%m/%Y %H:%M", "%d.%m.%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S"):
        try:
            return datetime.strptime(deger, desen).replace(tzinfo=ISTANBUL)
        except ValueError:
            continue
    return None


def _netto_magaza_kaydi(satir):
    ad = satir.get("Kampanya Adı")
    kimlik = satir.get("Kampanya Kodu")
    if (not isinstance(kimlik, str) or not kimlik or not isinstance(ad, str)
            or not re.match(r"^NETTO\s+NET!(?=$|[\s%—–-])", ad, re.I)):
        return None
    oranlar = re.findall(r"%\s*([0-9]{1,2}(?:[.,][0-9]{1,2})?)(?![\d.,])", ad)
    oran = _sayi(oranlar[0].replace(",", ".")) if len(oranlar) == 1 else None
    bas = _magaza_tarihi(satir.get("Başlangıç"))
    bit = _magaza_tarihi(satir.get("Bitiş"))
    return {
        "anahtar": kimlik, "id": kimlik, "ad": ad, "adet": None,
        "yuzde": _tutar(oran) if oran is not None and 0 < oran < 100 else None,
        "kosul": satir.get("Kampanya Koşulu"), "urunlerHazir": False,
        **netto.kayit_tarihleri(bas, bit),
    }


def _kampanya_json(c, katildi, aciklama=None):
    return {
        "id": c.kimlik, "ad": c.ad,
        "baslangic": _iso(c.bas_ms), "bitis": _iso(c.bitis_ms),
        "komisyonIndirimi": _tutar(c.komisyon_indirimi),
        "aciklama": aciklama if aciklama is not None else c.kosullar,
        "katildi": katildi, "durum": c.durum_etiketi or c.durum,
        "uygunAdet": c.uygun_urun_adedi, "saticiPayi": _tutar(c.satici_payi),
        "n11Payi": _tutar(c.n11_payi), "kuponlaBirlesir": c.kuponla_birlesir,
    }


def _magaza_pay_yuzdesi(c):
    match = re.search(r"\bSepette\s*%\s*([0-9]+(?:[.,][0-9]+)?)\s*İndirim\b", c.ad, re.I)
    if not match or c.satici_payi is None or c.n11_payi is None or c.adet_bazli is not False:
        return None
    oran = _sayi(match.group(1).replace(",", "."))
    if oran is None or not 0 < oran < 100 or c.satici_payi + c.n11_payi != 100:
        return None
    return oran * c.satici_payi / 100


@dataclass(frozen=True)
class _Kampanyalar:
    kampanyalar: dict
    acik: set
    katilan: set


@dataclass(frozen=True)
class _Adaylar:
    kampanya: donem.Kampanya
    katildi: bool
    urunler: tuple
    katilmis: tuple
    engeller: tuple


@dataclass(frozen=True)
class _Onizleme:
    bitis: float
    kampanya: str
    kimlikler: tuple
    plan: donem.Plan


class Servis:
    def __init__(self, root, *, katalog_istemcisi, maliyet_getir, kargo_getir,
                 donem_ayarlari, panel_yap=Panel, magaza_oku=mevcut_indirimleri_oku,
                 gonder=tarayicida_katil, formu_kontrol_et=indirim_formunu_kontrol_et):
        self._kayit = root / "data" / "n11_donem_katilim.sqlite3"
        self._katalog_istemcisi = katalog_istemcisi
        self._maliyet = maliyet_getir
        self._kargo = kargo_getir
        self._ayar = donem_ayarlari
        self._panel_yap = panel_yap
        self._magaza_oku = magaza_oku
        self._gonder = gonder
        self._formu_kontrol_et = formu_kontrol_et
        self._onizlemeler = {}
        self._kilit = threading.Lock()

    def _kampanyalar(self, panel):
        kampanyalar = {}
        acik = set()
        katilan = set()
        for katilinmis in (False, True):
            gorulen = katilan if katilinmis else acik
            for sayfa in panel.kampanya_sayfalari(katilinan=katilinmis):
                liste = donem.listeyi_ayir(sayfa)
                ham = sayfa["campaigns"]["content"]
                for kampanya, satir in zip(liste.kampanyalar, ham, strict=True):
                    if kampanya.kimlik in gorulen:
                        raise ValueError("N11 kampanya listesinde yinelenen kimlik var.")
                    gorulen.add(kampanya.kimlik)
                    kampanyalar.setdefault(kampanya.kimlik, replace(
                        kampanya, bas_ms=_tarih_ms(satir.get("startDate")),
                        bitis_ms=_tarih_ms(satir.get("endDate")),
                    ))
        return _Kampanyalar(kampanyalar, acik, katilan)

    def donem(self, _=None):
        state = self._kampanyalar(self._panel_yap())
        return {
            "status": "ok",
            "kampanyalar": [_kampanya_json(c, ident in state.katilan)
                           for ident, c in state.kampanyalar.items()],
            "katilabilir": len(state.acik), "katilinan": len(state.katilan),
        }

    def _adaylar(self, kimlik):
        panel = self._panel_yap()
        state = self._kampanyalar(panel)
        if kimlik not in state.kampanyalar:
            raise ValueError("N11 kampanyası güncel listede bulunamadı.")
        original = state.kampanyalar[kimlik]
        detail = panel.kampanya_detay(kimlik)
        c = donem.detayi_ayir(replace(original, katilim_acik=kimlik in state.acik), detail)
        engeller = []
        if not c.katilim_acik:
            engeller.append("N11 bu kampanyayı açık teklifler arasında göstermiyor.")
        if _magaza_pay_yuzdesi(c) is None:
            engeller.append("Mağazaya düşen sepet indirimi kesinleştirilemedi.")
        katilmis = ()
        if kimlik in state.katilan:
            katilmis = tuple(u for sayfa in panel.urun_sayfalari(kimlik, katilanlar=True)
                            for u in donem.urunleri_ayir(c, sayfa, katilanlar=True).urunler)
        if kimlik not in state.acik:
            return _Adaylar(c, bool(katilmis), (), katilmis, tuple(engeller))
        magaza = self._magaza_oku()
        indirim_urunleri = (set(map(str, magaza["urunIdleri"]))
                           if magaza.get("kapsamDogrulandi") is True else None)
        if indirim_urunleri is None:
            engeller.append(magaza.get("hata") or "Mağaza sepet indirimlerinin kapsamı doğrulanamadı.")
        urunler = []
        for sayfa in panel.urun_sayfalari(kimlik):
            dis_cakismalar = {}
            if indirim_urunleri is not None:
                dis_cakismalar = {
                    str(r.get("sellerStockCode") or "").strip().upper():
                    str(r.get("productId")) in indirim_urunleri
                    for r in sayfa["productItems"]["content"]
                }
            urunler.extend(donem.urunleri_ayir(c, sayfa, dis_cakismalar=dis_cakismalar).urunler)
        if c.uygun_urun_adedi is not None and len(urunler) != c.uygun_urun_adedi:
            engeller.append("N11 uygun ürün sayısı ile ürün listesi eşleşmiyor.")
        return _Adaylar(c, kimlik in state.katilan, tuple(urunler), katilmis, tuple(engeller))

    def _asgari(self, fiyat, ayar):
        return max(Decimal(str(ayar["min_kar_tl"])),
                   fiyat * Decimal(str(ayar["min_kar_yuzde"])) / 100)

    def _kar(self, kampanya, urun, fiyat):
        yuzde = _magaza_pay_yuzdesi(kampanya)
        komisyon = _sayi(urun.komisyon)
        if yuzde is None or komisyon is None:
            return None
        maliyet = _sayi(self._maliyet(urun.kod))
        kargo = _sayi(self._kargo(urun.kod))
        if maliyet is None or maliyet <= 0 or kargo is None or kargo < 0:
            return None
        net = fiyat * (1 - (yuzde + komisyon + KESINTI) / 100)
        return (net - maliyet - kargo).quantize(KURUS, rounding=ROUND_FLOOR)

    def _urun_satiri(self, adaylar, urun, ayar):
        mevcut = _sayi(urun.mevcut_fiyat)
        azami = _sayi(urun.azami_fiyat)
        teklif = min(mevcut, azami) if mevcut is not None and azami is not None else None
        neden = None
        kar = None
        if not urun.katildi:
            neden = next(iter(adaylar.engeller), None) or donem.aday_engeli(urun)
            if neden is None and teklif is None:
                neden = "Güncel satış fiyatı doğrulanamadı."
            if neden is None:
                kar = self._kar(adaylar.kampanya, urun, teklif)
                if kar is None:
                    neden = "Ürün maliyeti veya net kâr doğrulanamadı."
                elif kar < self._asgari(teklif, ayar):
                    neden = "Kokpit asgari kâr eşiğinin altında."
        return {
            "id": urun.kimlik, "stockCode": urun.kod, "n11ProductId": urun.kimlik,
            "ad": urun.ad, "mevcutFiyat": _tutar(mevcut), "azamiFiyat": _tutar(azami),
            "teklifFiyati": _tutar(teklif), "kar": _tutar(kar),
            "komisyon": _tutar(_sayi(urun.komisyon)), "stok": urun.stok,
            "uygun": neden is None and not urun.katildi, "neden": neden,
            "katildi": bool(urun.katildi),
        }

    def _urun_yaniti(self, adaylar, ayar):
        satirlar = [self._urun_satiri(adaylar, u, ayar) for u in (*adaylar.urunler, *adaylar.katilmis)]
        return {
            "status": "ok", "kampanya": _kampanya_json(adaylar.kampanya, adaylar.katildi),
            "urunler": satirlar, "engeller": list(adaylar.engeller),
            "yazmaHazir": not adaylar.engeller and any(r["uygun"] for r in satirlar),
        }

    def urunler(self, q):
        return self._urun_yaniti(self._adaylar(_kampanya_id(q.get("kampanya"))), self._ayar())

    def _planla(self, adaylar, kimlikler, ayar):
        yanit = self._urun_yaniti(adaylar, ayar)
        satir = {r["id"]: r for r in yanit["urunler"]}
        fiyatlar = {}
        engeller = list(adaylar.engeller)
        for k in kimlikler:
            r = satir.get(k)
            if r is None or not r["uygun"]:
                engeller.append(f"{k}: " + ((r or {}).get("neden") or "Ürün güncel teklifte uygun değil."))
            else:
                fiyatlar[k] = r["teklifFiyati"]
        plan = donem.planla(adaylar.kampanya, adaylar.urunler, fiyatlar, kar_hesapla=self._kar,
                            asgari_kar=ayar["min_kar_tl"])
        if engeller:
            return replace(plan, engeller=tuple(engeller) + plan.engeller, parmak_izi="")
        return plan

    def donem_onizleme(self, data):
        kid = _kampanya_id(data.get("kampanya"))
        value = data.get("urunler")
        if not isinstance(value, list) or not value or len(value) > 50:
            raise ValueError("Tek seferde 1–50 ürün seçin.")
        ids = tuple(_kampanya_id(k) for k in value)
        if len(set(ids)) != len(ids):
            raise ValueError("Aynı ürün birden fazla seçildi.")
        plan = self._planla(self._adaylar(kid), ids, self._ayar())
        if plan.engeller:
            return {"status": "err", "hata": plan.engeller[0], "engeller": list(plan.engeller)}
        anahtar = secrets.token_urlsafe(24)
        simdi = time.monotonic()
        with self._kilit:
            self._onizlemeler = {k: v for k, v in self._onizlemeler.items() if v.bitis > simdi}
            if len(self._onizlemeler) >= 48:
                raise ValueError("Çok fazla açık önizleme var.")
            self._onizlemeler[anahtar] = _Onizleme(simdi + OZET_GECERLILIGI, kid, ids, plan)
        return {"status": "ok", "onayAnahtari": anahtar,
                "urunler": [{"id": t.kimlik, "stockCode": t.kod, "ad": t.ad,
                             "teklifFiyati": _tutar(t.fiyat), "kar": _tutar(t.kar)}
                            for t in plan.teklifler], "engeller": []}

    def _katilim_dogrula(self, plan):
        panel = self._panel_yap()
        return {
            str(row["productId"]): _sayi(row.get("currentPrice"))
            for sayfa in panel.urun_sayfalari(plan.kampanya.kimlik, katilanlar=True)
            for row in sayfa["productItems"]["content"]
            if _sayi(row.get("currentPrice")) is not None
            and _sayi(row.get("currentPrice")) == _sayi(row.get("displayPrice"))
        }

    def katil(self, data):
        if data.get("onay") is not True or not isinstance(data.get("onayAnahtari"), str):
            raise ValueError("Önizlemeye bağlı açık katılım onayı gerekli.")
        anahtar = data["onayAnahtari"]
        with self._kilit:
            onizleme = self._onizlemeler.pop(anahtar, None)
        if not onizleme or onizleme.bitis <= time.monotonic():
            raise ValueError("Önizleme yok, kullanılmış veya süresi dolmuş.")
        sonuc = donem.onayla(
            onizleme.plan,
            taze_plan=lambda: self._planla(self._adaylar(onizleme.kampanya),
                                          onizleme.kimlikler, self._ayar()),
            gonder=self._gonder, dogrula=self._katilim_dogrula, kayit_yolu=self._kayit,
        )
        if sonuc.durum == "dogrulandi":
            return {"status": "ok", "uygulanan": len(onizleme.plan.teklifler),
                    "urunler": [{"id": t.kimlik, "stockCode": t.kod, "sonuc": "Katıldı"}
                               for t in onizleme.plan.teklifler]}
        if sonuc.durum == "belirsiz":
            return {"status": "belirsiz", "hata": sonuc.mesaj, "kontrolGerekli": True}
        return {"status": "err", "hata": sonuc.mesaj}

    def netto_indirimler(self, _=None):
        magaza = self._magaza_oku()
        durum = magaza.get("durum")
        if durum not in ("bos", "kayit_var") and magaza.get("kapsamDogrulandi") is not True:
            return {"status": "err", "hata": magaza.get("hata") or "N11 NETTO NET! kayıtları okunamadı."}
        kayitlar = {}
        for satir in magaza.get("mevcut") or []:
            kayit = _netto_magaza_kaydi(satir)
            if kayit is not None:
                kayitlar.setdefault(kayit["anahtar"], kayit)
        uyari = ("Panelde görünen kayıtlar listelendi. Tüm sayfalar ve ürün ayrıntıları doğrulanmadı."
                 if durum == "kayit_var" else None)
        return {"status": "ok", "indirimler": list(kayitlar.values()), "uyari": uyari}

    def netto_indirim_urunler(self, _=None):
        return {"status": "err", "hata": "Bu indirimin ürün kapsamı N11 panelinde doğrulanmadı."}

    def netto_durum(self, _=None):
        magaza = self._magaza_oku()
        form = self._formu_kontrol_et()
        engeller = [form.get("hata") or MAGAZA_YAZMA_ENGELI]
        if not magaza.get("kapsamDogrulandi"):
            engeller.append(magaza.get("hata") or "Mağaza indirim listesi doğrulanamadı.")
        kayitlar = [
            {"id": r.get("Kampanya Kodu"), "ad": r.get("Kampanya Adı"),
             "baslangic": r.get("Başlangıç"), "bitis": r.get("Bitiş"),
             "kosul": r.get("Kampanya Koşulu")}
            for r in (magaza.get("mevcut") or [])
        ]
        return {"status": "ok", "mevcut": kayitlar if kayitlar or magaza.get("kapsamDogrulandi") else None,
                "yazmaHazir": False, "engeller": engeller, "form": form,
                "ayar": {"ust": 15, "alt": 6, "adim": 1, "min_kar_tl": self._ayar()["min_kar_tl"]}}

    def netto_onizleme(self, ayar):

        magaza = self._magaza_oku()
        if magaza.get("kapsamDogrulandi") is not True:
            raise ValueError(magaza.get("hata") or "Mağaza indirimlerinin ürün kapsamı doğrulanamadı.")
        panel = self._panel_yap()
        kampanyalar = self._kampanyalar(panel)
        katilim = set()
        for kid in kampanyalar.katilan:
            for sayfa in panel.urun_sayfalari(kid, katilanlar=True):
                for r in sayfa["productItems"]["content"]:
                    katilim.add(_kampanya_id(r.get("productId")))
        komisyon = panel.komisyon_uyelikleri()
        katalog = urun_katalogu(self._katalog_istemcisi())
        for kod in komisyon:
            urun = katalog.get(kod)
            if urun is not None:
                katilim.add(_kampanya_id(urun.get("n11ProductId")))
        plan = netto.plan_hazirla(
            list(katalog.values()), katilim_urunleri=katilim,
            cakisan_urunleri=magaza["urunIdleri"],
            kapsam_dogrulandi={"katalog": True, "katilim": True, "cakisma": True},
            ayar=ayar, maliyet_getir=self._maliyet, kargo_getir=self._kargo,
        )
        return {"status": "ok", **plan, "yazmaHazir": False, "engeller": [MAGAZA_YAZMA_ENGELI]}

    def netto_olustur(self, _):
        return {"status": "err", "hata": MAGAZA_YAZMA_ENGELI, "yazmaHazir": False}
