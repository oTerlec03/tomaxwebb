from __future__ import annotations
from os import getenv as _release_env

import base64
import json
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CRED_YOL = ROOT / "data" / "wp_cred.json"
TTL = timedelta(hours=240)
SITE = _release_env("KOKPIT_WP_SITE", 'https://example.invalid')

AD_ONEKI = "fatura-"


RASTGELE_EK_UZUNLUK = 12
TEMIZLIK_AZAMI_SAYFA = 50

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/152.0.0.0 Safari/537.36")


def _ad_temizle(ad: str) -> str:
    ad = re.sub(r"[^A-Za-z0-9._-]", "_", Path(ad).name)
    if not ad.lower().endswith(".pdf"):
        ad += ".pdf"
    return AD_ONEKI + ad


def _uzak_ad(yerel_ad: str) -> str:

    temel = _ad_temizle(yerel_ad)[:-4]
    ek = secrets.token_urlsafe(RASTGELE_EK_UZUNLUK)[:RASTGELE_EK_UZUNLUK]
    ek = re.sub(r"[^A-Za-z0-9]", "x", ek)
    return f"{temel}-{ek}.pdf"


def _cred():
    try:
        d = json.loads(CRED_YOL.read_text(encoding="utf-8"))
        return (str(d.get("kullanici") or ""),
                str(d.get("uygulama_parolasi") or ""))
    except Exception:
        return "", ""


def _rest(metod, yol, govde=None, dosya=None):

    import httpx
    kullanici, app_parola = _cred()
    if not kullanici or not app_parola:
        raise RuntimeError("WP kimliği yok/eksik — data/wp_cred.json "
                           "{'kullanici','uygulama_parolasi'} (uygulama "
                           "parolası ŞART, normal şifre çalışmaz)")
    b64 = base64.b64encode(f"{kullanici}:{app_parola}".encode()).decode()
    H = {"accept": "application/json", "user-agent": _UA,
         "authorization": "Basic " + b64}
    url = SITE + yol
    son_hata = ""
    for _deneme in range(3):
        try:
            if dosya:
                r = httpx.request(metod, url, headers=H,
                                  files={"file": (dosya[0], dosya[1],
                                                  "application/pdf")},
                                  data=govde or {}, timeout=90)
            elif govde is not None:
                r = httpx.request(metod, url, headers={**H,
                                 "Content-Type": "application/json"},
                                  json=govde, timeout=60)
            else:
                r = httpx.request(metod, url, headers=H, timeout=60)
            try:
                j = r.json()
            except Exception:
                j = None
            return {"s": r.status_code, "b": r.text[:400], "j": j}
        except httpx.TransportError as _e:
            son_hata = f"bağlantı: {str(_e)[:120]}"
            time.sleep(3)
    raise RuntimeError(f"WP bağlantı hatası (3 deneme): {son_hata}")


def _yetki_hata(r: dict):
    if r.get("s") in (401, 403):
        raise RuntimeError(
            f"WP yetkisi yok ({r.get('s')}): uygulama parolası geçersiz "
            "ya da eksik — wp-admin → Profil → Uygulama Parolaları")


class FaturaWp:


    def __init__(self):
        self.son_ad = None

    def yukle(self, pdf_yolu: str | Path) -> str:
        pdf = Path(pdf_yolu)
        if not pdf.is_file():
            raise FileNotFoundError(f"dosya yok: {pdf}")
        if pdf.read_bytes()[:4] != b"%PDF":
            raise ValueError("bu bir PDF değil")
        ad = _uzak_ad(pdf.name)
        r = _rest("POST", "/wp-json/wp/v2/media",
                  govde={"title": ad, "caption": "Kokpit fatura aktarimi"},
                  dosya=(ad, pdf.read_bytes()))
        _yetki_hata(r)
        if r.get("s") not in (200, 201):
            raise RuntimeError(f"media yükleme → {r.get('s')}: "
                               f"{str(r.get('b'))[:160]}")
        j = r.get("j") or {}
        url = j.get("source_url") or j.get("link")
        if not url:
            raise RuntimeError("source_url yok: " + str(r.get("b"))[:160])


        if j.get("id"):
            try:
                rp = _rest("POST", f"/wp-json/wp/v2/media/{j.get('id')}",
                           govde={"status": "private"})
                if rp.get("s") not in (200, 201):
                    print(f"[fatura-wp] UYARI: medya gizlenemedi ({rp.get('s')}) — "
                          "docs/wp-mu-plugin kurulumu önerilir", flush=True)
            except Exception as e:
                print(f"[fatura-wp] UYARI: medya gizlenemedi: {e}", flush=True)
        self.son_ad = ad
        print(f"[fatura-wp] yuklendi: {ad} -> {url}", flush=True)
        return url

    def temizle(self, koru: set | None = None) -> int:

        koru = {a.lower() for a in (koru or set())}
        simdi = datetime.now(timezone.utc)


        kayitlar = []
        for sayfa in range(1, TEMIZLIK_AZAMI_SAYFA + 1):
            r = _rest("GET", "/wp-json/wp/v2/media?per_page=100&page="
                             f"{sayfa}&mime_type=application/pdf"
                             "&orderby=date&order=asc&status=inherit,private"
                             f"&search={AD_ONEKI.rstrip('-')}")
            if r.get("s") == 400 and sayfa > 1:
                break
            if r.get("s") != 200:
                print(f"[fatura-wp] medya listesi alinamadi: {r.get('s')}",
                      flush=True)
                if sayfa == 1:
                    return 0
                break
            parca = r.get("j") or []
            kayitlar.extend(parca)
            if len(parca) < 100:
                break
        silinen = 0
        for m in kayitlar:
            try:
                slug = str(m.get("slug") or "")
                dosya = str((m.get("source_url") or "").split("/")[-1])
                if (AD_ONEKI not in slug and AD_ONEKI not in dosya):
                    continue
                if slug.lower() in koru or dosya.lower() in koru:
                    continue
                tarih = str(m.get("date_gmt") or "")
                dt = datetime.fromisoformat(
                    tarih.replace("Z", "+00:00")) if tarih else None


                if dt is not None and dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                if dt is None or (simdi - dt) < TTL:
                    continue
                rd = _rest("DELETE",
                           f"/wp-json/wp/v2/media/{m.get('id')}?force=true")
                if rd.get("s") in (200, 202, 204):
                    silinen += 1
                    print(f"[fatura-wp] eski silindi: {dosya}", flush=True)
                else:
                    print(f"[fatura-wp] silinemedi ({dosya}): "
                          f"{rd.get('s')}", flush=True)
            except Exception as e:
                print(f"[fatura-wp] temizlik atlandi: {e}", flush=True)
        return silinen

    def yukle_ve_temizle(self, pdf_yolu: str | Path) -> str:
        url = self.yukle(pdf_yolu)
        try:
            koru = {(self.son_ad or "").lower(),
                    (self.son_ad or "").lower()[:-4]}
            self.temizle(koru={k for k in koru if k})
        except Exception as e:
            print(f"[fatura-wp] temizlik hatasi (yukleme saglam): {e}",
                  flush=True)
        return url


def yukle_ve_temizle(pdf_yolu: str | Path) -> str:

    return FaturaWp().yukle_ve_temizle(pdf_yolu)
