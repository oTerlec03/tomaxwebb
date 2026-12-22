from __future__ import annotations

import re
from pathlib import Path

import openpyxl

from .cozucu import fold, bos_mu

_RE_HTML = re.compile(r"</?\s*(?:p|div|br|ul|li|b|strong|span|table|tr|td|h\d)\b[^>]*>", re.I)


def _hucre_metni(v):
    if v is None:
        return ""
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v).strip()


def dogrula(sema: dict, dosya: str | Path, *, liste_getir=None, zorunlu_ek=None, kategori_kolon_oku=None) -> dict:

    pz = sema["pazaryeri"]
    hatalar, uyarilar = [], []
    wb = openpyxl.load_workbook(dosya, read_only=False, data_only=False, keep_vba=str(dosya).lower().endswith(".xlsm"))
    try:
        if sema["sayfa"] not in wb.sheetnames:
            return {"hatalar": [{"satir": 0, "kolon": None, "sorun": "sayfa yok: %s" % sema["sayfa"]}], "uyarilar": [], "satir": 0}
        ws = wb[sema["sayfa"]]
        kolonlar = sema["kolonlar"]
        bs, vs = int(sema["baslik_satiri"]), int(sema["veri_satiri"])

        for k in kolonlar:
            ham = ws.cell(bs, k["no"]).value
            beklenen = k.get("etiket_ham") or k["etiket"]
            if _hucre_metni(ham) != _hucre_metni(beklenen) and fold(ham) != fold(beklenen):
                hatalar.append({"satir": bs, "kolon": k["etiket"], "sorun": "başlık değişmiş: %r != %r" % (ham, beklenen)})
        zor = [k for k in kolonlar if k.get("zorunlu") or fold(k["etiket"]) in set(fold(x) for x in (zorunlu_ek or []))]
        listeler = {}
        for k in kolonlar:
            lst = k.get("liste")
            if lst is None and k.get("liste_boyut") and liste_getir:
                try:
                    lst = liste_getir(sema, k["no"])
                except Exception as e:
                    uyarilar.append({"satir": 0, "kolon": k["etiket"], "sorun": "liste okunamadı: %s" % type(e).__name__})
            if lst:
                listeler[k["no"]] = (set(str(x) for x in lst), set(fold(x) for x in lst))
        etiket_no = {fold(k["etiket"]): k["no"] for k in kolonlar}
        kod_no = next((k["no"] for k in kolonlar if re.match(r"^(stok kodu|model kodu|satici stok kodu.*|productidentifier)$", fold(k["etiket"]))), None)
        barkod_no = next((k["no"] for k in kolonlar if fold(k["etiket"]).startswith("barkod") or fold(k["etiket"]) == "ean"), None)
        gorsel_no = [k["no"] for k in kolonlar if re.match(r"^(gorsel|resim|image)[ _]*(linki)?[ _-]*\d+", fold(k["etiket"]))]

        gorulen_kod, gorulen_barkod, satir_sayisi = {}, {}, 0
        bos_ust = 0
        r = vs
        maks = ws.max_row or vs
        while r <= maks:
            satir = {k["no"]: ws.cell(r, k["no"]).value for k in kolonlar}
            if all(bos_mu(v) for v in satir.values()):
                bos_ust += 1
                if bos_ust >= 10:
                    break
                r += 1
                continue
            bos_ust = 0
            satir_sayisi += 1
            kimlik = _hucre_metni(satir.get(kod_no)) or _hucre_metni(satir.get(barkod_no)) or "satır %d" % r

            def hata(kolon, sorun, _r=r, _k=kimlik):
                hatalar.append({"satir": _r, "kod": _k, "kolon": kolon, "sorun": sorun})

            def uyar(kolon, sorun, _r=r, _k=kimlik):
                uyarilar.append({"satir": _r, "kod": _k, "kolon": kolon, "sorun": sorun})


            for k in zor:
                if bos_mu(satir.get(k["no"])):
                    hata(k["etiket"], "zorunlu alan boş")

            for no, (ham, kat) in listeler.items():
                v = satir.get(no)
                if bos_mu(v):
                    continue
                t = _hucre_metni(v)
                if t not in ham and fold(t) not in kat:
                    et = next(k["etiket"] for k in kolonlar if k["no"] == no)
                    hata(et, "değer izinli listede yok: %r" % t)

            if kod_no:
                t = _hucre_metni(satir.get(kod_no))
                if t:
                    if t in gorulen_kod:
                        hata("kod", "dosyada yinelenen stok kodu (satır %d)" % gorulen_kod[t])
                    gorulen_kod[t] = r
            if barkod_no:
                v = satir.get(barkod_no)
                t = _hucre_metni(v)
                if t:
                    if not isinstance(v, str):
                        hata("barkod", "barkod metin değil (sayı biçimi: 6E+12 riski)")
                    if not re.fullmatch(r"\d{8,14}", t):
                        hata("barkod", "barkod 8-14 haneli rakam olmalı: %r" % t)
                    if t in gorulen_barkod:
                        hata("barkod", "dosyada yinelenen barkod (satır %d)" % gorulen_barkod[t])
                    gorulen_barkod[t] = r

            for no in gorsel_no:
                v = satir.get(no)
                if bos_mu(v):
                    continue
                t = _hucre_metni(v)
                if (not re.match(r"^https?://[^/\s,;|]+\.[^/\s,;|]+(?:[/?#]\S*)?$", t, re.I) or re.search(r"\s", t)
                        or re.search(r"[,;|]\s*https?://", t, re.I)):
                    hata(next(k["etiket"] for k in kolonlar if k["no"] == no), "görsel URL geçersiz: %r" % t[:80])

            _pz_kurallari(pz, sema, satir, etiket_no, hata, uyar)
            r += 1
    finally:
        wb.close()
    return {"hatalar": hatalar, "uyarilar": uyarilar, "satir": satir_sayisi}


def _get(satir, etiket_no, *adlar):
    for a in adlar:
        no = etiket_no.get(fold(a))
        if no is not None and not bos_mu(satir.get(no)):
            return satir.get(no)
    return None


def _pz_kurallari(pz, sema, satir, etiket_no, hata, uyar):
    if pz == "trendyol":
        ad = _get(satir, etiket_no, "Ürün Adı")
        if ad and len(str(ad)) > 100:
            hata("Ürün Adı", "Trendyol ürün adı 100 karakteri aşıyor (%d)" % len(str(ad)))
        adr = _get(satir, etiket_no, "Üretici Adres Bilgisi")
        if adr is not None:
            s = str(adr)
            if not (10 <= len(s) <= 200 and re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]", s) and re.search(r"\d", s)):
                hata("Üretici Adres Bilgisi", "TY kuralı: 10-200 karakter, harf VE rakam içermeli")
    elif pz == "koctas":
        for et in ("description [tr]", "shortDescription"):
            v = _get(satir, etiket_no, et)
            if v and len(str(v)) > 150:
                hata(et, "açıklama 150 karakteri aşıyor (%d)" % len(str(v)))
        deci = _get(satir, etiket_no, "deci")
        try:
            if deci is not None and float(str(deci).replace(",", ".")) < 1:
                hata("deci", "desi 1'den küçük")
        except ValueError:
            hata("deci", "desi sayı değil: %r" % deci)
        pc = _get(satir, etiket_no, "packageCount")
        try:
            if pc is not None and float(str(pc).replace(",", ".")) > 30:
                hata("packageCount", "packageCount 30'u aşıyor")
        except ValueError:
            hata("packageCount", "packageCount sayı değil: %r" % pc)
    elif pz in ("pazarama", "n11", "idefix"):
        for et in ("Ürün Açıklama", "Ürün Açıklaması"):
            v = _get(satir, etiket_no, et)
            if v and _RE_HTML.search(str(v)):
                hata(et, "açıklamada HTML etiketi var (%s HTML kabul etmez)" % pz)
        if pz == "idefix":
            m = _get(satir, etiket_no, "Marka")
            if m is not None and not re.fullmatch(r"\d+", _hucre_metni(m)):
                hata("Marka", "İdefix marka kimliği sayısal olmalı: %r" % m)
    elif pz == "ptt":
        for et in ("Kategori id",):
            v = _get(satir, etiket_no, et)
            if v is not None and not re.fullmatch(r"\d+", _hucre_metni(v)):
                hata(et, "kategori kimliği sayı olmalı: %r" % v)
