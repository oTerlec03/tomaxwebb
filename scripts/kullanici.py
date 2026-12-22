from __future__ import annotations

import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import giris


def main() -> int:
    a = sys.argv[1:]
    if not a or a[0] not in ("ekle", "sil", "liste") or (a[0] != "liste" and len(a) < 2):
        print("python scripts/kullanici.py ekle AD | sil AD | liste")
        return 2
    if a[0] == "liste":
        print("\n".join(giris.kullanici_listesi()) or "(kullanıcı yok — giriş KAPALI)")
        return 0
    if a[0] == "sil":
        print("silindi" if giris.kullanici_sil(a[1]) else "böyle bir kullanıcı yok")
        return 0
    s1 = getpass.getpass("Şifre (en az 8 karakter):")
    s2 = getpass.getpass("Şifre (tekrar): ")
    if s1 != s2:
        print("Şifreler aynı değil.")
        return 1
    try:
        giris.kullanici_ekle(a[1], s1)
    except ValueError as e:
        print("Hata:", e)
        return 1
    print(f"'{a[1]}' kaydedildi. Kokpit girişi artık zorunlu.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
