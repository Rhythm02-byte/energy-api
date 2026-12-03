"""Smart-meter simulator: sends realistic kWh readings to the Energy API.

It first replays the last --hours quickly so the dashboard fills up, then keeps
sending one reading per device every 15 minutes, like a real smart meter.

    API_TOKEN=... python scripts/simulate_meter.py --url https://energy-api.vercel.app

Stop it with Ctrl+C. Standard library only, so it runs without the venv.
"""

import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta

STEP = timedelta(minutes=15)  # German smart meters report in 15-minute intervals.

# Average power (kW) per hour of the day for a 2-3 person flat in winter:
# low at night, a morning bump, cooking at noon, and the evening peak.
HOME_KW = [0.30, 0.28, 0.27, 0.27, 0.28, 0.35, 0.60, 0.90, 0.80, 0.60, 0.55, 0.60,
           0.90, 0.70, 0.55, 0.50, 0.60, 0.90, 1.40, 1.50, 1.20, 0.90, 0.60, 0.40]
FRIDGE_KW = 0.06  # A fridge-freezer cycles around 60 W on average.


def kwh_for(device: str, at: datetime) -> float:
    """Energy used by a device in the 15 minutes before `at`, with some noise."""
    kw = HOME_KW[at.hour] if device == "home-main" else FRIDGE_KW
    hours = STEP.total_seconds() / 3600
    return round(kw * hours * random.uniform(0.85, 1.15), 3)


def send(url: str, token: str, device: str, at: datetime) -> None:
    body = json.dumps({"device_id": device, "kwh": kwh_for(device, at), "timestamp": at.isoformat()})
    req = urllib.request.Request(
        f"{url.rstrip('/')}/readings",
        data=body.encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as res:
        print(f"{at:%d %b %H:%M}  {device:<10} {json.loads(body)['kwh']:.3f} kWh  -> {res.status}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="API base URL (default: local server)")
    parser.add_argument("--hours", type=float, default=6, help="hours of history to replay first (default: 6)")
    parser.add_argument("--delay", type=float, default=1.0, help="seconds between replayed readings (default: 1)")
    parser.add_argument("--once", action="store_true", help="stop after the replay instead of going live")
    args = parser.parse_args()

    token = os.environ.get("API_TOKEN")
    if not token:
        print("Set API_TOKEN to the token the API expects.", file=sys.stderr)
        return 2

    devices = ["home-main", "fridge"]
    now = datetime.now().astimezone()
    # Start on a 15-minute boundary, --hours ago.
    at = now.replace(minute=now.minute - now.minute % 15, second=0, microsecond=0) - timedelta(hours=args.hours)

    try:
        while True:
            at += STEP
            if at > datetime.now().astimezone():
                if args.once:
                    return 0
                print(f"Live: next reading at {at:%H:%M}")
                time.sleep((at - datetime.now().astimezone()).total_seconds())
            for device in devices:
                send(args.url, token, device, at)
            if at < datetime.now().astimezone():
                time.sleep(args.delay)
    except urllib.error.HTTPError as err:
        print(f"The API refused a reading: {err.code} {err.read().decode()[:200]}", file=sys.stderr)
        return 1
    except urllib.error.URLError as err:
        print(f"Can't reach {args.url}: {err.reason}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
