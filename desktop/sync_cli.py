"""Push/pull the local desktop configuration to the shared HAZER API."""
import argparse
import getpass
import json
import os
from datetime import datetime

try:
    from . import hazer_bot as desktop_app
    from .sync_client import HazerCloudClient, HazerCloudError
except ImportError:
    import hazer_bot as desktop_app
    from sync_client import HazerCloudClient, HazerCloudError

def main():
    parser = argparse.ArgumentParser(description="HAZER Pro Ultra desktop cloud sync")
    parser.add_argument("--api", required=True, help="Base API URL, for example https://api.example.com")
    parser.add_argument("action", choices=("push", "pull"), help="push local settings or pull cloud settings")
    args = parser.parse_args()
    email = input("Email: ").strip()
    password = getpass.getpass("Password: ")
    client = HazerCloudClient(args.api)
    try:
        user = client.login(email, password)
        print(f"Signed in as {user.get('email', email)} ({user.get('role', 'user')}).")
        if args.action == "push":
            payload = desktop_app.load_settings()
            payload["backup_meta"] = {
                "product": "HAZER Pro Ultra",
                "format": 1,
                "created_at": datetime.now().isoformat(timespec="seconds")
            }
            result = client.push_snapshot(payload)
            print(result.get("message", "Cloud snapshot updated."))
        else:
            result = client.pull_snapshot()
            payload = result.get("payload")
            meta = payload.get("backup_meta", {}) if isinstance(payload, dict) else {}
            if not isinstance(payload, dict) or meta.get("product") != "HAZER Pro Ultra":
                raise HazerCloudError("Cloud snapshot is missing or is not a HAZER backup.")
            os.makedirs(desktop_app.DATA_DIR, exist_ok=True)
            with open(desktop_app.SETTINGS_PATH, "w", encoding="utf-8") as file:
                json.dump(payload, file, ensure_ascii=False, indent=2)
            print(f"Cloud settings restored. Updated at: {result.get('updated_at') or 'not recorded'}")
    except (HazerCloudError, KeyError, OSError, ValueError) as exc:
        raise SystemExit(f"Sync failed: {exc}")

if __name__ == "__main__":
    main()
