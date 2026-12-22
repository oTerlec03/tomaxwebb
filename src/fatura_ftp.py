from __future__ import annotations
from os import getenv as _release_env

import json
import os
import re
import secrets
import ssl
from datetime import datetime, timedelta, timezone
from ftplib import FTP, FTP_TLS, all_errors
from pathlib import Path
try:
    from src.hata_log import sessiz as _sessiz
except ImportError:
    from hata_log import sessiz as _sessiz

ROOT = Path(__file__).resolve().parent.parent
CRED_YOL = ROOT / "data" / "ftp_cred.json"

BASE_DIZIN = "/public_html/api-invoices-2026"
URL_KALIP = _release_env("KOKPIT_INVOICE_URL", 'https://invoices.example.invalid/{ad}')
TTL = timedelta(hours=240)


def _ayar(adi: str, varsayilan=None):

    try:
        d = json.loads(CRED_YOL.read_text(encoding="utf-8"))
        return d.get(adi, varsayilan)
    except Exception:
        return varsayilan


def _cred(adi: str) -> str:

    try:
        d = json.loads(CRED_YOL.read_text(encoding="utf-8"))
        if d.get(adi):
            return str(d[adi])
    except Exception as _sh:
        _sessiz(_sh)
    env = {"host": "FTP_HOST", "kullanici": "FTP_USER",
           "parola": "FTP_PASS"}[adi]
    return os.environ.get(env, "")


def _ad_temizle(ad: str) -> str:

    ad = re.sub(r"[^A-Za-z0-9._-]", "_", Path(ad).name)
    if not ad.lower().endswith(".pdf"):
        ad += ".pdf"
    return ad


def _uzak_ad(yerel_ad: str) -> str:

    ek = re.sub(r"[^A-Za-z0-9]", "x", secrets.token_urlsafe(12)[:12])
    return f"{_ad_temizle(yerel_ad)[:-4]}-{ek}.pdf"


class FaturaYukleyici:


    def __init__(self, host: str | None = None, kullanici: str | None = None,
                 parola: str | None = None, port: int = 21,
                 dizin: str = BASE_DIZIN, url_kalip: str = URL_KALIP,
                 tls: str = "auto", timeout: int = 30):
        self.host = host or _cred("host")
        self.kullanici = kullanici or _cred("kullanici")
        self.parola = parola or _cred("parola")
        self.port = int(port)
        self.dizin = dizin.rstrip("/")
        self.url_kalip = url_kalip
        self.tls = tls
        self.timeout = timeout


        self.tls_dogrula = bool(_ayar("tls_dogrula", True))
        self.duz_ftp_izin = bool(_ayar("duz_ftp_izin", False))
        self.son_ad = None
        if not (self.host and self.kullanici and self.parola):
            raise RuntimeError(
                "FTP kimliği eksik — data/ftp_cred.json içine "
                "{'host','kullanici','parola'} yaz ya da parametre/.env ver")


    def _baglan(self):

        hatalar = []
        if self.tls == "hayır":
            denemeler = [False] if self.duz_ftp_izin else []
        elif self.tls == "evet":
            denemeler = [True]
        else:
            denemeler = [True, False] if self.duz_ftp_izin else [True]
        if not denemeler:
            raise RuntimeError("düz FTP kapalı — ftp_cred.json'da duz_ftp_izin "
                               "true değil (TLS kullanın)")
        for tls_dene in denemeler:
            try:
                if tls_dene:
                    ctx = ssl.create_default_context()
                    if not self.tls_dogrula:
                        ctx.check_hostname = False
                        ctx.verify_mode = ssl.CERT_NONE
                    ftp = FTP_TLS(context=ctx, timeout=self.timeout)
                else:
                    ftp = FTP(timeout=self.timeout)
                ftp.connect(self.host, self.port)
                ftp.login(self.kullanici, self.parola)
                if tls_dene:
                    ftp.prot_p()
                ftp.voidcmd("TYPE I")
                return ftp, ("FTPS" if tls_dene else "FTP")
            except Exception as e:
                hatalar.append(f"{'FTPS' if tls_dene else 'FTP'}: {e}")
        raise RuntimeError("FTP bağlanamadı — " + " | ".join(hatalar))

    def _dizin_var_yap(self, ftp) -> None:
        parcalar = [p for p in self.dizin.split("/") if p]
        yol = ""
        for p in parcalar:
            yol += "/" + p
            try:
                ftp.mkd(yol)
            except Exception as _sh:
                _sessiz(_sh)


    def yukle(self, pdf_yolu: str | Path) -> str:

        pdf = Path(pdf_yolu)
        if not pdf.is_file():
            raise FileNotFoundError(f"dosya yok: {pdf}")
        if pdf.read_bytes()[:4] != b"%PDF":
            raise ValueError("bu bir PDF değil")
        ad = _uzak_ad(pdf.name)
        self.son_ad = ad
        ftp, mod = self._baglan()
        try:
            self._dizin_var_yap(ftp)
            with pdf.open("rb") as f:
                ftp.storbinary(f"STOR {self.dizin}/{ad}", f)
            print(f"[fatura-ftp] yuklendi ({mod}): {ad} "
                  f"({pdf.stat().st_size} bayt)", flush=True)
        finally:
            try:
                ftp.quit()
            except Exception:
                try:
                    ftp.close()
                except Exception as _sh:
                    _sessiz(_sh)
        return self.url_kalip.format(ad=ad)


    def temizle(self, koru: set | None = None) -> int:

        koru = koru or set()
        simdi = datetime.now(timezone.utc)
        silinen = 0
        ftp, _ = self._baglan()
        try:
            try:
                kayitlar = list(ftp.mlsd(self.dizin,
                                         facts=["modify", "type", "size"]))
            except Exception as e:
                print(f"[fatura-ftp] mlsd hatasi: {e}", flush=True)
                return 0
            for ad, facts in kayitlar:
                try:
                    if not ad.lower().endswith(".pdf"):
                        continue
                    if facts.get("type") == "dir":
                        continue
                    if ad in koru:
                        continue
                    m = str(facts.get("modify") or "")

                    if not re.fullmatch(r"\d{14}(\.\d+)?", m):
                        continue
                    dt = datetime.strptime(m[:14], "%Y%m%d%H%M%S").replace(
                        tzinfo=timezone.utc)
                    yas = simdi - dt
                    if yas < TTL:
                        continue
                    ftp.delete(f"{self.dizin}/{ad}")
                    silinen += 1
                    print(f"[fatura-ftp] eski silindi: {ad} "
                          f"({yas.total_seconds() / 86400:.1f} gun)", flush=True)
                except Exception as e:
                    print(f"[fatura-ftp] silme atlandi ({ad}): {e}", flush=True)
        finally:
            try:
                ftp.quit()
            except Exception:
                try:
                    ftp.close()
                except Exception as _sh:
                    _sessiz(_sh)
        return silinen


    def yukle_ve_temizle(self, pdf_yolu: str | Path) -> str:

        url = self.yukle(pdf_yolu)
        try:
            self.temizle(koru={self.son_ad} if self.son_ad else set())
        except Exception as e:
            print(f"[fatura-ftp] temizlik hatasi (yukleme saglam): {e}",
                  flush=True)
        return url


def yukle_ve_temizle(pdf_yolu: str | Path, **kwargs) -> str:

    return FaturaYukleyici(**kwargs).yukle_ve_temizle(pdf_yolu)
