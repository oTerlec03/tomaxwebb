from os import getenv as _release_env
#!/usr/bin/env python3


import argparse, email, imaplib, json, os, re, sys, time
from email import policy
from email.utils import parsedate_to_datetime
from pathlib import Path

GONDEREN = _release_env("KOKPIT_MIRAKL_SENDER", '')
KONU = "Multi-factor Authentication"
KOD_RE = re.compile(r"verification code is:\s*(\d{4,8})", re.I)
VARSAYILAN_CFG = Path(__file__).resolve().parent.parent / "data" / "imap_otp.json"


def kod_ayikla(ham: bytes):

    m = email.message_from_bytes(ham, policy=policy.default)
    gonderen = str(m.get("From", "")).lower()
    if not GONDEREN or GONDEREN not in gonderen or KONU.lower() not in str(m.get("Subject", "")).lower():
        return None
    govde = m.get_body(preferencelist=("plain", "html"))
    metin = govde.get_content() if govde else ""
    k = KOD_RE.search(metin)
    if not k:
        return None
    try:
        zaman = parsedate_to_datetime(m["Date"]).timestamp()
    except Exception:
        zaman = time.time()
    return zaman, k.group(1)


def _cfg() -> dict:
    yol = Path(os.environ.get("MIRAKL_IMAP_CONFIG", VARSAYILAN_CFG))
    if not yol.exists():
        raise SystemExit(f"IMAP yapılandırması yok: {yol} (host/port/user/password)")
    return json.loads(yol.read_text(encoding="utf-8"))


def son_kod(sonra: float = 0.0):
    if not GONDEREN:
        return None

    c = _cfg()
    im = imaplib.IMAP4_SSL(c["host"], int(c.get("port", 993)), timeout=30)
    try:
        im.login(c["user"], c["password"])
        im.select("INBOX", readonly=True)
        tarih = time.strftime("%d-%b-%Y", time.gmtime(max(sonra, time.time() - 86400)))
        durum, veri = im.search(None, "FROM", f'"{GONDEREN}"', "SINCE", tarih)
        if durum != "OK":
            return None
        for num in reversed(veri[0].split()[-5:]):
            d, parca = im.fetch(num, "(BODY.PEEK[])")
            if d != "OK" or not parca or not isinstance(parca[0], tuple):
                continue
            r = kod_ayikla(parca[0][1])
            if r and r[0] >= sonra:
                return r[1]
        return None
    finally:
        try:
            im.logout()
        except Exception:
            pass


def kod_bekle(sonra: float, azami_sn: int = 90, aralik: float = 3.0):

    bitis = time.time() + azami_sn
    while time.time() < bitis:
        k = son_kod(sonra)
        if k:
            return k
        time.sleep(aralik)
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bekle", action="store_true")
    ap.add_argument("--azami", type=int, default=90)
    ap.add_argument("--dosya")
    a = ap.parse_args()
    if a.dosya:
        r = kod_ayikla(Path(a.dosya).read_bytes())
        print("kod:", r[1] if r else None, "| zaman:", time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r[0])) if r else "-")
        return 0 if r else 1
    if a.bekle:
        k = kod_bekle(time.time() - 120, a.azami)
        print("kod:", k)
        return 0 if k else 1
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
