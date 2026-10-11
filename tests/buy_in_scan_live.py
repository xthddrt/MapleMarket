"""Live test (scheduled task): a buy attempt in the middle of a real shop scan, then the rest of the shop still read.
Opens the shop with ITEM at PRICE (current room), makes that item a buy trigger for this test only (its buy limit in
the pulled feed raised to PRICE), and runs shop_reader.scan_live with the buyer hooked in, as a crawl does. Prints
every row read and whether the scan was complete. The attempt is logged to captures/buy_lab/<time>_inscan/, not
logs/buys.jsonl. With too few mesos the game says so and nothing is bought."""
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
out = os.path.join(sr.CAPTURE_DIR, "buy_lab", time.strftime("%Y%m%d_%H%M%S") + "_inscan")
os.makedirs(out, exist_ok=True)
buyer.BUY_LOG = os.path.join(out, "buys.jsonl")
buyer.DRY_LOG = os.path.join(out, "would_buy.jsonl")
real_feed = buyer.feed


def test_feed():
    items = real_feed()
    if items is not None:
        for r in items.values():
            if r["name"] == ITEM:
                r["buy_limit"] = max(r["buy_limit"], PRICE)
    return items


buyer.feed = test_feed
sr.BUY_HOOK = buyer.on_page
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
    if any(it["item_name"] == ITEM and it["price"] == PRICE and not it["sold"] for it in page):
        t = time.time()
        scan = sr.scan_live(hwnd)
        print(f"scan of {scan['seller']!r}: {len(scan['items'])} rows, complete: {scan['complete']} "
              f"({time.time() - t:.0f}s)", flush=True)
        for it in scan["items"]:
            print(f"  {it['position'] + 1:3}. {it['item_name']}  {it['quantity']} at {it['price']} per {it['bundle_size']}"
                  f"{'  SOLD' if it['sold'] else ''}", flush=True)
        done = True
    rc.leave_shop(hwnd)
    time.sleep(0.3)
    if done:
        break
rc.park_for_room_shot(hwnd)
if os.path.exists(buyer.BUY_LOG):
    print("buy log:", open(buyer.BUY_LOG, encoding="utf-8").read(), flush=True)
print("done" if done else f"no {ITEM} at {PRICE} found", flush=True)
