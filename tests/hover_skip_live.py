"""Live test (scheduled task): the same shop scanned twice, hovering every equipment item (as before) and with
buyer.worth_hovering skipping the stats of offers that can't be a buy (owner, 2026-10-11). Opens shops in the current
room until one has at least MIN_EQUIP equipment rows on page 1; prints each scan's time, the stats read and skipped,
and checks the two scans read the same names and prices. Nothing is bought (dry run: no BUY_HOOK)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyer
import login
import room_crawler as rc
import room_mover as rm
import shop_reader as sr

MIN_EQUIP = 3
hwnd = sr.find_game_window()
sr.GAME_HWND = hwnd
sr.bring_to_front(hwnd)
time.sleep(0.5)
if not login.ensure_in_game(hwnd):
    raise SystemExit("not in the game")
where = rm.where_am_i(hwnd, fresh=True)
print("where:", where, flush=True)
if where == "entrance":   # (as the scraper does: from the Entrance into room 1)
    if not rm.enter_room(hwnd, 1):
        raise SystemExit("couldn't go into room 1")
elif not isinstance(where, int):
    raise SystemExit("not in a room or the Entrance: nothing moved")
rc.park_for_room_shot(hwnd)
room_frame = sr.grab(hwnd)


def open_shop(cx, cy):
    sr.click(hwnd, cx, cy, double=True)
    anchor = rc.wait_for_shop(hwnd, open_=True)
    if anchor is None or anchor == "popup":
        rc.dismiss_popup(hwnd)
        rc.close_character_info(hwnd)
        return None
    return anchor


def scan(label, hover_filter):
    sr.HOVER_FILTER = hover_filter
    t = time.time()
    res = sr.scan_live(hwnd)
    dt = time.time() - t
    items = res["items"]
    read = sum(1 for it in items if it.get("stats_checked"))
    skipped = sum(1 for it in items if it.get("stats_skipped"))
    print(f"{label}: {dt:.1f} s, {len(items)} rows, stats read {read}, stats skipped {skipped}", flush=True)
    return dt, items


done = False
for x, y in rc.in_visit_order(rc.find_shops(room_frame))[:25]:
    board = rc.BOARD_CLICKS.get((x, y))
    cx, cy = board if board is not None and board[1] >= rc.TOP_BAR_H and board[0] <= room_frame.shape[1] - 6 else (x, y)
    if x < 10 or rc.on_minimap_bar(cx, cy):
        continue
    anchor = open_shop(cx, cy)
    if anchor is None:
        continue
    sr.park_cursor(hwnd, anchor)
    frame, anchor, _ = sr.parked_screen(hwnd, anchor)
    page = sr.parse_rows(sr.row_images(frame, anchor))
    equip = [it for it in page if sr.per_copy_stats(it["item_name"])]
    if len(equip) >= MIN_EQUIP:
        print(f"shop with {len(equip)} equipment rows on page 1", flush=True)
        t_all, a = scan("hover all (before)", None)
        rc.leave_shop(hwnd)
        time.sleep(0.5)
        if open_shop(cx, cy) is None:
            raise SystemExit("couldn't open the shop again")
        t_skip, b = scan("skip non-candidates (now)", buyer.worth_hovering)
        same = [(p["item_name"], p["price"]) for p in a] == [(q["item_name"], q["price"]) for q in b]
        print(f"names and prices the same in both scans: {same}; time saved {t_all - t_skip:.1f} s "
              f"({(t_all - t_skip) / t_all:.0%})", flush=True)
        for q in b:
            if q.get("stats_skipped") or q.get("stats_checked"):
                row = (buyer.feed() or {}).get(q.get("item_id"))
                lim = f"{row['buy_limit']:,.0f}" if row else "unpriced"
                print(f"   {'skipped' if q.get('stats_skipped') else 'read   '}  {q['item_name'][:32]:32} {q['price']:>10,} "
                      f"(buy limit {lim})", flush=True)
        done = True
    rc.leave_shop(hwnd)
    time.sleep(0.3)
    if done:
        break
sr.HOVER_FILTER = None
rc.park_for_room_shot(hwnd)
print("done" if done else "no shop with enough equipment found", flush=True)
