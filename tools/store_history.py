"""Backfill of our store's listings (owner, 2026-10-17: "use all sales data we have"): every store opening in this PC's
local runner logs (logs/crawl_*.log), with what was put in the store (the ADDED lines: item, units, price) and the
stock record it sent at that opening ("stock recorded (store opening (before listing)): U units of N items"), so
research/optimize/bt_store_sales.py can pair each opening with its record on the server (central/ops.db inventory) and
the next one: what was listed, at what price, and what sold. Writes research/optimize/store_history_<machine>.json
(commit and push it). Read-only on the logs.

    .venv/Scripts/python.exe tools/store_history.py
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import sync_client  # noqa: E402

STARTED = re.compile(r"^Started (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)")
STOCK = re.compile(r"stock recorded \(store opening \(before listing\)\): (\d+) units of (\d+) items")
ADDED = re.compile(r"ADDED\s+(.+?) x(\d+) at ([\d,]+):")
PLAN = re.compile(r"PLAN: \d+ listings, priced at fair x ([\d.]+)")


def openings(path):
    out, started, cur = [], None, None
    for line in open(path, encoding="utf-8", errors="replace"):
        g = STARTED.match(line)
        if g:
            started = g.group(1)
            continue
        g = STOCK.search(line)
        if g:
            if cur:
                out.append(cur)
            cur = {"file": os.path.basename(path), "started": started, "stock_units": int(g.group(1)),
                   "stock_items": int(g.group(2)), "loc": None, "listings": [], "opened": False}
            continue
        if cur is None:
            continue
        g = PLAN.search(line)
        if g:
            cur["loc"] = float(g.group(1))
            continue
        g = ADDED.search(line)
        if g:
            cur["listings"].append({"name": g.group(1).strip(), "units": int(g.group(2)),
                                    "price": int(g.group(3).replace(",", ""))})
            continue
        if line.strip() == "OPENED":
            cur["opened"] = True
            out.append(cur)
            cur = None
    if cur:
        out.append(cur)
    return [o for o in out if o["listings"]]


def main():
    machine = sync_client.load_config().get("machine") or "unknown"
    rows = []
    for p in sorted(glob.glob(os.path.join(ROOT, "logs", "crawl_*.log"))):
        rows += openings(p)
    out = os.path.join(ROOT, "research", "optimize", f"store_history_{machine}.json")
    json.dump({"machine": machine, "openings": rows}, open(out, "w", encoding="utf-8"), indent=1)
    print(f"{len(rows)} store openings with listings ({sum(o['opened'] for o in rows)} opened) -> {out}")


if __name__ == "__main__":
    main()
