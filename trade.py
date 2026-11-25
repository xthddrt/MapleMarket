"""In-game trade between our two money accounts (owner, 2026-10-12: the shop swap, money_swap.py drives it), built from
the owner's recordings (captures/store_setup_20261012_202833: desk1 receiving from AMWF; _203419: desk1 giving to AMWF).

The receiver double-clicks the giver -> CHARACTER INFO (the giver's name checked) -> REQUEST TRADE. The giver gets a
notice above the chat bar, "Trade request from <name>." with O (accept) and X (decline) -> O. The trade window: the
PARTNER on the left, US on the right, 3 x 3 item slots and a mesos box each. The giver clicks an inventory slot, then
an empty slot of its own side (a stack asks "How many will you trade?", the whole stack typed in already: Enter), up
to 9 items; then TRADE -> "Are you sure you want to trade?" OK. The receiver presses TRADE -> OK too, and both get
"Trade successful. Please check the results." OK. Another round: REQUEST TRADE again (CHARACTER INFO stays open).

WHO WE TRADE WITH (owner: "ABSOLUTELY YOU MUST make sure you are trading to the correct recipient account"): before
any item goes in, before TRADE and before its OK, both names on the trade window are checked pixel for pixel against
the recorded labels (trade_name_<name>.png: the left must be the partner, the right us); the CHARACTER INFO name and the
notice's name are checked the same way (or read when no picture of that name is known yet, and the picture learned
once the trade window proved it). A wrong name: the trade is cancelled. money_swap.py also has the partner's PC
confirm through the server that it sees the same trade window before the giver puts anything in. The mesos boxes must
both show 0 (we never trade mesos: OWNER_DECISIONS 4).
"""
import os
import re
import time

import cv2
import numpy as np

import shop_reader as sr
import room_crawler as rc
import store

T = os.path.join(sr.ROOT, "templates")
LEARNED = os.path.join(sr.ROOT, "logs", "trade_names")   # name pictures learned live (CHARACTER INFO / notice)


# This PC's own pictures first (<name>_mac.png on the Mac, and on Linux unless its "look" is "win": game_io.LOOK): the
# game's names and boxes are drawn differently by Wine (2026-10-16, Brahma's trade tests: Thrifty's trade-window name
# 31x10 on Windows, 30x10 on the Mac; "Are you sure you want to trade?" scored 0.567 with the Windows picture).
# MM_PICTURES=windows (set before importing: the tests of Windows recordings) uses Windows' everywhere.
PICTURE_SUFFIX = "" if os.environ.get("MM_PICTURES") == "windows" else ("_mac" if sr.gio.LOOK == "mac" else "")


def _tpl(name, gray=False):
    mine = name.replace(".png", f"{PICTURE_SUFFIX}.png") if PICTURE_SUFFIX else None
    if mine and os.path.exists(os.path.join(T, mine)):
        name = mine
    img = cv2.imread(os.path.join(T, name), cv2.IMREAD_GRAYSCALE if gray else cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(os.path.join(T, name))
    return img


CANCEL_BTN = _tpl("trade_cancel_button.png")   # the trade window's green CANCEL: its anchor (there while it's open)
MESOS_ROW = _tpl("trade_mesos_row.png")         # the coins and arrows between the two mesos boxes: the anchor when the
MESOS_ROW_AT = (-13, 172)                       #   cursor covers CANCEL (a box covers this one instead), from CANCEL
DIALOGS = {"sure": _tpl("trade_dialog_sure.png"), "success": _tpl("trade_dialog_success.png"),
           "qty": _tpl("trade_dialog_qty.png")}
NOTICE_BUTTONS = _tpl("trade_notice_buttons.png")   # the trade request notice's O and X, one above the other
ZERO = _tpl("trade_mesos_zero.png", gray=True) > 127   # a mesos box's "0"
MATCH = 0.85

# The trade window, from CANCEL's top-left (the recordings: CANCEL at (516, 243); the window doesn't move)
TRADE_BTN = (29, -13)                    # centre of TRADE
CANCEL_CENTRE = (29, 9)
LABEL_L = (-94, 39, -12, 52)             # inside the partner's name bar (x0, y0, x1, y1, inclusive)
LABEL_R = (72, 39, 154, 52)              # inside our name bar
SLOT_COLS_L, SLOT_COLS_R = (-108, -69, -30), (55, 94, 133)   # x of each column's cells
SLOT_ROWS = (61, 98, 135)                # y of each row's cells
SLOT_SIZE = 34
MESOS_L = (-107, 175, -14, 188)          # inside the partner's mesos box
MESOS_R = (72, 175, 162, 188)            # inside ours

# Dialogs, from the top-left of their text
DIALOG_OK = {"sure": (133, 48), "success": (144, 64), "qty": (167, 74)}
DIALOG_CANCEL = {"sure": (182, 48)}

# CHARACTER INFO, from its title bar's top-left (room_crawler.character_info_at)
CI_REQUEST_TRADE = (254, 136)
CI_NAME = (9, 126, 105, 139)             # the name under the portrait (inside its grey bar)
TAG_TO_BODY = (-1, -43)                  # a name tag's centre -> a point on the character above it (owner: 1199, 514)
BODY_TRIES = (0, 16, -16)   # x offsets tried on the partner's body: another player standing over them takes the click
                            # (swap 13, 2026-10-13: a player standing behind AMWF took all 3 double-clicks)

# The notice, from the top-left of its O/X buttons
NOTICE_ACCEPT, NOTICE_DECLINE = (6, 6), (6, 20)
NOTICE_NAME = (-123, 14, -56, 28)        # its second line: "<name>."
NOTICE_TEXT = (-128, -2, -6, 29)         # both lines, for reading

INVENTORY_TABS = ("use", "deco", "cash") # where our stock is: stat scrolls (Use), NX items (Deco), Cash items; the permit is in
                                         # Cash and never touched


REQUEST_TRIES = 3      # REQUEST TRADE sent at most this often in one request_trade
REQUEST_OPEN_S = 4.0   # the requester's own window shows this soon after the click (at once in every test), else again


class TradeError(Exception):
    pass


# ---------- seeing ----------

def _find(frame, tpl, region=None, thr=MATCH):
    x0, y0 = 0, 0
    if region is not None:
        x0, y0, x1, y1 = region
        frame = frame[y0:y1, x0:x1]
    if frame.shape[0] < tpl.shape[0] or frame.shape[1] < tpl.shape[1]:
        return None
    _, best, _, at = cv2.minMaxLoc(cv2.matchTemplate(frame, tpl, cv2.TM_CCOEFF_NORMED))
    return (x0 + at[0], y0 + at[1]) if best >= thr else None


def trade_window(frame):
    """CANCEL's top-left while a trade window is open, else None (found by CANCEL, or by the mesos row below it)."""
    at = _find(frame, CANCEL_BTN)
    if at is not None:
        return at
    at = _find(frame, MESOS_ROW, thr=0.9)
    return (at[0] - MESOS_ROW_AT[0], at[1] - MESOS_ROW_AT[1]) if at is not None else None


def dialog(frame):
    """(kind, its text's top-left) of the trade box showing ("sure", "success" or "qty"), else (None, None)."""
    for kind, tpl in DIALOGS.items():
        at = _find(frame, tpl, thr=0.9)
        if at is not None:
            return kind, at
    return None, None


def notice(frame):
    """Top-left of a trade request notice's O/X buttons, else None (the bottom of the screen, above the chat bar)."""
    return _find(frame, NOTICE_BUTTONS, region=(400, 450, 1366, 740), thr=0.8)


def _box(a, rect):
    x0, y0, x1, y1 = rect
    return a[0] + x0, a[1] + y0, a[0] + x1, a[1] + y1


def text_mask(frame, rect, thr=170):
    """The white text inside rect (x0, y0, x1, y1, inclusive) as a boolean mask cut to the text, or None."""
    x0, y0, x1, y1 = rect
    m = frame[y0:y1 + 1, x0:x1 + 1].astype(int).min(axis=2) > thr
    ys, xs = np.nonzero(m)
    if not len(xs):
        return None
    return m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def _known(kind, name):
    """The recorded picture of name in kind ("trade", "charinfo", "notice"), or one learned live; None if neither. On the
    Mac its own picture first (<kind>_name_<name>_mac.png): the trade window draws names differently there (Thrifty
    31x10 on Windows, 30x10 on the Mac; 2026-10-16), and the check is pixel for pixel."""
    names = ([f"{kind}_name_{name}{PICTURE_SUFFIX}.png"] if PICTURE_SUFFIX else []) + [f"{kind}_name_{name}.png"]
    for fname in names:
        for d in (T, LEARNED):
            p = os.path.join(d, fname)
            if os.path.exists(p):
                return cv2.imread(p, cv2.IMREAD_GRAYSCALE) > 127
    return None


def same_text(mask, ref, tol=1):
    """True if the two text masks are the same picture (the same size, at most tol pixels different)."""
    return mask is not None and ref is not None and mask.shape == ref.shape and int((mask != ref).sum()) <= tol


def learn(kind, name, mask):
    """Save a name's picture seen live (only after the trade window proved who it was)."""
    if mask is None or _known(kind, name) is not None:
        return
    os.makedirs(LEARNED, exist_ok=True)
    cv2.imwrite(os.path.join(LEARNED, f"{kind}_name_{name}.png"), mask.astype(np.uint8) * 255)


def _norm(s):
    return re.sub(r"[^A-Z0-9]", "", s.upper().replace("VV", "W"))


def _close(text, want):
    """OCR'd text close enough to want (one misread letter): only where an exact check follows (the trade window's
    names), to open the window at all."""
    import difflib
    return text == want or difflib.SequenceMatcher(None, text, want).ratio() >= 0.85


def read_name(frame, rect):
    """OCR of a name (when no picture of it is known): letters and digits only, W for VV."""
    x0, y0, x1, y1 = rect
    return _norm(sr.ocr_text(frame[y0:y1 + 1, x0:x1 + 1]))


def names_on_window(frame, a):
    """(partner's name mask, ours) on the open trade window."""
    return text_mask(frame, _box(a, LABEL_L)), text_mask(frame, _box(a, LABEL_R))


def check_parties(frame, a, partner, me):
    """(True, "") if the open trade window is with partner (left) and we're me (right), both checked against the
    recorded name pictures; else (False, why). Missing pictures fail: we never trade on a guess."""
    left, right = names_on_window(frame, a)
    want_l, want_r = _known("trade", partner), _known("trade", me)
    if want_l is None or want_r is None:
        return False, f"no recorded trade-window picture of {partner if want_l is None else me}"
    if not same_text(left, want_l):
        return False, f"the trade partner isn't {partner}"
    if not same_text(right, want_r):
        return False, f"our side of the trade isn't {me}"
    return True, ""


WINDOW_BOX = (-113, -68, 449, 347)   # the trade window's extent from CANCEL's top-left (x0, y0, x1, y1)
INVENTORY_SIZE = (206, 281)          # the ITEM INVENTORY window from its title bar's top-left (w, h)


def overlaps_window(a, inv):
    """True if the inventory window (title bar's top-left inv) covers any part of the trade window (CANCEL at a).
    (Was: the inventory had to be left of x ~400; the owner moved it, 2026-10-13.)"""
    x0, y0, x1, y1 = _box(a, WINDOW_BOX)
    ix0, iy0 = inv
    ix1, iy1 = ix0 + INVENTORY_SIZE[0], iy0 + INVENTORY_SIZE[1]
    return ix0 < x1 and ix1 > x0 and iy0 < y1 and iy1 > y0


def slot_rect(a, side, k):
    """(x0, y0) of side's ("L" partner, "R" ours) slot k (0-8, left to right, top to bottom)."""
    cols = SLOT_COLS_L if side == "L" else SLOT_COLS_R
    r, c = divmod(k, 3)
    return a[0] + cols[c], a[1] + SLOT_ROWS[r]


FILLED_STD = 12   # an item's icon varies (pixel spread 79-98 measured on desk2); an empty slot is flat (0)


def slot_filled(frame, a, side, k):
    """True if the slot holds an item: its pixels vary (an icon), not one flat colour. Not by the empty slot's colour:
    once a side has pressed TRADE the game shades it, and every empty slot of the partner's side looked filled (desk2's
    live test, swap 5, 2026-10-12 22:18: "9 items on Thrifty's side, 1 expected")."""
    x, y = slot_rect(a, side, k)
    cell = frame[y + 2:y + SLOT_SIZE - 2, x + 2:x + SLOT_SIZE - 2].astype(float)
    return float(cell.std(axis=(0, 1)).max()) > FILLED_STD


def filled(frame, a, side):
    return [k for k in range(9) if slot_filled(frame, a, side, k)]


def mesos_zero(frame, a, side):
    """True if side's mesos box shows just 0."""
    x0, y0, x1, y1 = _box(a, MESOS_L if side == "L" else MESOS_R)
    dark = frame[y0:y1 + 1, x0:x1 + 1].astype(int).max(axis=2) < 110
    ys, xs = np.nonzero(dark)
    if not len(xs):
        return False
    return same_text(dark[ys.min():ys.max() + 1, xs.min():xs.max() + 1], ZERO, tol=0)


def notice_name(frame, at, partner):
    """(is it partner?, what it says) for the notice whose buttons are at `at`: the name's picture against the known
    one (exact), else its OCR (the first line must read "Trade request from")."""
    mask = text_mask(frame, _box(at, NOTICE_NAME), thr=200)
    ref = _known("notice", partner)
    if ref is not None and same_text(mask, ref):
        return True, "picture matches"
    # (a picture that differs isn't enough to decline: read the text too; swap 38, 2026-10-15: Thrifty's own request was
    # declined as "picture differs" with AMWF's cursor over the notice, and the swap failed)
    text = read_name(frame, _box(at, NOTICE_TEXT))
    ok = _close(text, _norm(f"Trade request from {partner}"))
    return ok, (("picture differs, " if ref is not None else "") + f"text {text!r}")


def charinfo_name(frame, ci, partner):
    """(is it partner?, what it says) for the open CHARACTER INFO (title bar at ci)."""
    mask = text_mask(frame, _box(ci, CI_NAME))
    ref = _known("charinfo", partner)
    if ref is not None and same_text(mask, ref):
        return True, "picture matches"
    # (a picture that differs: its text read too, as notice_name; the trade window's exact name check follows. Swap 66,
    # 2026-10-18: the Mac draws AMWF's name 35 px wide, the Windows picture is 33, and AMWF's own CHARACTER INFO was
    # refused 9 times)
    text = read_name(frame, _box(ci, CI_NAME))
    return _close(text, _norm(partner)), ("picture differs, " if ref is not None else "") + f"text {text!r}"


def name_tag_at(frame, name):
    """Centre of name's name tag in the world (its white letters, as store.name_tag), else None."""
    tpl = _known_tag(name)
    if tpl is None:
        return None
    g = ((frame[:700].min(axis=2) > 190).astype(np.uint8) * 255)
    _, best, _, at = cv2.minMaxLoc(cv2.matchTemplate(g, tpl, cv2.TM_CCOEFF_NORMED))
    return (at[0] + tpl.shape[1] // 2, at[1] + tpl.shape[0] // 2) if best >= 0.9 else None


def _known_tag(name):
    """name's name-tag picture: on the Mac its own first (name_tag_<name>_mac.png: Brahma's tag is drawn 41x9 there,
    42x9 on Windows, 2026-10-16), else the shared one; None if neither."""
    for fname in ([f"name_tag_{name}{PICTURE_SUFFIX}.png"] if PICTURE_SUFFIX else []) + [f"name_tag_{name}.png"]:
        p = os.path.join(T, fname)
        if os.path.exists(p):
            return cv2.imread(p, cv2.IMREAD_GRAYSCALE)
    return None


# ---------- doing ----------

def _shot(hwnd, what):
    """A failure's screenshot (captures/<day>/failed/<time>_trade_<what>.png); its path."""
    try:
        p = sr.capture_path("failed", what=f"trade_{what}")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        cv2.imwrite(p, sr.grab(hwnd))
        return p
    except Exception:   # noqa: BLE001
        return None


def wait(hwnd, test, timeout, step=0.25):
    """test(frame) until it returns something truthy (returned with the frame), or (None, last frame) at timeout."""
    end = time.time() + timeout
    while True:
        f = sr.grab(hwnd)
        got = test(f)
        if got:
            return got, f
        if time.time() >= end:
            return None, f
        time.sleep(step)


def park(hwnd):
    store.park(hwnd)   # (the status bar: off every window)


BUTTON_HOVER_S = 1.0   # how long a button gets to light up under the cursor before it's pressed anyway
BUTTON_HOLD_S = 0.25    # the press held this long before it's let go
BUTTON_LIT = 6         # its colour change (a channel's mean, 0-255) that says it's lit (TRADE: 10-25; unlit: 0)


def _click_rel(hwnd, a, off, jitter_x=2, jitter_y=1):
    """Press the button at a + off: the cursor rests on it until the game lights it up (the game has the cursor there:
    the owner's recording 2026-10-12, TRADE turns brighter orange), then the click. With the usual short hover, in a
    crowded, laggy Free Market the press could come before the game had the cursor on the button and did nothing:
    TRADE twice in a row with 9 items in, REQUEST TRADE once (live tests 2026-10-12, swaps 3-8). Measured just left of
    the cursor's point, which its hand doesn't cover; a button too small for that just gets the full rest."""
    import random
    x = a[0] + off[0] + random.randint(-jitter_x, jitter_x)
    y = a[1] + off[1] + random.randint(-jitter_y, jitter_y)
    patch = lambda f: f[y - 2:y + 3, max(0, x - 20):max(1, x - 3)].reshape(-1, 3).astype(float).mean(axis=0)
    before = patch(sr.grab(hwnd))
    left, top, _, _ = sr.client_rect(hwnd)
    sr.move_mouse(left + x, top + y)
    end = time.time() + BUTTON_HOVER_S
    while time.time() < end:
        time.sleep(0.1)
        if float(np.abs(patch(sr.grab(hwnd)) - before).max()) >= BUTTON_LIT:
            break
    # (pressed and let go deliberately, the cursor still on it: the owner, 2026-10-13, "you have to click and let go at
    # the trade button for it to register better")
    sr.require_game_in_front()
    sr.gio.mouse_down()
    time.sleep(BUTTON_HOLD_S * random.uniform(0.9, 1.3))   # (not the same hold every press)
    sr.gio.mouse_up()
    time.sleep(random.uniform(0.08, 0.15))


def cancel(hwnd, log=print):
    """Close a trade window that's open (its CANCEL, then Esc), and any of its boxes. True if none is left."""
    for _ in range(5):
        f = sr.grab(hwnd)
        kind, at = dialog(f)
        if kind in DIALOG_CANCEL:
            _click_rel(hwnd, at, DIALOG_CANCEL[kind], jitter_x=2, jitter_y=1)
            time.sleep(0.4)
            continue
        if kind is not None:
            sr.press_key("esc")
            time.sleep(0.4)
            continue
        if rc.popup_ok_button(f) is not None:
            # (a game message over everything, e.g. the trade cancelled, or an item that can't be traded: it first,
            # a click on CANCEL under it doesn't take; review T6)
            sr.press_key("esc")
            time.sleep(0.4)
            continue
        a = trade_window(f)
        if a is None:
            return True
        _click_rel(hwnd, a, CANCEL_CENTRE, jitter_x=3, jitter_y=1)
        time.sleep(0.6)
    ok = trade_window(sr.grab(hwnd)) is None
    if not ok:
        log("    the trade window won't close")
    return ok


def verify_window(hwnd, partner, me, my_side_empty=False, partner_side_empty=False):
    """(anchor, frame) of the open trade window, checked: partner and us by name, both mesos boxes 0, and the sides
    empty where asked. Raises TradeError otherwise (the caller cancels)."""
    park(hwnd)
    time.sleep(0.15)
    f = sr.grab(hwnd)
    a = trade_window(f)
    if a is None:
        raise TradeError("no trade window")
    if dialog(f)[0] is not None:   # (a box over the window hides the slots: under it they all read filled; review T2)
        raise TradeError(f"a {dialog(f)[0]!r} box is over the trade window")
    ok, why = check_parties(f, a, partner, me)
    if not ok:
        _shot(hwnd, "wrong_party")
        raise TradeError(why)
    if not (mesos_zero(f, a, "L") and mesos_zero(f, a, "R")):
        _shot(hwnd, "mesos_not_zero")
        raise TradeError("a mesos box isn't 0")
    if my_side_empty and filled(f, a, "R"):
        raise TradeError("our side of the trade isn't empty")
    if partner_side_empty and filled(f, a, "L"):
        raise TradeError("the partner's side of the trade isn't empty")
    return a, f


_PARTIES = ("", "")   # (partner, me) of the last press_trade: wait_success re-checks them before a second OK


def press_trade(hwnd, partner, me, log=print):
    """TRADE, then OK on "Are you sure you want to trade?", the names checked before each. Raises TradeError."""
    global _PARTIES
    _PARTIES = (partner, me)
    for attempt in range(2):
        a, _ = verify_window(hwnd, partner, me)
        _click_rel(hwnd, a, TRADE_BTN, jitter_x=4, jitter_y=1)
        park(hwnd)   # (the cursor left on TRADE covers CANCEL, the window's anchor, and the box covers the mesos row
                     # under it: no window found, "names changed before OK" (desk1's live test 2026-10-12 21:59))
        got, f = wait(hwnd, lambda fr: dialog(fr)[0] == "sure" and dialog(fr), 3.0)
        if got:
            break
        # (desk1's live test, swap 6, 2026-10-12 22:24: a TRADE click that didn't take, the button enabled 4 s later:
        # pressed once more, the names checked again first)
        _shot(hwnd, "no_sure_box")
        log("    TRADE didn't ask \"Are you sure you want to trade?\"" + (": pressed once more" if not attempt else ""))
    else:
        raise TradeError("TRADE didn't ask \"Are you sure you want to trade?\"")
    _, at = got
    # (the window is still drawn behind the box: the names once more right before the OK)
    a2 = trade_window(f)
    if a2 is None or not check_parties(f, a2, partner, me)[0]:
        _shot(hwnd, "names_before_ok")
        _click_rel(hwnd, at, DIALOG_CANCEL["sure"], jitter_x=2, jitter_y=1)
        raise TradeError("the trade window's names changed before OK")
    _click_rel(hwnd, at, DIALOG_OK["sure"], jitter_x=2, jitter_y=1)
    park(hwnd)   # (off the boxes: wait_success reads the next one)
    log("    TRADE pressed and confirmed")


def wait_success(hwnd, timeout, log=print, abort=None):
    """Wait for "Trade successful." and press its OK; True. False at timeout, when the trade window is gone without
    that box (the partner cancelled), or when abort() says so (the partner is redoing the round)."""
    end, gone, sure_since = time.time() + timeout, 0, None
    while True:
        f = sr.grab(hwnd)
        kind, at = dialog(f)
        if kind == "success":
            break
        if kind == "sure":
            # ("Are you sure" still up: its OK didn't take; once more, the names checked again first; review T11)
            sure_since = sure_since or time.time()
            a2 = trade_window(f)
            if time.time() - sure_since > 4 and a2 is not None and check_parties(f, a2, *_PARTIES)[0]:
                log("    the \"Are you sure\" box is still up: its OK once more")
                _click_rel(hwnd, at, DIALOG_OK["sure"], jitter_x=2, jitter_y=1)
                park(hwnd)
                sure_since = None
        else:
            sure_since = None
        gone = gone + 1 if trade_window(f) is None and kind is None else 0
        if gone >= 4:   # (~1.2 s without the window or a box: cancelled)
            log("    the trade window closed without \"Trade successful\"")
            return False
        if time.time() >= end or (abort is not None and abort()):
            return False
        time.sleep(0.3)
    _click_rel(hwnd, at, DIALOG_OK["success"], jitter_x=2, jitter_y=1)
    time.sleep(0.5)
    if dialog(sr.grab(hwnd))[0] == "success":
        sr.press_key("enter")
        time.sleep(0.3)
    log("    trade successful")
    return True


# ---------- the receiver ----------

def open_partner_info(hwnd, partner, spot_hint, log=print):
    """Open the partner's CHARACTER INFO (double-click on them) and check its name; its title bar's top-left. spot_hint:
    where they stand on screen if their name tag isn't found. Raises TradeError."""
    f = sr.grab(hwnd)
    ci = rc.character_info_at(f)
    if ci is not None:
        ok, said = charinfo_name(f, ci, partner)
        if ok:
            return ci
        rc.close_character_info(hwnd)   # (someone else's)
        time.sleep(0.3)
        f = sr.grab(hwnd)
    tag = name_tag_at(f, partner)
    if tag is None and spot_hint is None:   # (no picture of where they stand: never a click on a guess)
        raise TradeError(f"{partner}'s name tag isn't seen")
    x, y = (tag[0] + TAG_TO_BODY[0], tag[1] + TAG_TO_BODY[1]) if tag else spot_hint
    for dx in BODY_TRIES:
        log(f"    double-click on {partner} at ({x + dx}, {y})"
            + ("" if tag else " (their name tag not seen: where they stand)"))
        sr.click(hwnd, x + dx, y, double=True, jitter_x=2, jitter_y=2)
        got, f = wait(hwnd, rc.character_info_at, 3.0)
        if not got:
            _shot(hwnd, "no_charinfo")
            raise TradeError(f"double-clicking {partner} didn't open their CHARACTER INFO")
        ok, said = charinfo_name(f, got, partner)
        if ok:
            return got
        _shot(hwnd, "charinfo_name")
        rc.close_character_info(hwnd)
        log(f"      someone else's CHARACTER INFO ({said}): another player over {partner}?")
        time.sleep(0.3)
    raise TradeError(f"the CHARACTER INFO opened isn't {partner}'s ({said})")


def request_trade(hwnd, partner, me, spot_hint, timeout=30.0, log=print):
    """Request a trade with partner (CHARACTER INFO -> REQUEST TRADE) and wait for the trade window, checked (the
    partner's side and ours empty). Returns its anchor. Raises TradeError."""
    # The requester's own window opens at once (before the partner accepts: the partner's half blank), so no window a
    # few seconds after the click means the request never went out (desk2's live test, swap 3, 2026-10-12 21:59: the
    # second REQUEST TRADE, after the partner cancelled round 1, opened nothing on AMWF's side and Thrifty never got a
    # request): CHARACTER INFO opened again and the request sent again, up to REQUEST_TRIES times.
    end = time.time() + timeout
    for attempt in range(REQUEST_TRIES):
        ci = open_partner_info(hwnd, partner, spot_hint, log)
        ci_mask = text_mask(sr.grab(hwnd), _box(ci, CI_NAME))
        _click_rel(hwnd, ci, CI_REQUEST_TRADE, jitter_x=4, jitter_y=1)
        log(f"    REQUEST TRADE sent to {partner}" + (f" (try {attempt + 1})" if attempt else ""))
        park(hwnd)
        got, f = wait(hwnd, trade_window, min(REQUEST_OPEN_S, max(0.5, end - time.time())), step=0.3)
        if got:
            break
        _shot(hwnd, f"request_not_taken_{attempt + 1}")
        log(f"    no trade window {REQUEST_OPEN_S:.0f} s after REQUEST TRADE: the request didn't go out")
        if rc.popup_ok_button(f) is not None:   # (a game message over it, e.g. the last trade cancelled: Esc)
            sr.press_key("esc")
            time.sleep(0.4)
        rc.close_character_info(hwnd)   # (opened again by the next try)
        time.sleep(0.6)
        if time.time() >= end:
            break
    else:
        got = None
    if not got:
        _shot(hwnd, "no_window")
        raise TradeError(f"no trade window with {partner} after {REQUEST_TRIES} requests")
    # The window opens on our side at once; the partner's half (portrait, name) stays blank until they accept (desk2's
    # live test, 2026-10-12 21:54: checked at once, "the trade partner isn't Thrifty" twice, its name bar empty). Their
    # name first, then the full check as before.
    def partner_named(fr):
        aa = trade_window(fr)
        return aa is not None and text_mask(fr, _box(aa, LABEL_L)) is not None

    named, f = wait(hwnd, partner_named, timeout, step=0.3)
    if not named:
        _shot(hwnd, "partner_never_joined")
        raise TradeError(f"{partner} didn't join the trade within {timeout:.0f} s")
    time.sleep(0.3)   # (drawn completely)
    a, f = verify_window(hwnd, partner, me, my_side_empty=True)
    learn("charinfo", partner, ci_mask)
    return a


# ---------- the giver ----------

def accept_request(hwnd, partner, me, timeout, log=print, abort=None):
    """Wait for partner's trade request and accept it (O); anyone else's is declined (X). The trade window's anchor,
    checked (both sides empty). Raises TradeError at timeout, when abort() says so (the swap is over), or on a wrong
    window."""
    end = time.time() + timeout
    while time.time() < end:
        got, f = wait(hwnd, lambda fr: notice(fr) or (abort is not None and abort() and "abort"),
                      max(0.5, end - time.time()), step=0.4)
        if got == "abort":
            _shot(hwnd, "no_request")   # (what was on the screen: a notice not seen? desk1's live test 21:59)
            raise TradeError("the swap isn't open any more")
        if not got:
            break
        park(hwnd)   # (the cursor off the notice before it's read: hovering it changes how it looks; owner, swap 38)
        time.sleep(1.0)   # (it fades in for ~1 s: read and click it fully drawn)
        f = sr.grab(hwnd)
        at = notice(f)
        if at is None:
            continue
        ok, said = notice_name(f, at, partner)
        if not ok:
            log(f"    a trade request not from {partner} ({said}): declined")
            _click_rel(hwnd, at, NOTICE_DECLINE, jitter_x=1, jitter_y=1)
            park(hwnd)   # (not left where the next notice comes up)
            time.sleep(1.0)
            continue
        mask = text_mask(f, _box(at, NOTICE_NAME), thr=200)
        _click_rel(hwnd, at, NOTICE_ACCEPT, jitter_x=1, jitter_y=1)
        log(f"    {partner}'s trade request accepted")
        got, f = wait(hwnd, trade_window, 5.0, step=0.3)
        if not got:
            # (a stale notice: an earlier request the partner already gave up on stays on screen, and accepting it opens
            # nothing; 2026-10-16 Brahma test: accepted at once, the fresh request came later): cleared, wait on
            _shot(hwnd, "no_window_after_accept")
            f = sr.grab(hwnd)
            at = notice(f)
            if at is not None:
                _click_rel(hwnd, at, NOTICE_DECLINE, jitter_x=1, jitter_y=1)
            park(hwnd)
            log(f"    accepting it opened no trade window (an old request): waiting for a fresh one from {partner}")
            time.sleep(1.0)
            continue
        a, f = verify_window(hwnd, partner, me, my_side_empty=True, partner_side_empty=True)
        learn("notice", partner, mask)
        return a
    _shot(hwnd, "no_request")
    raise TradeError(f"no trade request from {partner} within {timeout:.0f} s")


def put_item(hwnd, inv, tab, slot, a, k, log=print):
    """Move the item in inventory tab `tab` slot `slot` (the inventory's anchor inv) into our trade slot k (whole
    stack: the "How many" box comes with it typed in: Enter). True when the inventory slot is empty and the trade slot
    filled. One retry; False if it didn't go (the item put back). The trade window must still be there before the item
    is picked up, before it's dropped and in the check after: with the window gone, the drop click would land on the
    map with the item held, and the empty map read as a filled slot (review T1, 2026-10-12)."""
    def window_there():
        return trade_window(sr.grab(hwnd)) == a

    for attempt in range(2):
        store.click_tab(hwnd, inv, tab)
        x, y = store.slot_xy(inv, slot)
        f = sr.grab(hwnd)
        if trade_window(f) != a:
            log("    the trade window is gone: nothing more goes in")
            return False
        if not store.occupied(f, inv, slot):
            log(f"    {tab} slot {slot} is empty already")
            return False
        sr.click(hwnd, x + store.SLOT_SIZE // 2, y + store.SLOT_SIZE // 2, jitter_x=3, jitter_y=3)
        time.sleep(0.25)
        if not window_there():
            sr.click(hwnd, x + store.SLOT_SIZE // 2, y + store.SLOT_SIZE // 2, jitter_x=2, jitter_y=2)   # (back)
            log("    the trade window closed with the item picked up: put back")
            return False
        tx, ty = slot_rect(a, "R", k)
        sr.click(hwnd, tx + SLOT_SIZE // 2, ty + SLOT_SIZE // 2, jitter_x=3, jitter_y=3)
        park(hwnd)   # (the cursor and the item it drags, left on the trade slot, made it look filled before the "How
                     # many" box came: no Enter (desk1's live test 2026-10-12 21:58, try 1). Off them, then read)
        got, f = wait(hwnd, lambda fr: dialog(fr)[0] == "qty" or slot_filled(fr, a, "R", k), 1.5, step=0.15)
        if got and dialog(f)[0] == "qty":
            sr.press_key("enter")   # (the whole stack: typed in already)
            time.sleep(0.5)
        time.sleep(0.2)
        f = sr.grab(hwnd)
        if trade_window(f) == a and dialog(f)[0] is None and slot_filled(f, a, "R", k) and                 not store.occupied(f, inv, slot):
            return True
        log(f"    {tab} slot {slot} didn't go into trade slot {k + 1} (try {attempt + 1})")
        _shot(hwnd, f"put_{tab}_{slot}")
        if dialog(f)[0] is not None:
            sr.press_key("esc")
            time.sleep(0.4)
        # (still on the cursor: put it back where it was)
        if not store.occupied(sr.grab(hwnd), inv, slot):
            sr.click(hwnd, x + store.SLOT_SIZE // 2, y + store.SLOT_SIZE // 2, jitter_x=2, jitter_y=2)
            time.sleep(0.4)
        if trade_window(sr.grab(hwnd)) != a:
            return False
    return False
