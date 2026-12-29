import socket
import sys

import uvicorn

from api.seed_demo import seed
from api.service import SmartRideService
from data.database import DEFAULT_DB_PATH


# this computer's address on the Wi-Fi (no data is sent, it only picks the network)
def wifi_address() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


# --reset deletes the saved data. An empty database gets the demo people and rides.
def prepare_database(reset: bool) -> None:
    if reset:
        for ending in ("", "-wal", "-shm"):
            DEFAULT_DB_PATH.with_name(DEFAULT_DB_PATH.name + ending).unlink(missing_ok=True)
    service = SmartRideService()
    try:
        if service.users.get_user(1) is None:
            seed(service)
        elif not service.get_demo_accounts():
            print("NOTE: this database is from an older version. Run: uv run python main.py --reset")
    finally:
        service.close()


def main():
    # "--phone" also lets phones on the same Wi-Fi open the app
    phone = "--phone" in sys.argv
    prepare_database("--reset" in sys.argv)
    print("SmartRide is starting (Ctrl+C to stop).")
    print("  The app:                   http://127.0.0.1:8000")
    print("  Three phones side by side: http://127.0.0.1:8000/demo.html")
    if phone:
        print(f"  On a phone, same Wi-Fi:    http://{wifi_address()}:8000")
    uvicorn.run("api.main:app", host="0.0.0.0" if phone else "127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
