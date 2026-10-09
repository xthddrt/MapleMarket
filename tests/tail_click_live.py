"""Live test (run through the scheduled task): into room ROOM (from wherever in the Free Market), then every balloon found only by its
tail (its sign above the screen), double-clicked three times the way a crawl does (TAIL_CLICKS: the bottom
of the balloon's message box), checking its shop opens each time. No shop data is saved."""
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_crawler as rc
import room_mover as rm
import shop_reader as sr

ROOM = int(sys.argv[1]) if len(sys.argv) > 1 else 11

hwnd = sr.find_game_window()
sr.bring_to_front(hwnd)
time.sleep(0.5)
rc.close_character_info(hwnd)
rc.leave_shop(hwnd)
if not rm.to_entrance(hwnd) or not rm.enter_room(hwnd, ROOM):
    raise SystemExit(f"couldn't get into room {ROOM}")
time.sleep(1.0)
rc.park_for_room_shot(hwnd)
rc.find_shops(sr.grab(hwnd))
tails = dict(rc.TAIL_CLICKS)
print("tail-only balloons (tip -> click):", tails, flush=True)
for tip, (tx, ty) in tails.items():
    for k in range(3):
        sr.click(hwnd, tx + random.randint(-6, 6), ty, double=True, jitter_x=1, jitter_y=0)
        got = rc.wait_for_shop(hwnd, True)
        f = sr.grab(hwnd)
        if got not in (None, "popup"):
            print(f"{tip} try {k + 1}: shop opened, seller {sr.read_header(f, sr.find_anchor(f))[1]!r}", flush=True)
            rc.leave_shop(hwnd)
        else:
            print(f"{tip} try {k + 1}: no shop ({got!r}); character info: {rc.close_character_info(hwnd)}", flush=True)
        time.sleep(0.8)
