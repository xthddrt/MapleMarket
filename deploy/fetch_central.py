"""Download a copy of the central database (everything every scraping PC has uploaded) to
central/central.db, taken as a consistent snapshot on the server first. Needs the server's SSH key
(~/.ssh/maple-lightsail.pem).

    python deploy/fetch_central.py
    python deploy/fetch_central.py --images   # also the uploaded screenshots, to central/images/<machine>/
                                              # (not this PC's own: its captures/ has them; for verify_central.py)

Open central/central.db with any SQLite tool, or run the review page on it locally:
    PowerShell: $env:MARKET_ROOT="central"; python central_server.py --port 8765
"""
import json
import os
import sqlite3
import subprocess
import sys

HOST = "99.79.85.228"
KEY = os.path.expanduser(os.path.join("~", ".ssh", "maple-lightsail.pem"))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.join(ROOT, "central", "central.db")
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
    subprocess.run(["ssh", *SSH, f"ubuntu@{HOST}",
                    "sudo sqlite3 /srv/market/data/central.db '.backup /tmp/central_copy.db' && sudo chmod 644 /tmp/central_copy.db"],
                   check=True)
    tmp = DEST + ".download"
    subprocess.run(["scp", "-q", *SSH, f"ubuntu@{HOST}:/tmp/central_copy.db", tmp], check=True)
    subprocess.run(["ssh", *SSH, f"ubuntu@{HOST}", "sudo rm -f /tmp/central_copy.db"], check=True)
    for side in (DEST + "-wal", DEST + "-shm"):   # the old copy's: applied to the new one they corrupt it
        if os.path.exists(side):
            os.remove(side)
    os.replace(tmp, DEST)
    db = sqlite3.connect(DEST)
    latest = db.execute("SELECT MAX(scanned_at) FROM scans").fetchone()[0]
    by_machine = db.execute("SELECT machine, COUNT(*) FROM scans GROUP BY machine").fetchall()
    print(f"saved {DEST}: {db.execute('SELECT COUNT(*) FROM scans').fetchone()[0]} shop visits "
          f"({', '.join(f'{m}: {n}' for m, n in by_machine)}), "
          f"{db.execute('SELECT COUNT(*) FROM sales').fetchone()[0]} sales; latest visit {latest}")


if __name__ == "__main__":
    sys.exit(main())
