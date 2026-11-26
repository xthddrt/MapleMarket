"""The rooms' free store spots (owner, 2026-11-25: "we should have some sort of room data in the server where it just
tracks the 40 channels 20 rooms and each has some sort of how many spots is free for a new shop value ... you can then
choose the rooms with 2 to 4 free spots to go check and set up shop"): the server keeps each room's latest count
(central_server.put_room_spots, room_spots), a PC counts a room from its stores' sign points (store.count_free) and
the store search takes its rooms from the table (store.roomy_places). Temp folder, no game, no network.
Run: python tests/test_room_spots.py"""
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_rooms_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs   # noqa: E402
import store   # noqa: E402

checks = []
cs.DB = cs.open_db()
cs.put_room_spots({"machine": "linux3", "rooms": [{"channel": 5, "room": 7, "free": 3, "shops": 14},
                                                  {"channel": 5, "room": 8, "free": 0, "shops": 21}]})
cs.put_room_spots({"machine": "linux2", "rooms": [{"channel": 5, "room": 7, "free": 1, "shops": 16}]})
got = cs.room_spots()["rooms"]
checks.append(("the server keeps each room's latest count, whoever sent it",
               [(r["channel"], r["room"], r["free"], r["shops"], r["machine"]) for r in got],
               [(5, 7, 1, 16, "linux2"), (5, 8, 0, 21, "linux3")]))
checks.append(("... with its age in minutes", all(0 <= r["age_min"] < 1 for r in got), True))
try:
    cs.put_room_spots({"machine": "linux3", "rooms": []})
    checks.append(("no rooms: refused", False, True))
except ValueError:
    checks.append(("no rooms: refused", True, True))

# a PC's count: every spot of an empty room the model knows; none for a room it doesn't
empty = store.count_free(7, [])
checks.append(("an empty room 7 has free spots; room 12 isn't known to the spot model", (empty > 4, store.count_free(12, [])),
               (True, None)))

# the store search's rooms from the server's table: 2-4 free, counted in the last 4 hours, a room a store can be opened
# in, not one just looked into for nothing; the newest count first
row = lambda ch, room, free, age: {"channel": ch, "room": room, "free": free, "shops": 15, "age_min": age}
saved, saved_no = store.server_rooms, dict(store.NO_SPOT)
store.server_rooms = lambda: [row(1, 7, 3, 50), row(2, 7, 2, 5), row(3, 7, 1, 1), row(4, 7, 5, 1), row(5, 7, 3, 300),
                              row(6, 15, 3, 1), row(7, 7, 4, 20), row(8, 7, 3, 2),
                              dict(row(9, 7, 3, 1), shops=6)]   # (6 shops, 3 free: 67% full, under ROOMY_FULL)
store.NO_SPOT[(8, 7)] = time.time()
try:
    checks.append(("rooms with 2-4 free spots, the newest count first (not 1 free, 5 free, 5 h old, room 15, or the one "
                   "just found full, nor a room under 70% full)", store.roomy_places(), [(2, 7), (7, 7), (1, 7)]))
    local = []
    store.crawl_dbs = lambda: local.append(1) or []
    store.server_rooms = lambda: [row(3, 7, 1, 1)]
    checks.append(("a table with no such room yet: this PC's own crawls decide (none here: no rooms)",
                   (store.roomy_places(), len(local) > 0), ([], True)))
    store.server_rooms = lambda: None
    checks.append(("no table from the server: this PC's own crawls decide too", store.roomy_places(), []))
finally:
    store.server_rooms = saved
    store.NO_SPOT.clear()
    store.NO_SPOT.update(saved_no)

bad = [(n, g, w) for n, g, w in checks if g != w]
for n, g, w in checks:
    print(("ok   " if g == w else "FAIL ") + n + ("" if g == w else f": got {g!r}, want {w!r}"))
print(f"FAILURES: {len(bad)}")
sys.exit(1 if bad else 0)
