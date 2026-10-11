"""Live test (scheduled task) of the buy clicks (buyer.buy_row's steps), with a screenshot at every step, so the buy flow
can be checked without waiting for a real buy signal. In the current room (from the Entrance: room 1), shop by shop,
page 1 only, until each test has run once:
  1. cancel:  double-click a row -> the "Are you sure you want to buy it?" box (read) -> Esc -> the shop window again.
  2. buy:     the cheapest single item (bundle 1, quantity 1) at most MAX_SPEND mesos -> double-click -> Enter -> the
              result (the row grey = bought, or a message box, read and closed with Esc / OK).
  3. stack:   a stack offer (quantity above its bundle) at most MAX_SPEND per bundle -> double-click -> the first box,
              read. A quantity box: 1 is typed, Enter, then the confirmation -> Enter (one bundle). The confirmation
              straight away: Esc (cancelled: a whole stack is never bought here).
  4. leave:   Esc, then (if the shop is still open) LEAVE STORE: which one worked is recorded.
Screenshots and meta.json in captures/buy_lab/<time>/. Nothing is written to the database.
"""
import json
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
MAX_SHOPS = 12

out = os.path.join(sr.CAPTURE_DIR, "buy_lab", time.strftime("%Y%m%d_%H%M%S"))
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
if where == "entrance":
    if not rm.enter_room(hwnd, 1):
        raise SystemExit("couldn't go into room 1")
elif not isinstance(where, int):
    raise SystemExit("not in a room or the Entrance")


def shot(name, **info):
    f = sr.grab(hwnd)
    cv2.imwrite(os.path.join(out, name + ".png"), f)
    meta.append({"file": name + ".png", "t": time.strftime("%H:%M:%S"), **info})
    print(f"  [{name}] {info}", flush=True)
    return f


def wait_box(timeout=2.5, not_text=None):
    """(OK button point, box text) of a game message box, or (None, None)."""
    end = time.time() + timeout
    while time.time() < end:
        f = sr.grab(hwnd)
        ok = rc.popup_ok_button(f)
        if ok is not None:
            text = buyer._box_text(f, ok)
            if text != not_text:
                return ok, text
        time.sleep(0.1)
    return None, None


def row_point(anchor, k):
    return anchor[0] + sr.TEXT_X0 + 60, anchor[1] + sr.ROW_TOP + k * sr.ROW_H + sr.ROW_H // 2


todo = {"cancel", "buy", "stack"}
rc.park_for_room_shot(hwnd)
room_frame = sr.grab(hwnd)
signs = rc.in_visit_order(rc.find_shops(room_frame))
print(f"{len(signs)} signs", flush=True)
for n, (x, y) in enumerate(signs[:MAX_SHOPS]):
    if not todo:
        break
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
    rows = sr.row_images(frame, anchor)
    page = sr.parse_rows(rows)
    s = f"s{n}"
    shot(f"{s}_opened", items=[(it["item_name"], it["quantity"], it["bundle_size"], it["price"], it["sold"]) for it in page])
    acted = False
    live = [it for it in page if not it["sold"] and it["price"] and it["bundle_size"] and it["price_checked"]]
    # 1. cancel
    if "cancel" in todo and live:
        it = live[0]
        sr.click(hwnd, *row_point(anchor, it["position"]), double=True)
        ok, text = wait_box()
        shot(f"{s}_cancel_box", item=it["item_name"], box=text, ok=ok)
        if ok is not None:
            sr.press_key("esc")
            time.sleep(0.5)
            ok2, text2 = wait_box(0.8)
            shot(f"{s}_cancel_after_esc", box_still_open=ok2 is not None, text=text2, shop_open=sr.find_anchor(sr.grab(hwnd)) is not None)
            if ok2 is not None:
                rc.dismiss_popup(hwnd, allow_ok=False)
            todo.discard("cancel")
        acted = True
    # 2. a real buy of the cheapest single item
    singles = [it for it in live if it["bundle_size"] == 1 and (it["quantity"] or 1) == 1 and it["price"] <= MAX_SPEND]
    if "buy" in todo and singles:
        it = min(singles, key=lambda r: r["price"])
        sr.click(hwnd, *row_point(anchor, it["position"]), double=True)
        ok, text = wait_box()
        shot(f"{s}_buy_box", item=it["item_name"], price=it["price"], box=text)
        if ok is not None and "buy" in (text or "").lower():
            sr.press_key("enter")
            ok2, text2 = wait_box(1.5, not_text=text)
            f = shot(f"{s}_buy_result", box=text2)
            if ok2 is not None:
                rc.dismiss_popup(hwnd, allow_ok=False)
                shot(f"{s}_buy_after_dismiss", shop_open=sr.find_anchor(sr.grab(hwnd)) is not None)
            else:
                time.sleep(0.3)
                f = sr.grab(hwnd)
                a = sr.find_anchor(f) or anchor
                r = sr.row_images(f, a)
                grey = it["position"] < len(r) and sr.row_is_sold(r[it["position"]])
                shot(f"{s}_buy_row", item=it["item_name"], row_grey=grey)
            todo.discard("buy")
        elif ok is not None:
            rc.dismiss_popup(hwnd, allow_ok=False)
        acted = True
    # 3. a stack offer: which box comes first
    stacks = [it for it in live if (it["quantity"] or 0) > it["bundle_size"] and it["price"] <= MAX_SPEND]
    if "stack" in todo and stacks:
        it = min(stacks, key=lambda r: r["price"])
        sr.click(hwnd, *row_point(anchor, it["position"]), double=True)
        ok, text = wait_box()
        shot(f"{s}_stack_first_box", item=it["item_name"], quantity=it["quantity"], bundle=it["bundle_size"], price=it["price"], box=text)
        if ok is not None:
            low = (text or "").lower()
            if any(w in low for w in ("how many", "quantity", "amount", "number")):
                buyer._type_number(1)
                shot(f"{s}_stack_typed_1")
                sr.press_key("enter")
                ok2, text2 = wait_box(2.0, not_text=text)
                shot(f"{s}_stack_second_box", box=text2)
                if ok2 is not None and "buy" in (text2 or "").lower():
                    sr.press_key("enter")
                    ok3, text3 = wait_box(1.5, not_text=text2)
                    shot(f"{s}_stack_result", box=text3)
                    if ok3 is not None:
                        rc.dismiss_popup(hwnd, allow_ok=False)
                elif ok2 is not None:
                    rc.dismiss_popup(hwnd, allow_ok=False)
            else:
                sr.press_key("esc")   # the confirmation straight away: cancelled
                time.sleep(0.5)
                shot(f"{s}_stack_cancelled", box_still_open=rc.popup_ok_button(sr.grab(hwnd)) is not None)
                rc.dismiss_popup(hwnd, allow_ok=False)
            todo.discard("stack")
        acted = True
    # 4. leave: Esc first, then LEAVE STORE
    sr.press_key("esc")
    closed_by_esc = rc.wait_for_shop(hwnd, open_=False, timeout=1.5) is not None
    if not closed_by_esc:
        rc.leave_shop(hwnd)
    shot(f"{s}_left", after_buy_tests=acted, closed_by_esc=closed_by_esc, shop_open=sr.find_anchor(sr.grab(hwnd)) is not None)
    time.sleep(0.3)
rc.park_for_room_shot(hwnd)
json.dump(meta, open(os.path.join(out, "meta.json"), "w"), indent=1)
print(f"done; tests not run: {sorted(todo)}; screenshots in {out}", flush=True)
