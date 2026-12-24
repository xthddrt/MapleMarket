"""The buyer/seller accounts' schedule, one of two (central_server.TRADE_SCHEDULES; owner, 2026-12-24: "i want two sets of times
one is what we have now with 1 hour one trader option and second is old set of full over lap 2 trader at any one point in
time. So we can easily switch between them"; OWNER_DECISIONS 327). SWITCHED ONLY ON THE OWNER'S WORD.

    .venv/bin/python tools/trader_schedule.py             which one is on, who is in until when, the next login
    .venv/bin/python tools/trader_schedule.py solo        7 h in, 5 h out: one trader alone, only buying, the hour before each login
    .venv/bin/python tools/trader_schedule.py overlap     8 h in, 4 h out: two traders in at any time

The logins are the same in both, every 4 hours. It counts at once, no deploy and no restart: to overlap, the one in longest
stays an hour more (one logged out already in that hour comes back at its next login); to solo in the hour before a login, the
one past its 7 hours is logged out at this PC's next look (every 15 minutes).
--config FILE: the PC config with the server and token (default: this checkout's, else a runner's, ~/MapleMarket-N)."""
import argparse
import glob
import json
import os
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import sync_client  # noqa: E402

WORDS = {"solo": "1-hour solo (7 h in, 5 h out, one trader alone the hour before each login)",
         "overlap": "full overlap (8 h in, 4 h out, two traders in at any time)"}


def config(path=None):
    """The first config that names the server and a token."""
    for p in [path] if path else [os.path.join(ROOT, "config.local.json")] + sorted(glob.glob(os.path.expanduser("~/MapleMarket-*/config.local.json"))):
        try:
            with open(p, encoding="utf-8") as f:
                cfg = json.load(f)
        except (OSError, ValueError):
            continue
        if cfg.get("server") and cfg.get("token"):
            return cfg
    raise SystemExit("no config with the server and a token found: --config FILE")


def clock(t):
    return datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone().strftime("%-I:%M %p")


def main(argv):
    ap = argparse.ArgumentParser(description="the traders' schedule: solo or overlap")
    ap.add_argument("schedule", nargs="?", choices=sorted(WORDS))
    ap.add_argument("--config")
    a = ap.parse_args(argv)
    d = sync_client.post(config(a.config), "/api/shift/trade", {"schedule": a.schedule} if a.schedule else {}, timeout=30)
    print(("" if d["was"] == d["schedule"] else f"switched from {d['was']}: ") + WORDS[d["schedule"]])
    for account, s in d["accounts"].items():
        print(f"  {account}: " + ("no shifts on" if not s else f"{'in until' if s['on'] else 'out until'} {clock(s['until'])}"))
    if d["next_in"]:
        print(f"  next login: {d['next_in']} at {clock(d['at'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
