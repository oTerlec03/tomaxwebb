from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from datetime import date, timedelta
from typing import TYPE_CHECKING
from urllib.parse import urlencode

if TYPE_CHECKING:
    from src.n11_api import N11PanelDirect


_SEPET = "/sellerofficeapi/rest/umbrella-campaigns"
_KOMISYON = "/sellerofficeapi/rest/product-deals"
_PANEL_BOYUT = 10
_KOMISYON_BOYUT = 50
_KATALOG_BOYUT = 100
_AZAMI_SAYFA = 500


class PanelHatasi(RuntimeError):
    pass


def _nesne(deger: object, aciklama: str) -> dict:
    if not isinstance(deger, dict):
        raise PanelHatasi(f"{aciklama}: beklenen veri nesnesi gelmedi.")
    return deger


def _tamsayi(deger: object, aciklama: str) -> int:
    if type(deger) is not int or deger < 0:
        raise PanelHatasi(f"{aciklama}: negatif olmayan sayı bekleniyordu.")
    return deger


def _kimlik(deger: object, aciklama: str) -> str:
    kimlik = str(deger) if type(deger) in (int, str) else ""
    if not kimlik.isascii() or not kimlik.isdecimal() or kimlik.startswith("0"):
        raise PanelHatasi(f"{aciklama}: geçerli sayısal kimlik yok.")
    return kimlik


def _stok_kodu(deger: object, aciklama: str) -> str:
    kod = deger.strip().upper() if isinstance(deger, str) else ""
    if not kod:
        raise PanelHatasi(f"{aciklama}: satıcı stok kodu eksik.")
    return kod


def _satirlar(
    deger: object, *,
    boyut: int, sayfa: int, toplam: int, aciklama: str,
) -> list[dict]:
    if not isinstance(deger, list) or any(not isinstance(s, dict) for s in deger):
        raise PanelHatasi(f"{aciklama}: sayfa satırları okunamadı.")
    beklenen = max(0, min(boyut, toplam - sayfa * boyut))
    if len(deger) != beklenen:
        raise PanelHatasi(f"{aciklama}: sayfadaki satır sayısı bildirilen toplamla tutarsız.")
    return deger


def _sayfalari_oku(
    iste: Callable[[int], dict],
    alan: str | None,
    boyut: int,
    kimlik_al: Callable[[dict], str],
    aciklama: str,
) -> list[dict]:

    zarflar = []
    gorulen: set[str] = set()
    toplam = None
    for numara in range(_AZAMI_SAYFA):
        zarf = _nesne(iste(numara), aciklama)
        sayfa = _nesne(zarf.get(alan), aciklama) if alan else zarf
        adet = _tamsayi(sayfa.get("totalElements"), f"{aciklama} toplamı")
        if (toplam is not None and toplam != adet
                or "number" in sayfa and _tamsayi(sayfa["number"], aciklama) != numara
                or "size" in sayfa and _tamsayi(sayfa["size"], aciklama) != boyut):
            raise PanelHatasi(f"{aciklama}: sayfalama kapsamı okuma sırasında değişti.")
        toplam = adet
        hedef_sayfa = max(1, (toplam + boyut - 1) // boyut)
        if hedef_sayfa > _AZAMI_SAYFA:
            raise PanelHatasi(f"{aciklama}: sayfa sınırı aşıldı.")
        if "totalPages" in sayfa:
            sayfa_adedi = _tamsayi(sayfa["totalPages"], aciklama)
            if sayfa_adedi != hedef_sayfa and (toplam or sayfa_adedi != 0):
                raise PanelHatasi(f"{aciklama}: sayfa adedi bildirilen toplamla tutarsız.")
        for s in _satirlar(
            sayfa.get("content"), boyut=boyut, sayfa=numara, toplam=toplam, aciklama=aciklama,
        ):
            kimlik = kimlik_al(s)
            if kimlik in gorulen:
                raise PanelHatasi(f"{aciklama}: aynı kayıt birden çok kez geldi.")
            gorulen.add(kimlik)
        son = numara + 1 == hedef_sayfa
        if "last" in sayfa and sayfa["last"] is not son:
            raise PanelHatasi(f"{aciklama}: son sayfa işareti tutarsız.")
        zarflar.append(zarf)
        if son:
            return zarflar
    raise PanelHatasi(f"{aciklama}: okuma tamamlanmadı.")


class Panel:
    def __init__(self, istemci: N11PanelDirect | None = None):
        if istemci is None:
            from src.n11_api import N11PanelDirect
            istemci = N11PanelDirect.from_cdp()
        self._istemci = istemci

    def _get(self, yol: str, parametreler: Mapping | None = None) -> dict:
        sorgu = "?" + urlencode(parametreler) if parametreler else ""
        return _nesne(self._istemci._get(yol + sorgu), "N11 paneli")

    def kampanya_sayfalari(self, katilinan: bool = False) -> Iterator[dict]:

        if type(katilinan) is not bool:
            raise PanelHatasi("N11 kampanya sorgusunda katılım durumu geçersiz.")

        def oku(sayfa: int) -> dict:
            parametreler = {"page": sayfa, "size": _PANEL_BOYUT}
            if katilinan:
                parametreler.update(sortType="CREATE_DATE_DESC", joinedOnly="true")
            veri = self._get(_SEPET, parametreler)
            filtre = _nesne(veri.get("filter"), "N11 kampanya filtresi")
            yanit_katilinan = filtre.get("joinedOnly")
            if yanit_katilinan is not katilinan and (katilinan or yanit_katilinan is not None):
                raise PanelHatasi("N11 kampanya yanıtı istenen katılım filtresiyle eşleşmiyor.")
            return veri

        yield from _sayfalari_oku(
            oku, "campaigns", _PANEL_BOYUT,
            lambda s: _kimlik(s.get("campaignId"), "N11 kampanya"), "N11 kampanyaları",
        )

    def kampanya_detay(self, kimlik: str | int) -> dict:
        kod = _kimlik(kimlik, "N11 kampanya")
        veri = self._get(f"{_SEPET}/{kod}")
        ad = veri.get("campaignName")
        if not isinstance(ad, str) or not ad.strip():
            raise PanelHatasi("N11 kampanya detayında kampanya adı eksik.")
        if "campaignId" in veri and _kimlik(veri["campaignId"], "N11 kampanya") != kod:
            raise PanelHatasi("N11 kampanya detayı seçilen kampanyayla eşleşmiyor.")
        return veri

    def urun_sayfalari(self, kimlik: str | int, katilanlar: bool = False) -> Iterator[dict]:

        kod = _kimlik(kimlik, "N11 kampanya")
        if type(katilanlar) is not bool:
            raise PanelHatasi("N11 kampanya ürün sorgusunda katılım durumu geçersiz.")

        def oku(sayfa: int) -> dict:
            veri = self._get(f"{_SEPET}/{kod}/products", {
                "includedInCampaign": "true" if katilanlar else "false",
                "page": sayfa, "size": _PANEL_BOYUT,
            })
            filtre = _nesne(veri.get("searchCriteria"), "N11 kampanya ürün filtresi")
            if (_kimlik(filtre.get("campaignId"), "N11 kampanya") != kod
                    or filtre.get("includedInCampaign") is not katilanlar):
                raise PanelHatasi("N11 ürün yanıtı seçilen kampanya ve katılım durumuyla eşleşmiyor.")
            return veri

        yield from _sayfalari_oku(
            oku, "productItems", _PANEL_BOYUT,
            lambda s: _kimlik(s.get("productId"), "N11 kampanya ürünü"), "N11 kampanya ürünleri",
        )

    def komisyon_uyelikleri(self) -> set[str]:

        bugun = date.today()
        bas = (bugun - timedelta(days=30)).strftime("%Y-%m-%d 00:00:00")
        bit = (bugun + timedelta(days=200)).strftime("%Y-%m-%d 23:59:59")
        gorulen: set[str] = set()
        bloklu: set[str] = set()
        toplam = None
        for sayfa in range(_AZAMI_SAYFA):
            veri = self._get(_KOMISYON, {
                "startDate": bas, "finishDate": bit, "searchCategoryIds": "",
                "page": sayfa, "pageSize": _KOMISYON_BOYUT,
            })
            sayfalama = _nesne(veri.get("pagingModel"), "N11 komisyon teklifleri sayfalaması")
            adet = _tamsayi(sayfalama.get("totalCount"), "N11 komisyon teklifi toplamı")
            sayfa_adedi = (adet + _KOMISYON_BOYUT - 1) // _KOMISYON_BOYUT
            bildirilen = _tamsayi(sayfalama.get("pageCount"), "N11 komisyon sayfa adedi")
            if (sayfalama.get("beyondBounds") is not False
                    or sayfalama.get("itemsPerPage") != _KOMISYON_BOYUT
                    or sayfalama.get("currentPage") != sayfa + 1
                    or bildirilen not in ({0, 1} if not adet else {sayfa_adedi})
                    or sayfalama.get("lastPage") is not (sayfa + 1 >= sayfa_adedi)):
                raise PanelHatasi("N11 komisyon teklifi sayfalaması istekle eşleşmiyor.")
            if toplam is not None and toplam != adet:
                raise PanelHatasi("N11 komisyon teklifi toplamı okuma sırasında değişti.")
            if adet > _AZAMI_SAYFA * _KOMISYON_BOYUT:
                raise PanelHatasi("N11 komisyon teklifi sayfa sınırı aşıldı.")
            toplam = adet
            for satir in _satirlar(
                veri.get("sellerProductDealPairDtos"), boyut=_KOMISYON_BOYUT,
                sayfa=sayfa, toplam=toplam, aciklama="N11 komisyon teklifleri",
            ):
                teklif = _nesne(satir.get("dealDto"), "N11 komisyon teklifi")
                kimlik = _kimlik(teklif.get("dealId"), "N11 komisyon teklifi")
                if kimlik in gorulen:
                    raise PanelHatasi("N11 komisyon teklifinde aynı kayıt birden çok kez geldi.")
                gorulen.add(kimlik)
                kod = _stok_kodu(teklif.get("sellerStockCode"), "N11 komisyon teklifi")
                secenekler = [teklif[alan] for alan in (
                    "advantageousOffer", "superOffer", "shockingOffer",
                ) if teklif.get(alan) is not None]


                if not secenekler or any(not isinstance(o, dict)
                        or o.get("offerStatus") != "WAITING_FOR_ACCEPTANCE" for o in secenekler):
                    bloklu.add(kod)
            if len(gorulen) == toplam:
                return bloklu
        raise PanelHatasi("N11 komisyon teklifi okuması tamamlanmadı.")


def urun_katalogu(istemci) -> dict[str, dict]:

    zarflar = _sayfalari_oku(
        lambda sayfa: istemci.get_products(page=sayfa, size=_KATALOG_BOYUT),
        None, _KATALOG_BOYUT,
        lambda s: _stok_kodu(s.get("stockCode"), "N11 resmî katalog ürünü"),
        "N11 resmî kataloğu",
    )
    return {
        _stok_kodu(s.get("stockCode"), "N11 resmî katalog ürünü"): s
        for zarf in zarflar for s in zarf["content"]
    }
