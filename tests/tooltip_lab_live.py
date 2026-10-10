"""Live capture (scheduled task) for working on tooltip finding and on when the item list is clean to read.
Opens up to SHOPS shops in room ROOM (0: the current room; from the Entrance, room 1) and for each one saves
full screenshots to captures/tooltip_lab/<time>/, nothing to the database:
  - right after the shop opens, then a quick series after parking the cursor (how long until the game
    draws the cursor at the park spot and drops a tooltip),
  - the parked "reference" screen,
  - each item row hovered (the cursor's point in meta.json),
  - a quick series after parking again from a hovered row.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import login
import room_crawler as rc
import room_mover as rm
import shop_reader as sr

SHOPS = 4
ROOM = 8   # rooms 8-9: tooltips over the dark stone floor, where the colour test lost them (2026-10-09)
SERIES = 8   # quick screenshots after a park

out = os.path.join(sr.CAPTURE_DIR, "tooltip_lab", time.strftime("%Y%m%d_%H%M%S"))
os.makedirs(out, exist_ok=True)
meta = []
hwnd = sr.find_game_window()
sr.GAME_HWND = hwnd
sr.bring_to_front(hwnd)
time.sleep(0.5)
if not login.ensure_in_game(hwnd):
    raise SystemExit("not in the game")
where = rm.where_am_i(hwnd, fresh=True)
print("where:", where, flush=True)
target = ROOM or (1 if where == "entrance" else where)
if where != target:
    if not rm.to_entrance(hwnd) or not rm.enter_room(hwnd, target):
        raise SystemExit(f"couldn't go into room {target}")
elif not isinstance(where, int):
    raise SystemExit("not in a room or the Entrance")
left, top, _, _ = sr.client_rect(hwnd)


def save(name, frame, **info):
    cv2.imwrite(os.path.join(out, name + ".png"), frame)
    meta.append({"file": name + ".png", **info})


def series(prefix):
    t0 = time.time()
    for k in range(SERIES):
        save(f"{prefix}_{k}", sr.grab(hwnd), t=round(time.time() - t0, 3))


rc.park_for_room_shot(hwnd)
room_frame = sr.grab(hwnd)
save("room", room_frame)
signs = rc.in_visit_order(rc.find_shops(room_frame))
print(f"{len(signs)} signs", flush=True)
done = 0
for n, (x, y) in enumerate(signs):
    if done >= SHOPS:
        break
    board = rc.BOARD_CLICKS.get((x, y))
    cx, cy = board if board is not None and board[1] >= rc.TOP_BAR_H and board[0] <= room_frame.shape[1] - 6 else (x, y)
    if x < 10 or rc.on_minimap_bar(cx, cy):
        continue
    sr.click(hwnd, cx, cy, double=True)
    anchor = rc.wait_for_shop(hwnd, open_=True)
    if anchor is None or anchor == "popup":
        rc.dismiss_popup(hwnd)
        rc.close_character_info(hwnd)
        print(f"sign {n}: didn't open", flush=True)
        continue
    s = f"s{n}"
    save(f"{s}_opened", sr.grab(hwnd), anchor=list(anchor))
    sr.park_cursor(hwnd, anchor)
    series(f"{s}_park1")
    time.sleep(0.5)
    save(f"{s}_ref", sr.grab(hwnd), anchor=list(anchor), park=list(sr.park_spot(anchor)))
    for k in range(sr.VISIBLE_ROWS):
        hx, hy = anchor[0] + sr.TEXT_X0 + 60, anchor[1] + sr.ROW_TOP + k * sr.ROW_H + 18
        sr.move_mouse(left + hx, top + hy)
        time.sleep(0.5)
        save(f"{s}_hover{k}", sr.grab(hwnd), anchor=list(anchor), cursor=[hx, hy])
    sr.park_cursor(hwnd, anchor)
    series(f"{s}_park2")
    print(f"sign {n}: captured", flush=True)
    done += 1
    if not rc.leave_shop(hwnd):
        print("the shop won't close; stopping", flush=True)
        break
    time.sleep(0.3)
rc.park_for_room_shot(hwnd)
json.dump(meta, open(os.path.join(out, "meta.json"), "w"), indent=1)
print(f"saved {len(meta)} screenshots of {done} shops to {out}", flush=True)
