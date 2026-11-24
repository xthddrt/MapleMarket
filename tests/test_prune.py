"""sync_client.prune: the local clean-up (2026-11-16: the linux PC's disk filled). Offline, in a temporary folder
standing in for the project (ROOT), with made-up screenshots and a made-up sync_state.db.

    python tests/test_prune.py      ends with FAILURES: n
"""
import gzip
import os
import sqlite3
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
    sc.ROOT, sc.STATE_PATH, sc.DB_PATH = t, os.path.join(t, "sync_state.db"), os.path.join(t, "market.db")
    sc.CS_CAPTURES = os.path.join(t, "cs", "captures")
    st = sc.open_state()
    db = sqlite3.connect(sc.DB_PATH)
    db.execute("CREATE TABLE scans (id INTEGER PRIMARY KEY, scanned_at TEXT, image_path TEXT)")
    db.execute("CREATE TABLE listings (scan_id INTEGER, raw_price TEXT)")

    def scan(rel, packets, age_days):   # a shop read from the screen, or from the server's data (packets)
        sid = db.execute("INSERT INTO scans (scanned_at, image_path) VALUES (?, ?)",
                         (day(age_days) + "T12:00:01-06:00", os.path.join(t, rel))).lastrowid
        db.execute("INSERT INTO listings VALUES (?, ?)", (sid, "1,000 (server data)" if packets else "1,000"))
        db.commit()
        return rel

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
        "rows_old": scan(make(f"captures/{day(2)}/ch1-fm1/120001_rows.png", sent=True, age_days=2), False, 2),
        "pkt_rows_old": scan(make(f"captures/{day(2)}/ch1-fm1/120002_rows.png", sent=True, age_days=2), True, 2),
        "pkt_title_old": make(f"captures/{day(2)}/ch1-fm1/120002_title.png", sent=True, age_days=2),
        "pkt_sellerbox_old": make(f"captures/{day(2)}/ch1-fm1/120002_sellerbox.png", sent=True, age_days=2),
        "pkt_rows_unsent": scan(make(f"captures/{day(2)}/ch1-fm1/120003_rows.png", age_days=2), True, 2),
        "pkt_rows_today": scan(make(f"captures/{day(0)}/ch1-fm3/120004_rows.png", size=300, sent=True), True, 0),
        "room_old_unsent": make(f"captures/{day(3)}/ch2-fm1/120000_room.png", age_days=3),
        "room_yesterday_sent": make(f"captures/{day(1)}/ch1-fm2/120000_room.png", sent=True, age_days=1),
        "room_today_sent": make(f"captures/{day(0)}/ch1-fm3/120000_room.png", size=300, sent=True),
        "room_today_sent2": make(f"captures/{day(0)}/ch1-fm3/130000_room.png", size=300, sent=True),
        "room_15d_unsent": make(f"captures/{day(15)}/ch3-fm1/120000_room.png", age_days=15),
        "rows_29d": scan(make(f"captures/{day(29)}/ch4-fm1/120001_rows.png", sent=True, age_days=29), False, 29),
        "rows_31d": make(f"captures/{day(31)}/ch4-fm1/120001_rows.png", sent=True, age_days=31),
        "failed_room_old": make(f"captures/{day(5)}/failed/120000_room.png", age_days=5),
        "failed_8d": make(f"captures/{day(8)}/failed/120000_open_shop3_fm8.png", age_days=8),
        "changed_since_sent": make(f"captures/{day(4)}/ch5-fm1/120000_room.png", sent=True, age_days=4),
        "packets_91d": make("captures/packets/proxy-91d.jsonl.gz", age_days=91),
        "packets_old": make("captures/packets/proxy-old.jsonl", age_days=4),
        "packets_live": make("captures/packets/proxy-live.jsonl", age_days=0),
        "rec_8d": make("cs/captures/sandbox-5-old.jsonl", age_days=8),
        "rec_done": make("cs/captures/sandbox-5-done.jsonl", size=400, age_days=2),
        "rec_live": make("cs/captures/sandbox-5-live.jsonl", size=500, age_days=0),
        "csauth": make("cs/captures/csauth-knowledge-live.db", age_days=40),
        "log_31d": make("logs/crawl_2026-10-01_000000.log", age_days=31),
        "log_2d": make("logs/crawl_old.log", size=600, age_days=2),
        "log_newest": make("logs/crawl_new.log", age_days=0),
        "lab": make("captures/tooltip_lab/x/1.png", age_days=60),
    }
    open(os.path.join(t, f["changed_since_sent"]), "ab").write(b"more")   # (re-written after its upload: not sent as it is)
    os.utime(os.path.join(t, f["changed_since_sent"]), (NOW - 4 * 86400,) * 2)
    st.commit()
    exists = lambda k: os.path.exists(os.path.join(t, f[k]))

    plenty = lambda: 100 * 2 ** 30
    n, freed, stopped = sc.prune(st, now=NOW, free=plenty)
    want_gone = {"room_old_sent", "raw_old_sent", "room_15d_unsent", "rows_31d", "pkt_rows_old", "pkt_title_old",
                 "pkt_sellerbox_old", "failed_8d", "packets_91d", "rec_8d", "log_31d",
                 "packets_old", "rec_done",   # (these two: compressed, below)
                 "room_old_unsent", "changed_since_sent", "pkt_rows_unsent"}   # (nothing is uploaded since 2026-11-24: sent or not, the same)
    checks.append(("plenty of space: old uploaded room shots and packet-read shops' images, 15-day-old unsent ones, a "
                   "31-day-old row image, 8-day-old failed shots, 91-day-old packets, 8-day-old recordings and a "
                   "31-day-old log go; nothing else", {k for k in f if not exists(k)}, want_gone))
    checks.append(("its count", n, 14))
    gz = lambda k: os.path.join(t, f[k] + ".gz")
    checks.append(("finished recordings compressed, same mtime and content; live ones not",
                   [os.path.exists(gz(k)) for k in ("packets_old", "rec_done", "packets_live", "rec_live")] +
                   [os.path.getmtime(gz("packets_old")) == NOW - 4 * 86400, gzip.open(gz("rec_done")).read() == b"x" * 400],
                   [True, True, False, False, True, True]))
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
                   [exists(k) for k in ("room_yesterday_sent", "room_today_sent", "room_today_sent2", "pkt_rows_today")],
                   [False, False, True, True]))

    # short by more: every uploaded screenshot, then failed/ shots, then finished recordings, then logs (not the
    # newest); never packets/, the live recording, nor screen-read shops' images
    budget[0] = sc.MIN_FREE_GB * 2 ** 30 - 1500
    sc.os.remove = counting_rm
    try:
        sc.prune(st, now=NOW, free=lambda: budget[0])
    finally:
        sc.os.remove = real_rm
    checks.append(("short by more: shots, failed, the finished recording, then the old log",
                   [exists(k) for k in ("room_today_sent2", "pkt_rows_today", "failed_room_old", "log_2d")] +
                   [os.path.exists(gz("rec_done"))], [False, False, False, False, False]))
    checks.append(("never early: packets, the live recording, the newest log, screen-read images",
                   [exists(k) for k in ("packets_live", "rec_live", "log_newest", "rows_old", "rows_29d")] +
                   [os.path.exists(gz("packets_old"))], [True] * 6))
    checks.append(("unsent ones go like sent ones (the server keeps no screenshots since 2026-11-24)",
                   [exists(k) for k in ("room_old_unsent", "changed_since_sent")], [False, False]))

    n, freed, stopped = sc.prune(st, now=NOW, free=lambda: 1 * 2 ** 30)
    checks.append(("nearly full even so: the scraper stopped between rooms",
                   (stopped, os.path.exists(os.path.join(t, "stop_now.txt")), shown), (True, True, ["disk_full"])))
    checks.append(("screen-read shops' images, unsent ones, the lab and other files kept throughout",
                   [exists(k) for k in ("rows_old", "rows_29d", "lab", "csauth")], [True] * 4))
    st.close()
    db.close()

# A stopped display's folder pruned by a running one's (2026-11-24): its own sync_client, unless its uploader runs
import fcntl  # noqa: E402
with tempfile.TemporaryDirectory() as t:
    stub = ("import os\nROOT = os.path.dirname(os.path.abspath(__file__))\n"
            "LOCK_PATH = os.path.join(ROOT, 'logs', 'sync.lock')\nSTOP_FREE_GB = 2\n"
            "def open_state():\n    return type('S', (), {'close': lambda s: None})()\n"
            "def prune(st):\n    open(os.path.join(ROOT, 'pruned'), 'w').write(str(STOP_FREE_GB))\n")
    for name in ("MapleMarket", "MapleMarket-2", "MapleMarket-3", "Other"):
        os.makedirs(os.path.join(t, name, "logs"))
        open(os.path.join(t, name, "sync_client.py"), "w").write(stub)
        open(os.path.join(t, name, "sync_state.db"), "w").close()
    held = open(os.path.join(t, "MapleMarket-3", "logs", "sync.lock"), "a+")
    fcntl.flock(held.fileno(), fcntl.LOCK_EX)   # (:7's uploader running)
    sc.ROOT = os.path.join(t, "MapleMarket")
    sc.prune_idle_checkouts(t)
    pruned = lambda n: open(os.path.join(t, n, "pruned")).read() if os.path.exists(os.path.join(t, n, "pruned")) else None
    checks.append(("idle checkouts: the stopped one pruned (no stop file), not its own, not a running one, not others",
                   [pruned(n) for n in ("MapleMarket-2", "MapleMarket", "MapleMarket-3", "Other")], ["0", None, None, None]))
    held.close()

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
