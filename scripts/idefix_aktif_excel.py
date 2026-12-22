from io import BytesIO
from pathlib import Path
import sys

import httpx
from openpyxl import load_workbook


def aktif_barkodlar():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from src.idefix_entegrasyon import BASE, _H, _vid

    bulunan, aktif = set(), set()
    with httpx.Client(headers=_H(), timeout=20) as istemci:
        for sayfa in range(1, 201):
            r = istemci.get(f'{BASE}/pim/catalog/{_vid()}/inventory/list', params={'page': sayfa, 'limit': 1000})
            r.raise_for_status()
            g = r.json()
            satirlar = g['items']
            for x in satirlar:
                barkod = str(x['barcode']).strip()
                if not barkod or barkod in bulunan or type(x['active']) is not bool:
                    raise ValueError('İdefix canlı envanterinde barkod veya satış durumu doğrulanamadı.')
                bulunan.add(barkod)
                if x['active']:
                    aktif.add(barkod)
            if sayfa >= int(g['pageCount']):
                return aktif
            if not satirlar:
                raise ValueError('İdefix canlı envanterinde beklenen sayfa boş.')
    raise ValueError('İdefix canlı envanter sayfa sınırı doldu.')


def aktif_excel(ham, aktif):
    wb = load_workbook(BytesIO(ham))
    try:
        sayfa = wb['Ürün Listesi'] if 'Ürün Listesi' in wb.sheetnames else wb.active
        if sayfa.cell(1, 1).value != 'Barkod':
            raise ValueError('İdefix dosyasındaki barkod sütunu doğrulanamadı.')
        kapali, gecerli, gorulen = [], [], set()
        for no, satir in enumerate(sayfa.iter_rows(min_row=2, values_only=True), 2):
            if not any(x is not None for x in satir):
                continue
            barkod = str(satir[0] or '').strip()
            if not barkod or barkod in gorulen:
                raise ValueError('İdefix dosyasında boş veya mükerrer barkod var.')
            gorulen.add(barkod)
            if barkod in aktif:
                gecerli.append(satir)
            else:
                kapali.append(no)
        if not gecerli:
            raise ValueError('İdefix dosyasında canlı satışa açık ürün bulunamadı.')
        if not kapali:
            return ham, 0

        for no, satir in enumerate(gecerli, 2):
            for sutun, deger in enumerate(satir, 1):
                sayfa.cell(no, sutun).value = deger
        sayfa.delete_rows(len(gecerli) + 2, sayfa.max_row - len(gecerli) - 1)
        cikti = BytesIO()
        wb.save(cikti)
        return cikti.getvalue(), len(kapali)
    finally:
        wb.close()
