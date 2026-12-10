"""room_mover._fast_floor_step: the running jump onto the rock (rooms 7-12, 17-20) starts from a run-up at
ROCK_RUNUP_X or further left; from anywhere else on the bottom (where a login puts us in room 19, x 56.5; under
the entrance, x 74.5) it walks back there first
(owner, 2026-11-16: "jumped too early and hit the earlier ladder"); walk_to_x at a store spot and on a ladder.
Offline: the moves are faked.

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
    saved_ladder = rm._ladder_to_rock
    rm._ladder_to_rock = lambda hwnd, room, log=print: calls.append(("ladder",)) or (64.5, 72.5)
    checks.append(("right of the rock, under the entrance (74.5): up the ladder, no walk back to the run-up", step(74.5),
                   [("ladder",)]))
    checks.append(("at the ladder's foot (64.5): up it", step(64.5), [("ladder",)]))
    checks.append(("left of the earlier ladder (60.5): the run-up and the jump, as before", step(60.5),
                   [("walk", rm.ROCK_RUNUP_X), ("jump",)]))
    rm._ladder_to_rock = lambda hwnd, room, log=print: calls.append(("ladder",)) or None
    saved_still0 = rm._still_dot
    rm._still_dot = lambda hwnd, timeout=0.8: (66.5, 78.5)
    checks.append(("the ladder missed, still on the bottom: the run-up and the jump", step(74.5),
                   [("ladder",), ("walk", rm.ROCK_RUNUP_X), ("jump",)]))
    rm._still_dot, rm._ladder_to_rock = saved_still0, saved_ladder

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
saved_box = room_crawler.dismiss_popup, rm.sr.key_down, rm.sr.key_up, rm.sr.press_key, rm._wait_dot, rm._still_dot
room_crawler.dismiss_popup = lambda hwnd: False
keys, dot = [], [(64.5, 77.5)]
rm.sr.key_down = lambda k: keys.append(("down", k))
rm.sr.key_up = lambda k: keys.append(("up", k))
try:
    rm.sr.press_key = lambda k: keys.append(("press", k))
    got = rm.walk_to_x(None, 65.4, log=lambda *a: None)
    checks.append(("walk_to_x, a dot that never moves: two side jumps, short taps (none over TAP_MAX_S x the distance), "
                   "30 tries, then where we are",
                   (keys.count(("press", "shift")), len(held), max(held) <= rm.TAP_MAX_S * 0.9 + 1e-9, got),
                   (2, 28, True, (64.5, 77.5))))
    # ... on room 7's ladder at the rock's foot (the :8 stops): after two walks that didn't move, Right held, a jump, and
    # the walk goes on from where we land
    keys.clear(); held.clear()
    rm.find_room_dot = lambda hwnd, tries=4: dot[0]
    rm.sr.press_key = lambda k: keys.append(("press", k)) or (dot.__setitem__(0, (65.5, 78.5)) if k == "shift" else None)
    got = rm.walk_to_x(None, 65.4, log=lambda *a: None)
    checks.append(("walk_to_x on a ladder: Right down, the jump, Right up, then at the spot on the floor",
                   (list(keys), got, len(held)), ([("down", "right"), ("press", "shift"), ("up", "right")], (65.5, 78.5), 2)))
    # _drop from the rock over the ladder's top: Down takes the ladder; held until the dot is ON the bottom floor (78.5),
    # not let go at 76.5 (within FLOOR_TOL), where the :8 stops hung on the ladder
    seen, keys[:] = [None], []
    path = [(64.5, 74.5), (64.5, 76.5), (64.5, 77.5), (64.5, 78.5)]
    rm.sr.press_key = lambda k: keys.append(("press", k))
    rm._wait_dot = lambda hwnd, ok, timeout: seen.__setitem__(0, next((q for q in path if ok(q)), None)) or seen[0]
    rm._still_dot = lambda hwnd: seen[0]
    checks.append(("_drop over the ladder: Down held to the floor itself (78.5), not 76.5", (rm._drop(None, 7, "bottom"), keys[0]),
                   ((64.5, 78.5), ("down", "down"))))
    path[-1] = (64.5, 77.5)
    checks.append(("_drop that never reaches the floor: None (not taken for the bottom)", rm._drop(None, 7, "bottom"), None))
finally:
    rm.find_room_dot, rm.sr.hold_key, time.sleep = saved_io2
    room_crawler.dismiss_popup, rm.sr.key_down, rm.sr.key_up, rm.sr.press_key, rm._wait_dot, rm._still_dot = saved_box

# _ladder_to_rock: Up held, Left held onto the ladder's foot until the dot rises, both let go once on the rock's height
saved_l = rm.sr.key_down, rm.sr.key_up, rm._dot_now, rm._wait_dot, rm._still_dot
keys = []
rm.sr.key_down = lambda k: keys.append(("down", k))
rm.sr.key_up = lambda k: keys.append(("up", k))
rm._dot_now = lambda hwnd: (75.5, 78.5)
waits = iter([(64.5, 77.5), (64.5, 72.5)])
rm._wait_dot = lambda hwnd, ok, timeout: next(waits)
rm._still_dot = lambda hwnd, timeout=0.8: (64.5, 72.5)
try:
    got = rm._ladder_to_rock(None, 7, log=lambda *a: None)
    checks.append(("_ladder_to_rock from under the entrance: Up and Left down, Left up on the ladder, Up up on the rock",
                   (keys, got), ([("down", "up"), ("down", "left"), ("up", "left"), ("up", "up")], (64.5, 72.5))))
    rm._still_dot = lambda hwnd, timeout=0.8: (63.5, 76.5)
    waits = iter([(63.5, 78.5), None])
    keys.clear()
    checks.append(("_ladder_to_rock that doesn't reach the rock: None, every key let go",
                   (rm._ladder_to_rock(None, 7, log=lambda *a: None), sorted(k for d, k in keys if d == "down") ==
                    sorted(k for d, k in keys if d == "up")), (None, True)))
finally:
    rm.sr.key_down, rm.sr.key_up, rm._dot_now, rm._wait_dot, rm._still_dot = saved_l

# leaving a rock room from under the rock (the map's way doesn't climb): onto the rock and its portal before any Up
order = []
saved_lv = rm.server_location, rm.to_door, rm.back_to_room_entrance, rm.up_into_new_map, rm.first_position
rm.server_location = lambda: 7
rm.first_position = lambda log=print, room=None: None   # (no game: no move made for a position; test_room_login_exit)
rm.to_door = lambda hwnd, room, log=print: None
rm.back_to_room_entrance = lambda hwnd, room, log=print, keep=False: order.append("entrance") or True
rm.up_into_new_map = lambda hwnd, log=print, again_s=None, by_server=True: order.append("up") or False
try:
    rm.leave_room(None, log=lambda *a: None)
finally:
    rm.server_location, rm.to_door, rm.back_to_room_entrance, rm.up_into_new_map, rm.first_position = saved_lv
checks.append(("leave_room under room 7's rock: back onto the entrance first, then Up", order[:2], ["entrance", "up"]))


# walk_to_x at a store spot (owner, 2026-11-29: "when you find a spot in a shop to open, you jump from that spot to portal
# then walk back to it ... fix as well"; was tests/test_walk_spot.py): a dot that stops within a minimap pixel of its
# target on a floor's height has arrived (the minimap shows half pixels; :8 read 109.5 for 108.9 and jumped off "a
# ladder"); a dot 1-2 px over its floor that doesn't move is on a ladder and still jumps off (room 7's rock, :8 2026-11-27)
def walk_spot(pos, target, room):
    """The dot stays at pos whatever is pressed; (the walk's answer, whether it jumped)."""
    keys = []
    saved = (rm.find_room_dot, rm.known_location, rm.sr.hold_key, rm.sr.key_down, rm.sr.key_up, rm.sr.press_key,
             rm.time.sleep, room_crawler.dismiss_popup)
    rm.find_room_dot = lambda hwnd, tries=6: pos
    rm.known_location = lambda: room
    rm.sr.hold_key = lambda k, s: keys.append(k)
    rm.sr.key_down = rm.sr.key_up = lambda k: None
    rm.sr.press_key = lambda k: keys.append(k)
    rm.time.sleep = lambda s: None
    room_crawler.dismiss_popup = lambda hwnd: False
    try:
        got = rm.walk_to_x(None, target, log=lambda *a: None)
    finally:
        (rm.find_room_dot, rm.known_location, rm.sr.hold_key, rm.sr.key_down, rm.sr.key_up, rm.sr.press_key,
         rm.time.sleep, room_crawler.dismiss_popup) = saved
    return got, "shift" in keys


checks.append(("0.6 px short, on room 4's ground (74.5): arrived, no jump", walk_spot((109.5, 74.5), 108.9, 4),
               ((109.5, 74.5), False)))
checks.append(("1-2 px over room 7's bottom floor (78.5), 0.9 px short: a ladder, jumped off",
               walk_spot((95.5, 76.5), 94.6, 7)[1], True))
checks.append(("3 px short and not moving, on a floor: still a ladder's jump (not that close)",
               walk_spot((100.0, 74.5), 103.0, 4)[1], True))
checks.append(("the room not known: as before (a jump)", walk_spot((109.5, 74.5), 108.9, None)[1], True))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
