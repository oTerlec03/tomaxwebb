import errno
import msvcrt
from pathlib import Path
import time

from playwright.sync_api import Error


def panel_baglan(playwright):
    yol = Path(__file__).resolve().parents[1] / 'data' / 'fs_panel_cdp.lock'
    son = time.monotonic() + 150
    with yol.open('a+b') as kilit:
        while True:
            kilit.seek(0)
            try:
                msvcrt.locking(kilit.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError as hata:
                if hata.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                if time.monotonic() >= son:
                    raise RuntimeError('Panel tarayıcısı bağlantı sırası 150 saniyede açılamadı.') from hata
                time.sleep(0.2)
        try:
            return playwright.chromium.connect_over_cdp('http://127.0.0.1:9222', timeout=20000)
        except Error as hata:
            raise RuntimeError('Panel tarayıcısına bağlanılamadı. Gönderim başlamadı.') from hata
        finally:
            kilit.seek(0)
            msvcrt.locking(kilit.fileno(), msvcrt.LK_UNLCK, 1)
