from __future__ import annotations

import sys
import threading
import time

LIMIT = 1
PENCERE = 3600

_kilit = threading.Lock()
_sayac: dict = {}


def sessiz(hata: BaseException | None = None, derinlik: int = 1) -> None:

    try:
        cerceve = sys._getframe(derinlik)
        dosya = cerceve.f_code.co_filename.replace("\\", "/").rsplit("/", 1)[-1]
        anahtar = (dosya, cerceve.f_lineno)
        fonk = cerceve.f_code.co_name
        simdi = time.time()
        with _kilit:
            kayit = _sayac.get(anahtar)
            if kayit is None or simdi - kayit[0] > PENCERE:
                bastirilan = kayit[2] if kayit else 0
                kayit = [simdi, 0, 0]
                _sayac[anahtar] = kayit
            else:
                bastirilan = 0
            if kayit[1] >= LIMIT:
                kayit[2] += 1
                return
            kayit[1] += 1
        ek = f" (+{bastirilan} tekrar)" if bastirilan else ""
        metin = f"{type(hata).__name__}: {hata}" if hata is not None else "?"
        print(f"[sessiz-hata] {dosya}:{anahtar[1]} {fonk}() → {metin[:180]}{ek}",
              flush=True)
    except BaseException:
        pass
