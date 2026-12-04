"""The Entrance's exit (2026-11-24 15:16, ch1: a rush to up0 read our dot stuck at 57.5, pressed Up while we ran on left,
and took the exit to Henesys roads): a ground-floor rush to the left lets go before it could reach the exit, whatever
the dot reads; outside the market, back_into_market walks back in (right and Up on Henesys roads' market portal), from
the Weapon Store out through its door first (2026-12-04: Counterfeits signed in there and stopped for the owner).
Offline, no game input.

    python tests/test_market_exit.py      ends with FAILURES: n
"""
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_shop  # noqa: E402
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

FM = packet_shop.FM_MAP
keys = []
saved = (packet_shop.map_now, sr.key_down, sr.key_up, sr.press_key, sr.grab, rm._went_dark, rm.my_dot, rm.PORTAL_MAP_S,
         packet_shop.position, rm.walk_to_map_x, rm.DOOR_WALK_S)
sr.key_down = lambda k: keys.append(("down", k))
sr.key_up = lambda k: keys.append(("up", k))
sr.press_key = lambda k: keys.append(("press", k))
sr.grab = lambda hwnd=None: np.zeros((720, 1280, 3), np.uint8)
rm._went_dark = lambda frame: False
rm.PORTAL_MAP_S = 0.2
rm.DOOR_WALK_S = (0.4, 0.2)
packet_shop.position = lambda wait_s=0.0, since=0.0: None
checks = []
STORE, HENESYS = 10001041, 10001040


def walk_back(where, ups_needed=2):
    """back_into_market with the server's map `where`, the Entrance once Up was pressed ups_needed times."""
    keys.clear()

    def map_now(since=0.0, wait_s=0.0):
        if since == 0.0:
            return where
        return FM if sum(1 for k in keys if k == ("press", "up")) >= ups_needed else None

    packet_shop.map_now = map_now
    return rm.back_into_market(None, log=lambda *a: None), list(keys)


def from_store(ups_to_door=1, ups_to_fm=2, known=False):
    """back_into_market from the Weapon Store: Henesys roads once Up was pressed ups_to_door times, the Entrance after
    ups_to_fm more; known: our position in the recording (walk_to_map_x stood in for). (ok, keys, the x's walked to)."""
    keys.clear()
    walked, state = [], {"map": STORE, "at": time.time() - 100}

    def press(k):
        keys.append(("press", k))
        n = keys.count(("press", "up"))
        new = FM if n >= ups_to_door + ups_to_fm else HENESYS if n >= ups_to_door else STORE
        if new != state["map"]:
            state.update(map=new, at=time.time())

    def map_now(since=0.0, wait_s=0.0):
        if since == 0.0:
            return state["map"]
        return state["map"] if state["at"] >= since else None

    def walk(hwnd, x, log=print, tol=0):
        walked.append(x)
        return True

    sr.press_key, packet_shop.map_now, rm.walk_to_map_x = press, map_now, walk
    packet_shop.position = (lambda wait_s=0.0, since=0.0: (0, 0, 1)) if known else (lambda wait_s=0.0, since=0.0: None)
    try:
        return rm.back_into_market(None, log=lambda *a: None), list(keys), walked
    finally:
        sr.press_key = lambda k: keys.append(("press", k))
        packet_shop.position = lambda wait_s=0.0, since=0.0: None


try:
    ok, k = walk_back(10001040)
    checks += [("Henesys roads: back in", ok, True),
               ("... right held, Up pressed twice, right let go", (k[0], k.count(("press", "up")), ("up", "right") in k),
                (("down", "right"), 2, True))]
    ok, k = walk_back(10001040, ups_needed=99)
    checks.append(("... the portal never taken: False, the arrow let go", (ok, ("up", "right") in k), (False, True)))
    checks.append(("in a room: nothing pressed", walk_back(FM + 3), (False, [])))
    checks.append(("in the Entrance: nothing pressed", walk_back(FM), (False, [])))
    checks.append(("another map: no way back known, nothing pressed", walk_back(100000000), (False, [])))
    checks.append(("no fresh recording: nothing pressed", walk_back(None), (False, [])))
    ok, k, w = from_store()
    checks += [("the Weapon Store, no position: out the door and back in", ok, True),
               ("... right held first, Up pressed on the way, every arrow let go", (k[0], ("press", "up") in k,
                k.count(("down", "right")) == k.count(("up", "right"))), (("down", "right"), True, True))]
    ok, k, w = from_store(known=True)
    checks.append(("the Weapon Store, position known: walked to its door, then to the market portal", (ok, w),
                   (True, [244, 838])))
    ok, k, w = from_store(ups_to_door=99)
    checks.append(("the Weapon Store, the door never taken: False, right then left tried and let go",
                   (ok, ("up", "right") in k, ("up", "left") in k), (False, True, True)))

    # the 15:16 rush: from 68.5 toward up0's 55.5, the dot then read 57.5 on every look
    reads = iter([(68.5, rm.GROUND_Y)])
    rm.my_dot = lambda frame: next(reads, (57.5, rm.GROUND_Y))
    keys.clear()
    t = time.time()
    got = rm.rush_through_portal(None, 55.5, lambda f: False, log=lambda *a: None, floor=rm.GROUND_Y)
    took = time.time() - t
    cap = (68.5 - rm.EXIT_DOT - rm.EXIT_CLEAR) * rm.MINIMAP_SCALE / (rm.WALK_SPEED * rm.RUSH_SPEED_MARGIN)
    checks += [("the stuck rush: missed", got, False),
               ("... let go by the cap (%.2f s, then 0.6 s), not the 3.3 s timeout" % cap, took < cap + 0.9, True),
               ("... at walking speed it stops short of the exit's clear zone",
                68.5 - cap * rm.WALK_SPEED / rm.MINIMAP_SCALE > rm.EXIT_DOT + rm.EXIT_CLEAR / 2, True),
               ("... left let go", ("up", "left") in keys, True)]
    # an upper floor's rush to the left isn't capped (the exit is on the ground floor)
    reads = iter([(68.5, rm.FLOORS[1])])
    rm.my_dot = lambda frame: next(reads, (57.5, rm.FLOORS[1]))
    t = time.time()
    rm.rush_through_portal(None, 55.5, lambda f: False, log=lambda *a: None, floor=rm.FLOORS[1])
    checks.append(("an upper floor's rush: its own timeout", time.time() - t > cap + 0.9, True))
finally:
    (packet_shop.map_now, sr.key_down, sr.key_up, sr.press_key, sr.grab, rm._went_dark, rm.my_dot,
     rm.PORTAL_MAP_S, packet_shop.position, rm.walk_to_map_x, rm.DOOR_WALK_S) = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
