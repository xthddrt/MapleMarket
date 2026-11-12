"""Live: a tour of the Free Market rooms with the movement the scraper uses (owner, 2026-11-12: the pinned bottom-right
minimap checked room by room, 1-20). For each room given: to the Entrance, into the room (enter_room: the floors, the
portal, the room's name read), a step away from where we arrived (left or right, --wander s), back to the room's
entrance and out (leave_room), each step timed. A failed step: a screenshot (captures/<day>/failed/tour_*) and the next
room from the Entrance. Nothing else is pressed: no shop is opened.

    DISPLAY=:5 MM_NESTED=1 .venv/bin/python tests/room_tour_live.py 1 2 3 ... [--wander 0.6]
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2  # noqa: E402

import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("rooms", nargs="+", type=int)
ap.add_argument("--wander", type=float, default=0.6, help="seconds walked away from the arrival spot (0: none)")
args = ap.parse_args()

hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)
results = []


def step(name, fn):
    t = time.time()
    ok = fn()
    took = time.time() - t
    print(f"    {name}: {'ok' if ok else 'FAILED'} ({took:.1f}s)", flush=True)
    if not ok:
        cv2.imwrite(sr.capture_path("failed", what=f"tour_{name.replace(' ', '_')}"), sr.grab(hwnd))
    return ok


for k, room in enumerate(args.rooms):
    print(f"=== room {room} (pinned minimap: {rm.PINNED})", flush=True)
    t0 = time.time()
    done = step("to the Entrance", lambda: rm.to_entrance(hwnd)) and step("in", lambda: rm.enter_room(hwnd, room))
    if done:
        arrived = rm.find_room_dot(hwnd)
        print(f"    arrived at {arrived}; saved entrance {rm.room_dots().get(str(room), {}).get('entrance')}", flush=True)
        if args.wander:
            sr.hold_key("left" if k % 2 == 0 else "right", args.wander)
            time.sleep(0.3)
            print(f"    wandered to {rm.find_room_dot(hwnd)}", flush=True)
            done = step("back to the entrance", lambda: rm.back_to_room_entrance(hwnd, room))
        done = done and step("out", lambda: rm.leave_room(hwnd))
    results.append((room, "ok" if done else "FAILED", round(time.time() - t0, 1)))
print("SUMMARY", results, flush=True)
print("to the Entrance at the end:", rm.to_entrance(hwnd), flush=True)
