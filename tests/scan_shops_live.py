"""Live test (scheduled task): read up to SHOPS shops in room ROOM with the scraper's own shop reader
(sr.scan_live, everything hovered: no earlier scan to reuse) and save nothing to the database. Prints
each shop's items, what came out unverified, and how long each shop took. (Tooltip pictures are
saved as in a crawl.)"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import login
import room_crawler as rc
import room_mover as rm
import shop_reader as sr

SHOPS = 6
ROOM = 8

hwnd = sr.find_game_window()
sr.GAME_HWND = hwnd
sr.bring_to_front(hwnd)
time.sleep(0.5)
if not login.ensure_in_game(hwnd):
    raise SystemExit("not in the game")
where = rm.where_am_i(hwnd, fresh=True)
if where != ROOM and (not rm.to_entrance(hwnd) or not rm.enter_room(hwnd, ROOM)):
    raise SystemExit(f"couldn't go into room {ROOM}")
rc.park_for_room_shot(hwnd)
room_frame = sr.grab(hwnd)
signs = rc.in_visit_order(rc.find_shops(room_frame))
print(f"room {ROOM}: {len(signs)} signs", flush=True)
done, flagged = 0, 0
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
    t = time.time()
    scan = sr.scan_live(hwnd, ROOM, db=None)
    took = time.time() - t
    items = scan["items"]
    print(f"sign {n}: {scan['seller']!r} (checked {scan['seller_checked']}) {len(items)} items, complete {scan['complete']}, {took:.1f} s", flush=True)
    for it in items:
        notes = []
        if not it["name_checked"]:
            notes.append("NAME UNVERIFIED")
        if not it.get("price_checked"):
            notes.append("price not exact")
        if it.get("stats_checked") is False or it.get("stats_checked") == 0:
            notes.append("STATS UNVERIFIED")
        flagged += bool(notes)
        stats = {k: (v["value"] if isinstance(v, dict) else v) for k, v in (it.get("stats") or {}).items() if k != "Type"}
        print(f"   {it['position']:>2} {it['item_name']!r} {it['bundle_size']} for {it['price']}  {stats or ''}  {' '.join(notes)}", flush=True)
    done += 1
    if not rc.leave_shop(hwnd):
        print("the shop won't close; stopping", flush=True)
        break
    time.sleep(0.3)
rc.park_for_room_shot(hwnd)
print(f"SUMMARY: {done} shops read, {flagged} items with something unverified", flush=True)
