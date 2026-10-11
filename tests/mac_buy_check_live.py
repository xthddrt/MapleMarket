"""Live check of the buyer's game steps on a Mac, WITHOUT buying anything (2026-10-11). In the current room (from
the Entrance: room 1), shop by shop:
  1. mesos:   buyer.read_mesos on the shop window (our coin box).
  2. cancel:  an offer read exactly -> buyer.row_matches -> double-click -> the game's message box found
              (room_crawler.popup_ok_button) and read (buyer._box_text) -> Esc -> box gone, shop still open.
  3. stack:   a stack offer -> double-click -> the quantity box: Backspace x6, "1" typed, Enter -> the total-price box
              read and checked against the price -> Esc (cancelled). (A confirmation straight away: Esc.)
  4. pages:   shops with 3+ pages read by shop_reader.scan_live as a crawl does (nothing saved), every wheel notch
              logged with where the cursor was, how long after its last move, and whether a tooltip was showing.
  5. leave:   room_crawler.leave_shop.
Nothing is ever confirmed with Enter on a purchase box: no step can buy. Screenshots and meta.json in
captures/buy_lab/<time>_maccheck/. Nothing is written to the database.

    .venv/bin/python tests/mac_buy_check_live.py
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2  # noqa: E402

import buyer  # noqa: E402
import game_io as gio  # noqa: E402
import login  # noqa: E402
import room_crawler as rc  # noqa: E402
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402

MAX_SHOPS = 16
WANT_PAGE_SHOPS = 8

out = os.path.join(sr.CAPTURE_DIR, "buy_lab", time.strftime("%Y%m%d_%H%M%S") + "_maccheck")
os.makedirs(out, exist_ok=True)
meta, results = [], {"mesos": [], "cancel": [], "stack": [], "wheel": [], "leave": []}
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
    where = 1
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


def box_gone_shop_open(name, **info):
    time.sleep(0.5)
    ok, text = wait_box(0.8)
    shop_open = sr.find_anchor(sr.grab(hwnd)) is not None
    shot(name, box_still_open=ok is not None, text=text, shop_open=shop_open, **info)
    if ok is not None:
        rc.dismiss_popup(hwnd, allow_ok=False)
    return ok is None and shop_open


def row_point(anchor, k):
    return anchor[0] + sr.TEXT_X0 + 60, anchor[1] + sr.ROW_TOP + k * sr.ROW_H + sr.ROW_H // 2


# Page turns: every wheel notch with its circumstances, and judge_scroll's verdict on it.
_last_move = [time.time()]
_last_notch = [None]
_set_cursor_pos, _wheel_down, _judge = gio.set_cursor_pos, gio.wheel_down, sr.judge_scroll
_anchor_now = [None]


def set_cursor_pos(x, y):
    _last_move[0] = time.time()
    _set_cursor_pos(x, y)


def wheel_down():
    a = _anchor_now[0]
    f = sr.grab(hwnd)
    a = sr.find_anchor(f) or a
    left, top, _, _ = sr.client_rect(hwnd)
    px, py = sr.park_spot(a) if a else (None, None)
    cx, cy = gio.cursor_pos()
    now = time.time()
    results["wheel"].append({"since_prev_notch_s": None if _last_notch[0] is None else round(now - _last_notch[0], 3),
                             "since_move_s": round(now - _last_move[0], 3),
                             "cursor_off_park": None if a is None else [cx - left - px, cy - top - py],
                             "tooltip_over_list": bool(a and sr.tooltip_over_list(f, a)), "verdict": None})
    _last_notch[0] = time.time()
    _wheel_down()


def judge_scroll(*args, **kw):
    v = _judge(*args, **kw)
    if results["wheel"] and results["wheel"][-1]["verdict"] is None:
        results["wheel"][-1]["verdict"] = v
    return v


gio.set_cursor_pos, gio.wheel_down, sr.judge_scroll = set_cursor_pos, wheel_down, judge_scroll
sr.BUY_HOOK = None   # (no buy check in the page reading)

todo = {"mesos", "cancel", "stack"}
page_shops = 0
last_box_shop = [None]   # the shop where a buy box was opened (then LEAVE STORE's middle first, as after a buy)
rc.park_for_room_shot(hwnd)
room_frame = sr.grab(hwnd)
signs = rc.in_visit_order(rc.find_shops(room_frame))
print(f"{len(signs)} signs", flush=True)
for n, (x, y) in enumerate(signs[:MAX_SHOPS]):
    if not todo and page_shops >= WANT_PAGE_SHOPS:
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
    _anchor_now[0] = anchor
    sr.park_cursor(hwnd, anchor)
    frame, anchor, _ = sr.parked_screen(hwnd, anchor)
    rows = sr.row_images(frame, anchor)
    page = sr.parse_rows(rows)
    s = f"s{n}"
    shot(f"{s}_opened", items=[(it["item_name"], it["quantity"], it["bundle_size"], it["price"], it["sold"]) for it in page])
    # 1. mesos
    m = buyer.read_mesos(frame, anchor)
    results["mesos"].append(m)
    print(f"  mesos read: {m}", flush=True)
    todo.discard("mesos")
    live = [it for it in page if not it["sold"] and it["price"] and it["bundle_size"] and it["price_checked"]
            and it["name_checked"]]
    # 2. cancel
    if "cancel" in todo and live:
        it = live[0]
        matches = buyer.row_matches(rows[it["position"]], it)
        if matches:
            sr.click(hwnd, *row_point(anchor, it["position"]), double=True)
            ok, text = wait_box()
            shot(f"{s}_cancel_box", item=it["item_name"], box=text, ok=ok)
            good = False
            if ok is not None:
                sr.press_key("esc")
                good = box_gone_shop_open(f"{s}_cancel_after_esc")
            last_box_shop[0] = n
            results["cancel"].append({"item": it["item_name"], "row_matches": matches, "box_found": ok is not None,
                                      "box_text": text, "closed_by_esc_shop_open": good})
            todo.discard("cancel")
        else:
            results["cancel"].append({"item": it["item_name"], "row_matches": False})
        sr.park_cursor(hwnd, anchor)
    # 3. stack: up to the total-price box, then cancelled
    stacks = [it for it in live if (it["quantity"] or 0) > it["bundle_size"]]
    if "stack" in todo and stacks:
        it = stacks[0]
        sr.click(hwnd, *row_point(anchor, it["position"]), double=True)
        ok, text = wait_box()
        shot(f"{s}_stack_first_box", item=it["item_name"], quantity=it["quantity"], bundle=it["bundle_size"],
             price=it["price"], box=text)
        rec = {"item": it["item_name"], "price": it["price"], "first_box": text}
        last_box_shop[0] = n
        if ok is not None and "how many" in (text or "").lower():
            for _ in range(6):
                sr.press_key("backspace")
            buyer._type_number(1)
            shot(f"{s}_stack_typed_1")
            sr.press_key("enter")
            ok2, text2 = wait_box(2.0, not_text=text)
            shot(f"{s}_stack_total_box", box=text2)
            rec["total_box"] = text2
            import re
            mt = re.search(r"total price is ([\d,.\s]+?)\s*m", text2 or "", re.I)
            total = int(re.sub(r"\D", "", mt.group(1))) if mt and re.sub(r"\D", "", mt.group(1)) else None
            rec["total_read"], rec["total_ok"] = total, total == it["price"]
            if ok2 is not None:
                sr.press_key("esc")   # cancelled: never Enter here
                rec["closed_by_esc_shop_open"] = box_gone_shop_open(f"{s}_stack_after_esc")
        elif ok is not None:
            sr.press_key("esc")
            rec["closed_by_esc_shop_open"] = box_gone_shop_open(f"{s}_stack_after_esc")
        results["stack"].append(rec)
        if ok is not None:
            todo.discard("stack")
        sr.park_cursor(hwnd, anchor)
    if results["cancel"] or results["stack"]:
        rc.AFTER_BUY = rc.AFTER_BUY or n == last_box_shop[0]   # (as buyer.buy_row sets it: LEAVE STORE's middle first)
    # 4. pages, read as a crawl reads them (nothing saved)
    if page_shops < WANT_PAGE_SHOPS and len(page) == 6 and not any(sr.is_empty_row(r) for r in rows):
        before = len(results["wheel"])
        scan = sr.scan_live(hwnd, where)
        page_shops += 1
        results["wheel"].append({"shop": s, "items": len(scan["items"]), "complete": scan["complete"],
                                 "notches": len(results["wheel"]) - before})
    # 5. leave
    rc.leave_shop(hwnd)
    results["leave"].append(sr.find_anchor(sr.grab(hwnd)) is None)
    time.sleep(0.3)
rc.park_for_room_shot(hwnd)
json.dump({"meta": meta, "results": results}, open(os.path.join(out, "meta.json"), "w"), indent=1)
print("RESULTS " + json.dumps(results), flush=True)
print(f"done; not run: {sorted(todo)}; screenshots in {out}", flush=True)
