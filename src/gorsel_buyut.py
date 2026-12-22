from __future__ import annotations
from os import getenv as _release_env

import hashlib
import io
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HAZIR = ROOT / "data" / "gorsel_yayin"
YAYIN_KOK = _release_env("KOKPIT_IMG_BASE_URL", 'https://example.invalid/images/')
KENAR = 870
_TR = str.maketrans("İIıŞşĞğÜüÖöÇç", "IIiSsGgUuOoCc")


def dosya_adi(kod: str, kaynak: bytes, kenar: int = KENAR) -> str:
    temiz = re.sub(r"[^A-Za-z0-9]+", "", str(kod or "").translate(_TR)) or "urun"
    return f"{temiz}_{kenar}_{hashlib.sha256(kaynak).hexdigest()[:10]}.png"


def kare_buyut(kaynak: bytes, kenar: int = KENAR) -> bytes:

    from PIL import Image
    im = Image.open(io.BytesIO(kaynak))
    im = im.convert("RGBA")
    oran = kenar / max(im.size)
    yeni = im.resize((max(1, round(im.width * oran)), max(1, round(im.height * oran))),
                     Image.LANCZOS)
    zemin = Image.new("RGB", (kenar, kenar), (255, 255, 255))
    zemin.paste(yeni, ((kenar - yeni.width) // 2, (kenar - yeni.height) // 2), yeni)
    b = io.BytesIO()
    zemin.save(b, "PNG", optimize=True)
    return b.getvalue()


def hazirla(kod: str, kaynak_url: str | None = None, kenar: int = KENAR, indir=None,
            ham: bytes | None = None) -> dict:

    from PIL import Image
    if ham is not None:
        pass
    elif indir is None:
        import httpx
        r = httpx.get(kaynak_url, timeout=30, follow_redirects=True)
        r.raise_for_status()
        ham = r.content
    else:
        ham = indir(kaynak_url)
    ad = dosya_adi(kod, ham, kenar)
    HAZIR.mkdir(parents=True, exist_ok=True)
    yol = HAZIR / ad
    if not yol.exists():
        yol.write_bytes(kare_buyut(ham, kenar))
    return {"dosya": yol, "ad": ad, "url": YAYIN_KOK + ad,
            "kaynakBoyut": Image.open(io.BytesIO(ham)).size, "boyut": (kenar, kenar)}
