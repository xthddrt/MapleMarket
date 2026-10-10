"""Compare the scraping PCs' speed from the central server's data (every machine's room visits), with this
PC's upload token (config.local.json): no SSH key or review password needed. Read-only.

    python deploy/compare_pcs.py                                        # the last 24 hours
    python deploy/compare_pcs.py --since 2026-10-10T01:11:00-06:00 --until 2026-10-10T06:50:00-06:00

Per machine: rooms and shops per hour (walking included), seconds per room (from one room's start to the
next one's, same channel: a whole room visit), seconds per shop and listings per shop in busy rooms."""
import argparse
import os
import statistics
import sys
import urllib.parse
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sync_client   # noqa: E402

BUSY = 10   # rooms with at least this many shops logged: per-shop times compare like with like


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since")
    ap.add_argument("--until")
    args = ap.parse_args()
    query = urllib.parse.urlencode({k: v for k, v in (("since", args.since), ("until", args.until)) if v})
    crawls = sync_client.get(sync_client.load_config(), "/api/crawls" + ("?" + query if query else ""))["crawls"]
    t = lambda s: datetime.fromisoformat(s)
    for machine in sorted({c["machine"] or "?" for c in crawls}):
        cs = [c for c in crawls if (c["machine"] or "?") == machine and c["finished_at"]]
        if len(cs) < 2:
            print(f"{machine}: {len(cs)} room visits: not enough to compare")
            continue
        span_h = (t(cs[-1]["finished_at"]) - t(cs[0]["started_at"])).total_seconds() / 3600
        shops = sum(c["shops_logged"] or 0 for c in cs)
        cycles = [((t(b["started_at"]) - t(a["started_at"])).total_seconds(), a) for a, b in zip(cs, cs[1:])
                  if a["channel"] == b["channel"] and (t(b["started_at"]) - t(a["started_at"])).total_seconds() < 600]
        busy = [(s, c) for s, c in cycles if (c["shops_logged"] or 0) >= BUSY]
        print(f"{machine}: {len(cs)} room visits, channels {sorted({c['channel'] for c in cs})}, "
              f"{cs[0]['started_at'][11:16]}-{cs[-1]['finished_at'][11:16]} ({span_h:.1f} h)")
        print(f"  per hour: {len(cs) / span_h:.1f} rooms, {shops / span_h:.0f} shops")
        if cycles:
            print(f"  seconds per room visit (start to next start): median {statistics.median(s for s, _ in cycles):.0f}")
        if busy:
            per_shop = sum(s for s, _ in busy) / sum(c["shops_logged"] for _, c in busy)
            per_listing = sum(c["listings"] for _, c in busy) / sum(c["scans"] or 1 for _, c in busy)
            print(f"  busy rooms (>= {BUSY} shops): {len(busy)}, median {statistics.median(s for s, _ in busy):.0f} s, "
                  f"{per_shop:.1f} s per shop, {per_listing:.1f} listings per shop")


if __name__ == "__main__":
    main()
