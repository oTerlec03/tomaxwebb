import base64
import csv
from io import BytesIO, StringIO
from urllib.parse import urlsplit

from openpyxl import load_workbook


def mevcut_teklifler():
    from fs_panel_cdp import panel_baglan
    from playwright.sync_api import sync_playwright

    host = 'koctas.mirakl.net'
    with sync_playwright() as p:
        browser = panel_baglan(p)
        try:
            context = next(c for c in browser.contexts if any(urlsplit(s.url).hostname == host for s in c.pages))
            panel = context.new_page()
            try:
                panel.add_init_script('''(() => {
                    const create = URL.createObjectURL;
                    window.fsTeklifCsv = new Map();
                    URL.createObjectURL = (b) => {
                        const id = create.call(URL, b);
                        if (b instanceof Blob) window.fsTeklifCsv.set(id, b);
                        return id;
                    };
                })();''')
                panel.goto(f'https://{host}/mmp/shop/offer', wait_until='domcontentloaded', timeout=25000)
                panel.get_by_text('Dışa aktar', exact=False).first.click(timeout=12000)
                panel.get_by_role('menuitem', name='Klasik', exact=True).click(timeout=8000)
                panel.get_by_role('menuitem', name='CSV', exact=True).click(timeout=8000)
                hazir = panel.get_by_text('Dosyanız indirilmeye hazır', exact=True)
                hazir.wait_for(timeout=30000)
                kutu = hazir.locator('xpath=../..')
                link = kutu.get_by_role('link', name='İndir', exact=False)
                if link.count() == 0:
                    link = kutu.get_by_role('button', name='İndir', exact=False)

                with panel.expect_download(timeout=15000) as event:
                    link.click(timeout=10000)
                adres = event.value.url
                url = urlsplit(adres)
                if url.scheme == 'blob':
                    data = base64.b64decode(panel.evaluate('''async url => {
                        const blob = window.fsTeklifCsv.get(url) ?? await (await fetch(url)).blob();
                        return await new Promise((resolve, reject) => {
                            const reader = new FileReader();
                            reader.onload = () => resolve(reader.result.split(',')[1]);
                            reader.onerror = reject;
                            reader.readAsDataURL(blob);
                        });
                    }''', adres))
                elif url.scheme == 'https' and url.hostname == host:
                    response = context.request.get(adres, timeout=18000)
                    if not response.ok:
                        raise ValueError('Koçtaş CSV dosyası indirilemedi')
                    data = response.body()
                else:
                    raise ValueError('Koçtaş CSV adresi doğrulanamadı')
            finally:
                panel.close()
        finally:
            browser.close()

    csv_satirlari = csv.DictReader(StringIO(data.decode('utf-8-sig')), delimiter=';')
    if not {'Teklif SKU', "Ürün SKU'su"} <= set(csv_satirlari.fieldnames or ()):
        raise ValueError('Koçtaş CSV sütunları doğrulanamadı')
    teklifler = {}
    for satir in csv_satirlari:
        sku = satir['Teklif SKU']
        kart = satir["Ürün SKU'su"]
        if not sku or not kart or sku in teklifler:
            raise ValueError('Koçtaş teklif kimliği tekil doğrulanamadı')
        teklifler[sku] = kart
    return teklifler


def mevcut_excel(ham, teklifler):
    wb = load_workbook(BytesIO(ham))
    try:
        ws = wb.active
        baslik = [c.value for c in ws[1]]
        if baslik[:3] != ['sku','product-id','product-id-type'] or 'update-delete' not in baslik:
            raise ValueError('Koçtaş şablon başlığı doğrulanamadı')
        islem = baslik.index('update-delete')
        kalan, atlanan, gorulen = [], 0, set()
        for s in ws.iter_rows(min_row=2, values_only=True):
            if not any(x is not None for x in s):
                continue
            sku = str(s[0] or '').strip()
            if not sku or sku in gorulen:
                raise ValueError('Koçtaş dosyasındaki SKU tekil doğrulanamadı')
            gorulen.add(sku)
            if (s[2] != 'SKU' or teklifler.get(sku) != str(s[1])
                    or str(s[islem] or '').strip().lower() not in ('', 'update')):
                atlanan += 1
                continue
            kalan.append(s)
        if not kalan:
            raise ValueError('Dosyada mevcut Koçtaş kartına bağlanan teklif bulunamadı')
        if not atlanan:
            return ham, 0
        for no, s in enumerate(kalan, 2):
            for kolon, deger in enumerate(s, 1):
                ws.cell(no, kolon).value = deger
        ws.delete_rows(len(kalan)+2, ws.max_row-len(kalan)-1)
        dosya = BytesIO()
        wb.save(dosya)
        return dosya.getvalue(), atlanan
    finally:
        wb.close()
