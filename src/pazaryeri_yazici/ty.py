from __future__ import annotations

import base64

from .taban import Yazici, _f


class TrendyolYazici(Yazici):
    ad = "TY"
    anahtar_alani = "barkod"
    azami_kalem = 1000
    hiz = (40, 10.0)
    tekrar_kilidi_sn = 900
    kismi = True
    VARSAYILAN_URL = "https://apigw.trendyol.com/integration"
    OKUMA_PARCA = 50

    def _basliklar(self) -> dict:
        k = self.kimlik
        tok = base64.b64encode(f"{k.get('api_key', '')}:{k.get('api_secret', '')}".encode()).decode()
        return {"Authorization": f"Basic {tok}",
                "User-Agent": k.get("user_agent") or f"{k.get('satici_id', '')} - TomaxWebb",
                "Content-Type": "application/json"}

    @property
    def _sid(self) -> str:
        return str(self.kimlik.get("satici_id") or "")

    def _gonder(self, parca: list[dict]) -> str:
        items = []
        for k in parca:
            it = {"barcode": k["anahtar"]}
            if "stok" in k:
                it["quantity"] = k["stok"]
            if "fiyat" in k:
                it["salePrice"] = k["fiyat"]
                it["listPrice"] = k.get("listeFiyat", k["fiyat"])
            items.append(it)
        d = self._json(self._istek(
            "POST", f"/inventory/sellers/{self._sid}/products/price-and-inventory",
            govde={"items": items}, yazma=True))
        return str(d.get("batchRequestId") or "")

    def sonuc(self, is_id: str) -> dict:
        d = self._json(self._istek(
            "GET", f"/product/sellers/{self._sid}/products/batch-requests/{is_id}"))
        kalem, bekleyen = {}, 0
        for it in d.get("items") or []:
            bk = str((it.get("requestItem") or {}).get("barcode") or "")
            st = str(it.get("status") or "").upper()
            if st in ("SUCCESS", "FAILED"):
                kalem[bk] = {"ok": st == "SUCCESS",
                             "neden": "; ".join(str(x) for x in it.get("failureReasons") or [])}
            else:
                bekleyen += 1
        if not (d.get("items") or []) or bekleyen:
            durum = "bekliyor"
        else:
            durum = "tamam" if all(v["ok"] for v in kalem.values()) else "hata"
        return {"durum": durum, "kalem": kalem, "ham": {
            "itemCount": d.get("itemCount"), "failedItemCount": d.get("failedItemCount")}}

    def oku(self, anahtarlar: list[str]) -> dict:
        out: dict = {}
        for i in range(0, len(anahtarlar), self.OKUMA_PARCA):
            grup = anahtarlar[i:i + self.OKUMA_PARCA]
            d = self._json(self._istek(
                "GET", f"/product/sellers/{self._sid}/products/approved",
                params={"barcodes": ",".join(grup), "page": 0, "size": 100}))
            for u in d.get("content") or []:
                for v in u.get("variants") or [u]:
                    bk = str(v.get("barcode") or "")
                    if bk not in grup:
                        continue
                    fy, st = v.get("price") or {}, v.get("stock") or {}
                    out[bk] = {"fiyat": _f(fy.get("salePrice", v.get("salePrice"))),
                               "listeFiyat": _f(fy.get("listPrice", v.get("listPrice"))),
                               "stok": st.get("quantity", v.get("quantity")),
                               "ham": {"contentId": u.get("contentId"), "onSale": v.get("onSale"),
                                       "locked": v.get("locked"), "archived": v.get("archived")}}
        return out
