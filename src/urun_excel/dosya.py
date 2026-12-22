from __future__ import annotations

import itertools
import os
import threading
import time
from pathlib import Path

_SAYAC = itertools.count()


def atomik_yaz(yol, metin: str, *, deneme: int = 6) -> None:
    yol = Path(yol)
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_name("%s.%d.%d.%d.tmp" % (yol.name, os.getpid(), threading.get_ident(), next(_SAYAC)))
    try:
        gecici.write_text(metin, encoding="utf-8")
        for i in range(deneme):
            try:
                os.replace(gecici, yol)
                return
            except PermissionError:
                if i == deneme - 1:
                    raise
                time.sleep(0.05 * (i + 1))
    finally:
        try:
            gecici.unlink()
        except OSError:
            pass
