from __future__ import annotations
from os import getenv as _release_env

import json
import re
import secrets
import shutil
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AYAR_YOL = ROOT / "data" / "fatura_sunucu.json"
KLASOR = _release_env("KOKPIT_INVOICE_PATH", '')
UNC = _release_env("KOKPIT_INVOICE_SHARE", '')
KOK = _release_env("KOKPIT_INVOICE_BASE_URL", 'https://invoices.example.invalid/')
KIMLIK = Path.home() / "invoice.cred"
AD_ONEKI = "fatura-"
TTL_GUN = 10
RASTGELE_EK_UZUNLUK = 14
DIS_IP_UCLARI = ("https://api.ipify.org", "https://ifconfig.me/ip")
DOH_UCLARI = ("https://cloudflare-dns.com/dns-query", "https://dns.google/resolve")
DIS_KONTROL_SN = 300
DIS_KONTROL_UYGUN_SN = 60
_DIS_ONBELLEK: dict = {"z": 0.0, "v": None, "host": None}
_KAPALI_DEGERLER = {"false", "0", "hayir", "hayır", "kapali", "kapalı", "no", "off"}
_IPV4 = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")


def _dis_ip(istemci) -> str | None:

    for uc in DIS_IP_UCLARI:
        try:
            r = istemci.get(uc)
            ip = (r.text or "").strip()
            if r.status_code == 200 and _IPV4.match(ip):
                return ip
        except Exception:
            continue
    return None


def _genel_dns(istemci, host: str) -> set[str] | None:

    for uc in DOH_UCLARI:
        try:
            r = istemci.get(uc, params={"name": host, "type": "A"},
                            headers={"accept": "application/dns-json"})
            if r.status_code != 200:
                continue
            j = r.json()
            if j.get("Status") != 0:
                continue
            ipler = {str(a.get("data") or "").strip() for a in (j.get("Answer") or [])
                     if a.get("type") == 1 and _IPV4.match(str(a.get("data") or "").strip())}
            if ipler:
                return ipler
        except Exception:
            continue
    return None


def dis_erisim_kontrol(host: str | None = None, zaman_asimi: float = 3.0, force: bool = False) -> tuple[bool, str]:

    if host is None:
        from urllib.parse import urlparse
        host = urlparse(str(_ayar().get("kok") or KOK)).hostname or ""
    _dk = _ayar().get("dis_kontrol")
    if _dk is False or (isinstance(_dk, (str, int)) and str(_dk).strip().lower() in _KAPALI_DEGERLER):
        return True, "dış erişim kontrolü ayarla kapalı"
    simdi = time.time()
    if (not force and _DIS_ONBELLEK["v"] is not None and _DIS_ONBELLEK["host"] == host
            and simdi - _DIS_ONBELLEK["z"] < (DIS_KONTROL_SN if _DIS_ONBELLEK["v"][0] is False
                                               else DIS_KONTROL_UYGUN_SN)):
        return _DIS_ONBELLEK["v"]
    import httpx
    with httpx.Client(timeout=zaman_asimi, follow_redirects=True) as c:
        dis = _dis_ip(c)
        dns = _genel_dns(c, host)
    if not dis or not dns:
        v = (True, f"belirlenemedi (dış IP={dis or '?'}, {host} DNS={','.join(sorted(dns)) if dns else '?'})")
    elif dis in dns:
        v = (True, f"dış IP {dis} = {host} DNS")
    else:

        v = (False, f"dış IP {dis} ≠ DNS {','.join(sorted(dns))} (ofis hattı kapalı?)")
    _DIS_ONBELLEK.update(z=simdi, v=v, host=host)
    return v


def _ayar() -> dict:
    try:
        return (json.loads(AYAR_YOL.read_text(encoding="utf-8")).get("b2b") or {})
    except Exception:
        return {}


def _uzak_ad(yerel_ad: str) -> str:
    govde = re.sub(r"[^A-Za-z0-9._-]", "_", Path(yerel_ad).stem)[:60]
    if govde.lower().startswith(AD_ONEKI):
        govde = govde[len(AD_ONEKI):]
    ek = secrets.token_hex(RASTGELE_EK_UZUNLUK // 2)
    return f"{AD_ONEKI}{govde}-{ek}.pdf"


def _yerel_kopyala(pdf: Path, klasor: Path, ad: str) -> None:
    klasor.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pdf, klasor / ad)
    sinir = time.time() - TTL_GUN * 86400
    for f in klasor.glob(AD_ONEKI + "*.pdf"):
        try:
            if f.stat().st_mtime < sinir:
                f.unlink()
        except OSError:
            continue


_PS = r"""
param($Kimlik, $Unc, $Goreli, $Kaynak, $Ad, $Onek, $Gun)
$ErrorActionPreference = 'Stop'
$c = Import-Clixml $Kimlik
New-PSDrive -Name FB2B -PSProvider FileSystem -Root $Unc -Credential $c | Out-Null
$h = Join-Path 'FB2B:\' $Goreli
if (-not (Test-Path $h)) { New-Item -ItemType Directory -Path $h | Out-Null }
Copy-Item -LiteralPath $Kaynak -Destination (Join-Path $h $Ad)
Get-ChildItem $h -Filter ($Onek + '*.pdf') -File |
  Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-[int]$Gun) } |
  Remove-Item -Force -ErrorAction SilentlyContinue
'TAMAM'
"""


def _uzak_kopyala(pdf: Path, unc: str, klasor: str, ad: str) -> None:
    if not KIMLIK.exists():
        raise RuntimeError(f"sunucu kimlik dosyası yok: {KIMLIK}")
    goreli = re.sub(r"^[A-Za-z]:\\", "", klasor)
    betik = ROOT / "data" / "_fatura_b2b.ps1"
    betik.write_text(_PS, encoding="utf-8-sig")
    r = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(betik),
         "-Kimlik", str(KIMLIK), "-Unc", unc, "-Goreli", goreli, "-Kaynak", str(pdf),
         "-Ad", ad, "-Onek", AD_ONEKI, "-Gun", str(TTL_GUN)],
        capture_output=True, text=True, timeout=90)
    if "TAMAM" not in (r.stdout or ""):
        raise RuntimeError("B2B sunucusuna kopyalanamadı: "
                           + ((r.stderr or r.stdout or "").strip().splitlines() or ["?"])[0][:160])


def yukle_ve_temizle(pdf_yolu: str | Path) -> str:

    pdf = Path(pdf_yolu)
    if pdf.read_bytes()[:4] != b"%PDF":
        raise ValueError("PDF değil")
    a = _ayar()
    klasor = str(a.get("klasor") or KLASOR)
    kok = str(a.get("kok") or KOK).rstrip("/") + "/"
    if not klasor.strip() or ".invalid/" in kok or not kok.startswith("https://"):
        raise ValueError("Fatura klasörü ve HTTPS adresi gerekli")
    ad = _uzak_ad(pdf.name)
    if Path(klasor).parent.exists():


        from urllib.parse import urlparse
        uygun, neden = dis_erisim_kontrol(urlparse(kok).hostname or "")
        if not uygun:
            raise RuntimeError("B2B sitesi dışarıdan erişilemiyor: " + neden)
        _yerel_kopyala(pdf, Path(klasor), ad)
    else:
        _uzak_kopyala(pdf, str(a.get("unc") or UNC), klasor, ad)
    url = kok + ad
    import httpx
    r = httpx.head(url, timeout=20, follow_redirects=True)
    if r.status_code != 200 or "pdf" not in (r.headers.get("content-type") or "").lower():
        raise RuntimeError(f"B2B linki açılmıyor (HTTP {r.status_code}) — {url}")
    return url
