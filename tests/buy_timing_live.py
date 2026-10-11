"""Live timing probe (scheduled task): where the time goes in a buy attempt and leaving the shop. Opens the shop with
ITEM at PRICE (current room, page 1), runs buyer.buy_row (one bundle) then room_crawler.leave_shop, and prints every
mouse glide, click, key press, OCR call and wait with its time since the double-click."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyer
import login
import room_crawler as rc
import room_mover as rm
import shop_reader as sr

ITEM, PRICE = "Green Mushroom Cap", 25
T0 = [None]


def stamp(name, fn):
    def wrapped(*a, **k):
        t = time.time()
        r = fn(*a, **k)
        if T0[0] is not None:
            print(f"  {t - T0[0]:6.2f}s +{time.time() - t:5.2f}s  {name}{'' if name != 'sleep' else ' ' + str(round(a[0], 2))}",
                  flush=True)
        return r
    return wrapped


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
for x, y in rc.in_visit_order(rc.find_shops(room_frame))[:20]:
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
    hits = [it for it in page if it["item_name"] == ITEM and it["price"] == PRICE and not it["sold"] and it["price_checked"]]
    if hits:
        it = hits[0]
        for name in ("move_mouse", "press", "press_key", "ocr_text", "find_anchor"):
            setattr(sr, name, stamp(name, getattr(sr, name)))
        rc.popup_ok_button = stamp("popup_ok_button", rc.popup_ok_button)
        rc.wait_for_shop = stamp("wait_for_shop", rc.wait_for_shop)
        sleep = time.sleep
        time.sleep = stamp("sleep", sleep)
        T0[0] = time.time()
        print("buy_row:", flush=True)
        outcome = buyer.buy_row(hwnd, anchor, it["position"], 1, it["price"], it["quantity"] - it["bundle_size"])
        print(f"  {time.time() - T0[0]:6.2f}s  buy_row -> {outcome!r}\nleave_shop:", flush=True)
        left = rc.leave_shop(hwnd)
        print(f"  {time.time() - T0[0]:6.2f}s  leave_shop -> {left}", flush=True)
        T0[0] = None
        time.sleep = sleep
        done = True
    else:
        rc.leave_shop(hwnd)
    time.sleep(0.3)
    if done:
        break
rc.park_for_room_shot(hwnd)
print("done" if done else f"no {ITEM} at {PRICE} found", flush=True)
