from __future__ import annotations

import base64

from .taban import Yazici, _f


class HepsiburadaYazici(Yazici):
    ad = "HB"
    anahtar_alani = "merchantSku"
    azami_kalem = 4000
    hiz = (2, 1.0)
    kismi = True
    VARSAYILAN_URL = "https://listing-external.hepsiburada.com"
    OKUMA_PARCA = 50

    def _basliklar(self) -> dict:
        k = self.kimlik
        tok = base64.b64encode(f"{k.get('merchant_id', '')}:{k.get('secret_key', '')}".encode()).decode()
        return {"Authorization": f"Basic {tok}", "User-Agent": k.get("user_agent") or "",
                "Accept": "application/json", "Content-Type": "application/json"}

    @property
    def _mid(self) -> str:
        return str(self.kimlik.get("merchant_id") or "")

    def _yukle(self, tip: str, alan: str, kaynak: str, parca: list[dict]) -> str:
        govde = []
        for k in parca:
            if kaynak not in k:
                continue
            it = {"merchantSku": k["anahtar"]}
            if k.get("hbSku"):
                it["hepsiburadaSku"] = k["hbSku"]
            it[alan] = k[kaynak]
            govde.append(it)
        if not govde:
            return ""
        d = self._json(self._istek("POST", f"/listings/merchantid/{self._mid}/{tip}",
                                   govde=govde, yazma=True))
        return f"{tip}:{d.get('id') or ''}"

    def _gonder(self, parca: list[dict]) -> str:
        return "|".join(x for x in (self._yukle("price-uploads", "price", "fiyat", parca),
                                    self._yukle("stock-uploads", "availableStock", "stok", parca)) if x)

    def sonuc(self, is_id: str) -> dict:
        kalem: dict = {}
        durumlar, uyari = [], []
        for bolum in is_id.split("|"):
            tip, _, kimlik = bolum.partition(":")
            d = self._json(self._istek("GET", f"/listings/merchantid/{self._mid}/{tip}/id/{kimlik}"))
            st = str(d.get("status") or "").lower()
            for h in d.get("errors") or []:
                sku = str(h.get("merchantSku") or h.get("hepsiburadaSku") or "")
                neden = "; ".join(str(x) for x in (h.get("errors") or []))
                onceki = kalem.get(sku)
                kalem[sku] = {"ok": False, "neden": "; ".join(
                    x for x in ((onceki or {}).get("neden"), neden) if x)}
            for v in d.get("priceValidations") or []:
                uyari.append({"sku": v.get("merchantSku"), "tip": v.get("type"),
                              "min": v.get("minPrice"), "max": v.get("maxPrice")})
            durumlar.append("tamam" if st == "done" else ("hata" if st == "failed" else "bekliyor"))
        durum = "bekliyor" if "bekliyor" in durumlar else (
            "hata" if "hata" in durumlar or kalem else "tamam")
        return {"durum": durum, "kalem": kalem, "ham": {"durumlar": durumlar, "fiyatKilidi": uyari}}

    def oku(self, anahtarlar: list[str]) -> dict:
        out: dict = {}
        for i in range(0, len(anahtarlar), self.OKUMA_PARCA):
            grup = anahtarlar[i:i + self.OKUMA_PARCA]
            d = self._json(self._istek("GET", f"/listings/merchantid/{self._mid}",
                                       params={"merchantSkuList": ",".join(grup),
                                               "offset": 0, "limit": len(grup)}))
            for l in d.get("listings") or []:
                sku = str(l.get("merchantSku") or "")
                if sku in grup:
                    out[sku] = {"fiyat": _f(l.get("price")), "listeFiyat": _f(l.get("price")),
                                "stok": l.get("availableStock"),
                                "ham": {"hepsiburadaSku": l.get("hepsiburadaSku"),
                                        "isSalable": l.get("isSalable"), "isLocked": l.get("isLocked"),
                                        "isFrozen": l.get("isFrozen")}}
        return out
