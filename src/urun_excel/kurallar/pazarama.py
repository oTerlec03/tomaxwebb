import re

from . import _uyari

KDV_GECERLI = (0, 1, 10, 20)
KDV_VARSAYILAN = 20
KDV_VARSAYILAN_GUVEN = 0.80


SABIT_BEYAN_TAVAN = 0.85


_TR = str.maketrans({"İ": "i", "I": "i", "ı": "i", "Ş": "s", "ş": "s", "Ğ": "g", "ğ": "g",
                     "Ü": "u", "ü": "u", "Ö": "o", "ö": "o", "Ç": "c", "ç": "c"})


def fold(s):

    if s is None:
        return ""
    return re.sub(r"\s+", " ", str(s).translate(_TR).lower()).strip()


def _num(s):
    try:
        return float(str(s).replace(",", "."))
    except ValueError:
        return None


def _fmt(x):

    if x is None:
        return None
    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    return ("%g" % x)


def _kw(n, *words):

    for w in words:
        if re.search(r"(?<![a-z0-9])" + w, n):
            return True
    return False


def _kw_exact(n, *words):
    for w in words:
        if re.search(r"(?<![a-z0-9])" + w + r"(?![a-z0-9])", n):
            return True
    return False


def _pick(opts, *cands):

    for c in cands:
        if c is None:
            continue
        if opts is None:
            return str(c)
        fc = fold(c)
        for o in opts:
            if fold(o) == fc:
                return o
    return None


KATEGORI_ALIAS = {
    "percin": "Perçin, Perçin Tabancası",
    "matkap aparatlari / mandrenler": "Mandren, Matkap Aparatları",
    "matkap aparatlari mandrenler": "Mandren, Matkap Aparatları",
}
_DATE_RE = re.compile(r"\d{2}\.\d{2}\.\d{2}-\d{2}\.\d{2}(-\d+)?(\.xlsx)?$")


KATEGORI_UUID = {'Allen Anahtarları': 'e10c8842-4b9d-46fa-a28d-6c94c1290659',
 'Alyan, Lokma Takımı': 'e10c8842-4b9d-46fa-a28d-6c94c1290659',
 'Anahtar': 'a13a897b-9a4c-45c7-b3a8-a1cf8c7d8b65',
 'Boru Anahtarı': '35891e06-f07c-4f8a-9985-75327b843217',
 'Budama Makası': 'ca050073-9e0c-4cf1-b69c-38491c10a1c1',
 'Budama Testeresi': '4334ae6a-318b-4a96-9604-25ef6e055ce8',
 'Cam Vantuzu': 'a5910548-f927-41ca-9d93-872d5f7eb389',
 'Daire Testere Bıçakları': '5e6d664e-d343-4c06-a717-8879ca7ac07c',
 'Dekupaj Testere Bıçakları': 'b747149c-47a9-44c8-99d1-ff1a99f7d464',
 'Delik Açma Testeresi': '6a3d10ba-e435-4349-9d5c-7100cc3d31f1',
 'El Feneri': '95f8ab4d-d5d5-4cb8-b396-68dbf8613699',
 'El Zımparası, Seti': '5fb4382d-8129-4273-8b31-3d257f3f87b7',
 'Eğe, Eğe Seti': 'fa9ee8a1-ea04-4681-bcf1-7434e5f4ea11',
 'Fren Bakım Spreyi': 'de63f7d2-69ae-408b-ba8c-c3727805778e',
 'Freze': '0a9e129b-7b36-428e-b58b-0bcea542566e',
 'Fırça, Süpürge': '4632a4be-bb2b-4781-8681-34c3f2d358cc',
 'Grup Priz, Uzatma Kablosu': 'c73d4740-e831-413c-83d1-ec808c1f9571',
 'Gönye': 'c1d3f7dd-2379-4464-ba6e-1a894e988b0a',
 'Hidrofor, Pompa': '10025db6-6c45-48ba-9afb-3f7e60074e51',
 'Kablo Toplayıcı, Kablo Klips': '3e6e3914-8279-4214-ac80-ea2ed221f57b',
 'Kapı Kilidi': 'f8ab2828-e977-4ec5-a02e-7978e099f8b5',
 'Kargaburun': 'f11e9ba6-6ae2-429f-91cf-113e63c22786',
 'Kelepçe, Mengene': 'cc37e19d-49a1-4828-ae58-79e843c5164c',
 'Kerpeten': '7023f367-69e3-414a-b62d-c39e696fc8e7',
 'Kesici Disk': '7cc2f844-fd2e-4a78-a047-c3ce1771648d',
 'Kesici Makas': 'a24d3283-393a-4ccb-a5fc-8b0794825722',
 'Kombine Anahtar': '27c27833-14d5-4ad8-becf-850b2962867a',
 'Kompresör Hava Tabancası': '4dd15db3-5483-4e6b-8fc6-b84c8faf32b4',
 'Kontrol Kalemi': '4d8bdc5a-164c-4457-ae5a-0f107d2183de',
 'Kumpas': '75052f75-5631-4a20-bb16-b751ffb01823',
 'Maket Bıçağı': '57c73ea9-12f0-4232-b2ec-08de6948404b',
 'Mandren, Matkap Aparatları': 'e50aa7e6-7e5b-4668-868a-276bb391fec3',
 'Matkap Uçları': '79d9d17b-70ca-4ca7-9470-0d6efe8be1b8',
 'Metre': '43af20b4-0e96-44a9-9495-2e7e189955b6',
 'Mikrometre': 'db342198-645f-4715-96c3-2f01d0a18bd3',
 'Oto El Aletleri': '071f0067-8911-4323-a388-78fbfbb95b6f',
 'Panter Testere Bıçakları': 'bd4299cf-522b-4b02-a82b-c5ecaf063812',
 'Pense': '0498d72e-a1ad-43b8-a6ac-aaddd0c545a1',
 'Perçin, Perçin Tabancası': '2fbe09da-2f92-4da7-bd2b-6dcb4932b8f7',
 'Rende, Törpü': '8a498a47-b27b-4c32-9be5-1adf95be5ee6',
 'Seramik Kesme Makinesi': 'd5531489-9a30-43e9-b5ab-d0aac4ed7d28',
 'Silikon Tabancası': 'db18dc28-3cce-4ab0-b22c-da226eff97af',
 'Su Terazisi': '6bbc8611-535f-451b-8695-c8d2119a4990',
 'Takım Çantası': '38210217-b841-4368-9f13-90f10482977e',
 'Taşlama Diski': 'c6ce34a5-6397-424f-abd5-6756a848cf72',
 'Tork Anahtarı': 'bb88899f-dd7b-4f81-8f8f-a6650c9e8d33',
 'Tornavida, Tornavida Setleri': '2997cdc1-84de-40a3-963f-20217f03f7de',
 'Vida, Çivi, Somun, Dübel': 'd7f3f002-1dbf-496b-9d98-e8e4aea4a44b',
 'Vidalama Aparatları': '9ba1d835-6194-4153-b46a-950f850259aa',
 'Yan Keski': '700bd912-f103-4288-adc5-f5c276bea981',
 'Yapıştırıcı Bant': '06f358f2-6e2a-4c90-a042-23a18d9be7c5',
 'Yassı Keski': '2e896d57-56e0-4ca9-a430-83f3bd904c9f',
 'Yağdanlık': '1d934484-af05-48d5-a182-ad7894de4eee',
 'Yük Taşıma Arabaları': '2d96a7d9-d51e-4877-89e1-b6675ef09f6d',
 'Yıldız Anahtar': 'af585e1c-9f3a-47cc-a2cf-b1ba7ffc385f',
 'Zımba, Çivileme Tabancaları': '0bf2932d-d39c-4375-b89c-a0c0a7fddda8',
 'Zımpara Uçları': '30ac0af6-5476-45ca-9f4e-c56bbcf0f312',
 'Çekiç, Keser': 'd037120b-7e1a-4ffd-8f8a-a7d5d8b0b2fc',
 'Çizgi Hizalama': '4ec3a0ca-9355-499a-b240-393981fcb8aa',
 'Çok Amaçli Set': 'aad64689-aa1e-45c9-8bef-1e6994fee0f1',
 'İki Ağızlı Anahtar': 'c01747ae-cef3-4f5f-8cd8-95fc081cf7b0',
 'İngiliz Anahtarı': 'a99eaa20-22bb-45d6-9f97-61d4d8ae08e1',
 'İskarpela, İskarpela Seti': '61f98935-454f-4939-9f5b-df0cf3b5023c',
 'İşkence': 'bb861cc7-0327-412d-857d-512174dc8172',
 'Şerit Testere': '59e0a928-34cc-49f4-9f49-b912a610df08'}

_SECENEK_KATALOG = {('Allen Anahtarları', 'Paket içi Ürün Adedi'): ['20',
                                                 '35',
                                                 '34',
                                                 '5',
                                                 '48',
                                                 '43',
                                                 '13',
                                                 '19',
                                                 '30',
                                                 '38',
                                                 '4',
                                                 '6',
                                                 '28',
                                                 '41',
                                                 '46',
                                                 '27',
                                                 '49',
                                                 '39',
                                                 '17',
                                                 '45',
                                                 '3',
                                                 '23',
                                                 '1',
                                                 '9',
                                                 '15',
                                                 '40',
                                                 '42',
                                                 '29',
                                                 '36',
                                                 '8',
                                                 '11',
                                                 '47',
                                                 '50 Üzeri',
                                                 '37',
                                                 '32',
                                                 '25',
                                                 '22',
                                                 '18',
                                                 '44',
                                                 '33',
                                                 '7',
                                                 '24',
                                                 '2',
                                                 '16',
                                                 '12',
                                                 '14',
                                                 '26',
                                                 '31',
                                                 '21',
                                                 '10'],
 ('Alyan, Lokma Takımı', 'Paket içi Ürün Adedi'): ['20',
                                                   '35',
                                                   '34',
                                                   '5',
                                                   '48',
                                                   '43',
                                                   '13',
                                                   '19',
                                                   '30',
                                                   '38',
                                                   '4',
                                                   '6',
                                                   '28',
                                                   '41',
                                                   '46',
                                                   '27',
                                                   '49',
                                                   '39',
                                                   '17',
                                                   '45',
                                                   '3',
                                                   '23',
                                                   '1',
                                                   '9',
                                                   '15',
                                                   '40',
                                                   '42',
                                                   '29',
                                                   '36',
                                                   '8',
                                                   '11',
                                                   '47',
                                                   '50 Üzeri',
                                                   '37',
                                                   '32',
                                                   '25',
                                                   '22',
                                                   '18',
                                                   '44',
                                                   '33',
                                                   '7',
                                                   '24',
                                                   '2',
                                                   '16',
                                                   '12',
                                                   '14',
                                                   '26',
                                                   '31',
                                                   '21',
                                                   '10'],
 ('Anahtar', 'Anahtar Sayısı'): ["4'lü",
                                 "3'lü",
                                 "2'li",
                                 '5',
                                 "6'lı",
                                 '4',
                                 '6',
                                 'Tekli',
                                 '3',
                                 '1',
                                 '8',
                                 '7',
                                 '2',
                                 "5'li"],
 ('Anahtar', 'Dimmerli'): ['Hayır', 'Evet'],
 ('Anahtar', 'Işık Kısma Ayarı'): ['Yok', 'Var'],
 ('Anahtar', 'Renk'): ['Siyah',
                       'Gri - Siyah',
                       'Kahverengi',
                       'Beyaz - Gri',
                       'Inox',
                       'Krem',
                       'Mor',
                       'Fildişi',
                       'Haki',
                       'Antrasit',
                       'Bordo',
                       'Gri',
                       'Bej',
                       'Yeşil',
                       'Dore',
                       'Çok Renkli',
                       'Meşe',
                       'Gümüş',
                       'Sarı',
                       'Titanyum',
                       'Kırmızı - Yeşil',
                       'Lacivert',
                       'Mavi',
                       'Metalik',
                       'Açık Gri',
                       'Ekru',
                       'Altın',
                       'Füme',
                       'Beyaz',
                       'Pembe',
                       'Turuncu',
                       'Kırmızı',
                       'Bakır',
                       'Sarı - Siyah',
                       'Turkuaz'],
 ('Anahtar', 'Çerçeve Seçeneği'): ['Çerçeveli', 'Çerçevesiz'],
 ('Anahtar', 'Ürün Türü'): ['Çerçeve', 'Anahtar', 'Çerçeve + Anahtar'],
 ('Budama Makası', 'Akü Voltajı'): ['3.6 V'],
 ('Budama Makası', 'Akülü'): ['Hayır', 'Evet'],
 ('Budama Makası', 'Ağırlık'): ['1000 gr üzeri',
                                '500 - 1000 gr',
                                '180 - 250 gr',
                                '311 - 500 gr',
                                '296 - 310 gr',
                                '251 - 295 gr'],
 ('Budama Makası', 'Kesme Çapı'): ['26 - 35 mm',
                                   '23 - 30 mm',
                                   '55 mm üzeri',
                                   '0 - 25 mm',
                                   '46 - 55 mm',
                                   '36 - 45 mm'],
 ('Budama Makası', 'Makas Boyu'): ['0 - 80 mm', '81 - 195 mm', '216 mm ve üzeri', '196 - 215 mm'],
 ('Budama Makası', 'Renk'): ['Siyah',
                             'Siyah - Yeşil',
                             'Çok Renkli',
                             'Gümüş',
                             'Sarı',
                             'Mavi',
                             'Turuncu',
                             'Kırmızı'],
 ('Budama Testeresi', 'Akü Voltajı'): ['10.8 V', '3.6 V', '18 V'],
 ('Budama Testeresi', 'Bıçak Boyu'): ['6.5 cm', '15 cm'],
 ('Budama Testeresi', 'Katlanabilme Özelliği'): ['Yok', 'Var'],
 ('Budama Testeresi', 'Kullanım Tipi'): ['Sol El', 'Sağ El', 'Sağ El + Sol El'],
 ('Budama Testeresi', 'Kılıf'): ['Yok', 'Var'],
 ('Budama Testeresi', 'Led Aydınlatma'): ['Hayır'],
 ('Budama Testeresi', 'Renk'): ['Siyah - Yeşil',
                                'Siyah - Yeşil - Kırmızı',
                                'Siyah - Yeşil - Kırmızı - Gümüş',
                                'Siyah - Yeşil - Paslanmaz Çelik',
                                'Yeşil',
                                'Paslanmaz Çelik'],
 ('Budama Testeresi', 'Testere Bıçağı Tipi'): ['Düz', 'Kavisli'],
 ('Budama Testeresi', 'Uzunluk'): ['26 - 35 cm', '21 - 25 cm', '0 - 20 cm', '35 cm üstü'],
 ('Daire Testere Bıçakları', 'Renk'): ['Siyah',
                                       'Kahverengi',
                                       'Gri - Paslanmaz Çelik',
                                       'Çok Renkli',
                                       'Paslanmaz Çelik'],
 ('Daire Testere Bıçakları', 'Uyumlu Marka'): ['Bosch'],
 ('Dekupaj Testere Bıçakları', 'Led Aydınlatma'): ['Hayır'],
 ('Dekupaj Testere Bıçakları', 'Renk'): ['Siyah',
                                         'Siyah - Yeşil',
                                         'Siyah - Kırmızı',
                                         'Mavi - Paslanmaz Çelik',
                                         'Siyah - Mavi - Paslanmaz Çelik',
                                         'Gri',
                                         'Siyah - Gri',
                                         'Çok Renkli',
                                         'Beyaz',
                                         'Mavi - Gri'],
 ('Dekupaj Testere Bıçakları', 'Uyumlu Marka'): ['Bosch'],
 ('Dekupaj Testere Bıçakları', 'Uyumlu Model'): ['Acz 85 Ec', 'Aiz 10 Ab'],
 ('Delik Açma Testeresi', 'Renk'): ['Paslanmaz Çelik', 'Siyah - Mavi'],
 ('Delik Açma Testeresi', 'Ölçü'): ['61 - 80 mm Arası',
                                    '41 - 60 mm Arası',
                                    '101 - 130 mm Arası',
                                    '300 mm Üzeri',
                                    '81 - 100 mm Arası',
                                    '251 - 300 mm Arası',
                                    '181 - 250 mm Arası',
                                    '20 mm altı',
                                    '131 - 180 mm Arası',
                                    '21 - 40 mm Arası'],
 ('Delik Açma Testeresi', 'Ürün Tipi'): ['Koni', 'Panç'],
 ('El Feneri', 'Renk'): ['Siyah',
                         'Açık Turkuaz',
                         'Gri - Siyah',
                         'Eflatun',
                         'Gül Kurusu',
                         'Lacivert - Mavi - Kırmızı',
                         'Kahverengi - Bej',
                         'Beyaz - Altın',
                         'Koyu Beyaz',
                         'Siyah - Lacivert',
                         'Siyah - Sarı',
                         'Sarı - Beyaz',
                         'Siyah - Beyaz',
                         'Kırmızı - Lacivert',
                         'Lacivert - Sarı',
                         'Sarı - Kırmızı',
                         'Siyah - Yeşil',
                         'Yeşil - Siyah',
                         'Mavi - Turuncu',
                         'Siyah - Turuncu',
                         'Kırmızı - Siyah',
                         'Fuşya',
                         'Siyah - Kırmızı',
                         'Gümüş - Gri',
                         'Siyah - Fuşya',
                         'Gri - Melanj',
                         'Antrasit - Melanj',
                         'İndigo - Melanj',
                         'Kahve - Melanj',
                         'Haki - Melanj',
                         'Bej - Melanj',
                         'Kum - Melanj',
                         'Beyaz - Gri',
                         'Bordo - Melanj',
                         'İndigo',
                         'Beyaz  - Lacivert',
                         'Kırmızı - Beyaz',
                         'Siyah - Gümüş - Sarı',
                         'Siyah - Transparan',
                         'Lacivert - Yeşil',
                         'Koyu Tarçın',
                         'Koyu Mor',
                         'Turkuaz - Gri',
                         'Siyah - Pembe',
                         'Siyah - Antrasit',
                         'Turkuaz - Mavi - Siyah',
                         'Mavi - Kırmızı',
                         'Mavi - Buz',
                         'Sarı - Yeşil',
                         'Kahverengi - Beyaz',
                         'Koyu Yeşil',
                         'Krem',
                         'Mürdüm',
                         'Mavi Petrol',
                         'Koyu Bordo',
                         'Tarçın',
                         'Gri - Beyaz',
                         'Ekru Melanj',
                         'Kahverengi - Haki',
                         'Kiremit',
                         'Zümrüt Yeşili',
                         'Mavi - Siyah',
                         'Lacivert - Beyaz',
                         'Mavi Melanj',
                         'Siyah - Bordo',
                         'Açık Deve Tüyü',
                         'Narçiçeği',
                         'Nefti',
                         'Koyu İndigo',
                         'Mavi - Yeşil',
                         'Açık Gri - Gri - Koyu Gri',
                         'Beyaz - Yeşil',
                         'Taş',
                         'Siyah - Koyu Gri',
                         'Mor',
                         'Koyu Haki',
                         'Siyah - Kırmızı - Mavi',
                         'Gri - Mavi - Siyah',
                         'Bordo - Gri',
                         'Koyu Kahve',
                         'Siyah - Çok Renkli',
                         'Fıstık',
                         'Yeşil Melanj',
                         'Kum Rengi',
                         'Koyu Lacivert',
                         'Fildişi',
                         'Açık Bordo',
                         'Koyu Taş',
                         'Haki',
                         'Koyu Taba',
                         'Antrasit',
                         'Koyu Füme',
                         'Siyah - Beyaz - Kırmızı',
                         'Lacivert Melanj',
                         'Bordo',
                         'Somon',
                         'Yeşil - Gri',
                         'Petrol',
                         'Açık Sarı',
                         'Açık Beyaz',
                         'Bronz',
                         'Koyu Turuncu',
                         'Gri',
                         'Yağ Yeşili',
                         'Lacivert - Sarı - Mavi',
                         'Fuşya Melanj',
                         'Siyah - Gri',
                         'Açık İndigo',
                         'Kırmızı - Mavi',
                         'Lacivert - Mavi - Sarı',
                         'Mercan',
                         'Mint',
                         'Koyu Antrasit',
                         'Koyu Bej',
                         'Kırmızı - Sarı',
                         'Beyaz - Mavi',
                         'Koyu Somon',
                         'Neon Yeşil',
                         'Beyaz - Pembe',
                         'Gri - Turuncu',
                         'Mürdüm - Antrasit',
                         'Koyu Sarı',
                         'Pembe - Beyaz - Altın',
                         'Açık Yeşil',
                         'Açık Mor',
                         'Bej',
                         'Lacivert - Siyah',
                         'Lila Melanj',
                         'Pudra',
                         'Mor Melanj',
                         'Yeşil',
                         'Çivit Mavisi',
                         'Mavi - Mor',
                         'Dore',
                         'Açık Kırmızı',
                         'Kahve',
                         'Beyaz - Fuşya',
                         'Açık Mint',
                         'Çok Renkli',
                         'Gri - Yeşil',
                         'Açık Mavi - Beyaz',
                         'Beyaz - Gümüş',
                         'Açık Siyah',
                         'Koyu Lila',
                         'Nane',
                         'Çimen',
                         'Kırmızı - Beyaz - Siyah',
                         'Gümüş',
                         'Şeftali',
                         'Koyu Nefti',
                         'Gri - Fuşya',
                         'Sarı',
                         'Pembe - Beyaz',
                         'Sarı - Lacivert',
                         'Lila - Beyaz',
                         'Çağla',
                         'Deve Tüyü',
                         'Mint Melanj',
                         'Mavi - Sarı',
                         'Siyah - Kahverengi',
                         'Koyu Kemik',
                         'Gri - Kırmızı',
                         'Beyaz Melanj',
                         'Vizon Melanj',
                         'Kırmızı - Yeşil',
                         'Fındık',
                         'Koyu Gri',
                         'Şarap',
                         'Neon Pembe',
                         'Kırmızı - Gri',
                         'Gri - Beyaz - Pembe',
                         'Açık Taş',
                         'Beyaz - Gri - Siyah',
                         'Lacivert - Koyu Gri',
                         'Ekru - Pembe - Ekru',
                         'Ekru - Mavi',
                         'Kırmızı - Siyah - Beyaz',
                         'Lacivert - Gri',
                         'Lacivert',
                         'Koyu Kiremit',
                         'Mavi',
                         'Lame',
                         'Deve Tüyü Melanj',
                         'Metalik',
                         'Turuncu - Beyaz',
                         'Açık Gri',
                         'Pembe Melanj',
                         'Taş Melanj',
                         'Platin',
                         'Koyu Gri - Açık Gri',
                         'Mürdüm - Siyah',
                         'Gri - Mavi',
                         'Açık Turuncu',
                         'Vişne',
                         'Siyah - Sarı - Mavi',
                         'Safran',
                         'Açık Vizon',
                         'Siyah - Mavi - Kırmızı',
                         'Su Yeşili',
                         'Neon Mavi',
                         'Taş Rengi',
                         'İndigo - Taş',
                         'Gri - Siyah - Beyaz',
                         'Turkuaz Melanj',
                         'Yeşil - Beyaz',
                         'Lacivert - Kırmızı',
                         'Mavi - Lacivert',
                         'Açık Antrasit',
                         'Açık Pembe',
                         'Ekru',
                         'Lacivert - Fuşya',
                         'Gri - Kahverengi',
                         'Yağ Sarısı',
                         'Limon',
                         'Bej - Altın',
                         'Koyu Toprak',
                         'Turuncu Melanj',
                         'Lacivert - Turkuaz',
                         'Beyaz - Siyah',
                         'Açık Mavi',
                         'Bej - Siyah',
                         'Açık Haki',
                         'Altın',
                         'Siyah - Beyaz - Gri',
                         'Siyah - Haki',
                         'Lacivert - Pembe',
                         'Sedef',
                         'Toprak',
                         'Ten',
                         'Siyah - Mavi - Sarı',
                         'Koyu Ekru',
                         'Kırmızı Melanj',
                         'Hardal',
                         'Koyu Pembe',
                         'Füme',
                         'Lila',
                         'Lacivert - Vizon',
                         'Neon Kırmızı',
                         'Koyu Kum',
                         'Koyu Kırmızı',
                         'Taba',
                         'Koyu Saks',
                         'Açık Nefti',
                         'Beyaz',
                         'Pembe',
                         'Pembe - Gri',
                         'Koyu Gri - Siyah',
                         'Koyu Turkuaz',
                         'Turuncu',
                         'Açık Kiremit',
                         'Vizon',
                         'Sarı Melanj',
                         'Siyah - Mavi - Yeşil',
                         'Neon Fuşya',
                         'Kırmızı',
                         'Neon Lacivert',
                         'Açık Saks',
                         'Siyah Melanj',
                         'Siyah - Mavi',
                         'Koyu Natürel',
                         'Pembe - Mor',
                         'Bordo - Beyaz',
                         'Siyah - Altın - Beyaz',
                         'Kar Melanj',
                         'Buz',
                         'Renksiz',
                         'Açık Kahve',
                         'Neon Sarı',
                         'Kurşuni',
                         'Füme Melanj',
                         'Koyu Vizon',
                         'Açık Toprak',
                         'Pembe - Mavi',
                         'Koyu Deve Tüyü',
                         'Beyaz - Siyah - Mavi',
                         'Açık Somon',
                         'Koyu Mavi',
                         'Gri - Lacivert',
                         'Açık Taba',
                         'Siyah - Mor',
                         'Pembe - Beyaz - Mavi',
                         'Neon Turuncu',
                         'Açık Lacivert',
                         'Yağ',
                         'Bakır',
                         'Sarı - Siyah',
                         'Konyak',
                         'Kemik',
                         'Lacivert - Mavi',
                         'Açık Lila',
                         'Mavi - Beyaz',
                         'Gök Mavisi',
                         'Karamel',
                         'Pembe - Siyah',
                         'Siyah - Beyaz - Ten',
                         'Saks',
                         'Mavi - Gri',
                         'Açık Bej',
                         'Mor - Beyaz',
                         'Lacivert - Kırmızı - Beyaz',
                         'Beyaz - Kırmızı',
                         'Gri - Sarı',
                         'Koyu Mint',
                         'Mürdüm - Beyaz',
                         'Tütün',
                         'Siyah - Gümüş',
                         'Koyu Gri - Beyaz',
                         'Kırmızı - Pembe',
                         'Saks Melanj',
                         'Turkuaz',
                         'Gri - Pembe',
                         'Taupe'],
 ('El Feneri', 'Ürün Türü'): ['Şarjlı', 'Pilli'],
 ('El Zımparası, Seti', 'Renk'): ['Kahverengi', 'Siyah - Sarı', 'Siyah - Yeşil', 'Kırmızı'],
 ('El Zımparası, Seti', 'Uyumlu Marka'): ['Bosch'],
 ('El Zımparası, Seti', 'Ürün Tipi'): ['Fırfır Zımpara', 'Cırt Zımpara', 'Sünger Zımpara', 'Rulo Zımpara'],
 ('Eğe, Eğe Seti', 'Eğe Diş Tipi'): ['Raspa Dişli', 'Tek Dişli', 'Çapraz Dişli'],
 ('Eğe, Eğe Seti', 'Materyal'): ['Elmas Ahşap', 'Metal Ahşap', 'Wood Ahşap'],
 ('Eğe, Eğe Seti', 'Renk'): ['Siyah - Beyaz', 'Siyah - Turuncu', 'Çok Renkli', 'Siyah - Mavi'],
 ('Eğe, Eğe Seti', 'Uyumlu Marka'): ['Bosch'],
 ('Freze', 'Led Aydınlatma'): ['Evet'],
 ('Freze', 'Motor Gücü'): ['751 - 1000 W Arası',
                           '1251 - 1500 W Arası',
                           '1001 - 1250 W Arası',
                           '151 - 300 W Arası',
                           '150 W Altı',
                           '301 - 500 W Arası',
                           '1501 - 2000 W Arası',
                           '2001 W Üzeri',
                           '501 - 750 W Arası'],
 ('Freze', 'Renk'): ['Siyah - Yeşil - Gümüş', 'Siyah - Mavi', 'Mavi - Gri'],
 ('Freze', 'Ürün Tipi'): ['Çift Kollu', 'Tek Kollu'],
 ('Fırça, Süpürge', 'Ürün Tipi'): ['Set', 'Süpürge', 'Fırça'],
 ('Grup Priz, Uzatma Kablosu', 'Akım Koruma'): ['Yok', 'Var'],
 ('Grup Priz, Uzatma Kablosu', 'Anahtar'): ['Yok', 'Var'],
 ('Grup Priz, Uzatma Kablosu', 'Kablo Uzunluğu'): ['23 m',
                                                   '18 m',
                                                   'Klemensli',
                                                   '1m altı',
                                                   '14 m',
                                                   '30 m Üzeri',
                                                   '1 - 2 m Arası',
                                                   '1 m',
                                                   '11 m',
                                                   '9 m',
                                                   '28 m',
                                                   '26 m',
                                                   '10 m',
                                                   '27 m',
                                                   '8 m',
                                                   'Kablosuz',
                                                   '20 m',
                                                   '3.5 m',
                                                   '29 m',
                                                   '13 m',
                                                   '6 m',
                                                   '3 m',
                                                   '7 m',
                                                   '4 m',
                                                   '2 m',
                                                   '5 m',
                                                   '21 m',
                                                   '15 m',
                                                   '25 m',
                                                   '24 m',
                                                   '19 m',
                                                   '16 m',
                                                   '12 m',
                                                   '2.5 m',
                                                   '17 m',
                                                   '22 m',
                                                   '1.5 m'],
 ('Grup Priz, Uzatma Kablosu', 'Priz Sayısı'): ['5',
                                                '4',
                                                '6',
                                                '3',
                                                '1',
                                                '9',
                                                'Yok',
                                                '8',
                                                '7',
                                                '2',
                                                '16',
                                                '10'],
 ('Grup Priz, Uzatma Kablosu', 'Renk'): ['Siyah',
                                         'Kahverengi',
                                         'Mor',
                                         'Haki',
                                         'Bordo',
                                         'Gri',
                                         'Bej',
                                         'Yeşil',
                                         'Çok Renkli',
                                         'Gümüş',
                                         'Sarı',
                                         'Lacivert',
                                         'Mavi',
                                         'Metalik',
                                         'Ekru',
                                         'Altın',
                                         'Beyaz',
                                         'Pembe',
                                         'Turuncu',
                                         'Kırmızı',
                                         'Turkuaz'],
 ('Grup Priz, Uzatma Kablosu', 'Zaman Ayarı'): ['Yok', 'Var'],
 ('Grup Priz, Uzatma Kablosu', 'Çocuk Koruması'): ['Yok', 'Var'],
 ('Grup Priz, Uzatma Kablosu', 'Ürün Tipi'): ['Priz', 'Uzatma Kablosu', 'Priz + Uzatma Kablosu'],
 ('Gönye', 'Renk'): ['Siyah',
                     'Kahverengi',
                     'Mor',
                     'Haki',
                     'Bordo',
                     'Gri',
                     'Bej',
                     'Yeşil',
                     'Çok Renkli',
                     'Gümüş',
                     'Sarı',
                     'Lacivert',
                     'Mavi',
                     'Metalik',
                     'Ekru',
                     'Altın',
                     'Beyaz',
                     'Pembe',
                     'Turuncu',
                     'Kırmızı',
                     'Turkuaz'],
 ('Gönye', 'Ürün Tipi'): ['Manuel', 'Dijital'],
 ('Hidrofor, Pompa', 'Motor Gücü'): ['3 hp Altı',
                                     '10 - 13 hp Arası',
                                     '1000 - 1300 W Arası',
                                     '1301 - 1500 W Arası',
                                     '13 hp Üzeri',
                                     '6 - 9 hp Arası',
                                     '4 - 5 hp Arası',
                                     '1501 - 2000 W Arası',
                                     '999 W Altı',
                                     '1100 W',
                                     '400 W',
                                     '750 W'],
 ('Hidrofor, Pompa', 'Renk'): ['Siyah',
                               'Kahverengi',
                               'Mor',
                               'Haki',
                               'Bordo',
                               'Gri',
                               'Bej',
                               'Yeşil',
                               'Çok Renkli',
                               'Gümüş',
                               'Sarı',
                               'Lacivert',
                               'Mavi',
                               'Metalik',
                               'Ekru',
                               'Altın',
                               'Beyaz',
                               'Pembe',
                               'Turuncu',
                               'Kırmızı',
                               'Turkuaz'],
 ('Hidrofor, Pompa', 'Yakıt Türü'): ['Elektrikli', 'Dizel', 'Benzinli'],
 ('Hidrofor, Pompa', 'Ürün Tipi'): ['Dalgıç Pompa', 'Bahçe Pompası', 'Santrifüj Pompa', 'Hidrofor'],
 ('Kablo Toplayıcı, Kablo Klips', 'Renk'): ['Siyah',
                                            'Kahverengi',
                                            'Şeffaf',
                                            'Mor',
                                            'Haki',
                                            'Bordo',
                                            'Gri',
                                            'Bej',
                                            'Yeşil',
                                            'Çok Renkli',
                                            'Gümüş',
                                            'Sarı',
                                            'Lacivert',
                                            'Mavi',
                                            'Metalik',
                                            'Ekru',
                                            'Altın',
                                            'Beyaz',
                                            'Pembe',
                                            'Turuncu',
                                            'Kırmızı',
                                            'Turkuaz'],
 ('Kapı Kilidi', 'Alarm'): ['Yok', 'Var'],
 ('Kapı Kilidi', 'Renk'): ['Siyah',
                           'Kahverengi',
                           'Mor',
                           'Haki',
                           'Bordo',
                           'Gri',
                           'Bej',
                           'Yeşil',
                           'Çok Renkli',
                           'Gümüş',
                           'Sarı',
                           'Lacivert',
                           'Mavi',
                           'Metalik',
                           'Ekru',
                           'Altın',
                           'Beyaz',
                           'Pembe',
                           'Turuncu',
                           'Kırmızı',
                           'Turkuaz'],
 ('Kapı Kilidi', 'Tuzaklı'): ['Hayır', 'Evet'],
 ('Kapı Kilidi', 'Ürün Tipi'): ['silindirli kilit',
                                'akıllı kilit',
                                'köşe kilit',
                                'Emniyet Kelepçesi',
                                'Barel, Kilit Göbeği',
                                'Asma Kilit',
                                'Gömme Kilit',
                                'Topuzlu Kilit',
                                'Tirajlı Kilit'],
 ('Kargaburun', 'Renk'): ['Siyah',
                          'Kahverengi',
                          'Mor',
                          'Haki',
                          'Bordo',
                          'Gri',
                          'Bej',
                          'Yeşil',
                          'Çok Renkli',
                          'Gümüş',
                          'Sarı',
                          'Lacivert',
                          'Mavi',
                          'Metalik',
                          'Ekru',
                          'Altın',
                          'Beyaz',
                          'Pembe',
                          'Turuncu',
                          'Kırmızı',
                          'Turkuaz'],
 ('Kargaburun', 'Uc Şekli'): ['Düz Uçlu', 'Sivri Uçlu'],
 ('Kargaburun', 'Ürün Tipi'): ['Düz + Yuvarlak Uçlu Kargaburun',
                               'Düz Uçlu Kargaburun',
                               'Eğri + Sivri Uçlu Kargaburun',
                               'Düz + Sivri Uçlu Kargaburun',
                               'Eğri Uçlu Kargaburun',
                               'Sivri Uçlu Kargaburun',
                               'Yuvarlak Uçlu Kargaburun'],
 ('Kelepçe, Mengene', 'Materyal'): ['Çelik', 'Alüminyum', 'Plastik'],
 ('Kelepçe, Mengene', 'Renk'): ['Siyah',
                                'Kahverengi',
                                'Mor',
                                'Haki',
                                'Bordo',
                                'Gri',
                                'Bej',
                                'Yeşil',
                                'Çok Renkli',
                                'Gümüş',
                                'Sarı',
                                'Lacivert',
                                'Mavi',
                                'Metalik',
                                'Ekru',
                                'Altın',
                                'Beyaz',
                                'Pembe',
                                'Turuncu',
                                'Kırmızı',
                                'Turkuaz'],
 ('Kelepçe, Mengene', 'Ürün Tipi'): ['Kelepçe', 'Mengene'],
 ('Kerpeten', 'Renk'): ['Siyah',
                        'Kahverengi',
                        'Mor',
                        'Haki',
                        'Bordo',
                        'Gri',
                        'Bej',
                        'Yeşil',
                        'Çok Renkli',
                        'Gümüş',
                        'Sarı',
                        'Lacivert',
                        'Mavi',
                        'Metalik',
                        'Ekru',
                        'Altın',
                        'Beyaz',
                        'Pembe',
                        'Turuncu',
                        'Kırmızı',
                        'Turkuaz'],
 ('Kerpeten', 'Uzunluk'): ['110 mm', '160 mm', '225 mm', '280 mm', '300 mm', '200 mm', '250 mm', '180 mm'],
 ('Kesici Disk', 'Kullanım Alanı'): ['Asfalt',
                                     'Döküm',
                                     'Alüminyum',
                                     'Çelik, Demir',
                                     'Seramik',
                                     'Ahşap',
                                     'Mermer, Taş, Granit'],
 ('Kesici Disk', 'Renk'): ['Siyah',
                           'Siyah - Beyaz',
                           'Siyah - Çok Renkli',
                           'Gri',
                           'Çok Renkli',
                           'Gümüş',
                           'Paslanmaz Çelik',
                           'Siyah - Gümüş'],
 ('Kesici Disk', 'Uyumlu Marka'): ['Bosch'],
 ('Kesici Disk', 'Uyumlu Model'): ['En 12413',
                                   'En 12413, Fepa, Osa',
                                   'Gsm 175',
                                   'Bosch Gsm 200, Gsm 200 D',
                                   'Universal Turbo'],
 ('Kesici Disk', 'Çap'): ['3.5 cm',
                          '11.5 cm',
                          '7.6 cm',
                          '17.5 cm',
                          '12.5 cm',
                          '115 x 22.33 mm',
                          '180x2.5x22 mm',
                          '125X3X22 mm',
                          '7.4 mm',
                          '4 cm',
                          '350 mm',
                          '230 mm',
                          '20 cm',
                          '30 cm',
                          '115 mm',
                          '300 mm',
                          '125 mm',
                          '100 mm',
                          '23 cm',
                          '15 cm',
                          '75 mm',
                          '180 mm',
                          '18 cm'],
 ('Kesici Disk', 'Çap (mm)'): ['400 mm'],
 ('Kesici Makas', 'Renk'): ['Siyah',
                            'Kahverengi',
                            'Mor',
                            'Haki',
                            'Bordo',
                            'Gri',
                            'Bej',
                            'Yeşil',
                            'Çok Renkli',
                            'Gümüş',
                            'Sarı',
                            'Lacivert',
                            'Mavi',
                            'Metalik',
                            'Ekru',
                            'Altın',
                            'Beyaz',
                            'Pembe',
                            'Turuncu',
                            'Kırmızı',
                            'Siyah - Mavi',
                            'Turkuaz'],
 ('Kombine Anahtar', 'Boyut'): ['16 mm',
                                '6 mm ve üzeri',
                                '19 mm',
                                '33 mm',
                                '15 mm',
                                '28 mm',
                                '22 mm',
                                '5 mm',
                                '11 mm',
                                '30 mm',
                                '26 mm',
                                '23 mm',
                                '27 mm',
                                '6 mm',
                                '12 mm',
                                '18 mm',
                                '14 mm',
                                '13 mm',
                                '9 mm',
                                '10 mm',
                                '31 mm',
                                '24 mm',
                                '29 mm',
                                '8 mm',
                                '36 mm Üzeri',
                                '25 mm',
                                '35 mm',
                                '17 mm',
                                '32 mm',
                                '21 mm',
                                '7 mm',
                                '34 mm',
                                '20 mm'],
 ('Kombine Anahtar', 'Paket İçi Ürün Sayısı'): ['5',
                                                '4',
                                                '6',
                                                '3',
                                                '1',
                                                '9',
                                                '8',
                                                '11',
                                                '7',
                                                '2',
                                                '12',
                                                '12 Üzeri',
                                                '10'],
 ('Kompresör Hava Tabancası', 'Hortum Uzunluğu'): ['4.1 - 6 m Arası',
                                                   '2 m Altı',
                                                   '10.1 - 15 m Arası',
                                                   '6.1 - 8 m Arası',
                                                   '15.1 m Üzeri',
                                                   '8.1 - 10 m Arası',
                                                   '2.1 - 4 m Arası'],
 ('Kompresör Hava Tabancası', 'Tabanca Boyut'): ['11 cm',
                                                 '26 cm',
                                                 '13 cm',
                                                 '27 cm',
                                                 '31 cm',
                                                 '35 cm',
                                                 '34 cm',
                                                 '8 cm',
                                                 '24 cm',
                                                 '22 cm',
                                                 '25 cm',
                                                 '10 cm',
                                                 '16 cm',
                                                 '6 cm',
                                                 '20 cm',
                                                 '36 cm Üzeri',
                                                 '30 cm',
                                                 '17 cm',
                                                 '29 cm',
                                                 '33 cm',
                                                 '32 cm',
                                                 '7 cm',
                                                 '19 cm',
                                                 '12 cm',
                                                 '23 cm',
                                                 '28 cm',
                                                 '21 cm',
                                                 '14 cm',
                                                 '15 cm',
                                                 '18 cm',
                                                 '9 cm'],
 ('Kompresör Hava Tabancası', 'Ürün Tipi'): ['Tabanca', 'Tabanca + Hortum', 'Hortum'],
 ('Kontrol Kalemi', 'Akü Voltajı'): ['1.5 V'],
 ('Kontrol Kalemi', 'Led Gösterge'): ['Yok', 'Var'],
 ('Kontrol Kalemi', 'Renk'): ['Siyah',
                              'Kahverengi',
                              'Mor',
                              'Haki',
                              'Bordo',
                              'Gri',
                              'Bej',
                              'Yeşil',
                              'Çok Renkli',
                              'Gümüş',
                              'Sarı',
                              'Lacivert',
                              'Mavi',
                              'Metalik',
                              'Ekru',
                              'Altın',
                              'Beyaz',
                              'Pembe',
                              'Turuncu',
                              'Kırmızı',
                              'Turkuaz'],
 ('Kontrol Kalemi', 'Temassız İşlem'): ['Yok', 'Var'],
 ('Kontrol Kalemi', 'Uç Tipi'): ['Düz', 'Yıldız'],
 ('Kumpas', 'Maksimum Ölçüm'): ['0-150 mm',
                                '151 - 200 mm Arası',
                                '201 - 250 mm Arası',
                                '251 - 300 mm Arası',
                                '99 mm Altı',
                                '301 mm Üzeri',
                                '100 - 150 mm Arası'],
 ('Kumpas', 'Renk'): ['Siyah',
                      'Kahverengi',
                      'Mor',
                      'Haki',
                      'Bordo',
                      'Gri',
                      'Bej',
                      'Yeşil',
                      'Çok Renkli',
                      'Gümüş',
                      'Sarı',
                      'Lacivert',
                      'Mavi',
                      'Metalik',
                      'Ekru',
                      'Altın',
                      'Beyaz',
                      'Pembe',
                      'Turuncu',
                      'Kırmızı',
                      'Turkuaz'],
 ('Kumpas', 'Çanta'): ['Yok', 'Var'],
 ('Kumpas', 'Ürün Tipi'): ['Manuel', 'Dijital'],
 ('Mandren, Matkap Aparatları', 'Anahtar'): ['Yok', 'Var'],
 ('Mandren, Matkap Aparatları', 'Renk'): ['Siyah',
                                          'Siyah - Kırmızı',
                                          'Gri',
                                          'Siyah - Metalik',
                                          'Paslanmaz Çelik',
                                          'Mavi',
                                          'Siyah - Mavi',
                                          'Siyah - Gümüş'],
 ('Mandren, Matkap Aparatları', 'Sap'): ['Yok', 'Var'],
 ('Mandren, Matkap Aparatları', 'Uyumlu Marka'): ['Bosch'],
 ('Mandren, Matkap Aparatları', 'Uyumlu Model'): ['Gbh 18V-26, Gbh 18V-26 F'],
 ('Mandren, Matkap Aparatları', 'Ürün Türü'): ['Mandren', 'Mandren Sökme Aparatı'],
 ('Matkap Uçları', 'Materyal'): ['Çelik', 'Metal'],
 ('Matkap Uçları', 'Parça Sayısı'): ['25 adet',
                                     '20',
                                     '35',
                                     '34',
                                     '5',
                                     '48',
                                     '43',
                                     '13',
                                     '19',
                                     '30',
                                     '38',
                                     '4',
                                     '6',
                                     '30 adet',
                                     '28',
                                     '41',
                                     '46',
                                     '1 adet',
                                     '27',
                                     '49',
                                     '39',
                                     '5 adet',
                                     '7 adet',
                                     '17',
                                     '2 adet',
                                     '10 Adet',
                                     '45',
                                     '3',
                                     '23',
                                     '1',
                                     '9',
                                     '15',
                                     '40',
                                     '42',
                                     '29',
                                     '36',
                                     '8',
                                     '11',
                                     '47',
                                     '37',
                                     '32',
                                     '25',
                                     '22',
                                     '6 Adet',
                                     '18',
                                     '50 ve Üzeri',
                                     '44',
                                     '33',
                                     '19 adet',
                                     '7',
                                     '24',
                                     '2',
                                     '16',
                                     '3 Adet',
                                     '12',
                                     '14',
                                     '26',
                                     '31',
                                     '21',
                                     '10'],
 ('Matkap Uçları', 'Renk'): ['Siyah',
                             'Siyah - Kırmızı - Beyaz',
                             'Bronz - Gümüş',
                             'Mavi - Paslanmaz Çelik',
                             'Siyah - Paslanmaz Çelik',
                             'Siyah - Paslanmaz Çelik - Beyaz',
                             'Paslanmaz Çelik - Beyaz',
                             'Gri',
                             'Siyah - Metalik',
                             'Gümüş',
                             'Paslanmaz Çelik',
                             'Mavi',
                             'Altın',
                             'Beyaz'],
 ('Matkap Uçları', 'Uyumlu Marka'): ['Bosch'],
 ('Matkap Uçları', 'Uyumlu Model'): ['Sds-Max', 'Aiz 28 Eb'],
 ('Matkap Uçları', 'Uzunluk'): ['142 mm',
                                '105 mm',
                                '120 mm',
                                '102 mm',
                                '109 mm',
                                '117 mm',
                                '165 mm',
                                '365 mm',
                                '101 mm',
                                '151 mm',
                                '465 mm',
                                '260 mm',
                                '720 mm',
                                '215 mm',
                                '235 mm',
                                '175 mm',
                                '210 mm',
                                '265 mm',
                                '540 mm',
                                '152 mm',
                                '380 mm',
                                '220 mm',
                                '940 mm',
                                '520 mm',
                                '740 mm',
                                '80 mm',
                                '93 mm',
                                '160 mm',
                                '58 mm',
                                '88 mm',
                                '50 mm',
                                '86 mm',
                                '350 mm',
                                '62 mm',
                                '340 mm',
                                '65 mm',
                                '600 mm',
                                '500 mm',
                                '280 mm',
                                '315 mm',
                                '115 mm',
                                '89 mm',
                                '300 mm',
                                '70 mm',
                                '310 mm',
                                '400 mm',
                                '85 mm',
                                '40 mm',
                                '125 mm',
                                '61 mm',
                                '100 mm',
                                '54 mm',
                                '25 mm',
                                '90 mm',
                                '200 mm',
                                '250 mm',
                                '57 mm',
                                '49 mm',
                                '450 mm',
                                '920 mm',
                                '74 mm',
                                '83 mm',
                                '82 mm',
                                '1000 mm',
                                '75 mm',
                                '55 mm',
                                '150 mm',
                                '320 mm'],
 ('Matkap Uçları', 'Çap'): ['3.3 cm',
                            '4.4 cm',
                            '6.4 cm',
                            '2.2 cm',
                            '2.7 cm',
                            '5.4 cm',
                            '3.4 cm',
                            '3.5 cm',
                            '2.5 cm',
                            '5.1 cm',
                            '6.7 cm',
                            '7.3 cm',
                            '3.2 cm',
                            '7.6 cm',
                            '3.8 cm',
                            '6.8 cm',
                            '10.2 cm',
                            '1.8 cm',
                            '1.2 cm',
                            '1.4 cm',
                            '8.3 cm',
                            '4 cm',
                            '6 cm',
                            '3 cm',
                            '7 cm',
                            '2 cm',
                            '15 cm',
                            '9 cm'],
 ('Metre', 'Renk'): ['Siyah',
                     'Kahverengi',
                     'Mor',
                     'Haki',
                     'Antrasit',
                     'Bordo',
                     'Gri',
                     'Bej',
                     'Yeşil',
                     'Çok Renkli',
                     'Gümüş',
                     'Sarı',
                     'Lacivert',
                     'Mavi',
                     'Metalik',
                     'Ekru',
                     'Altın',
                     'Beyaz',
                     'Pembe',
                     'Turuncu',
                     'Kırmızı',
                     'Turkuaz'],
 ('Metre', 'Ölçüm Aralığı'): ['23 m',
                              '18 m',
                              '14 m',
                              '65 m',
                              '80 m',
                              '40 m',
                              '11 m',
                              '95 m',
                              '9 m',
                              '70 m',
                              '10 m',
                              '8 m',
                              '20 m',
                              '13 m',
                              '6 m',
                              '45 m',
                              '100 m Üzeri',
                              '90 m',
                              '3 m',
                              '7 m',
                              '4 m',
                              '2 m',
                              '55 m',
                              '5 m',
                              '21 m',
                              '15 m',
                              '25 m',
                              '60 m',
                              '24 m',
                              '19 m',
                              '16 m',
                              '12 m',
                              '50 m',
                              '85 m',
                              '75 m',
                              '30 m',
                              '17 m',
                              '152 cm',
                              '22 m',
                              '35 m'],
 ('Metre', 'Ürün Tipi'): ['Saplı Metre', 'Şerit Metre', 'Mezura'],
 ('Mikrometre', 'Materyal'): ['Demir', 'Çelik', 'Metal', 'Plastik'],
 ('Mikrometre', 'Ürün Türü'): ['Numeratörlü Mikrometre',
                               'Dijital Mikrometre',
                               'Mekanik Mikrometre',
                               'İç Çap Boru Mikrometresi',
                               'Dış Çap Mikrometre'],
 ('Panter Testere Bıçakları', 'Akü Voltajı'): ['12 V', '18 V'],
 ('Panter Testere Bıçakları', 'Led Aydınlatma'): ['Evet'],
 ('Panter Testere Bıçakları', 'Renk'): ['Siyah',
                                        'Siyah - Beyaz',
                                        'Kırmızı - Beyaz',
                                        'Siyah - Mavi - Kırmızı - Gümüş',
                                        'Siyah - Kırmızı - Paslanmaz Çelik',
                                        'Siyah - Mavi - Gri',
                                        'Gri - Beyaz',
                                        'Gri',
                                        'Mavi - Gümüş',
                                        'Gümüş',
                                        'Paslanmaz Çelik',
                                        'Mavi',
                                        'Beyaz'],
 ('Panter Testere Bıçakları', 'Uyumlu Model'): ['Bosch Gsg 300 Professional'],
 ('Pense', 'Renk'): ['Siyah',
                     'Kahverengi',
                     'Mor',
                     'Haki',
                     'Bordo',
                     'Gri',
                     'Bej',
                     'Yeşil',
                     'Çok Renkli',
                     'Gümüş',
                     'Sarı',
                     'Lacivert',
                     'Mavi',
                     'Metalik',
                     'Ekru',
                     'Altın',
                     'Beyaz',
                     'Pembe',
                     'Turuncu',
                     'Kırmızı',
                     'Turkuaz'],
 ('Pense', 'Uç Malzemesi'): ['Demir', 'Çelik', 'Krom', 'Metal', 'Bakır'],
 ('Pense', 'Uç Özelliği'): ['Standart', 'Ayarlanabilir'],
 ('Perçin, Perçin Tabancası', 'Akü Voltajı'): ['18 V'],
 ('Perçin, Perçin Tabancası', 'Renk'): ['Siyah - Yeşil', 'Sarı'],
 ('Rende, Törpü', 'Paket içi Ürün Adedi'): ['20',
                                            '5',
                                            '13',
                                            '19',
                                            '4',
                                            '6',
                                            '17',
                                            '3',
                                            '1',
                                            '9',
                                            '15',
                                            '8',
                                            '11',
                                            '18',
                                            '7',
                                            '2',
                                            '16',
                                            '12',
                                            '14',
                                            '10'],
 ('Rende, Törpü', 'Renk'): ['Siyah',
                            'Kahverengi',
                            'Mor',
                            'Haki',
                            'Bordo',
                            'Gri',
                            'Bej',
                            'Yeşil',
                            'Çok Renkli',
                            'Gümüş',
                            'Sarı',
                            'Lacivert',
                            'Mavi',
                            'Metalik',
                            'Ekru',
                            'Altın',
                            'Beyaz',
                            'Pembe',
                            'Turuncu',
                            'Kırmızı',
                            'Turkuaz'],
 ('Rende, Törpü', 'Ürün Tipi'): ['Törpü', 'Rende', 'Keski'],
 ('Seramik Kesme Makinesi', 'Renk'): ['Yeşil - Gri - Beyaz'],
 ('Silikon Tabancası', 'Anahtar'): ['Yok', 'Var'],
 ('Silikon Tabancası', 'Gövde Materyali'): ['Döküm', 'Alüminyum', 'Metal', 'Plastik'],
 ('Silikon Tabancası', 'Güç'): ['20 W',
                                '9 W',
                                '16 W',
                                '110 W',
                                '55 W',
                                '20W',
                                '8 W',
                                '121 W Üzeri',
                                '40 W',
                                '30 W',
                                '200 W',
                                '18 W',
                                '240 W',
                                '10 W',
                                '100 W',
                                '80 W',
                                '250 W',
                                '120 W',
                                '500 W',
                                '70 W',
                                '90 W',
                                '60 W',
                                '400 W',
                                '50 W'],
 ('Silikon Tabancası', 'Led Aydınlatma'): ['Hayır'],
 ('Silikon Tabancası', 'Pakete Dahil Slikon'): ['4', '3', '1', 'Yok', '5 ve Üzeri', '2'],
 ('Silikon Tabancası', 'Renk'): ['Siyah',
                                 'Kahverengi',
                                 'Kırmızı - Siyah',
                                 'Siyah - Mavi - Beyaz',
                                 'Siyah - Yeşil - Kırmızı',
                                 'Mor',
                                 'Haki',
                                 'Bordo',
                                 'Gri',
                                 'Bej',
                                 'Yeşil',
                                 'Çok Renkli',
                                 'Gümüş',
                                 'Sarı',
                                 'Lacivert',
                                 'Mavi',
                                 'Metalik',
                                 'Ekru',
                                 'Altın',
                                 'Beyaz',
                                 'Pembe',
                                 'Turuncu',
                                 'Kırmızı',
                                 'Turkuaz'],
 ('Silikon Tabancası', 'Silikon Kalınlığı'): ['11.5 mm',
                                              '11.3 mm',
                                              '7.2 mm',
                                              '7.5 mm',
                                              '7.3 mm',
                                              '11.2 mm',
                                              '11 mm',
                                              '12 mm',
                                              '10 mm',
                                              '7 mm'],
 ('Silikon Tabancası', 'Türü'): ['Sıcak Silikon Tabancası',
                                 'Sosis Silikon Tabancası',
                                 'Soğuk Silikon Tabancası'],
 ('Silikon Tabancası', 'Çalışma Tipi'): ['Şarjlı', 'Elektrikli', 'Pilli'],
 ('Silikon Tabancası', 'Özellikler'): ['Çiftli',
                                       'Otomatik Kapanma',
                                       'Usb Girişli',
                                       'İnce Uçlu',
                                       'Açma- Kapama Düğmeli - İnce Uçlu',
                                       'Döner Başlıklı',
                                       'Açma Kapama Düğmeli- Hızlı Isınma',
                                       'Açma Kapama Düğmeli',
                                       'Havalı'],
 ('Su Terazisi', 'Göz Sayısı'): ['3', '1', '4 ve Üzeri', '2'],
 ('Su Terazisi', 'Mıknatıs'): ['Yok', 'Var'],
 ('Su Terazisi', 'Renk'): ['Paslanmaz Çelik', 'Kırmızı'],
 ('Su Terazisi', 'Uzunluk'): ['31 - 40 cm Arası',
                              '121 cm Üzeri',
                              '51 - 61 cm Arası',
                              '10 - 20 cm Arası',
                              '21 - 30 cm Arası',
                              '81 - 100 cm Arası',
                              '61 - 80 cm Arası',
                              '101 - 120 cm Arası',
                              '41 - 50 cm Arası'],
 ('Takım Çantası', 'Bölme Sayısı'): ['20',
                                     '35',
                                     '34',
                                     '5',
                                     '48',
                                     '43',
                                     '13',
                                     '19',
                                     '30',
                                     '38',
                                     '4',
                                     '6',
                                     '28',
                                     '41',
                                     '46',
                                     '27',
                                     '49',
                                     '39',
                                     '17',
                                     '45',
                                     '3',
                                     '23',
                                     '1',
                                     '9',
                                     '15',
                                     '40',
                                     '42',
                                     '29',
                                     '36',
                                     '8',
                                     '11',
                                     '47',
                                     '50 Üzeri',
                                     '37',
                                     '32',
                                     '25',
                                     '22',
                                     '18',
                                     '44',
                                     '33',
                                     '7',
                                     '24',
                                     '2',
                                     '16',
                                     '12',
                                     '14',
                                     '26',
                                     '31',
                                     '21',
                                     '10'],
 ('Takım Çantası', 'Kilit'): ['Yok', 'Var'],
 ('Takım Çantası', 'Renk'): ['Siyah',
                             'Kahverengi',
                             'Siyah - Yeşil',
                             'Mavi - Kırmızı',
                             'Mor',
                             'Haki',
                             'Bordo',
                             'Gri',
                             'Bej',
                             'Yeşil',
                             'Çok Renkli',
                             'Gümüş',
                             'Sarı',
                             'Lacivert',
                             'Mavi',
                             'Metalik',
                             'Siyah - Mavi - Kırmızı',
                             'Ekru',
                             'Altın',
                             'Beyaz',
                             'Pembe',
                             'Turuncu',
                             'Kırmızı',
                             'Siyah - Mavi',
                             'Turkuaz'],
 ('Takım Çantası', 'Tekerlek'): ['Yok', 'Var'],
 ('Takım Çantası', 'Uyumlu Marka'): ['Bosch'],
 ('Takım Çantası', 'Çıkarılabilir Raf'): ['Yok', 'Var'],
 ('Takım Çantası', 'Ürün Tipi'): ['Takım Çantası', 'Takım Arabası'],
 ('Takım Çantası', 'Ürün Türü'): ['Malzemeli', 'Malzemesiz'],
 ('Taşlama Diski', 'Kalınlık (mm)'): ['22 mm', '4', '6', '4.2', '8', '7'],
 ('Taşlama Diski', 'Kullanım Alanı'): ['pas boya kir',
                                       'Döküm',
                                       'Alüminyum',
                                       'Çelik, Demir',
                                       'Seramik',
                                       'Ahşap',
                                       'Mermer, Taş, Granit'],
 ('Taşlama Diski', 'Renk'): ['Siyah', 'Siyah - Beyaz', 'Bordo', 'Metalik', 'Kırmızı'],
 ('Taşlama Diski', 'Uyumlu Marka'): ['Bosch'],
 ('Taşlama Diski', 'Uyumlu Model'): ['Bosch Gsm 200, Gsm 200 D'],
 ('Taşlama Diski', 'Çap'): ['230 mm', '115 mm', '300 mm', '125 mm', '100 mm', '90 mm', '75 mm', '180 mm'],
 ('Tornavida, Tornavida Setleri', 'Renk'): ['Siyah',
                                            'Kahverengi',
                                            'Mor',
                                            'Haki',
                                            'Bordo',
                                            'Gri',
                                            'Bej',
                                            'Yeşil',
                                            'Çok Renkli',
                                            'Gümüş',
                                            'Sarı',
                                            'Lacivert',
                                            'Mavi',
                                            'Metalik',
                                            'Ekru',
                                            'Altın',
                                            'Beyaz',
                                            'Pembe',
                                            'Turuncu',
                                            'Kırmızı',
                                            'Turkuaz'],
 ('Tornavida, Tornavida Setleri', 'Tornavida Sayısı'): ['20',
                                                        '5',
                                                        '13',
                                                        '19',
                                                        '4',
                                                        '6',
                                                        '17',
                                                        '3',
                                                        '1',
                                                        '9',
                                                        '15',
                                                        '8',
                                                        '11',
                                                        '18',
                                                        '7',
                                                        '2',
                                                        '16',
                                                        '12',
                                                        '14',
                                                        '20 Üzeri',
                                                        '10'],
 ('Tornavida, Tornavida Setleri', 'Tornavida Seti Tipi'): ['Optik Gözlük Tornavidası',
                                                           'Amatör Tornavida Seti',
                                                           'Lokma Uçlu Tornavida Seti',
                                                           'Saatçi Tornavida Seti',
                                                           'Tornavida Bits Ucu Seti',
                                                           'Tornavida Lokma Ucu Seti',
                                                           'Elektronikçi Tornavida Seti'],
 ('Vida, Çivi, Somun, Dübel', 'Renk'): ['Gümüş'],
 ('Vida, Çivi, Somun, Dübel', 'Uyumlu Marka'): ['Bosch'],
 ('Vida, Çivi, Somun, Dübel', 'Ürün Tipi'): ['Vida', 'Set', 'Çivi', 'Dübel', 'Somun'],
 ('Vidalama Aparatları', 'Renk'): ['Gri - Paslanmaz Çelik'],
 ('Vidalama Aparatları', 'Ürün Türü'): ['Bits',
                                        'Köşe Adaptörü',
                                        'Hasarlı Vida Sökücü',
                                        'Ara Adaptör',
                                        'Esnek Vidalama Ucu',
                                        'Lokma'],
 ('Yan Keski', 'Renk'): ['Siyah',
                         'Kahverengi',
                         'Mor',
                         'Haki',
                         'Bordo',
                         'Gri',
                         'Bej',
                         'Yeşil',
                         'Çok Renkli',
                         'Gümüş',
                         'Sarı',
                         'Lacivert',
                         'Mavi',
                         'Metalik',
                         'Ekru',
                         'Altın',
                         'Beyaz',
                         'Pembe',
                         'Turuncu',
                         'Kırmızı',
                         'Turkuaz'],
 ('Yan Keski', 'Uzunluk'): ['110 mm', '160 mm', '140 mm', '200 mm', '250 mm', '150 mm', '180 mm'],
 ('Yan Keski', 'Ürün Tipi'): ['Eğik Ağızlı Yan Keski',
                              'Uzun Burun Yan Keski',
                              'Düz Ağızlı Yan Keski',
                              'Mikro Yan Keski'],
 ('Yapıştırıcı Bant', 'Paket İçi Ürün Sayısı'): ['25 adet',
                                                 '27 adet',
                                                 '50 Adet',
                                                 '23 adet',
                                                 '47 adet',
                                                 '37 adet',
                                                 '33 adet',
                                                 '12 Adet',
                                                 '26 adet',
                                                 '35 adet',
                                                 '21 adet',
                                                 '4 adet',
                                                 '13 Adet',
                                                 '15 Adet',
                                                 '30 adet',
                                                 '38 adet',
                                                 '39 adet',
                                                 '11 adet',
                                                 '29 adet',
                                                 '49 adet',
                                                 '44 adet',
                                                 '46 adet',
                                                 '40 adet',
                                                 '1 adet',
                                                 '22 Adet',
                                                 '5 adet',
                                                 '7 adet',
                                                 '2 adet',
                                                 '10 Adet',
                                                 '18 Adet',
                                                 '42 adet',
                                                 '48 adet',
                                                 '31 adet',
                                                 '8 Adet',
                                                 '24 adet',
                                                 '32 adet',
                                                 '17 Adet',
                                                 '14 Adet',
                                                 '28 adet',
                                                 '41 adet',
                                                 '45 adet',
                                                 '6 Adet',
                                                 '34 Adet',
                                                 '43 adet',
                                                 '19 adet',
                                                 '36 adet',
                                                 '3 Adet',
                                                 '20 adet',
                                                 '16 Adet',
                                                 '9 adet'],
 ('Yapıştırıcı Bant', 'Renk'): ['Siyah',
                                'Kahverengi',
                                'Mor',
                                'Haki',
                                'Bordo',
                                'Gri',
                                'Yeşil - Sarı',
                                'Bej',
                                'Yeşil',
                                'Çok Renkli',
                                'Gümüş',
                                'Sarı',
                                'Lacivert',
                                'Mavi',
                                'Metalik',
                                'Ekru',
                                'Altın',
                                'Beyaz',
                                'Pembe',
                                'Turuncu',
                                'Kırmızı',
                                'Renksiz/Şeffaf',
                                'Turkuaz'],
 ('Yapıştırıcı Bant', 'Uzunluk'): ['200 m',
                                   '100 m',
                                   '14 m',
                                   '40 m',
                                   '1 m',
                                   '9 m',
                                   '150 m',
                                   '10 m',
                                   '33 m',
                                   '20 m',
                                   '3 m',
                                   '66 m',
                                   '2 m',
                                   '25 m',
                                   '50 m',
                                   '35 m',
                                   '1.5 m'],
 ('Yapıştırıcı Bant', 'Ürün Adedi'): ['4 adet', '1 adet', '5 adet', '6 Adet', '60 adet'],
 ('Yapıştırıcı Bant', 'Ürün Tipi'): ['İzolasyon Bandı',
                                     'Derz Bandı',
                                     'Fosforlu Bant',
                                     'Selofan Bant',
                                     'Lifli Bant',
                                     'Köpük Bant',
                                     'Kaydırmaz Bant',
                                     'Montaj Bandı',
                                     'Boyacı Bandı',
                                     'Aluminyum Folyo Bant',
                                     'Maskeleme Bandı',
                                     'Koli Bandı',
                                     'Çift Taraflı Bant',
                                     'Vinil Bant',
                                     'Tamir Bandı',
                                     'Cırt Bant',
                                     'Sızdırmazlık Bandı'],
 ('Yağdanlık', 'Kapasite'): ['950 ml',
                             '600 ml',
                             '800 ml',
                             '150 ml',
                             '250 ml',
                             '850 ml',
                             '120 ml',
                             '900 ml',
                             '200 ml',
                             '700 ml',
                             '50 ml',
                             '100 ml',
                             '500 ml',
                             '175 ml',
                             '300 ml',
                             '1 lt',
                             '450 ml',
                             '350 ml',
                             '550 ml',
                             '75 ml',
                             '220 ml',
                             '9 lt',
                             '1000 ml',
                             '275 ml',
                             '5 lt',
                             '750 ml',
                             '400 ml',
                             '650 ml'],
 ('Yağdanlık', 'Materyal'): ['Paslanmaz Çelik'],
 ('Yağdanlık', 'Renk'): ['Siyah',
                         'Kahverengi',
                         'Paslanmaz Çelik - Transparan',
                         'Mor',
                         'Haki',
                         'Bordo',
                         'Gri',
                         'Bej',
                         'Yeşil',
                         'Çok Renkli',
                         'Gümüş',
                         'Sarı',
                         'Lacivert',
                         'Mavi',
                         'Metalik',
                         'Ekru',
                         'Altın',
                         'Beyaz',
                         'Pembe',
                         'Turuncu',
                         'Kırmızı',
                         'Renksiz/Şeffaf',
                         'Turkuaz'],
 ('Yük Taşıma Arabaları', 'Katlanabilirlik'): ['Yok', 'Var'],
 ('Yük Taşıma Arabaları', 'Renk'): ['Siyah',
                                    'Gri - Siyah',
                                    'Kahverengi',
                                    'Pembe - Altın',
                                    'Pembe - Gümüş',
                                    'Renkli',
                                    'Şeffaf',
                                    'Mürdüm',
                                    'Mor',
                                    'Haki',
                                    'Bordo',
                                    'Gri',
                                    'Bej',
                                    'Yeşil',
                                    'Mor - Gri',
                                    'Çok Renkli',
                                    'Gümüş',
                                    'Sarı',
                                    'Lacivert',
                                    'Mavi',
                                    'Metalik',
                                    'Açık Pembe',
                                    'Ekru',
                                    'Beyaz - Siyah',
                                    'Altın',
                                    'Koyu Pembe',
                                    'Beyaz',
                                    'Pembe',
                                    'Pembe - Gri',
                                    'Turuncu',
                                    'Kırmızı',
                                    'Mavi - Gri',
                                    'Turkuaz'],
 ('Yük Taşıma Arabaları', 'Taşıma Kapasitesi'): ['850 kg',
                                                 '1 ton Üzeri',
                                                 '350 kg',
                                                 '600 kg',
                                                 '900 kg',
                                                 '950 kg',
                                                 '450 kg',
                                                 '800 kg',
                                                 '300 kg',
                                                 '150 kg',
                                                 '60 kg',
                                                 '125 kg',
                                                 '200 kg',
                                                 '250 kg',
                                                 '27 kg',
                                                 '35 kg',
                                                 '650 kg',
                                                 '700 kg',
                                                 '750 kg',
                                                 '50 kg',
                                                 '100 kg',
                                                 '400 kg',
                                                 '30 kg',
                                                 '500 kg',
                                                 '550 kg'],
 ('Yıldız Anahtar', 'Paket İçi Ürün Sayısı'): ['20',
                                               '5',
                                               '13',
                                               '19',
                                               '4',
                                               '6',
                                               '17',
                                               '3',
                                               '23',
                                               '1',
                                               '9',
                                               '15',
                                               '8',
                                               '11',
                                               '25',
                                               '22',
                                               '18',
                                               '25 Üzeri',
                                               '7',
                                               '24',
                                               '2',
                                               '16',
                                               '12',
                                               '14',
                                               '21',
                                               '10'],
 ('Zımba, Çivileme Tabancaları', 'Akü Voltajı'): ['3.6 V'],
 ('Zımba, Çivileme Tabancaları', 'Ağırlık'): ['1.1 kg', '1.3 kg', '16 gr', '800 gr', '1.2 kg', '1.8 kg'],
 ('Zımba, Çivileme Tabancaları', 'Güç'): ['250 W'],
 ('Zımba, Çivileme Tabancaları', 'Renk'): ['Siyah',
                                           'Siyah - Yeşil',
                                           'Siyah - Paslanmaz Çelik',
                                           'Siyah - Yeşil - Kırmızı',
                                           'Koyu Yeşil',
                                           'Antrasit',
                                           'Bordo',
                                           'Petrol',
                                           'Bronz',
                                           'Gri',
                                           'Gri - Turuncu',
                                           'Yeşil',
                                           'Çok Renkli',
                                           'Gümüş',
                                           'Siyah - Lila',
                                           'Sarı',
                                           'Mavi',
                                           'Gri - Mavi',
                                           'Taba',
                                           'Beyaz',
                                           'Pembe',
                                           'Altın - Dore',
                                           'Turuncu',
                                           'Kırmızı',
                                           'Renksiz',
                                           'Bakır',
                                           'Lacivert - Mavi'],
 ('Zımba, Çivileme Tabancaları', 'Türü'): ['Çivi Çakma Makinesi', 'Zımba Makinesi'],
 ('Zımpara Uçları', 'Kum Numarası'): ['240',
                                      '80 Kum',
                                      '100 Kum',
                                      '220 Kum',
                                      '280 Kum',
                                      '1000 Kum',
                                      '2000 Kum',
                                      '150 Kum',
                                      '180 Kum',
                                      '360 Kum',
                                      '400 Kum',
                                      '600 Kum',
                                      '800 Kum',
                                      '1500 Kum',
                                      '1200 Kum',
                                      '40 Kum',
                                      '60 Kum',
                                      '120 Kum',
                                      '240 Kum',
                                      '320 Kum',
                                      '500 Kum',
                                      '60 / 120 / 240',
                                      '60 / 80 / 100',
                                      '100',
                                      '60',
                                      '180',
                                      '80',
                                      '40',
                                      '36',
                                      '120'],
 ('Zımpara Uçları', 'Materyal'): ['Ceramic Fibre', 'Plastik'],
 ('Zımpara Uçları', 'Renk'): ['Siyah',
                              'Kahverengi',
                              'Siyah - Beyaz',
                              'Siyah - Yeşil',
                              'Siyah - Kırmızı',
                              'Gri - Beyaz',
                              'Çok Renkli',
                              'Mavi',
                              'Beyaz',
                              'Turuncu',
                              'Kırmızı',
                              'Mavi - Beyaz'],
 ('Zımpara Uçları', 'Uyumlu Marka'): ['Bosch', 'Black & Decker'],
 ('Zımpara Uçları', 'Ölçü'): ['23 x 28 cm',
                              '165 x 50 cm',
                              '165 x 30 cm',
                              '50 x 20 cm',
                              '115 x 22 cm',
                              '178 mm',
                              '75 x 457 mm',
                              '75 x 533 mm',
                              '107 x 175 cm',
                              '160 x 50 x 45',
                              '165 x 30 x 45',
                              '30 x 30 cm',
                              '50 mm',
                              '22 mm',
                              '30 mm',
                              '225 mm',
                              '100 x 100 cm',
                              '115 mm',
                              '60 x 30 cm',
                              '18 mm',
                              '14 mm',
                              '40 x 30 cm',
                              '9 mm',
                              '10 mm',
                              '30 x 20 cm',
                              '40 mm',
                              '125 mm',
                              '40 x 20 cm',
                              '23 cm',
                              '28 cm',
                              '230 x 280 cm',
                              '50 x 30 cm',
                              '20 x 40 cm',
                              '150 mm',
                              '180 mm',
                              '20 mm'],
 ('Çekiç, Keser', 'Ağırlık'): ['600 gr',
                               '500 gr',
                               '200 gr',
                               '1500 gr',
                               '1 kg',
                               '900 gr',
                               '800 gr',
                               '300 gr',
                               '2 kg',
                               '700 gr',
                               '400 gr'],
 ('Çekiç, Keser', 'Materyal'): ['Fiber Saplı',
                                'Metal Saplı',
                                'Ağaç Saplı',
                                'Sapsız',
                                'Plastik Saplı',
                                'Ahşap Saplı'],
 ('Çekiç, Keser', 'Renk'): ['Siyah',
                            'Kahverengi',
                            'Mor',
                            'Haki',
                            'Bordo',
                            'Gri',
                            'Bej',
                            'Yeşil',
                            'Çok Renkli',
                            'Gümüş',
                            'Sarı',
                            'Lacivert',
                            'Mavi',
                            'Metalik',
                            'Ekru',
                            'Altın',
                            'Beyaz',
                            'Pembe',
                            'Turuncu',
                            'Kırmızı',
                            'Turkuaz'],
 ('Çekiç, Keser', 'Çekiç Tipi'): ['Jeolog Çekici',
                                  'Tesviyeci Çekici',
                                  'Camcı Çekici',
                                  'Pençe Çekiç',
                                  'Çatal Çekiç',
                                  'Madırga',
                                  'Marangoz Çekici',
                                  'Bombe Başlı Çekiç',
                                  'Montaj Çekici',
                                  'Raspa Çekiçi',
                                  'Kamyoncu Çekici'],
 ('Çizgi Hizalama', 'Akü Voltajı'): ['1.5 V', '12 V'],
 ('Çizgi Hizalama', 'Bluetooth'): ['Evet'],
 ('Çizgi Hizalama', 'Renk'): ['Siyah - Mavi - Kırmızı', 'Siyah - Mavi'],
 ('Çok Amaçli Set', 'Renk'): ['Siyah - Yeşil', 'Siyah - Mavi - Kırmızı', 'Turuncu'],
 ('İki Ağızlı Anahtar', 'Renk'): ['Siyah',
                                  'Kahverengi',
                                  'Siyah - Beyaz',
                                  'Fırçalanmış Demir',
                                  'Siyah - Çok Renkli',
                                  'Gri',
                                  'Siyah - Metalik',
                                  'Siyah - Gri',
                                  'Çok Renkli',
                                  'Gümüş',
                                  'Paslanmaz Çelik',
                                  'Mavi',
                                  'Turuncu - Beyaz',
                                  'Beyaz',
                                  'Siyah - Gümüş'],
 ('İki Ağızlı Anahtar', 'Uyumlu Marka'): ['Bosch'],
 ('İki Ağızlı Anahtar', 'Uyumlu Model'): ['Bosch Psm 150',
                                          'Gbr 14 C; Gnf 35 Ca Professional',
                                          'Gkf 600',
                                          'Bosch Ggs 6 Professional',
                                          'Bosch Gho 12V-20',
                                          'Advancedvac 20, Universalvac 15',
                                          'Easyvac 3'],
 ('İngiliz Anahtarı', 'Boyut'): ['6 İnç', '10 İnç', '12 İnç', '8 İnç'],
 ('İngiliz Anahtarı', 'Paket İçi Ürün Sayısı'): ['5',
                                                 '13',
                                                 '4',
                                                 '6',
                                                 '3',
                                                 '1',
                                                 '9',
                                                 '15',
                                                 '8',
                                                 '11',
                                                 '15 Üzeri',
                                                 '7',
                                                 '2',
                                                 '12',
                                                 '14',
                                                 '10'],
 ('İngiliz Anahtarı', 'Renk'): ['Siyah',
                                'Kahverengi',
                                'Mor',
                                'Haki',
                                'Bordo',
                                'Gri',
                                'Bej',
                                'Yeşil',
                                'Çok Renkli',
                                'Gümüş',
                                'Sarı',
                                'Lacivert',
                                'Mavi',
                                'Metalik',
                                'Ekru',
                                'Altın',
                                'Beyaz',
                                'Pembe',
                                'Turuncu',
                                'Kırmızı',
                                'Turkuaz'],
 ('İskarpela, İskarpela Seti', 'Sap Malzemesi'): ['Polipropilen', 'Plastik', 'Ahşap'],
 ('İskarpela, İskarpela Seti', 'Ürün Tipi'): ['İskarpela', 'İskarpela Seti'],
 ('İşkence', 'Renk'): ['Siyah',
                       'Kahverengi',
                       'Mor',
                       'Haki',
                       'Bordo',
                       'Gri',
                       'Bej',
                       'Yeşil',
                       'Çok Renkli',
                       'Gümüş',
                       'Sarı',
                       'Lacivert',
                       'Mavi',
                       'Metalik',
                       'Ekru',
                       'Altın',
                       'Beyaz',
                       'Pembe',
                       'Turuncu',
                       'Kırmızı',
                       'Turkuaz'],
 ('Şerit Testere', 'Güç(watt)'): ['751 - 1000 W Arası',
                                  '1251 - 1500 W Arası',
                                  '1001 - 1250 W Arası',
                                  '151 - 300 W Arası',
                                  '150 W Altı',
                                  '301 - 500 W Arası',
                                  '1501 - 2000 W Arası',
                                  '2001 W Üzeri',
                                  '501 - 750 W Arası'],
 ('Şerit Testere', 'Paslanmaz Özelliği'): ['Yok', 'Var'],
 ('Şerit Testere', 'Ürün Tipi'): ['Taşınabilir', 'Tezgah Üstü']}


_KAT_FOLD = {fold(k): k for k in KATEGORI_UUID}
_KATALOG_F = {(k, fold(a)): v for (k, a), v in _SECENEK_KATALOG.items()}
_UUID_KAT = {}
for _k, _u in KATEGORI_UUID.items():
    _UUID_KAT.setdefault(_u, _k)


def _slug(s):

    return re.sub(r"[^a-z0-9]+", "-", fold(s)).strip("-")


_KAT_SLUG = {}
for _k in KATEGORI_UUID:
    _KAT_SLUG.setdefault(_slug(_k), _k)
for _a, _k in KATEGORI_ALIAS.items():
    _KAT_SLUG.setdefault(_slug(_a), _k)
_SLUG_TARIH = re.compile(r"-\d{2}-\d{2}-\d{2}-\d{2}(?:-\d+)?$")


def kategori_anahtari(kategori):

    if kategori is None:
        return None
    s = str(kategori).strip()
    if s in KATEGORI_UUID:
        return s
    if s in _UUID_KAT:
        return _UUID_KAT[s]
    s = re.sub(r"\.xls[xm]?$", "", s, flags=re.I)
    s2 = _DATE_RE.sub("", s).strip()
    f = fold(s2)
    if f in _KAT_FOLD:
        return _KAT_FOLD[f]
    if f in KATEGORI_ALIAS:
        return KATEGORI_ALIAS[f]

    s3 = re.sub(r"\d{2}\.\d{2}\.\d{2}.*$", "", s).strip()
    f3 = fold(s3)
    bulunan = _KAT_FOLD.get(f3) or KATEGORI_ALIAS.get(f3)
    if bulunan:
        return bulunan
    return _KAT_SLUG.get(_SLUG_TARIH.sub("", _slug(s)))


class _C(object):
    __slots__ = ("ad", "n", "kat", "opts", "m", "alan")

    def __init__(self, ad, kat, opts, m, alan):
        self.ad = ad or ""
        self.n = fold(ad)
        self.kat = kat
        self.opts = opts
        self.m = m or {}
        self.alan = alan


def _mget(m, *keys):
    for k in keys:
        v = m.get(k)
        if v is not None and str(v).strip() != "":
            return v
    return None


_MASTER_TEMEL = frozenset({"BARKOD", "Barkod", "Marka", "Ürün Adı", "Ürün Açıklaması", "Ürün Açıklama", "Fiyat", "Stok",
                           "KDV Oranı", "KDV", "KOD", "Stok Kodu", "Grup Kodu", "Görsel 1", "Görsel Linki-1"})


def _temel_master(m):

    if not isinstance(m, dict):
        return {}
    return {k: v for k, v in m.items() if k in _MASTER_TEMEL}


_MARKA = {"izeltas": "İzeltaş", "izeltas elta": "İzeltaş", "tomax": "Tomax", "cerpa": "CER-PA NORM",
          "cer-pa": "CER-PA NORM", "cer-pa norm": "CER-PA NORM", "mte": "MTE", "karbosan": "Karbosan"}


def _b_barkod(c):
    v = _mget(c.m, "BARKOD", "Barkod")
    return (str(v).strip(), 1.0, "master") if v else None


def _b_marka(c):
    v = _mget(c.m, "Marka")
    if not v:
        return None
    f = fold(v)
    if f in _MARKA:
        return (_MARKA[f], 0.95, "master")
    return None


def _b_kategori(c):
    u = KATEGORI_UUID.get(c.kat) if c.kat else None
    return (u, 1.0, "sabit") if u else None


def _b_para(c):
    return ("TRY", 1.0, "sabit")


def _b_ad(c):
    v = _mget(c.m, "Ürün Adı") or (c.ad or None)
    return (str(v).strip(), 1.0, "master") if v else None


def _b_aciklama(c):

    v = _mget(c.m, "Ürün Açıklaması", "Ürün Açıklama")
    if not v:
        return None
    try:
        from ..cozucu import aciklama_temizle
    except ImportError as e:
        _uyari.kaydet("pazarama", "aciklama temizleyici yuklenemedi (%s): aciklama yazilmaz" % e)
        return None
    t = aciklama_temizle(v, False)
    return (t, 0.9, "master") if t else None


def _b_fiyat(c):
    v = _mget(c.m, "Fiyat")
    x = _num(v) if v is not None else None
    if x is None or x <= 0:
        return None
    if abs(x - round(x)) < 1e-9:
        return (int(round(x)), 1.0, "master")
    return (("%.2f" % x).replace(".", ","), 1.0, "master")


def _b_stok(c):
    v = _mget(c.m, "Stok")
    x = _num(v) if v is not None else None
    return (int(x), 1.0, "master") if x is not None and x >= 0 else None


def _b_kdv(c):

    v = _mget(c.m, "KDV Oranı", "KDV")
    if v is None:
        return (KDV_VARSAYILAN, KDV_VARSAYILAN_GUVEN, "sabit")
    x = _num(str(v).replace("%", ""))
    if x is None or x != x or x in (float("inf"), float("-inf")):
        return None
    if abs(x - round(x)) > 1e-9 or int(round(x)) not in KDV_GECERLI:
        return None
    return (int(round(x)), 1.0, "master")


def _b_kod(c):

    v = _mget(c.m, "KOD", "Stok Kodu", "Grup Kodu")
    return (str(v).strip(), 0.95, "master") if v else None


def _b_gorsel(c):
    v = _mget(c.m, "Görsel 1", "Görsel Linki-1")
    if not v:
        return None
    return (str(v).strip().replace(" ", "%20"), 0.9, "master")


_RENK = [
    (r"siyah", "Siyah", 0.95, ("Siyah",)),
    (r"beyaz", "Beyaz", 0.95, ("Beyaz",)),
    (r"(?<![a-z0-9])gri(?![a-z0-9])", "Gri", 0.95, ("Gri",)),
    (r"(?<![a-z0-9])sari(?![a-z0-9])", "Sarı", 0.95, ("Sarı",)),
    (r"kirmizi", "Kırmızı", 0.95, ("Kırmızı",)),
    (r"(?<![a-z0-9])mavi(?![a-z0-9])", "Mavi", 0.95, ("Mavi",)),
    (r"yesil", "Yeşil", 0.95, ("Yeşil",)),
    (r"turuncu", "Turuncu", 0.95, ("Turuncu",)),
    (r"kahve", "Kahverengi", 0.9, ("Kahverengi",)),
    (r"pembe", "Pembe", 0.95, ("Pembe",)),
    (r"(?<![a-z0-9])mor(?![a-z0-9])", "Mor", 0.9, ("Mor",)),
    (r"lacivert", "Lacivert", 0.95, ("Lacivert",)),
    (r"seffaf|transparan|renksiz", "Şeffaf", 0.9, ("Şeffaf", "Renksiz/Şeffaf", "Renksiz")),
    (r"gumus", "Gümüş", 0.9, ("Gümüş",)),
    (r"(?<![a-z0-9])altin|(?<![a-z0-9])gold(?![- ]?lock)", "Altın", 0.75, ("Altın", "Altın - Dore")),
    (r"antrasit", "Antrasit", 0.9, ("Antrasit",)),
    (r"bronz", "Bronz", 0.9, ("Bronz",)),
    (r"(?<![a-z0-9])krom(?![a-z])", "Gümüş", 0.6, ("Gümüş", "Metalik")),
    (r"(?<![a-z0-9])black(?![a-z0-9])", "Siyah", 0.6, ("Siyah",)),
]


def _r_renk(c):
    n = c.n
    hits = []
    for rx, canon, g, alts in _RENK:
        m = re.search(rx, n)
        if m:
            hits.append((m.start(), canon, g, alts))
    if not hits:


        return yer_tutucu("Renk", c.kat, c.opts)
    hits.sort()
    seen, uniq = set(), []
    for h in hits:
        if h[1] not in seen:
            seen.add(h[1])
            uniq.append(h)

    if len(uniq) > 1:
        uniq = [h for h in uniq if h[2] >= 0.75] or uniq
    if len(uniq) == 1:
        _, canon, g, alts = uniq[0]
        if canon == "Gümüş" and g < 0.7 and c.kat == "Metre":
            g = 0.5
        v = _pick(c.opts, *alts)
        return (v, g, "ad") if v else None

    names = [h[1] for h in uniq[:3]]
    for order in (names, list(reversed(names))):
        v = _pick(c.opts, " - ".join(order))
        if v:
            return (v, 0.9, "ad")
    v = _pick(c.opts, "Çok Renkli")
    return (v, 0.6, "ad") if v else None


def _mm_values(n):
    return [_num(x) for x in re.findall(r"(?<![\d.,/])(\d{1,4}(?:[.,]\d{1,2})?)\s*mm\b", n)]


def _metre_len(n):

    n2 = re.sub(r"\(\s*\d+\s*adet\s*\)", " ", n)
    pats = [r"(\d+(?:[.,]\d+)?)\s*(?:mt|metre)\b", r"(\d+(?:[.,]\d+)?)\s*m\s*/\s*\d",
            r"\(\s*(\d+(?:[.,]\d+)?)\s*m\s*\)", r"(?<![\d.,/])(\d+(?:[.,]\d+)?)\s*m(?![a-z0-9])"]
    for p in pats:
        m = re.search(p, n2)
        if m:
            v = _num(m.group(1))
            if v and 0 < v <= 500:
                return v
    return None


def _r_kombine_boyut(c):
    n = c.n
    if re.search(r"\bsae\b|\d/\d+\s*\"", n):
        return None
    if _kw(n, "takim", "set") or re.search(r"(?<![a-z0-9])\d+\s*(?:li|lu)(?![a-z])", n):
        return None
    if re.search(r"\d\s*-\s*\d+\s*mm", n):
        return None
    if re.search(r"\d\s*[x*]\s*\d+(?:[.,]\d+)?\s*mm", n):
        return None
    vs = [v for v in _mm_values(n) if v]
    if not vs:
        return None
    v = vs[0]
    if v >= 36:
        r = _pick(c.opts, "36 mm Üzeri")
        return (r, 0.9, "ad") if r else None
    r = _pick(c.opts, "%s mm" % _fmt(v))
    return (r, 0.95, "ad") if r else None


def _r_ingiliz_boyut(c):
    n = c.n
    m = re.search(r"(\d{1,2})\s*(?:\"|''|inc\b|inch)", n)
    if m:
        r = _pick(c.opts, "%d İnç" % int(m.group(1)))
        if r:
            return (r, 0.9, "ad")

    if _kw(n, "ayarli", "kurbagacik", "ingiliz"):
        for v in _mm_values(n):
            for mm, inch in ((150, 6), (200, 8), (250, 10), (300, 12)):
                if v and abs(v - mm) <= 6:
                    r = _pick(c.opts, "%d İnç" % inch)
                    if r:
                        return (r, 0.7, "ad")
    return None


def _r_yagdanlik_kapasite(c):
    n = c.n
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(cc|ml)\b", n)
    if m:
        r = _pick(c.opts, "%s ml" % _fmt(_num(m.group(1))))
        return (r, 0.9, "ad") if r else None
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(lt|litre|l)\b", n)
    if m:
        r = _pick(c.opts, "%s lt" % _fmt(_num(m.group(1))))
        return (r, 0.85, "ad") if r else None
    return None


def _r_metre_olcum(c):
    v = _metre_len(c.n)
    if v is None:
        return None
    if v > 100:
        r = _pick(c.opts, "100 m Üzeri")
        return (r, 0.8, "ad") if r else None
    r = _pick(c.opts, "%s m" % _fmt(v))
    return (r, 0.9, "ad") if r else None


def _r_kablo_uzunluk(c):
    v = _metre_len(c.n)
    if v is None:
        return None
    if v > 30:
        r = _pick(c.opts, "30 m Üzeri")
        return (r, 0.8, "ad") if r else None
    r = _pick(c.opts, "%s m" % _fmt(v))
    return (r, 0.9, "ad") if r else None


def _first_dims(n):

    m = re.search(r"(?<![\d.,/])(\d{2,3}(?:[.,]\d)?)\s*[x*]\s*(\d{1,2}(?:[.,]\d+)?)", n)
    if m:
        return [_num(m.group(1)), _num(m.group(2))]
    m = re.search(r"(?<![\d.,/])(\d{2,3}(?:[.,]\d)?)\s*mm\b", n)
    if m:
        return [_num(m.group(1))]
    m = re.match(r"\s*(\d{2,3})\s+[a-z]", n)
    if m:
        return [_num(m.group(1))]
    return []


def _r_disk_cap(c):
    d = _first_dims(c.n)
    if not d or d[0] is None or not (60 <= d[0] <= 460):
        return None
    v = d[0]
    r = _pick(c.opts, "%s mm" % _fmt(v), "%s cm" % _fmt(v / 10.0))
    return (r, 0.9, "ad") if r else None


def _r_tasla_kalinlik(c):
    d = _first_dims(c.n)
    if len(d) < 2 or d[1] is None:
        return None
    r = _pick(c.opts, _fmt(d[1]), "%s mm" % _fmt(d[1]))
    return (r, 0.85, "ad") if r else None


def _r_disk_alan(c):
    n = c.n
    cam = _kw(n, "cam ", "cam$")
    for kws, cand, g in (
        (("asfalt",), "Asfalt", 0.9),
        (("mermer", "granit"), "Mermer, Taş, Granit", 0.9),
        (("beton",), "Mermer, Taş, Granit", 0.6),
        (("seramik", "fayans"), "Seramik", 0.9),
        (() if cam else ("aluminyum",), "Alüminyum", 0.9),
        (("ahsap", "tahta"), "Ahşap", 0.9),
        (("inox", "metal", "celik", "demir", "profil", "sac"), "Çelik, Demir", 0.8),
        (("dokum",), "Döküm", 0.85),
    ):
        if _kw(n, *kws):
            r = _pick(c.opts, cand)
            if r:
                return (r, g, "ad")
    return None


def _r_uzunluk(c):

    n = c.n
    if c.kat == "Su Terazisi":
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*cm\b", n)
        if not m:
            return None
        v = _num(m.group(1))
        for o in (c.opts or []):
            fo = fold(o)
            mm = re.match(r"(\d+)\s*-\s*(\d+)\s*cm", fo)
            if mm and int(mm.group(1)) <= v <= int(mm.group(2)):
                return (o, 0.9, "ad")
            mm = re.match(r"(\d+)\s*cm\s*uzeri", fo)
            if mm and v >= int(mm.group(1)):
                return (o, 0.8, "ad")
        return None

    if re.search(r"\d\s*[x*]\s*\d+(?:[.,]\d+)?\s*[x*]\s*\d", n):
        return None

    if c.kat == "Matkap Uçları" and not re.search(r"\d\s*[x*]\s*\d+(?:[.,]\d+)?\s*mm\b", n):
        return None
    vs = [v for v in _mm_values(n) if v]
    g = 0.9
    if not vs:
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*cm\b", n)
        if m:
            vs = [_num(m.group(1)) * 10]
            g = 0.85
    if not vs:
        return None
    r = _pick(c.opts, "%s mm" % _fmt(vs[0]))
    return (r, g, "ad") if r else None


def _r_agirlik_gr(c):
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(gr|gram|kg)\b", c.n)
    if not m:
        return None
    v = _num(m.group(1))
    if m.group(2) == "kg":
        v = v * 1000
    cands = ["%s gr" % _fmt(v)]
    if v >= 1000 and v % 1000 == 0:
        cands.append("%d kg" % (v // 1000))
    r = _pick(c.opts, *cands)
    return (r, 0.9, "ad") if r else None


def _r_paket_adet(c):
    m = re.search(r"\(\s*(\d+)\s*adet\s*\)", c.n)
    if not m:
        return None
    N = int(m.group(1))
    r = _pick(c.opts, "%d adet" % N, str(N))
    return (r, 0.85, "ad") if r else None


def _yok_var(c, var_kws, g_var=0.9, g_yok=0.75):
    if _kw(c.n, *var_kws):
        r = _pick(c.opts, "Var")
        return (r, g_var, "ad") if r else None
    r = _pick(c.opts, "Yok")
    return (r, g_yok, "ad") if r else None


def _t_delik_tipi(c):
    n = c.n
    if _kw(n, "panc"):
        r = _pick(c.opts, "Panç")
        return (r, 0.9, "ad") if r else None
    if _kw(n, "koni", "kademe"):
        r = _pick(c.opts, "Koni")
        return (r, 0.8, "ad") if r else None
    return None


def _t_zimpara_tipi(c):
    n = c.n
    for kws, cand, g in ((("cirt",), "Cırt Zımpara", 0.9), (("sunger",), "Sünger Zımpara", 0.9),
                         (("rulo",), "Rulo Zımpara", 0.9), (("firfir", "flap"), "Fırfır Zımpara", 0.75)):
        if _kw(n, *kws):
            r = _pick(c.opts, cand)
            if r:
                return (r, g, "ad")
    return None


def _t_firca_tipi(c):
    n = c.n
    if _kw(n, "takim", "set") or re.search(r"(?<![a-z0-9])\d+\s*'?\s*li(?![a-z])", n):
        r = _pick(c.opts, "Set")
        return (r, 0.8, "ad") if r else None
    if _kw(n, "supurge"):
        r = _pick(c.opts, "Süpürge")
        return (r, 0.9, "ad") if r else None
    if _kw(n, "firca"):
        r = _pick(c.opts, "Fırça")
        return (r, 0.9, "ad") if r else None
    return None


def _t_gonye_tipi(c):
    if _kw(c.n, "dijital", "digital", "elektronik"):
        r = _pick(c.opts, "Dijital")
        return (r, 0.9, "ad") if r else None
    r = _pick(c.opts, "Manuel")
    return (r, 0.8, "ad") if r else None


def _t_kilit_tipi(c):
    n = c.n
    for kws, cand in ((("asma kilit",), "Asma Kilit"), (("silindir",), "silindirli kilit"),
                      (("akilli",), "akıllı kilit"), (("gomme",), "Gömme Kilit"), (("topuzlu",), "Topuzlu Kilit"),
                      (("tiraj",), "Tirajlı Kilit"), (("kose kilit",), "köşe kilit"),
                      (("barel", "kilit gobegi"), "Barel, Kilit Göbeği"), (("emniyet kelepce",), "Emniyet Kelepçesi")):
        if _kw(n, *kws):
            r = _pick(c.opts, cand)
            if r:
                return (r, 0.9, "ad")
    return None


def _t_kargaburun_uc(c):
    n = c.n
    if _kw(n, "sivri"):
        r = _pick(c.opts, "Sivri Uçlu")
        return (r, 0.85, "ad") if r else None
    if _kw(n, "duz"):
        r = _pick(c.opts, "Düz Uçlu")
        return (r, 0.85, "ad") if r else None
    r = _pick(c.opts, "Düz Uçlu")
    return (r, 0.55, "sabit") if r else None


def _t_kargaburun_tipi(c):
    n = c.n
    sivri, egri, duz, yuv = _kw(n, "sivri"), _kw(n, "egri"), _kw(n, "duz"), _kw(n, "yuvarlak")
    cand, g = None, 0.85
    if sivri and egri:
        cand = "Eğri + Sivri Uçlu Kargaburun"
    elif egri:
        cand = "Eğri Uçlu Kargaburun"
    elif sivri and duz:
        cand = "Düz + Sivri Uçlu Kargaburun"
    elif sivri:
        cand = "Sivri Uçlu Kargaburun"
    elif yuv and duz:
        cand = "Düz + Yuvarlak Uçlu Kargaburun"
    elif yuv:
        cand = "Yuvarlak Uçlu Kargaburun"
    elif duz:
        cand = "Düz Uçlu Kargaburun"
    else:
        cand, g = "Düz + Yuvarlak Uçlu Kargaburun", 0.55
    r = _pick(c.opts, cand)
    return (r, g, "ad" if g >= 0.8 else "sabit") if r else None


def _t_mengene_tipi(c):
    for kws, cand in ((("mengene",), "Mengene"), (("kelepce",), "Kelepçe")):
        if _kw(c.n, *kws):
            r = _pick(c.opts, cand)
            if r:
                return (r, 0.9, "ad")
    return None


def _t_kontrol_led(c):

    return _yok_var(c, ("led", "isikli"), 0.9, 0.5)


def _t_kumpas_tipi(c):
    n = c.n
    if _kw(n, "dijital", "digital"):
        r = _pick(c.opts, "Dijital")
        return (r, 0.9, "ad") if r else None
    if _kw(n, "mekanik", "surgulu", "vernier"):
        r = _pick(c.opts, "Manuel")
        return (r, 0.85, "ad") if r else None
    return None


def _t_kumpas_canta(c):

    return _yok_var(c, ("canta", "kutulu"), 0.8, 0.55)


def _t_mandren_turu(c):
    n = c.n
    if _kw(n, "sokme", "sokucu", "cikarma"):
        r = _pick(c.opts, "Mandren Sökme Aparatı")
        return (r, 0.9, "ad") if r else None
    if _kw(n, "mandren anahtar", "adapt"):
        return None
    if _kw(n, "mandren"):
        r = _pick(c.opts, "Mandren")
        return (r, 0.85, "ad") if r else None
    return None


def _t_metre_tipi(c):
    n = c.n
    if _kw(n, "mezura"):
        r = _pick(c.opts, "Mezura")
        return (r, 0.9, "ad") if r else None
    if _kw(n, "sapli"):
        r = _pick(c.opts, "Saplı Metre")
        return (r, 0.85, "ad") if r else None
    if _kw(n, "serit"):
        r = _pick(c.opts, "Şerit Metre")
        return (r, 0.85, "ad") if r else None
    if _kw(n, "metre") and _kw(n, "celik", "plastik", "krom", "double", "lock"):
        r = _pick(c.opts, "Şerit Metre")
        return (r, 0.65, "ad") if r else None
    return None


def _t_mikrometre_turu(c):
    n = c.n
    for kws, cand, g in ((("dijital", "digital"), "Dijital Mikrometre", 0.9), (("numerator",), "Numeratörlü Mikrometre", 0.9),
                         (("ic cap",), "İç Çap Boru Mikrometresi", 0.85), (("mekanik",), "Mekanik Mikrometre", 0.85)):
        if _kw(n, *kws):
            r = _pick(c.opts, cand)
            if r:
                return (r, g, "ad")
    if _kw(n, "mikro metre", "mikrometre") and re.search(r"0\s*-\s*\d+\s*mm", n):
        r = _pick(c.opts, "Dış Çap Mikrometre")
        return (r, 0.6, "ad") if r else None
    return None


def _t_rende_tipi(c):
    n = c.n
    for kws, cand in ((("torpu",), "Törpü"), (("rende",), "Rende"), (("keski",), "Keski")):
        if _kw(n, *kws):
            r = _pick(c.opts, cand)
            if r:
                return (r, 0.85, "ad")
    return None


def _t_canta_turu(c):
    n = c.n
    if _kw(n, "bos", "malzemesiz"):
        r = _pick(c.opts, "Malzemesiz")
        return (r, 0.85, "ad") if r else None
    if _kw(n, "dolu", "malzemeli") or re.search(r"\d+\s*parca", n):
        r = _pick(c.opts, "Malzemeli")
        return (r, 0.8, "ad") if r else None
    return None


def _t_canta_tipi(c):
    n = c.n
    if _kw(n, "dolap", "araba", "mobil", "sehpa", "cekmece", "ray"):
        r = _pick(c.opts, "Takım Arabası")
        return (r, 0.65, "ad") if r else None
    if _kw(n, "canta"):
        r = _pick(c.opts, "Takım Çantası")
        return (r, 0.9, "ad") if r else None
    return None


def _t_canta_kilit(c):
    return _yok_var(c, ("kilitli",), 0.8, 0.55)


def _t_canta_raf(c):
    return _yok_var(c, ("cikarilabilir raf", "raf"), 0.8, 0.55)


_VIDA_ALET = re.compile(r"adaptor|anahtar|lokma|(?<![a-z0-9])bits?(?![a-z0-9])|(?<![a-z0-9])uc(?:u|lu|lar)?(?![a-z0-9])|sikici|sokucu|tutucu|"
                        r"kilavuz|matkap|tornavida|tabanca")


def _t_vida_tipi(c):
    n = c.n

    if _VIDA_ALET.search(n):
        return None
    for kws, cand in ((("takim", "set"), "Set"), (("dubel",), "Dübel"), (("vida",), "Vida"),
                      (("civi",), "Çivi"), (("somun",), "Somun")):
        if _kw(n, *kws):
            r = _pick(c.opts, cand)
            if r:
                return (r, 0.9 if cand != "Set" else 0.7, "ad")
    return None


def _t_vidalama_turu(c):
    n = c.n
    if _kw(n, "bits", "bit ") and (_kw(n, "set", "takim") or re.search(r"\d+\s*parca", n)) and not _kw(n, "sokucu"):
        r = _pick(c.opts, "Bits")
        if r:
            return (r, 0.85, "ad")
    for kws, cand, g in (
        (("sokucu",), "Hasarlı Vida Sökücü", 0.9),
        (("esnek", "flexible", "flexibl"), "Esnek Vidalama Ucu", 0.85),
        (("kose adapt",), "Köşe Adaptörü", 0.85),
        (("bits tutucu", "bit tutucu"), "Bits", 0.7),
        (("adapt",), "Ara Adaptör", 0.8),
        (("bits", "bit "), "Bits", 0.9),
        (("lokmali allen", "lokmali torx", "lokmali star", "lokmali uc"), "Bits", 0.7),
        (("lokma",), "Lokma", 0.7),
    ):
        if _kw(n, *kws):
            r = _pick(c.opts, cand)
            if r:
                return (r, g, "ad")
    return None


def _t_yan_keski_tipi(c):
    n = c.n
    if "keski" not in n or _kw(n, "kargaburun", "k.burun", "tepe"):
        return None
    for kws, cand, g in ((("mikro", "elektronik"), "Mikro Yan Keski", 0.8), (("uzun burun",), "Uzun Burun Yan Keski", 0.8),
                         (("duz agiz", "duz"), "Düz Ağızlı Yan Keski", 0.75), (("egik",), "Eğik Ağızlı Yan Keski", 0.85)):
        if _kw(n, *kws):
            r = _pick(c.opts, cand)
            if r:
                return (r, g, "ad")
    if re.search(r"yan\s*keski", n):
        r = _pick(c.opts, "Eğik Ağızlı Yan Keski")
        return (r, 0.6, "sabit") if r else None
    return None


_BANT_TIP = [
    (("cift tarafli",), "Çift Taraflı Bant"), (("kopuk",), "Köpük Bant"), (("kaydirmaz",), "Kaydırmaz Bant"),
    (("ambalaj bandi", "koli"), "Koli Bandı"), (("izolasyon", "izole bant"), "İzolasyon Bandı"),
    (("teflon", "sizdirmazlik"), "Sızdırmazlık Bandı"), (("maskeleme",), "Maskeleme Bandı"), (("boyaci",), "Boyacı Bandı"),
    (("tamir",), "Tamir Bandı"), (("montaj",), "Montaj Bandı"), (("selofan",), "Selofan Bant"),
    (("folyo",), "Aluminyum Folyo Bant"), (("derz",), "Derz Bandı"), (("vinil",), "Vinil Bant"),
    (("cirt",), "Cırt Bant"), (("fosfor",), "Fosforlu Bant"), (("lifli",), "Lifli Bant"),
]


def _t_bant_tipi(c):
    if not re.search(r"(?<![a-z0-9])ban[dt]", c.n):
        return None
    for kws, cand in _BANT_TIP:
        if _kw(c.n, *kws):
            r = _pick(c.opts, cand)
            if r:
                return (r, 0.85, "ad")
    return None


def _t_bant_adedi(c):
    m = re.search(r"\(\s*(\d+)\s*adet\s*\)", c.n)
    if m:
        r = _pick(c.opts, "%d adet" % int(m.group(1)))
        return (r, 0.85, "ad") if r else None
    r = _pick(c.opts, "1 adet")
    return (r, 0.7, "ad") if r else None


def _t_zimba_turu(c):
    n = c.n
    if _kw(n, "civi"):
        r = _pick(c.opts, "Çivi Çakma Makinesi")
        return (r, 0.8, "ad") if r else None
    if _kw(n, "zimba makine", "zimba tabanca", "tabanca") and not _kw(n, "kayis", "nokta", "konik", "duz pim"):
        r = _pick(c.opts, "Zımba Makinesi")
        return (r, 0.8, "ad") if r else None
    return None


def _t_iskarpela_tipi(c):
    n = c.n
    if _kw(n, "takim", "set") or re.search(r"(?<![a-z0-9])\d+\s*'?\s*li(?![a-z])", n):
        r = _pick(c.opts, "İskarpela Seti")
        return (r, 0.85, "ad") if r else None
    if _kw(n, "iskarpela"):
        r = _pick(c.opts, "İskarpela")
        return (r, 0.9, "ad") if r else None
    return None


def _t_budama_kilif(c):
    return _yok_var(c, ("kilifli", "kilif"), 0.85, 0.7)


def _t_budama_katlan(c):
    return _yok_var(c, ("katlan",), 0.9, 0.75)


def _t_budama_kullanim(c):
    n = c.n
    if _kw_exact(n, "sol"):
        r = _pick(c.opts, "Sol El")
        return (r, 0.8, "ad") if r else None
    if _kw_exact(n, "sag"):
        r = _pick(c.opts, "Sağ El")
        return (r, 0.8, "ad") if r else None
    r = _pick(c.opts, "Sağ El + Sol El")
    return (r, 0.6, "sabit") if r else None


def _t_makas_akulu(c):
    if _kw(c.n, "aku"):
        r = _pick(c.opts, "Evet")
        return (r, 0.9, "ad") if r else None
    r = _pick(c.opts, "Hayır")
    return (r, 0.85, "ad") if r else None


def _t_alarm(c):
    return _yok_var(c, ("alarm",), 0.9, 0.8)


def _t_priz_tipi(c):
    n = c.n
    if _kw(n, "uzatma kablo"):
        r = _pick(c.opts, "Uzatma Kablosu")
        return (r, 0.9, "ad") if r else None
    if _kw(n, "priz"):
        r = _pick(c.opts, "Priz")
        return (r, 0.8, "ad") if r else None
    return None


def _t_priz_zaman(c):
    return _yok_var(c, ("zaman", "timer", "saatli"), 0.85, 0.75)


def _t_priz_sayisi(c):
    m = re.search(r"(\d+)\s*'?\s*(?:li\s*priz|priz)", c.n)
    if m:
        r = _pick(c.opts, m.group(1))
        return (r, 0.85, "ad") if r else None
    return None


def _t_serit_pasl(c):
    if _kw(c.n, "paslanmaz", "inox", "inoks"):
        r = _pick(c.opts, "Var")
        return (r, 0.75, "ad") if r else None
    r = _pick(c.opts, "Yok")
    return (r, 0.6, "ad") if r else None


_GEN = {
    "barkod": _b_barkod, "marka": _b_marka, "kategori": _b_kategori, "para birimi": _b_para,
    "urun adi": _b_ad, "urun aciklama": _b_aciklama, "urun aciklamasi": _b_aciklama,
    "satis fiyati": _b_fiyat, "indirimli satis fiyati": _b_fiyat, "stok adedi": _b_stok,
    "kdv orani": _b_kdv, "gorsel linki-1": _b_gorsel, "grup kodu": _b_kod, "stok kodu": _b_kod,
    "renk": _r_renk, "uzunluk": _r_uzunluk, "agirlik": _r_agirlik_gr,
    "paket ici urun adedi": _r_paket_adet, "paket ici urun sayisi": _r_paket_adet,
}

_KAT = {
    ("Anahtar", "urun turu"): None,
    ("Budama Makası", "akulu"): _t_makas_akulu,
    ("Budama Testeresi", "kullanim tipi"): _t_budama_kullanim,
    ("Budama Testeresi", "katlanabilme ozelligi"): _t_budama_katlan,
    ("Budama Testeresi", "kilif"): _t_budama_kilif,
    ("Delik Açma Testeresi", "urun tipi"): _t_delik_tipi,
    ("El Zımparası, Seti", "urun tipi"): _t_zimpara_tipi,
    ("Fırça, Süpürge", "urun tipi"): _t_firca_tipi,
    ("Grup Priz, Uzatma Kablosu", "priz sayisi"): _t_priz_sayisi,
    ("Grup Priz, Uzatma Kablosu", "kablo uzunlugu"): _r_kablo_uzunluk,
    ("Grup Priz, Uzatma Kablosu", "zaman ayari"): _t_priz_zaman,
    ("Grup Priz, Uzatma Kablosu", "urun tipi"): _t_priz_tipi,
    ("Gönye", "urun tipi"): _t_gonye_tipi,
    ("Kapı Kilidi", "alarm"): _t_alarm,
    ("Kapı Kilidi", "urun tipi"): _t_kilit_tipi,
    ("Kargaburun", "uc sekli"): _t_kargaburun_uc,
    ("Kargaburun", "urun tipi"): _t_kargaburun_tipi,
    ("Kelepçe, Mengene", "urun tipi"): _t_mengene_tipi,
    ("Kesici Disk", "cap"): _r_disk_cap,
    ("Kesici Disk", "kullanim alani"): _r_disk_alan,
    ("Kombine Anahtar", "boyut"): _r_kombine_boyut,
    ("Kontrol Kalemi", "led gosterge"): _t_kontrol_led,
    ("Kumpas", "urun tipi"): _t_kumpas_tipi,
    ("Kumpas", "canta"): _t_kumpas_canta,
    ("Mandren, Matkap Aparatları", "urun turu"): _t_mandren_turu,
    ("Metre", "olcum araligi"): _r_metre_olcum,
    ("Metre", "urun tipi"): _t_metre_tipi,
    ("Mikrometre", "urun turu"): _t_mikrometre_turu,
    ("Rende, Törpü", "urun tipi"): _t_rende_tipi,
    ("Takım Çantası", "urun turu"): _t_canta_turu,
    ("Takım Çantası", "urun tipi"): _t_canta_tipi,
    ("Takım Çantası", "kilit"): _t_canta_kilit,
    ("Takım Çantası", "cikarilabilir raf"): _t_canta_raf,
    ("Taşlama Diski", "cap"): _r_disk_cap,
    ("Taşlama Diski", "kalinlik (mm)"): _r_tasla_kalinlik,
    ("Taşlama Diski", "kullanim alani"): _r_disk_alan,
    ("Vida, Çivi, Somun, Dübel", "urun tipi"): _t_vida_tipi,
    ("Vidalama Aparatları", "urun turu"): _t_vidalama_turu,
    ("Yan Keski", "urun tipi"): _t_yan_keski_tipi,
    ("Yapıştırıcı Bant", "urun adedi"): _t_bant_adedi,
    ("Yapıştırıcı Bant", "urun tipi"): _t_bant_tipi,
    ("Yağdanlık", "kapasite"): _r_yagdanlik_kapasite,
    ("Zımba, Çivileme Tabancaları", "turu"): _t_zimba_turu,
    ("İngiliz Anahtarı", "boyut"): _r_ingiliz_boyut,
    ("İskarpela, İskarpela Seti", "urun tipi"): _t_iskarpela_tipi,
    ("Şerit Testere", "paslanmaz ozelligi"): _t_serit_pasl,
}


SORULACAK = {
    ("Budama Makası", "agirlik"), ("Budama Makası", "kesme capi"),
    ("Freze", "motor gucu"), ("Freze", "urun tipi"),
    ("Hidrofor, Pompa", "yakit turu"), ("Hidrofor, Pompa", "urun tipi"),
    ("Silikon Tabancası", "guc"),
    ("Yük Taşıma Arabaları", "tasima kapasitesi"),
    ("Zımpara Uçları", "olcu"),
    ("Şerit Testere", "guc(watt)"), ("Şerit Testere", "urun tipi"),
    ("Anahtar", "urun turu"),
}


def cikar(alan_etiketi, urun_adi, kategori, secenekler=None, master_satiri=None):

    kat = kategori_anahtari(kategori)
    alan = fold(alan_etiketi)
    opts = list(secenekler) if secenekler else _KATALOG_F.get((kat, alan))
    master_satiri = _temel_master(master_satiri)
    ad = urun_adi if urun_adi else master_satiri.get("Ürün Adı")
    c = _C(ad, kat, opts, master_satiri, alan)
    fn = None
    if kat is not None and (kat, alan) in _KAT:
        fn = _KAT[(kat, alan)]
    elif kat is not None and (kat, alan) in SORULACAK:
        fn = None
    elif alan in _GEN:
        fn = _GEN[alan]
    if fn is None:
        return (None, 0.0, None)

    try:
        res = fn(c)
    except Exception as e:
        _uyari.kaydet("pazarama", "%s/%s: %s: %s" % (kat, alan, type(e).__name__, e))
        res = None
    if not res or res[0] is None:
        return (None, 0.0, None)
    deger, guven, kaynak = res

    if opts and alan not in ("barkod", "marka", "kategori", "urun adi", "urun aciklama", "urun aciklamasi",
                             "satis fiyati", "indirimli satis fiyati", "stok adedi", "gorsel linki-1"):
        canon = _pick(opts, deger)
        if canon is None:
            return (None, 0.0, None)
        deger = canon
    elif opts is None and alan not in _GEN_NO_OPT_PENALTY:
        guven = min(guven, 0.85)
    return (deger, round(float(guven), 2), kaynak)


_GEN_NO_OPT_PENALTY = {"barkod", "marka", "kategori", "para birimi", "urun adi", "urun aciklama", "urun aciklamasi",
                       "satis fiyati", "indirimli satis fiyati", "stok adedi", "kdv orani", "gorsel linki-1",
                       "grup kodu", "stok kodu"}


_METAL_KAT = {"Kombine Anahtar", "İngiliz Anahtarı", "İşkence", "Kelepçe, Mengene", "İskarpela, İskarpela Seti",
              "Kerpeten", "Kargaburun", "Yan Keski", "Pense", "Kesici Makas", "Çekiç, Keser"}


def yer_tutucu(alan_etiketi, kategori, secenekler=None):
    kat = kategori_anahtari(kategori)
    alan = fold(alan_etiketi)
    opts = list(secenekler) if secenekler else _KATALOG_F.get((kat, alan))
    if alan == "renk" and opts and kat in _METAL_KAT:
        for cand in ("Metalik", "Gümüş"):
            v = _pick(opts, cand)
            if v:
                return (v, 0.3, "sabit")
    return (None, 0.0, None)
