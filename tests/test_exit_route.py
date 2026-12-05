"""The way out of a Free Market room by the game's map and our own moves (room_mover.door_route / to_door; owner,
2026-11-26: "you don't need down buttons if you are on bottom floor just go right to the portal asap ... all you need
to do is get to the portal floor"). Offline: keys, walking and the recording faked.

    python tests/test_exit_route.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_shop as ps  # noqa: E402
import room_mover as rm  # noqa: E402

checks = []
# room 4: the exit (793, 34) on the bottom floor, which spans the room; floors above it at -416, -206, and steps
# -146 / -86 / -26 at the right; rooms 7-12: the exit (50, 1425) on the rock, the bottom (1515) below it
checks.append(("on the exit's floor (the buyer at -137): no drop, walk", rm.door_route(4, -137, 34), (-137, [])))
checks.append(("a room's arrival message, 13 px above the floor: on it", rm.door_route(4, 793, 21), (793, [])))
checks.append(("high up: along the floor toward the exit, then two drops (a step, the bottom)",
               rm.door_route(4, 0, -416), (793, [-146, 34])))
checks.append(("the middle floor: as near the exit as it goes, one drop", rm.door_route(4, 0, -206), (478, [34])))
checks.append(("rooms 7-12 under the rock: no such way (the ladder, the old way)", rm.door_route(7, 0, 1515), None))
checks.append(("rooms 7-12 above the rock: one drop onto it", rm.door_route(7, 0, 1185), (50, [1425])))
checks.append(("off the map's floors: none", rm.door_route(4, 0, -300), None))

# to_door: the buyer at its store spot high up in room 4; each landing in our moves
calls, at = [], {"p": (0, -416, 5)}
saved = ps.position, rm.walk_to_map_x, rm._down_jump, rm._short_step


def position(wait_s=0.0, since=0.0):
    return at["p"]


def walk(hwnd, x, log=print, tol=rm.MAP_X_TOL):
    calls.append(("walk", x))
    at["p"] = (x, at["p"][1], 5)
    return True


def drop():
    nxt = rm._lands_on(4, at["p"][0], at["p"][1])
    calls.append(("drop", nxt))
    at["p"] = (at["p"][0], nxt, 5)


ps.position, rm.walk_to_map_x, rm._down_jump = position, walk, drop
rm._short_step = lambda: calls.append(("step",))   # (no landing message: a step for one; no game here)
try:
    checks.append(("to_door from a high store spot: walk, drop, drop, walk to the exit",
                   (rm.to_door(None, 4, log=lambda *a: None), list(calls)),
                   (True, [("walk", 793), ("drop", -146), ("drop", 34), ("walk", 793)])))
    calls.clear()
    at["p"] = (790, 34, 5)
    checks.append(("on the exit already: nothing pressed", (rm.to_door(None, 4, log=lambda *a: None), list(calls)), (True, [])))
    at["p"] = (790, 34, ps.NO_FOOTHOLD)
    checks.append(("on a ladder: not this way", rm.to_door(None, 4, log=lambda *a: None), None))
    at["p"] = None
    checks.append(("no position in the recording: not this way", rm.to_door(None, 4, log=lambda *a: None), None))
    rm.DOOR_LAND_S, at["p"] = 0.2, (0, -416, 5)
    rm._down_jump = lambda: calls.append(("drop", "nothing"))
    checks.append(("a drop that doesn't land: missed (the old way after)", rm.to_door(None, 4, log=lambda *a: None), False))
finally:
    ps.position, rm.walk_to_map_x, rm._down_jump, rm._short_step = saved

# Up off a portal: no "enter portal" from the client in NO_PORTAL_S, so not the whole 3 s wait for a fade
import time  # noqa: E402
import numpy as np  # noqa: E402
import shop_reader as sr  # noqa: E402
saved = ps.position, ps.portal_since, sr.press_key, sr.grab
ps.position, ps.portal_since = (lambda wait_s=0.0, since=0.0: (0, 34, 5)), (lambda since: None)
sr.press_key, sr.grab = (lambda k: None), (lambda h: np.full((720, 1280, 3), 200, np.uint8))
try:
    t = time.time()
    got = rm.up_into_new_map(None)
    checks.append(("Up off a portal: given up at once by the client's messages", (got, time.time() - t < 1.0), (False, True)))
    ps.position = lambda wait_s=0.0, since=0.0: None
    t = time.time()
    got = rm.up_into_new_map(None, wait=1.2)
    checks.append(("...without our moves recorded: the screen's whole wait, as before", (got, time.time() - t >= 1.1),
                   (False, True)))
finally:
    ps.position, ps.portal_since, sr.press_key, sr.grab = saved

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
