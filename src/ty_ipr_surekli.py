from __future__ import annotations

import json
import re
import threading
import time
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

TUR_ARALIGI = 5 * 60
AZAMI_ADAY = 8
SONUC_SINIRI = 1000

BENZER_MARKALAR = ()
TOMAX = re.compile(r"\btomax\b", re.I)

_GIZLE_BENZER_KANIT = re.compile(
    r"benzer marka '(?:t\W*h?\W*[o0](?:\W*[o0])+\W*m\W*a\W*(?:x+|ks)|th[o0]m+a(?:x+|ks)|t[o0]m+a(?:xx+|ks))",
    re.I,
)


class Tarama:
    def __init__(self, root, motor, kaynak):
        self.motor, self.kaynak = motor, kaynak
        self.paket = Path(root) / "data" / "ipr_model_onizleme.zip"
        self.yol = Path(root) / "data" / "ipr_otomasyon.json"
        self.model_yolu = self.yol.with_name("ipr_model_canli.json")
        self.kilit = threading.Lock()
        self.isci_kilidi = threading.Lock()
        self.uyandir = threading.Event()
        self.isci = None
        self.aktif = None
        self.adim = None
        self.hazir = Path(self.paket).is_file()
        if not self.hazir:
            self.arsiv = {"saticilar": [], "hakemOzet": {}}
            self.kategoriler = []
            self.sorgular = []
            self.tomax_kategorileri = self.gorseller = frozenset()
            return
        with zipfile.ZipFile(self.paket) as z:
            self.arsiv = json.loads(z.read("adaylar.json"))
            self.kategoriler = json.loads(z.read("kategoriler.json"))
            self.tomax_kategorileri = frozenset(json.loads(z.read("tomax-kategorileri.json"))) \
                if "tomax-kategorileri.json" in z.namelist() else frozenset(self.kategoriler)
            self.gorseller = frozenset(n for n in z.namelist() if n.startswith("ipr-test-"))
        self.sorgular = list(dict.fromkeys([*self.kategoriler, *BENZER_MARKALAR]))

    def durum(self, degistir=None):
        with self.kilit:
            s = self.motor._oku(self.yol, {}) or {}
            if degistir:
                s.update(degistir)
                self.motor._yaz(self.yol, s)
            return s

    def ayar(self, deger=None):
        if not self.hazir:
            return {"acik": False, "hata": "Tarama paketi eksik"}
        with self.kilit:
            s = self.motor._oku(self.yol, {}) or {}
            if deger is not None and s.get("acik") != deger:
                s["acik"] = deger
                if deger:
                    s["sonDeneme"] = 0
                self.motor._yaz(self.yol, s)
        if deger is not None:
            self.uyandir.set()
            if deger:
                self.baslat()
        model = self.motor._oku(self.model_yolu, {}) or {}
        return {"status": "ok", "acik": s.get("acik") is True,
                "sonTur": s.get("sonTur"), "hata": s.get("hata"),
                "calisiyor": self.aktif, "taramaAdimi": self.adim, "sonIlan": s.get("sonIlan"),
                "surum": self._surum(s, model),
                "modelBagli": time.time() - model.get("nabiz", 0) < (1260 if model.get("calisiyor") else 120),
                "modelCalisiyor": bool(model.get("calisiyor")),
                "modelHata": model.get("hata"), "modelIncelenen": len(model.get("sonuclar", {})),
                "modelSonInceleme": model.get("sonInceleme"),
                "taranan": s.get("taranan", 0), "incelenen": s.get("incelenen", 0),
                "kategoriSayisi": len(self.kategoriler), "aralikDakika": TUR_ARALIGI // 60}

    @staticmethod
    def _surum(durum, model):
        return f"{durum.get('surum', 0)}.{model.get('surum', 0)}"

    def baslat(self):
        if not self.hazir:
            return None
        with self.isci_kilidi:
            if self.isci is None:
                self.isci = threading.Thread(target=self._dongu, name="ipr-surekli", daemon=True)
                self.isci.start()

    def _dongu(self):
        while True:
            s = self.durum()
            if s.get("acik") is True and time.time() >= s.get("sonDeneme", 0) + TUR_ARALIGI:
                self.tur(otomatik=True)
            self.uyandir.wait(10)
            self.uyandir.clear()

    def tur(self, *, otomatik=False):
        if not self.hazir:
            return {"status": "error", "hata": "Tarama paketi eksik"}
        if not self.isci_kilidi.acquire(blocking=False):
            return
        try:
            s = self.durum({"sonDeneme": time.time()})
            sira = s.get("sira", 0)
            kategori = self.sorgular[sira % len(self.sorgular)]
            self.aktif = kategori
            self._kategori_tara(kategori, s, otomatik)
        except Exception as exc:
            self.durum({"hata": f"Tarama: {str(exc)[:190]}"})
            if not otomatik:
                raise
        finally:
            self.adim = None
            self.aktif = None
            self.isci_kilidi.release()

    def _kategori_tara(self, kategori, s, otomatik):
        def iptal():
            return otomatik and self.durum().get("acik") is not True

        sorgu = kategori.lower().replace("&", " ").replace("/", " ")
        sayfalar = [(sorgu, p) for p in range(1, 4)]
        if kategori in self.tomax_kategorileri:
            sayfalar.extend(("tomax " + sorgu, p) for p in range(1, 3))
        kartlar = {}
        son_ilan = s.get("sonIlan")
        with self.kaynak() as kaynak:
            for i, (q, p) in enumerate(sayfalar, 1):
                if iptal():
                    return
                self.adim = {"kategori": kategori, "asama": "arama", "sira": i, "toplam": len(sayfalar)}
                for k in kaynak.kartlar(q, p):
                    kartlar.setdefault(str(k["contentId"]), k)

            adaylar = [(cid, k) for cid, k in kartlar.items()
                       if k["marka_slug"] in ("tomax", *BENZER_MARKALAR) or TOMAX.search(k["metin"])]
            adaylar.sort(key=lambda x: x[1]["marka_slug"] == "tomax")
            imlecler = s.get("taramaImlecleri", {})
            n = max(1, len(adaylar))
            bas = imlecler.get(kategori, 0) % n

            siradakiler, gezilen, atlanan_bizim = [], 0, 0
            while len(siradakiler) < AZAMI_ADAY and gezilen < len(adaylar):
                if iptal():
                    return
                cid, k = adaylar[(bas + gezilen) % n]
                gezilen += 1
                son_ilan = {"kategori": kategori, "asama": "satici-kontrol", "sira": gezilen,
                            "toplam": len(adaylar), "contentId": k["contentId"],
                            "ad": k["metin"], "url": k["url"], "img": k.get("img")}
                self.adim = son_ilan
                if not self._baska_satici_var(kaynak, cid, k):
                    atlanan_bizim += 1
                    son_ilan = {**son_ilan, "atlandi": "bizim_ilan"}
                    continue
                siradakiler.append((cid, k))
            incelenen = 0
            for cid, k in siradakiler:
                if iptal():
                    return
                son_ilan = {"kategori": kategori, "asama": "ilan", "sira": incelenen + 1,
                            "toplam": len(siradakiler), "contentId": k["contentId"],
                            "ad": k["metin"], "url": k["url"], "img": k.get("img")}
                self.adim = son_ilan
                olgu = kaynak.ilan(k)
                incelenen += 1
                if olgu is not None:
                    saticilar = [x for x in olgu["saticilar"] if x["id"] != self.motor.BIZIM_SATICI]
                    self._kaydet(cid, {**k, **olgu, "saticilar": saticilar, "kategoriAramasi": kategori})
                    son_ilan = {**son_ilan, "ad": olgu.get("ad") or son_ilan["ad"],
                                "img": olgu.get("img") or son_ilan["img"]}
        self.durum({"hata": None, "sira": s.get("sira", 0) + 1,
                    "taramaImlecleri": {**imlecler, kategori: (bas + gezilen) % n},
                    "sonTur": time.strftime("%d.%m.%Y %H:%M") + " · " + kategori + (
                        f" · {atlanan_bizim} bizim atlandı" if atlanan_bizim else ""),
                    "taranan": s.get("taranan", 0) + len(kartlar),
                    "incelenen": s.get("incelenen", 0) + incelenen, "sonIlan": son_ilan})

    def _baska_satici_var(self, kaynak, cid, kart):

        metin = (kart.get("metin") or "").lower()
        if kart.get("marka_slug") in BENZER_MARKALAR or any(b in metin for b in BENZER_MARKALAR):
            return True
        try:
            panel = kaynak.panel.icerik_saticilari(int(cid)) or []
        except Exception:
            return True
        if not panel:
            return False
        biz = self.motor.BIZIM_SATICI
        return any(int(x.get("sellerId") or 0) != biz for x in panel)

    def _kaydet(self, cid, olgu):
        with self.kilit:
            s = self.motor._oku(self.yol, {}) or {}
            adaylar = s.setdefault("adaylar", {})
            onceki = adaylar.get(cid)
            if not olgu["saticilar"] and not onceki:
                return
            if olgu["saticilar"]:

                if onceki and all(onceki.get(k) == v for k, v in olgu.items()):
                    return
                adaylar.pop(cid, None)
                adaylar[cid] = {**olgu, "bulunma": time.time()}
                if len(adaylar) > SONUC_SINIRI:
                    adaylar.pop(next(iter(adaylar)))
            else:
                adaylar.pop(cid)
            s["surum"] = s.get("surum", 0) + 1
            self.motor._yaz(self.yol, s)

    def adaylar(self, tescil, bildirimler):
        ilanlar, notlar = {}, {}
        for sat in self.arsiv["saticilar"]:
            for l in sat["listelemeler"]:
                cid = str(l["contentId"])
                ilan = ilanlar.setdefault(cid, {**l, "saticilar": []})
                ilan["saticilar"].append({"id": sat["id"], "ad": sat["ad"]})
                notlar[(sat["id"], l["contentId"])] = l
        durum = self.durum()
        yeni = durum.get("adaylar", {})
        model = self.motor._oku(self.model_yolu, {}) or {}
        sonuclar = model.get("sonuclar", {})
        korunan = set(model.get("korunan", []))
        guvenli = self.motor.guvenli()
        for cid, k in yeni.items():
            ilan = ilanlar.setdefault(cid, {"contentId": int(cid), "saticilar": [], "tur": "yabanci",
                                            "ad": k.get("ad") or k["metin"], "url": k["url"],
                                            "img": k.get("img"), "fiyat": k.get("fiyat")})
            var = {s["id"] for s in ilan["saticilar"]}
            for sat in k["saticilar"]:
                if sat["id"] in var or sat["id"] in korunan or str(sat["id"]) in guvenli or str(sat["id"]) in (tescil.get("izinli") or {}):
                    continue
                r = sonuclar.get(f"{cid}:{sat['id']}", {})
                if r.get("bulunma") == k.get("bulunma") and r.get("durum") == "temiz":
                    continue
                if _GIZLE_BENZER_KANIT.search(r.get("kanit") or ""):
                    continue
                ilan["saticilar"].append(sat)
        ilanlar = {cid: ilan for cid, ilan in ilanlar.items() if ilan["saticilar"]}
        sonuc = self.motor.adaylar({"listelemeler": ilanlar}, tescil, bildirimler, guvenli)
        for sat in sonuc["saticilar"]:
            kalan = []
            for l in sat["listelemeler"]:
                arsiv = notlar.get((sat["id"], l["contentId"]))
                if arsiv:
                    for alan in ("hakem", "digerIncelemeler"):
                        if alan in arsiv:
                            l[alan] = arsiv[alan]
                    l["ilanAdresi"] = arsiv.get("ilanAdresi") or l["url"]
                    l["url"] = l["ilanAdresi"].split("?", 1)[0]
                else:
                    t = yeni[str(l["contentId"])]
                    yorumlar = [y for y in t.get("yorumlar", []) if y["sid"] == sat["id"]]
                    r = sonuclar.get(f"{l['contentId']}:{sat['id']}", {})
                    if _GIZLE_BENZER_KANIT.search(r.get("kanit") or ""):
                        continue
                    model_guncel = r.get("bulunma") == t.get("bulunma") and r.get("durum") in (
                        "Panel", "İkinci Bakış", "Görsel Açılamadı")
                    l["yeniTarama"] = t.get("bulunma", 0)
                    l["modelBekliyor"] = not model_guncel
                    l["gorselEksik"] = model_guncel and r["durum"] == "Görsel Açılamadı"
                    l["hakem"] = {"kademe": r["durum"] if model_guncel else "Model İncelemesi Bekliyor",
                                  "marka": t.get("marka") or t.get("marka_slug"),
                                  "kanit": r["kanit"] if model_guncel else "Arama: " + t.get("kategoriAramasi", "TOMAX"),
                                  "gerekce": r.get("gerekce") if model_guncel else None,
                                  "saticiYorumlari": yorumlar}
                    p = urlsplit(l["url"])
                    l["ilanAdresi"] = f"https://www.trendyol.com{p.path}?merchantId={sat['id']}"
                if l.get("hakem") and _GIZLE_BENZER_KANIT.search(l["hakem"].get("kanit") or ""):
                    continue
                kalan.append(l)
            sat["listelemeler"] = kalan
            sat["bildirilebilir"] = sum(not l["yakinBildirim"] and not l.get("modelBekliyor") and not l.get("gorselEksik")
                                         for l in sat["listelemeler"])
        sonuc["saticilar"] = [s for s in sonuc["saticilar"] if s["listelemeler"]]
        return {**sonuc, "surum": self._surum(durum, model), "hakemOzet": self.arsiv["hakemOzet"]}

    def gorsel(self, yol):
        ad = urlsplit(yol).path.lstrip("/")
        if ad in self.gorseller:
            with zipfile.ZipFile(self.paket) as z:
                return z.read(ad)
        return None
