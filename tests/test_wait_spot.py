"""room_mover.to_wait_spot (owner, 2026-12-05: "you just drop to or go to second floor and you stay there the moment you
get there"): on floor WAIT_FLOOR it stays where it is, no walk to the portal; from another floor one change_floor, then
it stays where it landed. Offline: the dot, the location and the moves faked.

    python tests/test_wait_spot.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_mover as rm  # noqa: E402

F = rm.FLOORS[rm.WAIT_FLOOR]
calls, dot = [], [None]
rm.server_location = lambda: "entrance"
rm.find_dot = lambda hwnd: dot[0]
rm.walk_to_dot = lambda *a, **k: calls.append("walk") or True


def change(hwnd, y, log=print, **k):
    calls.append("floor")
    dot[0] = (40.0, y)   # (landed wherever the drop or the portal puts it)
    return True


rm.change_floor = change
checks = []
for name, start, want in (("on floor 2 away from the portal: stays, no walk", (90.0, F), (True, [])),
                          ("on the ground: up to floor 2, then stays where it lands", (10.0, rm.FLOORS[0]), (True, ["floor"])),
                          ("on a floor above: down to floor 2, then stays", (70.0, rm.FLOORS[-1]), (True, ["floor"]))):
    calls.clear()
    dot[0] = start
    checks.append((name, (rm.to_wait_spot(None, lambda *a: None), list(calls)), want))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
