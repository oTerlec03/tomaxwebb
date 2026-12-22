from __future__ import annotations

import uuid

from .taban import Yazici, YaziciHatasi, _f


class PttYazici(Yazici):
    ad = "PTT"
    anahtar_alani = "barkod"
    azami_kalem = 1000
    hiz = (2, 1.0)
    tekrar_kilidi_sn = 300
    kismi = False
    VARSAYILAN_URL = "https://integration-api.pttavm.com/api/v1"
    STOK_TAVAN = 9999

    def _basliklar(self) -> dict:
        return {"Api-Key": self.kimlik.get("api_key", ""),
                "access-token": self.kimlik.get("access_token", ""),
                "X-Correlation-Id": str(uuid.uuid4()), "Content-Type": "application/json"}

    def _ek_alan_eksik(self, k: dict) -> bool:
        return True

    def _gonder(self, parca: list[dict]) -> str:
        items = []
        for k in parca:
            ham = (k.get("_mevcut") or {}).get("ham") or {}
            if "kdvOran" not in ham:
                raise YaziciHatasi(f"PTT: {k['anahtar']} mevcut kaydı okunamadı")
            eklenen = k.get("_eklenen") or []
            it = {"barcode": k["anahtar"]}
            if "stok" not in eklenen:
                if k["stok"] > self.STOK_TAVAN:
                    raise YaziciHatasi(f"PTT: {k['anahtar']} stok {k['stok']} > {self.STOK_TAVAN}")
                it["quantity"] = k["stok"]
            if "fiyat" not in eklenen:
                if k["fiyat"] <= 1:
                    raise YaziciHatasi(f"PTT: {k['anahtar']} fiyat 1'den büyük olmalı")
                it["priceWithVAT"] = k["fiyat"]
                it["vatRate"] = int(ham["kdvOran"]) if float(ham["kdvOran"]).is_integer() else ham["kdvOran"]
            it["discount"] = ham.get("iskonto") or 0
            items.append(it)
        d = self._json(self._istek("POST", "/products/stock-prices", govde={"items": items},
                                   yazma=True))
        if d.get("success") is False or not d.get("trackingId"):
            raise YaziciHatasi(f"PTT stock-prices: {d.get('message') or d}")
        return str(d["trackingId"])

    def sonuc(self, is_id: str) -> dict:
        d = self._json(self._istek("GET", f"/products/tracking-result/{is_id}"))
        st = str(d.get("status") or "").lower()
        kalem = {}
        alt = d.get("productsSubTrackingResult") or {}
        for it in alt.get("productBasedInfos") or []:
            bk = str(it.get("barcode") or "")
            ist = str(it.get("status") or "").lower()
            if ist in ("waiting", "inprogress", ""):
                continue
            nedenler = [str(x) for x in (it.get("failureReasons") or [])]

            degisiklik_yok = any("değişiklik tespit edilemedi" in n for n in nedenler)
            ok = (ist == "completed" and not nedenler) or degisiklik_yok
            kalem[bk] = {"ok": ok, "neden": "değişiklik yok" if degisiklik_yok else (
                "" if ok else "; ".join(nedenler or [it.get("message") or ist]))}
        if st in ("waiting", "inprogress", ""):
            durum = "bekliyor"
        elif st == "completed":
            durum = "tamam" if all(v["ok"] for v in kalem.values()) else "hata"
        elif kalem and all(v["ok"] for v in kalem.values()):
            durum = "tamam"
        else:
            durum = "hata"
        return {"durum": durum, "kalem": kalem, "ham": {"status": d.get("status"),
                                                        "progress": d.get("progress")}}

    def oku(self, anahtarlar: list[str]) -> dict:
        out: dict = {}
        for i in range(0, len(anahtarlar), 100):
            grup = anahtarlar[i:i + 100]
            d = self._json(self._istek("POST", "/products/get-by-barcodes",
                                       govde={"barcodes": grup}))
            for u in (d if isinstance(d, list) else []):
                bk = str(u.get("barkod") or "")
                if bk not in grup or not u.get("mevcut", True) or not u.get("urunId"):
                    continue
                kdv = _f(u.get("kdvOran")) or 0.0
                kdvli = _f(u.get("kdVli")) or 0.0
                if not kdvli and _f(u.get("kdVsiz")):
                    kdvli = round(_f(u.get("kdVsiz")) * (1 + kdv / 100), 2)
                out[bk] = {"fiyat": kdvli or None, "listeFiyat": kdvli or None,
                           "stok": u.get("miktar"),
                           "ham": {"urunId": u.get("urunId"), "kdvOran": kdv,
                                   "iskonto": _f(u.get("iskonto")) or 0,
                                   "aktif": u.get("aktif"), "durum": u.get("durum")}}
        return out
