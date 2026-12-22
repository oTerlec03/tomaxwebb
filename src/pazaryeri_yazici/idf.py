from __future__ import annotations

import base64

from .taban import Yazici, _f


class IdefixYazici(Yazici):
    ad = "IDF"
    anahtar_alani = "barkod"
    azami_kalem = 200
    hiz = (2, 1.0)
    kismi = False
    VARSAYILAN_URL = "https://merchantapi.idefix.com"

    def _basliklar(self) -> dict:
        k = self.kimlik
        tok = base64.b64encode(f"{k.get('api_key', '')}:{k.get('api_secret', '')}".encode()).decode()
        return {"X-API-KEY": tok, "Accept": "application/json", "Content-Type": "application/json"}

    @property
    def _vid(self) -> str:
        return str(self.kimlik.get("vendor_id") or "")

    def _gonder(self, parca: list[dict]) -> str:
        items = []
        for k in parca:
            liste = k.get("listeFiyat") or 0
            items.append({"barcode": k["anahtar"], "price": k["fiyat"],
                          "comparePrice": liste if liste > k["fiyat"] else 0,
                          "inventoryQuantity": k["stok"]})
        d = self._json(self._istek("POST", f"/pim/catalog/{self._vid}/inventory-upload",
                                   govde={"items": items}, yazma=True))
        return str(d.get("batchRequestId") or "")

    def sonuc(self, is_id: str) -> dict:
        d = self._json(self._istek("GET", f"/pim/catalog/{self._vid}/inventory-result/{is_id}"))
        kalem, bekleyen = {}, 0
        for it in d.get("items") or []:
            bk = str(it.get("barcode") or "")
            st = str(it.get("status") or "").lower()
            if st == "completed":
                kalem[bk] = {"ok": True, "neden": ""}
            elif st == "decline":
                n = it.get("failureReasons")
                kalem[bk] = {"ok": False, "neden": "; ".join(str(x) for x in n) if isinstance(n, list)
                             else str(n or "")}
            else:
                bekleyen += 1
        if not (d.get("items") or []) or bekleyen:
            durum = "bekliyor"
        else:
            durum = "tamam" if all(v["ok"] for v in kalem.values()) else "hata"
        return {"durum": durum, "kalem": kalem, "ham": {"status": d.get("status")}}

    SAYFA = 1000

    @staticmethod
    def _satir(it: dict) -> dict:
        return {"fiyat": _f(it.get("price")), "listeFiyat": _f(it.get("comparePrice")),
                "stok": it.get("inventoryQuantity"),
                "ham": {"stockCode": it.get("stockCode"), "active": it.get("active")}}

    def oku(self, anahtarlar: list[str]) -> dict:
        out: dict = {}
        yol = f"/pim/catalog/{self._vid}/inventory/list"
        if len(anahtarlar) > self.TOPLU_ESIK:
            aranan, sayfa = set(anahtarlar), 1
            while sayfa <= 200:
                d = self._json(self._istek("GET", yol, params={"page": sayfa, "limit": self.SAYFA}))
                for it in d.get("items") or []:
                    bk = str(it.get("barcode") or "")
                    if bk in aranan:
                        out[bk] = self._satir(it)
                if not (d.get("items") or []) or sayfa >= int(d.get("pageCount") or 1) \
                        or len(out) == len(aranan):
                    break
                sayfa += 1
            return out
        for bk in anahtarlar:
            d = self._json(self._istek("GET", yol, params={"page": 1, "limit": 5, "barcode": bk}))
            for it in d.get("items") or []:
                if str(it.get("barcode") or "") == bk:
                    out[bk] = self._satir(it)
        return out
