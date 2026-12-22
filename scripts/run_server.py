import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uvicorn

from src import config, vault
from src.sms_server import app


def main() -> None:
    host = config.SMS_DEFAULT_HOST
    port = config.SMS_DEFAULT_PORT


    token = None
    try:
        creds = vault.load_credentials()
        token = creds.get("sms_bridge", {}).get("token")
    except Exception as e:
        print(f"Kimlik deposu okunamadı: {e}")


    if not token or len(str(token)) < 16 or str(token).upper().startswith("CHANGE_ME"):
        raise SystemExit("SMS köprüsü başlatılmadı: config/credentials.json içinde "
                         "sms_bridge.token en az 16 karakterlik gizli bir değer olmalı.")
    app.state.expected_token = token

    print(f"SMS köprüsü başlatılıyor: http://{host}:{port}")
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
