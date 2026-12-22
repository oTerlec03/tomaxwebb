from bisect import bisect_left
from collections.abc import Mapping
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
import hashlib
import hmac
import json
import re


_KURUS = Decimal("0.01")
_YUZ = Decimal(100)

_N11_EK_KESINTI_PUAN = Decimal(22)
_KAPSAMLAR = ("katalog", "katilim", "cakisma")
_NEDENLER = (
    "satista_degil", "stok_yok", "katilim", "cakisma",
    "fiyat_bilinmiyor", "komisyon_bilinmiyor", "maliyet_bilinmiyor",
    "kargo_bilinmiyor", "min_kar_alti",
)


class PlanHatasi(ValueError):
    pass


def _ondalik(deger):
    if isinstance(deger, bool) or not isinstance(deger, (str, int, float, Decimal)):
        return None
    try:
        sonuc = Decimal(str(deger))
    except (ValueError, InvalidOperation):
        return None
    return sonuc if sonuc.is_finite() else None


def _kurus(deger, yuvarlama):
    try:
        return deger.quantize(_KURUS, rounding=yuvarlama)
    except InvalidOperation:
        return None


def _tutar(deger, *, alt=0, yuvarlama=None):
    sayi = _ondalik(deger)
    if sayi is None or sayi < alt:
        return None
    kurus = _kurus(sayi, yuvarlama or ROUND_FLOOR)
    return kurus if yuvarlama is not None or kurus == sayi else None


def _tam_sayi(deger, alan):
    if isinstance(deger, bool):
        raise PlanHatasi(f"{alan} tam sayı olmalı.")
    if isinstance(deger, int):
        sonuc = deger
    elif isinstance(deger, str) and re.fullmatch(r"[0-9]{1,19}", deger.strip()):
        sonuc = int(deger)
    else:
        raise PlanHatasi(f"{alan} tam sayı olmalı.")
    if sonuc < 0:
        raise PlanHatasi(f"{alan} negatif olamaz.")
    return sonuc


def _urun_id(deger):
    sonuc = _tam_sayi(deger, "N11 ürün kimliği")
    if not sonuc:
        raise PlanHatasi("N11 ürün kimliği pozitif olmalı.")
    return sonuc


def _id_kumesi(deger, alan):
    if deger is None or isinstance(deger, (str, bytes, Mapping)):
        raise PlanHatasi(f"{alan} ürün kimlikleri okunamadı.")
    try:
        return {_urun_id(urun) for urun in deger}
    except TypeError as hata:
        raise PlanHatasi(f"{alan} ürün kimlikleri okunamadı.") from hata


def _tarih(deger, alan):
    try:
        sonuc = datetime.fromisoformat(deger)
        if sonuc.utcoffset() is None:
            raise ValueError("saat dilimi eksik")
        return sonuc.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError) as hata:
        raise PlanHatasi(f"{alan} saat dilimi içeren bir tarih olmalı.") from hata


def kayit_tarihleri(baslangic, bitis):

    simdi = datetime.now(timezone.utc)
    if baslangic is None or bitis is None or baslangic >= bitis:
        durum = "bilinmiyor"
    elif simdi < baslangic:
        durum = "bekliyor"
    elif simdi < bitis:
        durum = "devam"
    else:
        durum = "bitti"
    return {
        "baslangic": baslangic.isoformat() if baslangic else None,
        "bitis": bitis.isoformat() if bitis else None,
        "baslangicMs": int(baslangic.timestamp() * 1000) if baslangic else None,
        "bitisMs": int(bitis.timestamp() * 1000) if bitis else None,
        "durum": durum,
    }


def _ayar_coz(ayar):
    if not isinstance(ayar, Mapping):
        raise PlanHatasi("İndirim ayarları eksik.")
    ust, alt, adim = (_tutar(ayar.get(alan), alt=_KURUS) for alan in ("ust", "alt", "adim"))
    if None in (ust, alt, adim) or not alt <= ust < _YUZ or adim >= _YUZ:
        raise PlanHatasi("İndirim oranları %0 ile %100 arasında, en çok iki ondalık olmalı. Alt oran üstü geçemez.")
    min_kar = _tutar(ayar.get("min_kar_tl"))
    butce = _tutar(ayar.get("toplam_butce_tl"), alt=_KURUS)
    if min_kar is None or butce is None:
        raise PlanHatasi("Asgari kâr ve pozitif toplam bütçe TL olarak girilmeli.")
    baslangic = _tarih(ayar.get("baslangic"), "Başlangıç")
    bitis = _tarih(ayar.get("bitis"), "Bitiş")
    if baslangic >= bitis:
        raise PlanHatasi("Bitiş başlangıçtan sonra olmalı.")

    kosul = ayar.get("kosul_turu")
    if kosul == "sepet_tutari":
        deger = _tutar(ayar.get("kosul_degeri"), alt=_KURUS)
    elif kosul == "urun_adedi":
        deger = _tam_sayi(ayar.get("kosul_degeri"), "Asgari ürün adedi")
    else:
        raise PlanHatasi("Sepet tutarı veya ürün adedi koşulu seçilmeli.")
    if not deger:
        raise PlanHatasi("İndirim koşulunun eşiği pozitif olmalı.")

    oranlar = [ust - sira * adim for sira in range(int((ust - alt) // adim) + 1)]
    if oranlar[-1] != alt:
        oranlar.append(alt)
    return {
        "ust": f"{ust:.2f}", "alt": f"{alt:.2f}", "adim": f"{adim:.2f}",
        "min_kar_tl": f"{min_kar:.2f}", "toplam_butce_tl": f"{butce:.2f}",
        "baslangic": baslangic.isoformat(), "bitis": bitis.isoformat(),
        "kosul_turu": kosul,
        "kosul_degeri": f"{deger:.2f}" if kosul == "sepet_tutari" else deger,
    }, oranlar, min_kar


def _katalog_dogrula(urunler):
    if not isinstance(urunler, (list, tuple)):
        raise PlanHatasi("Güncel N11 kataloğu satır listesi olarak alınamadı.")
    kimlikler, kodlar = set(), set()
    satirlar = []
    for satir in urunler:
        if not isinstance(satir, Mapping):
            raise PlanHatasi("N11 kataloğunda geçersiz ürün satırı var.")
        ham_kod = satir.get("stockCode")
        if not isinstance(ham_kod, str) or not ham_kod.strip():
            raise PlanHatasi("N11 kataloğunda stok kodu eksik.")
        kod = ham_kod.strip()
        kimlik = _urun_id(satir.get("n11ProductId"))
        if kimlik in kimlikler or kod.casefold() in kodlar:
            raise PlanHatasi(f"N11 kataloğunda yinelenen ürün kimliği veya stok kodu: {kod}.")
        kimlikler.add(kimlik)
        kodlar.add(kod.casefold())
        satirlar.append((satir, kimlik, kod))
    return satirlar


def _aday_degerlendir(satir, kimlik, kod, katilim, cakisma, maliyet_getir, kargo_getir):
    if satir.get("status") != "Active" or satir.get("saleStatus") != "On_Sale":
        return None, "satista_degil"
    stok = _tam_sayi(satir.get("quantity"), f"{kod} N11 stoku")
    if stok == 0:
        return None, "stok_yok"
    if kimlik in katilim:
        return None, "katilim"
    if kimlik in cakisma:
        return None, "cakisma"
    fiyat = _tutar(satir.get("salePrice"), alt=_KURUS)
    if fiyat is None or satir.get("currencyType", "TL") not in ("TL", "TRY"):
        return None, "fiyat_bilinmiyor"
    komisyon = _tutar(satir.get("commissionRate"))
    if komisyon is None or komisyon + _N11_EK_KESINTI_PUAN >= _YUZ:
        return None, "komisyon_bilinmiyor"
    maliyet = _tutar(maliyet_getir(kod), yuvarlama=ROUND_CEILING)
    if maliyet is None:
        return None, "maliyet_bilinmiyor"
    kargo = _tutar(kargo_getir(kod), yuvarlama=ROUND_CEILING)
    if kargo is None:
        return None, "kargo_bilinmiyor"

    kesinti = _kurus(fiyat * (komisyon + _N11_EK_KESINTI_PUAN) / _YUZ, ROUND_CEILING)
    if kesinti is None:
        return None, "komisyon_bilinmiyor"
    kalan = fiyat - kesinti - maliyet - kargo
    return {
        "stockCode": kod, "n11ProductId": kimlik, "title": str(satir.get("title") or ""),
        "quantity": stok, "fiyat": fiyat, "komisyon": komisyon,
        "maliyet": maliyet, "kargo": kargo, "indirimsiz_kar": kalan,
    }, None


def _secilen_urunler(ayar):
    if "urunIdleri" not in ayar:
        return None
    ham = ayar["urunIdleri"]
    if not isinstance(ham, list) or not ham:
        raise PlanHatasi("Önizleme için en az bir N11 ürünü seçin.")
    if any(not isinstance(k, str) or not re.fullmatch(r"[1-9][0-9]{0,18}", k) for k in ham):
        raise PlanHatasi("Seçim geçersiz bir N11 ürün kimliği içeriyor.")
    secilen = {int(k) for k in ham}
    if len(secilen) != len(ham):
        raise PlanHatasi("Aynı N11 ürünü birden fazla seçildi.")
    return secilen


def _kademeleri_suz(kademeler, secilen):
    kalan = []
    bulunan = set()
    for kademe in kademeler:
        urunler = [u for u in kademe["urunler"] if u["n11ProductId"] in secilen]
        if urunler:
            kalan.append({**kademe, "adet": len(urunler), "urunler": urunler})
            bulunan.update(u["n11ProductId"] for u in urunler)
    if bulunan != secilen:
        raise PlanHatasi("Seçilen ürünlerden bazıları güncel indirim planına uygun değil. Yeniden önizleyin.")
    return kalan


def plan_hazirla(urunler, *, katilim_urunleri, cakisan_urunleri, kapsam_dogrulandi,
                 ayar, maliyet_getir, kargo_getir):

    if not isinstance(kapsam_dogrulandi, Mapping):
        raise PlanHatasi("N11 katalog, kampanya ve mağaza indirimi kapsamlarının doğrulanması gerekli.")
    eksik = [alan for alan in _KAPSAMLAR if kapsam_dogrulandi.get(alan) is not True]
    if eksik:
        raise PlanHatasi(f"N11 kapsamı doğrulanmadı: {', '.join(eksik)}.")
    if not callable(maliyet_getir) or not callable(kargo_getir):
        raise PlanHatasi("Maliyet ve N11 kargo kaynakları gerekli.")

    ayar_cozulmus, oranlar, min_kar = _ayar_coz(ayar)
    secilen = _secilen_urunler(ayar)
    katilim = _id_kumesi(katilim_urunleri, "Kampanyaya katılan")
    cakisma = _id_kumesi(cakisan_urunleri, "Mağaza indirimiyle çakışan")
    katalog = _katalog_dogrula(urunler)
    disarida = dict.fromkeys(_NEDENLER, 0)
    adaylar = []
    for satir, kimlik, kod in katalog:
        aday, neden = _aday_degerlendir(satir, kimlik, kod, katilim, cakisma, maliyet_getir, kargo_getir)
        if neden:
            disarida[neden] += 1
        elif aday["indirimsiz_kar"] < min_kar:
            disarida["min_kar_alti"] += 1
        else:
            adaylar.append(aday)

    adaylar.sort(key=lambda u: (-u["indirimsiz_kar"] / u["fiyat"], u["stockCode"].casefold()))
    azalan_oranlar = [-oran for oran in oranlar]
    dilimler = {}
    for sira, urun in enumerate(adaylar):
        fiyat = urun["fiyat"]
        ust_sinir = (urun["indirimsiz_kar"] - min_kar) * _YUZ / fiyat
        hedef = sira * len(oranlar) // len(adaylar)
        dilim = max(hedef, bisect_left(azalan_oranlar, -ust_sinir))
        if dilim >= len(oranlar):
            disarida["min_kar_alti"] += 1
            continue

        oran = oranlar[dilim]
        indirim = _kurus(fiyat * oran / _YUZ, ROUND_CEILING)
        indirimli_fiyat = fiyat - indirim
        kar = urun["indirimsiz_kar"] - indirim
        if indirimli_fiyat <= 0 or kar < min_kar:
            disarida["min_kar_alti"] += 1
            continue
        dilimler.setdefault(dilim, []).append({
            "stockCode": urun["stockCode"], "n11ProductId": urun["n11ProductId"],
            "title": urun["title"], "quantity": urun["quantity"], "salePrice": f"{fiyat:.2f}",
            "indirimliFiyat": f"{indirimli_fiyat:.2f}", "minKarTahmini": f"{kar:.2f}",
            "komisyon": f'{urun["komisyon"]:.2f}', "maliyet": f'{urun["maliyet"]:.2f}',
            "kargo": f'{urun["kargo"]:.2f}',
        })

    kademeler = [
        {"yuzde": f"{oranlar[sira]:.2f}", "adet": len(satirlar), "urunler": satirlar}
        for sira, satirlar in sorted(dilimler.items())
    ]

    if secilen is not None:
        kademeler = _kademeleri_suz(kademeler, secilen)
    plan = {
        "ayar": ayar_cozulmus, "disarida": disarida, "kademeler": kademeler,
        "ozet": {
            "katalogAdet": len(katalog), "adayAdet": len(adaylar),
            "dahilAdet": sum(kademe["adet"] for kademe in kademeler), "dilimAdet": len(kademeler),
        },
        "hesapModeli": {
            "dogrulanmisN11Hakedisi": False, "formAlanlariDogrulandi": False,
            "not": "Tek ürün için tam kargo ve indirimsiz satış fiyatına komisyon + 22 puan uygulanmış tahmindir. "
                   "Gerçek kupon kesintileri, sepet eşiği, kullanım adedi ve bütçe sınırları panelde doğrulanmalıdır.",
        },
    }
    if secilen is not None:
        plan["urunIdleri"] = [str(k) for k in sorted(secilen)]
    veri = json.dumps(plan, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    plan["imza"] = hashlib.sha256(veri.encode("utf-8")).hexdigest()
    return plan


def plani_dogrula(imza, urunler, **kwargs):

    if not isinstance(imza, str) or not re.fullmatch(r"[a-f0-9]{64}", imza):
        raise PlanHatasi("Önizleme kimliği geçersiz.")
    plan = plan_hazirla(urunler, **kwargs)
    if not hmac.compare_digest(plan["imza"], imza):
        raise PlanHatasi("Ürünler, çakışmalar veya hesap değişti. Yeniden önizle.")
    return plan
