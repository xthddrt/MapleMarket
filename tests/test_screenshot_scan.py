"""sync_client.new_screenshots: a full scan (every FULL_SCAN_S) finds every unsent screenshot of the last IMAGE_DAYS days;
the rounds between look only at today's and yesterday's folders (2026-11-17: every round walked ~245,000 files).
Offline: a made-up captures folder.

    python tests/test_screenshot_scan.py      ends with FAILURES: n
"""
import os
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sync_client as sc  # noqa: E402

root = tempfile.mkdtemp()
sc.ROOT = root
old = time.time() - 60
for days in (0, 1, 3):
    day = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    os.makedirs(os.path.join(root, "captures", day))
    path = os.path.join(root, "captures", day, f"shot{days}_rows.png")
    open(path, "wb").write(b"x")
    os.utime(path, (old, old))
st = sqlite3.connect(":memory:")
st.execute("CREATE TABLE sent_files (path TEXT PRIMARY KEY, size INTEGER, mtime REAL)")

checks = []
names = lambda found: sorted(os.path.basename(p) for p, _, _ in found)
sc._LAST_FULL[0] = 0.0
checks.append(("first round: a full scan, all three days", names(sc.new_screenshots(st)),
               ["shot0_rows.png", "shot1_rows.png", "shot3_rows.png"]))
checks.append(("next round: today and yesterday only", names(sc.new_screenshots(st)), ["shot0_rows.png", "shot1_rows.png"]))
sc._LAST_FULL[0] -= sc.FULL_SCAN_S
checks.append(("an hour on: a full scan again", names(sc.new_screenshots(st)),
               ["shot0_rows.png", "shot1_rows.png", "shot3_rows.png"]))

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
