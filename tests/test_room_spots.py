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
cs.put_room_spots({"machine": "linux2", "rooms": [{"channel": 5, "room": 7, "free": 1, "shops": 16, "door": 70}]})
got = cs.room_spots()["rooms"]
checks.append(("the server keeps each room's latest count and door spot, whoever sent it",
               [(r["channel"], r["room"], r["free"], r["shops"], r["machine"], r["door"]) for r in got],
               [(5, 7, 1, 16, "linux2", 70), (5, 8, 0, 21, "linux3", None)]))
checks.append(("... with its age in minutes", all(0 <= r["age_min"] < 1 for r in got), True))
try:
    cs.put_room_spots({"machine": "linux3", "rooms": []})
    checks.append(("no rooms: refused", False, True))
except ValueError:
    checks.append(("no rooms: refused", True, True))

# a PC's count: every spot of an empty room the model knows; none for a room it doesn't
empty = store.count_free(7, [])
checks.append(("an empty room 7 has free spots; room 13 isn't known to the spot model", (empty > 4, store.count_free(13, [])),
               (True, None)))

# the store search's rooms from the server's table: 2-4 free, counted in the last 4 hours, a room a store can be opened
# in, not one just looked into for nothing; the newest count first
row = lambda ch, room, free, age: {"channel": ch, "room": room, "free": free, "shops": 15, "age_min": age}
saved, saved_no = store.server_rooms, dict(store.NO_SPOT)
store.server_rooms = lambda: [row(1, 5, 3, 50), row(2, 5, 2, 5), row(3, 5, 1, 1), row(4, 5, 5, 1), row(5, 5, 3, 300),
                              row(6, 15, 3, 1), row(7, 5, 4, 20), row(8, 5, 3, 2),
                              dict(row(9, 5, 3, 1), shops=6), row(10, 9, 3, 1)]   # (room 9: a door spot only, 2026-12-18)   # (6 shops, 3 free: 67% full, under ROOMY_FULL)
store.NO_SPOT[(8, 5)] = time.time()
try:
    checks.append(("rooms with 2-4 free spots, the newest count first (not 1 free, 5 free, 5 h old, room 15, or the one "
                   "just found full, nor a room under 70% full): none since 2026-12-18, every room by its door spot only",
                   store.roomy_places(), []))
    local = []
    store.crawl_dbs = lambda: local.append(1) or []
    store.server_rooms = lambda: [row(3, 5, 1, 1)]
    checks.append(("a table with no such room yet: no door spot, none (this PC's crawls count no door spot)",
                   store.roomy_places(), []))
    store.server_rooms = lambda: None
    checks.append(("no table from the server: this PC's own crawls decide too", store.roomy_places(), []))
    # rooms 1-12 with a free door spot (7-12 since the owner's 2026-12-18 "set up shops in rooms 7 to 12 as well"), counted in the last hour: first, the busiest channel first (channel 2, then 1,
    # not channel 30's: 3 shops, not almost full), then the 2-4 free spot rooms; not room 8, not 2 h old, not a room whose
    # door spot is taken
    door = lambda ch, room, free, age, d: dict(row(ch, room, free, age), door=d)
    store.server_rooms = lambda: [row(4, 7, 3, 5), row(4, 3, 3, 5), dict(door(30, 6, 3, 10, 70), shops=3), door(1, 4, 1, 50, 190),
                                  door(2, 5, 1, 59, 70), door(3, 8, 3, 1, 70), door(5, 6, 3, 130, 70), door(6, 6, 3, 2, None),
                                  door(7, 12, 1, 5, 70), door(8, 9, 3, 2, None), door(9, 13, 1, 5, 70)]
    checks.append(("a free door spot in rooms 1-12 only, the best channel first, only almost full rooms (owner, 2026-12-18: "
                   "\"all shop list selection should only choose portal spots. in all rooms\"; room 13 not one a store opens in)",
                   store.roomy_places(), [(2, 5), (1, 4), (3, 8), (7, 12)]))
    # (owner, 2026-11-27: "a higher priority for closer to portal spots"): the door rooms are remembered, so there only a
    # door spot is taken, and a last spot that wasn't by the door isn't gone back to while there are door rooms to try
    checks.append(("config \"store_rooms\" 7-12 (a test): their door rooms only", store.roomy_places(rooms=set(range(7, 13))),
                   [(3, 8), (7, 12)]))
    store.roomy_places()
    checks.append(("the door rooms remembered (a door spot only there)", set(store.DOOR_PICKS), {(2, 5), (1, 4), (3, 8), (7, 12)}))
    import json as _json, tempfile as _tf
    saved_last = store.LAST_SPOT
    store.LAST_SPOT = _tf.mktemp(suffix=".json")
    _json.dump({"channel": 38, "room": 6, "sign_y": 490, "dot": [40, 50], "at": time.time(), "door": False},
               open(store.LAST_SPOT, "w"))
    said = []
    checks.append(("a last spot away from the door: skipped while door rooms are known",
                   (store.try_last_spot(None, 38, log=said.append), any("wasn't by the door" in m for m in said)),
                   (("skip", 38, None), True)))
    store.server_rooms = lambda: [row(4, 5, 3, 5)]
    checks.append(("... and no door rooms: none remembered", (store.roomy_places(), set(store.DOOR_PICKS)), ([], set())))
    store.LAST_SPOT = saved_last
finally:
    store.server_rooms = saved
    store.NO_SPOT.clear()
    store.NO_SPOT.update(saved_no)

bad = [(n, g, w) for n, g, w in checks if g != w]
for n, g, w in checks:
    print(("ok   " if g == w else "FAIL ") + n + ("" if g == w else f": got {g!r}, want {w!r}"))
print(f"FAILURES: {len(bad)}")
sys.exit(1 if bad else 0)
