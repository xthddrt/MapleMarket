"""Live test (run through the scheduled task), from the Free Market Entrance: is "18 px above a sign's slot
icon" a spot that opens the shop? In room 11, for the first few fully visible signs whose ⊘ icon is grey,
find the icon, double-click SLOT_TO_BOARD above it, check the shop opens, close it. Saves nothing to the db."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import numpy as np
import room_crawler as rc
import room_mover as rm
import shop_reader as sr

hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)
rc.leave_shop(hwnd)   # a shop left open (e.g. by an earlier test) blocks moving
if not rm.to_entrance(hwnd) or not rm.enter_room(hwnd, 11):
    raise SystemExit("couldn't get into room 11")
time.sleep(1.0)
rc.park_for_room_shot(hwnd)
f = sr.grab(hwnd)
icon = rc.SLOT_ICONS[1]   # the grey ⊘
tried = 0
for x, y in sorted(rc.find_shops(f), key=lambda p: (p[1], p[0])):
    if tried >= 3 or x < 40 or y < 60:
        continue
    area = f[y - 20:y + 10, x + 40:x + 120]
    s = cv2.matchTemplate(area, icon, cv2.TM_CCOEFF_NORMED)
    iy, ix = np.unravel_index(np.argmax(s), s.shape)
    if s[iy, ix] < 0.9:
        continue
    icon_x, icon_top = x + 40 + int(ix), y - 20 + int(iy)
    cx, cy = icon_x + 3, icon_top - rc.SLOT_TO_BOARD
    tried += 1
    sr.click(hwnd, cx, cy, double=True, jitter_x=1)
    got = rc.wait_for_shop(hwnd, True)
    if got not in (None, "popup"):   # (the open shop window's position)
        g = sr.grab(hwnd)
        seller = sr.read_header(g, sr.find_anchor(g))[1]
        print(f"sign ({x}, {y}): ⊘ at ({icon_x}, {icon_top}); double-click ({cx}, {cy}) opened {seller!r}", flush=True)
        rc.leave_shop(hwnd)
    else:
        print(f"sign ({x}, {y}): ⊘ at ({icon_x}, {icon_top}); double-click ({cx}, {cy}) opened nothing ({got!r})", flush=True)
        rc.dismiss_popup(hwnd)
    time.sleep(0.6)
rm.leave_room(hwnd)
