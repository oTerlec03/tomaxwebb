from __future__ import annotations

from .taban import Yazici, YaziciHatasi, _f


class N11Yazici(Yazici):
    ad = "N11"
    anahtar_alani = "stockCode"
    azami_kalem = 1000
    hiz = (2, 1.0)
    kismi = True
    VARSAYILAN_URL = "https://api.n11.com"

    def _basliklar(self) -> dict:
        return {"appkey": self.kimlik.get("appkey", ""), "appsecret": self.kimlik.get("appsecret", ""),
                "accept": "application/json", "Content-Type": "application/json"}

    def _gonder(self, parca: list[dict]) -> str:
        listesiz = [k["anahtar"] for k in parca if "fiyat" in k and "listeFiyat" not in k]
        mevcut = self.oku(listesiz) if listesiz else {}
        skus = []
        for k in parca:
            s = {"stockCode": k["anahtar"]}
            if "fiyat" in k:
                eski = (mevcut.get(k["anahtar"]) or {}).get("listeFiyat") or 0
                liste = k.get("listeFiyat") or (eski if eski >= k["fiyat"] else k["fiyat"])
                s.update(listPrice=round(float(liste), 2), salePrice=k["fiyat"], currencyType="TL")
            if "stok" in k:
                s["quantity"] = k["stok"]
            skus.append(s)
        d = self._json(self._istek("POST", "/ms/product/tasks/price-stock-update", yazma=True, govde={
            "payload": {"integrator": self.kimlik.get("integrator") or "Kokpit", "skus": skus}}))
        if str(d.get("status") or "").upper() == "REJECT":
            raise YaziciHatasi("N11 görevi reddetti: " + "; ".join(str(x) for x in d.get("reasons") or []))
        return str(d.get("id") or "")

    def sonuc(self, is_id: str) -> dict:
        d = self._json(self._istek("POST", "/ms/product/task-details/page-query", govde={
            "taskId": int(is_id) if str(is_id).isdigit() else is_id,
            "pageable": {"page": 0, "size": 1000}}))
        st = str(d.get("status") or "").upper()
        kalem = {}
        for s in ((d.get("skus") or {}).get("content") or []):
            kod = str(s.get("itemCode") or "")
            ok = str(s.get("status") or "").upper() == "SUCCESS"
            kalem[kod] = {"ok": ok, "neden": "" if ok else "; ".join(str(x) for x in s.get("reasons") or [])}
        if st == "PROCESSED":
            durum = "tamam" if all(v["ok"] for v in kalem.values()) else "hata"
        elif st == "REJECT":
            durum = "hata"
        else:
            durum = "bekliyor"
        return {"durum": durum, "kalem": kalem, "ham": {"status": d.get("status")}}

    SAYFA = 250

    @staticmethod
    def _satir(u: dict) -> dict:
        return {"fiyat": _f(u.get("salePrice")), "listeFiyat": _f(u.get("listPrice")),
                "stok": u.get("quantity"),
                "ham": {"n11ProductId": u.get("n11ProductId"),
                        "status": u.get("status"), "saleStatus": u.get("saleStatus")}}

    def oku(self, anahtarlar: list[str]) -> dict:
        out: dict = {}
        if len(anahtarlar) > self.TOPLU_ESIK:
            aranan, sayfa = set(anahtarlar), 0
            while sayfa < 200:
                d = self._json(self._istek("GET", "/ms/product-query",
                                           params={"page": sayfa, "size": self.SAYFA}))
                for u in d.get("content") or []:
                    kod = str(u.get("stockCode") or "")
                    if kod in aranan:
                        out[kod] = self._satir(u)
                if d.get("last") or not (d.get("content") or []) or len(out) == len(aranan):
                    break
                sayfa += 1
            return out
        for kod in anahtarlar:
            d = self._json(self._istek("GET", "/ms/product-query",
                                       params={"stockCode": kod, "page": 0, "size": 1}))
            for u in d.get("content") or []:
                if str(u.get("stockCode") or "") == kod:
                    out[kod] = self._satir(u)
        return out
