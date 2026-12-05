"""Room memory across PCs (room_mover.recently_crawled, 2026-10-14): a room any PC crawled completely in the last
ROOM_FRESH_MIN minutes isn't crawled again when a channel starts (it used to count this PC's own crawls only: 21 rooms
in 12 h were crawled again 15-30 min after another PC). Offline: an in-memory crawls table, the server's coverage
stubbed."""
import os
import sqlite3
import sys
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_mover as rm  # noqa: E402
import sync_client  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


def iso(minutes_ago):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE crawls (id INTEGER PRIMARY KEY, started_at TEXT, finished_at TEXT, channel INTEGER, room INTEGER, "
           "shops_found INTEGER, shops_logged INTEGER, shops_known INTEGER, shops_failed INTEGER, finished_all INTEGER, channel_confirmed INTEGER)")
db.execute("CREATE TABLE crawl_shops (crawl_id INTEGER, x INTEGER, y INTEGER, outcome TEXT, scan_id INTEGER)")
# this PC: room 1 of channel 5 crawled completely 5 min ago
db.execute("INSERT INTO crawls (finished_at, channel, room, shops_found, shops_logged, shops_failed, finished_all) "
           "VALUES (?, 5, 1, 20, 20, 0, 1)", (iso(5),))
cov = {"rooms": [[5, 7, iso(10), None],    # another PC, 10 min ago: fresh
                 [5, 8, iso(60), None],    # another PC, an hour ago: not within 30 min
                 [6, 9, iso(5), None]],    # another channel
       "active": []}
saved = (sync_client.configured, sync_client.get, sync_client.load_config)
sync_client.configured = lambda: True
sync_client.load_config = lambda: {}
sync_client.get = lambda cfg, path, timeout=15: cov
check("this PC's room 1 and another PC's room 7 (10 min ago); not room 8 (60 min) nor channel 6's",
      sorted(rm.recently_crawled(db, 5, 30, log=lambda *a: None)), [1, 7])
# The window itself: 1 min since 2026-12-04 (owner: "make it every room crawled in the last 1 minute never triggers
# background pick"; 5 min since 2026-11-27, was 30)
check("ROOM_FRESH_MIN is 1 min (unless MM_ROOM_FRESH_MIN sets it)",
      rm.ROOM_FRESH_MIN if "MM_ROOM_FRESH_MIN" not in os.environ else 1.0, 1.0)
cov["rooms"].append([5, 11, iso(3), None])   # another PC, 3 min ago
rm._COVERAGE[1] = None   # (room_mover.coverage keeps the server's answer COVERAGE_REUSE_S: asked again here)
empty = sqlite3.connect(":memory:")
empty.execute("CREATE TABLE crawls (id INTEGER PRIMARY KEY, started_at TEXT, finished_at TEXT, channel INTEGER, room INTEGER, "
              "shops_found INTEGER, shops_logged INTEGER, shops_known INTEGER, shops_failed INTEGER, finished_all INTEGER, "
              "channel_confirmed INTEGER)")
empty.execute("CREATE TABLE crawl_shops (crawl_id INTEGER, x INTEGER, y INTEGER, outcome TEXT, scan_id INTEGER)")
check("in 5 min: another PC's room 11 (3 min ago) skipped; room 7 (10 min ago) crawled again",
      sorted(rm.recently_crawled(empty, 5, 5, log=lambda *a: None)), [11])


def down(cfg, path, timeout=15):
    raise OSError("no network")


sync_client.get = down
rm._COVERAGE[1] = None   # (else the cached answer above stood in for the server: this check failed since that cache came)
msgs = []
check("the server out of reach: this PC's own crawls only, said so", (sorted(rm.recently_crawled(db, 5, 30, log=msgs.append)),
                                                                     len(msgs)), ([1], 1))
sync_client.configured, sync_client.get, sync_client.load_config = saved

# A channel whose every room was crawled completely in the last ROOM_FRESH_MIN is never picked, by the background pick
# during the last room (_pick_next) or any other (channel_order; owner, 2026-12-04: "make it every room crawled in the
# last 1 minute never triggers background pick": entered, every room was skipped, an empty sweep and a pick again,
# channel 39 three times at 18:34 on mini-4.2, 47 s)
rm.ROOM_FRESH_MIN = 1.0
rm._QUIET[0] = 0.0   # (the server "out of reach" above marked it quiet: its coverage wouldn't be asked)
import tempfile  # noqa: E402
picks_path = os.path.join(tempfile.mkdtemp(), "market.db")   # (a file: _pick_next opens its own connection, sr.open_db)
picks = sqlite3.connect(picks_path)
for sql in ("CREATE TABLE crawls (id INTEGER PRIMARY KEY, started_at TEXT, finished_at TEXT, channel INTEGER, room INTEGER, "
            "shops_found INTEGER, shops_logged INTEGER, shops_known INTEGER, shops_failed INTEGER, finished_all INTEGER, "
            "channel_confirmed INTEGER)",
            "CREATE TABLE crawl_shops (crawl_id INTEGER, x INTEGER, y INTEGER, outcome TEXT, scan_id INTEGER)"):
    picks.execute(sql)


def crawled(ch, room, minutes_ago, complete=1):
    picks.execute("INSERT INTO crawls (started_at, finished_at, channel, room, shops_found, shops_logged, shops_failed, "
                  "finished_all) VALUES (?, ?, ?, ?, 20, 20, 0, ?)", (iso(minutes_ago + 1), iso(minutes_ago), ch, room, complete))


for r in (1, 2, 3):
    crawled(5, r, 0.5)                    # ch5: every room by this PC 30 s ago
crawled(6, 1, 0.5)                        # ch6: rooms 1-2 by this PC, room 3 by another PC (the server's coverage)
crawled(6, 2, 0.5)
crawled(7, 1, 0.5)                        # ch7: room 3 3 min ago: due
crawled(7, 2, 0.5)
crawled(7, 3, 3)
for r in (1, 2, 3):
    crawled(8, r, 0.5, complete=0)        # ch8: visits cut short (not complete): due
picks.commit()
cov = {"rooms": [[6, 3, iso(0.5), None], [9, 1, iso(20), None]], "active": []}
saved = (sync_client.configured, sync_client.get, sync_client.load_config)
sync_client.configured, sync_client.load_config = (lambda: True), (lambda: {"machine": "me"})
sync_client.get = lambda cfg, path, timeout=15: cov
rm._COVERAGE[1] = None
lines = []
order = rm.channel_order([5, 6, 7, 8, 9], [1, 2, 3], db=picks, log=lines.append)
check("channels 5 (this PC) and 6 (this PC and another) with every room crawled in the last minute: not in the order; "
      "7 (a room 3 min ago), 8 (visits cut short) and 9 are", sorted(order), [7, 8, 9])
check("...said so", any("channels 5, 6: every room crawled completely in the last 1 min: not picked" in ln for ln in lines),
      True)
claimed = []
saved_claim, rm.claim_channel = rm.claim_channel, lambda order, **kw: (claimed.append(list(order)) or (order[0], None))
saved_open, rm.sr.open_db = rm.sr.open_db, lambda: sqlite3.connect(picks_path)
order, claim, lines = rm._pick_next([5, 6, 7, 8, 9], [1, 2, 3], set())
check("the background pick (during the last room): neither in its order nor asked of the server",
      (sorted(order), sorted(claimed[0]), claim[0] in (7, 8, 9)), ([7, 8, 9], [7, 8, 9], True))
check("...and with every channel's rooms crawled in the last minute: no order, nothing claimed",
      (rm._pick_next([5, 6], [1, 2, 3], set())[:2], len(claimed)), (([], None), 1))
picks.execute("UPDATE crawls SET finished_at = ? WHERE channel = 5", (iso(4),))
picks.commit()
check("a minute on (its rooms 4 min old): channel 5 is picked again",
      5 in rm.channel_order([5, 6], [1, 2, 3], db=picks, log=lambda *a: None), True)
rm.ROOM_FRESH_MIN = 0.0
check("ROOM_FRESH_MIN 0 (monitor-filter's full audit): no channel left out",
      sorted(rm.channel_order([5, 6, 7], [1, 2, 3], db=picks, log=lambda *a: None)), [5, 6, 7])
rm.claim_channel, rm.sr.open_db = saved_claim, saved_open
sync_client.configured, sync_client.get, sync_client.load_config = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
