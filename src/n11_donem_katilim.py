from __future__ import annotations

import re
from decimal import Decimal
from contextlib import suppress
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from .n11_donem_teklif import KatilimOncesiHata

if TYPE_CHECKING:
    from playwright.sync_api import Locator, Page
    from .n11_donem_teklif import Plan


_PANEL = "https://so.n11.com"
_CDP_ZAMAN_MS = 10_000
_SAYFA_ZAMAN_MS = 20_000
_ISLEM_ZAMAN_MS = 8_000
_STOK_KODU = re.compile(r"[A-Za-z0-9._/-]{1,120}")
_TL = re.compile(r"^₺\s*(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+),[0-9]{2}$")


def _tutar(deger: str) -> Decimal | None:
    deger = deger.strip()
    if not _TL.fullmatch(deger):
        return None
    return Decimal(deger.removeprefix("₺").strip().replace(".", "").replace(",", "."))


def _plan_urunleri(plan: Plan) -> dict[str, Decimal]:
    if (plan.engeller or not plan.parmak_izi or not plan.teklifler
            or len(plan.teklifler) > 50 or plan.kampanya.katilim_acik is not True
            or re.fullmatch(r"[0-9]{1,30}", plan.kampanya.kimlik) is None):
        raise KatilimOncesiHata("Geçerli ve onaylanmış bir N11 kampanya planı gerekli.")
    sonuc: dict[str, Decimal] = {}
    for teklif in plan.teklifler:
        kod, fiyat = teklif.kod, teklif.fiyat
        if (_STOK_KODU.fullmatch(kod) is None or kod in sonuc
                or not isinstance(fiyat, Decimal) or not fiyat.is_finite()
                or fiyat <= 0 or fiyat.as_tuple().exponent < -2):
            raise KatilimOncesiHata(f"Geçersiz veya yinelenen ürün/fiyat: {kod}.")
        sonuc[kod] = fiyat
    return sonuc


def _panel_mi(url: str) -> bool:
    adres = urlsplit(url)
    return adres.scheme == "https" and adres.netloc == "so.n11.com"


def _kutular(sayfa: Page, kod: str) -> tuple[Locator, Locator]:
    return (
        sayfa.locator(f'input[type="checkbox"][id="product-{kod}"]'),
        sayfa.locator(f'input[id="product-price-{kod}"]'),
    )


def _secili_kodlar(sayfa: Page) -> list[str]:
    secili = sayfa.locator('input[type="checkbox"][id^="product-"]:checked')
    return secili.evaluate_all('(els) => els.map(el => el.id.slice("product-".length))')


def _secimi_dogrula(sayfa: Page, urunler: dict[str, Decimal]) -> None:
    if sorted(_secili_kodlar(sayfa)) != sorted(urunler):
        raise KatilimOncesiHata("Paneldeki seçim onaylanan stok kodlarıyla aynı değil.")
    for kod, tutar in urunler.items():
        _, alan = _kutular(sayfa, kod)
        if alan.count() != 1 or _tutar(alan.input_value()) != tutar:
            raise KatilimOncesiHata(f"{kod} ürününün teklif fiyatı panelde doğrulanamadı.")


def _sayfa_boyu_sec(sayfa: Page, urunler: dict[str, Decimal]) -> None:
    kutular = [_kutular(sayfa, kod)[0] for kod in urunler]
    if all(kutu.count() == 1 and kutu.is_visible() for kutu in kutular):
        return
    boyut = sayfa.get_by_role("button", name="10 Ürün", exact=True)
    if boyut.count() != 1 or not boyut.is_visible():
        raise KatilimOncesiHata("Seçilen ürünler tek sayfada doğrulanamadı.")
    boyut.click()
    sayfa.get_by_role("button", name=re.compile(r"^(25|50) Ürün$")).first.wait_for()
    for adet in (50, 25):
        secenek = sayfa.get_by_role("button", name=f"{adet} Ürün", exact=True)
        if secenek.count() == 1 and secenek.is_visible():
            secenek.click()
            return
    raise KatilimOncesiHata("N11 ürün listesini genişletme seçeneği doğrulanamadı.")


def _onaya_hazirla(sayfa: Page, urunler: dict[str, Decimal]) -> Locator:
    sayfa.locator('input[type="checkbox"][id^="product-"]').first.wait_for(timeout=_SAYFA_ZAMAN_MS)
    _sayfa_boyu_sec(sayfa, urunler)
    if _secili_kodlar(sayfa):
        raise KatilimOncesiHata("Panel yeni açıldığında ürün seçimi boş değildi.")

    kutular: list[Locator] = []
    for kod, fiyat in urunler.items():
        kutu, fiyat_alani = _kutular(sayfa, kod)
        kutu.wait_for()
        if (kutu.count() != 1 or fiyat_alani.count() != 1
                or not kutu.is_enabled() or not fiyat_alani.is_visible()):
            raise KatilimOncesiHata(f"{kod} için tek bir uygun N11 ürün satırı bulunamadı.")
        if _tutar(fiyat_alani.input_value()) != fiyat:
            raise KatilimOncesiHata(f"{kod} için panel fiyatı onaylanan teklif fiyatıyla eşleşmiyor.")
        kutular.append(kutu)
    for kutu in kutular:
        kutu.check()

    _secimi_dogrula(sayfa, urunler)
    katil = sayfa.get_by_role("button", name="Kampanyaya Katıl", exact=True)
    if katil.count() != 1 or not katil.is_visible() or not katil.is_enabled():
        raise KatilimOncesiHata("N11 kampanya katılım düğmesi doğrulanamadı.")
    katil.click()

    metin = re.compile(
        rf"Kampanyada yer alması için\s+{len(urunler)}\s+ürün seçtiniz\."
        r"\s*Kampanyaya katılmayı onaylıyor musunuz\?"
    )
    ozet = sayfa.get_by_text(metin)
    onay = sayfa.get_by_role("button", name="Onayla", exact=True)
    ozet.wait_for()
    if ozet.count() != 1 or onay.count() != 1 or not onay.is_visible() or not onay.is_enabled():
        raise KatilimOncesiHata("N11 onay penceresi seçilen ürün adediyle doğrulanamadı.")
    _secimi_dogrula(sayfa, urunler)
    return onay


def tarayicida_katil(plan: Plan, cdp_url: str = "http://127.0.0.1:9222") -> None:

    urunler = _plan_urunleri(plan)
    adres = urlsplit(cdp_url)
    if (adres.scheme != "http" or adres.hostname not in {"localhost", "127.0.0.1", "::1"}
            or adres.username is not None or adres.path not in ("", "/")
            or adres.query or adres.fragment):
        raise KatilimOncesiHata("N11 satıcı tarayıcısının yerel bağlantısı gerekli.")
    hedef = f"{_PANEL}/campaigns/umbrella/join/{plan.kampanya.kimlik}/add-products"
    yazma_basladi = False

    try:
        from playwright.sync_api import Error as TarayiciHatasi
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            tarayici = p.chromium.connect_over_cdp(cdp_url, timeout=_CDP_ZAMAN_MS)
            oturumlar = [
                ctx for ctx in tarayici.contexts if any(_panel_mi(pg.url) for pg in ctx.pages)
            ]
            if len(oturumlar) != 1:
                raise KatilimOncesiHata("Tek bir açık N11 satıcı oturumu doğrulanamadı.")
            sayfa = oturumlar[0].new_page()
            try:
                sayfa.set_default_timeout(_ISLEM_ZAMAN_MS)
                sayfa.goto(hedef, wait_until="domcontentloaded", timeout=_SAYFA_ZAMAN_MS)
                if sayfa.url != hedef:
                    raise KatilimOncesiHata("N11 seçili kampanyanın ürün sayfasını açmadı.")
                onay = _onaya_hazirla(sayfa, urunler)
                if sayfa.url != hedef:
                    raise KatilimOncesiHata("Onaydan önce N11 kampanya adresi değişti.")
                yazma_basladi = True
                onay.click()

                sayfa.wait_for_url(lambda url: url != hedef, wait_until="commit")
            finally:
                with suppress(TarayiciHatasi):
                    sayfa.close()
    except KatilimOncesiHata:
        raise
    except Exception as hata:
        if yazma_basladi:
            raise RuntimeError("N11 son onayının sonucu panelden doğrulanmalı.") from hata
        raise KatilimOncesiHata("N11 arayüzü kayıt öncesinde doğrulanamadı.") from hata
