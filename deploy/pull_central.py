"""Download a copy of the central database (every machine's data, as the server holds it) to
central/central.db, with this PC's upload token (config.local.json): any scraping PC can query all the data
locally, without the website PC's SSH key. Screenshots are not included (deploy/fetch_central.py --images,
on the website PC). Read-only on the server: it takes a consistent SQLite backup and sends it.

    python deploy/pull_central.py
    python deploy/pull_central.py --to some/other.db
"""
import argparse
import os
import sqlite3
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import sync_client   # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=os.path.join(ROOT, "central", "central.db"))
    args = ap.parse_args()
    cfg = sync_client.load_config()
    t = time.time()
    req = urllib.request.Request(cfg["server"].rstrip("/") + "/api/snapshot",
                                 headers={"Authorization": f"Bearer {cfg['token']}"})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = r.read()
    os.makedirs(os.path.dirname(os.path.abspath(args.to)), exist_ok=True)
    tmp = args.to + ".download"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, args.to)
    db = sqlite3.connect(f"file:{args.to}?mode=ro", uri=True)
    by_machine = db.execute("SELECT machine, COUNT(*), MAX(scanned_at) FROM scans GROUP BY machine").fetchall()
    print(f"saved {args.to} ({len(data) / 2**20:.1f} MB in {time.time() - t:.1f} s): "
          + ", ".join(f"{m}: {n} shop visits, latest {last}" for m, n, last in by_machine))


if __name__ == "__main__":
    main()
