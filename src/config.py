from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent

CONFIG_DIR = BASE_DIR / "config"
DATA_DIR = BASE_DIR / "data"
PROFILES_DIR = BASE_DIR / "profiles"
DOCS_DIR = BASE_DIR / "docs"
DEPS_DIR = BASE_DIR / ".deps"


KEY_FILE = CONFIG_DIR / "vault.key"
CREDS_FILE = CONFIG_DIR / "credentials.json"
PLAIN_CREDS_FILE = CONFIG_DIR / "credentials.plain.json"


DB_FILE = DATA_DIR / "seller.db"


SELLER_PROFILE_DIR = PROFILES_DIR / "seller"


SMS_DEFAULT_HOST = "127.0.0.1"
SMS_DEFAULT_PORT = 8000


def ensure_dirs() -> None:

    for d in (CONFIG_DIR, DATA_DIR, PROFILES_DIR, DOCS_DIR, DEPS_DIR):
        d.mkdir(parents=True, exist_ok=True)
