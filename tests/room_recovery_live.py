"""Live test (run through the scheduled task) of getting back to a room's entrance from elsewhere in the
room (room_mover.back_to_room_entrance), by the owner's method.
1. Wherever the character is now (in a room): back to its entrance, then Up out to the Entrance.
2. Each room in ROOMS: go in (its entrance is recorded), walk WALK_S left, back to the entrance; walk
   WALK_S right, back to the entrance; then Up out. Rooms 7-11: walking left drops off the central rock
   onto the ground, so that's the ladder climb.
Prints a line per check and a summary. No shop data is touched."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import win32con
import room_mover as rm
import shop_reader as sr

ROOMS = list(range(1, 12))
WALK_S = 2.0
results = []


def check(label, ok):
    results.append((label, ok))
    print(f"{'OK  ' if ok else 'FAIL'} {label}", flush=True)


hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)
where = rm.where_am_i(hwnd, fresh=True)
print(f"start: {where!r}", flush=True)
if isinstance(where, int):
    pos = rm.show_room_minimap(hwnd)
    print(f"start dot in room {where}: {pos}", flush=True)
    check(f"room {where}: back to the entrance from where it stood", rm.back_to_room_entrance(hwnd, where))
    check(f"room {where}: out to the Entrance", rm.leave_room(hwnd))
elif where != "entrance":
    raise SystemExit("not in a room or the Entrance")

for room in ROOMS:
    if not rm.to_entrance(hwnd) or not rm.enter_room(hwnd, room):
        check(f"room {room}: go in", False)
        continue
    print(f"room {room}: entrance recorded at {rm.room_dots().get(str(room), {}).get('entrance')}", flush=True)
    for key, name in ((win32con.VK_LEFT, "left"), (win32con.VK_RIGHT, "right")):
        sr.hold_key(key, WALK_S)
        time.sleep(1.0)
        pos = rm.show_room_minimap(hwnd)
        print(f"room {room}: after walking {name}: dot {pos}", flush=True)
        check(f"room {room}: back to the entrance after walking {name}", rm.back_to_room_entrance(hwnd, room))
    check(f"room {room}: out to the Entrance", rm.leave_room(hwnd))

print(f"SUMMARY: {sum(ok for _, ok in results)} of {len(results)} checks passed", flush=True)
for label, ok in results:
    if not ok:
        print(f"  failed: {label}", flush=True)
