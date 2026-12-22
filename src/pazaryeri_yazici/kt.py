from __future__ import annotations

from .taban import Yazici, YaziciHatasi, _f


TASINAN = ("description", "internal_description", "available_started", "available_ended",
           "leadtime_to_ship", "min_order_quantity", "max_order_quantity", "min_quantity_alert",
           "package_quantity", "price_additional_info", "allow_quote_requests", "eco_contributions")


class KoctasYazici(Yazici):
    ad = "KT"
    anahtar_alani = "shop_sku"
    azami_kalem = 500
    hiz = (1, 1.2)
    yazma_hiz = (1, 61.0)
    SONUC_ARALIK = 61.0
    kismi = False
    VARSAYILAN_URL = "https://koctas.mirakl.net/api"

    def _basliklar(self) -> dict:
        return {"Authorization": self.kimlik.get("apiKey", ""), "Accept": "application/json",
                "Content-Type": "application/json"}

    def _ek_alan_eksik(self, k: dict) -> bool:
        return True

    def _gonder(self, parca: list[dict]) -> str:
        offers = []
        for k in parca:
            ham = ((k.get("_mevcut") or {}).get("ham") or {}).get("teklif")
            if not ham:
                raise YaziciHatasi(f"KT: {k['anahtar']} mevcut teklif okunamadı")
            if not ham.get("state_code"):
                raise YaziciHatasi(f"KT: {k['anahtar']} teklif durum kodu yok")


            o = {"shop_sku": k["anahtar"], "price": k["fiyat"], "quantity": k["stok"],
                 "state_code": ham["state_code"], "update_delete": "update"}
            for alan in TASINAN:
                if ham.get(alan) is not None:
                    o[alan] = ham[alan]
            if (ham.get("logistic_class") or {}).get("code"):
                o["logistic_class"] = ham["logistic_class"]["code"]
            if ham.get("offer_additional_fields"):
                o["offer_additional_fields"] = ham["offer_additional_fields"]
            ind = ham.get("discount")
            if ind and "fiyat" in k and ind.get("discount_price") is not None \
                    and k["fiyat"] != _f(ham.get("price")):
                raise YaziciHatasi(f"KT: {k['anahtar']} teklifte indirim tanımlı — fiyat değişikliği "
                                   "indirimi bozar, elle bakılmalı")
            if ind:
                o["discount"] = {a: ind[b] for a, b in (("price", "discount_price"),
                                 ("start_date", "start_date"), ("end_date", "end_date"),
                                 ("ranges", "ranges")) if ind.get(b) is not None}
            offers.append(o)
        d = self._json(self._istek("POST", "/offers", govde={"offers": offers}, yazma=True))
        if not d.get("import_id"):
            raise YaziciHatasi(f"KT OF24: import_id dönmedi: {d}")
        return str(d["import_id"])

    def sonuc_bekle(self, is_id: str, azami_sn: float = 900, aralik: float | None = None) -> dict:
        return super().sonuc_bekle(is_id, azami_sn, aralik or self.SONUC_ARALIK)

    def sonuc(self, is_id: str) -> dict:
        d = self._json(self._istek("GET", f"/offers/imports/{is_id}"))
        st = str(d.get("status") or "").upper()
        kalem: dict = {}
        if st == "COMPLETE":
            durum = "hata" if (d.get("lines_in_error") or 0) > 0 else "tamam"
        elif st == "FAILED":
            durum = "hata"
        else:
            durum = "bekliyor"
        if durum == "hata" and d.get("has_error_report"):
            r = self._istek("GET", f"/offers/imports/{is_id}/error_report")
            if r.status_code == 200:
                satirlar = [s for s in r.text.splitlines() if s.strip()]
                if len(satirlar) > 1:
                    baslik = [b.strip('"').lower() for b in satirlar[0].split(";")]
                    i_sku = next((i for i, b in enumerate(baslik) if b in ("sku", "shop-sku", "shop_sku")), 0)
                    for s in satirlar[1:]:
                        h = [x.strip('"') for x in s.split(";")]
                        if len(h) > i_sku:
                            kalem[h[i_sku]] = {"ok": False, "neden": h[-1]}
        return {"durum": durum, "kalem": kalem,
                "ham": {k: d.get(k) for k in ("status", "reason_status", "lines_read",
                                              "lines_in_success", "lines_in_error", "lines_in_pending",
                                              "offer_updated", "offer_inserted", "offer_deleted")}}

    SAYFA = 100

    @staticmethod
    def _satir(o: dict) -> dict:
        return {"fiyat": _f(o.get("price")),
                "listeFiyat": _f((o.get("applicable_pricing") or {}).get("unit_origin_price"))
                or _f(o.get("price")),
                "stok": o.get("quantity"),
                "ham": {"offer_id": o.get("offer_id"), "active": o.get("active"),
                        "state_code": o.get("state_code"), "teklif": o}}

    def oku(self, anahtarlar: list[str]) -> dict:
        out: dict = {}
        if len(anahtarlar) > self.TOPLU_ESIK:
            aranan, ofset = set(anahtarlar), 0
            while ofset < 200000:
                d = self._json(self._istek("GET", "/offers", params={"max": self.SAYFA, "offset": ofset}))
                gelen = d.get("offers") or []
                for o in gelen:
                    sku = str(o.get("shop_sku") or "")
                    if sku in aranan:
                        out[sku] = self._satir(o)
                ofset += len(gelen)
                if not gelen or ofset >= int(d.get("total_count") or 0) or len(out) == len(aranan):
                    break
            return out
        for sku in anahtarlar:
            d = self._json(self._istek("GET", "/offers", params={"sku": sku, "max": 10}))
            for o in d.get("offers") or []:
                if str(o.get("shop_sku") or "") == sku:
                    out[sku] = self._satir(o)
        return out
