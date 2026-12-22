from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation


def _acik_mi(duraklatildi):
    if duraklatildi():
        raise ValueError("Kokpit'te Hepsiburada bağlantısı duraklatılmış.")


def katalog(urun_listesi, duraklatildi):

    satirlar = []
    gorulen = set()
    toplam = None
    while toplam is None or len(satirlar) < toplam:
        _acik_mi(duraklatildi)
        offset = len(satirlar)
        sayfa = urun_listesi("tum", offset, 200)
        yeni_toplam = sayfa.get("count")
        kayitlar = sayfa.get("listings")
        if (type(yeni_toplam) is not int or yeni_toplam < 0
                or (toplam is not None and toplam != yeni_toplam)
                or sayfa.get("offset") != offset or not isinstance(kayitlar, list)
                or (not kayitlar and offset != yeni_toplam)
                or offset + len(kayitlar) > yeni_toplam):
            raise ValueError("Hepsiburada ürün listesinin bütünlüğü doğrulanamadı. Tekrar deneyin.")
        toplam = yeni_toplam
        for kayit in kayitlar:
            kimlik = kayit.get("listingId")
            if not kimlik or kimlik in gorulen or not kayit.get("sku"):
                raise ValueError("Hepsiburada ürün listesi tarama sırasında değişti. Tekrar deneyin.")
            gorulen.add(kimlik)
            satirlar.append(kayit)
    return _varyantlari_birlestir(satirlar)


def _varyantlari_birlestir(satirlar):
    gruplar = defaultdict(list)
    sayac = Counter()
    urunler = []
    for satir in satirlar:
        sku = satir["sku"]
        sayac[sku] += 1
        fiyat = satir.get("price") or {}

        tutar = fiyat.get("amount") if fiyat.get("currency") in ("TRY", "TL") else None
        urun = {
            "sku": sku, "kod": satir.get("merchantSku"), "listingId": satir["listingId"],
            "ad": (satir.get("product") or {}).get("name") or sku,
            "stok": satir.get("availableStock"), "fiyat": tutar,
            "komisyon": (satir.get("commission") or {}).get("rate"),
            "aktif": satir.get("isActive") is True and satir.get("isSalable") is True,
        }
        urunler.append(urun)
        if satir.get("variantGroupId"):
            gruplar[satir["variantGroupId"]].append(urun)

    sonuc = []
    for satir, urun in zip(satirlar, urunler, strict=True):
        if not urun["aktif"]:
            continue
        gruptakiler = gruplar.get(satir.get("variantGroupId"), [])
        varyant = satir.get("hasVariant")
        if varyant is False and len(gruptakiler) <= 1:
            kapsam = [urun]
        elif isinstance(varyant, bool) and gruptakiler:
            kapsam = gruptakiler
        else:
            kapsam = []
        if any(sayac[v["sku"]] != 1 for v in kapsam):
            kapsam = []
        if sayac[urun["sku"]] == 1:
            sonuc.append({**urun, "varyantlar": kapsam})
    return sonuc


def kupon_oncesi_kar(varyant, maliyet_getir, kargo_getir):
    kod = varyant.get("kod")
    if not kod:
        return None
    maliyet = maliyet_getir(kod)
    if maliyet is None:
        return None
    kargo, _ = kargo_getir(kod)
    try:
        fiyat, komisyon, maliyet, kargo = (
            Decimal(str(x)) for x in (varyant.get("fiyat"), varyant.get("komisyon"), maliyet, kargo)
        )
        if (not all(x.is_finite() for x in (fiyat, komisyon, maliyet, kargo))
                or fiyat <= 0 or not 0 <= komisyon <= 100 or maliyet <= 0 or kargo < 0):
            return None

        return fiyat * (1 - (komisyon + 22) / 100) - maliyet - kargo
    except (ValueError, TypeError, InvalidOperation):
        return None


def kampanyadaki_skular(varyantlar, baslangic, bitis, *, sepet_getir, teklif_getir, duraklatildi):
    kayitlar = {v["sku"]: v.get("listingId") for v in varyantlar}
    if any(not lid for lid in kayitlar.values()):
        raise ValueError("Hepsiburada listeleme kimliği eksik. Kampanya çakışması kontrol edilemedi.")
    skular = list(kayitlar)
    sonuc = set()
    for i in range(0, len(skular), 50):
        _acik_mi(duraklatildi)
        parca = skular[i:i + 50]
        sepet = sepet_getir(parca, baslangic, bitis)
        bilgi = sepet.get("result") if sepet.get("success") is True else None
        if not isinstance(bilgi, dict):
            raise ValueError("Hepsiburada sepet kampanyaları doğrulanamadı.")
        for alan in ("listingCampaignIds", "listingCampaignIdsWithCommissionInfo", "listingBigCampaignIds"):
            eslesme = bilgi.get(alan)
            if not isinstance(eslesme, dict):
                raise ValueError("Hepsiburada dönem kampanyası kapsamı eksik.")
            sonuc.update(sku for sku in parca if eslesme.get(sku))
        _acik_mi(duraklatildi)
        kimlikler = {kayitlar[sku]: sku for sku in parca if sku not in sonuc}
        if not kimlikler:
            continue
        teklif = teklif_getir(list(kimlikler), baslangic, bitis)
        veri = teklif.get("result", teklif)
        eslesme = veri.get("listingIdsAndOffers") if isinstance(veri, dict) else None
        if teklif.get("success") is False or not isinstance(eslesme, dict):
            raise ValueError("Hepsiburada komisyon ve avantajlı teklifleri doğrulanamadı.")
        for lid, teklifler in eslesme.items():
            if not isinstance(teklifler, list):
                raise ValueError("Hepsiburada teklif kapsamı eksik.")
            if teklifler and lid in kimlikler:
                sonuc.add(kimlikler[lid])
    return sonuc
