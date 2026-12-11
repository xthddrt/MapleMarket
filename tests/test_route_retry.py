"""new-to-fm's route replay (new-to-fm/replay_route.py): a map whose next map doesn't come is played again from where the
owner entered it, up to RETRIES times (owner, 2026-12-03: "if one room to another fails. retrace to original portal
position and try again"); a portal's Up held at least UP_MIN_S (work-1 :5: the owner's 64 ms tap went unseen). Offline:
the packet feed, the keys and the walk faked; a short route 10 -> 20 -> 40 at real time, ARRIVE_S cut to 0.3 s.

    python tests/test_route_retry.py      ends with FAILURES: n
"""
import os
import sys
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "new-to-fm"))
sys.path.insert(0, ROOT)
import replay_route as rr  # noqa: E402

ROUTE = [[10, [[0.05, 0.1, "right"], [0.2, 0.064, "up"]], [], [100, 200]],
         [20, [[0.05, 0.1, "right"], [0.2, 0.064, "up"]], [], [50, 200]],
         [40, [], [], []]]


def run(ups_missed, start_map=10):
    """The route with the first ups_missed Ups at a portal going unseen. Returns (exit message or "ARRIVED", walks back,
    the Ups' hold times)."""
    feed = types.SimpleNamespace(map=start_map, room_at=0, moved=None, poll=lambda: None, fresh=lambda: True)
    state = {"missed": 0, "down_at": None, "holds": [], "walks": []}

    def key_down(k):
        if k == "up":
            state["down_at"] = time.time()

    def key_up(k):
        if k != "up":
            return
        state["holds"].append(round(time.time() - state["down_at"], 2))
        if state["missed"] < ups_missed:
            state["missed"] += 1
            return
        nxt = {10: 20, 20: 40}.get(feed.map)
        if nxt:
            feed.map, feed.room_at = nxt, time.time_ns()

    sys.modules["game_io"] = types.SimpleNamespace(key_down=key_down, key_up=key_up)
    rr.ps.Feed = lambda path: feed
    rr.read_route = lambda: [list(r) for r in ROUTE]
    rr.walk_to = lambda gio, x, near=10: state["walks"].append((feed.map, x)) or (x, 200)
    sys.argv = ["replay_route.py"]
    try:
        rr.main()
        out = "ARRIVED"
    except SystemExit as e:
        out = str(e)
    return out, state["walks"], state["holds"]


saved = (rr.ARRIVE_S, rr.ps.Feed, rr.read_route, rr.walk_to, sys.modules.get("game_io"), list(sys.argv))
checks = []
try:
    rr.ARRIVE_S = 0.3
    out, walks, holds = run(0)
    checks.append(("every portal taken: arrived, one walk (to map 10's start)", (out, walks), ("ARRIVED", [(10, 100)])))
    checks.append(("  each Up held at least UP_MIN_S, not the owner's 64 ms", all(h >= rr.UP_MIN_S - 0.01 for h in holds), True))
    out, walks, holds = run(2)
    checks.append(("map 10's Up and its Up-again unseen: back to map 10's start, its keys again, then on",
                   (out, walks), ("ARRIVED", [(10, 100), (10, 100)])))
    out, walks, holds = run(2 * (rr.RETRIES + 1) + 1)
    checks.append(("never taken: stopped after RETRIES tries, from map 10's start each time",
                   (out.startswith("STOPPED: map 20 didn't come"), len(walks)), (True, rr.RETRIES + 1)))
    out, walks, holds = run(0, start_map=20)
    checks.append(("started on map 20 (a route stopped there): from map 20's start", (out, walks), ("ARRIVED", [(20, 50)])))
    # Standing on the owner's way mid-map (a route started on map 20 where the last one stopped, 1.3 s into the owner's
    # walk): the owner's keys from that moment, no walk back to the entry; the key held then pressed at once for the rest
    # of its hold, the jump already over left out (owner, 2026-12-10, HOME-2 :12 on map 30: "i already have a good script
    # for you can you not see where it can be applied again")
    MID = [[10, [[0.05, 0.1, "right"], [0.2, 0.064, "up"]], [], [100, 200]],
           [20, [[0.05, 1.5, "right"], [0.6, 0.05, "shift"], [1.8, 0.064, "up"]], [[0, 0, 200], [1, 77, 200], [2, 154, 200]], [0, 200]],
           [40, [], [], []]]
    feed = types.SimpleNamespace(map=20, room_at=0, moved=(time.time_ns(), 100, 200, 5), poll=lambda: None, fresh=lambda: True)
    pressed, walks = [], []

    def key_down(k):
        pressed.append((k, round(time.time() - t0, 1)))

    def key_up(k):
        if k == "up" and feed.map == 20:
            feed.map, feed.room_at = 40, time.time_ns()

    sys.modules["game_io"] = types.SimpleNamespace(key_down=key_down, key_up=key_up)
    rr.ps.Feed = lambda path: feed
    rr.read_route = lambda: [list(r) for r in MID]
    rr.walk_to = lambda gio, x, near=10: walks.append((feed.map, x)) or (x, 200)
    sys.argv = ["replay_route.py"]
    t0 = time.time()
    try:
        rr.main()
        out = "ARRIVED"
    except SystemExit as e:
        out = str(e)
    checks.append(("mid-map on the owner's way: the owner's keys from there (right at once, the jump left out, Up 0.5 s "
                   "later), no walk to the entry", (out, walks, pressed), ("ARRIVED", [], [("right", 0.0), ("up", 0.5)])))
    checks.append(("  nearest_way: the owner's nearest ground step at our height, none at another",
                   (rr.nearest_way(MID[1][2], 250, 200), rr.nearest_way(MID[1][2], 250, 120)), (154, None)))
    checks.append(("  resume_time: off the owner's way (another height, or before its first step) is None",
                   (rr.resume_time(MID[1][2], 100, 120), rr.resume_time(MID[1][2], -50, 200)), (None, None)))
finally:
    rr.ARRIVE_S, rr.ps.Feed, rr.read_route, rr.walk_to, gm, sys.argv[:] = saved
    if gm is None:
        sys.modules.pop("game_io", None)
    else:
        sys.modules["game_io"] = gm

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
