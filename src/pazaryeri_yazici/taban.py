from __future__ import annotations

import hashlib
import json
import math
import threading
import time
from collections import deque

import httpx


class YaziciHatasi(Exception):
    pass


class TekrarKilidi(YaziciHatasi):
    pass


class HizSiniri:


    def __init__(self, istek: int, pencere_sn: float, saat=time.monotonic, uyku=time.sleep):
        self.istek, self.pencere = max(1, int(istek)), float(pencere_sn)
        self._saat, self._uyku = saat, uyku
        self._zamanlar: deque = deque()
        self._kilit = threading.Lock()
        self.beklenen_toplam = 0.0

    def bekle(self) -> None:
        with self._kilit:
            simdi = self._saat()
            while self._zamanlar and simdi - self._zamanlar[0] >= self.pencere:
                self._zamanlar.popleft()
            if len(self._zamanlar) >= self.istek:
                bekle = self.pencere - (simdi - self._zamanlar[0])
                if bekle > 0:
                    self.beklenen_toplam += bekle
                    self._uyku(bekle)
                simdi = self._saat()
                while self._zamanlar and simdi - self._zamanlar[0] >= self.pencere:
                    self._zamanlar.popleft()
            self._zamanlar.append(self._saat())


GIZLI_BASLIK = ("authorization", "x-api-key", "api-key", "access-token", "appkey", "appsecret")


class Yazici:
    ad = ""
    anahtar_alani = "barkod"
    azami_kalem = 1000
    hiz = (2, 1.0)
    tekrar_kilidi_sn = 0
    kismi = True
    TOPLU_ESIK = 20
    yazma_hiz = None
    VARSAYILAN_URL = ""

    def __init__(self, kimlik: dict, taban_url: str | None = None, zaman_asimi: float = 30.0,
                 uyku=time.sleep, saat=time.time, hiz: tuple | None = None,
                 mono=time.monotonic):
        self.kimlik = kimlik or {}
        self.taban = (taban_url or self.kimlik.get("baseUrl") or self.VARSAYILAN_URL).rstrip("/")
        self.zaman_asimi = zaman_asimi
        self._uyku, self._saat = uyku, saat
        istek, pencere = hiz or self.hiz
        self._hiz = HizSiniri(istek, pencere, saat=mono, uyku=uyku)
        self._yazma_hiz = (HizSiniri(*self.yazma_hiz, saat=mono, uyku=uyku)
                           if self.yazma_hiz else None)
        self.gunluk: list[dict] = []
        self._http = httpx.Client(timeout=zaman_asimi)
        self._imzalar: dict[str, float] = {}


    def _basliklar(self) -> dict:
        raise NotImplementedError

    def _istek(self, yontem: str, yol: str, *, govde=None, params=None, dosyalar=None,
               basliklar: dict | None = None, yazma: bool = False) -> httpx.Response:
        url = yol if yol.startswith("http") else self.taban + yol
        h = {**self._basliklar(), **(basliklar or {})}
        r = None
        for deneme in range(5):
            self._hiz.bekle()
            if yazma and self._yazma_hiz:
                self._yazma_hiz.bekle()
            t0 = time.time()
            if dosyalar is not None:
                h2 = {k: v for k, v in h.items() if k.lower() != "content-type"}
                r = self._http.request(yontem, url, headers=h2, params=params, files=dosyalar)
            else:
                r = self._http.request(yontem, url, headers=h, params=params, json=govde)
            self.gunluk.append({
                "pz": self.ad, "yontem": yontem, "url": url, "params": params,
                "govde": govde, "durum": r.status_code, "sure": round(time.time() - t0, 3),
                "yanit": r.text[:1500],
                "basliklar": sorted(k for k in h if k.lower() not in GIZLI_BASLIK)})
            if r.status_code != 429:
                return r
            try:
                bekle = float(r.headers.get("Retry-After") or 0)
            except ValueError:
                bekle = 0.0
            self._uyku(min(bekle if bekle > 0 else 2 ** (deneme + 1), 60))
        raise YaziciHatasi(f"{self.ad}: hız sınırı (429) 5 denemede aşılamadı — {url}")

    def _json(self, r: httpx.Response, kabul=(200, 201, 202)):
        if r.status_code not in kabul:
            raise YaziciHatasi(f"{self.ad} {r.request.method} {r.request.url.path} → "
                               f"{r.status_code}: {r.text[:300]}")
        try:
            return r.json() if r.text else {}
        except ValueError:
            raise YaziciHatasi(f"{self.ad}: JSON olmayan yanıt: {r.text[:200]}")


    @staticmethod
    def kalem_dogrula(k: dict) -> dict:
        anahtar = str(k.get("anahtar") or "").strip()
        if not anahtar:
            raise YaziciHatasi("kalem anahtarı boş")
        out: dict = {"anahtar": anahtar}
        for alan in ("fiyat", "listeFiyat"):
            v = k.get(alan)
            if v in (None, ""):
                continue
            try:
                x = float(v)
            except (TypeError, ValueError):
                raise YaziciHatasi(f"{anahtar}: geçersiz {alan}: {v!r}")
            if not math.isfinite(x) or x <= 0:
                raise YaziciHatasi(f"{anahtar}: geçersiz {alan}: {v!r}")
            out[alan] = round(x, 2)
        if k.get("stok") not in (None, ""):
            try:
                s = float(k["stok"])
            except (TypeError, ValueError):
                raise YaziciHatasi(f"{anahtar}: geçersiz stok: {k['stok']!r}")
            if not math.isfinite(s) or s < 0 or s != int(s):
                raise YaziciHatasi(f"{anahtar}: geçersiz stok: {k['stok']!r}")
            out["stok"] = int(s)
        if "fiyat" not in out and "stok" not in out:
            raise YaziciHatasi(f"{anahtar}: fiyat da stok da verilmedi")
        if "fiyat" in out and out.get("listeFiyat", out["fiyat"]) < out["fiyat"]:
            raise YaziciHatasi(f"{anahtar}: liste fiyatı satış fiyatından düşük")
        for ek in k:
            if ek not in out and ek not in ("fiyat", "listeFiyat", "stok"):
                out[ek] = k[ek]
        return out

    def _tamamla(self, kalemler: list[dict]) -> list[dict]:

        eksik = [k["anahtar"] for k in kalemler if "fiyat" not in k or "stok" not in k
                 or self._ek_alan_eksik(k)]
        if not eksik:
            return kalemler
        mevcut = self.oku(eksik)
        out = []
        for k in kalemler:
            if k["anahtar"] not in eksik:
                out.append(k)
                continue
            m = mevcut.get(k["anahtar"])
            if not m:
                raise YaziciHatasi(f"{self.ad}: {k['anahtar']} pazaryerinde bulunamadı — "
                                   "eksik alan tamamlanamadığı için gönderilmedi")
            y = dict(k)
            y["_eklenen"] = [a for a in ("fiyat", "stok") if a not in k]
            if "fiyat" not in y:
                if not m.get("fiyat"):
                    raise YaziciHatasi(f"{self.ad}: {k['anahtar']} mevcut fiyatı okunamadı")
                y["fiyat"] = m["fiyat"]
                y.setdefault("listeFiyat", max(m.get("listeFiyat") or 0, m["fiyat"]))
            if "stok" not in y:
                if m.get("stok") is None:
                    raise YaziciHatasi(f"{self.ad}: {k['anahtar']} mevcut stoğu okunamadı")
                y["stok"] = int(m["stok"])
            y["_mevcut"] = m
            out.append(y)
        return out

    def _ek_alan_eksik(self, k: dict) -> bool:
        return False

    @staticmethod
    def _imza(parca: list[dict]) -> str:
        sade = sorted(json.dumps({a: v for a, v in k.items() if not a.startswith("_")},
                                 sort_keys=True, ensure_ascii=False) for k in parca)
        return hashlib.sha1("\n".join(sade).encode("utf-8")).hexdigest()


    def fiyat_stok(self, kalemler: list[dict]) -> list[str]:
        temiz = [self.kalem_dogrula(k) for k in kalemler]
        anahtarlar = [k["anahtar"] for k in temiz]
        if len(set(anahtarlar)) != len(anahtarlar):
            raise YaziciHatasi(f"{self.ad}: aynı anahtar bir istekte iki kez var")
        if not self.kismi:
            temiz = self._tamamla(temiz)
        isler = []
        for i in range(0, len(temiz), self.azami_kalem):
            parca = temiz[i:i + self.azami_kalem]
            imza = self._imza(parca)
            if self.tekrar_kilidi_sn:
                son = self._imzalar.get(imza)
                if son is not None and self._saat() - son < self.tekrar_kilidi_sn:
                    kalan = int(self.tekrar_kilidi_sn - (self._saat() - son))
                    raise TekrarKilidi(f"{self.ad}: aynı içerik {kalan} sn daha gönderilemez")
            isler.append(self._gonder(parca))
            self._imzalar[imza] = self._saat()
        return isler

    def sonuc_bekle(self, is_id: str, azami_sn: float = 120, aralik: float = 3) -> dict:
        bitis = self._saat() + azami_sn
        while True:
            s = self.sonuc(is_id)
            if s["durum"] != "bekliyor" or self._saat() >= bitis:
                return s
            self._uyku(aralik)


    def _gonder(self, parca: list[dict]) -> str:
        raise NotImplementedError

    def sonuc(self, is_id: str) -> dict:
        raise NotImplementedError

    def oku(self, anahtarlar: list[str]) -> dict:
        raise NotImplementedError


def _f(v):
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None
