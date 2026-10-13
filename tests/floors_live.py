"""Live test of room_mover.go_to_floor (the owner's portals, 2026-10-13): for each room in logs/floors_test.json
{"rooms": [3, 9]}: into it from the Entrance, up floor by floor by the portals to the top, then down again to the floor
we arrived on, a screenshot on each (captures/floors_<time>/), back to its entrance and out. The money account that
hosts the store may walk in a room (CLAUDE.md); nothing else is pressed. Its log: logs/crawl_<time>.log (the task's)."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import shop_reader as sr
import room_mover as rm

rooms = json.load(open(os.path.join(sr.ROOT, "logs", "floors_test.json"), encoding="utf-8"))["rooms"]
out = os.path.join(sr.CAPTURE_DIR, "floors_" + time.strftime("%Y%m%d_%H%M%S"))
os.makedirs(out, exist_ok=True)
hwnd = sr.find_game_window()
results = []
for room in rooms:
    print(f"=== room {room}", flush=True)
    if not rm.to_entrance(hwnd):
        print("  couldn't get to the Entrance: stopping", flush=True)
        break
    if not rm.enter_room(hwnd, room, keep_minimap=True):
        print(f"  couldn't get into room {room}", flush=True)
        results.append((room, "not entered"))
        continue
    rm.show_room_minimap(hwnd)
    floors = list(rm.layout(room)["floors"])
    arrived = rm.floor_of(room, rm.find_room_dot(hwnd))
    plan = [f for f in floors if f != "rock"] + [f for f in reversed(floors) if f != "rock"][1:] + [arrived]
    print(f"  on the {arrived} floor; plan: {' -> '.join(plan)}", flush=True)
    for target in plan:
        t0 = time.time()
        pos = rm.go_to_floor(hwnd, room, target)
        ok = rm.floor_of(room, pos) == target
        print(f"  {target}: {'reached' if ok else 'NOT reached'} at {pos} ({time.time() - t0:.1f}s)", flush=True)
        results.append((room, target, ok))
        cv2.imwrite(os.path.join(out, f"fm{room}_{target}_{len(results)}.png"), sr.grab(hwnd))
        if not ok:
            break
    ok = rm.back_to_room_entrance(hwnd, room)
    print(f"  back on the entrance: {ok}", flush=True)
    if not ok:
        break
print("=== RESULTS: " + "; ".join(" ".join(map(str, r)) for r in results), flush=True)
