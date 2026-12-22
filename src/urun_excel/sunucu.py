from __future__ import annotations

import json
from pathlib import Path

from . import api

_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_XLSM = "application/vnd.ms-excel.sheet.macroEnabled.12"


def _json(kod: int, veri: dict):
    return kod, "application/json; charset=utf-8", json.dumps(veri, ensure_ascii=False, default=str).encode("utf-8"), {}


def get(yol: str, sorgu: dict, *, master_yol: Path | None = None):
    def q(ad):
        v = sorgu.get(ad) or [""]
        return (v[0] if isinstance(v, list) else v) or ""
    try:
        if yol == "/api/urun-excel/kapsam":
            return _json(200, {"status": "ok", "kapsam": api.kapsam()})
        if yol == "/api/urun-excel/sablonlar":
            return _json(200, {"status": "ok", "sablonlar": api.sablonlar(q("pz"))})
        if yol == "/api/urun-excel/kategori-oner":
            ad = q("q").strip()
            if len(ad) < 3:
                return _json(200, {"status": "err", "hata": "en az 3 karakter yaz"})
            return _json(200, {"status": "ok", "oneriler": api.kategori_oner(q("pz"), ad, master_yol=master_yol)})
        if yol == "/api/urun-excel/durum":
            return _json(200, api.durum(q("is")))
        if yol == "/api/urun-excel/liste-ara":
            try:
                kolon = int(q("kolon"))
            except ValueError:
                return _json(400, {"status": "err", "hata": "kolon sayı olmalı"})
            return _json(200, api.liste_ara(q("is"), q("pz"), kolon, q("q")))
        if yol == "/api/urun-excel/dosya":
            f = api.dosya_yolu(q("is"), q("pz"))
            if f is None:
                return _json(404, {"status": "err", "hata": "dosya yok"})
            ctype = _XLSM if f.suffix.lower() == ".xlsm" else _XLSX
            ad = (q("pz") + "_" + f.name).replace('"', "")
            return 200, ctype, f.read_bytes(), {"Content-Disposition": 'attachment; filename="%s"' % ad}
    except ValueError as e:
        return _json(400, {"status": "err", "hata": str(e)[:200]})
    return _json(404, {"status": "err", "hata": "bilinmeyen uç"})


def post(yol: str, govde: dict, *, mesgul=None) -> dict:
    if not isinstance(govde, dict):
        return {"status": "err", "hata": "gövde JSON nesnesi olmalı"}
    try:
        if yol == "/api/urun-excel/hazirla":
            return api.hazirla_baslat(govde or {})
        if yol == "/api/urun-excel/cevap":
            c = govde.get("cevaplar")
            if not isinstance(c, list) or not c:
                return {"status": "err", "hata": "cevap yok"}
            return api.cevap_baslat(str(govde.get("is") or ""), c)
        if yol == "/api/urun-excel/dogrulandi":
            return api.dogrulandi_isaretle(str(govde.get("is") or ""), str(govde.get("pz") or ""), govde.get("onay") is True,
                                           str(govde.get("not") or ""))
        if yol == "/api/urun-excel/sonuc-sorgula":
            return api.sorgu_baslat(str(govde.get("is") or ""), str(govde.get("pz") or ""))
        if yol == "/api/urun-excel/yukle":
            pz = govde.get("pazaryerleri")
            if not isinstance(pz, list) or not pz:
                return {"status": "err", "hata": "pazaryeri seçilmedi"}
            return api.yukle_baslat(str(govde.get("is") or ""), [str(x) for x in pz], govde.get("onay") is True,
                                    tekrar=govde.get("tekrar") is True, belirsizi_gec=govde.get("belirsizi_gec") is True,
                                    mesgul=mesgul)
    except ValueError as e:
        return {"status": "err", "hata": str(e)[:200]}
    return {"status": "err", "hata": "bilinmeyen uç"}
