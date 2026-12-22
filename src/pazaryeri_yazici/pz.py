from __future__ import annotations

import time

from .taban import Yazici, YaziciHatasi, _f

DURUM_METNI = {0: "Başarılı", 1: "Tamamlanamadı", 2: "Hata oluştu", 3: "İşleniyor", 5: "Onaya gönderildi"}


class PazaramaYazici(Yazici):
    ad = "PZ"
    anahtar_alani = "barkod"
    azami_kalem = 3000
    hiz = (2, 1.0)
    yazma_hiz = (1, 10.5)
    kismi = True
    VARSAYILAN_URL = "https://isortagimapi.pazarama.com"
    TOKEN_URL = "https://isortagimgiris.pazarama.com/connect/token"
    STOK_YOLU = "/product/updateStock-v2"
    FIYAT_YOLU = "/product/updatePrice-v2"

    def __init__(self, kimlik: dict, taban_url: str | None = None, token_url: str | None = None, **kw):
        super().__init__(kimlik, taban_url, **kw)
        self._token_url = token_url or self.kimlik.get("tokenUrl") or self.TOKEN_URL
        self._token, self._token_bitis = None, 0.0

    def _token_al(self) -> str:
        if self._token and time.time() < self._token_bitis - 60:
            return self._token
        r = self._http.post(self._token_url,
                       auth=(self.kimlik.get("client_id", ""), self.kimlik.get("client_secret", "")),
                       data={"grant_type": "client_credentials",
                             "scope": "merchantgatewayapi.fullaccess"})
        if r.status_code != 200:
            raise YaziciHatasi(f"PZ token → {r.status_code}")
        d = r.json()
        self._token = d.get("access_token") or (d.get("data") or {}).get("accessToken")
        if not self._token:
            raise YaziciHatasi("PZ token yanıtında access_token yok")
        self._token_bitis = time.time() + int(d.get("expires_in")
                                              or (d.get("data") or {}).get("expiresIn") or 3600)
        return self._token

    def _basliklar(self) -> dict:
        return {"Authorization": f"Bearer {self._token_al()}", "Content-Type": "application/json"}

    def _yolla(self, yol: str, items: list[dict]) -> str:
        d = self._json(self._istek("POST", yol, govde={"items": items}, yazma=True))
        if d.get("success") is False or not d.get("data"):
            raise YaziciHatasi(f"PZ {yol}: {d.get('message') or d.get('userMessage') or d}")
        return str(d["data"])

    def _gonder(self, parca: list[dict]) -> str:
        parcalar = []
        stok = [{"code": k["anahtar"], "stockCount": k["stok"]} for k in parca if "stok" in k]
        fiyat = [{"code": k["anahtar"], "listPrice": k.get("listeFiyat", k["fiyat"]),
                  "salePrice": k["fiyat"]} for k in parca if "fiyat" in k]
        if stok:
            parcalar.append("s:" + self._yolla(self.STOK_YOLU, stok))
        if fiyat:
            parcalar.append("p:" + self._yolla(self.FIYAT_YOLU, fiyat))
        return "|".join(parcalar)

    def sonuc(self, is_id: str) -> dict:
        kalem: dict = {}
        bekleyen = False
        for bolum in is_id.split("|"):
            tur, _, kimlik = bolum.partition(":")
            alan = "stock" if tur == "s" else "price"
            d = self._json(self._istek("GET", f"/listing-state/batch-id/{kimlik}/lake-projections",
                                       params={"page": 1, "pageSize": 3000}))
            satirlar = ((d.get("data") or {}).get("data")) or []
            if not satirlar:
                bekleyen = True
                continue
            for s in satirlar:
                kod = str(s.get("code") or "")
                ic = s.get(alan) or {}
                st = ic.get("status")
                if st is None:
                    st = s.get("status")
                if st in (None, 3):
                    bekleyen = True
                    continue
                ok = st == 0
                onceki = kalem.get(kod, {"ok": True, "neden": ""})
                neden = "" if ok else (ic.get("operationDetail") or s.get("operationStatusText")
                                       or DURUM_METNI.get(st, str(st)))
                kalem[kod] = {"ok": onceki["ok"] and ok,
                              "neden": "; ".join(x for x in (onceki["neden"], neden) if x)}
        durum = "bekliyor" if bekleyen else (
            "tamam" if kalem and all(v["ok"] for v in kalem.values()) else "hata")
        return {"durum": durum, "kalem": kalem, "ham": {}}

    @staticmethod
    def _satir(u: dict) -> dict:
        return {"fiyat": _f(u.get("salePrice")), "listeFiyat": _f(u.get("listPrice")),
                "stok": u.get("stockCount"),
                "ham": {"stockCode": u.get("stockCode"), "state": u.get("state")}}

    def oku(self, anahtarlar: list[str]) -> dict:
        out: dict = {}
        if len(anahtarlar) > self.TOPLU_ESIK:
            aranan, imlec, tur = set(anahtarlar), None, 0
            while tur < 500:
                prm = {"Size": 100, **({"Cursor": imlec} if imlec else {})}
                v = self._json(self._istek("GET", "/product/products/approved", params=prm)).get("data") or {}
                for u in v.get("sellerProducts") or []:
                    kod = str(u.get("code") or "")
                    if kod in aranan:
                        out[kod] = self._satir(u)
                imlec = v.get("nextCursor")
                tur += 1
                if not imlec or not (v.get("sellerProducts") or []) or len(out) == len(aranan):
                    break
            return out
        for kod in anahtarlar:
            d = self._json(self._istek("GET", "/product/products/approved",
                                       params={"Size": 5, "Code": kod}))
            for u in ((d.get("data") or {}).get("sellerProducts") or []):
                if str(u.get("code") or "") == kod:
                    out[kod] = self._satir(u)
        return out
