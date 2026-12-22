import json
import time
import uuid
import zipfile
from pathlib import Path

import httpx
import openpyxl

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "db"

BASE = "https://apigw.trendyol.com/partner"
SCOUTS = {
    "afe": "sellereng-scout-scw-badge-scout-bff",
    "flash": "sellereng-scout-scw-flash-scout-bff",
    "komisyon": "sellereng-scout-scw-rate-card-scout-bff",
    "plus": "sellereng-scout-scw-ty-plus-scout-bff",
}


def sablon_uret(tip: str, urunler: list, token: str) -> Path:

    wb = openpyxl.Workbook(write_only=True)
    ws = wb.create_sheet("YıldızlıÜrünEtiketleri" if tip == "afe" else
                          "KomisyonTarifeleriÜrünleri" if tip == "komisyon" else
                          "FlaşÜrünler")

    if tip == "afe":
        ws.append(["Barkod", "Ürün Adı", "Marka", "Mevcut Fiyat",
                    "Yıldız 1 Fiyat", "Yıldız 2 Fiyat", "Yıldız 3 Fiyat",
                    "Komisyon Oranı Teklifi", "Kazanç", "İndirim"])
        for u in urunler:


            sev = str(u.get("tip") or "")
            f = u.get("fiyat")
            b1, b2, b3 = u.get("bant1"), u.get("bant2"), u.get("bant3")
            if f is not None:
                if sev == "one" and b1 is None:
                    b1 = f
                elif sev == "two" and b2 is None:
                    b2 = f
                elif sev == "three" and b3 is None:
                    b3 = f
            ws.append([u.get("barkod"), u.get("ad", ""), u.get("marka", ""),
                        u.get("mevcutFiyat", u.get("fiyat")), b1, b2,
                        b3, u.get("komVar", "Yok"), "", ""])
    elif tip == "flash":
        ws.append(["Barkod", "Ürün Adı", "Marka", "Mevcut Fiyat",
                    "24 Saat Fiyat", "3 Saat Fiyat", "Komisyon", "Kazanç"])
        for u in urunler:
            ws.append([u.get("barkod"), u.get("ad", ""), u.get("marka", ""),
                        u.get("fiyat"), u.get("fiyat24"), u.get("fiyat3"),
                        u.get("kom", 16.5), ""])
    elif tip == "komisyon":
        ws.append(["Barkod", "Ürün Adı", "Marka", "Mevcut Fiyat",
                    "1. Barem Fiyat", "1. Barem Komisyon",
                    "2. Barem Fiyat", "2. Barem Komisyon",
                    "3. Barem Fiyat", "3. Barem Komisyon",
                    "4. Barem Fiyat", "4. Barem Komisyon"])
        for u in urunler:
            ws.append([u.get("barkod"), u.get("ad", ""), u.get("marka", ""),
                        u.get("fiyat")] +
                       [x for pair in (u.get("baremler") or []) for x in pair])

    ad = f"kokpit_{tip}_{int(time.time())}.xlsx"
    yol = DB / ad
    wb.save(yol)
    return yol


EXCEL_TIP = {
    "afe": {
        "excelType": "BADGE_SCOUT_CONTENT_IMPORT",
        "postPath": "/excel/products",
        "grupAlani": "badgePriceGroup",
        "gruplarPath": "/prices/groups",
        "genParams": {"status": "ALL", "sortFilter": "BEST_SELLER"},
    },


    "flash": {
        "excelType": "AVAILABLE_FLASH_CONTENT_IMPORT",
        "postPath": "/excel/available-contents",
        "grupAlani": None,
        "gruplarPath": None,

        "genPath": "/excel/available-contents",
        "genParams": {"sort": "SUGGESTED", "dateFilter": "CURRENT",
                      "stockFilter": "IN_STOCK"},
    },
    "plus": {
        "excelType": "TY_PLUS_SCOUT_CONTENT_IMPORT",
        "postPath": "/excel/products",
        "grupAlani": "tyPlusGroupId",
        "gruplarPath": "/prices/groups",

        "genParams": {"sortFilter": "SALES_COUNT", "stockFilter": "IN_STOCK",
                      "statusFilter": "ALL"},
        "grupAlaniGen": "tyPlusGroupId",
    },
    "komisyon": {
        "excelType": "RATE_CARD_SCOUT_CONTENT_IMPORT",
        "postPath": "/excel/products",
        "grupAlani": "rateCardPriceGroup",
        "gruplarPath": "/prices/groups",
        "genParams": {"sortFilter": "SUGGESTED", "stockFilter": "IN_STOCK",
                      "scheduledFilter": "ALL"},
        "grupAlaniGen": "rateCardPriceGroup",
    },
}


_SABLON_CACHE: dict = {}
_SABLON_TTL = 1800


_PLUS_GRUP = "7c2b76ab-3ee3-492a-b730-a98348d26d0b"


def _disk_sablon_al(tip: str, simdi: float) -> Path | None:

    adaylar = sorted(DB.glob(f"kokpit_sablon_{tip}_*.xlsx"),
                    key=lambda yol: yol.stat().st_mtime, reverse=True)
    for yol in adaylar:
        if simdi - yol.stat().st_mtime < _SABLON_TTL:
            return yol
    return None


def sablon_indir(tip: str, token: str, taze=False) -> Path:

    import time as _t
    kayit = _SABLON_CACHE.setdefault(tip, {"yol": None, "z": 0})
    if (not taze and kayit["yol"] and kayit["yol"].exists()
            and _t.time() - kayit["z"] < _SABLON_TTL):
        return kayit["yol"]
    if not taze:
        disk_yolu = _disk_sablon_al(tip, _t.time())
        if disk_yolu:
            _SABLON_CACHE[tip] = {"yol": disk_yolu,
                                  "z": disk_yolu.stat().st_mtime}
            return disk_yolu

    H = {"authorization": "Bearer " + token, "accept": "application/json"}
    B = f"{BASE}/{SCOUTS[tip]}"
    exc = EXCEL_TIP[tip]


    gen_params = dict(exc.get("genParams") or {})
    if exc.get("gruplarPath") and exc.get("grupAlani") and tip != "plus":
        grup_r = httpx.get(f"{B}{exc['gruplarPath']}", headers=H, timeout=20)
        gruplar = grup_r.json() if grup_r.status_code == 200 else []
        simdi = _t.time() * 1000
        grup = next((g.get("groupId") for g in gruplar
                     if (g.get("endDate") or 0) > simdi), "")
        if not grup:
            raise RuntimeError(f"aktif {tip} dönemi (grup) bulunamadı")
        gen_params[exc["grupAlani"]] = grup
    if tip == "afe":
        gen_params.setdefault("status", "ALL")
        gen_params.setdefault("sortFilter", "BEST_SELLER")
    if tip == "plus":
        gen_params["tyPlusGroupId"] = _PLUS_GRUP


    h0 = httpx.get(f"{B}/excel/history",
                   params={"excelType": exc["excelType"].replace("_IMPORT", "_EXPORT")},
                   headers=H, timeout=20)
    eski = ((h0.json().get("content") or [{}])[0]).get("fileName") if h0.status_code == 200 else None


    gen_yolu = exc.get("genPath") or "/excel/products"
    r = httpx.get(f"{B}{gen_yolu}", params=gen_params, headers=H, timeout=30)
    if r.status_code == 401:
        from kokpit_server import panel_token
        tok2 = panel_token(force=True)
        if tok2:
            H = {"authorization": "Bearer " + tok2, "accept": "application/json"}
            r = httpx.get(f"{B}{gen_yolu}", params=gen_params, headers=H, timeout=30)
    r.raise_for_status()


    for _ in range(24):
        _t.sleep(6)
        hh = httpx.get(f"{B}/excel/history",
                       params={"excelType": exc["excelType"].replace("_IMPORT", "_EXPORT")},
                       headers=H, timeout=20)
        if hh.status_code != 200:
            continue
        e = ((hh.json().get("content") or [{}])[0])
        ad = e.get("fileName")
        if ad and ad != eski and e.get("url"):
            dl = httpx.get(e["url"], timeout=120)
            yol = DB / f"kokpit_sablon_{tip}_{int(_t.time())}.xlsx"
            yol.write_bytes(dl.content)
            _SABLON_CACHE[tip] = {"yol": yol, "z": _t.time()}
            return yol
    raise RuntimeError(f"{tip} şablonu üretilmedi (history'de yeni dosya çıkmadı)")


def satir_harita(xlsx_yolu: Path, barkod_kolon: str = "B") -> dict:

    import re as _re
    xml = zipfile.ZipFile(xlsx_yolu).read("xl/worksheets/sheet1.xml").decode("utf-8", "replace")
    harita: dict = {}
    for m in _re.finditer(r'<c r="%s(\d+)"[^>]*t="inlineStr"[^>]*>'
                          r'<is><t>(\d{9,14})</t></is></c>' % barkod_kolon, xml):
        harita.setdefault(m.group(2), []).append(int(m.group(1)))
    return harita


def kolon_bul(xlsx_yolu: Path, *isimler: str) -> str | None:

    import re as _re
    xml = zipfile.ZipFile(xlsx_yolu).read("xl/worksheets/sheet1.xml").decode("utf-8", "replace")
    m = _re.search(r"<row r=\"1\">.*?</row>", xml, _re.S)
    if not m:
        return None
    import html as _html
    for h, t in _re.findall(r'<c r="([A-Z]+)1"[^>]*t="inlineStr"[^>]*>'
                            r"<is><t>([^<]+)</t></is></c>", m.group(0)):
        baslik = _html.unescape(t).strip().upper()
        for ad in isimler:
            if baslik.startswith(ad.upper()):
                return h
    return None


def hucre_oku(xml: str, ref: str) -> str | None:

    import re as _re
    m = _re.search(r'<c r="%s"[^>]*?(?:/>|>.*?</c>)' % ref, xml, _re.S)
    if not m:
        return None
    blok = m.group(0)
    t = _re.search(r"<t>([^<]*)</t>", blok)
    if t:
        return t.group(1)
    v = _re.search(r"<v>([^<]*)</v>", blok)
    return v.group(1) if v else None


def dv_degerler(xml: str, kolon: str) -> list:

    import re as _re
    deger = []
    for m in _re.finditer(r"<dataValidation[^>]*sqref=\"%s\d+" % kolon, xml):
        f = _re.search(r"<formula1>([^<]+)</formula1>", xml[m.end():m.end() + 600])
        if f and f.group(1).strip().startswith('"'):
            deger = [x for x in f.group(1).strip().strip('"').split(",") if x]
            break
    return deger


def _hucre_yaz(xml: str, ref: str, deger, metin: bool) -> str:

    import re as _re
    pat = _re.compile(r'<c r="%s"([^>]*?)(?:/>|>.*?</c>)' % ref, _re.S)
    m = pat.search(xml)
    s_m = _re.search(r's="\d+"', m.group(1)) if m else None
    s = (s_m.group(0) + " ") if s_m else ""
    if metin:
        yeni = '<c r="%s" %st="inlineStr"><is><t>%s</t></is></c>' % (ref, s, deger)
    else:
        yeni = '<c r="%s" %st="n"><v>%s</v></c>' % (ref, s, deger)
    if m:
        return xml[:m.start()] + yeni + xml[m.end():]
    return xml


def afe_doldur(kaynak: Path, hedef: Path, yazilar: dict) -> int:

    import re as _re
    harita = satir_harita(kaynak)
    zin = zipfile.ZipFile(kaynak)
    xml = zin.read("xl/worksheets/sheet1.xml").decode("utf-8", "replace")
    n = 0
    for bk, (yeni,) in yazilar.items():
        satirlar = harita.get(str(bk)) or []
        if not satirlar:
            continue
        rn = satirlar[0]
        fiyat = f"{round(float(yeni), 2):.2f}"
        xml = _hucre_yaz(xml, f"P{rn}", fiyat, False)
        xml = _hucre_yaz(xml, f"Q{rn}", "Evet", True)
        n += 1
    zout = zipfile.ZipFile(hedef, "w", zipfile.ZIP_DEFLATED)
    for item in zin.infolist():
        veri = zin.read(item.filename)
        if item.filename == "xl/worksheets/sheet1.xml":
            veri = xml.encode("utf-8")
        zout.writestr(item, veri)
    zout.close()
    zin.close()
    return n


def komisyon_doldur(kaynak: Path, hedef: Path, yazilar: dict) -> int:

    import re as _re
    import html as _html
    harita = satir_harita(kaynak)
    zin = zipfile.ZipFile(kaynak)
    xml = zin.read("xl/worksheets/sheet1.xml").decode("utf-8", "replace")

    c_yeni = kolon_bul(kaynak, "YENİ TSF")
    c_secim = kolon_bul(kaynak, "Tarife Seçimi", "TARIFE SECIMI")
    c_h3 = kolon_bul(kaynak, "Hesaplanan Komisyon (3")
    c_h4 = kolon_bul(kaynak, "Hesaplanan Komisyon (4")
    c_t3 = kolon_bul(kaynak, "Tarih aralığı (3", "Tarih Aralığı (3")
    c_t4 = kolon_bul(kaynak, "Tarih aralığı (4", "Tarih Aralığı (4")
    if not c_yeni or not c_secim:
        raise RuntimeError(f"komisyon şablon kolonları bulunamadı: yeni={c_yeni} secim={c_secim}")


    dv = dv_degerler(xml, c_secim)
    gun = 4
    for ct in (c_t4, c_t3):
        if not ct:
            continue
        aralik = hucre_oku(xml, f"{ct}2") or ""

        for aday in (7, 4, 3):
            etiket = f"{aday} Günlük Fiyat"
            if etiket in dv and (aday == 4) == (ct == c_t4):
                gun = aday
                break
        if aralik:
            break
    etiket = f"{gun} Günlük Fiyat"
    if dv and etiket not in dv:
        etiket = next((v for v in dv if "Günlük" in v), dv[0])

    n = 0
    for bk, (yeni, kom) in yazilar.items():
        satirlar = harita.get(str(bk)) or []
        if not satirlar:
            continue
        rn = satirlar[0]
        xml = _hucre_yaz(xml, f"{c_yeni}{rn}", f"{round(float(yeni), 2):.2f}", False)
        xml = _hucre_yaz(xml, f"{c_secim}{rn}", etiket, True)
        if c_h3:
            xml = _hucre_yaz(xml, f"{c_h3}{rn}", f"{kom if gun == 3 else 0}", False)
        if c_h4:
            xml = _hucre_yaz(xml, f"{c_h4}{rn}", f"{kom if gun == 4 else 0}", False)
        n += 1
    zout = zipfile.ZipFile(hedef, "w", zipfile.ZIP_DEFLATED)
    for item in zin.infolist():
        veri = zin.read(item.filename)
        if item.filename == "xl/worksheets/sheet1.xml":
            veri = xml.encode("utf-8")
        zout.writestr(item, veri)
    zout.close()
    zin.close()
    return n


def plus_doldur(kaynak: Path, hedef: Path, yazilar: dict) -> int:

    harita = satir_harita(kaynak, barkod_kolon="C")
    zin = zipfile.ZipFile(kaynak)
    xml = zin.read("xl/worksheets/sheet1.xml").decode("utf-8", "replace")
    c_fiyat = kolon_bul(kaynak, "Plus Fiyat Seçimi")
    c_secim = kolon_bul(kaynak, "Tarife Seçimi")
    etiket_kolonlari = {3: kolon_bul(kaynak, "3 Gün Tarih Aralığı"),
                        4: kolon_bul(kaynak, "4 Gün Tarih Aralığı"),
                        7: kolon_bul(kaynak, "7 Gün Tarih Aralığı")}
    if not c_fiyat or not c_secim:
        raise RuntimeError(f"plus şablon kolonları bulunamadı: fiyat={c_fiyat} secim={c_secim}")
    n = 0
    for bk, (fiyat, gun) in yazilar.items():
        satirlar = harita.get(str(bk)) or []
        if not satirlar:
            continue
        rn = satirlar[0]
        etiket_kolonu = etiket_kolonlari.get(int(gun)) or etiket_kolonlari.get(3)
        etiket = (hucre_oku(xml, f"{etiket_kolonu}{rn}")
                  if etiket_kolonu else None) or "3 Günlük Fiyat"
        xml = _hucre_yaz(xml, f"{c_fiyat}{rn}", f"{round(float(fiyat), 2):.2f}", False)
        xml = _hucre_yaz(xml, f"{c_secim}{rn}", etiket, True)
        n += 1
    zout = zipfile.ZipFile(hedef, "w", zipfile.ZIP_DEFLATED)
    for item in zin.infolist():
        veri = zin.read(item.filename)
        if item.filename == "xl/worksheets/sheet1.xml":
            veri = xml.encode("utf-8")
        zout.writestr(item, veri)
    zout.close()
    zin.close()
    return n


def flash_doldur(kaynak: Path, hedef: Path, yazilar: dict) -> int:

    harita = satir_harita(kaynak)
    zin = zipfile.ZipFile(kaynak)
    xml = zin.read("xl/worksheets/sheet1.xml").decode("utf-8", "replace")
    n = 0
    for bk, (secim, fiyat) in yazilar.items():
        satirlar = harita.get(str(bk)) or []
        if not satirlar:
            continue
        for rn in satirlar:
            xml = _hucre_yaz(xml, f"J{rn}", secim, True)
            if secim == "Senin Belirlediğin Flaş Fiyatı" and fiyat is not None:
                xml = _hucre_yaz(xml, f"M{rn}", f"{round(float(fiyat), 2):.2f}", False)
        n += 1
    zout = zipfile.ZipFile(hedef, "w", zipfile.ZIP_DEFLATED)
    for item in zin.infolist():
        veri = zin.read(item.filename)
        if item.filename == "xl/worksheets/sheet1.xml":
            veri = xml.encode("utf-8")
        zout.writestr(item, veri)
    zout.close()
    zin.close()
    return n


def presigned_al(tip: str, token: str) -> dict:

    H = {"authorization": "Bearer " + token, "accept": "application/json"}
    params = {"excelType": EXCEL_TIP[tip]["excelType"]}
    r = httpx.get(f"{BASE}/{SCOUTS[tip]}/excel/file-upload-url",
                  params=params, headers=H, timeout=20)
    if r.status_code == 401:
        from kokpit_server import panel_token
        tok2 = panel_token(force=True)
        if tok2:
            H = {"authorization": "Bearer " + tok2, "accept": "application/json"}
            r = httpx.get(f"{BASE}/{SCOUTS[tip]}/excel/file-upload-url",
                          params=params, headers=H, timeout=20)
    r.raise_for_status()
    return r.json()


def s3_yukle(presigned: dict, dosya: Path) -> bool:

    upload_url = presigned.get("uploadUrl") or presigned.get("url")
    if not upload_url:
        return False


    r = httpx.put(upload_url, content=dosya.read_bytes(),
                   headers={"Content-Type":
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
                   timeout=120)
    return r.status_code in (200, 201)


def excel_bildir(tip: str, presigned: dict, token: str) -> dict:

    H = {"authorization": "Bearer " + token,
         "accept": "application/json", "content-type": "application/json"}
    cfg = EXCEL_TIP[tip]
    govde = {"url": presigned.get("uploadPath")
             or presigned.get("uploadUrl") or "",
             "fileName": presigned.get("_dosyaAdi") or "kokpit.xlsx"}
    if cfg["grupAlani"]:
        govde[cfg["grupAlani"]] = presigned.get("_grup") or ""
    r = httpx.post(f"{BASE}/{SCOUTS[tip]}{cfg['postPath']}",
                   json=govde, headers=H, timeout=30)
    return {"status": r.status_code, "govde": r.text[:300]}


def excel_katil(tip: str, urunler: list, token: str) -> dict:

    try:
        if tip in ("afe", "flash", "komisyon", "plus"):
            sablon = sablon_indir(tip, token)
            doldurulan = DB / f"kokpit_{tip}_dolu_{int(time.time())}.xlsx"
            if tip == "afe":
                yazilar = {}
                for u in urunler:
                    bk = str(u.get("barkod") or "")
                    f = u.get("fiyat")
                    if not bk or f is None:
                        continue
                    yazilar[bk] = (round(float(f) - 0.01, 2),)
                n = afe_doldur(sablon, doldurulan, yazilar)
            elif tip == "flash":
                yazilar = {}
                for u in urunler:
                    bk = str(u.get("barkod") or "")
                    if not bk:
                        continue
                    f = u.get("fiyat")

                    yazilar[bk] = (("Senin Belirlediğin Flaş Fiyatı", float(f))
                                   if f is not None else ("24 Saat", None))
                n = flash_doldur(sablon, doldurulan, yazilar)
            elif tip == "komisyon":
                yazilar = {}
                for u in urunler:
                    bk = str(u.get("barkod") or "")
                    f = u.get("fiyat")
                    if not bk or f is None:
                        continue
                    yazilar[bk] = (round(float(f) - 0.01, 2),
                                   float(u.get("kom") or 0))
                n = komisyon_doldur(sablon, doldurulan, yazilar)
            else:
                yazilar = {}
                for u in urunler:
                    bk = str(u.get("barkod") or "")
                    f = u.get("fiyat")
                    if not bk or f is None:
                        continue
                    yazilar[bk] = (float(f), int(u.get("gun") or 3))
                n = plus_doldur(sablon, doldurulan, yazilar)
            if not n:
                return {"status": "err",
                        "hata": f"şablonda eşleşen barkod yok ({len(yazilar)} aday)"}

            pre = presigned_al(tip, token)
            grup = ""
            cfg = EXCEL_TIP[tip]
            if tip == "plus":


                c_grup = kolon_bul(sablon, "Tarife Grubu")
                har = satir_harita(sablon, barkod_kolon="C")
                if c_grup and har:
                    xml_g = zipfile.ZipFile(sablon).read(
                        "xl/worksheets/sheet1.xml").decode("utf-8", "replace")
                    grup = hucre_oku(xml_g, f"{c_grup}{list(har.values())[0][0]}") or ""
            elif cfg["gruplarPath"]:
                grup_r = httpx.get(f"{BASE}/{SCOUTS[tip]}{cfg['gruplarPath']}",
                                   headers={"authorization": "Bearer " + token,
                                            "accept": "application/json"}, timeout=20)
                gruplar = grup_r.json() if grup_r.status_code == 200 else []
                simdi = time.time() * 1000
                grup = next((g.get("groupId") for g in gruplar
                             if (g.get("endDate") or 0) > simdi), "")
            pre["_grup"] = grup
            pre["_dosyaAdi"] = doldurulan.name

            if not s3_yukle(pre, doldurulan):
                return {"status": "err", "hata": "S3 upload başarısız"}
            sonuc = excel_bildir(tip, pre, token)
            doldurulan.unlink(missing_ok=True)
            if sonuc["status"] in (200, 201, 202):
                return {"status": "ok",
                        "detay": f"{n}/{len(yazilar)} ürün şablona yazıldı · "
                                 f"POST {sonuc['status']}"}
            return {"status": "err",
                    "hata": f"POST → {sonuc['status']}: {sonuc['govde'][:150]}"}


        dosya = sablon_uret(tip, urunler, token)
        pre = presigned_al(tip, token)
        cfg = EXCEL_TIP[tip]
        grup = ""
        if cfg["gruplarPath"]:
            H = {"authorization": "Bearer " + token, "accept": "application/json"}
            grup_r = httpx.get(f"{BASE}/{SCOUTS[tip]}{cfg['gruplarPath']}", headers=H, timeout=20)
            gruplar = grup_r.json() if grup_r.status_code == 200 else []
            import time as _t
            simdi = _t.time() * 1000
            grup = next((g.get("groupId") for g in gruplar
                         if (g.get("endDate") or 0) > simdi), "")
        pre["_grup"] = grup
        pre["_dosyaAdi"] = dosya.name

        if not s3_yukle(pre, dosya):
            return {"status": "err", "hata": "S3 upload başarısız"}
        sonuc = excel_bildir(tip, pre, token)
        dosya.unlink(missing_ok=True)
        if sonuc["status"] in (200, 201, 202):
            return {"status": "ok", "detay": sonuc["govde"][:200]}
        return {"status": "err", "hata": f"POST → {sonuc['status']}: {sonuc['govde'][:150]}"}
    except Exception as e:
        return {"status": "err", "hata": str(e)[:200]}


def katalog_medya(barkod: str, token: str) -> dict:

    H = {"authorization": "Bearer " + token, "accept": "application/json"}
    r = httpx.get(f"{BASE}/seller-product-bff-service/products/single-product",
                  params={"barcode": barkod}, headers=H, timeout=20)
    if r.status_code != 200:
        return {"status": "err", "hata": f"HTTP {r.status_code}"}
    g = r.json()
    medias = g.get("medias") or []
    return {"status": "ok",
            "medya": [{"url": m.get("url"), "tip": "video" if ".mp4" in str(m.get("url", "")) else "image"} for m in medias],
            "urun": {"ad": g.get("title"), "kod": g.get("barcode")}}
