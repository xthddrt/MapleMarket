"""room_mover._fast_floor_step: the running jump onto the rock (rooms 7-12, 17-20) starts from a run-up at
ROCK_RUNUP_X or further left; from anywhere else on the bottom (where a login puts us in room 19, x 56.5; under
the entrance, x 74.5) it walks back there first
(owner, 2026-11-16: "jumped too early and hit the earlier ladder"). Offline: the moves are faked.

    python tests/test_rock_runup.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_mover as rm  # noqa: E402

calls = []
saved = (rm.fast_walk_to_x, rm._jump_onto_rock)
rm.fast_walk_to_x = lambda hwnd, x, log=print, timeout=8.0, tol=1.0: calls.append(("walk", x)) or (x, 78.5)
rm._jump_onto_rock = lambda hwnd, room, log=print: calls.append(("jump",)) or (64.5, 72.5)
checks = []
try:
    def step(x):
        calls.clear()
        rm._fast_floor_step(None, 19, "bottom", (x, 78.5), "rock", log=lambda *a: None)
        return calls[:]

    checks.append(("from the login spot (56.5): back to the run-up, then the jump", step(56.5),
                   [("walk", rm.ROCK_RUNUP_X), ("jump",)]))
    checks.append(("from 57.5: the same", step(57.5), [("walk", rm.ROCK_RUNUP_X), ("jump",)]))
    checks.append(("from the run-up spot: the jump at once", step(rm.ROCK_RUNUP_X), [("jump",)]))
    checks.append(("from further left: the jump at once", step(45.5), [("jump",)]))
    checks.append(("right of the rock, under the entrance (74.5): back to the run-up, then the jump", step(74.5),
                   [("walk", rm.ROCK_RUNUP_X), ("jump",)]))

    # a missed jump (2026-11-16 14:37): landed on the bottom -> back to the run-up and once more; not on the bottom ->
    # no more tries (the old way then)
    saved_still = rm._still_dot
    try:
        tries = iter([None, (64.5, 72.5)])
        rm._jump_onto_rock = lambda hwnd, room, log=print: calls.append(("jump",)) or next(tries)
        rm._still_dot = lambda hwnd, timeout=0.8: (60.5, 78.5)
        checks.append(("a miss that lands on the bottom: back to the run-up, the jump again", step(56.5),
                       [("walk", rm.ROCK_RUNUP_X), ("jump",), ("walk", rm.ROCK_RUNUP_X), ("jump",)]))
        rm._jump_onto_rock = lambda hwnd, room, log=print: calls.append(("jump",)) or None
        rm._still_dot = lambda hwnd, timeout=0.8: (61.5, 70.5)
        checks.append(("a miss that isn't on the bottom: no second try", step(rm.ROCK_RUNUP_X), [("jump",)]))
        rm._still_dot = lambda hwnd, timeout=0.8: (50.5, 78.5)
        checks.append(("two misses: two tries, then the old way", step(rm.ROCK_RUNUP_X), [("jump",), ("jump",)]))
    finally:
        rm._still_dot = saved_still
finally:
    rm.fast_walk_to_x, rm._jump_onto_rock = saved

# _jump_onto_rock itself, with the keys and the minimap faked: Up only once past the earlier ladder
saved_io = (rm.sr.key_down, rm.sr.key_up, rm.sr.press_key, rm.sr.hold_key, rm._wait_dot, rm._still_dot)
keys = []
try:
    rm.sr.key_down = lambda k: keys.append(("down", k))
    rm.sr.key_up = lambda k: keys.append(("up", k))
    rm.sr.press_key = lambda k: keys.append(("press", k))
    rm.sr.hold_key = lambda k, s: keys.append(("hold", k))

    def jump(path, still):
        """path: the dots _wait_dot returns in turn; still: where it settles."""
        keys.clear()
        it = iter(path)
        rm._wait_dot = lambda hwnd, done, timeout: next(it, None)
        rm._still_dot = lambda hwnd, timeout=0.8: still
        return rm._jump_onto_rock(None, 19, log=lambda *a: None), keys[:]

    got, k = jump([(58.5, 78.5), (63.0, 75.0), (64.5, 72.5)], (66.5, 72.5))
    checks.append(("past the earlier ladder: Up, on the rock", (got, ("down", "up") in k), ((66.5, 72.5), True)))
    got, k = jump([(58.5, 78.5), (61.0, 75.0)], (61.0, 78.5))
    checks.append(("never past the earlier ladder: no Up, None", (got, ("down", "up") in k), (None, False)))
    got, k = jump([(58.5, 78.5), (62.5, 75.0), (61.5, 72.5)], (61.5, 72.5))
    checks.append(("on the earlier ladder at the rock's height: not the rock, down it", (got, ("hold", "down") in k),
                   (None, True)))
    got, k = jump([(58.5, 78.5), (63.0, 75.0), (64.5, 72.5)], (66.5, 72.5))
    checks.append(("every key held is let go", [x for x in k if x[0] == "down"] and
                   all(("up", key) in k for d, key in k if d == "down"), True))
finally:
    (rm.sr.key_down, rm.sr.key_up, rm.sr.press_key, rm.sr.hold_key, rm._wait_dot, rm._still_dot) = saved_io

# walk_to_x with a dot that never moves (2026-11-27 06:47 on :8, room 7's rock, 0.9 minimap px from the store spot): the
# taps grew 1.4x each, unbounded, to one arrow held for hours. Now capped at TAP_MAX_S: 30 short taps, then given up.
import time  # noqa: E402
held = []
saved_io2 = (rm.find_room_dot, rm.sr.hold_key, time.sleep)
rm.find_room_dot = lambda hwnd, tries=4: (64.5, 77.5)
rm.sr.hold_key = lambda key, s: held.append(s)
time.sleep = lambda s: None
import room_crawler  # noqa: E402
import packet_shop  # noqa: E402
saved_box = room_crawler.dismiss_popup, packet_shop.position, rm.sr.key_down, rm.sr.key_up, rm.sr.press_key
room_crawler.dismiss_popup = lambda hwnd: False
packet_shop.position = lambda *a, **k: (1037, 1394, 113)   # (on a floor's foothold: not a ladder)
try:
    got = rm.walk_to_x(None, 65.4, log=lambda *a: None)
    checks.append(("walk_to_x, a dot that never moves: 30 taps, none held over TAP_MAX_S x the distance, then where we are",
                   (len(held), max(held) <= rm.TAP_MAX_S * 0.9 + 1e-9, got), (30, True, (64.5, 77.5))))
    # ... and on a ladder by the game server's data (the same :8 stop: room 7's ladder at the rock's foot): Right held, a
    # jump (shift), and the walk goes on from where we land
    keys, dot = [], [(64.5, 77.5)]
    rm.find_room_dot = lambda hwnd, tries=4: dot[0]
    packet_shop.position = lambda *a, **k: (1032, 1390, packet_shop.NO_FOOTHOLD) if dot[0][1] == 77.5 else (1048, 1406, 113)
    rm.sr.key_down = lambda k: keys.append(("down", k))
    rm.sr.key_up = lambda k: keys.append(("up", k))
    rm.sr.press_key = lambda k: keys.append(("press", k)) or (dot.__setitem__(0, (65.5, 78.5)) if k == "shift" else None)
    held.clear()
    got = rm.walk_to_x(None, 65.4, log=lambda *a: None)
    checks.append(("walk_to_x on a ladder: Right down, the jump, Right up, then at the spot on the floor",
                   (keys, got, len(held)), ([("down", "right"), ("press", "shift"), ("up", "right")], (65.5, 78.5), 1)))
finally:
    rm.find_room_dot, rm.sr.hold_key, time.sleep = saved_io2
    room_crawler.dismiss_popup, packet_shop.position, rm.sr.key_down, rm.sr.key_up, rm.sr.press_key = saved_box

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
