from __future__ import annotations

import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
TASARIM = ROOT / "design" / "etiket_tasarim.pdf"
FONTS = ROOT / "data" / "fonts"
CIKTI = ROOT / "data" / "etiketler"
CIKTI.mkdir(parents=True, exist_ok=True)


C128 = ['212222','222122','222221','121223','121322','131222','122213','122312','132212','221213',
        '221312','231212','112232','122132','122231','113222','123122','123221','223211','221132',
        '221231','213212','223112','312131','311222','321122','321221','312212','322112','322211',
        '212123','212321','232121','111323','131123','131321','112313','132113','132311','211313',
        '231113','231311','112133','112331','132131','113123','113321','133121','313121','211331',
        '231131','213113','213311','213131','311123','311321','331121','312113','312311','332111',
        '314111','221411','431111','111224','111422','121124','121421','141122','141221','112214',
        '112412','122114','122411','142112','142211','241211','221114','413111','241112','134111',
        '111242','121142','121241','114212','124112','124211','411212','421112','421211','212141',
        '214121','412121','111143','111341','131141','114113','114311','411113','411311','113141',
        '114131','311141','411131','211412','211214','211232','2331112']


def _code128_dizi(metin: str) -> list[int]:
    dizi = [104] + [ord(h) - 32 for h in metin]
    c = 104
    for i, v in enumerate(dizi[1:]):
        c += v * (i + 1)
    dizi += [c % 103, 106]
    return dizi


def etiket_damgala(siparis: dict) -> Path:

    doc = pymupdf.open(TASARIM)
    s = doc[0]
    f_reg = str(FONTS / "rubik-400.ttf")
    f_med = str(FONTS / "rubik-500.ttf")
    f_bold = str(FONTS / "rubik-700.ttf")
    f_mono = str(FONTS / "consola.ttf")
    siyah = (0, 0, 0)

    no = str(siparis.get("no", ""))
    ad = str(siparis.get("teslimatAd") or siparis.get("musteri") or "")
    ilce = str(siparis.get("teslimatIlce") or "")
    sehir = str(siparis.get("teslimatSehir") or "")
    ilce_sehir = f"{ilce}/{sehir}" if ilce and sehir else ""
    adres = str(siparis.get("teslimatAdres") or siparis.get("adres") or "")
    if ilce_sehir and adres.endswith(ilce_sehir):
        adres = adres[: -len(ilce_sehir)].strip()
    takip = str(siparis.get("takip") or "")


    s.insert_text((112, 242.5), no, fontsize=10.5, fontfile=f_reg, color=siyah)
    s.insert_text((112, 264.3), ad, fontsize=10.5, fontfile=f_reg, color=siyah)

    r = pymupdf.Rect(112, 282, 284, 350)
    s.insert_textbox(r, adres, fontsize=10.5, fontfile=f_reg, color=siyah, lineheight=1.32)

    satir = max(1, int(len(adres) / 26) + 1)
    y_ilce = 286 + satir * 14
    s.insert_text((112, y_ilce), ilce_sehir, fontsize=10.5, fontfile=f_bold, color=siyah)


    if takip:
        dizi = _code128_dizi(takip)
        modul_sayisi = sum(int(h) for h in "".join(C128[v] for v in dizi)) // 1

        toplam = (len(dizi) - 1) * 11 + 13
        genis = 236.0
        mod = genis / toplam
        x0 = 316.5 + (244.0 - genis) / 2
        y0, yuk = 240.0, 74.0
        x = x0
        sekil = s.new_shape()
        for v in dizi:
            pat = C128[v]
            for i, h in enumerate(pat):
                g = int(h) * mod
                if i % 2 == 0:
                    sekil.draw_rect(pymupdf.Rect(x, y0, x + g, y0 + yuk))
                x += g
        sekil.finish(fill=siyah, color=None)
        sekil.commit()

        genis_metin = pymupdf.get_text_length(takip, fontname="cour", fontsize=13)
        s.insert_text((x0 + (genis - genis_metin) / 2, y0 + yuk + 16), takip,
                      fontsize=13, fontfile=f_mono, color=siyah)


    satirlar = siparis.get("satirlar") or []
    taban_y = 440.0
    for i, l in enumerate(satirlar):
        y = taban_y + i * 46
        urun = str(l.get("urun") or "").replace(", one size", "").strip()
        s.insert_text((49, y + 6), str(i + 1), fontsize=10.5, fontfile=f_bold, color=siyah)
        s.insert_text((96.8, y + 6), urun[:52], fontsize=9, fontfile=f_bold, color=siyah)

        if i > 0:
            for etiket, ex in [("Adet", 96.8), ("Renk", 186.8), ("Beden", 276.8),
                               ("Barkod", 366.8), ("Stok Kodu", 456.8)]:
                s.insert_text((ex, y + 18), etiket, fontsize=9, fontfile=f_reg, color=siyah)

        for deger, ex in [(f"{l.get('adet') or 1} Adet", 96.8), ("-", 186.8),
                          ("Tek Ebat", 276.8), (str(l.get("barkod") or ""), 366.8),
                          ("merchantSku", 456.8)]:
            s.insert_text((ex, y + 32), deger, fontsize=9, fontfile=f_med, color=siyah)

    hedef = CIKTI / f"{no}.pdf"
    doc.save(hedef)
    doc.close()
    return hedef
