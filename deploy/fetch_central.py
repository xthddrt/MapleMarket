"""Download a copy of the central database (everything every scraping PC has uploaded) to
central/central.db, taken as a consistent snapshot on the server first. Needs the server's SSH key
(~/.ssh/maple-lightsail.pem).

    python deploy/fetch_central.py
    python deploy/fetch_central.py --images   # also the uploaded screenshots, to central/images/<machine>/
                                              # (not this PC's own: its captures/ has them; for verify_central.py)

Open central/central.db with any SQLite tool, or run the review page on it locally:
    PowerShell: $env:MARKET_ROOT="central"; python central_server.py --port 8765
"""
import gzip
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys

HOST = "maplestory-market.com"   # (by name: the server moved from 99.79.85.228 to 16.55.71.78, 2026-11-12, and the fixed address went nowhere)
KEY = os.path.expanduser(os.path.join("~", ".ssh", "maple-lightsail.pem"))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.join(ROOT, "central", "central.db")
OPS_DEST = os.path.join(ROOT, "central", "ops.db")   # buy orders, channel claims
MONEY_DEST = os.path.join(ROOT, "central", "money.db")   # the money accounts' swaps (each side's posted stock, costs)
SSH = ["-i", KEY, "-o", "StrictHostKeyChecking=accept-new"]


def main():
    os.makedirs(os.path.dirname(DEST), exist_ok=True)
    if "--images" in sys.argv:
        images = os.path.join(os.path.dirname(DEST), "images")
        os.makedirs(images, exist_ok=True)
        own = None
        if os.path.exists(os.path.join(ROOT, "config.local.json")):
            own = json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8")).get("machine")
        listing = subprocess.run(["ssh", *SSH, f"ubuntu@{HOST}", "sudo ls /srv/market/data/images"],
                                 check=True, capture_output=True, text=True).stdout.split()
        for machine in (m for m in listing if m != own):
            print(f"screenshots of {machine}...", flush=True)
            ssh = subprocess.Popen(["ssh", *SSH, f"ubuntu@{HOST}", f"sudo tar -C /srv/market/data/images -cf - {machine}"],
                                   stdout=subprocess.PIPE)
            subprocess.run(["tar", "-C", images, "-xf", "-"], stdin=ssh.stdout, check=True)
            ssh.wait()
    try:
        _rsync("/srv/market/data/central.db", DEST)
    except Exception as e:   # noqa: BLE001  (no rsync here, e.g. Windows, or it failed: the full copy, as before)
        print(f"rsync fetch not used ({type(e).__name__}: {e}): the full copy", flush=True)
        _copy("/srv/market/data/central.db", DEST)
    try:   # buy orders and channel claims (central_server's ops.db since 2026-10-15; central.db's copies stop at id 398)
        _copy("/srv/market/data/ops.db", OPS_DEST)
        n = sqlite3.connect(OPS_DEST).execute("SELECT COUNT(*), MAX(id) FROM buy_orders").fetchone()
        print(f"saved {OPS_DEST}: {n[0]} buy orders (last id {n[1]})")
    except Exception as e:   # noqa: BLE001  (the feed doesn't read it: only research on the orders)
        print(f"ops.db not copied ({type(e).__name__}: {e}); {OPS_DEST} stays as it was")
    try:   # (the store-sales analysis, research/optimize/bt_store_sales.py: swaps' posted stocks end store sessions)
        _copy("/srv/market/data/money.db", MONEY_DEST)
    except Exception as e:   # noqa: BLE001  (research only)
        print(f"money.db not copied ({type(e).__name__}: {e}); {MONEY_DEST} stays as it was")
    db = sqlite3.connect(DEST)
    latest = db.execute("SELECT MAX(scanned_at) FROM scans").fetchone()[0]
    by_machine = db.execute("SELECT machine, COUNT(*) FROM scans GROUP BY machine").fetchall()
    print(f"saved {DEST}: {db.execute('SELECT COUNT(*) FROM scans').fetchone()[0]} shop visits "
          f"({', '.join(f'{m}: {n}' for m, n in by_machine)}), "
          f"{db.execute('SELECT COUNT(*) FROM sales').fetchone()[0]} sales; latest visit {latest}")


def _machine():
    try:
        return json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8"))["machine"]
    except (OSError, ValueError, KeyError):
        return socket.gethostname()


def _rsync(remote, dest):
    """The same consistent copy, sent as a delta (owner, 2026-11-19: the refresh as fast as possible; 108-210 s ->
    ~30 s): the server backs remote up to a fixed file of this PC's own (two PCs fetching at once never share one),
    rsync sends only the pages that differ from dest (the last fetch). Written to a temporary file and renamed, so a
    failure leaves dest as it was. Raises when rsync isn't installed or fails (the caller falls back to _copy)."""
    if not shutil.which("rsync"):
        raise RuntimeError("rsync not installed")
    snap = f"/tmp/mm_snap_{''.join(c for c in _machine() if c.isalnum() or c in '-_')}.db"
    subprocess.run(["ssh", *SSH, f"ubuntu@{HOST}",
                    f"sudo rm -f {snap} {snap}-wal {snap}-shm && sudo python3 -c \"import sqlite3; s = sqlite3.connect("
                    f"'file:{remote}?mode=ro', uri=True); d = sqlite3.connect('{snap}'); s.backup(d); d.close()\" "
                    f"&& sudo chmod 600 {snap}"], check=True)
    for side in (dest + "-wal", dest + "-shm"):   # the old copy's: applied to the new one they corrupt it
        if os.path.exists(side):
            os.remove(side)
    subprocess.run(["rsync", "-z", "--no-whole-file", "--rsync-path=sudo rsync", "-e", " ".join(["ssh", *SSH]),
                    f"ubuntu@{HOST}:{snap}", dest], check=True)
    for side in (dest + "-wal", dest + "-shm"):   # (opened between the two, by a reader)
        if os.path.exists(side):
            os.remove(side)


def _copy(remote, dest):
    """A consistent copy of the server's SQLite file remote at dest, in ONE backup step (owner, 2026-10-15, the feed as
    fast as possible): the sqlite3 shell's .backup copies a few pages at a time and starts again whenever the live
    database is written, 80-350 s for central.db; one step reads it in one transaction (WAL: the server's writers
    aren't blocked), ~11 s. Sent gzipped (-1: 706 -> 222 MB) as it's made, unpacked here as it comes: ~25 s, was a
    76 s scp. A cut-off stream raises: dest stays as it was."""
    tmp = dest + ".download"
    name = os.path.basename(remote)
    # (a file of its own on the server: two PCs fetching at once don't write the same copy)
    remote_cmd = (f"f=$(sudo mktemp /tmp/{name}.XXXXXX) && sudo python3 -c \"import sqlite3; s = sqlite3.connect("
                  f"'file:{remote}?mode=ro', uri=True); d = sqlite3.connect('$f'); s.backup(d); d.close()\" "
                  f"&& sudo gzip -1 -c $f; rc=$?; sudo rm -f $f; exit $rc")
    ssh = subprocess.Popen(["ssh", *SSH, f"ubuntu@{HOST}", remote_cmd], stdout=subprocess.PIPE)
    try:
        with gzip.GzipFile(fileobj=ssh.stdout) as src, open(tmp, "wb") as out:
            shutil.copyfileobj(src, out, 1 << 20)
    finally:
        ssh.stdout.close()
        if ssh.wait() != 0:
            raise RuntimeError(f"the server's copy of {name} failed (ssh exit {ssh.returncode})")
    for side in (dest + "-wal", dest + "-shm"):   # the old copy's: applied to the new one they corrupt it
        if os.path.exists(side):
            os.remove(side)
    os.replace(tmp, dest)


if __name__ == "__main__":
    sys.exit(main())
