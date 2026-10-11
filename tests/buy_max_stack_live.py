"""Live test (scheduled task): a stack bought in one go as the buyer sizes it: the whole offer, or as many bundles as our
mesos (read from the shop window's coin box, buyer.read_mesos) pay for. Looks in the current room for a shop with
ITEM at PRICE on page 1 (default: the Green Mushroom Caps at 25), buys, and prints the mesos and the quantity before and
after. Screenshots in captures/buy_lab/<time>_maxstack/."""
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

ITEM, PRICE = "Green Mushroom Cap", 25
out = os.path.join(sr.CAPTURE_DIR, "buy_lab", time.strftime("%Y%m%d_%H%M%S") + "_maxstack")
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
for n, (x, y) in enumerate(rc.in_visit_order(rc.find_shops(room_frame))[:20]):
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
        it = max(hits, key=lambda r: r["quantity"] or 0)
        mesos = buyer.read_mesos(frame, anchor)
        bundles = int(it["quantity"] // it["bundle_size"])
        if mesos is not None:
            bundles = min(bundles, mesos // it["price"])
        bundles = max(bundles, 1)   # can't pay for one: tried anyway, as the buyer does (the game's "not enough mesos")
        cv2.imwrite(os.path.join(out, "before.png"), frame)
        print(f"{ITEM} at {PRICE}: {it['quantity']} for sale; our mesos {mesos}; buying {bundles} "
              f"({bundles * it['price']:,} mesos)", flush=True)
        outcome = buyer.buy_row(hwnd, anchor, it["position"], bundles, it["price"], it["quantity"] - bundles * it["bundle_size"])
        time.sleep(0.4)
        f = sr.grab(hwnd)
        cv2.imwrite(os.path.join(out, "after.png"), f)
        a = sr.find_anchor(f) or anchor
        after = sr.parse_rows(sr.row_images(f, a))
        left = next((r["quantity"] for r in after if r["position"] == it["position"]), None)
        print(f"-> {outcome!r}; quantity now {left} (expected {it['quantity'] - bundles * it['bundle_size']}); "
              f"our mesos now {buyer.read_mesos(f, a)} (expected {None if mesos is None else mesos - bundles * it['price']})", flush=True)
        done = True
    rc.leave_shop(hwnd)
    time.sleep(0.3)
    if done:
        break
rc.park_for_room_shot(hwnd)
print("done" if done else f"no {ITEM} at {PRICE} found", flush=True)
