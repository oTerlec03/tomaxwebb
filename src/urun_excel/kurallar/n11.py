import re

from . import _uyari


_FOLD = str.maketrans({"ı": "i", "ş": "s", "ğ": "g", "ü": "u", "ö": "o", "ç": "c", "â": "a", "î": "i", "û": "u"})


def fold(s):

    return str(s if s is not None else "").replace("İ", "i").replace("I", "ı").lower().translate(_FOLD)


def _lbl(s):
    return re.sub(r"\s+", " ", fold(s)).strip()


def _num(x):

    v = float(str(x).replace(",", "."))
    return int(v) if v == int(v) else v


def _opt(val, sec):

    if val is None:
        return None
    s = str(val)
    if not sec:
        return s
    for o in sec:
        if o == s:
            return o
    f = fold(s)
    for o in sec:
        if fold(o) == f:
            return o
    return None


def _first(cands, sec):
    for c in cands:
        h = _opt(c, sec)
        if h is not None:
            return h
    return None


def _mget(ms, *names):
    if not ms:
        return None
    for n in names:
        v = ms.get(n)
        if v not in (None, ""):
            return v
    fl = {fold(n) for n in names}
    for k, v in ms.items():
        if fold(k).strip() in fl and v not in (None, ""):
            return v
    return None


def strip_html(s):
    s = re.sub(r"<br\s*/?>", "\n", str(s or ""), flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"[ \t]+", " ", s).strip()


KATEGORI_ID = {
    "anahtarlar": "1001609", "matkap uclari": "1160151", "lokma takimlari": "1001620", "tornavida": "1001630",
    "vidalama uclari": "1160152", "delik acma testereleri": "1160176", "zimpara": "1001679", "zimparas": "1001679",
    "ege seti": "1001613", "iskence": "1001637", "pense": "1001624", "kesici makaslar": "1001618",
    "yan keski & yassi keski": "1001631", "civi & zimba cakma": "1001680", "kesici diskler": "1160160",
    "takim cantasi & hizmet dolaplari": "1001734", "kargaburun": "1001616", "balta & cekic": "1001610",
    "diger olcum cihazlari": "1181247", "iskarpela": "1001636", "dubel": "1003492", "maket bicagi": "1001621",
    "kerpeten": "1001617", "su terazisi": "1181223", "kablo bagları": "1129115", "kablo baglari": "1129115",
    "daire testere bicaklari": "1160175", "bantlar & kesiciler": "1001073", "dekupaj testere bicaklari": "1160174",
    "hizli yapistirici": "1152102", "mandren": "1160157", "matkap aparatlari / mandrenler": "1160157",
    "silikon tabancasi": "1001628", "testere": "1001629", "freze uclari": "1160165", "taslama diskleri": "1160161",
    "diger el aletleri": "1001612", "fener & kafa lambasi": "1003309", "budama makasi": "1001539",
    "budama  makasi": "1001539", "gonye": "1181209", "kaydirmaz bant": "1152113", "rendeler": "1001626",
    "maskeleme bandi": "1115107", "elmas testereler": "1160177", "diger hirdavat urunleri": "1001699",
    "budama testeresi": "1001538", "budama  testeresi": "1001538", "asma kilit": "1240200",
    "cift tarafli bant": "1152114", "gres pompasi": "1231201", "havali aletler": "1001663", "percin": "1001625",
    "seyyar uzatma kablosu": "1222204", "hortum & toplama": "1001583", "mikrometre": "1181222",
    "panter testere bicaklari": "1160159", "fren bakim spreyleri": "1002860", "kumpaslar": "1181210",

    "firca ve rulolar": "1001606", "firca, rulo, aksesuar": "1001606",
}
_ID_BY_ID = {v for v in KATEGORI_ID.values()}


SABLON_ADLARI = {
    "1001073": "Bantlar & Kesiciler", "1001538": "Budama Testeresi", "1001539": "Budama Makası", "1001583": "Hortum & Toplama",
    "1001606": "Fırça, Rulo, Aksesuar", "1001609": "Anahtarlar", "1001610": "Balta & Çekiç", "1001612": "Diğer El Aletleri",
    "1001613": "Eğe Seti", "1001616": "Kargaburun", "1001617": "Kerpeten", "1001618": "Kesici Makaslar",
    "1001620": "Lokma Takımları", "1001621": "Maket Bıçağı", "1001624": "Pense", "1001625": "Perçin", "1001626": "Rendeler",
    "1001628": "Silikon Tabancası", "1001629": "Testere", "1001630": "Tornavida", "1001631": "Yan Keski & Yassı Keski",
    "1001636": "İskarpela", "1001637": "İşkence", "1001663": "Havalı Aletler", "1001679": "Zımparas",
    "1001680": "Çivi & Zımba Çakma", "1001699": "Diğer Hırdavat Ürünleri", "1001734": "Takım Çantası & Hizmet Dolapları",
    "1002860": "Fren Bakım Spreyleri", "1003309": "Fener & Kafa Lambası", "1003492": "Dübel", "1115107": "Maskeleme Bandı",
    "1129115": "Kablo Bağları", "1152102": "Hızlı Yapıştırıcı", "1152113": "Kaydırmaz Bant", "1152114": "Çift Taraflı Bant",
    "1160151": "Matkap Uçları", "1160152": "Vidalama Uçları", "1160157": "Mandren", "1160159": "Panter Testere Bıçakları",
    "1160160": "Kesici Diskler", "1160161": "Taşlama Diskleri", "1160165": "Freze Uçları", "1160174": "Dekupaj Testere Bıçakları",
    "1160175": "Daire Testere Bıçakları", "1160176": "Delik Açma Testereleri", "1160177": "Elmas Testereler", "1181209": "Gönye",
    "1181210": "Kumpaslar", "1181222": "Mikrometre", "1181223": "Su Terazisi", "1181247": "Diğer Ölçüm Cihazları",
    "1222204": "Seyyar Uzatma Kablosu", "1231201": "Gres Pompası", "1240200": "Asma Kilit",
}


def _slug_anahtari(s):

    return re.sub(r"[^a-z0-9]+", "-", fold(s)).strip("-")


_SLUG_ID = {}
for _kid, _ad in SABLON_ADLARI.items():
    _SLUG_ID[_slug_anahtari(_ad)] = _kid
for _ad, _kid in KATEGORI_ID.items():
    _SLUG_ID.setdefault(_slug_anahtari(_ad), _kid)


def kategori_id(kategori):

    if kategori is None:
        return None
    s = str(kategori).strip()
    m = re.match(r"^(\d{6,7})", s)
    if m:
        return m.group(1)
    bulunan = KATEGORI_ID.get(fold(s).replace("  ", " ").strip()) or KATEGORI_ID.get(fold(s))
    return bulunan or _SLUG_ID.get(_slug_anahtari(s))


_KAT_TOK_RAW = """08x09 1001620 2 1.00
0x24tx20 1160175 3 1.00
0x40tx20 1160175 3 1.00
1000v_ara 1001637 2 1.00
1000v_izole 1001630 23 0.96
1000v_kose 1001609 12 1.00
100x50xm14 1160160 2 1.00
100x50xm14_konik 1160160 2 1.00
10x11 1001609 9 0.89
10x12 1001609 5 1.00
10x13 1001609 3 1.00
10x160 1160151 2 1.00
10x210 1160151 2 1.00
118r 1181247 2 1.00
118r_seviye 1181247 2 1.00
11x13 1001609 4 1.00
11x14 1001609 2 1.00
11x160 1160151 2 1.00
11x210 1160151 2 1.00
125x50xm14 1160160 2 1.00
125x50xm14_konik 1160160 2 1.00
12x12 1001637 3 1.00
12x12_cektirme 1001637 3 1.00
12x13 1001609 7 0.86
12x14 1001609 4 1.00
12x160 1160151 2 1.00
12x210 1160151 2 1.00
13x15 1001609 3 1.00
13x17 1001609 4 1.00
14x17 1001609 4 1.00
14x210 1160151 2 1.00
16x1 1001609 5 1.00
16x15 1001637 4 1.00
16x15_20x15 1001637 3 1.00
16x16 1001637 4 1.00
16x18 1001609 2 1.00
16x1_sae 1001609 4 1.00
16x210 1160151 2 1.00
16x3 1001609 2 1.00
16x5 1001609 2 1.00
16x7 1001609 3 1.00
16x7_sae 1001609 2 1.00
170mm 1160176 2 1.00
17x19 1001609 6 1.00
180x100 1001679 2 1.00
180x120 1001679 2 1.00
180x16 1001679 2 1.00
180x2 1160175 2 1.00
180x24 1001679 2 1.00
180x40 1001679 2 1.00
180x50 1001679 2 1.00
180x60 1001679 2 1.00
180x80 1001679 2 1.00
185x2 1160175 3 1.00
18x400 1160151 2 1.00
18x600 1160151 3 1.00
190x300 1001734 2 1.00
190x420 1001734 2 1.00
19x22 1001609 5 1.00
19x24 1001609 2 1.00
1x25 1160152 2 1.00
1x50 1160152 3 1.00
20x13 1001637 4 1.00
20x13_cektirme 1001637 2 1.00
20x15 1001637 4 1.00
20x22 1001609 7 0.86
22x22 1001637 2 1.00
22x24 1001609 5 1.00
22x24_kisa 1001609 2 1.00
23x20 1001637 4 1.00
24x27 1001609 6 1.00
24x27_kisa 1001609 2 1.00
24x27_uzun 1001609 2 1.00
24x30 1001609 3 1.00
250x3 1160175 3 1.00
25x28 1001609 8 0.88
27x29 1001609 2 1.00
27x30 1001609 5 1.00
27x30_kisa 1001609 2 1.00
27x30_uzun 1001609 2 1.00
27x32 1001609 8 0.88
27x32_uzun 1001609 2 1.00
2x20 1160157 2 1.00
2x20_unf 1160157 2 1.00
2x25 1160152 2 1.00
2x48tx30 1160175 2 1.00
2x50 1160152 2 1.00
2x60 1001630 3 1.00
2x60tx30 1160175 2 1.00
2x9 1001609 2 1.00
300x3 1160175 3 1.00
30x32 1001609 5 1.00
30x32_uzun 1001609 2 1.00
30x36 1001609 2 1.00
32mm 1001609 2 1.00
32x36 1001609 2 1.00
34x36 1001609 3 1.00
350x3 1001618 2 1.00
35x20_52x20 1001637 2 1.00
36x41 1001609 2 1.00
371c 1160151 9 1.00
3x100_duz 1001630 2 1.00
3x120 1160152 2 1.00
3x130 1160152 2 1.00
3x150 1129115 2 1.00
3x200 1129115 2 1.00
3x25 1160152 2 1.00
3x50 1160152 2 1.00
3x60 1001630 14 0.93
3x60_yildiz 1001630 7 1.00
3x80 1001630 6 1.00
3x80_duz 1001630 5 1.00
41x46 1001609 2 1.00
46x50 1001609 2 1.00
4m 1160152 2 1.00
4x100 1001630 7 1.00
4x100_duz 1001630 7 1.00
4x150_duz 1001630 2 1.00
4x200 1129115 2 1.00
4x25 1001609 2 1.00
4x250 1129115 2 1.00
4x5 1001609 3 1.00
4x80 1001630 7 1.00
4x80_duz 1001630 4 1.00
4x80_yildiz 1001630 2 1.00
5mm 1001609 2 1.00
5x100_duz 1001630 4 1.00
5x125 1001630 7 1.00
5x125_duz 1001630 7 1.00
5x150_duz 1001630 4 1.00
5x160 1160151 3 1.00
5x210 1160151 3 1.00
5x25_duz 1001630 2 1.00
5x260 1160151 2 1.00
5x40 1001630 3 1.00
5x400 1129115 2 1.00
5x40_duz 1001630 2 1.00
5x5 1160174 11 1.00
5x60 1001630 8 1.00
5x75_duz 1001630 2 1.00
5x80 1001630 9 1.00
5x80_duz 1001630 2 1.00
5x80_yildiz 1001630 6 1.00
6x100 1001630 8 1.00
6x100_duz 1001630 3 1.00
6x100_yildiz 1001630 5 1.00
6x125 1001630 3 1.00
6x125_duz 1001630 3 1.00
6x150 1001630 4 1.00
6x150_duz 1001630 3 1.00
6x210 1160151 2 1.00
6x24tx20 1160175 2 1.00
6x4 1001637 2 1.00
6x6 1001637 3 1.00
6x60 1001630 2 1.00
6x7 1001609 5 1.00
6x80 1001630 3 1.00
7x125 1001630 2 1.00
7x125_duz 1001630 2 1.00
7x150 1001630 3 1.00
7x150_duz 1001630 3 1.00
7x160 1160151 2 1.00
7x210 1160151 2 1.00
8x150 1001630 5 1.00
8x150_duz 1001630 2 1.00
8x150_yildiz 1001630 3 1.00
8x160 1160151 2 1.00
8x175 1001630 3 1.00
8x175_duz 1001630 3 1.00
8x210 1160151 2 1.00
8x24 1160157 2 1.00
8x24_unf 1160157 2 1.00
8x24tx20 1160175 3 1.00
8x300 1129115 2 1.00
8x400 1129115 2 1.00
8x500 1129115 2 1.00
8x8 1001637 7 1.00
8x8_iki 1001637 2 1.00
8x8_uc 1001637 2 1.00
8x9 1001609 5 1.00
9x160 1160151 2 1.00
9x200 1001630 2 1.00
9x200_duz 1001630 2 1.00
9x210 1160151 2 1.00
acma 1160176 3 1.00
acma_drenaj 1160176 3 1.00
adaptor_4m 1160152 2 1.00
adaptorlu 1160176 16 0.88
adaptoru_ekstra 1160152 3 1.00
agac_daire 1160175 2 1.00
agac_delme 1160151 7 1.00
agac_torpu 1001613 8 1.00
agiz 1001609 143 0.88
agiz_anahtar 1001609 106 0.93
agiz_catal 1001609 9 1.00
agiz_iskence 1001637 6 1.00
agiz_super 1001609 9 1.00
agiz_tacli 1001609 8 1.00
agzi_bicagi 1160174 11 1.00
ahsap_freze 1160165 8 1.00
ahsap_matkap 1160151 19 1.00
ahsap_panc 1160176 2 1.00
ahsap_ust 1001734 2 1.00
alet 1001620 2 1.00
alet_sandigi 1001620 2 1.00
allen_5mm 1001609 2 1.00
allen_anahtar 1001609 197 0.98
allen_kisa 1001609 8 1.00
allen_otomotiv 1160152 12 1.00
allen_ribe 1001620 6 1.00
allen_uclu 1001630 9 1.00
allen_uzun 1001609 19 1.00
allenli 1160152 12 1.00
allenli_bits 1160152 12 1.00
altigen 1160176 8 0.88
altin 1160151 35 1.00
altin_seri 1160151 35 1.00
aluminyum_cam 1001699 3 1.00
aluminyum_freze 1160151 7 1.00
aluminyum_miknatisli 1181223 6 1.00
aluminyum_su 1181247 10 0.90
amacli_boru 1152102 3 1.00
amacli_elmas 1160160 2 1.00
ambalaj 1001073 5 1.00
ambalaj_bandi 1001073 5 1.00
ambika 1001626 5 1.00
ambika_demir 1001626 5 1.00
anah 1001609 4 1.00
anahtar 1001609 1056 0.86
anahtar_08x09 1001620 2 1.00
anahtar_10x11 1001609 8 0.88
anahtar_10x12 1001609 4 1.00
anahtar_10x13 1001609 3 1.00
anahtar_11x13 1001609 3 1.00
anahtar_11x14 1001609 2 1.00
anahtar_12x13 1001609 7 0.86
anahtar_12x14 1001609 3 1.00
anahtar_13x15 1001609 3 1.00
anahtar_13x17 1001609 4 1.00
anahtar_14x17 1001609 4 1.00
anahtar_16x1 1001609 4 1.00
anahtar_16x18 1001609 2 1.00
anahtar_16x7 1001609 2 1.00
anahtar_17x19 1001609 3 1.00
anahtar_19x22 1001609 4 1.00
anahtar_19x24 1001609 2 1.00
anahtar_20x22 1001609 7 0.86
anahtar_22x24 1001609 5 1.00
anahtar_24x27 1001609 6 1.00
anahtar_24x30 1001609 3 1.00
anahtar_25x28 1001609 8 0.88
anahtar_27x29 1001609 2 1.00
anahtar_27x30 1001609 5 1.00
anahtar_27x32 1001609 8 0.88
anahtar_30x32 1001609 5 1.00
anahtar_30x36 1001609 2 1.00
anahtar_32x36 1001609 2 1.00
anahtar_34x36 1001609 3 1.00
anahtar_36x41 1001609 2 1.00
anahtar_41x46 1001609 2 1.00
anahtar_46x50 1001609 2 1.00
anahtar_4x5 1001609 2 1.00
anahtar_6x7 1001609 5 1.00
anahtar_8x10 1001609 4 1.00
anahtar_8x9 1001609 5 1.00
anahtar_bits 1001620 5 1.00
anahtar_boyunlu 1001609 28 1.00
anahtar_cenesi 1001609 4 1.00
anahtar_kisa 1001609 69 0.96
anahtar_lastikli 1001620 3 1.00
anahtar_mili 1001609 3 1.00
anahtar_nm 1001609 10 1.00
anahtar_plastik 1001609 2 1.00
anahtar_sae 1001609 80 0.99
anahtar_somunu 1001609 9 1.00
anahtar_tk 1001609 2 1.00
anahtar_tornavida 1001609 3 1.00
anahtar_uzun 1001609 89 0.97
anahtarli 1160157 5 1.00
anahtarli_mandren 1160157 5 1.00
aparati 1160152 2 1.00
ara 1001637 20 0.95
ara_kol 1001637 19 1.00
asfalt 1160160 3 1.00
asfalt_kesme 1160160 3 1.00
atlamali 1160175 2 1.00
ay 1001609 9 1.00
ay_anahtar 1001609 9 1.00
ayak 1222204 2 1.00
ayak_tipi 1222204 2 1.00
ayarli_panc 1160176 5 1.00
ayarli_pense 1001624 9 1.00
ayarli_yag 1001609 2 1.00
bakim 1001630 3 1.00
bakim_seti 1001630 2 1.00
bakir 1001618 7 1.00
bakir_aluminyum 1001618 3 1.00
bakir_boru 1001618 3 1.00
ballpoint 1001609 10 1.00
ballpoint_yuvarlak 1001609 10 1.00
bandi_kahve 1001073 2 1.00
bandi_seffaf 1001073 3 1.00
banti 1001073 2 1.00
basli 1001609 45 1.00
basli_allen 1001609 44 1.00
batarya 1001637 8 1.00
batarya_cektirme 1001637 8 1.00
beton_delme 1160176 14 1.00
beton_kesici 1160160 3 1.00
beton_kesme 1160160 4 1.00
beton_matkap 1160151 37 1.00
beton_panc 1160176 4 1.00
betoncu 1001617 11 1.00
betoncu_kerpeten 1001617 6 1.00
betoncu_kerpeteni 1001617 5 1.00
beyaz 1129115 17 1.00
bez 1001734 3 1.00
bez_cantasi 1001734 3 1.00
bi 1160176 67 1.00
bi_metal 1160176 67 1.00
bicagi_delikli 1160174 3 1.00
bicagi_ergonomik 1001621 3 1.00
bicagi_metal 1001621 3 1.00
bicagi_pk 1160174 8 1.00
bicagi_yedek 1001621 5 1.00
bicagi_yedekli 1001621 2 1.00
bicagi_yg 1001621 4 1.00
bicak_paket 1001621 2 1.00
bijon 1001609 17 0.94
bijon_anahtar 1001609 15 0.93
bijon_anahtari 1001609 2 1.00
bileme 1160160 4 1.00
bileme_tasi 1160160 4 1.00
bir 1001609 9 1.00
bir_agiz 1001609 9 1.00
bits 1160152 262 0.87
bits_ph 1160152 3 1.00
bits_uc 1160152 195 0.89
bits_uclar 1160152 9 1.00
bits_uzatma 1160152 5 1.00
bombeli 1160160 2 1.00
boru_anahtar 1001609 17 1.00
boru_anahtari 1001609 6 1.00
boru_kesici 1001618 6 1.00
boru_kesme 1001618 9 1.00
boru_uzatmali 1001609 12 1.00
borulu 1003492 13 0.92
borulu_cekmeli 1003492 6 1.00
borulu_dubel 1003492 6 1.00
borusu 1001609 4 1.00
boy 1001734 4 1.00
boy_bez 1001734 3 1.00
boya 1160151 2 1.00
boya_karistirici 1160151 2 1.00
boyunlu 1001609 29 1.00
buffalo 1001679 9 1.00
buffalo_su 1001679 9 1.00
buji_lokma 1001620 3 1.00
bukulebilir_lokma 1001630 3 1.00
buyuk_190x420 1001734 2 1.00
buyuk_boy 1001734 2 1.00
c35 1160151 3 1.00
c35_makina 1160151 3 1.00
cakma 1001609 47 1.00
cakma_anahtar 1001609 47 1.00
cakmali 1003492 7 1.00
cakmali_celik 1003492 7 1.00
cam_panc 1160176 19 1.00
cam_vantuzu 1001699 4 1.00
canak_taslama 1160160 2 1.00
canta 1001734 6 1.00
canta_buyuk 1001734 2 1.00
canta_kucuk 1001734 2 1.00
canta_uzun 1001734 2 1.00
cantasi 1001734 13 1.00
cantasi_yeni 1001734 3 1.00
capraz 1160160 2 1.00
capraz_disli 1160160 2 1.00
catal_cakma 1001609 22 1.00
catal_super 1001609 9 1.00
catal_uclu 1001630 4 1.00
cekic 1001610 23 1.00
cekic_sapi 1001610 7 1.00
cekic_yedegi 1001610 3 1.00
cekici 1001610 3 1.00
cekmece_dolabi 1181247 2 1.00
cekmece_ici 1001734 2 1.00
cekmece_rayi 1001734 2 1.00
cekmeceli_bos 1001620 2 1.00
cekmeceli_dolap 1001734 2 1.00
cekmeceli_garaj 1001734 2 1.00
cekmeceli_pro 1001620 5 1.00
cekmeli 1003492 9 1.00
cekmeli_dubel 1003492 9 1.00
cektirme 1001637 90 0.90
cektirme_16x15 1001637 4 1.00
cektirme_16x16 1001637 2 1.00
cektirme_22x22 1001637 2 1.00
cektirme_25x20 1001637 3 1.00
cektirme_35x20 1001637 2 1.00
cektirme_52x20 1001637 3 1.00
cektirme_6x4 1001637 2 1.00
cektirme_6x6 1001637 3 1.00
cektirme_8x10 1001637 3 1.00
cektirme_8x8 1001637 5 1.00
cektirme_ceneleri 1001618 7 1.00
cektirme_iki 1001637 3 1.00
cektirme_kollari 1001637 8 1.00
cektirme_kolu 1001637 3 1.00
cektirme_mili 1001637 5 1.00
cektirme_pensleri 1001637 17 1.00
cektirme_tek 1001637 5 1.00
cektirme_uc 1001637 2 1.00
celik_cekmece 1181247 4 1.00
celik_dubel 1003492 7 1.00
celik_mengene 1181247 8 1.00
celik_metre 1181247 14 1.00
celik_tel 1001624 2 1.00
cemberi 1001612 2 1.00
cene 1001609 2 1.00
ceneleri 1001618 7 1.00
cenesi 1001609 7 1.00
cift_agizli 1001618 2 1.00
cift_sira 1160160 3 1.00
circir_kolu 1001620 10 0.90
circir_kombine 1001609 31 0.97
circir_lokma 1001620 2 1.00
circir_torx 1001609 2 1.00
circirli_kombine 1001620 15 1.00
circirli_torx 1001609 3 1.00
cirtli 1001679 64 1.00
cirtli_zimpara 1001679 64 1.00
civata 1152102 6 1.00
civata_sabitleyici 1152102 6 1.00
cobalt 1160151 63 1.00
cobalt_hss 1160151 62 1.00
craft 1001539 2 1.00
daire 1160175 2 1.00
daire_testere 1160175 2 1.00
dal_kesme 1001539 2 1.00
darbe 1160152 6 1.00
darbe_kontrollu 1160152 6 1.00
dekupaj 1160174 11 1.00
dekupaj_agzi 1160174 11 1.00
delik_acma 1160176 3 1.00
delikli_allen 1001609 8 1.00
delikli_no 1160174 3 1.00
delme_matkap 1160151 7 1.00
delme_panc 1160176 40 1.00
demir_duz 1001626 2 1.00
demir_rende 1001626 3 1.00
demir_testere 1001629 9 0.89
demonte_mini 1001618 2 1.00
derin_lok 1001609 2 1.00
derin_somun 1160152 3 1.00
digital 1181247 2 1.00
digital_kumpas 1181247 2 1.00
din 1160151 54 1.00
din371 1160151 5 1.00
din371_c35 1160151 3 1.00
din371_makina 1160151 2 1.00
din844 1160151 23 1.00
din844_parmak 1160151 23 1.00
din_duz 1160151 10 1.00
din_el 1160151 6 1.00
din_helis 1160151 7 1.00
din_makina 1160151 3 1.00
din_matkap 1160151 19 1.00
din_tk 1160151 8 1.00
dis_segman 1001624 8 1.00
disk 1001679 63 1.00
disk_zimpara 1001679 63 1.00
diski_cift 1160160 3 1.00
diski_tek 1160160 2 1.00
disli 1160160 2 1.00
disli_hassas 1160160 2 1.00
dl 1181247 3 1.00
dolabi_ahsap 1001734 2 1.00
dolabi_dolu 1001734 2 1.00
dolabi_parca 1001734 5 1.00
dolap 1001734 4 1.00
dolap_cekmece 1001734 4 1.00
dondurme 1001609 4 1.00
dondurme_kolu 1001609 4 1.00
doner 1001637 4 1.00
doner_tablasi 1001637 4 1.00
dort 1001613 19 1.00
dort_kose 1001613 19 1.00
dortgen 1001609 10 1.00
dortgen_uclu 1001609 10 1.00
double 1181247 3 1.00
double_lock 1181247 3 1.00
dove 1001679 27 1.00
dove_rulo 1001679 8 1.00
dove_su 1001679 19 1.00
dovme 1181247 8 1.00
dovme_celik 1181247 8 1.00
drenaj 1160176 3 1.00
drenaj_ucu 1160176 3 1.00
dubel 1003492 54 0.98
dubel_acik 1003492 3 1.00
dubel_kapali 1003492 2 1.00
duz_5x100 1160152 3 1.00
duz_5x150 1160152 3 1.00
duz_5x25 1160152 3 1.00
duz_5x50 1160152 3 1.00
duz_5x75 1160152 3 1.00
duz_ergonomik 1001630 2 1.00
duz_hss 1160151 10 1.00
duz_krom 1001631 2 1.00
duz_pim 1001680 10 1.00
duz_taban 1001626 2 1.00
duz_uc 1001620 9 1.00
duz_yildiz 1001609 17 0.94
ege 1001613 138 1.00
ege_ince 1001613 26 1.00
ege_kalin 1001613 47 1.00
ege_orta 1001613 27 1.00
ege_regular 1001613 13 1.00
ege_sapi 1001613 10 1.00
ege_slim 1001613 14 1.00
egesi 1001613 20 1.00
egesi_ince 1001613 2 1.00
egesi_kalin 1001613 2 1.00
egesi_orta 1001613 2 1.00
egesi_oval 1001613 2 1.00
egesi_yuvarlak 1001613 2 1.00
egimli 1160176 2 1.00
egimli_pah 1160176 2 1.00
ek 1181247 2 1.00
ek_118r 1181247 2 1.00
eko 1001734 8 0.88
eko_cekmeceli 1001734 5 1.00
eko_dolap 1001734 2 1.00
ekstra 1160152 3 1.00
ekstra_uzun 1160152 3 1.00
el_kilavuz 1160151 6 1.00
el_kilavuzu 1160151 8 1.00
elektrikci_kargaburun 1001616 4 1.00
elektrikci_kombine 1001624 3 1.00
elektrikci_tornavida 1001630 8 1.00
elektrikci_yan 1001631 3 1.00
elektrolize 1160160 5 1.00
elektrolize_elmas 1160160 5 1.00
elektronikci_allen 1001630 7 0.86
elektronikci_klemens 1001630 8 1.00
elektronikci_pense 1001624 3 1.00
elektronikci_pz 1001630 2 1.00
elektronikci_tornavida 1001630 19 1.00
elektronikci_torx 1001630 9 1.00
elmas_beton 1160160 3 1.00
elmas_egimli 1160176 2 1.00
elmas_fayans 1160160 3 1.00
elmas_karot 1160176 11 1.00
elmas_kesici 1160160 19 1.00
elmas_mermer 1160160 3 1.00
elmas_tasi 1160161 6 1.00
elmas_zimpara 1160161 2 1.00
elmasi_tungsten 1160177 3 1.00
elmasli_asfalt 1160160 3 1.00
elmasli_cam 1160176 19 1.00
elmasli_mermer 1160176 21 0.86
elmasli_panc 1160176 17 1.00
elmassiz 1160175 2 1.00
elta_allen 1001609 16 0.88
elta_bag 1001618 2 1.00
elta_betoncu 1001617 3 1.00
elta_cimen 1001618 2 1.00
elta_circir 1001620 4 1.00
elta_iskarpela 1001636 12 1.00
elta_kargaburun 1001616 2 1.00
elta_kerpeten 1001617 3 1.00
elta_klemens 1001630 2 1.00
elta_krom 1001631 10 1.00
elta_kurbagacik 1001609 3 1.00
elta_lokma 1001620 24 0.88
elta_maket 1001621 4 1.00
elta_masali 1001609 3 1.00
elta_serit 1181247 2 1.00
elta_tesviyeci 1001610 2 1.00
elta_tipi 1001609 9 1.00
elta_tornavida 1001630 19 1.00
elta_yan 1001631 2 1.00
elta_yildiz 1001620 14 1.00
emniyet 1001610 3 1.00
emniyet_cekici 1001610 3 1.00
emniyetli 1001621 2 1.00
emniyetli_otomatik 1001621 2 1.00
epoksi 1001628 3 1.00
epoksi_tabanca 1001628 3 1.00
ergo 1001616 3 1.00
ergo_egri 1001616 2 1.00
ergonomik_kilitli 1001621 3 1.00
expert_kademeli 1160151 2 1.00
extra 1160151 24 0.88
extra_genis 1160151 2 1.00
extra_uzun 1160151 20 0.95
fayans 1160160 6 1.00
fayans_kesici 1160160 6 1.00
fiber 1001679 35 1.00
fiber_disk 1001679 35 1.00
filtresi 1001609 3 1.00
filtresi_sokecegi 1001609 3 1.00
flansli 1160160 3 1.00
flap 1001679 26 1.00
flap_disk 1001679 26 1.00
flat 1001613 3 1.00
flat_hand 1001613 2 1.00
flex 1160160 3 1.00
flex_taslama 1160160 3 1.00
fort 1001624 7 1.00
fort_pense 1001624 7 1.00
fox 1001679 2 1.00
fox_super 1001679 2 1.00
freze_bicagi 1160165 8 1.00
freze_matkap 1160151 23 1.00
genel 1152102 3 1.00
genel_amacli 1152102 3 1.00
genis_keski 1160151 3 1.00
gold 1160151 12 1.00
gold_beton 1160151 12 1.00
gomlekli 1003492 10 1.00
gomlekli_dubel 1003492 10 1.00
gonye 1181209 6 1.00
govde 1001621 4 1.00
govde_maket 1001621 3 1.00
gozlu 1001734 9 1.00
gozlu_canta 1001734 6 1.00
gozlu_cantasi 1001734 3 1.00
granit_elmasli 1160176 16 1.00
granit_kesici 1160160 3 1.00
granit_panc 1160176 19 1.00
h10 1160152 26 1.00
h10_hex 1160152 12 1.00
hand 1001613 33 1.00
hand_ege 1001613 33 1.00
hassas 1160160 6 1.00
hassas_kesim 1160160 3 1.00
hassas_seramik 1160160 3 1.00
hava 1001663 2 1.00
hava_tabancasi 1001663 2 1.00
havali_allen 1001609 8 1.00
havali_derin 1001609 38 0.95
helis 1160151 19 1.00
helis_hss 1160151 7 1.00
helis_tin 1160151 3 1.00
hm 1001073 4 1.00
hm_ambalaj 1001073 4 1.00
hortum 1001624 2 1.00
hortum_kelepce 1001624 2 1.00
hss 1160151 267 1.00
hss_altin 1160151 35 1.00
hss_din 1160151 28 1.00
hss_din371 1160151 5 1.00
hss_matkap 1160151 63 1.00
ic_rulman 1001637 21 1.00
ic_segman 1001624 8 1.00
ici_parca 1001734 2 1.00
iki_agiz 1001609 107 0.93
iki_kollu 1001637 16 1.00
ince_yg 1001621 2 1.00
inox 1160160 6 1.00
inox_kesici 1160160 2 1.00
inox_thinline 1160160 4 1.00
iskarpela 1001636 39 1.00
iskence 1001637 20 0.90
iskence_nl 1001637 5 1.00
istavroz 1001609 2 1.00
istavroz_bijon 1001609 2 1.00
izole_elektrikci 1001630 7 1.00
izole_elektronikci 1001630 2 1.00
izole_lokma 1001630 13 1.00
kablosu 1222204 3 1.00
kablosu_ayak 1222204 2 1.00
kademeli 1160151 5 1.00
kademeli_matkap 1160151 5 1.00
kahve 1001073 2 1.00
kalemi 1001630 10 0.90
kalemi_buyuk 1001630 2 1.00
kalemi_yildiz 1001630 2 1.00
kalin 1001613 49 1.00
kalipci 1160151 8 1.00
kalipci_matkap 1160151 8 1.00
kalkan 1001631 2 1.00
kalkan_keski 1001631 2 1.00
kanalli_elmas 1160160 3 1.00
kanca 1001609 11 1.00
kanca_anahtar 1001609 10 1.00
kancali_dubel 1003492 5 1.00
kaportaci_makasi 1001618 6 1.00
kargaburun 1001616 36 0.97
kargaburun_duz 1001616 3 1.00
kargaburun_ergo 1001616 3 1.00
kargaburun_kraft 1001616 7 1.00
kargaburun_opak 1001616 7 1.00
kargaburun_rod 1001616 4 1.00
karistirici 1160151 2 1.00
karistirici_hex 1160151 2 1.00
karot 1160176 11 1.00
karot_panc 1160176 10 1.00
kasali 1001609 2 1.00
kayis 1001680 23 0.96
kayis_zimba 1001680 23 0.96
kaynak 1001624 3 1.00
kaynak_pensesi 1001624 3 1.00
kaynakci 1001624 2 1.00
kaynakci_ayarli 1001624 2 1.00
kelepce 1129115 36 0.92
kelepce_3x100 1129115 2 1.00
kelepce_3x150 1129115 2 1.00
kelepce_3x200 1129115 2 1.00
kelepce_4x150 1129115 2 1.00
kelepce_4x200 1129115 2 1.00
kelepce_4x250 1129115 2 1.00
kelepce_4x300 1129115 2 1.00
kelepce_5x200 1129115 2 1.00
kelepce_5x250 1129115 2 1.00
kelepce_5x300 1129115 2 1.00
kelepce_5x350 1129115 2 1.00
kelepce_5x400 1129115 2 1.00
kelepce_8x300 1129115 2 1.00
kelepce_8x350 1129115 2 1.00
kelepce_8x400 1129115 2 1.00
kelepce_8x500 1129115 2 1.00
kerpeten 1001617 16 0.94
kerpeten_pvc 1001617 10 0.90
kerpeteni 1001617 5 1.00
kerpeteni_pvc 1001617 4 1.00
keser 1001680 2 1.00
kesici_flansli 1160160 2 1.00
kesici_ince 1160160 3 1.00
kesici_mermer 1160160 2 1.00
kesici_nk 1160160 2 1.00
kesim 1160160 3 1.00
keski_agir 1001631 2 1.00
keski_izoleli 1001631 2 1.00
keski_kraft 1001631 3 1.00
keski_krom 1001631 2 1.00
keski_opak 1001631 3 1.00
kesme_bakir 1001618 2 1.00
kesme_cenesi 1001609 3 1.00
kesme_testeresi 1160175 20 1.00
kilavuz 1160151 26 1.00
kilavuz_371c 1160151 6 1.00
kilavuz_helis 1160151 11 1.00
kilavuzu 1160151 25 1.00
kilavuzu_din 1160151 25 1.00
kilit_maket 1001621 2 1.00
kilitli_kelepce 1129115 33 1.00
kilitli_mandren 1160157 2 1.00
kirma 1160176 2 1.00
kirma_ucu 1160176 2 1.00
kisa_hex 1160151 7 1.00
klass 1001630 75 1.00
klass_delikli 1001630 9 1.00
klass_topac 1001630 7 1.00
klass_tornavida 1001630 49 1.00
klass_torx 1001630 10 1.00
klemens 1001630 23 0.96
klemens_tornavida 1001630 16 0.94
klemens_torx 1001630 7 1.00
klipsli 1003492 15 1.00
klipsli_dubel 1003492 15 1.00
kol_lokma 1001620 2 1.00
kol_mafsalli 1001620 2 1.00
kollari 1001637 8 1.00
kollari_model 1001637 2 1.00
kollu 1001637 27 1.00
kolu_borusu 1001609 4 1.00
kolu_dis 1001620 7 0.86
kombine_makas 1001618 2 1.00
kombine_pense 1001624 19 1.00
kombine_torx 1001609 2 1.00
konik_canak 1160160 4 1.00
konik_pim 1001680 10 1.00
kontrol 1001630 10 0.90
kontrol_kalemi 1001630 10 0.90
kontrollu 1160152 7 1.00
kontrollu_bits 1160152 4 1.00
kose_ege 1001613 46 1.00
kose_lokmali 1001620 15 1.00
kose_vidalama 1160152 2 1.00
kovan 1001609 15 0.93
kovan_anahtar 1001609 15 0.93
kraft_duz 1001630 2 1.00
kraft_egri 1001616 3 1.00
kraft_su 1181223 7 1.00
kraft_sungusu 1001630 6 1.00
kraft_tornavida 1001630 29 1.00
krom 1001631 27 0.93
krom_celik 1181247 2 1.00
krom_keski 1001631 16 1.00
krom_levye 1001631 3 1.00
kubik 1001679 7 1.00
kubik_sunger 1001679 7 1.00
kucuk_190x300 1001734 2 1.00
kum 1001679 148 0.95
kum_metre 1001679 8 1.00
kum_nk 1001679 55 1.00
kum_sc 1001679 9 1.00
kumpas 1181247 5 1.00
kurbagacik 1001609 9 0.89
kurbagacik_anahtar 1001609 9 0.89
kuyumcu 1001618 2 1.00
kuyumcu_makasi 1001618 2 1.00
lastikli 1001620 3 1.00
lazerli 1181247 2 1.00
levye 1001631 8 1.00
levye_krom 1001631 4 1.00
lock 1181247 3 1.00
lock_dl 1181247 3 1.00
lok 1001609 5 1.00
lok_anah 1001609 3 1.00
lok_anahtar 1001609 2 1.00
lokma_anahtari 1001609 4 1.00
lokma_ara 1001637 5 1.00
lokma_mafsal 1001620 3 1.00
lokma_torx 1001609 7 1.00
lokma_uclu 1001630 55 1.00
lokma_uzun 1001620 11 1.00
lokmali_duz 1001620 9 1.00
lokmali_yildiz 1001620 4 1.00
lokmali_yivli 1001620 15 1.00
luper 1001630 3 1.00
luper_tornavida 1001630 3 1.00
m14 1160176 18 0.94
m14_spiral 1160176 11 1.00
madeni 1001612 3 1.00
madeni_yagdanlik 1001612 3 1.00
madirga 1001610 2 1.00
mafsal 1001620 7 1.00
mafsalli_circir 1001609 14 0.93
mafsalli_kol 1001620 2 1.00
mafsalli_lokma 1001620 2 1.00
makarali 1222204 3 1.00
makarali_uzatma 1222204 3 1.00
makas 1001618 2 1.00
makasi_bicagi 1001618 2 1.00
makasi_egri 1001618 2 1.00
makasi_pvc 1001618 3 1.00
makasi_yayli 1001618 2 1.00
maket 1001621 27 0.96
maket_bicagi 1001621 27 0.96
makina 1160151 34 1.00
makina_kilavuz 1160151 16 1.00
makina_kilavuzu 1160151 17 1.00
mandren 1160157 11 0.91
mandren_2x20 1160157 2 1.00
mandren_8x24 1160157 2 1.00
mandren_adaptor 1160157 2 1.00
mandren_unf 1160157 2 1.00
mansonlu 1001609 10 1.00
mansonlu_anahtar 1001609 10 1.00
manyetik_bits 1160152 6 1.00
manyetik_lokma 1001609 7 1.00
manyetik_somun 1160152 18 1.00
marangoz_gonye 1181209 6 1.00
marangoz_iskence 1001637 7 1.00
martin 1001539 2 1.00
martin_craft 1001539 2 1.00
masali 1001609 3 1.00
masali_boru 1001609 3 1.00
masat 1001613 4 1.00
masat_yuvarlak 1001613 4 1.00
maskeleme 1115107 4 1.00
maskeleme_bandi 1115107 4 1.00
master_12x12 1001637 3 1.00
master_cektirme 1001637 11 1.00
master_matkap 1160151 78 1.00
matkap 1160151 515 1.00
matkap_ucu 1160151 514 1.00
max 1160151 44 0.98
max_keski 1160151 2 1.00
max_matkap 1160151 36 1.00
max_murc 1160151 2 1.00
mekanik_kablo 1001618 2 1.00
mekanik_kumpas 1181247 2 1.00
mengene_doner 1001637 4 1.00
mengene_tabla 1181247 4 1.00
mermer_bombeli 1160160 2 1.00
mermer_granit 1160176 38 0.92
mermer_kesici 1160160 2 1.00
metal 1160176 106 0.88
metal_5x5 1160174 2 1.00
metal_delme 1160176 26 1.00
metal_govde 1001621 4 1.00
metal_kesici 1160160 2 1.00
metal_panc 1160176 67 1.00
metre_double 1181247 3 1.00
metre_plastik 1181247 2 1.00
metre_st 1181247 3 1.00
metre_tr 1181247 3 1.00
metre_um 1181247 3 1.00
metresan 1181247 3 1.00
metresan_ek 1181247 2 1.00
metrik 1160151 13 1.00
metrik_norm 1160151 9 1.00
metrik_normal 1160151 4 1.00
miknatis 1001630 2 1.00
mikro_matkap 1160151 2 1.00
mil 1001613 14 0.93
mil_ege 1001613 4 1.00
mil_egesi 1001613 9 1.00
mini_iskence 1001637 5 1.00
mini_marangoz 1001637 2 1.00
mini_servis 1001618 2 1.00
model 1001637 19 1.00
motor 1001613 6 1.00
motor_egesi 1001613 6 1.00
murc 1160151 3 1.00
nk_delikli 1001679 27 1.00
nk_fiber 1001679 17 1.00
nk_kesici 1001618 7 1.00
nk_kum 1001679 11 1.00
nk_serit 1160160 2 1.00
nk_zimpara 1160160 7 1.00
nl 1001637 5 1.00
nm 1001609 10 1.00
no_5x5 1160174 3 1.00
nokta 1001610 3 1.00
nokta_zimba 1001610 3 1.00
norm 1160151 9 1.00
norm_vidali 1160151 9 1.00
normal_vidali 1160151 4 1.00
odeon 1001073 4 1.00
odeon_teflon 1001073 2 1.00
ofis 1001073 2 1.00
ofis_banti 1001073 2 1.00
olcer 1181247 3 1.00
olcer_lazerli 1181247 2 1.00
oluklu_levye 1001631 5 1.00
opak_egri 1001616 3 1.00
opak_tornavida 1001630 17 1.00
orta_ara 1001637 4 1.00
otomatik 1001621 3 1.00
otomatik_kilit 1001621 2 1.00
otomotiv 1160152 27 1.00
otomotiv_bits 1160152 27 1.00
oval 1001613 2 1.00
pah 1160176 2 1.00
pah_kirma 1160176 2 1.00
paket 1001621 2 1.00
panc 1160176 185 1.00
panc_170mm 1160176 2 1.00
panc_adaptorlu 1160176 14 1.00
panc_adaptoru 1160176 7 1.00
panc_altigen 1160176 7 1.00
panc_m14 1160176 17 1.00
panc_parca 1160176 3 1.00
panc_seti 1160176 2 1.00
panc_sistemleri 1160176 3 1.00
parca_alti 1001620 5 1.00
parca_dolu 1001734 9 0.89
parca_kutulu 1160176 2 1.00
parca_sl 1001630 2 1.00
parmak 1160151 23 1.00
parmak_freze 1160151 23 1.00
partner_cekmece 1001734 2 1.00
pense 1001624 44 1.00
pense_agir 1001624 2 1.00
pense_kraft 1001624 3 1.00
pense_opak 1001624 3 1.00
pense_pvc 1001624 4 1.00
pense_seti 1001624 2 1.00
pense_special 1001624 2 1.00
pensesi 1001624 4 1.00
pensi 1001624 16 1.00
pensi_duz 1001624 8 1.00
pensi_egri 1001624 8 1.00
pensleri 1001637 17 1.00
pensleri_model 1001637 14 1.00
percin 1001625 3 1.00
percin_tabancasi 1001625 3 1.00
ph 1160152 49 0.96
ph1x75 1160152 2 1.00
ph2x75 1160152 2 1.00
ph_1x50 1160152 2 1.00
ph_ph 1160152 2 1.00
ph_titanium 1160152 4 1.00
pim 1001680 21 0.95
pim_zimba 1001680 20 1.00
pipo 1001609 3 1.00
pipo_tipi 1001609 3 1.00
pk 1160174 8 1.00
pk_uzun 1160174 2 1.00
plastik_agiz 1001637 6 1.00
plastik_cantasi 1001734 5 1.00
plastik_cekic 1001610 6 1.00
plastik_kasali 1001609 2 1.00
plastik_kilitli 1129115 35 0.94
plastik_metre 1181247 2 1.00
plus_ahsap 1160151 19 1.00
plus_bukulebilir 1001630 4 1.00
plus_catal 1001630 4 1.00
plus_ege 1001613 7 1.00
plus_elektronikci 1001630 4 1.00
plus_lokma 1001630 13 1.00
plus_sapli 1001609 35 1.00
plus_topac 1001630 2 1.00
plus_tornavida 1001630 25 1.00
plus_torx 1001630 13 1.00
pompasi_cc 1231201 2 1.00
pozidriv 1160152 9 1.00
pozidriv_bits 1160152 9 1.00
premium_cekmece 1001734 2 1.00
premium_celik 1181247 3 1.00
pro_cekmece 1001734 6 1.00
pro_emniyetli 1001621 2 1.00
pro_maket 1001621 3 1.00
pro_metal 1001621 3 1.00
pro_mobil 1001620 2 1.00
pro_seri 1001620 3 1.00
profesyonel_epoksi 1001628 2 1.00
pvc_boru 1001618 6 1.00
pvc_universal 1001624 3 1.00
pz 1160152 35 0.91
pz_titanium 1160152 3 1.00
pz_tornavida 1001630 2 1.00
pz_x100 1160152 3 1.00
pz_x150 1160152 3 1.00
pz_x75 1160152 3 1.00
rayi 1001734 2 1.00
regular 1001613 13 1.00
rekor 1001609 7 1.00
rende 1001626 3 1.00
rende_no 1001626 2 1.00
ribe 1001620 7 1.00
ribe_bits 1001620 7 1.00
rotil 1001637 7 0.86
rulo 1001679 8 1.00
rulo_zimpara 1001679 8 1.00
saatci_egesi 1001613 4 1.00
sabitleyici 1152102 6 1.00
sabitleyici_tmx 1152102 6 1.00
sae 1001609 101 0.98
sae_uzun 1001609 28 1.00
sandigi 1001620 2 1.00
sandigi_cekmeceli 1001620 2 1.00
sapi_duz 1001613 4 1.00
sapi_yuvarlak 1001613 3 1.00
sapli_allen 1001609 17 1.00
sapli_derin 1160152 3 1.00
sapli_lokma 1001609 12 1.00
sapli_mandren 1160157 2 1.00
sapli_metre 1181247 3 1.00
sapli_torx 1001609 12 1.00
sapli_yuvarlak 1001609 6 1.00
sc_elmas 1160161 2 1.00
sc_fiber 1001679 17 1.00
scg 1160161 5 1.00
sds 1160151 191 0.95
sds_keski 1160151 2 1.00
sds_matkap 1160151 113 1.00
sds_max 1160151 43 1.00
sds_plus 1160151 22 0.95
seffaf 1001073 3 1.00
segman 1001624 19 0.89
segman_cemberi 1001612 2 1.00
segman_pensi 1001624 16 1.00
segmentli 1160160 7 0.86
segmentli_elmas 1160160 6 1.00
sentil 1181247 2 1.00
sentil_parca 1181247 2 1.00
seramik_delik 1160176 3 1.00
seramik_fayans 1160160 3 1.00
seri 1160151 41 0.85
seri_cekmece 1001734 2 1.00
serit_bileme 1160160 4 1.00
serit_metre 1181247 3 1.00
seti_kraft 1001630 2 1.00
seviye 1181247 2 1.00
seviye_olcer 1181247 2 1.00
silikon 1001628 3 1.00
silikon_tabanca 1001628 2 1.00
sira 1160160 5 1.00
sistemi 1160176 2 1.00
sistemleri 1160176 3 1.00
siyah_sari 1152113 3 1.00
sizdirmazlik_tmx 1152102 3 1.00
sl 1001630 2 1.00
slim 1001613 15 0.93
slim_extra 1001613 2 1.00
slot 1160152 5 1.00
slot_duz 1160152 3 1.00
slotlu 1001679 32 1.00
sokulebilir 1152102 3 1.00
sokulebilir_civata 1152102 3 1.00
sokulmez 1152102 3 1.00
sokulmez_civata 1152102 3 1.00
somun 1160152 21 1.00
somun_adaptoru 1160152 21 1.00
somunu 1001609 10 1.00
sosis 1001628 2 1.00
sosis_tabanca 1001628 2 1.00
spiral 1160176 16 1.00
spiralli 1001630 2 1.00
spiralli_miknatis 1001630 2 1.00
st 1181247 4 1.00
standart_cektirme 1001637 19 1.00
standart_silikon 1001628 2 1.00
standart_sosis 1001628 2 1.00
star_delikli 1001620 9 1.00
stilson 1001609 10 1.00
stilson_anahtar 1001609 4 1.00
stilson_boru 1001609 6 1.00
su_terazisi 1181223 16 1.00
su_zimpara 1001679 28 1.00
sunger 1001679 14 1.00
sunger_zimpara 1001679 14 1.00
sungusu 1001630 14 1.00
sungusu_izole 1001630 2 1.00
sungusu_izoleli 1001630 5 1.00
sungusu_uzun 1001630 7 1.00
sunta 1160175 21 0.95
sunta_kesme 1160175 21 0.95
super_disk 1001679 2 1.00
super_izole 1001609 21 0.90
surekli 1160160 6 1.00
surekli_elmas 1160160 6 1.00
sx 1001621 2 1.00
taban 1001626 2 1.00
tabanca 1001628 7 1.00
tabanca_ml 1001628 3 1.00
tabla_dahil 1181247 4 1.00
tablasi 1001637 4 1.00
tacli 1001609 8 1.00
tacli_anahtar 1001609 8 1.00
tarafli_bits 1160152 5 1.00
tasi_kum 1160160 2 1.00
tasi_nk 1160160 2 1.00
tasi_scg 1160161 5 1.00
taslama 1160160 5 1.00
taslama_tasi 1160160 5 1.00
teflon 1001073 5 1.00
teflon_bant 1001073 4 1.00
tek_agiz 1001609 19 0.95
tek_sira 1160160 2 1.00
tek_vidali 1001637 5 1.00
tel_icin 1001624 2 1.00
tel_kesme 1001618 2 1.00
teleskopik_boru 1001618 2 1.00
tenekeci 1001618 5 1.00
tenekeci_makasi 1001618 5 1.00
terazisi 1181223 16 1.00
testere_agzi 1001629 6 1.00
testere_elmassiz 1160175 2 1.00
testeresi 1160175 23 0.87
testeresi_180x2 1160175 2 1.00
testeresi_185x2 1160175 3 1.00
testeresi_190x2 1160175 2 1.00
testeresi_250x3 1160175 3 1.00
testeresi_300x3 1160175 3 1.00
tesviyeci_cekic 1001610 2 1.00
tesviyeci_duz 1001631 2 1.00
thinline 1160160 4 1.00
thinline_kesici 1160160 4 1.00
tigi 1001626 2 1.00
tin 1160151 3 1.00
tip_bijon 1001609 11 0.91
tip_boru 1001609 15 1.00
tip_marangoz 1001637 5 1.00
tipi_20x13 1001637 2 1.00
tipi_allen 1001609 21 1.00
tipi_bijon 1001609 3 1.00
tipi_cekmeli 1003492 3 1.00
tipi_cektirme 1001637 2 1.00
tipi_lokma 1001630 12 1.00
tipi_torx 1001609 9 1.00
tipi_yuvarlak 1001609 9 1.00
tirnak 1001631 2 1.00
tirnak_keski 1001631 2 1.00
tmx 1152102 12 0.92
tmx_ml 1152102 9 1.00
tomax 1001613 2 1.00
tomax_flat 1001613 2 1.00
topac 1001630 17 1.00
topac_tornavida 1001630 17 1.00
tork 1001609 5 1.00
tork_anahtar 1001609 5 1.00
tornavida 1001630 364 0.97
tornavida_2x60 1001630 2 1.00
tornavida_3x100 1001630 2 1.00
tornavida_3x60 1001630 12 1.00
tornavida_3x80 1001630 6 1.00
tornavida_4x100 1001630 6 1.00
tornavida_4x80 1001630 7 1.00
tornavida_5x100 1001630 6 1.00
tornavida_5x125 1001630 6 1.00
tornavida_5x150 1001630 4 1.00
tornavida_5x25 1001630 3 1.00
tornavida_5x40 1001630 3 1.00
tornavida_5x60 1001630 8 1.00
tornavida_5x80 1001630 8 1.00
tornavida_6x100 1001630 7 1.00
tornavida_6x125 1001630 3 1.00
tornavida_6x150 1001630 4 1.00
tornavida_6x60 1001630 2 1.00
tornavida_6x80 1001630 2 1.00
tornavida_7x125 1001630 2 1.00
tornavida_7x150 1001630 3 1.00
tornavida_8x150 1001630 5 1.00
tornavida_8x175 1001630 3 1.00
tornavida_9x200 1001630 2 1.00
tornavida_agizli 1001609 3 1.00
tornavida_duz 1001630 48 1.00
tornavida_opak 1001630 2 1.00
tornavida_seti 1001630 5 1.00
tornavida_tk 1001630 4 1.00
tornavida_tr 1001630 8 1.00
tornavida_yildiz 1001630 38 1.00
torpu 1001613 9 0.89
torx_allen 1001609 52 1.00
torx_anahtar 1001609 8 1.00
torx_bits 1160152 31 1.00
torx_delikli 1001609 8 1.00
torx_kombine 1001609 12 1.00
torx_lokma 1001609 7 1.00
torx_otomotiv 1160152 14 1.00
torx_tornavida 1001630 38 1.00
torx_uclu 1001630 28 1.00
torx_uzun 1001609 9 1.00
tungsten 1160177 3 1.00
turbo_elmas 1160160 6 1.00
turbo_kanalli 1160160 3 1.00
tutucu_tornavida 1160152 4 1.00
uc_bits 1160152 12 1.00
uc_duz 1160152 15 1.00
uc_expert 1160152 2 1.00
uc_h10 1160152 26 1.00
uc_hex 1160152 12 1.00
uc_kisa 1160152 8 1.00
uc_kollu 1001637 9 1.00
uc_kose 1001613 27 1.00
uc_lok 1001609 3 1.00
uc_oniki 1001620 15 1.00
uc_ph 1160152 42 1.00
uc_pz 1160152 31 1.00
uc_slot 1160152 3 1.00
uc_torx 1160152 4 1.00
uc_tr 1001620 9 1.00
uclar 1160152 9 1.00
uclu_luper 1001630 3 1.00
uclu_tornavida 1001630 95 0.98
ucu 1160151 520 0.99
ucu_10x160 1160151 2 1.00
ucu_10x210 1160151 2 1.00
ucu_11x160 1160151 2 1.00
ucu_11x210 1160151 2 1.00
ucu_12x160 1160151 2 1.00
ucu_12x210 1160151 2 1.00
ucu_14x210 1160151 2 1.00
ucu_16x210 1160151 2 1.00
ucu_5x160 1160151 3 1.00
ucu_5x210 1160151 3 1.00
ucu_5x260 1160151 2 1.00
ucu_6x160 1160151 2 1.00
ucu_6x210 1160151 2 1.00
ucu_7x160 1160151 2 1.00
ucu_7x210 1160151 2 1.00
ucu_8x160 1160151 2 1.00
ucu_8x210 1160151 2 1.00
ucu_9x160 1160151 2 1.00
ucu_9x210 1160151 2 1.00
ucu_extra 1160151 19 1.00
ucu_hss 1160151 154 1.00
ucu_kisa 1160151 13 1.00
ucu_mavi 1160151 12 1.00
ucu_uzun 1160151 36 1.00
um 1181247 3 1.00
unf 1160157 6 1.00
universal_cektirme 1001637 2 1.00
universal_matkap 1160151 13 1.00
ust 1001734 2 1.00
uzatma_adaptoru 1160152 4 1.00
uzatma_kablosu 1222204 3 1.00
uzatmali 1001609 12 1.00
uzatmali_yildiz 1001609 12 1.00
uzun_ara 1001637 5 1.00
uzun_bits 1160152 11 1.00
uzun_tornavida 1001630 7 1.00
vantuzlu 1160176 2 1.00
vantuzlu_ayarli 1160176 2 1.00
vantuzu 1001699 4 1.00
vidalama 1160152 2 1.00
vidalama_aparati 1160152 2 1.00
vidali_kilavuz 1160151 4 1.00
vidali_makina 1160151 9 1.00
white 1001679 27 1.00
white_dove 1001679 27 1.00
worth 1001539 4 1.00
worth_yuksek 1001539 2 1.00
x100 1160152 3 1.00
x150 1160152 3 1.00
x75 1160152 3 1.00
yag_filtresi 1001609 3 1.00
yagdanlik 1001612 3 1.00
yagdanlik_cc 1001612 3 1.00
yan 1001631 17 1.00
yan_keski 1001631 17 1.00
yaprak 1160151 16 1.00
yaprak_matkap 1160151 16 1.00
yarim_ay 1001609 9 1.00
yarim_yuvarlak 1001613 20 1.00
yassi 1001679 7 1.00
yassi_sunger 1001679 7 1.00
yedek_agzi 1001621 2 1.00
yedek_bicak 1001621 3 1.00
yedekli 1001621 2 1.00
yg 1001621 8 1.00
yg_pro 1001621 2 1.00
yildiz_cakma 1001609 25 1.00
yildiz_ph 1160152 2 1.00
yildiz_tek 1001609 9 1.00
yildiz_uc 1001620 4 1.00
yildiz_uzun 1160152 9 1.00
yivli 1001620 17 0.88
yivli_bits 1160152 2 1.00
yivli_kisa 1001620 5 1.00
yivli_orta 1001620 5 1.00
yivli_uzun 1001620 5 1.00
yuksek 1001539 2 1.00
yuksek_dal 1001539 2 1.00
yuvarlak_basli 1001609 44 1.00
yuvarlak_bits 1160152 15 1.00
yuvarlak_ege 1001613 43 1.00
zimba 1001680 49 0.86
zimpara 1001679 186 0.95
zimpara_kum 1001679 121 1.00
zimpara_nk 1001679 11 1.00
zimpara_sc 1001679 3 1.00
zimpara_slotlu 1001679 32 1.00
zimpara_zr 1001679 8 1.00
zr 1001679 8 1.00
zr_kum 1001679 8 1.00"""
_KAT_TOK = {}
for _ln in _KAT_TOK_RAW.split("\n"):
    _p = _ln.split(" ")
    if len(_p) == 4:
        _KAT_TOK[_p[0]] = (_p[1], int(_p[2]), float(_p[3]))
_STOP = set("ve ile adet mm cm mt m x lu li set takim kg gr".split())


def _kat_toks(ad):
    t = [w for w in re.split(r"[^a-z0-9]+", fold(ad)) if w and not w.isdigit() and w not in _STOP and len(w) > 1]
    bi = [t[i] + "_" + t[i + 1] for i in range(len(t) - 1)]
    return list(dict.fromkeys(t + bi))


def _kategori_tahmin(ad):
    import math
    sc = {}
    for t in _kat_toks(ad):
        if t in _KAT_TOK:
            cid, n, sh = _KAT_TOK[t]
            sc[cid] = sc.get(cid, 0.0) + math.log(1 + n) * sh * (1.5 if "_" in t else 1.0)
    if not sc:
        return None, 0.0
    top = sorted(sc.items(), key=lambda x: -x[1])
    conf = top[0][1] / sum(sc.values())
    if top[0][0] in ("1001609", "1001620"):

        conf = min(conf, 0.5)
    return top[0][0], conf


_MARKA_AD = [
    (r"\bm\.?\s?t\.?\s?e\b", "MTE"),
    (r"\bx[- ]?plus\b|\bklass\b|\bprosoft\b|\bcer[- ]?pa\b|\bcerpa\b", "CERPA"),
    (r"\bkarbosan\b", "KARBOSAN"),
    (r"\btomax\b|\bwhite dove\b|\bbuffalo\b|\bodeon\b|\bgold-lock\b", "TOMAX"),
    (r"\belta\b|\bklemens\b|\bopak\b|\bizeltas\b|\brikoty\b", "İZELTAŞ"),
    (r"\besas\b", "ESAŞ"),
    (r"\bfisco\b", "FISCO"),
]

_MARKA_N11 = {
    "izeltas": ["İzeltaş", "İZELTAŞ"], "izeltas elta": ["İzeltaş", "İZELTAŞ"], "tomax": ["Tomax"],
    "cerpa": ["Cer-Pa Norm", "Cer-Pa", "Cer_Pa Norm"], "cer-pa": ["Cer-Pa Norm", "Cer-Pa", "Cer_Pa Norm"],
    "cer-pa norm": ["Cer-Pa Norm", "Cer-Pa", "Cer_Pa Norm"], "karbosan": ["Karbosan"], "mte": ["Mte", "MTE"],
    "esas": ["Esaş"], "fisco": ["Fisco"],
}


def _marka_n11(master_marka, sec):
    cands = _MARKA_N11.get(fold(master_marka).strip())
    if not cands:
        return None
    hit = _first(cands, sec) if sec else None
    return hit if hit else cands[0]


def _h_adet(a, sec):

    n, w = None, 0.0
    m = re.search(r"\((\d{1,4})\s*adet\)", a)
    if m:
        n, w = int(m.group(1)), 0.95
    if n is None:
        m = re.search(r"(?<![\d.,x/])\b(\d{1,4})\s*adet\b", a)
        if m:
            n, w = int(m.group(1)), 0.85
    if n is None:
        m = re.search(r"\b(\d{1,4})\s*['’]?\s*(?:li|lu)\b", a)
        if m:
            n, w = int(m.group(1)), 0.8
    if n is not None and n > 0:
        hit = _first([str(n), "%d Adet" % n], sec)
        if hit:
            return hit, w, "ad"
        hit = _opt("Diğer", sec)
        return (hit, 0.4, "sabit") if hit else (None, 0.0, None)
    hit = _first(["1", "1 Adet"], sec)
    return (hit, 0.8, "ad") if hit else (None, 0.0, None)


_UNIT = [("ml", "ML"), ("cc", "ML"), ("lt", "L"), ("litre", "L"), ("l", "L"), ("kg", "KG")]


def _h_urun_miktari(a, sec):
    m = re.search(r"(?<![a-z0-9.,])(\d{1,4}(?:[.,]\d+)?)\s*(ml|cc|lt|litre|kg|l)\b", a)
    if m:
        n = _num(m.group(1))
        u = dict(_UNIT)[m.group(2)]
        cands = ["%s %s" % (n, u), "%s%s" % (n, u)]
        if u == "L" and n < 1:
            cands.append("%s ML" % _num(n * 1000))
        if u == "ML" and n >= 1000 and n % 1000 == 0:
            cands.append("%s L" % _num(n / 1000))
        hit = _first(cands, sec)
        if hit:
            return hit, 0.95, "ad"
        hit = _opt("Diğer", sec)
        return (hit, 0.4, "sabit") if hit else (None, 0.0, None)
    hit = _opt("Diğer", sec)
    return (hit, 0.3, "sabit") if hit else (None, 0.0, None)


def _h_uzunluk(a, sec):
    m = re.search(r"(?<![a-z0-9.,])(\d{1,4}(?:[.,]\d+)?)\s*(?:m|mt|mtr|metre)\b", a)
    unit = "M"
    if not m:
        m = re.search(r"(?<![a-z0-9.,])(\d{1,4}(?:[.,]\d+)?)\s*cm\b", a)
        unit = "CM"
    if m:
        n = _num(m.group(1))
        cands = ["%s %s" % (n, unit), "%s %s" % (n, "Metre" if unit == "M" else "Cm"), "%s%s" % (n, unit)]
        hit = _first(cands, sec)
        if hit:
            return hit, 0.92, "ad"
        hit = _opt("Diğer", sec)
        return (hit, 0.4, "sabit") if hit else (None, 0.0, None)
    hit = _opt("Diğer", sec)
    return (hit, 0.3, "sabit") if hit else (None, 0.0, None)


_GUC_ACIK = [
    (r"\bhavali\b|\bpnomatik\b", "Havalı"),
    (r"\bakulu\b|\baku\b", "Akülü"),
    (r"\bsarjli\b", "Şarjlı"),
    (r"\belektrik(?:li)?\b", "Elektrik"),
    (r"\bbarutlu\b", "Barutlu"),
    (r"\bmekanik\b|\bel tipi\b|\bmanuel\b", "Mekanik"),
]
_GUC_EL = r"zimba|keser|yagdanlik|punc|\bpim\b|kayis|cekic|kerpeten|pense|\bel\b|cakma"
_GUC_AKS = r"\bsapi\b|\bsap\b|hortum|yedek|adapt|kilif|uc\b|ucu\b"


def _h_guc_turu(a, sec):
    for rx, val in _GUC_ACIK:
        if re.search(rx, a):
            hit = _opt(val, sec)
            if hit:
                return hit, 0.92, "ad"
    if re.search(_GUC_AKS, a):
        hit = _opt("Diğer", sec)
        return (hit, 0.5, "ad") if hit else (None, 0.0, None)
    if re.search(_GUC_EL, a):
        hit = _opt("Mekanik", sec)
        if hit:
            return hit, 0.7, "ad"
    hit = _opt("Diğer", sec)
    return (hit, 0.4, "sabit") if hit else (None, 0.0, None)


_RENK = [
    ("siyah", "Siyah"), ("kirmizi", "Kırmızı"), ("sari", "Sarı"), ("mavi", "Mavi"), ("yesil", "Yeşil"),
    ("beyaz", "Beyaz"), ("turuncu", "Turuncu"), ("gri", "Gri"), ("kahverengi", "Kahverengi"), ("kahve", "Kahverengi"),
    ("seffaf", "Şeffaf"), ("lacivert", "Lacivert"), ("pembe", "Pembe"), ("mor", "Mor"), ("gumus", "Gümüş"),
    ("altin", "Altın"), ("gold", "Altın"), ("krom", "Krom"), ("antrasit", "Antrasit"), ("bordo", "Bordo"),
    ("turkuaz", "Turkuaz"), ("fusya", "Fuşya"),
]


_RENK_DISLA = re.compile(
    r"\b(?:altin|gold)[\s-]+seri\w*|"
    r"\b(?:siyah|beyaz|gri|altin|gold|gumus|krom)\s+(?:oksit\w*|nikel\w*|krom\w*|kaplama\w*|kapli|boyali|vanadyum|molibden)\b|"
    r"\b(?:altin|gold|gumus)\s+kaplama\w*|\bkrom\s+(?:celik|vanadyum|molibden)\b")


def _h_renk(a, sec):
    found = []
    a = _RENK_DISLA.sub(" ", a)
    for pos, (k, v) in sorted(
        ((m.start(), (k, v)) for k, v in _RENK for m in re.finditer(r"(?<![a-z])" + k + r"(?![a-z])", a)),
        key=lambda x: x[0],
    ):
        if v not in found:
            found.append(v)
    if found:
        if len(found) > 1:
            hit = _opt(" - ".join(found[:2]), sec)
            if hit:
                return hit, 0.85, "ad"
        for v in found:
            hit = _opt(v, sec)
            if hit:
                return hit, 0.9 if len(found) == 1 else 0.7, "ad"

    hit = _first(["Görseldeki Renk", "Diğer"], sec)
    return (hit, 0.4, "sabit") if hit else (None, 0.0, None)


_MAT = [
    (r"\bpvc\b", ["Pvc", "Plastik"]), (r"\bkaucuk\b|\blastik\b", ["Kauçuk"]), (r"\bsilikon(?:lu)?\b", ["Silikon"]),
    (r"\bpoliuretan\b|\bpu\b", ["Poliüretan"]), (r"\bpolietilen\b", ["Polietilen"]),
    (r"\bpaslanmaz\b|\binox\b", ["Paslanmaz Çelik", "Çelik", "Metal"]), (r"\bcelik\b|\bhss\b|\bcrv\b", ["Çelik", "Metal"]),
    (r"\bpirinc\b", ["Pirinç", "Metal"]), (r"\bbakir\b", ["Bakır", "Metal"]), (r"\baluminyum\b", ["Alüminyum", "Metal"]),
    (r"\bmetal(?:ik)?\b", ["Metal"]), (r"\bplastik\b", ["Plastik", "Dayanıklı Plastik"]), (r"\bahsap\b", ["Ahşap"]),
    (r"\bnaylon\b", ["Naylon", "Plastik"]), (r"\bbez\b", ["Bez"]), (r"\bcam\b", ["Cam"]),
]


def _h_materyal(a, sec):
    for rx, cands in _MAT:
        if re.search(rx, a):
            hit = _first(cands, sec)
            if hit:
                return hit, 0.88, "ad"
    hit = _opt("Diğer", sec)
    return (hit, 0.4, "sabit") if hit else (None, 0.0, None)


_UC = [
    (r"kontrol kalemi|test kalemi", ["Kontrol Kalemi"], 0.95),
    (r"\bklips", ["Klips"], 0.9),
    (r"bits tutucu|bitsli", ["Bits Tutucu", "Bits"], 0.9),
    (r"\bbits?\b", ["Bits"], 0.85),
    (r"\btorx\b|\bstar\b", ["Torx"], 0.92),
    (r"\ballen\b", ["Allen"], 0.92),
    (r"\balyan\b", ["Alyan"], 0.9),
    (r"\baltigen\b|\baltigon\b", ["Altıgen"], 0.9),
    (r"\bcatal\b", ["Çatal"], 0.9),
    (r"\btri[- ]?wing\b|\btriwing\b|\bucgen\b", ["Tri-Wing", "Üçgen"], 0.85),
    (r"\bdegisken\b", ["Değişken"], 0.8),
]
_UC_BAGLAM = re.compile(r"tornavida|\bbits?\b|\buc\b|\bucu\b|\bucl\w*|sungu|klemens|kalem|lokma")
_DUZ = r"\bduz\b|\bsl\s?\d*\b|\bflat\b|\bslotted\b"
_YILDIZ = r"\byildiz\b|\bph\s?\d*\b|\bphill?ips\b"
_PZ = r"\bpz\s?\d*\b|\bpozidriv\b"

_UC_AILELER = {"torx": r"\btorx\b|\bstar\b", "allen": r"\ballen\b|\balyan\b|\bhex\b|\baltigen\b|\baltigon\b",
               "triwing": r"\btri[- ]?wing\b|\btriwing\b|\bucgen\b"}


def _h_uc_sekli(a, sec):
    if re.search(r"\bcanak\b|\btas\b|\bkum\b|\bmiknatis\b", a):

        hit = _first(["Standart", "Diğer"], sec)
        return (hit, 0.3, "sabit") if hit else (None, 0.0, None)
    ozel = [k for k, rx in _UC_AILELER.items() if re.search(rx, a)]
    ortak = [x for x in (_DUZ, _YILDIZ, _PZ) if re.search(x, a)]
    if len(ozel) >= 2 or (ozel and ortak):
        return None, 0.0, None
    for rx, cands, w in _UC:
        if re.search(rx, a):
            if cands[0] in ("Klips", "Çatal") and not _UC_BAGLAM.search(a):
                continue
            hit = _first(cands, sec)
            if hit:
                return hit, w, "ad"
    duz, yildiz, pz = re.search(_DUZ, a), re.search(_YILDIZ, a), re.search(_PZ, a)
    if duz and (yildiz or pz):
        hit = _first(["Düz - Pozidriv"] if (pz and not yildiz) else ["Düz - Yıldız"], sec)
        if hit:
            return hit, 0.88, "ad"
    if pz:
        hit = _first(["Pozidriv", "Pz"], sec)
        if hit:
            return hit, 0.9, "ad"
    if yildiz:
        hit = _opt("Yıldız", sec)
        if hit:
            return hit, 0.92, "ad"
    if duz:
        hit = _opt("Düz", sec)
        if hit:
            return hit, 0.92, "ad"
    if re.search(r"\blokma\b|\blokmali\b", a):
        hit = _opt("Lokma", sec)
        if hit:
            return hit, 0.85, "ad"
    if re.search(r"\bklemens\b", a):
        hit = _opt("Klemens", sec)
        if hit:
            return hit, 0.7, "ad"
    if re.search(r"\bset(?:i)?\b|\btakim\b", a):
        hit = _opt("Set", sec)
        if hit:
            return hit, 0.55, "ad"

    hit = _first(["Standart", "Diğer"], sec)
    return (hit, 0.5, "sabit") if hit else (None, 0.0, None)


_ZIMPARA_CAP = {100, 105, 115, 125, 150, 178, 180, 200, 230}
_KUM_ISARET = re.compile(r"\b(?:kum|sc|nk|zr)\b")
_KUM_DISK = re.compile(r"\b(?:nk|sc|zr)\b|cirtli|fiber|flap|\bdisk")
_KUM_ARALIK = re.compile(r"(?<![\d.,])\d{2,4}\s*(?:[-–—+&,]|\bve\b)\s*\d{2,4}\s*kum\b")
_KUM_UCLU = re.compile(r"(?<![\d.,/])\d{2,4}\s*/\s*\d{2,4}\s*/\s*\d{2,4}(?![\d])")


def _kum_numarasi(a):

    if _KUM_ARALIK.search(a) or _KUM_UCLU.search(a):
        return None
    kumlar = {int(x) for x in re.findall(r"(?<![\d.,])(\d{2,4})\s*kum\b", a)}
    if len(kumlar) > 1:
        return None
    if kumlar:
        g = next(iter(kumlar))
        m = re.search(r"(?<![\d.,/])(\d{2,4})\s*/\s*%d\s*kum\b" % g, a)
        if m and int(m.group(1)) not in _ZIMPARA_CAP:
            return None
        if m and g in _ZIMPARA_CAP and int(m.group(1)) != g and not _KUM_DISK.search(a):
            return None
        return g, 0.9
    m = re.search(r"(?<![\d.,/])(\d{2,4})\s*/\s*(\d{2,4})(?![\d./])", a)
    if m:
        cap, g = int(m.group(1)), int(m.group(2))
        if cap in _ZIMPARA_CAP and _KUM_ISARET.search(a):
            return g, 0.9
        if cap in _ZIMPARA_CAP and g not in _ZIMPARA_CAP:
            return g, 0.7
        return None
    m = re.search(r"\b\d{3}\s*x\s*(\d{2,4})(?!\d)\s*(?:nk|sc|zr)\b", a)
    if m:
        return int(m.group(1)), 0.8
    m = re.search(r"\bmm\s+(\d{2,3})\s*(?:nk|sc|zr)\b", a)
    if m:
        return int(m.group(1)), 0.75
    return None


def _h_model(a, kat, sec):

    if kat == "1001679" or re.search(r"zimpara|\bflap\b|fiber disk", a):
        r = _kum_numarasi(a)
        if r is not None and 16 <= r[0] <= 2500:
            return "%d KUM" % r[0], r[1], "ad"
    return None, 0.0, None


SABIT_GUVEN = 0.85
HAZIRLIK_SURESI_GUN = 1
TESLIMAT_SABLONU = "Sürat"

_TEMEL_MASTER = {
    "stok kodu": ("KOD",), "model kodu": ("KOD",), "urun adi": ("Ürün Adı",), "urun aciklamasi": ("Ürün Açıklaması",),
    "piyasa satis fiyati (kdv dahil)": ("Fiyat",), "n11 satis fiyati (kdv dahil)": ("Fiyat",), "stok": ("Stok",),
    "gorsel 1": ("Görsel 1",), "barkod (gtin,ean)": ("BARKOD",), "para birimi": ("Para Birimi",),
}


def cikar(alan_etiketi, urun_adi, kategori, secenekler=None, master_satiri=None):
    lbl = _lbl(alan_etiketi)
    a = fold(urun_adi)
    kid = kategori_id(kategori)
    sec = [str(x).strip() for x in secenekler] if secenekler else None
    ms = master_satiri or None


    if lbl == "para birimi":
        return "TRY", 0.98, "sabit"
    if lbl == "kdv orani":

        v = _mget(ms, "KDV Oranı", "KDV")
        try:
            n = int(float(str(v).replace("%", "").replace(",", "."))) if v is not None else None
        except ValueError:
            n = None
        if n in (0, 1, 8, 10, 18, 20):
            return n, 0.95, "master"
        return 20, SABIT_GUVEN, "sabit"
    if lbl == "hazirlik suresi":


        v = _mget(ms, "Hazırlık Süresi")
        try:
            if v is not None and 1 <= int(float(str(v))) <= 10:
                return int(float(str(v))), SABIT_GUVEN, "master"
        except ValueError:
            _uyari.kaydet("n11", "Hazırlık Süresi sayısal değil (kaymış MASTER kolonu): %r" % (str(v)[:20],))
        return HAZIRLIK_SURESI_GUN, SABIT_GUVEN, "sabit"
    if lbl == "teslimat sablonu ismi":

        v = _mget(ms, "Teslimat Şablonu İsmi")
        if v is not None and str(v).strip() and not str(v).strip().isdigit() and (not sec or _opt(v, sec)):
            return (_opt(v, sec) if sec else str(v).strip()), SABIT_GUVEN, "master"
        if sec:
            hit = _opt(TESLIMAT_SABLONU, sec)
            if hit is None and len(sec) == 1:
                hit = sec[0]
            return (hit, SABIT_GUVEN, "sabit") if hit else (None, 0.0, None)
        return TESLIMAT_SABLONU, 0.75, "sabit"
    if lbl == "kategori":
        if kid:
            return kid, 0.98, "master" if ms and _mget(ms, "Kategori") else "sabit"
        cid, conf = _kategori_tahmin(urun_adi)
        return (cid, round(min(0.85, conf), 2), "ad") if cid else (None, 0.0, None)


    if lbl in _TEMEL_MASTER:
        v = _mget(ms, *_TEMEL_MASTER[lbl])
        if lbl == "urun adi":
            v = v if v is not None else urun_adi
            return (re.sub(r"\s+", " ", str(v)).strip(), 0.98, "master" if ms else "ad") if v else (None, 0.0, None)
        if lbl == "urun aciklamasi" and v is not None:
            return strip_html(v), 0.9, "master"
        if lbl == "para birimi":
            return "TRY", 0.98, "sabit"
        if v is not None:
            return v, 0.98, "master"
        return None, 0.0, None

    if lbl == "marka":
        mm = _mget(ms, "Marka")
        if mm is not None and fold(mm).strip() in ("diger", "digeri", "belirtilmemis"):
            mm = None
        if mm is not None:
            v = _marka_n11(mm, sec)
            if v:
                return v, 0.97, "master"
            return str(mm).strip(), 0.7, "master"
        for rx, b in _MARKA_AD:
            if re.search(rx, a):
                return _marka_n11(b, sec) or b, 0.8, "ad"
        return None, 0.0, None


    if lbl == "adet":
        return _h_adet(a, sec)
    if lbl == "urun miktari":
        return _h_urun_miktari(a, sec)
    if lbl == "uzunluk":
        return _h_uzunluk(a, sec)
    if lbl == "guc turu":
        return _h_guc_turu(a, sec)
    if lbl == "renk":
        return _h_renk(a, sec)
    if lbl == "materyal":
        return _h_materyal(a, sec)
    if lbl == "uc sekli":
        return _h_uc_sekli(a, sec)
    if lbl == "model":
        return _h_model(a, kid, sec)
    return None, 0.0, None


ZORUNLU_TEMEL = ["Stok Kodu", "Model Kodu", "Marka", "Kategori", "Para Birimi", "Ürün Adı", "Ürün Açıklaması",
                 "Piyasa Satış Fiyatı (KDV Dahil)", "N11 Satış Fiyatı (KDV Dahil)", "Stok", "KDV Oranı", "Görsel 1",
                 "Hazırlık Süresi", "Teslimat Şablonu İsmi"]
ZORUNLU_OZNITELIK = {
    "1001073": ["Adet"], "1001583": ["Materyal", "Renk"], "1001630": ["Model", "Uç Şekli"], "1001679": ["Model"],
    "1001680": ["Güç Türü", "Model"], "1002860": ["Ürün Miktarı"], "1003309": ["Renk"], "1222204": ["Uzunluk"],
}
