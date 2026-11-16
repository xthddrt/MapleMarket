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
finally:
    rm.fast_walk_to_x, rm._jump_onto_rock = saved

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
