"""Write one coherent Yahoo snapshot into the Pages build."""
import json
import os
from pathlib import Path
from urllib.request import urlopen

from market_data import fetch_market


def build():
    try:
        snapshot = fetch_market()
        if snapshot["option_error"]:
            print("::warning::Publishing equities only. No usable matching put quotes.")
            snapshot["option_error"] = "No matching put prices for this session. Price history and exposure remain available."
        print("Yahoo bar", snapshot["market_bar"], "expiry", snapshot["selected_expiry"])
    except Exception as error:
        print(f"::warning::Yahoo refresh failed ({type(error).__name__})")
        if os.getenv("GITHUB_EVENT_NAME") == "schedule":
            # Leave the published version intact on transient provider failures.
            raise
        snapshot = json.loads(Path("data/latest.json").read_text())
        try:
            with urlopen("https://anfedoro.github.io/tsi-bi/data/latest.json", timeout=10) as response:
                previous = json.load(response)
            if previous["fetched_utc"] > snapshot["fetched_utc"] and all(
                p.get("premium", 0) > 0 for p in previous["puts"].values()
            ):
                snapshot = previous
        except (OSError, ValueError, KeyError):
            pass
        print("Using saved snapshot from", snapshot["fetched_utc"])
    Path("public/data/latest.json").write_text(json.dumps(snapshot, allow_nan=False))


if __name__ == "__main__":
    build()
