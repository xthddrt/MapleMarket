"""room_mover.rush_through_portal at a room's portal (packets=True), owner 2026-11-30: "i only want 3 up presses ... be more
accurate in how you press them": no Up in the first RUSH_UP_AFTER_S of a rush, at most RUSH_TAPS Ups, and a rush that
begins on the portal (straight back into the room just left, a channel change there) stands and taps instead of walking
off it. Floor portals (packets False) as before. A rush stops as past the portal only on two readings in a row past
it, and a miss says why. Offline: a made-up game where Up takes the portal only as it goes down
on the portal's zone, and not in the first IGNORE_S after the arrival (live on :6: ~0.25-0.5 s).

    python tests/test_rush_taps.py      ends with FAILURES: n
"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

SPEED = 10.0      # minimap px a second (WALK_SPEED 160 map px / MINIMAP_SCALE 16)
ZONE = 1.9        # the portal takes us within this of its spot (~60 map px wide)
IGNORE = [0.3]    # Up does nothing this long after the arrival
checks = []


def run(start, target, packets=True, stray=()):
    """stray: the looks (counted from 1) whose dot reads 5 px past the spot (another dot drawn over ours)."""
    g = {"t": 0.0, "x": start, "dir": 0, "in": False, "ups": 0, "walked": False, "up_down": False, "looks": 0}

    def advance(s):
        g["t"] += max(s, 0.0)
        g["x"] += g["dir"] * SPEED * max(s, 0.0)

    def key_down(k):
        if k == "up":
            g["ups"] += 1
            g["up_down"] = True
            if g["t"] >= IGNORE[0] and abs(g["x"] - target) <= ZONE:
                g["in"], g["dir"] = True, 0
        elif k in ("left", "right"):
            g["dir"], g["walked"] = (1 if k == "right" else -1), True

    def key_up(k):
        if k == "up":
            g["up_down"] = False
        elif k in ("left", "right"):
            g["dir"] = 0

    def grab(hwnd):
        advance(0.03)   # (a look takes ~30 ms)
        g["looks"] += 1
        return g["looks"]

    saved = (sr.grab, sr.key_down, sr.key_up, sr.press_key, rm.time)
    sr.grab, sr.key_down, sr.key_up = grab, key_down, key_up
    sr.press_key = lambda k: (key_down(k), advance(0.05), key_up(k))
    rm.time = types.SimpleNamespace(time=lambda: g["t"], sleep=advance)
    logs = []
    try:
        got = rm.rush_through_portal(None, target, lambda f: g["in"], logs.append, floor=3,
                                     dot_of=lambda f: (target + 5, 3) if f in stray else (round(g["x"] * 2) / 2, 3),
                                     packets=packets)
    finally:
        sr.grab, sr.key_down, sr.key_up, sr.press_key, rm.time = saved
    return got, g, logs


for ignore in (0.25, 0.3, 0.45):
    IGNORE[0] = ignore
    for start in (73.5, 74.0):   # (straight back into the room just left: 0.5 px off its spot; the buyer's 1.0)
        got, g, logs = run(start, 73.0)
        checks.append((f"on the portal ({start} for 73.0), Up ignored {ignore} s: in, 3 Ups at most, no walk",
                       (got, g["ups"] <= 3, g["walked"]), (True, True, False)))
IGNORE[0] = 0.3
got, g, logs = run(68.5, 71.5)
checks.append(("3 px off right after a channel change (order 572): in, 3 Ups at most", (got, g["ups"] <= 3), (True, True)))
got, g, logs = run(40.0, 71.5)
checks.append(("from 31 px off: in, 3 Ups at most", (got, g["ups"] <= 3), (True, True)))
IGNORE[0] = 99.0
got, g, logs = run(73.5, 73.0)
checks.append(("on the spot, never taking: a miss that says so, 3 Ups, Up let go",
               (got, g["ups"], g["up_down"], len(logs) == 1 and "3 Ups" in logs[0]), (False, 3, False, True)))
got, g, logs = run(60.0, 71.5)
checks.append(("walking, never taking: passed the spot after 3 Ups, keys let go",
               (got, g["ups"], g["up_down"], g["dir"], "passed the spot" in logs[-1]), (False, 3, False, 0, True)))
IGNORE[0] = 0.0
got, g, logs = run(60.0, 71.5, packets=False)
checks.append(("a floor portal: in, its taps as before", got, True))
# (passed: two readings in a row; one alone can be another dot drawn over ours, a player at the portal: rooms 9 and 19
#  missed 13 of 31 rushes on 2026-11-15 with no portal message sent; was tests/test_rush_pass.py)
got, g, logs = run(60.0, 71.5, packets=False, stray=(20,))
checks.append(("one stray reading past the spot (another dot): the rush goes on and gets in", (got, logs), (True, [])))
got, g, logs = run(60.0, 71.5, packets=False, stray=(20, 21))
checks.append(("two readings past it: stopped, and the miss says why",
               (got, len(logs), "passed the spot" in logs[0] if logs else None), (False, 1, True)))

bad = 0
for name, got_, want in checks:
    ok = got_ == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {got_!r}, want {want!r})")
print("FAILURES:", bad)
