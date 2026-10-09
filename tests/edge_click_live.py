"""Live test (run through the scheduled task), from the Free Market Entrance: in room 11, find shops,
double-click every point at the left edge (x < 20, signs cut off there) and check its shop opens; read the
seller and close it. Saves what opened to captures/room_look/. No shop data is saved to the database."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import room_crawler as rc
import room_mover as rm
import shop_reader as sr

out = os.path.join(sr.CAPTURE_DIR, "room_look")
hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)
rc.leave_shop(hwnd)   # a shop left open (e.g. by an earlier test) blocks moving
if not rm.to_entrance(hwnd) or not rm.enter_room(hwnd, 11):
    raise SystemExit("couldn't get into room 11")
time.sleep(1.0)
rc.park_for_room_shot(hwnd)
before = sr.grab(hwnd)
cv2.imwrite(os.path.join(out, f"{time.strftime('%H%M%S')}_edge_before.png"), before)
pts = rc.find_shops(before)
edge = [p for p in pts if p[0] < 20]
print("edge points:", edge, flush=True)
for x, y in edge:
    cx, cy = rc.BOARD_CLICKS.get((x, y), (x, y))   # where a crawl double-clicks this sign
    print(f"({x}, {y}): double-clicking ({cx}, {cy})", flush=True)
    sr.click(hwnd, cx, cy, double=True, jitter_x=1)
    got = rc.wait_for_shop(hwnd, True)
    f = sr.grab(hwnd)
    cv2.imwrite(os.path.join(out, f"{time.strftime('%H%M%S')}_edge_{x}_{y}.png"), f)
    if got not in (None, "popup"):   # (the open shop window's position)
        title, seller = sr.read_header(f, sr.find_anchor(f))[:2]
        print(f"({x}, {y}): shop opened: seller {seller!r}, title {title!r}", flush=True)
        rc.leave_shop(hwnd)
    else:
        print(f"({x}, {y}): no shop opened ({got!r})", flush=True)
        rc.dismiss_popup(hwnd)
    time.sleep(0.5)
rm.leave_room(hwnd)
