"""Live, no items (owner, 2026-10-16: Brahma, the Mac's character, joins the money accounts; trade test phase A): open a
trade window between two of our characters only to capture how THIS PC draws both names on it, then CANCEL. Nothing is
ever put in the window.

Why: the trade checks both names on the trade window pixel for pixel against recorded pictures before any item moves
(trade.check_parties), and the trade window's name bars differ by platform (Thrifty 31x10 on Windows, 30x10 on the
Mac; name tags over characters are drawn the same). So each PC needs its own trade-window picture of each name; a new
character has none, and the trade refuses without them. This captures them, the owner watching; they're saved for checking only, not used until copied into
templates/ by hand (Windows: trade_name_<Name>.png / name_tag_<Name>.png; the Mac: the same with _mac).

    python tests/trade_names_live.py request <me> <partner> <spot_x>    (Brahma on the Mac: request Brahma Thrifty 125.5)
    python tests/trade_names_live.py accept  <me> <partner> <spot_x>    (Thrifty on desk1:  accept Thrifty Brahma 130.5)

Both go to channel money_swap.MEET_CHANNEL's Free Market Entrance, ground floor, minimap x spot_x. The requester finds
the partner among the name tags on screen by OCR, opens their CHARACTER INFO (its name read by OCR must be the
partner's), presses REQUEST TRADE; the accepter accepts only a notice whose name reads as the partner's (anyone else's
declined). Once the window shows both names: both name bars and the partner's name tag saved and read, then CANCEL.
Output: captures/trade_names_<time>/.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import numpy as np

import channel
import login
import money_swap as ms
import room_crawler as rc
import room_mover as rm
import shop_reader as sr
import store
import trade

role, me, partner, spot_x = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
assert role in ("request", "accept"), "role: request or accept"
SUFFIX = "_mac" if sr.gio.LOOK == "mac" else ""   # (the Mac, and Linux unless its "look" is "win")
out = os.path.join(sr.CAPTURE_DIR, "trade_names_" + time.strftime("%Y%m%d_%H%M%S"))
os.makedirs(out, exist_ok=True)
log = lambda m: print(m, flush=True)


def save(name, img):
    cv2.imwrite(os.path.join(out, name), img)
    return os.path.join(out, name)


hwnd = sr.find_game_window()
sr.GAME_HWND = hwnd
sr.bring_to_front(hwnd)
time.sleep(0.5)

# 1. to the meeting place (as money_swap.meet, at spot_x)
if not login.ensure_in_game(hwnd, log) or not rm.back_to_entrance(hwnd, log):
    raise SystemExit("not in the game / not at the Entrance")
for _ in range(10):
    if channel.STATE.get("channel") == ms.MEET_CHANNEL or channel.change_channel(hwnd, ms.MEET_CHANNEL, log, confirm=False):
        break
    time.sleep(3)
    rm.to_entrance(hwnd, log)
if channel.STATE.get("channel") != ms.MEET_CHANNEL:
    raise SystemExit(f"couldn't get into channel {ms.MEET_CHANNEL}")
sr.CHANNEL = ms.MEET_CHANNEL
rm.set_location("entrance")
rm.set_minimap(hwnd, "compact")
pos = rm.find_dot(hwnd)
if pos is not None and pos[1] != rm.GROUND_Y:
    rm.change_floor(hwnd, rm.GROUND_Y, log)
rm.walk_to_dot(hwnd, spot_x, lambda m: None)
time.sleep(0.8)
log(f"at channel {ms.MEET_CHANNEL}'s Entrance, minimap {rm.my_dot(sr.grab(hwnd))} (wanted x {spot_x})")


def tag_text(frame, x, y):
    crop = frame[max(0, y - 9):y + 10, max(0, x - 60):x + 61]
    return trade._norm(sr.ocr_text(crop))


def find_partner_tag(timeout=120):
    """(x, y) of the partner's name tag on screen, read by OCR; waits for them to arrive."""
    want = trade._norm(partner)
    end = time.time() + timeout
    while time.time() < end:
        f = sr.grab(hwnd)
        for (x, y) in store.name_tags(f):
            t = tag_text(f, x, y)
            if t and trade._close(t, want):
                return (x, y), f
        time.sleep(2)
    return None, sr.grab(hwnd)


def save_tag(frame, xy):
    """The partner's name tag as this PC draws it (white letters, binarised as store.NAME_TAGS)."""
    x, y = xy
    crop = frame[max(0, y - 9):y + 10, max(0, x - 60):x + 61]
    b = ((crop.min(axis=2) > 190).astype(np.uint8) * 255)
    cols = np.nonzero(b.any(axis=0))[0]
    if len(cols):
        # (only the word in the middle: a neighbour's tag or a white blob beside it was caught too, 2026-10-16)
        groups, s0, p0 = [], cols[0], cols[0]
        for c in cols[1:]:
            if c - p0 > 3:
                groups.append((s0, p0))
                s0 = c
            p0 = c
        groups.append((s0, p0))
        mid = b.shape[1] // 2
        g0, g1 = min(groups, key=lambda g: 0 if g[0] <= mid <= g[1] else min(abs(g[0] - mid), abs(g[1] - mid)))
        w = b[:, g0:g1 + 1]
        first = next(i for i in range(w.shape[0]) if (w[i] > 0).sum() >= 3)
        w = w[first:]
        ys, xs = np.nonzero(w)
        tag = w[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        p = save(f"name_tag_{partner}{SUFFIX}.png", tag)
        log(f"  {partner}'s name tag as this PC draws it: {tag.shape[1]}x{tag.shape[0]} -> {p}")


# 2. the trade window
if role == "request":
    xy, f = find_partner_tag()
    if xy is None:
        save("no_partner.png", f)
        raise SystemExit(f"{partner}'s name tag not seen on screen (screen saved)")
    log(f"{partner}'s name tag read at {xy}")
    save_tag(f, xy)
    hint = (xy[0] + trade.TAG_TO_BODY[0], xy[1] + trade.TAG_TO_BODY[1])
    ci = trade.open_partner_info(hwnd, partner, hint, log)   # (its name read by OCR must be the partner's)
    trade._click_rel(hwnd, ci, trade.CI_REQUEST_TRADE, jitter_x=4, jitter_y=1)
    log(f"REQUEST TRADE sent to {partner}")
    trade.park(hwnd)
    got, f = trade.wait(hwnd, trade.trade_window, 8.0, step=0.3)
    if not got:
        save("no_window.png", f)
        raise SystemExit("no trade window after REQUEST TRADE (screen saved)")
else:
    xy, f = find_partner_tag(timeout=300)
    if xy is not None:
        save_tag(f, xy)
    end = time.time() + 300
    a = None
    while time.time() < end:
        got, f = trade.wait(hwnd, trade.notice, max(0.5, end - time.time()), step=0.4)
        if not got:
            break
        trade.park(hwnd)
        time.sleep(1.0)
        f = sr.grab(hwnd)
        at = trade.notice(f)
        if at is None:
            continue
        said = trade.read_name(f, trade._box(at, trade.NOTICE_NAME))
        if not trade._close(said, trade._norm(partner)):
            log(f"a trade request not from {partner} ({said}): declined")
            trade._click_rel(hwnd, at, trade.NOTICE_DECLINE, jitter_x=1, jitter_y=1)
            trade.park(hwnd)
            time.sleep(1.0)
            continue
        save("notice.png", f)
        trade._click_rel(hwnd, at, trade.NOTICE_ACCEPT, jitter_x=1, jitter_y=1)
        log(f"{partner}'s trade request accepted (its notice read {said!r})")
        a, f = trade.wait(hwnd, trade.trade_window, 5.0, step=0.3)
        break
    if not a:
        save("no_window.png", sr.grab(hwnd))
        raise SystemExit(f"no trade window with {partner} (screen saved)")


# 3. both names on it, saved and read; then CANCEL
def both_named(fr):
    aa = trade.trade_window(fr)
    return aa is not None and all(m is not None for m in trade.names_on_window(fr, aa))


ok, f = trade.wait(hwnd, both_named, 30.0, step=0.3)
time.sleep(0.4)
f = sr.grab(hwnd)
a = trade.trade_window(f)
save("trade_window.png", f)
if a is not None:
    left, right = trade.names_on_window(f, a)
    for who, m, rect in ((partner, left, trade.LABEL_L), (me, right, trade.LABEL_R)):
        read = trade.read_name(f, trade._box(a, rect))
        if m is not None:
            p = save(f"trade_name_{who}{SUFFIX}.png", m.astype(np.uint8) * 255)
            log(f"  trade window name bar ({'left' if who == partner else 'right'}): read {read!r}, "
                f"{m.shape[1]}x{m.shape[0]} -> {p}")
        else:
            log(f"  trade window name bar for {who}: empty (read {read!r})")
    trade._click_rel(hwnd, a, trade.CANCEL_CENTRE, jitter_x=2, jitter_y=1)
    log("CANCEL pressed (nothing was put in)")
    time.sleep(1.0)
    f = sr.grab(hwnd)
    if rc.popup_ok_button(f) is not None:
        sr.press_key("esc")
        time.sleep(0.5)
    log(f"trade window closed: {trade.trade_window(sr.grab(hwnd)) is None}")
else:
    log("the trade window went away before both names showed")
log(f"output: {out}")
