from __future__ import annotations

import os
import posixpath
import re
import time
import warnings
import zipfile
from decimal import Decimal
from pathlib import Path

from xml.etree import ElementTree as ET

import openpyxl
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

from . import sablon as _s

_MAKS_METIN = 32767
_RE_SAYI = re.compile(r"^-?\d+(?:[.,]\d+)?$")
_RE_METIN_KOLON = re.compile(
    r"barkod|^ean$|\bgtin\b|stok kodu|model kodu|grup kodu|varyant grup|urun kodu|productidentifier|variantgroupcode|"
    r"^sku$|contribution_sku|seri no|parti|^ean\b|kodu$|urun kimligi$|product_id_value|part_number|model_number|"
    r"model_name|amzn1\.volt\.ca\.product_id_value")


_RE_SAYISAL_ETIKET = re.compile(
    r"fiyat|^stok( adedi| miktari)?$|^urun stok adedi$|^stok adedi$|^desi$|^deci$|kdv|hazirlik suresi|sevkiyat suresi|"
    r"^quantity$|^price$|^adet$|paket ici adet|^packagecount$")


def _kolon_haritalari(sema):

    harf, etiket = {}, {}
    kazanan = {e: v["kazanan"] for e, v in (sema.get("ek", {}).get("yinelenenler") or {}).items()}
    for k in sema["kolonlar"]:
        harf[k["harf"].upper()] = k["no"]
        f = _s._fold(k["etiket"])
        if k["etiket"] in kazanan and kazanan[k["etiket"]] != k["no"]:
            continue
        etiket.setdefault(f, k["no"])
    return harf, etiket


def _kolon_anahtari(x, kolon_no_kumesi, harita=None):

    if isinstance(x, bool):
        return None
    if isinstance(x, int):
        return x if x in kolon_no_kumesi else None
    t = str(x).strip()
    if t.isdigit():
        n = int(t)
        return n if n in kolon_no_kumesi else None
    harf, etiket = harita if harita else ({}, {})
    f = _s._fold(t)
    if f in etiket:
        return etiket[f]
    if re.fullmatch(r"[A-Z]{1,3}", t) and t in harf:
        return harf[t]
    return None


def _metin_kolonu_mu(k, ek_metin):
    if k["no"] in ek_metin:
        return True
    f = _s._fold(k["etiket"])
    kod = _s._fold(k.get("kod") or "")
    api = _s._fold(k.get("api_anahtari") or "")
    return bool(_RE_METIN_KOLON.search(f) or (kod and _RE_METIN_KOLON.search(kod)) or (api and _RE_METIN_KOLON.search(api)))


def _sayi_metni(v) -> str:
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, (float, Decimal)):
        f = float(v)
        return str(int(f)) if f == int(f) and abs(f) < 1e15 else repr(f)
    return str(v)


def _sayiya_cevir(t: str):
    t = t.strip().replace(" ", "")
    if not _RE_SAYI.match(t):
        return None
    if "," in t and "." in t:
        return None
    t = t.replace(",", ".")
    f = float(t)
    return int(f) if "." not in t and abs(f) < 1e15 else f


class _ListeKapisi:


    def __init__(self, sema):
        self.sema = sema
        self._o = {}
        self.uyarilar = []

    def kume(self, kolon):
        no = kolon["no"]
        if no in self._o:
            return self._o[no]
        lst = kolon.get("liste")
        if lst is None and (kolon.get("liste_boyut") or 0) > 0 and kolon.get("liste_kaynak") not in (None, "formul"):
            try:
                lst = _s.liste_getir(self.sema, no)
            except (KeyError, OSError, zipfile.BadZipFile, ValueError) as e:
                lst = None
                self.uyarilar.append("'%s' izinli listesi okunamadı (%s): liste kapısı bu kolonda uygulanamadı" % (
                    kolon["etiket"], type(e).__name__))
        if not lst:
            self._o[no] = None
            return None
        ham = [str(x) for x in lst]
        self._o[no] = {"ham": set(ham), "fold": {_s._fold(x): x for x in ham}, "hepsi_sayi": all(_RE_SAYI.match(x) for x in ham)}
        return self._o[no]

    def uyum(self, kolon, deger_metni):

        k = self.kume(kolon)
        if k is None:
            return deger_metni, "serbest"
        if deger_metni in k["ham"]:
            return deger_metni, "tam"
        f = _s._fold(deger_metni)
        if f in k["fold"]:
            return k["fold"][f], "katlanmis"
        n = _sayiya_cevir(deger_metni)
        if n is not None:
            for x in k["ham"]:
                y = x[1:] if x.startswith("%") else x
                if _RE_SAYI.match(y) and _sayiya_cevir(y) == n:
                    return x, "sayisal"
        return None, "liste_disi"


def _sayfa_part_haritasi(zf: zipfile.ZipFile) -> dict:

    kok = ET.fromstring(zf.read("xl/workbook.xml"))
    ns = kok.tag[1:kok.tag.index("}")] if kok.tag.startswith("{") else ""
    rels = {}
    if "xl/_rels/workbook.xml.rels" in zf.namelist():
        for r in ET.fromstring(zf.read("xl/_rels/workbook.xml.rels")):
            rels[r.get("Id")] = r.get("Target") or ""
    out = {}
    for sh in kok.iter("{%s}sheet" % ns):
        rid = next((v for k, v in sh.attrib.items() if k.endswith("}id")), None)
        hedef = rels.get(rid, "")
        out[sh.get("name")] = hedef.lstrip("/") if hedef.startswith("/") else posixpath.normpath(posixpath.join("xl", hedef))
    return out


def _ust_extlst(xml: str):

    mk = re.match(r"\s*(?:<\?xml[^>]*\?>\s*)?(?:<!--.*?-->\s*)*<worksheet\b([^>]*)>", xml.lstrip("﻿"), re.S)
    nsler = dict(re.findall(r"xmlns:([\w.-]+)=\"([^\"]*)\"", mk.group(1))) if mk else {}
    i_bitis = xml.rfind("</worksheet>")
    if i_bitis < 0:
        return None, nsler
    derin, bas = 0, None
    son = None
    for m in re.finditer(r"<(/?)extLst\b[^>]*?(/?)>", xml):
        kapat, oz = m.group(1), m.group(2)
        if oz:
            continue
        if not kapat:
            if derin == 0:
                bas = m.end()
            derin += 1
        else:
            derin -= 1
            if derin == 0 and bas is not None:
                son = (bas, m.start(), m.end())
    if son is None:
        return None, nsler
    if xml[son[2]:i_bitis].strip() != "":
        return None, nsler
    icerik = xml[son[0]:son[1]]
    return (icerik if icerik.strip() else None), nsler


def _kopuk_vba_iliskisi_temizle(kaynak: Path, cikti: Path) -> bool:

    try:
        with zipfile.ZipFile(kaynak) as zk:
            if any(n.lower().endswith("vbaproject.bin") for n in zk.namelist()):
                return False
        with zipfile.ZipFile(cikti) as zc:
            if any(n.lower().endswith("vbaproject.bin") for n in zc.namelist()):
                return False
            rels = zc.read("xl/_rels/workbook.xml.rels").decode("utf-8")
            yeni = re.sub(r"<Relationship\b[^>]*vbaProject[^>]*/>", "", rels)
            if yeni == rels:
                return False
            gecici = cikti.with_name("~" + cikti.stem + ".vba" + cikti.suffix)
            with zipfile.ZipFile(gecici, "w", zipfile.ZIP_DEFLATED) as zo:
                for it in zc.infolist():
                    veri = zc.read(it.filename)
                    if it.filename == "xl/_rels/workbook.xml.rels":
                        veri = yeni.encode("utf-8")
                    zo.writestr(it, veri)
        os.replace(gecici, cikti)
        return True
    except (OSError, KeyError, zipfile.BadZipFile):
        return False


def _ext_enjekte(kaynak_yol: Path, yeni_yol: Path, hedef_yol: Path) -> dict:

    bilgi = {"enjekte_sayfa": [], "atlanan": []}
    with zipfile.ZipFile(kaynak_yol) as zk, zipfile.ZipFile(yeni_yol) as zy:
        pk, py = _sayfa_part_haritasi(zk), _sayfa_part_haritasi(zy)
        yamalar = {}
        for ad, part_k in pk.items():
            part_y = py.get(ad)
            if part_y is None:
                continue
            try:
                xml_k = zk.read(part_k).decode("utf-8-sig")
            except KeyError:
                continue
            if "<extLst" not in xml_k:
                continue
            icerik, kok_ns = _ust_extlst(xml_k)
            if not icerik:
                continue

            ext_listesi = re.findall(r"<ext\b.*?</ext>", icerik, re.S)
            if ext_listesi and "".join(ext_listesi).replace(" ", "") == icerik.replace(" ", "").strip():
                guvenli = [e for e in ext_listesi if not re.search(r"\sr:(?:id|embed|link|pict)=", e)]
                for e in ext_listesi:
                    if e not in guvenli:
                        u = re.search(r'uri="([^"]+)"', e)
                        bilgi["atlanan"].append("%s: %s" % (ad, u.group(1) if u else "?"))
                icerik = "".join(guvenli)
                if not icerik:
                    continue
            xml_y = zy.read(part_y).decode("utf-8")
            kullanilan = set(re.findall(r"</?([A-Za-z_][\w.-]*):[A-Za-z_]", icerik)) | \
                set(re.findall(r"\s([A-Za-z_][\w.-]*):[A-Za-z_][\w.-]*=", icerik))
            kullanilan.discard("xmlns")
            bildirilen = set(re.findall(r"xmlns:([\w.-]+)=", icerik))
            _, yeni_kok_ns = _ust_extlst(xml_y)
            eksik = {p: kok_ns[p] for p in kullanilan - bildirilen if p in kok_ns and p not in yeni_kok_ns}
            nsd = "".join(' xmlns:%s="%s"' % (p, u) for p, u in sorted(eksik.items()))
            if re.search(r"<extLst\b", xml_y) and _ust_extlst(xml_y)[0] is not None:
                i = xml_y.rfind("</extLst>")
                yeni = xml_y[:i] + icerik + xml_y[i:]
            else:
                i = xml_y.rfind("</worksheet>")
                yeni = xml_y[:i] + "<extLst%s>%s</extLst>" % (nsd, icerik) + xml_y[i:]
            ET.fromstring(yeni.encode("utf-8"))
            yamalar[part_y] = yeni.encode("utf-8")
            bilgi["enjekte_sayfa"].append(ad)
        tmp = str(hedef_yol) + ".enj"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zo:
            for item in zy.infolist():
                veri = yamalar.get(item.filename)
                if veri is None:
                    veri = zy.read(item.filename)
                zo.writestr(item.filename, veri)
    os.replace(tmp, hedef_yol)
    return bilgi


def _deger_say(xl, part):

    veri = xl.z.read(part)
    kaba = veri.count(b"<v>") + veri.count(b"<is>")
    if kaba > 150000:
        return kaba - veri.count(b"<is><t></t></is>") - veri.count(b"<is><t/></is>"), False
    ham = list(xl._satirlar_ham(part))
    idx = {int(v) for _r, hs in ham for (_c, t, v, _s) in hs if t == "s" and v is not None}
    sst = xl._sst_coz(idx) if idx else {}
    n = 0
    for _r, hs in ham:
        for _c, t, v, _s in hs:
            dolu = (sst.get(int(v)) not in (None, "")) if t == "s" and v is not None else (v is not None and v != "")
            n += 1 if dolu else 0
    return n, True


def yapi_dogrula(sablon, cikti) -> dict:

    sema = sablon if isinstance(sablon, dict) else None
    kaynak = sema["dosya"] if sema else str(sablon)
    uy, bilgi = [], []
    ayr = {"dv": {}, "cf": {}}
    with _s._Xlsx(kaynak) as a, _s._Xlsx(cikti) as b:
        sa, sb = a.sayfalar, b.sayfalar
        na, nb = [x["ad"] for x in sa], [x["ad"] for x in sb]
        if na != nb:
            uy.append("sayfa listesi farklı: eksik=%s fazla=%s" % ([x for x in na if x not in nb], [x for x in nb if x not in na]))
        ortak = [x for x in na if x in nb]
        ust = None
        veri_sayfa = None
        if sema:
            ust = min([sema["veri_satiri"]] + list(sema.get("ornek_satirlari") or []))
            veri_sayfa = sema["sayfa"]
        temizlenen = set((sema or {}).get("ek", {}).get("ornek_sayfalar", {}).keys()) if sema else set()
        for ad in ortak:
            ha, hb = a.sayfa_bul(ad), b.sayfa_bul(ad)
            if ha["durum"] != hb["durum"]:
                uy.append("sayfa görünürlüğü değişti: %s %s -> %s" % (ad, ha["durum"], hb["durum"]))

            son = (ust - 1) if (ad == veri_sayfa and ust) else 1
            if ad in temizlenen:
                son = 1
            ra = {r: {c: v[0] for c, v in d.items() if _s._m(v[0]) != ""} for r, d in a.satir_oku(ha["part"], 1, son)}
            rb = {r: {c: v[0] for c, v in d.items() if _s._m(v[0]) != ""} for r, d in b.satir_oku(hb["part"], 1, son)}
            ra = {r: d for r, d in ra.items() if d}
            rb = {r: d for r, d in rb.items() if d}
            if ra != rb:
                farkli = sorted({(r, c) for r in set(ra) | set(rb) for c in set(ra.get(r, {})) | set(rb.get(r, {}))
                                 if ra.get(r, {}).get(c) != rb.get(r, {}).get(c)})
                uy.append("başlık hücreleri farklı (%s): %s" % (ad, ", ".join("%s%d" % (_s._harf(c), r) for r, c in farkli[:8])))

            da, db = _s._dv_ayikla(a.kuyruk(ha["part"])), _s._dv_ayikla(b.kuyruk(hb["part"]))
            ca = (sum(1 for d in da if d["kaynak"] == "dv"), sum(1 for d in da if d["kaynak"] == "dv_x14"))
            cb = (sum(1 for d in db if d["kaynak"] == "dv"), sum(1 for d in db if d["kaynak"] == "dv_x14"))
            ayr["dv"][ad] = {"sablon": ca, "cikti": cb}
            if ca != cb:
                uy.append("veri doğrulama sayısı farklı (%s): şablon std/x14=%s çıktı=%s" % (ad, ca, cb))
            fa, fb = a.cf_say(ha["part"]), b.cf_say(hb["part"])
            ayr["cf"][ad] = {"sablon": fa, "cikti": fb}
            if fa != fb:
                uy.append("koşullu biçimlendirme kuralı sayısı farklı (%s): şablon std/x14=%s çıktı=%s" % (ad, fa, fb))

            if ad != veri_sayfa and ad not in temizlenen:
                (la, ka), (lb, kb) = _deger_say(a, ha["part"]), _deger_say(b, hb["part"])
                if la != lb:
                    kucuk = (not (ka and kb)) and abs(la - lb) <= max(5, 0.02 * max(la, lb))
                    (bilgi if kucuk else uy).append("sayfadaki dolu hücre sayısı farklı (%s): %d -> %d%s" % (
                        ad, la, lb, "" if ka and kb else " (yaklaşık sayım)"))
        aa = {k: v for k, v in a.adlar.items()}
        bb = {k: v for k, v in b.adlar.items()}
        if set(aa) != set(bb):
            uy.append("tanımlı adlar farklı: eksik=%d fazla=%d (örn. %s)" % (
                len(set(aa) - set(bb)), len(set(bb) - set(aa)), ", ".join(sorted(set(aa) ^ set(bb))[:4])))
        ayr["adlar"] = {"sablon": len(aa), "cikti": len(bb)}

        pa = {i.filename for i in a.z.infolist()}
        pb = {i.filename for i in b.z.infolist()}

        def tur_say(adlar, onek):
            return sum(1 for x in adlar if x.startswith(onek))
        dusen = sorted(x for x in pa - pb if not x.endswith("/") and x != "xl/sharedStrings.xml"
                       and not x.startswith(("xl/media/", "xl/drawings/", "xl/worksheets/sheet")) and "_rels/" not in x)
        if dusen:
            bilgi.append("çıktıda olmayan paket parçaları (%d): %s" % (len(dusen), ", ".join(dusen[:6])))
        ma, mb = tur_say(pa, "xl/media/"), tur_say(pb, "xl/media/")
        da_, db_ = tur_say(pa, "xl/drawings/"), tur_say(pb, "xl/drawings/")
        if mb < ma:
            bilgi.append("gömülü görsel parça sayısı azaldı: %d -> %d (yardım/kılavuz sayfası resimleri; yüklemeyi etkilemez)" % (ma, mb))
        if db_ < da_:
            bilgi.append("çizim parçası sayısı azaldı: %d -> %d" % (da_, db_))
        ayr["dusen_parcalar"] = dusen
        ayr["gorsel_parca"] = {"sablon": ma, "cikti": mb}
    return {"tamam": not uy, "uyarilar": uy, "bilgi": bilgi, "ayrintilar": ayr}


def _veri_kirp(kaynak: Path, sayfa_adi: str, bas_satir: int, hedef: Path, esik_bayt: int = 1_500_000):

    with zipfile.ZipFile(kaynak) as z:
        part = _sayfa_part_haritasi(z).get(sayfa_adi)
        if part is None or z.getinfo(part).file_size < esik_bayt:
            return None
        xml = z.read(part).decode("utf-8")
        i_bit = xml.find("</sheetData>")
        kesim = None
        for m in re.finditer(r'<row\b[^>]*?\br="(\d+)"', xml):
            if int(m.group(1)) >= bas_satir:
                kesim = m.start()
                break
        if kesim is None or i_bit < 0 or kesim > i_bit:
            return None
        yeni = xml[:kesim] + xml[i_bit:]
        with zipfile.ZipFile(hedef, "w", zipfile.ZIP_DEFLATED) as zo:
            for item in z.infolist():
                zo.writestr(item.filename, yeni.encode("utf-8") if item.filename == part else z.read(item.filename))
    return hedef


def _icinde(yol: Path, kok: Path) -> bool:
    try:
        Path(yol).resolve().relative_to(Path(kok).resolve())
        return True
    except ValueError:
        return False


def yaz(sema, satirlar, cikti_yolu, secenek=None) -> dict:

    t0 = time.time()
    sec = dict(secenek or {})
    kaynak = Path(sema["dosya"])
    cikti = Path(cikti_yolu)
    if not kaynak.is_file():
        raise FileNotFoundError("şablon yok: %s" % kaynak)
    if cikti.resolve() == kaynak.resolve():
        raise ValueError("çıktı yolu şablonun kendisi olamaz: %s" % cikti)
    if _icinde(cikti, _s.SABLON_KOK):
        raise ValueError("şablon klasörüne yazılamaz: %s" % cikti)
    if cikti.suffix.lower() != kaynak.suffix.lower():
        raise ValueError("çıktı uzantısı şablonla aynı olmalı (%s): %s" % (kaynak.suffix, cikti.name))
    st0 = (kaynak.stat().st_size, kaynak.stat().st_mtime_ns)
    uyarilar = []
    cikti.parent.mkdir(parents=True, exist_ok=True)

    kolonlar = {k["no"]: k for k in sema["kolonlar"]}
    harita = _kolon_haritalari(sema)
    veri = int(sec.get("veri_satiri") or sema["veri_satiri"])
    ornek = [r for r in (sema.get("ornek_satirlari") or [])]
    temizle_bas = min([veri] + ornek)
    ek_metin = {int(x) for x in sec.get("metin_kolonlari", [])}
    liste_disi = sec.get("liste_disi", "atla")
    if liste_disi not in ("atla", "yaz"):
        raise ValueError("secenek['liste_disi'] 'atla' ya da 'yaz' olmalı")
    od = {int(k): v for k, v in (sema.get("onceden_dolu") or {}).items()} if sec.get("onceden_dolu_tasi", True) else {}

    kirpik = cikti.with_name("~" + cikti.stem + ".kirp" + cikti.suffix)
    try:
        yukle = _veri_kirp(kaynak, sema["sayfa"], temizle_bas, kirpik) or kaynak
    except (OSError, KeyError, zipfile.BadZipFile, UnicodeDecodeError) as e:
        yukle = kaynak
        uyarilar.append("veri sayfası kırpılamadı (%s); tam yükleme" % type(e).__name__)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            wb = openpyxl.load_workbook(yukle, keep_vba=kaynak.suffix.lower() == ".xlsm")
    finally:
        if yukle != kaynak and kirpik.exists():
            try:
                kirpik.unlink()
            except OSError:
                uyarilar.append("geçici dosya silinemedi: %s" % kirpik.name)
    if sema["sayfa"] not in wb.sheetnames:
        raise ValueError("sayfa yok: %r (var: %s)" % (sema["sayfa"], wb.sheetnames))
    ws = wb[sema["sayfa"]]


    if ws.max_row >= temizle_bas:
        ws.delete_rows(temizle_bas, ws.max_row - temizle_bas + 1)
    for ad in (sema.get("ek", {}).get("ornek_sayfalar") or {}):
        if ad in wb.sheetnames and wb[ad].max_row >= 2:
            wb[ad].delete_rows(2, wb[ad].max_row - 1)

    kapi = _ListeKapisi(sema)
    zorunlular = [k for k in sema["kolonlar"] if k.get("zorunlu") and k.get("uygulanabilir") is not False]
    bos_zorunlu = []

    satirlar = list(satirlar)
    bos_sabit = not satirlar and bool(od)
    if bos_sabit:
        satirlar = [{}]
    yazilan, sayim = 0, {"hucre": 0, "liste_disi": 0, "uygulanamaz": 0, "bilinmeyen_kolon": 0, "kesilen": 0,
                         "temizlenen_karakter": 0, "katlanmis": 0}
    for i, satir in enumerate(satirlar):
        r = veri + i
        kayit = {}
        for ham_k, deger in (satir or {}).items():
            no = _kolon_anahtari(ham_k, kolonlar, harita)
            if no is None:
                sayim["bilinmeyen_kolon"] += 1
                uyarilar.append("satır %d: bilinmeyen kolon %r atlandı" % (i + 1, ham_k))
                continue
            if deger is None:
                continue
            kayit[no] = deger


        sabit = set()
        yazildi = set()
        for no, v in od.items():
            if no not in kolonlar:
                continue
            if no not in kayit:
                kayit[no] = v
                sabit.add(no)
            elif _s._m(kayit[no]) != _s._m(v):
                uyarilar.append("satır %d: '%s' = %r şablonun sabit değerinden (%r) farklı" % (
                    i + 1, kolonlar[no]["etiket"], kayit[no], v))
        for no, deger in sorted(kayit.items()):
            k = kolonlar[no]
            if no in sabit:
                c = ws.cell(row=r, column=no)
                c.value = deger
                if isinstance(deger, str):
                    c.data_type = "s"
                sayim["hucre"] += 1
                yazildi.add(no)
                continue
            if k.get("uygulanabilir") is False:
                sayim["uygulanamaz"] += 1
                uyarilar.append("satır %d: '%s' bu kategoride uygulanamaz (NA); atlandı" % (i + 1, k["etiket"]))
                continue
            metin_kolon = _metin_kolonu_mu(k, ek_metin)
            v = deger
            if isinstance(v, str):
                temiz = ILLEGAL_CHARACTERS_RE.sub("", v)
                if temiz != v:
                    sayim["temizlenen_karakter"] += 1
                    uyarilar.append("satır %d: '%s' içindeki geçersiz karakterler atıldı" % (i + 1, k["etiket"]))
                v = temiz.strip()
                if v == "":
                    continue
            if isinstance(v, (int, float, Decimal)) and not isinstance(v, bool):
                vm = _sayi_metni(v)
            else:
                vm = v if isinstance(v, str) else None

            if vm is not None:
                kanon, tur = kapi.uyum(k, vm)
                if tur == "liste_disi":
                    sayim["liste_disi"] += 1
                    uyarilar.append("satır %d: '%s' = %r izinli listede yok%s" % (
                        i + 1, k["etiket"], vm[:60], "; atlandı" if liste_disi == "atla" else "; yine de yazıldı"))
                    if liste_disi == "atla":
                        continue
                elif tur in ("katlanmis", "sayisal") and kanon != vm:
                    sayim["katlanmis"] += 1
                    v = vm = kanon

            hucre_degeri = v
            if metin_kolon:
                hucre_degeri = _sayi_metni(v) if not isinstance(v, str) else v
            elif isinstance(v, str):
                kume = kapi.kume(k)
                if kume and kume["hepsi_sayi"] and v in kume["ham"]:
                    n = _sayiya_cevir(v)
                    if n is not None and _sayi_metni(n) == v:
                        hucre_degeri = n
                elif (k.get("veri_tipi") in ("decimal", "whole") or _RE_SAYISAL_ETIKET.search(_s._fold(k["etiket"]))
                      or _RE_SAYISAL_ETIKET.search(_s._fold(k.get("kod") or ""))) and _RE_SAYI.match(v.strip()):
                    n = _sayiya_cevir(v)
                    if n is not None:
                        hucre_degeri = n
            if isinstance(hucre_degeri, str) and len(hucre_degeri) > _MAKS_METIN:
                hucre_degeri = hucre_degeri[:_MAKS_METIN]
                sayim["kesilen"] += 1
                uyarilar.append("satır %d: '%s' %d karaktere kesildi (Excel sınırı)" % (i + 1, k["etiket"], _MAKS_METIN))
            c = ws.cell(row=r, column=no)
            c.value = hucre_degeri
            if isinstance(hucre_degeri, str):
                c.data_type = "s"
                if metin_kolon:
                    c.number_format = "@"
            sayim["hucre"] += 1
            yazildi.add(no)
        if not bos_sabit:
            bos_zorunlu.extend((i + 1, k["no"], k["etiket"]) for k in zorunlular if k["no"] not in yazildi)
        yazilan += 0 if bos_sabit else 1

    uyarilar.extend(kapi.uyarilar)


    ara = cikti.with_name("~" + cikti.stem + ".yaz" + cikti.suffix)
    try:
        wb.save(ara)
        wb.close()
        enj = _ext_enjekte(kaynak, ara, cikti)
        if cikti.suffix.lower() == ".xlsm" and _kopuk_vba_iliskisi_temizle(kaynak, cikti):
            uyarilar.append("kopuk vbaProject ilişkisi kaldırıldı (kaynakta makro yok)")
    finally:
        try:
            if ara.exists():
                ara.unlink()
        except OSError:
            uyarilar.append("geçici dosya silinemedi: %s" % ara.name)
    for a in enj.get("atlanan", []):
        uyarilar.append("extLst bloğu geri enjekte edilemedi (ilişki kimliği içeriyor): %s" % a)
    if enj.get("enjekte_sayfa"):
        uyarilar_bilgi = "x14 blokları geri enjekte edildi: %s" % ", ".join(enj["enjekte_sayfa"])
    else:
        uyarilar_bilgi = None


    acilir = True
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            if sec.get("tam_dogrulama"):
                w2 = openpyxl.load_workbook(cikti, keep_vba=cikti.suffix.lower() == ".xlsm")
            else:
                w2 = openpyxl.load_workbook(cikti, read_only=True, keep_vba=cikti.suffix.lower() == ".xlsm")
            ok = sema["sayfa"] in w2.sheetnames
            w2.close()
        if not ok:
            acilir = False
            uyarilar.append("çıktı açıldı ama veri sayfası yok")
    except Exception as e:
        acilir = False
        uyarilar.append("ÇIKTI AÇILAMADI: %s: %s" % (type(e).__name__, str(e)[:160]))

    dog = yapi_dogrula(sema, cikti)
    for u in dog["uyarilar"]:
        uyarilar.append("yapı: " + u)
    st1 = (kaynak.stat().st_size, kaynak.stat().st_mtime_ns)
    return {
        "yazilan_satir": yazilan, "cikti": str(cikti), "uyarilar": uyarilar,
        "dogrulama": {"yapi_tamam": dog["tamam"], "acilir": acilir, "uyarilar": dog["uyarilar"], "bilgi": dog["bilgi"],
                      "ayrintilar": dog["ayrintilar"], "enjekte": enj.get("enjekte_sayfa", []), "sayim": sayim,
                      "not": uyarilar_bilgi, "bos_zorunlu_sayisi": len(bos_zorunlu),
                      "bos_zorunlu": [{"satir": r_, "kolon": n_, "etiket": e_} for r_, n_, e_ in bos_zorunlu[:200]]},
        "kaynak_degismedi": st0 == st1, "sure_sn": round(time.time() - t0, 2),
    }
