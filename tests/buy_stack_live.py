"""Live test (scheduled task): buyer.buy_row on a stack offer, one bundle (at most MAX_SPEND mesos): the quantity box,
the typed number, the "total price" check and the purchase, as a real buy runs them. Opens shops in the current room
until a stack offer is found on page 1; prints the outcome; screenshots before and after in captures/buy_lab/."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import buyer
import login
import room_crawler as rc
import room_mover as rm
import shop_reader as sr

MAX_SPEND = 2000
out = os.path.join(sr.CAPTURE_DIR, "buy_lab", time.strftime("%Y%m%d_%H%M%S") + "_stack")
os.makedirs(out, exist_ok=True)
hwnd = sr.find_game_window()
sr.GAME_HWND = hwnd
sr.bring_to_front(hwnd)
time.sleep(0.5)
if not login.ensure_in_game(hwnd):
    raise SystemExit("not in the game")
if not isinstance(rm.where_am_i(hwnd, fresh=True), int):
    raise SystemExit("not in a room")
rc.park_for_room_shot(hwnd)
room_frame = sr.grab(hwnd)
done = False
for n, (x, y) in enumerate(rc.in_visit_order(rc.find_shops(room_frame))[:15]):
    board = rc.BOARD_CLICKS.get((x, y))
    cx, cy = board if board is not None and board[1] >= rc.TOP_BAR_H and board[0] <= room_frame.shape[1] - 6 else (x, y)
    if x < 10 or rc.on_minimap_bar(cx, cy):
        continue
    sr.click(hwnd, cx, cy, double=True)
    anchor = rc.wait_for_shop(hwnd, open_=True)
    if anchor is None or anchor == "popup":
        rc.dismiss_popup(hwnd, allow_ok=False)
        rc.close_character_info(hwnd)
        continue
    sr.park_cursor(hwnd, anchor)
    frame, anchor, _ = sr.parked_screen(hwnd, anchor)
    page = sr.parse_rows(sr.row_images(frame, anchor))
    stacks = [it for it in page if not it["sold"] and it["price_checked"] and (it["quantity"] or 0) > it["bundle_size"]
              and it["price"] <= MAX_SPEND]
    if stacks:
        it = min(stacks, key=lambda r: r["price"])
        cv2.imwrite(os.path.join(out, "before.png"), frame)
        outcome = buyer.buy_row(hwnd, anchor, it["position"], 1, it["price"], it["quantity"] - it["bundle_size"])
        cv2.imwrite(os.path.join(out, "after.png"), sr.grab(hwnd))
        f = sr.grab(hwnd)
        a = sr.find_anchor(f) or anchor
        after = sr.parse_rows(sr.row_images(f, a))
        left = next((r["quantity"] for r in after if r["position"] == it["position"]), None)
        print(f"stack test: {it['item_name']} {it['quantity']} at {it['price']} per {it['bundle_size']} -> {outcome!r}; "
              f"quantity now {left} (expected {it['quantity'] - it['bundle_size']})", flush=True)
        done = True
    rc.leave_shop(hwnd)
    time.sleep(0.3)
    if done:
        break
rc.park_for_room_shot(hwnd)
print("done" if done else "no stack offer found", flush=True)
