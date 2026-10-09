"""Live test (run through the scheduled task), from the Free Market Entrance: go into rooms 7 and 11,
park the cursor the way a crawl does, look at the room (3 frames, like crawl_room), find shops, save the
frame with the shops circled to captures/room_look/, and leave. Opens no shops."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import win32api
import room_crawler as rc
import room_mover as rm
import shop_reader as sr

out = os.path.join(sr.CAPTURE_DIR, "room_look")
os.makedirs(out, exist_ok=True)
hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)
for room in (7, 11):
    if not rm.to_entrance(hwnd) or not rm.enter_room(hwnd, room):
        raise SystemExit(f"couldn't get into room {room}")
    time.sleep(1.0)
    rc.park_for_room_shot(hwnd)
    left, top, _, _ = sr.client_rect(hwnd)
    cx, cy = win32api.GetCursorPos()
    found = set()
    for k in range(3):
        f = sr.grab(hwnd)
        found |= set(rc.find_shops(f))
        time.sleep(0.5)
    marked = f.copy()
    for x, y in found:
        cv2.circle(marked, (x, y), 12, (0, 0, 255), 2)
    path = os.path.join(out, f"{time.strftime('%H%M%S')}_fm{room}.png")
    cv2.imwrite(path, marked)
    cv2.imwrite(path.replace(".png", "_raw.png"), f)
    print(f"room {room}: cursor at client ({cx - left}, {cy - top}); {len(found)} shop points; saved {path}", flush=True)
    rm.leave_room(hwnd)
