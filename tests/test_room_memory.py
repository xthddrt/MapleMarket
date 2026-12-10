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
# The window itself: 30 s since 2026-12-10 (owner: "i think we should shorten it from 1min to 30 seconds"); 1 min since
# 2026-12-04 (owner: "make it every room crawled in the last 1 minute never triggers background pick"); 5 min since
# 2026-11-27, was 30
check("ROOM_FRESH_MIN is 30 s (unless MM_ROOM_FRESH_MIN sets it)",
      rm.ROOM_FRESH_MIN if "MM_ROOM_FRESH_MIN" not in os.environ else 0.5, 0.5)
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

# The next channel's claim, made in the background as the last room starts (_pick_next): the channels left this pass,
# and the channel being scraped told to the server
claimed = []
saved_claim, rm.claim_channel = rm.claim_channel, lambda order, **kw: (claimed.append((list(order), kw)) or (order[0], None))
check("the background claim: the channels not refused this pass, the channel scraped told",
      (rm._pick_next([5, 6, 7, 8], {6}, 5), claimed), ((5, None), [([5, 7, 8], {"scraped": 5})]))
check("...no channel left: nothing asked", (rm._pick_next([5, 6], {5, 6}, 5), len(claimed)), (None, 1))
rm.claim_channel = saved_claim

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
