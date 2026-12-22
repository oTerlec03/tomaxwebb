from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit


API = "https://wolverine.hepsiburada.com/api/v1"
KUPON = f"{API}/coupon-api/merchant-coupons"
UYGUN = f"{API}/common/get-eligible-listings"
FORM = "https://merchant.hepsiburada.com/v2/coupons/create"
KAZANIM_EKI = timedelta(minutes=5)
SAYFA = 50
TUM_MUSTERILER = 2


class ReddedildiHatasi(ValueError):
    pass


def _tarih(s):
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is not None:
            return dt.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        pass
    raise ValueError("Hepsiburada kupon tarihi ve saat dilimi doğrulanamadı.")


def _dilim(kayit):
    baslar = [kayit[k] for k in ("startDate", "campaignStartDate") if kayit.get(k)]
    bitler = [kayit[k] for k in ("endDate", "campaignEndDate") if kayit.get(k)]
    if not baslar or not bitler:
        raise ValueError("Paneldeki kuponun tarihleri doğrulanamadı.")
    bas = min(_tarih(t) for t in baslar)

    bit = max(_tarih(t) for t in bitler)
    if kayit.get("endDate"):
        bit = max(bit, _tarih(kayit["endDate"]) + KAZANIM_EKI)
    if bit <= bas:
        raise ValueError("Paneldeki kuponun tarih aralığı geçersiz.")
    return bas, bit


def _kimlikler(satirlar):
    if not isinstance(satirlar, (list, tuple)) or not satirlar:
        raise ValueError("Kupon için en az bir Hepsiburada SKU seçin.")
    for s in satirlar:
        if not isinstance(s, str) or not s or s != s.strip() or len(s) > 100:
            raise ValueError("Geçersiz Hepsiburada SKU.")
    if len(set(satirlar)) != len(satirlar):
        raise ValueError("Aynı SKU iki kez seçilmiş.")
    return list(satirlar)


class _Magaza:


    def oku(self, yol, parametre=None):
        from src import hepsiburada_api as hb
        return hb._get(yol, parametre)

    def liste_oku(self, sayfa):
        from src import hepsiburada_api as hb
        return hb._post(UYGUN, {"page": sayfa, "pageSize": SAYFA})

    def magaza(self):
        from playwright.sync_api import sync_playwright
        from src import hepsiburada_api as hb

        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(hb.CDP, timeout=8000)
            ctx = next((ctx for ctx in br.contexts if any(
                urlsplit(pg.url).hostname == "merchant.hepsiburada.com"
                and "/auth" not in urlsplit(pg.url).path for pg in ctx.pages)), None)
            if ctx is None:
                raise ValueError("Hepsiburada satıcı panelinde açık oturum gerekli.")
            pg = ctx.new_page()
            try:
                path = "/merchants/id/" + hb.MERCHANT_ID
                def magaza_yaniti(resp):
                    u = urlsplit(resp.url)
                    return u.hostname == "merchantservice.hepsiburada.com" and u.path.lower() == path.lower()
                with pg.expect_response(magaza_yaniti, timeout=20000) as beklenen:
                    pg.goto(FORM, wait_until="domcontentloaded", timeout=20000)
                resp = beklenen.value
                if resp.status != 200:
                    raise ValueError("Hepsiburada mağaza bilgileri okunamadı.")
                veri = resp.json()
                if str(veri.get("id", "")).lower() != hb.MERCHANT_ID.lower():
                    raise ValueError("Kupon panelindeki mağaza kimliği eşleşmiyor.")
                return {"merchantName": veri.get("name"), "urlPostFix": veri.get("urlPostfix"),
                        "categoryId": int((veri.get("salesCategory") or {}).get("value") or 1)}
            finally:
                pg.close()

    def kaydet(self, govde):
        import httpx
        from src import hepsiburada_api as hb


        try:
            h = {"authorization": hb.hb_auth(), "accept": "application/json",
                 "content-type": "application/json", "origin": "https://merchant.hepsiburada.com",
                 "referer": "https://merchant.hepsiburada.com/", "user-agent": hb._UA}
            hb._akamai_cookie(h)
        except Exception as exc:
            raise ReddedildiHatasi("Satıcı oturumu hazır olmadığı için kupon gönderilemedi.") from exc
        r = httpx.post(KUPON, headers=h, json=govde, timeout=35, follow_redirects=False)
        if r.status_code in (400, 401, 403, 422):
            raise ReddedildiHatasi(f"Hepsiburada kupon isteğini reddetti (HTTP {r.status_code}).")
        r.raise_for_status()
        return r.json() if r.content else {}


class Panel:
    def __init__(self, root, *, magaza=None):
        self.duraklat = Path(root) / "data" / "hb_pause.flag"
        self.magaza = magaza or _Magaza()

    def _acik(self):
        if self.duraklat.exists():
            raise ValueError("Hepsiburada işlemleri Kokpit'te duraklatılmış.")

    def _oku(self, url, params=None):
        self._acik()
        veri = self.magaza.oku(url, params)
        if not isinstance(veri, dict):
            raise ValueError("Hepsiburada paneli geçerli bir yanıt vermedi.")
        return veri

    def limitler(self):
        cevap = self._oku(f"{API}/coupon-api/limits", {"withZero": "false"})
        liste = cevap.get("limits")
        if not isinstance(liste, list) or not liste or len(liste) != cevap.get("rowCount"):
            raise ValueError("Hepsiburada kupon tutarları doğrulanamadı.")
        sonuc, gorulen = [], set()
        for satir in liste:
            alt, tutarlar = satir.get("lowerLimit"), satir.get("couponAmounts")
            if (type(alt) is not int or alt <= 0 or alt in gorulen or not isinstance(tutarlar, list)
                    or not tutarlar or any(type(n) is not int or n <= 0 for n in tutarlar)):
                raise ValueError("Hepsiburada alışveriş alt limitleri okunamadı.")
            gorulen.add(alt)
            sonuc.append({"altLimit": alt, "tutarlar": sorted(set(tutarlar))})
        return sorted(sonuc, key=lambda r: r["altLimit"])

    def _sayfalar(self, getir, alan, kimlik, toplam_alan):
        sayi, adet, gorulen = None, 0, set()
        while sayi is None or adet < sayi:
            self._acik()
            cevap = getir(adet)
            n = cevap.get(toplam_alan)
            satirlar = cevap.get(alan)
            if satirlar is None and n == 0 and alan == "requestLogs":
                satirlar = []
            if (type(n) is not int or n < 0 or (sayi is not None and sayi != n)
                    or not isinstance(satirlar, list) or adet + len(satirlar) > n
                    or (adet < n and not satirlar)):
                raise ValueError("Hepsiburada listesinin tamamı doğrulanamadı.")
            if toplam_alan == "totalCount" and len(satirlar) < SAYFA and adet + len(satirlar) < n:
                raise ValueError("Hepsiburada ürün sayfası eksik geldi.")
            sayi = n
            for satir in satirlar:
                k = satir.get(kimlik)
                if not k or k in gorulen:
                    raise ValueError("Hepsiburada listesi tarama sırasında değişti. Tekrar deneyin.")
                gorulen.add(k)
                yield satir
            adet += len(satirlar)

    def uygun_skus(self, *, stoklu=True):
        satirlar = self._sayfalar(lambda of: self.magaza.liste_oku(of // SAYFA + 1),
                                  "data", "sku", "totalCount")
        return {r["sku"] for r in satirlar if not stoklu or type(r.get("stock")) is int and r["stock"] > 0}

    def _kuponlar(self, bekleyen=False):
        url = KUPON + ("/merchants/pending" if bekleyen else "/merchants")
        return self._sayfalar(lambda of: self._oku(url, {"limit": SAYFA, "offset": of}),
                              "requestLogs" if bekleyen else "merchantCoupons",
                              "id" if bekleyen else "couponId", "rowCount")

    def _detay(self, cid):
        d = self._oku(KUPON + "/coupon/" + quote(str(cid), safe=""))
        kupon = (d.get("response") or {}).get("coupon") or {}
        if not isinstance(d.get("payload"), dict) or str(kupon.get("couponId")) != str(cid):
            raise ValueError("Kupon ayrıntısı listedeki kuponla eşleşmiyor.")
        return d

    def kupon_kapsami(self, baslangic, bitis):
        bas, bit = _tarih(baslangic), _tarih(bitis) + KAZANIM_EKI
        haric = set()
        for bekleyen in (False, True):
            for kayit in self._kuponlar(bekleyen):
                ilk = kayit.get("payload") if bekleyen else kayit
                if not isinstance(ilk, dict):
                    raise ValueError("Bekleyen Hepsiburada kuponunun koşulları okunamadı.")
                ilk_bas, ilk_bit = _dilim(ilk)
                if ilk_bas >= bit or ilk_bit <= bas:
                    continue
                d = kayit if bekleyen else self._detay(kayit["couponId"])
                kosul = d["payload"]
                kupon = (d.get("response") or {}).get("coupon") or {}
                kapsam = kosul.get("targetType")
                if kapsam == "ALL_PRODUCTS":
                    return self.uygun_skus(stoklu=False)
                kayitli = kupon.get("includedSkuList")
                girilen = kosul.get("includedSkuList")
                filtre = (kosul.get("skuFilter") or {}).get("skus")
                skular = set()
                for liste in (kayitli, girilen, filtre):
                    if liste:
                        skular.update(_kimlikler(liste))
                if skular and kapsam in ("SKU", None):
                    haric.update(skular)
                    continue
                ad = str(kayit.get("couponName") or "paneldeki mevcut kupon")[:110]
                son = ilk_bit.astimezone(timezone(timedelta(hours=3))).strftime("%d.%m.%Y %H:%M")
                raise ValueError(f"“{ad}” ile tarihler çakışıyor. Hepsiburada bu kuponun ürün listesini "
                                 f"doğrulamıyor. Paneldeki bitiş: {son}.")
        return haric

    def durum_sorgula(self, cid, beklenen):
        eslesen = []
        bas, bit = _tarih(beklenen["baslangic"]), _tarih(beklenen["bitis"])
        beklenen_sku = set(beklenen["skular"])
        for r in self._kuponlar():
            rid = str(r["couponId"])
            if cid is not None and rid != str(cid):
                continue
            try:
                if _dilim(r) != (bas, bit + KAZANIM_EKI):
                    continue
            except ValueError:
                continue
            p = self._detay(rid)["payload"]
            f = p.get("skuFilter") or {}
            sku = f.get("skus") or p.get("includedSkuList") or []
            try:
                tarihler_eslesiyor = all(_tarih(p.get(k)) == saat for k, saat in (
                    ("startDate", bas), ("campaignStartDate", bas), ("endDate", bit),
                    ("campaignEndDate", bit + KAZANIM_EKI)))
            except ValueError:
                tarihler_eslesiyor = False
            if (
                p.get("couponType") == TUM_MUSTERILER and p.get("targetType") == "SKU"
                and isinstance(sku, list) and all(isinstance(s, str) for s in sku)
                and set(sku) == beklenen_sku and not p.get("excludedSkuList")
                and p.get("conditionAmount") == beklenen["altLimit"]
                and p.get("discountAmount") == beklenen["tutar"]
                and p.get("campaignLimit") == beklenen["butce"] // beklenen["tutar"]
                and tarihler_eslesiyor
            ):
                eslesen.append(rid)
        if len(eslesen) == 1:
            return {"id": eslesen[0], "durum": "onaylandi"}
        return {"id": str(cid) if cid is not None else None, "durum": "bekliyor"}

    def olustur(self, *, skular, butce, alt_limit, tutar, baslangic, bitis):
        try:
            self._acik()
            skular = _kimlikler(skular)
            if (any(type(n) is not int for n in (butce, alt_limit, tutar))
                    or not 1000 <= butce <= 1_000_000 or not 0 < tutar <= butce):
                raise ValueError("Geçersiz bütçe veya kupon tutarı.")
            if not any(r["altLimit"] == alt_limit and tutar in r["tutarlar"] for r in self.limitler()):
                raise ValueError("Hepsiburada bu alt limit için kupon tutarını kabul etmiyor.")
            bas, bit = _tarih(baslangic), _tarih(bitis)
            if not timedelta(hours=1) <= bit - bas <= timedelta(days=30):
                raise ValueError("Kuponun tarih aralığı geçersiz.")
            self._acik()
            magaza = self.magaza.magaza()
            if (not magaza.get("merchantName") or not magaza.get("urlPostFix")
                    or type(magaza.get("categoryId")) is not int or magaza["categoryId"] <= 0):
                raise ValueError("Hepsiburada mağaza bilgileri tamamlanamadı.")
            adet = butce // tutar
            def iso(dt):
                return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")
            govde = {**{k: magaza[k] for k in ("merchantName", "urlPostFix", "categoryId")},
                     "couponType": TUM_MUSTERILER, "targetType": "SKU", "skuFilter": {"skus": skular},
                     "startDate": iso(bas), "campaignStartDate": iso(bas),
                     "endDate": iso(bit), "campaignEndDate": iso(bit + KAZANIM_EKI),
                     "conditionAmount": alt_limit, "discountAmount": tutar, "campaignLimit": adet,
                     "couponLimit": min(100_000 * adet, 100_000_000)}
            self._acik()
        except Exception as exc:
            mesaj = str(exc) if isinstance(exc, ValueError) else "Mağaza bilgileri doğrulanamadı."
            raise ReddedildiHatasi(mesaj) from exc
        cevap = self.magaza.kaydet(govde)
        cid = cevap.get("couponId") if isinstance(cevap, dict) else None
        try:
            return self.durum_sorgula(cid, {"skular": skular, "butce": butce, "altLimit": alt_limit,
                                           "tutar": tutar, "baslangic": baslangic, "bitis": bitis})
        except Exception:
            return {"id": str(cid) if cid else None, "durum": "bekliyor"}
