"""sync_client.prune: the local clean-up (2026-11-16: the linux PC's disk filled). Offline, in a temporary folder
standing in for the project (ROOT), with made-up screenshots and a made-up sync_state.db.

    python tests/test_prune.py      ends with FAILURES: n
"""
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import alerts  # noqa: E402
import sync_client as sc  # noqa: E402

shown = []
alerts.record = lambda kind, message: shown.append(kind)   # (no real alert from a test)

NOW = time.mktime((2026, 11, 16, 15, 0, 0, 0, 0, -1))
day = lambda n: (datetime.fromtimestamp(NOW) - timedelta(days=n)).strftime("%Y-%m-%d")
checks = []
with tempfile.TemporaryDirectory() as t:
    sc.ROOT, sc.STATE_PATH = t, os.path.join(t, "sync_state.db")
    st = sc.open_state()

    def make(rel, size=100, sent=False, age_days=0):
        path = os.path.join(t, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "wb").write(b"x" * size)
        os.utime(path, (NOW - age_days * 86400, NOW - age_days * 86400))
        if sent:
            s = os.stat(path)
            st.execute("INSERT INTO sent_files VALUES (?, ?, ?)", (rel, s.st_size, s.st_mtime))
        return rel

    f = {
        "room_old_sent": make(f"captures/{day(2)}/ch1-fm1/120000_room.png", sent=True, age_days=2),
        "raw_old_sent": make(f"captures/{day(2)}/ch1-fm1/120000_room_raw.png", sent=True, age_days=2),
        "rows_old": make(f"captures/{day(2)}/ch1-fm1/120001_rows.png", sent=True, age_days=2),
        "room_old_unsent": make(f"captures/{day(3)}/ch2-fm1/120000_room.png", age_days=3),
        "room_yesterday_sent": make(f"captures/{day(1)}/ch1-fm2/120000_room.png", sent=True, age_days=1),
        "room_today_sent": make(f"captures/{day(0)}/ch1-fm3/120000_room.png", size=300, sent=True),
        "room_today_sent2": make(f"captures/{day(0)}/ch1-fm3/130000_room.png", size=300, sent=True),
        "room_15d_unsent": make(f"captures/{day(15)}/ch3-fm1/120000_room.png", age_days=15),
        "rows_29d": make(f"captures/{day(29)}/ch4-fm1/120001_rows.png", sent=True, age_days=29),
        "rows_31d": make(f"captures/{day(31)}/ch4-fm1/120001_rows.png", sent=True, age_days=31),
        "failed_room_old": make(f"captures/{day(5)}/failed/120000_room.png", age_days=5),
        "changed_since_sent": make(f"captures/{day(4)}/ch5-fm1/120000_room.png", sent=True, age_days=4),
        "packets_old": make("captures/packets/proxy-old.jsonl", age_days=4),
        "packets_new": make("captures/packets/proxy-new.jsonl", age_days=1),
        "lab": make("captures/tooltip_lab/x/1.png", age_days=60),
    }
    open(os.path.join(t, f["changed_since_sent"]), "ab").write(b"more")   # (re-written after its upload: not sent as it is)
    os.utime(os.path.join(t, f["changed_since_sent"]), (NOW - 4 * 86400,) * 2)
    st.commit()
    exists = lambda k: os.path.exists(os.path.join(t, f[k]))

    plenty = lambda: 100 * 2 ** 30
    n, freed, stopped = sc.prune(st, now=NOW, free=plenty)
    want_gone = {"room_old_sent", "raw_old_sent", "room_15d_unsent", "rows_31d", "packets_old"}
    checks.append(("plenty of space: the old uploaded room shots, 15-day-old unsent ones, a 31-day-old row image and "
                   "old packets go; nothing else", {k for k in f if not exists(k)}, want_gone))
    checks.append(("its count and bytes", (n, freed), (5, 500)))
    checks.append(("not stopped", (stopped, os.path.exists(os.path.join(t, "stop_now.txt"))), (False, False)))
    checks.append(("the emptied old room folder removed, today's kept",
                   (os.path.isdir(os.path.join(t, f"captures/{day(15)}")), os.path.isdir(os.path.join(t, f"captures/{day(0)}/ch1-fm3"))),
                   (False, True)))
    checks.append(("sent_files rows older than IMAGE_DAYS forgotten",
                   st.execute("SELECT COUNT(*) FROM sent_files WHERE path LIKE ?", (f"captures/{day(29)}%",)).fetchone()[0], 0))

    # short of MIN_FREE_GB by 400 bytes: uploaded room shots of any day, oldest first, until there's enough
    budget = [sc.MIN_FREE_GB * 2 ** 30 - 400]
    real_rm = os.remove
    def counting_rm(p):
        budget[0] += os.path.getsize(p)
        real_rm(p)
    sc.os.remove = counting_rm
    try:
        n, freed, stopped = sc.prune(st, now=NOW, free=lambda: budget[0])
    finally:
        sc.os.remove = real_rm
    checks.append(("short of space: yesterday's then the first of today's uploaded room shots; the second kept",
                   [exists(k) for k in ("room_yesterday_sent", "room_today_sent", "room_today_sent2")], [False, False, True]))
    checks.append(("unsent ones never (the server would still take them)", [exists(k) for k in ("room_old_unsent", "changed_since_sent")],
                   [True, True]))

    n, freed, stopped = sc.prune(st, now=NOW, free=lambda: 1 * 2 ** 30)
    checks.append(("nearly full even so: the scraper stopped between rooms",
                   (stopped, os.path.exists(os.path.join(t, "stop_now.txt")), shown), (True, True, ["disk_full"])))
    checks.append(("the small images and the lab kept throughout", [exists(k) for k in ("rows_old", "rows_29d", "failed_room_old", "lab", "packets_new")],
                   [True] * 5))
    st.close()

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
