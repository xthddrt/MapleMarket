"""The buyer of two accounts waits on the Entrance's ground floor after a trip (room_mover.to_ground_floor; owner,
2026-12-02: "after you finish a buy, go to the first floor of the fm main room ... just shift drop until you are at
main floor"): from an upper floor, down to the ground (change_floor's drops); already there, or not in the Entrance by
the game server's data: nothing pressed. And task_runner calls it after a trip only as the buyer, with no order waiting.
No game. Prints each check and ends with "FAILURES: n"."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import room_mover as rm  # noqa: E402

checks = []
calls = []
rm.change_floor = lambda hwnd, to, log=print: calls.append(to) or True
where, dot = ["entrance"], [(70.0, rm.FLOORS[2])]
rm.server_location = lambda: where[0]
rm.find_dot = lambda hwnd, tries=12: dot[0]
quiet = lambda *a, **k: None

checks.append(("on the 2nd floor: down to the ground floor", (rm.to_ground_floor(None, quiet), calls[:]),
               (True, [rm.FLOORS[0]])))
calls.clear()
dot[0] = (60.0, rm.FLOORS[0])
checks.append(("already on the ground floor: nothing pressed", (rm.to_ground_floor(None, quiet), calls[:]), (True, [])))
where[0], dot[0] = 5, (60.0, rm.FLOORS[1])
checks.append(("in a room, not the Entrance: nothing pressed", (rm.to_ground_floor(None, quiet), calls[:]), (False, [])))
where[0], dot[0] = "entrance", None
checks.append(("our dot not found: nothing pressed", (rm.to_ground_floor(None, quiet), calls[:]), (False, [])))

src = open(os.path.join(ROOT, "task_runner.py"), encoding="utf-8").read()
checks.append(("task_runner: after a trip, only as the buyer with no order waiting",
               'traders.role() == "buyer" and not orders.pending():\n                        '
               'room_mover.to_ground_floor(hwnd, print)' in src, True))

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f" | got {got!r} want {want!r}"))
print(f"FAILURES: {fails}")
