import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import vault


def main() -> None:
    out = vault.encrypt_plain()
    print(f"Şifreli kimlikler yazıldı: {out}")


if __name__ == "__main__":
    main()
