"""Shops whose players came while we walked out of a room (owner, 2026-11-26: "can you just update it as they come"):
the room's last complete crawl no longer complete, and the mover goes back in for them at once, at most twice a room.
Offline, no game input. Run: python tests/test_left_behind.py      ends with FAILURES: n"""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import channel  # noqa: E402
import client_refresh  # noqa: E402
import orders  # noqa: E402
import packet_shop as ps  # noqa: E402
import room_crawler as rc  # noqa: E402
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []


class FakeFeed:
    def __init__(self, left, now_map):
        self.left, self.map, self.room_at = left, now_map, 1

    def fresh(self):
        return True

    def poll(self):
        pass


saved_feed = ps.FEED
try:
    ps.FEED = FakeFeed((ps.FM_MAP + 5, {11: {}, 12: {}}), ps.FM_MAP)
    checks.append(("the room just left: its shops up to our leaving", ps.left_room_shops(5), {11: {}, 12: {}}))
    checks.append(("another room asked about: not known", ps.left_room_shops(6), None))
    ps.FEED = FakeFeed((ps.FM_MAP + 5, {11: {}}), ps.FM_MAP + 5)
    checks.append(("still in that room: not known", ps.left_room_shops(5), None))
finally:
    ps.FEED = saved_feed

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE crawls (id INTEGER PRIMARY KEY, finished_all INTEGER)")
db.execute("INSERT INTO crawls VALUES (1, 1)")
saved_left = ps.left_room_shops
try:
    ps.left_room_shops = lambda room: {11: {}, 12: {}, 13: {}}
    rc.LAST_CRAWL[0] = (db, 1, {11, 12})
    got = rc.shops_left_behind(5)
    checks.append(("one shop came after the list: counted, the crawl no longer complete",
                   (got, db.execute("SELECT finished_all FROM crawls").fetchone()[0], rc.LAST_CRAWL[0]), (1, 0, None)))
    db.execute("UPDATE crawls SET finished_all = 1")
    rc.LAST_CRAWL[0] = (db, 1, {11, 12, 13})
    checks.append(("every shop was in the list: none, still complete",
                   (rc.shops_left_behind(5), db.execute("SELECT finished_all FROM crawls").fetchone()[0]), (0, 1)))
    rc.LAST_CRAWL[0] = None
    checks.append(("no complete crawl to compare with: none", rc.shops_left_behind(5), 0))
    ps.left_room_shops = lambda room: None
    rc.LAST_CRAWL[0] = (db, 1, set())
    checks.append(("the recording doesn't know: none", rc.shops_left_behind(5), 0))
finally:
    ps.left_room_shops = saved_left
    rc.LAST_CRAWL[0] = None


def sweep(late):
    """Rooms 1 and 2 swept with a stub crawl; late(room) is what shops_left_behind says after each leaving."""
    crawled = []
    saved = (rm.back_to_entrance, rm.enter_room, rm.leave_room, sr.release_keys, orders.is_money, client_refresh.due,
             rc.login.check_connected, rc.shops_left_behind, rm.PINNED, channel.STATE.get("pauses"))
    rm.back_to_entrance = lambda hwnd, log=print: True
    rm.enter_room = lambda hwnd, room, log=print, **kw: True
    rm.leave_room = lambda *a, **kw: True
    sr.release_keys = lambda: None
    orders.is_money = lambda: False
    client_refresh.due = lambda: False
    rc.login.check_connected = lambda *a, **k: None
    rc.shops_left_behind = late
    rm.PINNED = True
    channel.STATE["pauses"] = sr.PAUSES
    try:
        skipped = rm.sweep(None, [1, 2], crawl=lambda room, **kw: crawled.append(room), log=lambda *a: None)
    finally:
        (rm.back_to_entrance, rm.enter_room, rm.leave_room, sr.release_keys, orders.is_money, client_refresh.due,
         rc.login.check_connected, rc.shops_left_behind, rm.PINNED, channel.STATE["pauses"]) = saved
    return skipped, crawled


said = iter([3, 0, 0])
checks.append(("3 shops came as we left room 1: back in at once, then room 2", sweep(lambda room: next(said)),
               ([], [1, 1, 2])))
checks.append(("they keep coming: back in at most twice a room", sweep(lambda room: 4 if room == 1 else 0),
               ([], [1, 1, 1, 2])))
checks.append(("none came: each room once, as before", sweep(lambda room: 0), ([], [1, 2])))

bad = [(n, got, want) for n, got, want in checks if got != want]
for n, got, want in checks:
    print(("ok   " if got == want else "FAIL ") + n + ("" if got == want else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {len(bad)}")
sys.exit(1 if bad else 0)
