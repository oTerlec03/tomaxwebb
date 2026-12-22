from __future__ import annotations

import json
from pathlib import Path

from .taban import HizSiniri, TekrarKilidi, Yazici, YaziciHatasi
from .ty import TrendyolYazici
from .hb import HepsiburadaYazici
from .n11 import N11Yazici
from .idf import IdefixYazici
from .pz import PazaramaYazici
from .ptt import PttYazici
from .kt import KoctasYazici

SINIFLAR = {"TY": TrendyolYazici, "HB": HepsiburadaYazici, "N11": N11Yazici,
            "IDF": IdefixYazici, "PZ": PazaramaYazici, "PTT": PttYazici, "KT": KoctasYazici}
KIMLIK_DOSYASI = {"TY": "api_trendyol_cred.json", "HB": "api_hepsiburada_cred.json",
                  "N11": "api_n11_cred.json", "IDF": "api_idefix_cred.json",
                  "PZ": "api_pazarama_cred.json", "PTT": "api_ptt_cred.json",
                  "KT": "api_koctas_cred.json"}
ROOT = Path(__file__).resolve().parent.parent.parent


def kimlik_yukle(pz: str) -> dict:
    yol = ROOT / "data" / KIMLIK_DOSYASI[pz]
    return json.loads(yol.read_text(encoding="utf-8"))


def yazici(pz: str, kimlik: dict | None = None, **kw) -> Yazici:
    pz = pz.upper()
    return SINIFLAR[pz](kimlik if kimlik is not None else kimlik_yukle(pz), **kw)


__all__ = ["yazici", "kimlik_yukle", "SINIFLAR", "Yazici", "YaziciHatasi", "TekrarKilidi",
           "HizSiniri"]
