from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from pathlib import Path


Sayi = Decimal | str | int | float
KURUS = Decimal("0.01")


@dataclass(frozen=True)
class Kampanya:
    kimlik: str
    ad: str
    bas_ms: int | None
    bitis_ms: int | None
    katilim_acik: bool | None
    kosullar: str = ""
    durum: str = ""
    durum_etiketi: str = ""
    komisyon_indirimi: Decimal | None = None
    kalan_gun: int | None = None
    uygun_urun_adedi: int | None = None
    satici_payi: Decimal | None = None
    n11_payi: Decimal | None = None
    kuponla_birlesir: bool | None = None
    adet_bazli: bool | None = None


@dataclass(frozen=True)
class KampanyaListesi:
    kampanyalar: tuple[Kampanya, ...]
    katilabilir_adet: int | None
    katildigimiz_adet: int | None
    yalniz_katildiklarimiz: bool | None


@dataclass(frozen=True)
class Urun:
    kimlik: str
    kod: str
    ad: str
    uygun: bool | None
    cakisma: bool | None
    katildi: bool | None
    azami_fiyat: Sayi | None
    komisyon: Sayi | None
    stok: int | None
    mevcut_fiyat: Sayi | None = None
    gorunen_fiyat: Sayi | None = None
    gorsel: str = ""
    indirimli_komisyon: Decimal | None = None


@dataclass(frozen=True)
class UrunSayfasi:
    urunler: tuple[Urun, ...]
    sayfa: int | None
    toplam_sayfa: int | None
    toplam_adet: int | None
    son_sayfa: bool | None


@dataclass(frozen=True)
class Teklif:
    kimlik: str
    kod: str
    ad: str
    fiyat: Decimal
    azami_fiyat: Decimal
    komisyon: Decimal
    kar: Decimal
    stok: int
    mevcut_fiyat: Decimal | None
    gorunen_fiyat: Decimal | None


@dataclass(frozen=True)
class Plan:
    kampanya: Kampanya
    teklifler: tuple[Teklif, ...]
    engeller: tuple[str, ...]
    parmak_izi: str


@dataclass(frozen=True)
class OnaySonucu:
    durum: str
    mesaj: str


class KatilimOncesiHata(RuntimeError):
    pass


KarHesapla = Callable[[Kampanya, Urun, Decimal], Sayi | None]
Dogrula = Callable[[Plan], Mapping[str, Sayi]]


def _sayi(deger: Sayi | None) -> Decimal | None:
    if not isinstance(deger, (Decimal, str, int, float)) or isinstance(deger, bool):
        return None
    try:
        sayi = Decimal(str(deger))
    except (InvalidOperation, ValueError):
        return None
    return sayi if sayi.is_finite() else None


def _para(deger: Sayi | None) -> Decimal | None:
    sayi = _sayi(deger)
    if sayi is None:
        return None
    try:
        tutar = sayi.quantize(KURUS)
    except InvalidOperation:
        return None
    return tutar if tutar == sayi and tutar > 0 else None


def _metin(deger: object) -> str:
    return deger.strip() if isinstance(deger, str) else ""


def _kimlik(deger: object) -> str:
    sonuc = str(deger) if type(deger) is int else _metin(deger)
    return sonuc if sonuc.isascii() and sonuc.isdecimal() else ""


def _tam_sayi(deger: object) -> int | None:
    return deger if type(deger) is int else None


def _durum(deger: object) -> bool | None:
    return deger if type(deger) is bool else None


def _yuzde(deger: Sayi | None) -> Decimal | None:
    sayi = _sayi(deger)
    return sayi.normalize() if sayi is not None and 0 <= sayi <= 100 else None


class _KosulMetni(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.bolumler: list[str] = []
        self._gizli = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in {"script", "style"}:
            self._gizli += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self._gizli:
            self._gizli -= 1

    def handle_data(self, data: str) -> None:
        if not self._gizli and data.strip():
            self.bolumler.extend(data.split())


def listeyi_ayir(
    veri: Mapping,
    *,
    katilim_durumlari: Mapping[str, bool] | None = None,
) -> KampanyaListesi:

    kampanya_sayfasi = veri.get("campaigns")
    satirlar = kampanya_sayfasi.get("content") if isinstance(kampanya_sayfasi, Mapping) else None
    if not isinstance(satirlar, list):
        raise ValueError("N11 kampanya listesi beklenen biçimde gelmedi.")

    sonuc = []
    gorulen: set[str] = set()
    durumlar = katilim_durumlari or {}
    for satir in satirlar:
        if not isinstance(satir, Mapping):
            raise ValueError("N11 kampanya satırı beklenen biçimde gelmedi.")
        kimlik, ad = _kimlik(satir.get("campaignId")), _metin(satir.get("name"))
        if not kimlik or not ad or kimlik in gorulen:
            raise ValueError("N11 kampanya kimliği veya adı eksik ya da yineleniyor.")
        gorulen.add(kimlik)
        sonuc.append(Kampanya(
            kimlik=kimlik, ad=ad,
            bas_ms=_tam_sayi(satir.get("startDate")),
            bitis_ms=_tam_sayi(satir.get("endDate")),
            katilim_acik=_durum(durumlar.get(kimlik)),
            durum=_metin(satir.get("status")),
            durum_etiketi=_metin(satir.get("statusBadge")),
            komisyon_indirimi=_yuzde(satir.get("commissionDiscount")),
            kalan_gun=_tam_sayi(satir.get("daysUntilEnd")),
        ))

    filtre = veri.get("filter")
    return KampanyaListesi(
        kampanyalar=tuple(sonuc),
        katilabilir_adet=_tam_sayi(veri.get("joinableCount")),
        katildigimiz_adet=_tam_sayi(veri.get("joinedCount")),
        yalniz_katildiklarimiz=_durum(filtre.get("joinedOnly")) if isinstance(filtre, Mapping) else None,
    )


def detayi_ayir(kampanya: Kampanya, veri: Mapping) -> Kampanya:

    ad = _metin(veri.get("campaignName"))
    if ad != kampanya.ad:
        raise ValueError("N11 kampanya detayının adı seçilen kampanyayla eşleşmiyor.")
    bas_ms = _tam_sayi(veri.get("startDate"))
    bitis_ms = _tam_sayi(veri.get("endDate"))
    if (kampanya.bas_ms is not None and kampanya.bas_ms != bas_ms
            or kampanya.bitis_ms is not None and kampanya.bitis_ms != bitis_ms):
        raise ValueError("N11 kampanya listesindeki tarihler detayla eşleşmiyor.")

    okuyucu = _KosulMetni()
    okuyucu.feed(_metin(veri.get("campaignHtml")))
    okuyucu.close()
    return replace(
        kampanya, bas_ms=bas_ms, bitis_ms=bitis_ms, kosullar=" ".join(okuyucu.bolumler),
        komisyon_indirimi=_yuzde(veri.get("commissionDiscount")),
        uygun_urun_adedi=_tam_sayi(veri.get("suitableProductCount")),
        satici_payi=_yuzde(veri.get("sellerShare")),
        n11_payi=_yuzde(veri.get("n11Share")),
        kuponla_birlesir=_durum(veri.get("canBeUsedWithVoucher")),
        adet_bazli=_durum(veri.get("quantityBasedCascading")),
    )


def urunleri_ayir(
    kampanya: Kampanya,
    veri: Mapping,
    *,
    katilanlar: bool = False,
    dis_cakismalar: Mapping[str, bool] | None = None,
) -> UrunSayfasi:

    sorgu = veri.get("searchCriteria")
    if (not isinstance(sorgu, Mapping) or _kimlik(sorgu.get("campaignId")) != kampanya.kimlik
            or _durum(sorgu.get("includedInCampaign")) is not katilanlar):
        raise ValueError("N11 ürün yanıtı seçilen kampanya ve katılım durumuyla eşleşmiyor.")
    sayfa = veri.get("productItems")
    satirlar = sayfa.get("content") if isinstance(sayfa, Mapping) else None
    if not isinstance(satirlar, list):
        raise ValueError("N11 kampanya ürün listesi beklenen biçimde gelmedi.")

    sonuc = []
    gorulen: set[str] = set()
    cakismalar = dis_cakismalar or {}
    for satir in satirlar:
        if not isinstance(satir, Mapping):
            raise ValueError("N11 kampanya ürün satırı beklenen biçimde gelmedi.")
        kimlik = _kimlik(satir.get("productId"))
        if not kimlik or kimlik in gorulen:
            raise ValueError("N11 kampanya ürün kimliği eksik ya da yineleniyor.")
        gorulen.add(kimlik)
        kod = _metin(satir.get("sellerStockCode"))
        platform_cakismasi = _durum(satir.get("includedInAnotherCampaign"))
        dis_cakisma = _durum(cakismalar.get(kod.upper()))
        cakisma = None
        if platform_cakismasi is True or dis_cakisma is True:
            cakisma = True
        elif platform_cakismasi is False and dis_cakisma is False:
            cakisma = False
        sonuc.append(Urun(
            kimlik=kimlik, kod=kod, ad=_metin(satir.get("productName")),
            uygun=True if not katilanlar else None, cakisma=cakisma, katildi=katilanlar,
            azami_fiyat=_para(satir.get("maxPrice")), komisyon=_yuzde(satir.get("commission")),
            stok=_tam_sayi(satir.get("stock")), mevcut_fiyat=_para(satir.get("currentPrice")),
            gorunen_fiyat=_para(satir.get("displayPrice")), gorsel=_metin(satir.get("productImage")),
            indirimli_komisyon=_yuzde(satir.get("discountedCommissionRate")),
        ))
    return UrunSayfasi(
        urunler=tuple(sonuc),
        sayfa=_tam_sayi(sayfa.get("number")),
        toplam_sayfa=_tam_sayi(sayfa.get("totalPages")),
        toplam_adet=_tam_sayi(sayfa.get("totalElements")),
        son_sayfa=_durum(sayfa.get("last")),
    )


def aday_engeli(urun: Urun) -> str | None:

    if not urun.kimlik.strip() or not urun.kod.strip():
        return "Panel ürün kimliği veya stok kodu eksik."
    if urun.uygun is not True:
        return "Ürün uygunluğu doğrulanamadı."
    if urun.katildi is not False:
        return "Bu kampanyaya katılım durumu boş veya ürün zaten katılmış."
    if urun.cakisma is not False:
        return "Başka kampanya veya komisyon teklifi çakışıyor ya da durum belirsiz."
    if type(urun.stok) is not int or urun.stok <= 0:
        return "Satılabilir stok doğrulanamadı."
    if _para(urun.azami_fiyat) is None:
        return "Panel azami fiyatı doğrulanamadı."
    komisyon = _sayi(urun.komisyon)
    if komisyon is None or not 0 <= komisyon <= 100:
        return "Kampanya komisyonu doğrulanamadı."
    return None


def _plan_izi(kampanya: Kampanya, teklifler: tuple[Teklif, ...]) -> str:
    govde = json.dumps(
        {"kampanya": asdict(kampanya), "teklifler": [asdict(t) for t in teklifler]},
        default=str, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    return hashlib.sha256(govde.encode("utf-8")).hexdigest()


def planla(
    kampanya: Kampanya,
    urunler: Iterable[Urun],
    secimler: Mapping[str, Sayi],
    *,
    kar_hesapla: KarHesapla,
    asgari_kar: Sayi = 0,
    simdi_ms: int | None = None,
) -> Plan:

    simdi = time.time_ns() // 1_000_000 if simdi_ms is None else simdi_ms
    engeller: list[str] = []
    teklifler: list[Teklif] = []
    kar_siniri = _sayi(asgari_kar)
    if not kampanya.kimlik.strip() or not kampanya.ad.strip():
        engeller.append("Kampanya kimliği veya adı eksik.")
    if kampanya.katilim_acik is not True:
        engeller.append("Kampanya katılıma açık olarak doğrulanmadı.")
    if (type(kampanya.bas_ms) is not int or type(kampanya.bitis_ms) is not int
            or kampanya.bas_ms <= 0 or kampanya.bitis_ms <= kampanya.bas_ms):
        engeller.append("Kampanya tarihleri doğrulanmadı.")
    elif simdi >= kampanya.bitis_ms:
        engeller.append("Kampanya bitmiş.")
    if not kampanya.kosullar.strip():
        engeller.append("Kampanya fiyat ve indirim koşulları doğrulanmadı.")
    if kar_siniri is None or kar_siniri < 0:
        engeller.append("Asgari kâr geçersiz.")
    if not secimler:
        engeller.append("Teklif verilecek ürün seçilmedi.")

    satirlar = tuple(urunler)
    kimlik_adetleri = Counter(u.kimlik for u in satirlar)
    kod_adetleri = Counter(u.kod.strip().upper() for u in satirlar)
    adaylar = {u.kimlik: u for u in satirlar}
    for kimlik, girilen_fiyat in secimler.items():
        urun = adaylar.get(kimlik)
        if urun is None:
            engeller.append(f"{kimlik}: Ürün güncel kampanya listesinde bulunamadı.")
            continue
        if kimlik_adetleri[kimlik] != 1 or kod_adetleri[urun.kod.strip().upper()] != 1:
            engeller.append(f"{urun.kod}: Ürün kimliği veya stok kodu birden çok satırda.")
            continue
        neden = aday_engeli(urun)
        if neden:
            engeller.append(f"{urun.kod}: {neden}")
            continue
        fiyat = _para(girilen_fiyat)
        azami = _para(urun.azami_fiyat)
        if fiyat is None or fiyat > azami:
            engeller.append(f"{urun.kod}: Teklif pozitif, kuruşa uygun ve azami fiyat içinde olmalı.")
            continue
        if kar_siniri is None:
            continue
        try:
            kar = _sayi(kar_hesapla(kampanya, urun, fiyat))
        except (ArithmeticError, LookupError, OSError, ValueError):
            kar = None
        if kar is None or kar < kar_siniri:
            engeller.append(f"{urun.kod}: Teklif kârı doğrulanamadı veya asgari kârın altında.")
            continue
        teklifler.append(Teklif(
            kimlik, urun.kod, urun.ad, fiyat, azami, _sayi(urun.komisyon).normalize(),
            kar.normalize(), urun.stok, _para(urun.mevcut_fiyat), _para(urun.gorunen_fiyat),
        ))

    sirali = tuple(sorted(teklifler, key=lambda t: t.kimlik))
    iz = _plan_izi(kampanya, sirali) if sirali and not engeller else ""
    return Plan(kampanya, sirali, tuple(engeller), iz)


def _gerceklesmeyi_oku(plan: Plan, dogrula: Dogrula) -> bool:
    try:
        katilimlar = dogrula(plan)
        return all(
            _para(katilimlar.get(teklif.kimlik)) == teklif.fiyat
            for teklif in plan.teklifler
        )
    except Exception:
        return False


def onayla(
    plan: Plan,
    *,
    taze_plan: Callable[[], Plan],
    gonder: Callable[[Plan], object],
    dogrula: Dogrula,
    kayit_yolu: Path,
) -> OnaySonucu:

    if (plan.engeller or not plan.teklifler
            or _plan_izi(plan.kampanya, plan.teklifler) != plan.parmak_izi):
        return OnaySonucu("engellendi", "Geçerli ve eksiksiz bir önizleme gerekiyor.")

    kayit_yolu = Path(kayit_yolu)
    try:
        kayit_yolu.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(kayit_yolu, timeout=5)) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS n11_katilim (
                    plan TEXT PRIMARY KEY,
                    durum TEXT NOT NULL CHECK (durum IN ('bekliyor', 'dogrulandi'))
                )
            """)
            db.execute("BEGIN IMMEDIATE")
            onceki = db.execute(
                "SELECT durum FROM n11_katilim WHERE plan = ?", (plan.parmak_izi,),
            ).fetchone()
            if onceki == ("dogrulandi",):
                return OnaySonucu("dogrulandi", "Bu tekliflerin katılımı önceden doğrulandı.")
            if onceki is None:
                if db.execute("SELECT 1 FROM n11_katilim WHERE durum = 'bekliyor'").fetchone():
                    return OnaySonucu("engellendi", "Önceki bir katılımın sonucu hâlâ belirsiz.")
                try:
                    guncel = taze_plan()
                except Exception:
                    return OnaySonucu("engellendi", "Güncel panel koşulları okunamadı.")
                if guncel != plan:
                    return OnaySonucu("engellendi", "Panel koşulları değişti. Önizlemeyi yenile.")
                db.execute(
                    "INSERT INTO n11_katilim(plan, durum) VALUES (?, 'bekliyor')", (plan.parmak_izi,),
                )
            db.commit()

            if onceki is None:
                try:
                    gonder(plan)
                except KatilimOncesiHata as hata:
                    db.execute(
                        "DELETE FROM n11_katilim WHERE plan = ? AND durum = 'bekliyor'",
                        (plan.parmak_izi,),
                    )
                    db.commit()
                    return OnaySonucu("engellendi", str(hata) or "N11 kaydından önce işlem durduruldu.")
                except Exception:

                    pass
            if not _gerceklesmeyi_oku(plan, dogrula):
                return OnaySonucu("belirsiz", "Katılımın tamamı ve fiyatları panelden doğrulanamadı.")
            db.execute(
                "UPDATE n11_katilim SET durum = 'dogrulandi' WHERE plan = ?", (plan.parmak_izi,),
            )
            db.commit()
    except (OSError, sqlite3.Error):
        return OnaySonucu("belirsiz", "Katılım kaydı açılamadı veya güncellenemedi.")

    return OnaySonucu("dogrulandi", "Ürünlerin tamamı ve teklif fiyatları panelde doğrulandı.")
