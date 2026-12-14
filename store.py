"""Our store (owner, 2026-10-11 night; research/automation/STORE_SETUP.md): read what the hosting account holds, choose
what goes into the store and at what price, fill the store and open it.

Stage 1 (this file so far): reading the ITEM INVENTORY. Its window is found by its title bar
(templates/inventory_title.png); its tabs and slots sit at fixed offsets from there (measured on the owner's
recording, 2026-10-11: 5 columns x 6 rows shown, 31 x 31 slots 36 px apart sideways and 34 down). Each occupied slot:
its count (the digits on the icon, shop_reader.read_quantity) and its item, from its hover tooltip's title (OCR)
matched to the items we trade (trade_items.py); a name that isn't clearly one item is left unknown (never guessed:
a wrong name would be priced as another item).
"""
import difflib
import json
from datetime import datetime
import os
import random
import re
import threading
import time

from collections import Counter

import cv2
import numpy as np

import buy_rule
import list_rule
import shop_reader as sr
import trade_items
import room_space
import spot_model

INVENTORY_TITLE = cv2.imread(os.path.join(sr.ROOT, "templates", "inventory_title.png"))
TITLE_MIN_MATCH = 0.85
TAB_NO = {"equip": 1, "use": 2, "setup": 3, "etc": 4, "cash": 5, "deco": 6}   # (the game's own tab numbers: packets)
TABS = {"equip": (16, 30), "use": (50, 30), "setup": (82, 30), "etc": (116, 30), "cash": (149, 30), "deco": (181, 30)}
SLOT0 = (4, 47)            # the first slot's top-left, from the title bar's top-left
SLOT_PITCH = (36, 34)
SLOT_SIZE = 31
COLS, ROWS = 5, 6
EMPTY_BGR = np.array((213, 222, 225))   # an empty slot's flat grey
QTY_FROM_SLOT = (-6, -7)   # the slot's top-left inside the "row" image read_quantity expects
NAME_MIN = 0.80            # a tooltip title (OCR) this close to one traded name is that item...
NAME_MARGIN = 0.06         # ...when no other traded name comes within this
TOOLTIP_WAIT_S = 1.5


FEE = 0.03            # the market's fee on a sale (profit only)
SELL_DISCOUNT = 0.06  # our price: fair less this (owner, 2026-10-12, later: 6%, the traded items' location premium;
                      # was 10%, before that 3%). The buy rule counts the same price: the feed's mesos_filter loc
                      # (research/optimize/mesos_filter.py P["loc"] = 1 - this)


# Where our store stands prices it (owner, 2026-10-13: "save this table and use it for store pricing. when we sell"):
# NX and stat scrolls sell at fair x this factor by channel and room (research/location/smooth_location_grid.py: their
# sales vs fair, the channel effect smoothed; channel 1 room 1 x1.23, channels 6-18 rooms 4-11 x0.93-0.97).
LOCATION_FACTORS = os.path.join(sr.ROOT, "research", "location", "store_location_factors.json")
STORE_LOCATION = os.path.join(sr.ROOT, "logs", "store_location.json")   # {channel, room, how, at} of our store
_FACTORS = []


def location_factor(where=None):
    """fair x this is our price: the table's factor for where (channel, room), or for where our store stands
    (store_location), or 1 - SELL_DISCOUNT when that isn't known."""
    where = where or store_location()
    if where is not None:
        if not _FACTORS:
            try:
                _FACTORS.append(json.load(open(LOCATION_FACTORS, encoding="utf-8"))["factor"])
            except (OSError, ValueError, KeyError):
                _FACTORS.append({})
        f = _FACTORS[0].get(str(where[0]), {}).get(str(where[1]))
        if f:
            return float(f)
    return 1 - SELL_DISCOUNT


def store_location():
    """(channel, room) where our store stands (set_store_location), or None if not known."""
    try:
        d = json.load(open(STORE_LOCATION, encoding="utf-8"))
        return (int(d["channel"]), int(d["room"])) if d.get("channel") and d.get("room") else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def set_store_location(channel, room, how, log=print):
    """Record where our store stands (channel or room None: not known, so priced at fair x (1 - SELL_DISCOUNT))."""
    rec = {"channel": channel, "room": room, "how": how, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    with open(STORE_LOCATION, "w", encoding="utf-8") as fh:
        json.dump(rec, fh)
    where = (channel, room) if channel and room else None
    log("  store location: " + (f"channel {channel} room {room} ({how})" if where else f"not known ({how})")
        + ": prices at fair, rounded down (OWNER_DECISIONS 52)")


LIST_EXTRA = {"NX": 0.05, "scroll": 0.05}   # (owner, 2026-10-17: "a 5% discount for NX and Scrolls not the 3 and 6%. just
#   bucketed one discount"; was NX 0.06, scroll 0.03) an extra discount below fair x location factor, by kind (owner,
# 2026-10-16: "implement nx 6% and scrolls 3% listing discount": selling faster frees account-hours for buying; NX sell
# ~2x faster at 6% off, scrolls ~1.2x at 3%: the model's best, about +10% profit per hour with the measured store downtime)


def kind_of(item_id):
    """ "scroll" for a stat scroll's id, "NX" for anything else we list (NX pieces, the palette coupon), None if unknown."""
    import trade_items
    if item_id is None:
        return None
    lo, hi = trade_items.STAT_SCROLL_IDS
    return "scroll" if lo <= int(item_id) <= hi else "NX"


def _live_factors():
    """The feed's factors (buyer.live_factors), or None (no feed, or a feed without them: LIST_EXTRA as before)."""
    try:
        import buyer
        return buyer.live_factors()
    except Exception:   # noqa: BLE001  (pricing never fails on this)
        return None


def sell_price(fair, where=None, item_id=None, kind=None):
    """Our store's price: fair, rounded down to three leading digits followed by 9s (owner, 2026-12-07: "i want to set no
    discount so sell is just based on fair rounded down"; 2.5% under fair from 2026-12-03, 2% earlier that day, 1% from
    2026-12-01, 2% from 2026-11-25;
    2026-11-27: "right now we do 2 digits before 9s. i want 3 now"): buy_rule.store_price(fair, buy_rule.LIST_AT).
    44,444 -> 44,399; 2,903 -> 2,899; 32,392,993 -> 32,299,999; 18,186 -> 18,099; 999 -> 999; under
    1,000 the whole mesos. Was 2 leading digits 2026-11-25 23:4x to 11-27, 3 before that. Why 2%, for every kind of item: research/sell_price/README.md (sale speed is flat under fair and collapses over
    it; a price right at fair sits on the edge). Was (2026-11-25, earlier) the first two digits of fair then 9s; before
    that fair rounded down to the nearest ...999, three leading digits at fair (OWNER_DECISIONS 52), fair x the room's
    location factor x (1 - LIST_EXTRA). where / item_id / kind: don't change it."""
    return buy_rule.store_price(fair, buy_rule.LIST_AT)


def find_inventory(frame):
    """Top-left (x, y) of the ITEM INVENTORY window's title bar, or None."""
    res = cv2.matchTemplate(frame, INVENTORY_TITLE, cv2.TM_CCOEFF_NORMED)
    _, best, _, at = cv2.minMaxLoc(res)
    return at if best >= TITLE_MIN_MATCH else None


INVENTORY_HOME = (185, 175)   # where the ITEM INVENTORY window is kept (its title bar's top-left): left of the store and
                              # trade windows, so its tooltips open over those still windows (fewer cut short by players
                              # walking behind them), never covering the trade window or the minimap (owner, 2026-10-13:
                              # "if inventory isn't at the correct location, you just move it there")


def _store_window_up(frame):
    """A store window is up (ours being set up, or a visitor's): a text field in it may have the keys, so no letter
    key is pressed then (2026-10-16, Brahma's first store on the Mac: the inventory's I went into the new store's
    title, 'iiii')."""
    return sr.find_anchor(frame) is not None


def ensure_open(hwnd):
    """The inventory's anchor, opening it with I if it isn't open and moving it to INVENTORY_HOME if it's elsewhere;
    None if it won't open (or a store window is up: no I pressed then)."""
    for _ in range(2):
        f = sr.grab(hwnd)
        a = find_inventory(f)
        if a is not None:
            return _to_home(hwnd, a)
        if _store_window_up(f):
            return None
        sr.press_key("i")
        time.sleep(0.5)
    a = find_inventory(sr.grab(hwnd))
    return _to_home(hwnd, a) if a is not None else None


def _to_home(hwnd, a):
    """Drag the inventory by its title bar to INVENTORY_HOME if it isn't there; its anchor (where it is if it won't move:
    nothing else depends on the spot)."""
    for _ in range(2):
        if abs(a[0] - INVENTORY_HOME[0]) <= 3 and abs(a[1] - INVENTORY_HOME[1]) <= 3:
            return a
        left, top, _, _ = sr.client_rect(hwnd)
        gx, gy = a[0] + 70, a[1] + 7   # (on the title's text, off its buttons)
        sr.move_mouse(left + gx, top + gy)
        time.sleep(random.uniform(0.2, 0.35))   # (the drag's waits: the same four times every drag until 2026-11-25)
        sr.require_game_in_front()
        sr.gio.mouse_down()
        time.sleep(random.uniform(0.12, 0.22))
        sr.move_mouse(left + gx + INVENTORY_HOME[0] - a[0], top + gy + INVENTORY_HOME[1] - a[1])
        time.sleep(random.uniform(0.17, 0.3))
        sr.gio.mouse_up()
        time.sleep(random.uniform(0.25, 0.4))
        sr.move_mouse(left + gx + INVENTORY_HOME[0] - a[0] + random.randint(-20, 20),   # (just above the title bar it
                      top + gy + INVENTORY_HOME[1] - a[1] - random.randint(25, 40))     #  covered, not the bottom bar)
        time.sleep(0.2)
        b = find_inventory(sr.grab(hwnd))
        if b is None:
            return a
        a = b
    return a


def close_inventory(hwnd):
    """Close the inventory if it's open (I; owner, 2026-10-11 night: don't leave it open), checked: once more if the key
    didn't take (2026-10-12 swap tests on desk2: it stayed open through the receive, a press lost)."""
    for _ in range(2):
        f = sr.grab(hwnd)
        if find_inventory(f) is None:
            return True
        if _store_window_up(f):
            return False   # (left open: an I now would be typed into the store window's text field)
        sr.press_key("i")
        end = time.time() + 0.4   # (looked for at once, not after a fixed 0.3 s: owner, 2026-11-28, faster to the portal)
        while time.time() < end:
            time.sleep(0.03)
            if find_inventory(sr.grab(hwnd)) is None:
                return True
    return False


def click_tab(hwnd, anchor, tab):
    if LAST_TAB[0] is not None and LAST_TAB[0] != tab:
        TAB_ROWS[LAST_TAB[0]] = TAB_ROW[0]   # (the tab left: the game keeps its scroll, mostly; wheel_to_top's first flick)
    dx, dy = TABS[tab]
    sr.click(hwnd, anchor[0] + dx, anchor[1] + dy, jitter_x=TAB_JITTER[0], jitter_y=TAB_JITTER[1])
    LAST_TAB[0] = tab   # (any tab clicked, the permit's Cash tab too: the next listing's tab clicked again if another)
    TAB_ROW[0] = 0   # (a tab clicked opens at its top: :8, 2026-12-03, Deco scrolled 2 rows, Use, Deco again; not always:
                     #  2026-12-06 one row down, so a listing wheels it to the top too)
    time.sleep(0.3)


BAR_POINT = (190, 120)   # (from the inventory's anchor) on the tab's scrollbar: the wheel turns the tab only with the
                         # cursor there, a row a notch (:8's Deco tab, 2026-12-03; over the slots it did nothing)
TAB_ROW = [0]   # the shown tab's first row as scrolled here (0: its top)


def wheel_rows(hwnd, anchor, n):
    """The tab shown n rows down (up if n < 0): the cursor on its scrollbar, the notches in one burst."""
    left, top, _, _ = sr.client_rect(hwnd)
    sr.move_mouse(left + anchor[0] + BAR_POINT[0], top + anchor[1] + BAR_POINT[1] + random.randint(-15, 15))
    time.sleep(0.25)
    (sr.gio.wheel_down if n > 0 else sr.gio.wheel_up)(abs(n))
    time.sleep(0.3)


def show_slot(hwnd, anchor, slot):
    """slot's place on the page shown, the tab scrolled to it: past the first page (COLS x ROWS) its row becomes the
    page's last (owner, 2026-12-03: Brahma holds over 30 NX in the Deco tab, "make sure that is part of the
    functionalities of the listing logic instead of being just stuck on the first page"). Not looked at after the
    scroll (owner: "you shouldn't need to do that given that you have packet data of where items are"): the client's
    own message at OK names the tab and slot that went in (_add_listing), and the store's list is checked at the end."""
    want = max(0, slot // COLS - (ROWS - 1))
    if want != TAB_ROW[0]:
        wheel_rows(hwnd, anchor, want - TAB_ROW[0])
        TAB_ROW[0] = want
    return slot - want * COLS


TAB_TOP_NOTCHES = 15   # wheel notches up: more than a tab's rows below the first page (till 2026-12-12: no longer, below)
TAB_ROWS = {}          # {tab: its row as last left here} (click_tab; forgotten after a missed listing: add_listing)
TOP_MARGIN = (4, 7)    # notches over the rows a tab was left down: wheel_to_top's first flick
TOP_FLICK = (10, 16)   # a flick's notches when how far down isn't known, or after a look that saw it short of the top
TOP_NUDGE = (3, 5)     # one more short flick when the look ended it (a row or three down a long tab reads as the top)
TOP_MAX_NOTCHES = 80   # past every row of a 300-slot tab (Counterfeits' Deco tab: 161 items, 2026-12-12)


def wheel_to_top(hwnd, anchor, rows=None):
    """The shown tab back to its first rows, looked at (owner, 2026-12-12: Counterfeits' NX not listed; "ok im ok with the
    fix now the only consideraiton is the scrolling in put has to be humanized. fast but humanized"): the cursor glides
    onto its scrollbar (BAR_POINT, its place varied), then flicks of the wheel up as a person's: the first as far as the
    tab was left down (rows, TAB_ROWS) and a few more, or TOP_FLICK when that isn't known; after each a glance at the
    scrollbar (tab_at_top) and, short of the top, another flick, its notches varied, up to TOP_MAX_NOTCHES; ended by a
    glance rather than by the rows known, a short nudge more. Each flick a burst (game_io: a notch 0.05-0.09 s after the
    last), the next not sooner than game_io's gap between bursts (WHEEL_MIN_GAP_S 1.2 s: a notch sooner was lost under
    Wine). Off Wine (no glance): the rows known and a few more, or TOP_MAX_NOTCHES. Until 2026-12-12 one burst of
    TAB_TOP_NOTCHES up, never looked at: Counterfeits' Deco tab of 150+ NX, left 23 rows down by its listings, stayed 8
    down while TAB_ROW said 0, and every NX pick 04:23-05:21 missed (its store opened with 9 of 18)."""
    left, top, _, _ = sr.client_rect(hwnd)
    sr.move_mouse(left + anchor[0] + BAR_POINT[0] + random.randint(-2, 2),
                  top + anchor[1] + BAR_POINT[1] + random.randint(-15, 15))
    time.sleep(random.uniform(0.12, 0.25))
    known = rows is not None
    n, done, flicks = (rows + random.randint(*TOP_MARGIN)) if known else random.randint(*TOP_FLICK), 0, 0
    while done < TOP_MAX_NOTCHES:
        n = min(n, TOP_MAX_NOTCHES - done)
        sr.gio.wheel_up(n)
        done, flicks = done + n, flicks + 1
        if not sr.gio.WINE:
            if known:
                break
        else:
            time.sleep(random.uniform(0.08, 0.2))   # (the glance)
            if tab_at_top(hwnd, anchor):
                if flicks > 1 or not known:
                    sr.gio.wheel_up(random.randint(*TOP_NUDGE))
                break
        n = random.randint(*TOP_FLICK)
    TAB_ROW[0] = 0
    time.sleep(random.uniform(0.15, 0.3))


def tab_to_top(hwnd, anchor):
    """Scroll the open tab to its first rows (the wheel over its slots): a tab left scrolled down hid the permit's row
    (owner, 2026-10-12 01:08: "the tab was scrolled to the bottom so you had to scroll up to find it")."""
    if TAB_ROW[0]:   # (scrolled down here: that far back up and looked at, wheel_to_top)
        wheel_to_top(hwnd, anchor, TAB_ROW[0])
        return
    if sr.gio.WINE and tab_at_top(hwnd, anchor):
        return   # (at its top already: no move over the slots, no wheel; owner, 2026-11-27: "useless ... moving mouse")
    wheel_to_top(hwnd, anchor)   # (until 2026-12-12 a notch at a time, 15 at most, each 1.2 s apart)


THUMB_AT_TOP = (190, 64)   # (from the inventory's anchor) the scrollbar's blue thumb when the tab shows its first rows
UP_ARROW = (190, 50)       # the scrollbar's up arrow: grey when the tab has nothing to scroll (one page)


def tab_at_top(hwnd, anchor):
    """The open tab shows its first rows: its scrollbar's thumb right under the up arrow, or the scrollbar greyed out
    (Brahma's probe, 2026-10-16: Cash and Deco tabs at the top, blue thumb at THUMB_AT_TOP; the one-page Use tab, a grey
    arrow and no thumb)."""
    f = sr.grab(hwnd).astype(int)

    def bgr(p):
        x, y = anchor[0] + p[0], anchor[1] + p[1]
        return f[y - 1:y + 2, x - 1:x + 2].reshape(-1, 3).mean(axis=0)
    b, _, r = bgr(THUMB_AT_TOP)
    if b - r > 40:
        return True
    b, _, r = bgr(UP_ARROW)
    return abs(b - r) < 10


def slot_xy(anchor, i):
    """Top-left of slot i (0 = top-left, left to right then down) of the shown page."""
    r, c = divmod(i, COLS)
    return anchor[0] + SLOT0[0] + c * SLOT_PITCH[0], anchor[1] + SLOT0[1] + r * SLOT_PITCH[1]


def occupied(frame, anchor, i):
    x, y = slot_xy(anchor, i)
    cell = frame[y:y + SLOT_SIZE, x:x + SLOT_SIZE].astype(int)
    return (np.abs(cell - EMPTY_BGR).max(axis=2) < 14).mean() < 0.7


def slot_count(frame, anchor, i):
    x, y = slot_xy(anchor, i)
    row = frame[y + QTY_FROM_SLOT[1]:y + QTY_FROM_SLOT[1] + 45, x + QTY_FROM_SLOT[0]:x + QTY_FROM_SLOT[0] + 65]
    return sr.read_quantity(row) or 1   # (no digits drawn: a single item)


_traded_names = {}


_traded_name_ids = {}
_traded_names_stamp = [None]   # the buy log's mtime traded_names was worked out at


def traded_name_ids():
    """{name: [item_id, ...]} of the items we trade (the owner's Etc items too, 2026-11-30): 56 traded NX names belong
    to two items each (2026-10-12)."""
    if not _traded_name_ids:
        import sqlite3
        import trade_items
        db = sqlite3.connect(f"file:{sr.DB_PATH}?mode=ro", uri=True)
        ids = trade_items.tradeable_ids(db, etc=True)
        for iid, name in db.execute("SELECT item_id, name FROM game_items ORDER BY item_id"):
            if iid in ids:
                _traded_name_ids.setdefault(name, []).append(iid)
    return _traded_name_ids


def traded_names():
    """{name: item_id} of the items we trade. A name two items share: the one this PC bought if it bought exactly one
    of them, else None (not identified: an alert where it matters) - it took the first id before, and with it that
    item's cost and fair (review T9, 2026-10-12). Worked out again whenever the buy log changes: a swap writes the items
    it brings into it, and a name's id resolved before that stayed unknown (swap 10, 2026-10-13: White Jeans, two ids,
    "not identified" on Thrifty right after receiving it)."""
    try:
        import store_policy
        stamp = os.path.getmtime(store_policy.BUY_LOG)
    except (OSError, ImportError):
        stamp = None
    if _traded_names and _traded_names_stamp[0] != stamp:
        _traded_names.clear()
    _traded_names_stamp[0] = stamp
    if not _traded_names:
        bought = None
        for name, ids in traded_name_ids().items():
            if len(ids) == 1:
                _traded_names[name] = ids[0]
                continue
            if bought is None:
                try:
                    import store_policy
                    bought = set(store_policy.costs())
                except Exception:   # noqa: BLE001
                    bought = set()
            ours = [i for i in ids if i in bought]
            _traded_names[name] = ours[0] if len(ours) == 1 else None
    return _traded_names


CASE_MARGIN = 0.03


def match_name(title, tooltip_text=""):
    """(name, why): the traded item a tooltip shows, or (None, why not). By its title (OCR); when two names are about
    as close (one word apart: DEF / DEX, Lesser / Greater), the tooltip's other text must contain the word that tells
    them apart."""
    norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    t = norm(title)
    if not t:
        return None, "no title read"
    scored = sorted(((difflib.SequenceMatcher(None, t, norm(n)).ratio(), n) for n in traded_names()), reverse=True)
    best, name = scored[0]
    if best < NAME_MIN:
        return None, f"title {title!r} isn't a traded item (closest {name!r} {best:.2f})"
    close = [n for s, n in scored if s >= best - NAME_MARGIN]
    if len(close) == 1:
        return name, f"title {best:.2f}"
    # Tell them apart by the words only one of them has, found in the tooltip's text (title and description)
    text = norm(title + " " + tooltip_text)
    fits = [n for n in close if all(norm(w) in text for w in set(n.split()) - set.intersection(*(set(m.split()) for m in close)))]
    if len(fits) == 1:
        return fits[0], f"title {best:.2f}, told apart from {len(close) - 1} other(s) by the tooltip's text"
    # Capitals, which the OCR keeps: 'ne-Handed Axe Atack Scroll:Intermediate' (One-Handed, not Two-handed; 2026-10-12)
    cased = lambda s: re.sub(r"[^A-Za-z0-9]", "", s)
    by_case = sorted(((difflib.SequenceMatcher(None, cased(title), cased(n)).ratio(), n) for n in close), reverse=True)
    # (Only for a title read to its end, every candidate's last word in it: "Two-handed SwordAtack Scroll:C", cut
    # short, is Greater (C a misread G), not Chaos, whose capital C the capitals would have picked.)
    if all(norm(n.split()[-1]) in t for n in close) and by_case[0][0] - by_case[1][0] >= CASE_MARGIN:
        return by_case[0][1], f"title {best:.2f}, told apart from {len(close) - 1} other(s) by its capitals"
    return None, f"title {title!r} fits {close[:4]} about equally"


def matched_whole(title, name):
    """True if the OCR'd title holds name's last word whole (Greater, Lesser, ...): a title cut at the box's edge can't
    then pass for a longer name ('Pet Equip Speed Scroll: Le' for Lesser)."""
    norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    return bool(name.split()) and norm(name.split()[-1]) in norm(title)


PARK_BAR = (295, 835, 738, 762)   # (x0, x1, y0, y1) the bottom bar from the level and name to the EXP gauge: any point
                                  # in it is off every window (owner, 2026-12-03: "anywhere from the entire name tag to exp
                                  # bar the entire bar at bottom not one spot"; was always 340, 748)


def park(hwnd):
    """The cursor on the bottom status bar, off the inventory: below where it is (its x kept, within PARK_BAR, give or
    take a little), at any height of the bar (owner, 2026-12-03: "see if you can just move it not so far from where you
    are each time")."""
    left, top, _, _ = sr.client_rect(hwnd)
    x0, x1, y0, y1 = PARK_BAR
    cx = sr.gio.cursor_pos()[0] - left
    x = min(max(cx + random.randint(-40, 40), x0), x1)
    sr.move_mouse(left + x, top + random.randint(y0, y1))


TOOLTIP_OFFSET = (3, 23)   # an inventory tooltip's top-left from the cursor's point (owner's recording, 2026-10-11)
TOOLTIP_TOL = 12
BOX_AT = (1, 21)           # where a whole box is found from the cursor's point (its border): exactly, every time
TITLE_GAP = 2              # a whole box leaves at least this many columns after its title (the longest titles: 2)


def tooltip_at(hwnd, cx, cy, ref):
    """(title line, box, box x, box y, frame) of the tooltip of the slot under the cursor at (cx, cy): only a box where this
    slot's opens (the previous slot's, still fading when the cursor moved on, sits a slot's width away), or None."""
    end = time.time() + TOOLTIP_WAIT_S
    while time.time() < end:
        time.sleep(0.1)
        f = sr.grab(hwnd)
        # (against the tab's reference first; nothing where this slot's box opens: by its colours too, on the same
        # screenshot. Players walking behind since the reference make the first find another patch, and the whole
        # TOOLTIP_WAIT_S went by with a readable tooltip on screen: the Mac's swap reads, 2026-10-18)
        for r in ((ref, None) if ref is not None else (None,)):
            got = sr.find_tooltip(f, cx, cy, r)
            if got is not None:
                box, bx, by = got
                if abs(bx - (cx + TOOLTIP_OFFSET[0])) <= TOOLTIP_TOL and abs(by - (cy + TOOLTIP_OFFSET[1])) <= TOOLTIP_TOL:
                    return sr.tooltip_title_line(box, (cx - bx, cy - by)), box, bx, by, f
    return None


def cut_short(line, bx, by, cx, cy):
    """True if the tooltip's box was found cut short, its title maybe with it: not exactly where a box opens from the
    cursor, or its title running into its right edge. (The box is found by what it does to the screen against the
    reference screenshot; whatever moved behind it since, a player walking by, breaks that and the box comes out cut:
    'n-HanddAxAackScrll:Ir' for One-Handed Axe Attack Scroll: Intermediate, or 'Pet Equip Speed Scroll: Le' taken for
    Lesser by luck; 9 of 51 hovers over the Free Market, desk1 2026-10-12, while all 41 whole ones were read right.)"""
    if abs(bx - (cx + BOX_AT[0])) > 1 or abs(by - (cy + BOX_AT[1])) > 1:
        return True
    if line is None:
        return False
    g = line if line.ndim == 2 else line.min(axis=2)
    cols = np.nonzero((g < 128).any(axis=0))[0]   # (the title line is black on white)
    return len(cols) > 0 and g.shape[1] - 1 - int(cols.max()) < TITLE_GAP


BOX_COLOURS = (np.array(sr.TOOLTIP_TINT) - 3, np.array(sr.TOOLTIP_TINT) + sr.TOOLTIP_SEE_THROUGH * 255 + 3)
BOX_IN = 0.6   # a column is the box's if this share of its rows is in BOX_COLOURS (outside it the share drops to ~0)


def whole_box(frame, cx, cy, h):
    """(box image, x, y) of the tooltip at the cursor (cx, cy) found by its colours alone, or None: every pixel of the
    see-through box is 0.29 x what's behind + a navy tint, so it falls in BOX_COLOURS whatever is behind, while the
    scene around mostly doesn't. Needs no reference screenshot, which is what a player walking behind the box spoils
    (the tooltip's box found cut short: 4 items left out of the store at its opening, 2026-10-13); its right edge was
    exact on all 51 of the desk1 hovers. h: the box's height as found."""
    bx, by = cx + BOX_AT[0], cy + BOX_AT[1]
    band = frame[by + 3:by + max(h, 40) - 3, bx:min(frame.shape[1], bx + 520)].astype(float)
    if band.size == 0:
        return None
    inr = ((band >= BOX_COLOURS[0]) & (band <= BOX_COLOURS[1])).all(axis=2).mean(axis=0)
    if inr[1:8].mean() < BOX_IN:
        return None   # (no box starts where this slot's opens: its left margin is ~0.86 in the box's colours, outside ~0)
    x = 120   # (inside any box: the narrowest is wider)
    while x + 3 < len(inr) and not (inr[x:x + 3] < BOX_IN).all():
        x += 1
    if x + 3 >= len(inr):
        return None
    return frame[by:by + h, bx:bx + x], bx, by


# Where in the slot's square each try hovers, from its middle (owner's recording, 2026-10-13,
# captures/moves_20261013_064902: "if you slightly shift where you hover as long as you are in the item square you
# will have a slightly different background and thus possibly a tooltip success"; the box opens at the cursor, so a
# shifted point puts it over other things behind: the owner's hovers on Hearts Tights read at points up to 12 px off the
# middle either way; was: 0, 3, 6, 9 px to the right only). Kept inside the 31 px square.
HOVER_POINTS = [(0, 0), (8, -7), (-8, 7), (11, 9), (-11, -9), (0, 11), (0, -11), (11, -2), (-11, 2)]
HOVER_TRIES = len(HOVER_POINTS)


def _gliding(fn):
    """fn with the cursor gliding, whatever sr.FAST: a tooltip only shows for a cursor that moves over the slot, and a
    drag only takes with the cursor moving (owner, 2026-10-17: "you can't just shift the mouse to the item position for
    tooltip. you have to hover over"; FAST jumps it: the listing stuck)."""
    import functools

    @functools.wraps(fn)
    def run(*a, **k):
        fast, sr.FAST = sr.FAST, False
        try:
            return fn(*a, **k)
        finally:
            sr.FAST = fast
    return run


def judge_tooltip(f, line, box, bx, by, hx, hy):
    """(name, title OCR, why, box used) of a tooltip found at the cursor (hx, hy) (box at bx, by; line its title line): the
    item's name, or None (cut short, or not a traded item)."""
    at_edge = False
    ox, oy = bx, by   # (where the box used stands: its title's 2nd line read from it)
    if cut_short(line, bx, by, hx, hy):
        # (cut short against the reference: the box found by its colours instead, and its title checked the same way)
        whole = whole_box(f, hx, hy, box.shape[0])
        line = sr.tooltip_title_line(whole[0], (hx - whole[1], hy - whole[2])) if whole else None
        if whole is None or line is None or cut_short(line, whole[1], whole[2], hx, hy):
            # (A title running into the box's right edge, with the box whole: both ways of finding it agree on its width,
            # and it's exactly where a box opens. The Mac draws the longest titles 1 px from the edge (Two-handed /
            # One-Handed Blunt Weapon Attack Scroll: Greater): refused 9 times on every read, ~12 s a slot, 2026-10-18.
            # Its name then counts only with its last word read whole: matched_whole.)
            if not (whole is not None and line is not None and abs(whole[0].shape[1] - box.shape[1]) <= 1
                    and not cut_short(None, whole[1], whole[2], hx, hy)):
                return None, "", "the tooltip's box was found cut short", None
            at_edge = True
        box, ox, oy = whole
    title = sr.tooltip_title_text(line) if line is not None else ""
    name, why = match_name(title)
    if name is None and line is not None and "equally" not in why:
        # (a long name wraps onto a 2nd line: the first alone isn't a traded item; owner, 2026-10-18: AMWF's
        #  "Ink-and-wash Painting" (Name Tag Ring) never listed)
        line2 = sr.tooltip_title_line(box, (hx - ox, hy - oy), second=True)
        title2 = sr.tooltip_title_text(line2) if line2 is not None else ""
        if title2:
            name2, why2 = match_name(f"{title} {title2}")
            if name2 is not None or "equally" in why2:
                title, name, why = f"{title} {title2}", name2, why2
    if name is None and "equally" in why:
        res, _ = sr.stats_ocr(cv2.resize(box, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC))
        name, why = match_name(title, " ".join(r[1] for r in (res or [])))
    if name is not None and at_edge and not matched_whole(title, name):
        name, why = None, f"title {title!r} at the box's edge, its last word not read whole"
    return name, title, why, box


@_gliding
def hover_name(hwnd, anchor, i, ref, save_dir=None):
    """(name, title OCR, why) of slot i's item, from its tooltip. ref: the tab as seen without a tooltip (one
    screenshot for the whole tab: owner, 2026-10-11 night, "snip an inventory tab once ... then hover one after the
    other", not parking the cursor between hovers)."""
    x, y = slot_xy(anchor, i)
    cx, cy = x + SLOT_SIZE // 2, y + SLOT_SIZE // 2
    left, top, _, _ = sr.client_rect(hwnd)
    name, title, why = None, "", "no tooltip"
    for attempt in range(HOVER_TRIES):
        if attempt:
            # (No tooltip where this slot's opens: 2026-10-11 23:56, Use slots 8 and 9, read fine before. A title
            # misread, e.g. 'ne-HandeAxeAackScrll' (2026-10-12 00:12): hovered again too, at the next point, glided to
            # straight from this one (owner, 2026-10-18: "you don't have to move mouse out of the way then move back";
            # was: parked off the inventory, 0.6 s, a fresh reference). The tab's reference stays: a box cut short
            # against it (something moved behind) is found by its colours (whole_box); a stale tooltip is told by
            # where it stands (tooltip_at).)
            miss = os.path.join(sr.CAPTURE_DIR, "inventory_misses")
            os.makedirs(miss, exist_ok=True)
            cv2.imwrite(os.path.join(miss, f"{time.strftime('%H%M%S')}_slot{i:02d}_try{attempt}.png"), sr.grab(hwnd))
        hx, hy = cx + HOVER_POINTS[attempt][0], cy + HOVER_POINTS[attempt][1]
        sr.move_mouse(left + hx, top + hy)
        found = tooltip_at(hwnd, hx, hy, ref)
        if found is None:
            why = "no tooltip"
            continue
        line, box, bx, by, f = found
        name, title, why, box = judge_tooltip(f, line, box, bx, by, hx, hy)
        if save_dir and box is not None:
            cv2.imwrite(os.path.join(save_dir, f"slot{i:02d}_tooltip.png"), box)
        if name is not None:
            break
    return name, title, why


STOCK_TABS = ("deco", "use", "setup", "etc", "cash")   # where our stock is: NX items (Deco), stat scrolls and other
                                       # stackables (Use, Setup, Etc: the buy orders' items since 2026-11-24), Cash items
                                       # (Cash: also bought, listed and traded; the store permit there never: owner,
                                       # 2026-10-13)
PERMIT_IDS = range(5140000, 5140010)   # the store permits (packet_shop.BALLOON_PERMITS, BOOTH_PERMITS): never listed


def server_tab(tab):
    """read_tab's rows from the game server's own data, nothing opened or hovered (owner, 2026-11-25: "right now you
    press i and inventory you hover everything. i feel like packet method would remove all hovering needed"):
    packet_shop.inventory_now's tabs (Equip, Use, Setup, Etc, Cash, Deco), each row with its item_id. None: not known
    this way (read on the screen as before)."""
    try:
        import packet_shop
        inv = packet_shop.inventory_now()
    except Exception:   # noqa: BLE001  (the screen then)
        inv = None
    if inv is None:
        return None
    if tab not in inv:
        return None
    # (an Equip tab's item: its record too, "copy": its stats price it, equip_fair; what's worn has no slot there)
    return [dict({"slot": pos - 1, "count": v[1], "name": packet_shop.item_name(v[0]), "item_id": v[0], "title_ocr": None,
                  "why": "the game server's data"}, **({"copy": v[2]} if len(v) > 2 else {}))
            for pos, v in sorted(inv[tab].items()) if v[0] not in PERMIT_IDS and pos < 0x8000]


NPC_TRIP_MIN = 25_000   # what we sell to an NPC (npc_sell) is sold there before a store opens, once it brings this much
                        # there (owner, 2026-11-25: "anytime before a shop is open you go to npc to sell them if theres
                        # atleast 25k of liquidation value or more"; open_own -> npc_trip.sell_held)


# (Equipment worth 60,000 or less sold to an NPC (decision 169, cheap_equip), the owner's one-off serials (config's
#  npc_only) and the not-traded scrolls sold there: all off, owner 2026-12-10, decision 177: "lets turn this sell to NPC
#  off now ... it was a 1 off. don't have it anywhere near live code except selling what was designated as npc buys")


def npc_sell(tab, item_id, copy=None, ours=()):
    """True only for what the buyer bought to sell to an NPC (an NPC order's buy: purpose "npc" in logs/buys.jsonl; an
    equipment copy by its serial when both are known) and never bought to list. Nothing else ever goes to an NPC
    (owner, 2026-11-29: "make it such that only those ever bought for npc sell can ever be sold to npc. and nothing
    else"; again 2026-12-10, decision 177: the 60,000 equipment line, the npc_only one-offs and the not-traded scrolls
    off). Before 11-29 anything we don't trade with an NPC price was, and equipment the table couldn't price; with no
    table every copy priced None and 8 pieces bought to list went to the NPC trip (11-29)."""
    import buyer
    import equip_feed as EF
    if tab in ("deco", "cash") or buyer.npc_price(item_id) <= 1:
        return False
    npc, listed = bought_for()
    if item_id not in npc:
        return False   # (never bought on an NPC trigger: never sold there)
    serial = (copy or {}).get("serial") if tab == "equip" else None
    keys = npc[item_id]
    if serial and keys:
        return EF.serial_key(serial) in keys   # (the very copy bought on the NPC trigger, whatever else was bought)
    return item_id not in listed   # (an item known only by its id: not if some of it was bought to list)


_BOUGHT_FOR = {"mtime": None, "npc": {}, "listed": set()}


def bought_for():
    """({item id: the serial keys of its copies (empty: none known)} bought to sell to an NPC, {item ids} bought to list),
    from logs/buys.jsonl, read again when it changes. A buy on an NPC trigger: its order's purpose "npc", or, an order's
    buy logged before orders carried it (2026-11-29), an order whose fair is the item's NPC price on an item we don't
    trade (the NPC trigger's own order: buyer.npc_offer; 12 such to 11-29, none of a traded item; owner, 2026-11-29: "if
    its a npc buy trigger we only and always npc sell it": Black Crystal Ore, order 469, was listed)."""
    import buyer
    import equip_feed as EF
    import store_policy
    try:
        mtime = os.path.getmtime(store_policy.BUY_LOG)
    except OSError:
        mtime = None
    if mtime != _BOUGHT_FOR["mtime"]:
        npc, listed = {}, set()
        for r in store_policy._buys():
            if r.get("outcome") != "bought" or r.get("item_id") is None:
                continue
            if r.get("purpose") == "npc" or (r.get("purpose") is None and r.get("order_id") and r.get("fair")
                                             and buyer.npc_price(r["item_id"]) > 1 and not buyer.traded(r["item_id"])
                                             and abs(r["fair"] - buyer.npc_price(r["item_id"])) < 0.5):
                keys = npc.setdefault(r["item_id"], set())
                if r.get("serial"):
                    keys.add(EF.serial_key(r["serial"]))
            else:
                listed.add(r["item_id"])
        _BOUGHT_FOR.update(mtime=mtime, npc=npc, listed=listed)
    return _BOUGHT_FOR["npc"], _BOUGHT_FOR["listed"]


def npc_bound(inventory, listing=()):
    """[(tab, name, units, NPC price each, slot)] of what we hold that we sell to an NPC (npc_sell), from plan()'s inventory
    (slot: its place there - 1, server_tab's: an equipment copy is sold by its place, npc_trip._equip_row):
    the Equip, Use, Setup and Etc tabs; not what plan()'s listing puts in the store (an NPC buy listed in a slot nothing
    else needed: owner, 2026-11-29, "if it ever gets listed then list it")."""
    import buyer
    kept = {(e["tab"], e["slot"]) for e in listing}
    ours = [s["copy"]["serial"] for s in inventory.get("equip") or [] if (s.get("copy") or {}).get("serial")]
    return [(tab, s["name"], s.get("count") or 1, buyer.npc_price(s["item_id"]), s.get("slot"))
            for tab in ("equip", "use", "setup", "etc") for s in inventory.get(tab) or []
            if s.get("item_id") is not None and s["item_id"] not in trade_items.HOLD_IDS
            and (tab, s.get("slot")) not in kept
            and npc_sell(tab, s["item_id"], s.get("copy"), ours)]


def list_fair(row):
    """A feed row's fair to list at: its "list_fair" when the server gave one (the blend: central_server.feed_cl; owner,
    2026-12-13, OWNER_DECISIONS 207), else its fair."""
    return row.get("list_fair") or row["fair"]


UNSOLD_H = 3   # listed this long unsold: priced down to the cheapest identical offer (equip_fair). Owner, 2026-12-09:
# "lets reduce the 6h to 3h" (our equipment's median listed time to a sale 1.1 h, 3 in 4 by 3.7 h); 6 h from 2026-12-07
# ("adjust it to listed time instead of held time", "build 6 h": 90% of our sold copies sold by 6.3 listed hours, the
# market's median 2.7 h); was 24 h held


EQUIP_DOWN_NOW = 250_000   # an equipment copy that cost us this or less is priced as if listed UNSOLD_H already: the
# price-down's price from its first listing (owner, 2026-12-14: "for all equipments that cost 250k or less, lets relist
# them at what their price-down 3h unsold price would be"; OWNER_DECISIONS 209). Its cost: its own buy, by its serial
# (copy_costs); a copy with no buy of its own found: its item's held units' cost (store_policy.lot_costs); none: as before


def copy_costs(buys):
    """{a copy's serial key (equip_feed.serial_key): what one unit of its latest buy cost} of every bought row with a
    serial (equipment: the shop packet's own)."""
    import equip_feed
    out = {}
    for r in buys:
        if r.get("outcome") == "bought" and r.get("serial") and r.get("units"):
            out[equip_feed.serial_key(r["serial"])] = r["cost"] / r["units"]
    return out


def equip_listed_h(listed_h, paid):
    """The listed hours equip_fair prices a copy by: its own (listed_h), or UNSOLD_H at once for one that cost
    EQUIP_DOWN_NOW or less (paid: what it cost us; None: not known, its own hours)."""
    return max(listed_h, UNSOLD_H) if paid is not None and paid <= EQUIP_DOWN_NOW else listed_h


def listed_hours(since):
    """{item_id: hours its copies stood in our store since since[item_id] (epoch s: its latest buy; all of the log when
    not there)}, from the Buyers tab's own record (buyer_report.listed_spans). {} when the logs can't be read: no cut."""
    try:
        import buyer_report
        spans, _ = buyer_report.listed_spans()
    except Exception:   # noqa: BLE001  (no logs: priced as fresh)
        return {}
    out = {}
    for iid, _, f, t in spans:
        f = max(f, since.get(iid, 0))
        if t is not None and t > f:
            out[iid] = out.get(iid, 0) + (t - f) / 3600
    return out


def equip_fair(item_id, copy, listed_h=0.0, ours=()):
    """What an equipment copy we hold is worth to sell, by the Equipment tab's table (buyer.equip_table; equip_feed.price
    on the sales of copies with its stats and slots left, its own earlier sale, the one we bought it in, left out by
    its serial): its fair, or with under 10 such sales the lower of that and the cheapest identical copy another seller
    lists now (equip_feed's "sell"; owner, 2026-11-26: a Steel Slain listed at 1,199,999 beside an identical one at
    949,999). Listed UNSOLD_H hours or more (listed_h: hours in our store since its latest buy, listed_hours): the
    lowest of its fair, the cheapest identical copy listed now and the cheapest one listed in the last 3 days that
    didn't sell, both over our bid (a bargain left out) (owner, 2026-11-27: "if it hasn't sold in 24 hours, we will set the sell price to be the lower of fair
    and the current cheapest offer live or prev seen since we bought the item"). ours: the serials of every equipment
    copy we hold: none of them is a sale, an offer or an unsold copy to price another by (owner, 2026-11-27, two identical
    Rowers listed 342,999 and 255,999: the table still had the one bought at 06:28 as its seller's live 50,000 ask, and
    it pulled the other's fair from 350,000 to 261,399). None: no table, or under 3 such sales."""
    p = _equip_price(item_id, copy, ours)
    if not p or listed_h < UNSOLD_H:
        return p["sell"] if p else None
    # shortcut: "seen since we bought" is the table's unsold copies of the last 3 days (they carry no time), so one listed
    # just before the buy counts too; copies seen and then sold count only through fair. Upgrade: times in the table's "w".
    # Only copies over our bid (owner, 2026-12-10: "fix the 3h price down that didn't remove bargain items"): one we'd buy
    # ourselves is a bargain, not a price (a Blue Sauna Robe of fair 125k went to 8,499; a Black Yellow-Lined Shoes of
    # 145k to 8,879 on 12-09); fair is the lower of the formula's and the credible low (equip_feed.price; the bid alone is
    # on the formula's, OWNER_DECISIONS 179)
    return min(x for x in (p["fair"], p.get("c1b"), p.get("stoodb")) if x is not None)


def _equip_price(item_id, copy, ours=()):
    """equip_feed.price_held's answer for a copy we hold (equip_fair), or None: no table, its stats not read, or no
    group of the item priced. From 1 sale of a copy like it by another seller, not equip_feed.IDENT_MIN's 3: that is the
    buy trigger's, never a reason not to sell (owner, 2026-12-10: "3 identical sales yes that is to price buy trigger.
    but you shouldn't use that a filter to not sell an item"; a Black Napoleon of 1,200,000 lay unlisted in Brahma's
    storage, its group's 3 sales less its own purchase); stats never sold: the item's nearest stats' fair ("there should
    be no equipments or items that shouldn't be able to be priced unless its untradable")."""
    import buyer
    import equip_feed
    import packet_shop
    table = buyer.equip_table()
    key = equip_feed.copy_key(packet_shop.copy_stats(copy)) if table and copy else None
    groups = (table.get("items") or {}).get(str(item_id)) if key else None
    mine = {equip_feed.serial_key(x) for x in ours if x}   # (price leaves them out of the sales, the asks and the group's N)
    return equip_feed.price_held(groups, key, None, copy.get("serial"), ours=mine) if groups else None


def _copy_key(copy):
    """An equipment copy's group key (its stats and slots left: equip_feed.copy_key), or None when not read."""
    try:
        import equip_feed
        import packet_shop
        return equip_feed.copy_key(packet_shop.copy_stats(copy)) if copy else None
    except Exception:   # noqa: BLE001  (unread: copies of the item alike)
        return None


def find_again(todo, now):
    """After a failed listing, the listings still to make found again in the tabs read now ({tab: read_tab rows}): by
    name and units, an equipment copy by its own copy key too ("ck": by name alone two copies of one item could swap
    prices), each slot once, a listing's own slot first; a listing whose tab wasn't read stays as it was. Returns
    (still to list, not found). (The key was e["one"]'s until equipment copies alike could be listed side by side,
    fc8de61; from then on "one" is None for equipment and every equipment listing after a failure came up not found:
    Counterfeits' store opened 2026-12-10 08:41 with 7 of its 18; owner: "why is our seller's store half open")"""
    moved, lost, used = [], [], set()
    for r in todo:
        if r["tab"] not in now:
            moved.append(r)
            continue
        fits = [s for s in now[r["tab"]] if s["name"] == r["name"] and s["count"] >= r["count"]
                and (r["tab"], s["slot"]) not in used
                and (r["tab"] != "equip" or _copy_key(s.get("copy")) == r.get("ck"))]
        hit = next((s for s in fits if s["slot"] == r["slot"]), fits[0] if fits else None)
        if hit is None:
            lost.append(r)
            continue
        used.add((r["tab"], hit["slot"]))
        moved.append(dict(r, slot=hit["slot"]))
    return moved, lost


def server_permit_slot():
    """The store permit's Cash tab slot by the game server's data (packet_shop.inventory_now), or None: not known this
    way, or past the tab's first page (then found by its icon, as before). Two held: a booth's (the Pink, 18 slots)
    before a Regular one's (12; owner, 2026-12-05: "i have bought a pink shop permit which allows for 18 items ... start
    listing items with that one instead of the 12 items one"; the icon look can't tell them apart: 0.98 and 1.0)."""
    try:
        import packet_shop
        cash = (packet_shop.inventory_now() or {}).get("cash", {})
    except Exception:   # noqa: BLE001  (the screen then)
        return None
    slot = next((pos - 1 for pos, (iid, _) in sorted(cash.items(), key=lambda kv: (kv[1][0] not in
                 packet_shop.BOOTH_PERMITS, kv[0])) if iid in PERMIT_IDS), None)
    return slot if slot is not None and slot < COLS * ROWS else None


def _server_units(tab, slot, item_id):
    """The units of item_id the game server has in this inventory slot (0: the slot empty, or something else in it);
    None: not known this way (the tab isn't in the server's data, or no item id): the screen then."""
    try:
        import packet_shop
        inv = packet_shop.inventory_now()
    except Exception:   # noqa: BLE001
        return None
    if inv is None or tab not in inv or item_id is None:
        return None
    got = inv[tab].get(slot + 1)
    return got[1] if got and got[0] == item_id else 0


def holds_nothing():
    """True when the game server's data says we hold nothing a store could list: every stock tab and the Equip tab
    empty (the store permit aside). False when something is held, or it isn't known this way."""
    return all(rows is not None and not rows for rows in (server_tab(tab) for tab in STOCK_TABS + ("equip",)))


def is_permit(frame, anchor, i):
    """True if Cash tab slot i shows the store permit (by its icon)."""
    x, y = slot_xy(anchor, i)
    cell = frame[y:y + 22, x:x + SLOT_SIZE]
    return cell.shape[:2] == PERMIT_ICON.shape[:2] and         cv2.matchTemplate(cell, PERMIT_ICON, cv2.TM_CCOEFF_NORMED).max() >= 0.85


@_gliding
def read_tab(hwnd, tab, save_dir=None):
    """[{slot, count, name, title_ocr, why}] of a tab's occupied slots (the shown page; on the Cash tab, the store
    permit left out: it's never listed or traded). From the game server's data when it has the tab (server_tab: then
    nothing is opened or hovered, and each row has its item_id)."""
    rows = server_tab(tab)
    if rows is not None:
        return rows
    anchor = ensure_open(hwnd)
    if anchor is None:
        raise RuntimeError("the ITEM INVENTORY didn't open")
    click_tab(hwnd, anchor, tab)
    tab_to_top(hwnd, anchor)
    park(hwnd)
    time.sleep(0.3)
    frame = sr.grab(hwnd)   # (the tab once: which slots hold something, their counts, the tooltips' background)
    if save_dir:
        cv2.imwrite(os.path.join(save_dir, f"{tab}.png"), frame)
    out = []
    for i in [i for i in range(COLS * ROWS) if occupied(frame, anchor, i)]:
        if tab == "cash" and is_permit(frame, anchor, i):
            continue
        name, title, why = hover_name(hwnd, anchor, i, frame, save_dir)
        out.append({"slot": i, "count": slot_count(frame, anchor, i), "name": name, "title_ocr": title, "why": why})
    return out


# ---------- the stock record (owner, 2026-10-12: "keep a tally of all scrolls we have ... store into the server our
# current inventory ... record a hover of all items right after we close store", so the buy rule's stacks are right) ----
INVENTORY_FILE = os.path.join(sr.ROOT, "logs", "inventory.json")   # the latest record; every record also on the server


def item_id_of_row(name, price=None, feed=None, held=None):
    """A store row's item id: its (maybe cut short) name among the traded names (among the items we hold or bought,
    held, when that leaves any), the price telling twins apart."""
    shown = re.sub(r"(\.+|…)$", "", name).rstrip()
    ids = {iid for n, iids in traded_name_ids().items() if n == name or n.startswith(shown) for iid in iids}
    if held and len(ids) > 1 and ids & set(held):
        ids &= set(held)
    if len(ids) > 1 and feed and price:
        # (the twin whose price now is nearest: fair moves after listing, so the exact price can miss, 2026-10-12)
        # (a row at a price the list rule can have given, list_rule.could_be, is at no distance from its own item)
        near = sorted((0.0 if list_rule.could_be(list_fair(feed[i]), price, sell_price)
                       else abs(sell_price(list_fair(feed[i]), item_id=i) - price) / price, i) for i in ids if i in feed)
        if near and (len(near) == 1 or near[0][0] < 0.5 * near[1][0]) and near[0][0] < 0.15:
            return near[0][1]
        return None
    return ids.pop() if len(ids) == 1 else None


def record_inventory(inventory, reason, listed=(), feed=None, log=print):
    """The stock, read item by item (inventory: {tab: read_tab()}; listed: the store's rows, when it holds some), to
    INVENTORY_FILE and the server (POST /api/inventory). Returns the record."""
    import sync_client
    names = traded_names()
    items = [{"where": tab, "slot": s["slot"], "name": s["name"],
              "item_id": s.get("item_id") or (names.get(s["name"]) if s["name"] else None),   # (the server's data has it)
              "units": s["count"], "read": s["why"]} for tab, slots in inventory.items() for s in slots]
    for i in items:   # (a star or bullet set: one item, whatever charge its icon shows; owner 2026-11-19)
        if i["item_id"] is not None and i["item_id"] // 10000 in trade_items.RECHARGE:
            i["units"] = 1
    items += [{"where": "store", "name": r["item_name"], "item_id": r.get("item_id") or item_id_of_row(r["item_name"], r["price"], feed),
               "units": r["quantity"] or 1, "price": r["price"]} for r in listed]
    try:   # (what's in storage is still ours to sell: storage.py, the Buyers tab's holdings keep it)
        import storage
        items += storage.record_items()
    except Exception:   # noqa: BLE001
        pass
    cfg = sync_client.load_config()
    rec = {"machine": cfg.get("machine"), "taken_at": datetime.now().astimezone().isoformat(timespec="seconds"),
           "reason": reason, "mesos": None, "items": items}
    with open(INVENTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1)
    unknown = [i["name"] or f"{i['where']} slot {i.get('slot')}" for i in items if i["item_id"] is None]
    try:
        sync_client.post(cfg, "/api/inventory", rec, timeout=30)
        sent = "sent to the server"
    except Exception as e:
        sent = f"NOT sent to the server ({type(e).__name__}: {e}); kept in {INVENTORY_FILE}"
    log(f"  stock recorded ({reason}): {sum(i['units'] for i in items)} units of {len(items)} items, {sent}"
        + (f"; not identified: {unknown}" if unknown else ""))
    return rec


STORE_ROWS_LOG = os.path.join(sr.ROOT, "logs", "store_rows.jsonl")


def record_store_rows(rows, why, log=print):
    """The store's own sales tracker (owner, 2026-10-17: "if we don't have sales data, then we need to build something
    to track it"): every row of our store's list (store_all_rows: name, units left, price, sold out) with its item id
    and the feed's fair now, appended to STORE_ROWS_LOG and sent to the server as a stock record whose reason starts
    "store rows" (the server's latest-stock lookups skip those: they hold the store's list only). Two records in a row
    tell exactly which listing sold how many units, at what price / fair, over how long. Never raises."""
    try:
        import buyer
        import sync_client
        feed = buyer.feed() or {}
        items = []
        for r in rows:
            iid = r.get("item_id") or item_id_of_row(r["item_name"], r.get("price"), feed)   # (the server's rows have it)
            items.append({"where": "store", "name": r["item_name"], "item_id": iid, "units": int(r.get("quantity") or 0),
                          "sold": bool(r.get("sold")), "price": r.get("price"), "bundle": r.get("bundle_size"),
                          "fair": (feed.get(iid) or {}).get("fair") if iid is not None else None})
        cfg = sync_client.load_config()
        try:   # (when this store opened, so a restart's record isn't taken for an opening: time listed exact)
            import store_policy
            with open(store_policy.OPEN_ROWS, encoding="utf-8") as fh:
                opened_at = float(json.load(fh)["opened_at"])
            opened_at = datetime.fromtimestamp(opened_at).astimezone().isoformat(timespec="seconds")
        except Exception:   # noqa: BLE001
            opened_at = None
        rec = {"machine": cfg.get("machine"), "taken_at": datetime.now().astimezone().isoformat(timespec="seconds"),
               "reason": f"store rows ({why})", "mesos": None, "items": items, "where": list(store_location() or []),
               "opened_at": opened_at}
        with open(STORE_ROWS_LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        def send():
            try:
                sync_client.post(cfg, "/api/inventory", rec, timeout=30)
            except Exception as e:   # noqa: BLE001  (kept in STORE_ROWS_LOG)
                log(f"  (store rows not sent to the server: {type(e).__name__}: {e})")
        threading.Thread(target=send, daemon=True).start()   # (a swap's close never waits on the server)
    except Exception as e:   # noqa: BLE001  (the tracker never stops the store)
        log(f"  (store rows not recorded: {type(e).__name__}: {e})")


# ---------- stage 2: what goes into the store ----------
SLOTS = 18          # listings a store gets (owner, 2026-11-28: "go back to 18"; 12 for a day, 2026-11-27); the NX and
                    # scrolls first, equipment and throwing stars only in the slots they leave (owner, 2026-11-28:
                    # "prioritize nx and scrolls ... only if theres space you list an equip item + stars"; "no cap for
                    # equipments. but they are capped by space left after nx and scrolls")
NX_BIG = 100_000   # NX at or over this fair get a store slot after the scrolls and the cheaper NX (owner, 2026-10-16)
LIMITED_TABS = ("equip", "use", "setup", "etc")   # the tabs with a real limit, 30 slots each (Cash 150, Deco 300: NX never
                                                  # fills them; Brahma's character data, 2026-12-03)
# The fullest limited tab of the live trading accounts gets the store's slots first, whatever the kind; then the rest as
# before (top_tab; owner, 2026-12-09: "whoever is seller should always list the tab that is most full between two
# accounts first. so both brahma and illusionist should be listing use only until its not most full tab", Brahma's Use
# at 29 of 30; was this store's own tab at 24+ items, NEARLY_FULL, 2026-12-04)


def top_tab(inventory):
    """(tab, items) of the limited tab holding the most items on any live trading account: this one's from `inventory`,
    the others' from their last beats (traders.state; none known: this one's alone), a tie by the most over all; None:
    none holds anything there."""
    counts = {t: [len(inventory.get(t) or [])] for t in LIMITED_TABS}
    try:
        import traders
        st = traders.state() or {}
        me, live = traders.account(), set(st.get("live") or [])
        for r in st.get("traders") or []:
            if r.get("account") in live and r.get("account") != me and r.get("tabs"):
                for t, k in json.loads(r["tabs"]).items():
                    if t in counts:
                        counts[t].append(int(k))
    except Exception:   # noqa: BLE001  (an older server: no tabs; this account's own)
        pass
    t = max(counts, key=lambda t: (max(counts[t]), sum(counts[t])))
    return (t, max(counts[t])) if max(counts[t]) else None
LIQUIDATION_TOP = True   # the 18 by liquidation value (units x our list price), whatever the kind (OWNER_DECISIONS 28;
                         # False: NX under NX_BIG, then scrolls, then NX at NX_BIG+, OWNER_DECISIONS 20)
KIND_TIERS = False   # the store's slots by kind first (True: the NX and stat scrolls, then in the slots they leave the
# equipment, stars and bullets and Etc; owner, 2026-11-30). False: the highest liquidation value whatever the kind (owner,
# 2026-12-02: "going forward both stores just list their highest liquidatable value items. instead of nx scrolls first";
# Counterfeits' Serpent's Tongue, ~480k back if sold, waited unlisted while scrolls at 10-20k took the slots). Either way
# what was bought to sell to an NPC only gets the slots nothing else needs
SELL_NX = True    # (owner, 2026-10-16: "we buy and sell nx and stat scrolls", but trade_items.HOLD_IDS: held, never
                  #  listed; 2026-10-15 for a day: scrolls only, NX held)
STORE_NAME = "Items"   # our store's name (store_name)
PLANNED_KINDS = [None]   # the kinds ("equip", "NX", "scroll", "star", "other") of the plan made for the store being named (cleared once it opens): the name
KIND_NAMES = {"equip": "Equips", "scroll": "Scrolls", "NX": "Nx"}   # a store listing only that kind is called this


def store_name():
    """The name typed for our store: a store listing only equipment "Equips", only scrolls "Scrolls", only NX "Nx"
    (owner, 2026-12-10: "if all i sell is equipments then shop name is \"Equips\", same with scrolls \"Scrolls\", Nx as
    \"Nx\""; by the plan count_listable made before the store was named, note_plan); else this account's config
    "store_name" (owner, 2026-12-01: "lets have different shop name for each buyer seller account for counterfeits lets
    have it be \"Low\""), else "Items" (owner, 2026-11-28: "the shop name should just be: Items"; was 2026-11-25 "Eq Nx
    Scroll" for the kinds listed, 2026-10-16 "Scrolls", "NX", "NX and Scrolls", ...)."""
    kinds = PLANNED_KINDS[0] or set()
    if len(kinds) == 1 and next(iter(kinds)) in KIND_NAMES:
        return KIND_NAMES[next(iter(kinds))]
    return str(_local_cfg().get("store_name") or STORE_NAME)


def note_plan(listings):
    """The plan's kinds kept for store_name: "equip" (the Equip tab), "star" (star and bullet sets, which plan() calls
    "NX"), "NX", "scroll" (a scroll: STAT_SCROLL_IDS) or "other"."""
    lo, hi = trade_items.STAT_SCROLL_IDS

    def kind(e):
        if e["kind"] == "equip" or e.get("tab") == "equip":
            return "equip"
        if e["item_id"] // 10000 in trade_items.RECHARGE:
            return "star"
        return "NX" if e["kind"] == "NX" else "scroll" if lo <= e["item_id"] <= hi else "other"
    PLANNED_KINDS[0] = {kind(e) for e in listings} or None


MIN_LISTINGS = None   # set by the money accounts' runner (money_swap.MIN_LISTINGS): a store that could list this many
                      # or fewer isn't opened (tests/store_open_live.py); None: any number (a store opened by hand)


LOWS_TIMEOUT_S = 20   # the server's answer to POST /api/lows: from memory, a few ms; no answer in this long: priced at fair
LIST_RULE_LOG = os.path.join(sr.ROOT, "logs", "list_rule.jsonl")


def lows_key(tab, item_id, slot):
    """The server's key (low_offers.key_of) of what this inventory slot would list: str(item id); an Equip tab's copy
    "item id|copy key" (identical copies only), None when its stats give no copy key (no lowest offer for it)."""
    if tab != "equip":
        return str(int(item_id))
    ck = _copy_key(slot.get("copy"))
    return None if ck is None else f"{int(item_id)}|{ck}"


def list_lows(inventory):
    """The server's lowest other offers for everything this stock could list, asked once per store set-up (POST
    /api/lows, answered from the server's memory): {"at": the server's time (ms), "scans_30": the shop reads behind its
    last 30 minutes, "lows": {key: {"30": [price each, offers read] or None, "60": ...}}}. None: list_rule.MODE
    is "off", or the server gave no answer (plan then lists at fair, as before)."""
    if list_rule.MODE == "off":
        return None
    try:
        names = traded_names()
        keys = set()
        for tab, slots in inventory.items():
            for s in slots or []:
                iid = s.get("item_id") or (names.get(s["name"]) if s.get("name") else None)
                key = lows_key(tab, iid, s) if iid is not None else None
                if key:
                    keys.add(key)
        if not keys:
            return {"at": None, "scans_30": None, "lows": {}}
        import sync_client
        d = sync_client.post(sync_client.load_config(), "/api/lows", {"keys": sorted(keys)}, timeout=LOWS_TIMEOUT_S)
        return d if isinstance(d, dict) and isinstance(d.get("lows"), dict) else None
    except (Exception, SystemExit):   # noqa: BLE001  (no server, an older server without the endpoint, no config
        return None                   #  (sync_client.load_config ends with SystemExit): priced at fair; never in the way)


def note_list_rule(listings, answer, now=None):
    """This set-up's line in logs/list_rule.jsonl (list_rule.record): what every listing was listed at, what the rule
    said and the numbers it had; never in the way of the set-up. Nothing with list_rule.MODE "off"."""
    if list_rule.MODE == "off":
        return
    try:
        os.makedirs(os.path.dirname(LIST_RULE_LOG), exist_ok=True)
        with open(LIST_RULE_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(list_rule.record(listings, answer, time.time() if now is None else now),
                               ensure_ascii=False, separators=(",", ":")) + "\n")
    except (OSError, TypeError, ValueError):
        pass


PREREAD_MAX_S = 10 * 60   # a stock read (logs/store_preread.json) this fresh is used again, not read anew


def count_listable(hwnd):
    """How many listings plan() would make from the stock held now (the stock tabs read, the feed fetched): a store
    with too few isn't looked for at all (money_swap.open_store)."""
    import sync_client
    inventory = None
    try:   # (read once: a shop searching for a spot neither buys nor trades, so a fresh read is still right; owner,
        #    2026-10-16: "why are you double checking inventory again now. nothing has changed")
        with open(os.path.join(sr.ROOT, "logs", "store_preread.json"), encoding="utf-8") as fh:
            pre = json.load(fh)
        if time.time() - float(pre["at"]) < PREREAD_MAX_S:
            inventory = {tab: pre["inventory"][tab] for tab in STOCK_TABS}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    fresh = inventory is None
    if fresh:
        inventory = {tab: read_tab(hwnd, tab) for tab in STOCK_TABS}
    feed = {r["item_id"]: r for r in sync_client.get(sync_client.load_config(), "/api/feed", timeout=60)["items"]}
    import store_policy
    buys = store_policy._buys()
    listings, _ = plan(inventory, feed, buys, split=partner_held_ids())
    note_plan(listings)
    if not fresh:
        return len(listings)
    close_inventory(hwnd)
    try:   # (tests/store_open_live.py takes it, under its PREREAD_MAX_S: the tabs aren't read again after the store
        with open(os.path.join(sr.ROOT, "logs", "store_preread.json"), "w", encoding="utf-8") as fh:   # window opens;
            json.dump({"at": time.time(), "inventory": inventory}, fh)   # owner, 2026-10-16: "tremendous rechecks")
    except OSError:
        pass
    return len(listings)


def partner_held_ids():
    """The item ids the other money account holds (its latest stock record on the server: GET /api/inventory), or an
    empty set (not two money accounts, or not known): a scroll of ours it holds too is split (plan's `split`)."""
    try:
        import money_swap
        import sync_client
        if not money_swap.dual():
            return set()
        st = money_swap.state(max_age_s=60)
        machine = ((st.get("accounts") or {}).get(money_swap.partner()) or {}).get("machine")
        recs = sync_client.get(sync_client.load_config(), "/api/inventory", timeout=20).get("inventories") or []
        rec = next((r for r in recs if machine and r.get("machine") == machine), None)
        return {i["item_id"] for i in (rec or {}).get("items") or [] if i.get("item_id") and i.get("units")}
    except Exception:   # noqa: BLE001
        return set()


UNTRADABLE = set()   # (item_id, tab, slot) the game refused to list: "This item is unavailable to trade with others."
                     # (a White Bunny bought for order 450 tried 3 times a store, ~9 s each, 2026-11-29 07:31; owner:
                     # "no excess inputs for no gain"): left out of every plan for the rest of the run
UNTRADABLE_SAID = "unavailable to trade"
# The game's wait on selling NX after an account's first NX charge (a new account: Counterfeits, 2026-12-01, "players f
# for 3 days 20 hrs 7 min after your first NX charge.", every NX listing refused): no NX in our store until it ends,
# kept across runs in NX_WAIT_FILE (owner, 2026-12-02: "its still trying to list nx items ... fix it"; each opening
# spent ~13 s twice on each NX piece)
NX_CHARGE_SAID = "first NX charge"
# The game's answer to an item put in a store that takes no more (its permit's slots full: a 12-slot Regular store taken
# over as an 18-slot one, Brahma 2026-12-05 10:12, 5 listed + 7 added; every item after it, and its 2 retries, refused
# for ~3 min): no more tried, the store opened with what it has
FULL_SAID = "Not available in the current state"
NX_WAIT_FILE = os.path.join(sr.ROOT, "logs", "nx_list_wait.json")
_WAIT_UNITS = {"day": 86400, "hr": 3600, "hour": 3600, "min": 60}


def nx_wait(said, now=None):
    """The game refused an NX listing for the first-NX-charge wait (`said`: its box's text, "... for 3 days 20 hrs 7 min
    after your first NX charge."): its end kept in NX_WAIT_FILE (a minute over what it says; a day if the time can't be
    read, then tried again). Returns the end (epoch s)."""
    now = time.time() if now is None else now
    left = sum(int(n) * _WAIT_UNITS[u] for n, u in re.findall(r"(\d+)\s*(day|hour|hr|min)", said or ""))
    until = now + (left or 86400) + 60
    os.makedirs(os.path.dirname(NX_WAIT_FILE), exist_ok=True)
    with open(NX_WAIT_FILE, "w", encoding="utf-8") as f:
        json.dump({"until": until, "said": (said or "")[:200], "at": now}, f)
    return until


def nx_waiting(now=None):
    """When the first-NX-charge wait on listing NX ends (epoch s), or None: none known, or over."""
    try:
        with open(NX_WAIT_FILE, encoding="utf-8") as f:
            until = float(json.load(f).get("until") or 0)
    except (OSError, ValueError, AttributeError):
        return None
    return until if until > (time.time() if now is None else now) else None


def is_nx_listing(tab, item_id):
    """An NX piece for the first-NX-charge wait: the Deco and Cash tabs' items (and trade_items.NX_LIKE); stars and
    bullets aren't NX there."""
    return tab in ("deco", "cash") or item_id in trade_items.NX_LIKE


NX_FIRST_KEY = "nx_first_while_deco"   # config.local.json: a one-off, Illusionists' NX first while its Deco tab is full


def nx_first_now(inventory):
    """A one-off for Illusionists (owner, 2026-12-08: "until the decorations tab inventory is lower than 15, you will
    list all nx items first", then "i don't want this to be a recurring logic. it really is just a one off logic for
    illusionist account"): with config.local.json's "nx_first_while_deco": N, the Deco tab's item count while it holds
    N or more (its NX listed first), else 0. The first time the tab is read under N the setting is taken out of the
    config for good (_end_nx_first): it never comes back on, however full the tab gets again."""
    try:
        at = int(_local_cfg().get(NX_FIRST_KEY) or 0)
    except (TypeError, ValueError):
        return 0
    deco = (inventory or {}).get("deco")
    if at <= 0 or deco is None:   # (no setting; or the Deco tab not read: the usual order, the setting kept)
        return 0
    if len(deco) >= at:
        return len(deco)
    _end_nx_first(len(deco), at)
    return 0


def _end_nx_first(held, at):
    """The one-off over: "nx_first_while_deco" out of config.local.json (every other setting kept as it is)."""
    try:
        import sync_client
        with open(sync_client.CONFIG, encoding="utf-8") as f:
            cfg = json.load(f)
        if cfg.pop(NX_FIRST_KEY, None) is None:
            return
        tmp = sync_client.CONFIG + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        os.replace(tmp, sync_client.CONFIG)
        print(f"   the Deco tab holds {held} items, under {at}: the NX-first one-off is over "
              f"({NX_FIRST_KEY} taken out of config.local.json)", flush=True)
    except (OSError, ValueError) as e:
        print(f"   the NX-first one-off is over (the Deco tab holds {held}), but the config couldn't be changed: {e}",
              flush=True)


def plan(inventory, feed, buys, listed=(), split=(), lows=None, spares=None):
    """The store's listings, in store order: [{tab, slot, name, item_id, count, price, cost_each, profit, kind}].
    Everything held that has a fair price in the feed (owner, 2026-11-25; until then only what the buyer bought), at
    the buyer's average cost where it bought it; an Equip tab's piece by its own copy's fair (equip_fair; owner,
    2026-11-25: equipment bought, so listed); the price is sell_price(the feed's fair), even below cost (owner, 2026-10-12: "you sell at
    what will sell. if it is loss you take it, take the capital and keep going"; was: never below cost / 0.97). The SLOTS
    that bring the most mesos back if all sell (count x price less the fee; owner, 2026-10-13: "what maximizes liquidity
    at sale first ... that way we can use meso to buy more items. profit is good but not the best"; was: the most
    profit), profit breaking a tie; then NX items first, scrolls second (owner, 2026-10-11 night), each by its price, the
    dearest first (owner, 2026-10-14). inventory: {tab: read_tab()}; feed: {item_id: row}; buys:
    buyer.py's logs/buys.jsonl records; listed: the store's rows already listed (store_all_rows: a store being filled
    again after a stop), their units off what was bought and their rows off the SLOTS. lows: the server's lowest other
    offers by key (list_lows(...)["lows"]; the store's set-up brings them) for list_rule's price from 300k of fair; None
    (a count, a report, no answer): every price as before, at fair. spares: a list given, filled with what comes next
    for the slots, in their order (top_up: a listing the game refuses for good leaves its slot to the next). Returns
    (listings, notes)."""
    # (never an item we know can't be traded: the game refused it, its tooltip says so, or its shop record does; this
    #  PC's labels and every other PC's, nx_trade.untradable; owner, 2026-11-29: "we shouldn't be trying to buy or sell
    #  anything that is untradable": a White Bunny was tried again at every runner start, the run's own list cleared)
    import nx_trade
    nx_first = nx_first_now(inventory)   # (Illusionists' one-off: its NX ahead of everything while its Deco tab is full)
    nx_until = nx_waiting()   # (the game's first-NX-charge wait: no NX listed until it ends)
    untradable = [s for rows in inventory.values() for s in rows or [] if nx_trade.untradable(s.get("item_id")) is True]
    inventory = {tab: rows and [s for s in rows if (s.get("item_id"), tab, s.get("slot")) not in UNTRADABLE
                                and s not in untradable]
                 for tab, rows in inventory.items()}
    names = traded_names()
    bought = {}
    bought_at = {}   # shortcut: each item's latest buy, so a second copy of one item waits for its own UNSOLD_H listed
    for r in buys:
        if r.get("outcome") == "bought":
            b = bought.setdefault(r["item_id"], [0, 0.0])
            b[0] += r["units"]
            b[1] += r["cost"]
            if r.get("at"):
                bought_at[r["item_id"]] = max(bought_at.get(r["item_id"], 0), datetime.fromisoformat(r["at"]).timestamp())
    notes = [f"{s['name']}: can't be traded (the game refused it, or its tooltip or shop record says so): never listed"
             for s in untradable]
    for r in listed:
        shown = re.sub(r"(\.+|…)$", "", r["item_name"]).rstrip()
        ids = {iid for n, iid in names.items() if iid in bought and (n == r["item_name"] or n.startswith(shown))}
        if len(ids) > 1:   # a name cut short ("Overall Armor DEF Scroll:..."): the price we'd have listed it at
            ids = {iid for iid in ids if iid in feed and list_rule.could_be(list_fair(feed[iid]), r["price"], sell_price)}
        if len(ids) > 1:
            raise RuntimeError(f"the store's row {r['item_name']!r} isn't one bought item ({len(ids)} fit): check by hand")
        if not ids:   # (a row of something held but never bought by the buyer: no cost to take off)
            continue
        b = bought[ids.pop()]
        units = r["quantity"] or 1
        b[1] -= b[1] / b[0] * units   # (the average cost stays)
        b[0] -= units
    import store_policy
    held = {}   # (each item's units held: in the inventory and already listed: their own lots' cost, lot_costs)
    one = lambda iid, s: 1 if iid is not None and iid // 10000 in trade_items.RECHARGE else (s["count"] or 0)   # (a star or
    # bullet set: one item, whatever charge its icon shows; owner 2026-11-19)
    for tab, slots in inventory.items():
        for s in slots:
            iid = s.get("item_id") or (names.get(s["name"]) if s["name"] else None)
            if iid is not None:
                held[iid] = held.get(iid, 0) + one(iid, s)
    for r in listed:
        shown = re.sub(r"(\.+|…)$", "", r["item_name"]).rstrip()
        for n, iid in names.items():
            if iid in held and (n == r["item_name"] or n.startswith(shown)):
                held[iid] += r["quantity"] or 1
                break
    lot = store_policy.lot_costs(held, buys)
    ours = [(s.get("copy") or {}).get("serial") for s in inventory.get("equip") or []]   # (every copy we hold: equip_fair)
    listed_h = listed_hours(bought_at) if inventory.get("equip") else {}
    paid_copy = copy_costs(buys) if inventory.get("equip") else {}   # (EQUIP_DOWN_NOW: each copy's own cost)
    down_now = []
    import price_drops
    drops = price_drops.active()   # (the price drops asked by hand: tools/price_drop.py, OWNER_DECISIONS 210)
    dropped = []
    out = []
    for tab, slots in inventory.items():
        for s in slots:
            iid = s.get("item_id") or (names.get(s["name"]) if s["name"] else None)
            if iid is None:
                notes.append(f"{tab} slot {s['slot']}: {s['name'] or 'unknown'} ({s['why']}): not listed")
                continue
            if tab in ("deco", "cash") and not SELL_NX:   # (owner, 2026-10-15: "we only sell scrolls in shop now. no
                notes.append(f"NX: {s['name']}: held, not sold (scrolls only)")   #  more NX items are sold only bought")
                continue
            if nx_until and is_nx_listing(tab, iid):
                notes.append(f"{s['name']}: NX: the game won't take NX in this account's store until "
                             f"{datetime.fromtimestamp(nx_until):%m-%d %H:%M} (its first NX charge's wait): not listed")
                continue
            if iid in trade_items.HOLD_IDS:   # (owner, 2026-10-16: the items "we don't sell if we had a buy")
                notes.append(f"{s['name']}: held, not sold (the owner's hold list)")
                continue
            # (a scroll the other money account holds some of too (split) is listed like any other: owner, 2026-10-16
            # evening, "the rule that you can't list anything that is split between accounts ... is now gone ... these
            # split scrolls should naturally converge" with the buyers' swaps; `split` is kept for its callers, unused)
            if tab == "equip":   # (a copy's fair is its own, by its stats: never the feed's clean normal copy's)
                import equip_feed
                paid = paid_copy.get(equip_feed.serial_key((s.get("copy") or {}).get("serial"))) or lot.get(iid) or None
                lh = equip_listed_h(listed_h.get(iid, 0.0), paid)
                if lh > listed_h.get(iid, 0.0):
                    down_now.append(f"{s['name']} ({paid:,.0f})")
                fair_copy = equip_fair(iid, s.get("copy"), lh, ours)
                d = price_drops.down(drops, "equip", fair_copy, paid) if fair_copy is not None and lh < UNSOLD_H else None
                if d:   # (a drop asked by hand: the copy's price-down at once)
                    fair_copy = equip_fair(iid, s.get("copy"), UNSOLD_H, ours)
                    dropped.append(f"{s['name']} (#{d['id']}: its {UNSOLD_H} h price-down)")
                npc = npc_sell(tab, iid, s.get("copy"), ours)
                if fair_copy is None:
                    notes.append(f"{s['name']}: " + ("sold to an NPC (bought to sell there)" if npc else
                                                     "no price for this copy in the equipment table: not listed"))
                    continue
                row = {"fair": fair_copy}
            else:
                row = feed.get(iid)
                npc = npc_sell(tab, iid)
                if npc and (row is None or trade_items.not_traded(iid)):   # (no market price, or not traded: sold there)
                    import buyer
                    why = "on the not-traded list" if trade_items.not_traded(iid) else "bought to sell there"
                    notes.append(f"{s['name']}: sold to an NPC, {why} ({buyer.npc_price(iid):,} each)")
                    continue
                if trade_items.not_traded(iid):   # (not bought by us: kept, never listed; owner, 2026-12-06)
                    notes.append(f"{s['name']}: on the not-traded list (not_traded.json): not listed")
                    continue
            if row is None:
                notes.append(f"{s['name']}: no fair price in the feed: not listed")
                continue
            row = dict(row, fair=list_fair(row))   # (the blend when the server gave one; the 2.5M review hold of
            #                                         OWNER_DECISIONS 206 gone for it, owner 2026-12-13: "you can remove teh 2.5mil hold")
            # (owner, 2026-11-25: "list all the item of value we have for up to 18 slots. so that include all scrolls
            #  and all the other stuff": every unit held of anything with a fair price, bought by the buyer or not, cost
            #  0 when no buy of it is known; was 2026-10-12 "only sell what the buyer bought", at most the units bought)
            units_bought, cost = bought.get(iid) or (0, 0.0)
            count = one(iid, s)
            cost_each = lot.get(iid) or (cost / units_bought if units_bought > 0 else 0)   # (the held units' own buys)
            kind = ("equip" if tab == "equip" else
                    "NX" if tab in ("deco", "cash") or iid in trade_items.NX_LIKE or iid // 10000 in trade_items.RECHARGE
                    else "scroll")   # (a star or bullet set listed as a piece: count 1, its price)
            # (the list price: fair, rounded down; 2.5% to 5% under fair when another seller offered it for less in the last 30
            #  minutes (list_rule.py; owner, 2026-12-09, 5%: 12-10), when the caller brought the server's numbers (lows:
            #  store.list_lows, the store's set-up) and list_rule.MODE is "on"; "log": the rule's price is only kept on
            #  the listing (e["rule"]))
            #  NX always at fair, whatever another seller offers (owner, 2026-12-11: "ok for nx lets remove that 2.5%
            #  discount thing if there is a lower offer"; OWNER_DECISIONS 195): kind "NX" less stars and bullets
            low_key = lows_key(tab, iid, s)
            at_fair = sell_price(row["fair"], kind=kind)
            rule = None
            if lows is not None and list_rule.MODE != "off":
                try:
                    rule = list_rule.quote(row["fair"], lows.get(low_key) if low_key else None,
                                           lambda f: sell_price(f, kind=kind),
                                           nx=kind == "NX" and iid // 10000 not in trade_items.RECHARGE)
                except Exception as e:   # noqa: BLE001  (numbers that are no numbers: never in the way of a set-up)
                    notes.append(f"{s['name']}: the list rule gave no price ({type(e).__name__}): listed at fair")
            price = list_rule.listed(rule, at_fair)
            dk = price_drops.kind_of(tab, iid, kind)
            p_drop, d = price_drops.pct(drops, dk, row["fair"], (paid if tab == "equip" else cost_each) or None)
            if d and sell_price(row["fair"] * (1 - p_drop / 100), kind=kind) < price:   # (a drop asked by hand)
                price = sell_price(row["fair"] * (1 - p_drop / 100), kind=kind)
                dropped.append(f"{s['name']} (#{d['id']}: {p_drop:g}% under fair, {price:,})")
            # (one of each non-stackable item in the store until it sells: an equipment copy by its stats and slots left
            #  (another copy of the item with other stats is another thing to buy), NX (stars and bullets too) and Set-up
            #  items by the item; owner, 2026-11-27: "if there is duplicate non-stackable items (equip, use, nx, etc.) then
            #  you only list 1 of the item until its sold"; NX alone since 2026-10-15). Equipment no longer (owner,
            #  2026-12-09 23:10: "in terms of listing for equipments, there is no need to try to avoid duplicates. just
            #  list the cheapest 18 you can get"): every copy may be listed, the cheapest first (list_order); star and
            #  bullet sets too ("and with stars just like equipments you can list them no quantity restrictions"))
            single = (iid if tab != "equip" and iid // 10000 not in trade_items.RECHARGE and (kind == "NX" or tab == "setup")
                      else None)
            if npc:   # (bought to sell to an NPC: listed only if it brings more in our store, its list price less the fee,
                import buyer   #  than at the NPC; owner, 2026-11-30: "items originally bought to sell to npc but if fair
                at_npc = buyer.npc_price(iid)   # is higher than npc price and you have a space then list it")
                if price * (1 - FEE) <= at_npc:
                    notes.append(f"{s['name']}: sold to an NPC, bought to sell there ({at_npc:,} each there, "
                                 f"{price * (1 - FEE):,.0f} in our store)")
                    continue
            out.append({"tab": tab, "slot": s["slot"], "name": s["name"], "item_id": iid, "count": count, "price": price, "one": single,
                        "ck": _copy_key(s.get("copy")) if tab == "equip" else None,   # (find_again's: the copy's own key)
                        "fair": row["fair"], "cost_each": round(cost_each),
                        "profit": round(count * (price * (1 - FEE) - cost_each)),
                        "proceeds": round(count * price * (1 - FEE)),
                        "kind": kind, "npc": npc, "low_key": low_key, "rule": rule})
    # (which items get the slots, owner 2026-10-16: "1. scrolls ... first ... 2. nx under 100k ... 3. nx above 100k only
    # if that can save a swap" (the swap plan decides that: central_server.fill_plan); each group by mesos back)
    # (owner, 2026-10-16 evening: "if you can list the nx under 100k you do have ... top 18 only means top for remaining
    # scrolls"; NX at 100k+: "Only if slots are left". So: NX under NX_BIG first, then the scrolls, then NX at NX_BIG+)
    group = lambda e: (1 if trade_items.STAT_SCROLL_IDS[0] <= e["item_id"] <= trade_items.STAT_SCROLL_IDS[1]
                       else 0 if e["fair"] < NX_BIG else 2)
    nx_tier = -1 if nx_first else 3
    if not KIND_TIERS:   # (the order the slots are given in, list_order; a copy of an item already taken: the cheapest kept)
        out.sort(key=lambda e: list_order(e, nx_tier))
    elif LIQUIDATION_TOP:   # (OWNER_DECISIONS 28: "That shop lists the top 18 items in terms of liquidation value")
        out.sort(key=lambda e: (-e["proceeds"], -e["profit"]))
    else:
        out.sort(key=lambda e: (group(e), -e["proceeds"], -e["profit"]))
    slots = SLOTS - len(listed)
    # (one of each non-stackable item per store (e["one"]), counting what's already listed; owner, 2026-10-15, NX: "if we
    # have multiple of nx items even if they would each individually fall into the top 18, we can only list 1 per shop. i
    # think when buyers see multiple for nx items it disincentivize them from buying it"; 2026-11-27, every non-stackable)
    in_store = set()   # (items already listed: a store filled again after a stop; a listed copy's stats aren't known, so
    for r in listed:   #  any copy of that item waits)
        shown = re.sub(r"(\.+|…)$", "", r["item_name"]).rstrip()
        in_store |= {e["item_id"] for e in out if e["one"] is not None and
                     (e["name"] == r["item_name"] or e["name"].startswith(shown))}
    cands, taken = [], set()
    for e in out:
        if e["one"] is not None and (e["item_id"] in in_store or e["one"] in taken):
            notes.append(f"{e['name']}: one already in the store (one of each non-stackable item until it sells): not listed")
            continue
        if e["one"] is not None:
            taken.add(e["one"])
        cands.append(e)
    # (three tiers, each the most mesos back first (owner, 2026-11-30: "the listing logic for this is nx and scrolls first
    # if there nx and scrolls to sell, then equipments, stars/bullets and etc are the second group. and of course third
    # group is items originally bought to sell to npc but if fair is higher than npc price and you have a space then list
    # it"): the NX and the stat scrolls; then in the slots left equipment, stars and bullets, the Etc items and anything
    # else; last, what was bought to sell to an NPC, only in the slots nothing else needs (and only if it nets more here
    # than there, above), and sold to the NPC when it gets none (owner, 2026-11-29: "the bottom of the barrel priority vs
    # nx and scrolls then equipments + stars. so you would never list it if you can list anything else"). Until
    # 2026-11-30 the Etc items, the bullets and the rest were in the first tier.)
    npc_ = [e for e in cands if e["npc"]]
    first = not KIND_TIERS   # (scroll_or_gear; every store since 2026-12-06, was config.local.json's "store_scrolls_equip_first")
    if KIND_TIERS:
        gear = [e for e in cands if not first_tier(e) and not e["npc"]]
        rest = [e for e in cands if first_tier(e) and not e["npc"]]
    else:   # (list_order: equipment, stars and bullets; then the stat scrolls; then the Etc items and the rest; the NX last;
        #  each the cheapest by fair first. Owner, 2026-12-09 22:20, storage on: "shop listing priority is always now: 1. all
        #  the equipments (all 18 if you can) pull from storage to get to 18 if you need. AND any non-stackable use tab. so
        #  like stars 2. then scrolls, etc 3. then NX"; "we try to list the cheapest items first. so we store the most
        #  expensive ones. but we still list it from most expensive to cheap"; "scrolls first then etc"; the fullest tab
        #  first (top_tab, 2026-12-09) dropped: "no its now always equipment first". Before: one tier by the mesos back
        #  if sold (2026-12-02 to 12-09), the stat scrolls with the equipment.)
        #  A one-off for Illusionists (nx_first_now; owner, 2026-12-08: "until the decorations tab inventory is lower
        #  than 15, you will list all nx items first"): while its Deco tab is that full the NX go ahead of everything;
        #  over for good once it's under (its config key gone since).
        gear, rest = [], sorted((e for e in cands if not e["npc"]), key=lambda e: list_order(e, nx_tier))
        if nx_first:
            notes.append(f"the Deco tab holds {nx_first} items ({NX_FIRST_KEY} {_local_cfg().get(NX_FIRST_KEY)}): "
                         f"the NX get the slots first, the cheapest first")
    chosen = rest[:slots]
    room = slots - len(chosen)
    chosen += gear[:room]
    left = slots - len(chosen)
    chosen += npc_[:left]
    for e in rest[slots:]:
        notes.append(f"{e['name']}: not in the {SLOTS} slots"
                     + (" (the NX first while the Deco tab is full)" if nx_first and e["kind"] != "NX" else
                        " (by kind: equipment and stars, Use, Etc, NX; the cheapest first)" if first else
                        " with the most mesos back if sold"))
    for e in gear[room:]:
        notes.append(f"{e['name']}: not listed (equipment, stars and bullets, Etc: only in the slots the NX and scrolls leave)")
    for e in npc_[left:]:
        notes.append(f"{e['name']}: not listed (bought to sell to an NPC: only in slots nothing else needs): sold to the NPC")
    if spares is not None:   # (the next for a slot left free: the same order the slots were filled in)
        spares += rest[slots:] + gear[room:] + npc_[left:]
    # (the store's order: equipment first, then NX, then the scrolls (and the rest), each by its price each, the dearest
    # first (owner, 2026-11-25: "equip first, then nx then scroll. and in order of expensive to cheap"; 2026-10-14: "most
    # expensive per scroll cost ... for buyers to easily go through the scroll list"; NX first before); the choice of
    # the slots above is unchanged; throwing stars with the equipment, owner, 2026-11-27: "the throwing stars group it
    # with equips"); the Etc items and other stackables after the scrolls, not among them (owner, 2026-12-01: "stackables
    # should all just get listed at the very bottom and end. so it goes equip+stars, nx, scrolls, etc"); the summoning
    # sacks just above the scrolls (owner, 2026-12-11: "the sacks like stumpy or whatever sacks go above scrolls. not under
    # it": Brahma's Black Sacks: Mano and Stumpy were shown under its 15 scrolls; OWNER_DECISIONS 197)
    chosen.sort(key=store_order)
    if dropped:   # (the drops asked by hand, whether in the slots or not)
        notes.append("price drops asked by hand (store_drops.json, tools/price_drop.py): " + ", ".join(dropped))
    if down_now:   # (EQUIP_DOWN_NOW: the copies priced down from the start, whether in the slots or not)
        notes.append(f"priced at the {UNSOLD_H} h price-down from the start (cost {EQUIP_DOWN_NOW:,} or less): "
                     + ", ".join(down_now))
    return chosen, notes


def store_order(e):
    """A listing's place in the store's list (plan, top_up): equipment and stars, NX, sacks, stat scrolls, the rest; each
    the dearest first."""
    lo, hi = trade_items.STAT_SCROLL_IDS
    return (0 if is_gear(e) else 1 if e["kind"] == "NX" else 2 if trade_items.is_sack(e["item_id"])
            else 3 if lo <= e["item_id"] <= hi else 4, -e["price"], -e["proceeds"])


def top_up(todo, spares, free, dropped_ids=(), no_nx=False):
    """A store being filled whose listing the game refused for good (owner, 2026-12-13: "why did brahma's last shop only
    list 17 items and not 18. fix that": its Sky Blue Laced Cap, "This item is unavailable to trade with others.", left
    the 18th slot empty): up to free of plan's spares (its next for the slots, in order), none of dropped_ids (the
    refused item's other copies) nor, with no_nx (the game's first-NX-charge wait), an NX piece, each put in todo at its
    place in the store's list (store_order). Takes them off spares; returns the ones added."""
    added = []
    while free > len(added) and spares:
        e = spares.pop(0)
        if e["item_id"] in dropped_ids or (no_nx and is_nx_listing(e["tab"], e["item_id"])) or any(
                r["tab"] == e["tab"] and r["slot"] == e["slot"] for r in todo):
            continue
        k = next((i for i, r in enumerate(todo) if store_order(r) > store_order(e)), len(todo))
        todo.insert(k, e)
        added.append(e)
    return added


def list_order(e, nx_tier=3):
    """A listing's place for the store's slots (plan): equipment, stars and bullets (0), the Use tab's other items, the
    scrolls and the rest (1), the Etc and Set-up items (2), the NX (nx_tier: 3, or -1 for Illusionists' NX-first
    one-off); within each the cheapest by the unit's fair first (owner, 2026-12-09: "we try to list the cheapest items
    first. so we store the most expensive ones"; storage_policy stores the dearest), then the most mesos back. Owner,
    2026-12-11: "for all trader accounts the priority is equipments tab, use tab, then etc tab, then NX for sales. And it
    goes equips + stars then scrolls and all other use tabs stuff then etc then nx" (was: only the stat scrolls in 1, the
    Use tab's other items with the Etc). In the Use tab the summoning sacks first (trade_items.is_sack; owner,
    2026-12-11: "i want to have the logic the sacks like stumpy or whatever sacks go above scrolls. not under it")."""
    use = e.get("tab") == "use" or e["item_id"] // 1_000_000 == 2
    kind = 0 if is_gear(e) else nx_tier if e["kind"] == "NX" else 1 if use else 2
    sack = kind == 1 and trade_items.is_sack(e["item_id"])
    return kind, not sack, e.get("fair") is None, e.get("fair") or 0, -e["proceeds"], -e["profit"]


def is_gear(e):
    """A listing of equipment, throwing stars or bullets (trade_items.RECHARGE): shown first."""
    return e["kind"] == "equip" or e["item_id"] // 10000 in trade_items.RECHARGE


def scroll_or_gear(e):
    """A stat scroll or a piece of equipment (stars and bullets with it): the slots' first pick with config.local.json's
    "store_scrolls_equip_first" (owner, 2026-12-05: "make them sell scrolls and equipments only if that can fill out the
    shop"); NX, the Etc items and the other stackables only in the slots they leave.
    (Owner, 2026-12-06: "always prioritize listing equips and use tab as a priority": everything in the Equip and Use
    tabs, the Use tab's other items too, e.g. the Black Sacks.)"""
    lo, hi = trade_items.STAT_SCROLL_IDS
    return e.get("tab") in ("equip", "use") or is_gear(e) or lo <= e["item_id"] <= hi


def first_tier(e):
    """A listing in the store's first tier (owner, 2026-11-30): an NX item (not stars or bullets) or a stat scroll."""
    lo, hi = trade_items.STAT_SCROLL_IDS
    return (e["kind"] == "NX" and not is_gear(e)) or lo <= e["item_id"] <= hi


# ---------- stage 3: filling the store (before it's opened) ----------
def _template(name):
    # (on the Mac, and Linux unless its "look" is "win", the Mac's picture first, <name>_mac.png: the game's boxes are
    # drawn differently by Wine, as trade._tpl; MM_PICTURES=windows for tests of Windows recordings)
    if sr.gio.LOOK == "mac" and os.environ.get("MM_PICTURES") != "windows":
        mac = os.path.join(sr.ROOT, "templates", name.replace(".png", "_mac.png"))
        if os.path.exists(mac):
            return cv2.imread(mac)
    return cv2.imread(os.path.join(sr.ROOT, "templates", name))


TO_SELL = _template("store_to_sell_title.png")          # the TO SELL box's title (its top-left: the offsets below)
CANT_OPEN = _template("store_cant_open_here.png")       # "You can't open a store here"
NAME_PROMPT = _template("store_name_prompt.png")        # "Please enter the name of your store."
OPEN_CONFIRM = _template("store_open_confirm.png")      # "Are you sure you want to open your store?"
TO_SELL_COUNT, TO_SELL_PRICE, TO_SELL_OK = (165, 34), (165, 54), (148, 122)   # (OK x 127..169, y 116..129, :8 2026-11-28)
TO_SELL_CANCEL = (198, 122)   # (the box's CANCEL, right of OK, x 177..219: Esc could reach the store and ask to close it)
# Where a click may land around its point, (± x, ± y) px: anywhere in a button's middle, not one spot (owner, 2026-11-28:
# "randomize a little the points they click ... but still stay within the buttons"); every button measured on :8's
# screen that day, each range inside its button (its test, tests/test_store_clicks.py, removed 2026-12-03)
TO_SELL_BTN_JITTER = (16, 3)  # the TO SELL box's OK and CANCEL (x 127..169 and 177..219, y 116..129)
FIELD_CLICK_DX, FIELD_JITTER = 37, (13, 4)   # its count and price fields (x 113..219; the digits end before +22)
STORE_BTN_JITTER = (30, 4)    # OPEN STORE (x 4..79, y 32..45) and CLOSE STORE (y 52..65) from the store's anchor
TAB_JITTER = (10, 4)          # an inventory tab (~32 x 19 px around its point)
DIALOG_OK_JITTER = (9, 3)     # a game box's OK pressed once lit (trade._click_rel): its lit check reads 3..20 px left of
                              # the point, so the point stays 20 px or more inside the button's left edge
TO_SELL_FIELD = (112, 26, 108, 15)                       # the count field's box from the title (x, y, w, h); price +20
CANT_OPEN_OK = (180, 52)
NAME_FIELD = (114, 31)
CONFIRM_OK = (162, 69)   # (OK x 132..174, y 62..75 from the text's top-left, :8 2026-11-28; DIALOG_OK_JITTER)
OPEN_STORE_BTN = (41, 38)                                # from the store window's anchor (shop_reader.find_anchor)
STORE_LIST_POINT = (-64, 224)                            # the store's item list (x -138..+65, y 92..332 from the
STORE_LIST_JITTER = (64, 98)                             # anchor): an item dropped anywhere in it, 10 px in (owner,
                                                         # 2026-11-28: "widen that more ... a large range"), but left of
# where the TO SELL box opens (x +10 on): the box opens on the drop's press and its release then landed on whatever of
# the box was under it, at x +15..+100, y +193..+205 its SELL IN A BUNDLE box, ticked for a scroll (owner, 2026-11-29:
# "for scrolls sometimes i see you accidentally click sell in a bundle button ... it messes up scroll listing"); and under
TO_SELL_TITLE_Y = (105, 119)   # the TO SELL box's title, which opens at the anchor + (10, 105): the hand left on it after
                               # the drop hid "TO SELL" (08:49, 0.898 against its picture; the box taken for a message)
BOX_WAIT_S = 3.0
MATCH = 0.9
# The pick-up click on an inventory item: this many px either way of its slot's middle, on the icon itself (owner,
# 2026-11-28: "maybe the variance is too wide ... the click is not picking it up 100% of the time"). A click on the
# slot's edge, off the icon, doesn't pick it up, and the next click, meant to drop it, takes a listed item out of the
# store instead (taken_out): +-8 missed 3 of 252 (00:33-04:20), +-7 3 of 17 (12:41-12:43: Meba and an Orange Cat Beanie
# taken back out), +-6 none in ~500. No packet says an item is on the cursor (the game client's own), and its faded icon
# there matched 0.37 against 0.25-0.42 without it: not a check to go by.
PICK_JITTER = 3


def find(frame, tpl):
    r = cv2.matchTemplate(frame, tpl, cv2.TM_CCOEFF_NORMED)
    _, best, _, at = cv2.minMaxLoc(r)
    return at if best >= MATCH else None


def wait_for(hwnd, tpls, timeout=BOX_WAIT_S):
    """(index of the first template seen, its top-left) or (None, None)."""
    end = time.time() + timeout
    while time.time() < end:
        f = sr.grab(hwnd)
        for k, t in enumerate(tpls):
            at = find(f, t)
            if at is not None:
                return k, at
        time.sleep(0.03)   # (a look is ~20 ms: the box seen the moment it shows; owner, 2026-10-16, speed)
    return None, None


NAME_PACE = 1.0    # the store's name typed at this share of type_text's usual time a key: the scraper's own key times
                   # (owner, 2026-11-25: "humanize the speed at which the shop is opened. make it like the buy trigger
                   # as fast as you can for the opening"; 0.5 from 2026-10-17, keys held 0.02-0.04 s: not a person's)
LIST_PAUSE_S = (0.15, 0.4)  # ... "and then more normal humanized input speed for the actual putting in of items and
                            # prices": this pause before each item after the first (add_listing; 0.3-0.8 until the
                            # owner's "for the seller enter speed its still a little too slow", 2026-11-25 23:3x)
LIST_PACE = 0.7             # ... and the person's look, glide, key and typing times while listing (shop_reader.HUMAN_PACE):
                            # ~8.5-11 s an item before
OK_PACE = LIST_PACE / 2     # ... the look and hover at the box's OK before its click (owner, 2026-11-28: "the time between
                            # pressing ok and after putting in the price and quantity is faster by half"; then "the part i
                            # want sped up isn't the movement of mouse ... to the ok button. its the pause from ok button
                            # to click": the glide there is LIST_PACE again)


def type_text(text, pace=1.0):
    """Type text: each key held 0.04-0.08 s (shop_reader.press_key's) and 0.02-0.06 s after it, both times pace. No two
    gaps alike (owner, 2026-11-25: "i want the input time to be humanized"; the gap was 0.03 s after every key, and
    Shift went down and up in the same instant as its letter). At a person's pace (shop_reader.human): 1.5x as slow
    (2x until the owner's "a little faster", 2026-11-25), a key ~0.06-0.12 s and ~0.09-0.21 s from one to the next."""
    pace *= 1.5 * sr.HUMAN_PACE[0] if sr.human() else 1

    def tap(key):
        sr.key_down(key)
        time.sleep(random.uniform(0.04, 0.08) * pace)
        sr.key_up(key)
    for ch in text:
        if ch == " ":
            tap("space")
        elif ch.isupper():
            sr.key_down("shift")
            time.sleep(random.uniform(0.02, 0.05) * pace)
            tap(ch.lower())
            time.sleep(random.uniform(0.01, 0.03) * pace)
            sr.key_up("shift")
        else:
            tap(ch)
        time.sleep(sr.human_s(0.02, 0.06) * pace)


def set_field(hwnd, x, y, value, width=12):
    """Click a text box at (x, y) (its right part: the caret goes to the end), clear it and type value."""
    sr.click(hwnd, x + FIELD_CLICK_DX, y, jitter_x=FIELD_JITTER[0], jitter_y=FIELD_JITTER[1])
    for _ in range(width):
        sr.press_key("backspace")
        time.sleep(sr.human_s(0.02, 0.05))   # (was nothing between two presses: not a person's)
    type_text(str(value))


def field_digits(frame, at, dy, expected=None):
    """The digits typed in a TO SELL box field (OCR), or ''. With expected: expected itself if the first group of
    digits or all of them joined read so (the text cursor after the digits reads as more, "199999999 19", 2026-10-11;
    the OCR splits a number, "11999" read "119 99", 2026-10-12)."""
    x, y, w, h = TO_SELL_FIELD
    crop = frame[at[1] + y + dy:at[1] + y + dy + h, at[0] + x:at[0] + x + w]
    # Other scales when one reads nothing: a lone "5" read as nothing at 3x (2026-10-12 00:20).
    first = ""
    looks = []
    for scale in (3, 2, 4):   # ("11999": "119 999" at 3x, right at 2x, 2026-10-12 00:23)
        big = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        bw = cv2.threshold(cv2.cvtColor(big, cv2.COLOR_BGR2GRAY), 150, 255, cv2.THRESH_BINARY)[1]
        looks += [big, cv2.cvtColor(bw, cv2.COLOR_GRAY2BGR)]   # (black and white: a lone "5" read as nothing)
    for img in looks:
        groups = [g.replace("O", "0").replace("o", "0").replace("S", "5").replace("s", "5")
                  for g in re.findall(r"[0-9OoSs]+", sr.ocr_text(img))]
        if groups:
            if expected is None:
                return groups[0]
            if str(expected) in (groups[0], "".join(groups)):
                return str(expected)
            first = first or groups[0]
    return first


def store_rows(hwnd):
    """(the store's listings as read: shop_reader.parse_rows on the store window, its anchor) or ([], None)."""
    f = sr.grab(hwnd)
    a = sr.find_anchor(f)
    return (sr.parse_rows(sr.row_images(f, a)), a) if a is not None else ([], None)


PAGE_WAIT_S = 0.35
WHEEL_SETTLE_S = 0.3   # the cursor rests on the scrollbar this long before and after a wheel notch


def rows_from_server(page=None):
    """A store window being filled (not opened yet): its listings from the game server's last list of our store, sent whole
    at every item put in, as store_all_rows' rows; None when the recording doesn't have it, or the list is the store before
    (a sold-out row: a store being filled has none; the relist's old store closed with some). Instead of scrolling the
    window through (owner, 2026-12-05: "really glitchy mouse movement": over its scrollbar and away for each notch, 18
    times in 37 s, as Brahma took over a relist that a restart had cut short).
    page: the rows the window shows now (its first page, read once, not scrolled): the server's list only when its first
    rows have those prices (a window emptied since, its items back in the inventory, read the closed setup's 18 as listed:
    Brahma 10:19, its store then not opened)."""
    import packet_shop
    got = packet_shop.store_list(0)
    if not got or any(units == 0 for _, units, _ in got):
        return None
    if page is not None and (not page or [r["price"] for r in page] != [price for _, _, price in got[:len(page)]]):
        return None
    return [{"item_name": packet_shop.item_name(iid) or str(iid), "item_id": iid, "price": price, "quantity": units}
            for iid, units, price in got]


def store_all_rows(hwnd):
    """(every listing in the store window, top to bottom; its anchor) or ([], None). The list shows 6 rows (the 7th
    listing "wasn't there", 2026-10-12 00:13): wheel up to the top, then down a page at a time until shop_reader's
    scrollbar thumb is at the bottom; the rows two pages share are counted once (_merge_page: by the scroll's overlap, so
    two listings alike, e.g. two Sky Blue Cat Beanies at 259,999, 2026-10-15, are both counted)."""
    f = sr.grab(hwnd)
    a = sr.find_anchor(f)
    if a is None:
        return [], None
    sr.park_cursor_away(hwnd, a)   # (parked on the scrollbar, the cursor is drawn with red arrows over the thumb:
    left, top, _, _ = sr.client_rect(hwnd)  # "unknown" for 3 s, 00:19; it goes there only to turn the wheel)

    def wheel(turn, before):
        """One notch over the store's scrollbar: the cursor rests there before and after it (moved away at once, the
        turn could reach what was under the cursor before: the inventory's Use tab one row down, 09:23); again (up to
        3 tries) if the thumb didn't move."""
        for _ in range(3):
            sr.park_cursor(hwnd, a)
            time.sleep(WHEEL_SETTLE_S)
            turn()
            time.sleep(WHEEL_SETTLE_S)
            sr.park_cursor_away(hwnd, a)
            _, state, offset = thumb()
            if (state, offset) != before:
                return

    def cursor():
        x, y = sr.gio.cursor_pos()
        return x - left, y - top
    def thumb():
        """(frame, state, offset) once the scrollbar is clear: right after a listing is added something covers it a
        moment ("unknown"; 00:17 the check then read the first page only), up to 3 s."""
        for _ in range(15):
            f = sr.grab(hwnd)
            state, offset = sr.thumb_position(f, a, cursor())
            if state != "unknown":
                return f, state, offset
            time.sleep(0.2)
        raise RuntimeError("the store list's scrollbar can't be seen")
    for _ in range(30):
        time.sleep(PAGE_WAIT_S)
        _, state, offset = thumb()
        if state == "none" or offset == 0:
            break
        wheel(sr.gio.wheel_up, (state, offset))
    rows = []
    for _ in range(30):
        time.sleep(PAGE_WAIT_S)
        f, state, offset = thumb()
        rows = _merge_page(rows, sr.parse_rows(sr.row_images(f, a)))
        if state != "above":
            break
        wheel(sr.gio.wheel_down, (state, offset))
    return rows, a


def _row_key(r):
    return r["item_name"], r["price"], r["quantity"]


def _merge_page(rows, page):
    """rows (read so far, top to bottom) and the next page: the page's rows that aren't already in rows added. The
    page's top rows that are the same as rows' last ones are the ones scrolled past (the longest such overlap; a page
    that didn't scroll adds nothing). (Until 2026-10-15
    any row seen before counted once: two listings alike, 2 Sky Blue Cat Beanies at 259,999, read as one, and the
    opening check stopped with "16 listings, not 18".)"""
    keys, new = [_row_key(r) for r in rows], [_row_key(r) for r in page]
    k = next((k for k in range(min(len(keys), len(new)), 0, -1) if keys[-k:] == new[:k]), 0)
    return rows + list(page[k:])


LAST_TAB = [None]   # the inventory tab chosen last while filling (not clicked again for the next item on it)

def _shot(label):
    """A screenshot of a listing that went wrong, to look at (captures/store_misses/)."""
    try:
        miss = os.path.join(sr.CAPTURE_DIR, "store_misses")
        os.makedirs(miss, exist_ok=True)
        cv2.imwrite(os.path.join(miss, f"{time.strftime('%H%M%S')}_{label}.png"), sr.grab(sr.GAME_HWND))
    except Exception:
        pass


def store_box(hwnd, log=print):
    """A game message box over the store, closed safely (never Esc: in an unopened store it asks to close it): "Are you
    sure you want to close your store?" by CANCEL, any other by its OK. Returns its text, or None if there was none."""
    import room_crawler
    f = sr.grab(hwnd)
    at = find(f, CLOSE_CONFIRM)
    if at is not None:
        _shot("close_store_box")
        sr.click(hwnd, at[0] + CLOSE_CANCEL[0], at[1] + CLOSE_CANCEL[1], jitter_x=TO_SELL_BTN_JITTER[0], jitter_y=TO_SELL_BTN_JITTER[1])   # (CANCEL, right of OK)
        time.sleep(0.4)
        return "Are you sure you want to close your store? (CANCEL)"
    ok = room_crawler.popup_ok_button(f)
    if ok is None:
        return None
    text = room_crawler.popup_text(f, ok)
    _shot("box")
    sr.click(hwnd, *ok)
    time.sleep(0.4)
    log(f"  a game box over the store said {text!r}: closed by its OK")
    return text


def clear_cursor(hwnd, inv):
    """Drop whatever the cursor may hold into an empty slot of the tab shown (a click on an empty slot does nothing
    if it holds nothing): never into the item's own slot (2026-10-12 09:58: that swapped items around)."""
    f = sr.grab(hwnd)
    for i in range(COLS * ROWS - 1, -1, -1):
        if not occupied(f, inv, i):
            x, y = slot_xy(inv, i)
            sr.click(hwnd, x + SLOT_SIZE // 2, y + SLOT_SIZE // 2, jitter_x=2, jitter_y=2)
            time.sleep(0.3)
            park(hwnd)
            return True
    return False


MISS_MOVED = [True]   # after add_listing failed: False (the tab shown unchanged), {"slot": i} (only the item moved, to
                      # slot i), or True (not known: that tab read again); owner 2026-10-16: a miss re-read every tab


def _miss_moved(before, after, inv, slot):
    """What a failed listing did to the tab shown, by its slots' occupancy before the drag and after the cursor was
    cleared (clear_cursor drops only into an EMPTY slot, so nothing can swap): False if the same slots are filled,
    {"slot": j} if only the item's slot emptied and slot j filled (it was on the cursor), else True."""
    if before is None or after is None:
        return True
    was = {i for i in range(COLS * ROWS) if occupied(before, inv, i)}
    now = {i for i in range(COLS * ROWS) if occupied(after, inv, i)}
    if was == now:
        return False
    gone, new = was - now, now - was
    if gone == {slot} and len(new) == 1:
        return {"slot": next(iter(new))}
    return True


@_gliding
def add_listing(hwnd, e):
    """Put one planned listing in the store, its TO SELL box read back before OK: (ok, why). The store's list is
    checked once, after the last one (verify_listings; owner, 2026-10-12: "don't scroll constantly between each input
    item. just one check at end"). At LIST_PACE of a person's pace."""
    sr.HUMAN_PACE[0] = LIST_PACE
    try:
        ok, why = _add_listing(hwnd, e)
        if not ok and why != STOPPED:   # (a missed pick: where its tab is scrolled is no longer known, so the next one
            LAST_TAB[0] = None          #  clicks its tab and wheels it to the top, looked at, wheel_to_top; until
            TAB_ROWS.clear()            #  2026-12-12 one slip spoiled every later pick of the tab: Counterfeits' 9 NX x 2)
        return ok, why
    finally:
        sr.HUMAN_PACE[0] = 1.0


STOPPED = "a buy order came: stopped"   # (add_listing's why when stop_now() cut it short: nothing listed, no box left)
MISLISTED = "listed wrong"   # (add_listing's why when the client's own message at OK shows another count or price: the
                             # store, not open yet, is closed again by the caller; PUT_CHECK off for the rest of the run)
PUT_CHECK = [True]   # the box not read back before OK while the recording has the client's put-in-store messages
GLANCE_S = (0.2, 0.45)   # ... a person's glance at the typed digits instead, before OK
PUT_WAIT_S = 1.0         # after OK, up to this long for the client's message (it goes out at the click)


def stop_now():
    """True when STOP_SEARCH says a buy order waits (the lone buyer's runner: orders.pending). Asked inside each
    listing too, not only between them (owner, 2026-11-26: a listing takes 6-9 s, and an order that came during one
    waited for its end and the store's close, 11 s; "it should be atmost 2 or 3")."""
    return STOP_SEARCH is not None and bool(STOP_SEARCH())


def _cancel_to_sell(hwnd, at):
    """The TO SELL box's CANCEL: nothing listed, the item stays in its slot."""
    sr.click(hwnd, at[0] + TO_SELL_CANCEL[0], at[1] + TO_SELL_CANCEL[1], jitter_x=TO_SELL_BTN_JITTER[0], jitter_y=TO_SELL_BTN_JITTER[1])
    time.sleep(0.3)


def _add_listing(hwnd, e):
    MISS_MOVED[0] = True
    if stop_now():   # (before the item is touched)
        MISS_MOVED[0] = False
        return False, STOPPED
    inv = ensure_open(hwnd)
    if inv is None:
        return False, "the inventory didn't open"
    # The tab at its top, as when it was read, and the slot holding something (a Use tab found one row down while
    # filling, 2026-10-12 09:23: the 18th item's click hit an empty slot): to the top on a tab change, and again if
    # the slot looks empty
    # (owner, 2026-11-25: "remove the constant hover of mouse to nametag before hovering to next item": the cursor was
    #  parked on the status bar before every look at the inventory and at the TO SELL box. With the game server's data
    #  (held: the slot's units) nothing in the inventory is looked at, and the box is read with the cursor on its OK.)
    held = _server_units(e["tab"], e["slot"], e.get("item_id"))
    if LAST_TAB[0] is not None:
        time.sleep(sr.human_s(*LIST_PAUSE_S))
    if LAST_TAB[0] != e["tab"]:
        click_tab(hwnd, inv, e["tab"])
        # (always wheeled to its top: the scroll is in no packet, and a click doesn't always show the top (:8, 2026-12-06:
        #  Deco one row down, every drag 5 slots off); owner, 2026-12-06: "Always scroll to top"; looked at since
        #  2026-12-12, wheel_to_top: the first flick as far as the tab was left down)
        wheel_to_top(hwnd, inv, TAB_ROWS.pop(e["tab"], None))
        if held is None:
            park(hwnd)
            time.sleep(0.2)
    if held is not None:
        if held < e["count"]:
            return False, f"{e['tab']} slot {e['slot']} holds {held} of it by the game server, not {e['count']}: skipped"
    elif not occupied(sr.grab(hwnd), inv, e["slot"]):
        tab_to_top(hwnd, inv)
        park(hwnd)
        time.sleep(0.2)
        if not occupied(sr.grab(hwnd), inv, e["slot"]):
            return False, f"{e['tab']} slot {e['slot']} is empty (the inventory moved?): skipped"
    i = show_slot(hwnd, inv, e["slot"])   # (its place on the page shown: past the first page, scrolled to)
    x, y = slot_xy(inv, i)
    cx, cy = x + SLOT_SIZE // 2, y + SLOT_SIZE // 2
    f0 = sr.grab(hwnd)
    store_anchor = sr.find_anchor(f0)
    if store_anchor is None and held is not None:   # (the cursor, left where the last box's OK was, may be over it: to
        left, top, _, _ = sr.client_rect(hwnd)     #  the item it picks next, not the bottom bar; owner, 2026-12-03)
        sr.move_mouse(left + cx, top + cy)
        time.sleep(0.2)
        f0 = sr.grab(hwnd)
        store_anchor = sr.find_anchor(f0)
    if store_anchor is None:
        return False, "the store window isn't open"
    units_before = held if held is not None else slot_count(f0, inv, i) or 1   # (after OK the slot must lose them)
    # Drag it in: click the item (it follows the cursor), click the store's list. (A double-click doesn't put an item
    # in the store in this client: 5 variants of timing and position tried live 2026-10-12, none did; owner: "just
    # drag now and remove the double clicking logic".)
    sr.click(hwnd, cx, cy, jitter_x=PICK_JITTER, jitter_y=PICK_JITTER)
    time.sleep(0.25)
    sr.click(hwnd, store_anchor[0] + STORE_LIST_POINT[0], store_anchor[1] + STORE_LIST_POINT[1], jitter_x=STORE_LIST_JITTER[0], jitter_y=STORE_LIST_JITTER[1])
    k, at = wait_for(hwnd, [TO_SELL])
    if at is None:
        # Never Esc (in an unopened store it asks to close it, 09:23); a game box closed safely; whatever the cursor
        # may hold dropped into an EMPTY slot, never the item's own (09:58: that swapped items around)
        _shot("no_to_sell_box")
        said = store_box(hwnd)
        clear_cursor(hwnd, inv)
        moved = _miss_moved(f0, sr.grab(hwnd), inv, i)
        MISS_MOVED[0] = {"slot": moved["slot"] + e["slot"] - i} if isinstance(moved, dict) else moved
        return False, "the TO SELL box didn't open" + (f" (the game: {said!r})" if said else "")
    if stop_now():   # (the box up: cancelled, the item back in its slot)
        _cancel_to_sell(hwnd, at)
        MISS_MOVED[0] = False
        return False, STOPPED
    # (The box opens with the count at 1 and the price empty: one backspace for the count, none for the price (were 3 and
    # 2: ~70 keys a store for nothing; owner, 2026-11-29: "reduce useless inputs"); a misread retype below clears all.)
    fields = [(TO_SELL_PRICE, e["price"], 0)]
    count_typed = e["kind"] not in ("NX", "equip") or e["count"] != 1   # (a piece: the count stays 1; a scroll's is always
    if count_typed:                                                       #  typed: x1 left as it opened didn't list, 2026-11-29)
        fields.append((TO_SELL_COUNT, e["count"], 3))
    random.shuffle(fields)   # (either first, as a person might: each field is clicked before it's typed in)
    for (fx, fy), value, width in fields:
        set_field(hwnd, at[0] + fx, at[1] + fy, value, width=width)
    # (the hand left on the price field covers its last digits: "11999" read "119", 00:21: moved on to OK, where it
    #  goes next and well under the fields; it was parked on the status bar and brought back)
    jx, jy = TO_SELL_BTN_JITTER
    ok_at = (at[0] + TO_SELL_OK[0] + random.randint(-jx, jx), at[1] + TO_SELL_OK[1] + random.randint(-jy, jy))
    left, top, _, _ = sr.client_rect(hwnd)

    def off_fields():   # (the glide at LIST_PACE as before, then a short rest for the box to redraw; owner, 2026-11-28:
        sr.move_mouse(left + ok_at[0], top + ok_at[1])   #  "keep the old speed for the drag but make the click a little
        time.sleep(random.uniform(0.07, 0.13))           #  faster")

    def read_back(f):   # (only what was typed: a piece's count opens at 1 and stays. Each field's OCR ~1 s here, a
        # lone "1" often more looks: the hand rested 2-6 s on OK before every click; owner, 2026-11-29: "the pause on ok is
        # weird. please shorten it to a reasonable human wait". Every price and count is still checked by the game
        # server's list before the store opens: verify_listings)
        return (field_digits(f, at, 0, e["count"]) if count_typed else "1"), field_digits(f, at, 20, e["price"])

    # (owner, 2026-11-29: "packet confirmation instead of ocr for as many things as possible ... ocr as a fallback": with
    #  the client's side recorded, its message at OK says what was listed, so the box isn't read before OK; else, or once
    #  a listing went in wrong this run, the box is read back as before)
    import packet_shop
    by_packet = held is not None and PUT_CHECK[0] and packet_shop.client_recorded()
    off_fields()
    if by_packet:
        time.sleep(random.uniform(*GLANCE_S))
        got_count, got_price = str(e["count"]), str(e["price"])
    else:
        f = sr.grab(hwnd)
        got_count, got_price = read_back(f)
    if got_count != str(e["count"]) or got_price != str(e["price"]):
        # once more, typed again (a key can be missed), before cancelling; the box saved to look at
        miss = os.path.join(sr.CAPTURE_DIR, "store_misses")
        os.makedirs(miss, exist_ok=True)
        cv2.imwrite(os.path.join(miss, f"{time.strftime('%H%M%S')}_to_sell.png"), f[at[1]:at[1] + 140, at[0]:at[0] + 240])
        if got_count != str(e["count"]):
            set_field(hwnd, at[0] + TO_SELL_COUNT[0], at[1] + TO_SELL_COUNT[1], e["count"], width=6)
        if got_price != str(e["price"]):
            set_field(hwnd, at[0] + TO_SELL_PRICE[0], at[1] + TO_SELL_PRICE[1], e["price"])
        off_fields()
        f = sr.grab(hwnd)
        got_count, got_price = read_back(f)
    if got_count != str(e["count"]) or got_price != str(e["price"]):
        _cancel_to_sell(hwnd, at)   # (nothing listed)
        return False, f"the box reads count {got_count!r} price {got_price!r}, not {e['count']} / {e['price']}: cancelled"
    if stop_now():   # (typed, not OK'd: cancelled; after OK the listing is finished, under 2 s)
        _cancel_to_sell(hwnd, at)
        MISS_MOVED[0] = False
        return False, STOPPED
    sr.HUMAN_PACE[0] = OK_PACE
    t_ok = time.time()
    sr.click(hwnd, ok_at[0], ok_at[1], placed=True)
    sr.HUMAN_PACE[0] = LIST_PACE
    how = "box read back"
    if by_packet:
        put = packet_shop.put_since(t_ok, PUT_WAIT_S)   # (tab, slot, bundles, each, price)
        if put is not None and (put[2], put[4]) != (e["count"], e["price"]):
            PUT_CHECK[0] = False
            return False, f"{MISLISTED}: the client's message put {put[2]} in at {put[4]:,}, not {e['count']} at {e['price']:,}"
        if put is not None and (put[0], put[1]) != (TAB_NO[e["tab"]], e["slot"] + 1):   # (another item picked: a scroll
            return False, (f"{MISLISTED}: the client's message put tab {put[0]} slot {put[1]} in, not "   # that missed)
                           f"{e['tab']} slot {e['slot'] + 1}")
        how = "listed as typed (the client's own message)" if put is not None else "OK'd unread (no client message)"
    if held is not None:   # (the game server's answer, ~0.1 s after OK: the slot emptied or its count down)
        for _ in range(40):
            time.sleep(0.05)
            now = _server_units(e["tab"], e["slot"], e["item_id"])
            if now is not None and now <= units_before - e["count"]:
                return True, f"{how}, OK'd, and the units left the inventory (the game server's data)"
    # Listed only if the units left the inventory slot (09:58: "OK'd" but Bunny Earmuffs never reached the store); a
    # box the game shows instead is read, photographed and closed safely
    for _ in range(20):
        time.sleep(0.1)
        f = sr.grab(hwnd)
        if find(f, TO_SELL) is not None:
            continue
        park(hwnd)
        time.sleep(0.15)
        f = sr.grab(hwnd)
        left = slot_count(f, inv, i) if occupied(f, inv, i) else 0
        if left <= units_before - e["count"]:
            return True, "box read back, OK'd, and the units left the inventory"
        said = store_box(hwnd)
        _shot("not_listed")
        clear_cursor(hwnd, inv)
        return False, ("not listed: " + (f"the game said {said!r}" if said else
                                          f"the slot still holds {left} (had {units_before})"))
    _shot("to_sell_stuck")
    return False, "the TO SELL box didn't close after OK"


def _row_is(r, name, price, count):
    """count None: any count shown (a set of stars or bullets shows its stars, not 1)."""
    shown = re.sub(r"(\.+|…)$", "", r["item_name"]).rstrip()
    return ((r["item_name"] == name or name.startswith(shown)) and r["price"] == price
            and (count is None or (r["quantity"] or 1) == count))


def _a_set(item_id):
    """A throwing-star or bullet set (trade_items.RECHARGE): sold one a set, its row in the store window shows the stars in
    it (2026-12-09 13:28, Brahma after the patch, the packet path off: 'Steely Throwing Knives' x1000 for the one set
    listed, the store left unopened)."""
    return item_id is not None and int(item_id) // 10000 in trade_items.RECHARGE


TAKEOUT_WAIT_S = 1.0   # after a failed listing, up to this long for the client's take-out message (sent at the clean-up)
_TAKEN = set()         # the take-out messages already handled (their time_ns)


def taken_out(added, since, before=0):
    """The listings of `added` that a failed listing's clicks took back out of our store (a missed pick-up, the click
    meant for the drop picked a listed item up, and the cursor's clean-up put it in the inventory; owner, 2026-11-28:
    "it dragged an item back from shop to inventory too ... fix it"). By the client's own take-out message first (C
    shop_buy action 1, its place in the store's list), waited for up to TAKEOUT_WAIT_S: the server doesn't send our
    store's list again after a take-out, so an Overall Armor STR Scroll taken out at 08:47:45 on 2026-11-29 was missed
    and left out (owner: "wait for packet take out to ensure it. and have what we have right now as fallback"). The
    places count from the store's first row: `before` rows were up before the fill, then `added` in order. Without the
    client's side recorded: the game server's newest list of our store (packet_shop.store_list; since: when the
    filling began, the store empty then), read again for up to 0.5 s. [] when nothing was taken out, None when not
    known."""
    try:
        import packet_shop
    except Exception:   # noqa: BLE001
        return None
    end = time.time() + TAKEOUT_WAIT_S
    while True:
        outs = packet_shop.takeouts_since(since)
        if outs is None:
            break   # (the fallback below)
        new = [o for o in outs if o[0] not in _TAKEN]
        if new or time.time() >= end:
            cur, out = [None] * before + list(added), []
            for t, place in new:
                _TAKEN.add(t)
                if 0 <= place < len(cur):
                    r = cur.pop(place)
                    if r is not None:
                        out.append(r)
            return out
        time.sleep(0.05)
    out = None
    for _ in range(6):
        try:
            got = packet_shop.store_list(since)
        except Exception:   # noqa: BLE001
            got = None
        if got is None:
            return out
        have = Counter(got)
        out = []
        for e in added:
            k = (e["item_id"], e["count"], e["price"])
            if have[k] > 0:
                have[k] -= 1
            else:
                out.append(e)
        if out:
            return out
        time.sleep(0.1)
    return out


def verify_listings(hwnd, listings, listed=(), since=None):
    """The store's whole list, checked once after the last listing: exactly what was there before (listed) and the
    planned listings, each at its price and count. (ok, problems). since (when the filling began; a store empty
    before it): by the game server's own list of our store when it sent one (packet_shop.store_list: item ids, units
    and prices, nothing read on the screen; owner, 2026-11-25: "maximally incorporate the packets"), else as read.
    A planned listing missing from the store is left out, still ok (problems name it): everything the store does list
    is planned, at its price (owner, 2026-11-28, a scroll a missed click took back out: "its ok if it happens but no
    need to get stuck here. just finish the shop"); a row not planned, or at another price or count, is not ok."""
    got = None
    if since is not None and not listed:
        try:
            import packet_shop
            got = packet_shop.store_list(since)
        except Exception:   # noqa: BLE001  (the screen then)
            got = None
    if got is not None:
        want = sorted((e["item_id"], e["count"], e["price"]) for e in listings)
        for _ in range(20):   # (the list follows the inventory's change by ~0.1 s: checked the moment the last item
            if sorted(got) == want:   # left the inventory, it was one listing short, 2026-11-25 08:34)
                return True, []
            time.sleep(0.1)
            got = packet_shop.store_list(since) or got
        if got and not Counter(got) - Counter(want):
            missing = Counter(want) - Counter(got)
            return True, [f"{e['name']} x{e['count']} at {e['price']:,}: not in the store, left out" for e in listings
                          if missing[(e["item_id"], e["count"], e["price"])] > 0]
        return False, [f"the game server lists our store as {sorted(got)}, not the planned {want}"]
    rows, a = store_all_rows(hwnd)
    if a is None:
        return False, ["the store window isn't open"]
    want = [(r["item_name"], r["price"], r["quantity"] or 1, r.get("item_id")) for r in listed] + \
           [(e["name"], e["price"], e["count"], e.get("item_id")) for e in listings]
    problems = []
    if len(rows) != len(want):
        problems.append(f"the store shows {len(rows)} listings, not {len(want)}")
    left = list(rows)
    for name, price, count, iid in want:
        hit = next((r for r in left if _row_is(r, name, price, None if _a_set(iid) else count)), None)
        if hit is None:
            problems.append(f"{name} x{count} at {price:,} isn't in the store's list")
        else:
            left.remove(hit)
    for r in left:
        problems.append(f"the store shows {r['item_name']!r} x{r['quantity'] or 1} at "
                        f"{'?' if r['price'] is None else format(r['price'], ',')}, not planned")
    if rows and not left:   # (only planned rows: the missing ones left out)
        return True, [p.replace("isn't in the store's list", "not in the store, left out") for p in problems
                      if "isn't in the store's list" in p]
    return not problems, problems


# ---------- stage 4: a spot, the permit, the name, open ----------
PERMIT_ICON = cv2.imread(os.path.join(sr.ROOT, "templates", "store_permit_icon.png"))[:22]   # (above the count digit)


def permit_slot(hwnd):
    """The Cash tab slot holding the store permit: by its icon (the tooltip's OCR missed "permit" once, 2026-10-12
    01:05: "no store permit found"), else the slot whose tooltip's title says permit; or None."""
    inv = ensure_open(hwnd)
    if inv is None:
        raise RuntimeError("the ITEM INVENTORY didn't open")
    click_tab(hwnd, inv, "cash")
    tab_to_top(hwnd, inv)
    park(hwnd)
    time.sleep(0.3)
    frame = sr.grab(hwnd)   # (once: the occupied slots and the tooltips' background)
    for i in range(COLS * ROWS):
        x, y = slot_xy(inv, i)
        cell = frame[y:y + 22, x:x + SLOT_SIZE]
        if cell.shape[:2] == PERMIT_ICON.shape[:2] and                 cv2.matchTemplate(cell, PERMIT_ICON, cv2.TM_CCOEFF_NORMED).max() >= 0.85:
            return i
    for i in [i for i in range(COLS * ROWS) if occupied(frame, inv, i)]:
        ref = frame
        x, y = slot_xy(inv, i)
        cx, cy = x + SLOT_SIZE // 2, y + SLOT_SIZE // 2
        left, top, _, _ = sr.client_rect(hwnd)
        sr.move_mouse(left + cx, top + cy)
        found = tooltip_at(hwnd, cx, cy, ref)
        title = sr.tooltip_title_text(found[0]) if found and found[0] is not None else ""
        if "permit" in title.lower():
            return i
    return None


_PERMIT = []


def permit(hwnd):
    """The permit's Cash tab slot, looked up once a run (the inventory isn't opened in every room: owner, 2026-10-12)."""
    if not _PERMIT:
        for attempt in range(2):   # (once more: not found in a run while found at once on its own, 2026-10-12 01:06)
            slot = permit_slot(hwnd)
            if slot is None:
                miss = os.path.join(sr.CAPTURE_DIR, "inventory_misses")
                os.makedirs(miss, exist_ok=True)
                cv2.imwrite(os.path.join(miss, f"{time.strftime('%H%M%S')}_no_permit_{attempt}.png"), sr.grab(hwnd))
            close_inventory(hwnd)
            if slot is not None:
                break
            time.sleep(0.5)
        if slot is None:
            return None
        _PERMIT.append(slot)
    return _PERMIT[0]


def reopen_here(hwnd, log=print):
    """Reprice: close our store and open it again at once on the same spot (the permit found first, while the store is
    still up; owner, 2026-10-12: "open the shop asap first right after closing or you will lose a spot": 13 s of
    reading the inventory first, and it was gone). True with the (empty) store window up and named.
    The permit is readied while the store stands only if the inventory is open already (with a store window up no I is
    pressed: it goes into the title field, the Mac's 'iiii'); else right after the close. The Mac: the permit may open
    the store window at once (its name typed in it) instead of the name box (2026-10-17)."""
    ready = None
    if find_inventory(sr.grab(hwnd)) is not None:
        ready = ready_permit(hwnd)
    if not close_store(hwnd):
        log("  the store didn't close")
        return False
    if _still_ready(hwnd, ready) is None:
        ready = ready_permit(hwnd)
    got, box = try_open_here(hwnd, None, ready=ready)
    log(f"  reopening on the same spot: {got}")
    if got == "window":
        set_title(hwnd, box, log)
        return True
    if got != "named":
        return False
    got = name_store(hwnd, box, log)
    log(f"  named: {got}")
    return got == "open"


def ready_permit(hwnd):
    """The inventory opened on the Cash tab's first rows and the permit found there by its icon, the inventory LEFT OPEN:
    (its anchor, the permit's slot) for try_open_here(ready=...), or None (not seen). A handover does this while the old
    store still stands, so once it's closed only the double-click is left (owner, 2026-10-16: "two checks of the
    inventory and inventory permit before clicking it and opening a new shop")."""
    inv = ensure_open(hwnd)
    if inv is None:
        return None
    known = server_permit_slot()
    if known is not None and is_permit(sr.grab(hwnd), inv, known):   # (the Cash tab shown already: no tab click)
        return inv, known
    click_tab(hwnd, inv, "cash")
    tab_to_top(hwnd, inv)
    if known is not None:   # (the game server's data: no look for its icon, the cursor not parked for one)
        return inv, known
    park(hwnd)
    time.sleep(0.15)
    f = sr.grab(hwnd)
    found = [i for i in range(COLS * ROWS) if is_permit(f, inv, i)]
    return (inv, found[0]) if found else None


def _still_ready(hwnd, ready):
    """ready_permit's inventory still where it was with the permit's icon in that slot (one look): its anchor, or None."""
    if not ready:
        return None
    f = sr.grab(hwnd)
    a = find_inventory(f)
    inv, slot = ready
    if a is None or abs(a[0] - inv[0]) > 3 or abs(a[1] - inv[1]) > 3 or not is_permit(f, a, slot):
        return None
    return a


def _box_by_text(hwnd, wait_s=2.0):
    """After the permit, when no known picture showed (the Mac: its boxes are drawn a little differently): our store
    window ("window", anchor); a message box read by OCR: the name box ("named", None: the name is typed with no click,
    the field has the keys) or the refusal ("refused", its OK pressed); None (nothing yet). Owner, 2026-10-16: a good
    spot lost, the name box unrecognised (Windows' picture) and closed as unknown, no name typed."""
    import room_crawler
    end = time.time() + wait_s
    while True:
        f = sr.grab(hwnd)
        a = sr.find_anchor(f)
        if a is not None and is_own_store(f, a):
            return "window", a
        ok = room_crawler.popup_ok_button(f)
        if ok is not None:
            text = re.sub(r"\s+", " ", room_crawler.popup_text(f, ok)).lower()
            try:   # (the box kept: its own picture can be cut from it)
                p = sr.capture_path("store_boxes", what="box_" + re.sub(r"[^a-z]+", "_", text)[:40])
                os.makedirs(os.path.dirname(p), exist_ok=True)
                cv2.imwrite(p, f)
            except Exception:   # noqa: BLE001
                pass
            if "name" in text:
                return "named", None
            if "open a store" in text or "can't" in text or "cannot" in text or "cant" in text:
                import trade
                trade._click_rel(hwnd, (ok[0] - CANT_OPEN_OK[0], ok[1] - CANT_OPEN_OK[1]), CANT_OPEN_OK, jitter_x=2,
                                 jitter_y=1)
                time.sleep(0.3)
                return "refused", None
            return None   # (another box: try_open_here closes it)
        if time.time() > end:
            # (no OK button found: the text where the game's boxes come up, the screen's middle)
            h_, w_ = f.shape[:2]
            mid = re.sub(r"\s+", " ", sr.ocr_text(f[h_ // 2 - 60:h_ // 2 + 40, w_ // 2 - 160:w_ // 2 + 160])).lower()
            return ("named", None) if "name of your store" in mid or "enter the name" in mid else None
        time.sleep(0.1)


def try_open_here(hwnd, slot=None, ready=None, keep_inventory=False):
    """Double-click the permit: ("named", box) with the name box up, ("refused", None) after closing the game's
    "You can't open a store here", or ("nothing", None). The permit is found by its icon on the Cash tab opened to use
    it (owner, 2026-10-13: no separate look at the permit before each room's tries: wasted time); slot (or permit())
    only when the icon isn't seen. ready (ready_permit's, still so): straight to the double-click. keep_inventory: a
    refusal leaves the inventory open on the permit (a handover's next try is the double-click again)."""
    inv = _still_ready(hwnd, ready)
    if inv is not None:
        slot = ready[1]
    else:
        inv = ensure_open(hwnd)
        if inv is None:
            raise RuntimeError("the ITEM INVENTORY didn't open")
        found = [server_permit_slot()]
        if found[0] is None or not is_permit(sr.grab(hwnd), inv, found[0]):   # (shown already: no tab click)
            click_tab(hwnd, inv, "cash")
            tab_to_top(hwnd, inv)
        if found[0] is None:   # (not known by the game server's data: its icon looked for)
            park(hwnd)
            time.sleep(0.15)
            f = sr.grab(hwnd)
            found = [i for i in range(COLS * ROWS) if is_permit(f, inv, i)]
        if found:
            slot = found[0]
        elif slot is None:
            slot = permit(hwnd)
            if slot is None:
                return "nothing", None
            inv = ensure_open(hwnd)
            if inv is None:
                raise RuntimeError("the ITEM INVENTORY didn't open")
            click_tab(hwnd, inv, "cash")
    x, y = slot_xy(inv, slot)
    sr.click(hwnd, x + SLOT_SIZE // 2, y + SLOT_SIZE // 2, double=True, jitter_x=8, jitter_y=8)
    k, at = wait_for(hwnd, [NAME_PROMPT, CANT_OPEN], 1.0 if sr.gio.WINE else BOX_WAIT_S)
    if k is None:   # (the Mac, Linux: the store window at once, or a box its pictures don't know: read by its text)
        got = _box_by_text(hwnd)
        if got is not None:
            if got[0] == "refused" and not keep_inventory:
                close_inventory(hwnd)
            return got
    if k == 0:
        return "named", at
    if k == 1:
        if sr.gio.WINE:   # (the Mac, and Linux: OK hovered then pressed; its own picture, store_cant_open_here_mac.png:
            import trade               #   Windows' scored 0.50 there, the box stayed up and every key after it was
            trade._click_rel(hwnd, at, CANT_OPEN_OK, jitter_x=2, jitter_y=1)   # lost, Brahma 2026-10-16 16:13)
        else:
            sr.click(hwnd, at[0] + CANT_OPEN_OK[0], at[1] + CANT_OPEN_OK[1], jitter_x=3, jitter_y=2)
        time.sleep(0.3)
        if not keep_inventory:
            close_inventory(hwnd)
        return "refused", None
    import room_crawler   # (a message box we don't know: closed, or every key after it is lost: walking back, M, the
    try:                  #   next room; Brahma 2026-10-16 16:13, the refusal unrecognised and left up)
        room_crawler.dismiss_popup(hwnd)
    except Exception:   # noqa: BLE001  (BoxLeftOpen: the next step finds it)
        pass
    if not keep_inventory:
        close_inventory(hwnd)
    return "nothing", None


def _poll(fn, timeout, step=0.03):
    """fn() until it returns something truthy (or timeout): that value, else None."""
    end = time.time() + timeout
    while True:
        v = fn()
        if v or time.time() >= end:
            return v or None
        time.sleep(step)


def try_permit_fast(hwnd, keep_inventory=False):
    """try_open_here, as fast as the owner does it (owner, 2026-10-18: "you shouldn't be slower than me ... a fast but
    still fully accurate permit open logic"): every step waits only until the screen shows it happened, instead of fixed
    pauses; the cursor glides at hover speed, never jumps (owner, 2026-10-18: "dont do mouse jumps. you still have to
    hover. but just make it the faster hover speed we have"); the Cash tab clicked and scrolled only when the permit isn't in
    view already. The same checks: the permit found by its icon before the double-click, the name box or the refusal
    recognised by its picture before anything is pressed. Falls back to try_open_here when the icon isn't seen.
    Returns as try_open_here: ("named", box), ("refused", None) or ("nothing", None)."""
    if sr.gio.WINE:   # (the Mac's boxes and wheel differ, and Linux's under Wine: the Mac's careful way, as before)
        return try_open_here(hwnd, keep_inventory=keep_inventory)
    fast, sr.FAST = sr.FAST, False   # (glides, even on a FAST buy order trip)
    try:
        find_permit = lambda f, a: next((i for i in range(COLS * ROWS) if is_permit(f, a, i)), None)
        inv = find_inventory(sr.grab(hwnd))
        if inv is None:
            if _store_window_up(sr.grab(hwnd)):
                return try_open_here(hwnd, keep_inventory=keep_inventory)
            sr.press_key("i")
            inv = _poll(lambda: find_inventory(sr.grab(hwnd)), 1.0)
            if inv is None:
                raise RuntimeError("the ITEM INVENTORY didn't open")
        f = sr.grab(hwnd)
        slot = find_permit(f, inv)
        if slot is None:   # (another tab, or the tab scrolled down: Cash, then its first rows)
            sr.click(hwnd, inv[0] + TABS["cash"][0], inv[1] + TABS["cash"][1])
            park(hwnd)
            slot = _poll(lambda: find_permit(sr.grab(hwnd), inv), 0.4)
            if slot is None and not tab_at_top(hwnd, inv):
                left, top, _, _ = sr.client_rect(hwnd)
                x, y = slot_xy(inv, COLS * ROWS // 2)
                sr.move_mouse(left + x + SLOT_SIZE // 2, top + y + SLOT_SIZE // 2)
                time.sleep(0.05)
                for _ in range(TAB_TOP_NOTCHES):
                    sr.gio.wheel_up()
                    time.sleep(0.03)
                    if tab_at_top(hwnd, inv):
                        break
                park(hwnd)
                slot = _poll(lambda: find_permit(sr.grab(hwnd), inv), 0.4)
        if slot is None:
            return try_open_here(hwnd, keep_inventory=keep_inventory)   # (the slow, careful way)
        x, y = slot_xy(inv, slot)
        sr.click(hwnd, x + SLOT_SIZE // 2, y + SLOT_SIZE // 2, double=True)
        k, at = wait_for(hwnd, [NAME_PROMPT, CANT_OPEN], BOX_WAIT_S)
        if k == 0:
            return "named", at
        if k == 1:
            sr.click(hwnd, at[0] + CANT_OPEN_OK[0], at[1] + CANT_OPEN_OK[1])
            _poll(lambda: wait_for(hwnd, [CANT_OPEN], 0.01)[0] is None, 0.6)   # (the box gone)
            if not keep_inventory and find_inventory(sr.grab(hwnd)) is not None:
                sr.press_key("i")
                _poll(lambda: find_inventory(sr.grab(hwnd)) is None, 0.6)
            return "refused", None
        import room_crawler   # (a box its pictures don't know: closed, as try_open_here does)
        try:
            room_crawler.dismiss_popup(hwnd)
        except Exception:   # noqa: BLE001
            pass
        if not keep_inventory:
            close_inventory(hwnd)
        return "nothing", None
    finally:
        sr.FAST = fast


CLOSE_CONFIRM = _template("store_close_confirm.png")    # "Are you sure you want to close your store?" (its text)
CLOSE_STORE_BTN = (41, 59)                               # from the store window's anchor, under OPEN STORE
CLOSE_OK = (166, 76)                                     # the close box's OK, from its text's top-left (x 137..179,
CLOSE_CANCEL = (207, 76)                                 # y 69..82; its CANCEL x 186..228; :8 2026-11-28)


CLOSE_BUTTON = _template("store_close_button.png")    # our own store's CLOSE STORE (a visitor's window has none)


def is_own_store(frame, anchor):
    """True if the shop window at anchor is our own store (its CLOSE STORE button: ours 0.88-1.0, 66 other shops'
    windows 0.70 at most, 2026-10-12)."""
    area = frame[anchor[1] + 45:anchor[1] + 75, anchor[0] - 5:anchor[0] + 90]
    return area.shape[0] >= CLOSE_BUTTON.shape[0] and area.shape[1] >= CLOSE_BUTTON.shape[1] and         float(cv2.matchTemplate(area, CLOSE_BUTTON, cv2.TM_CCOEFF_NORMED).max()) >= 0.8


OPENED_RB_MAX = 60   # OPEN STORE's red minus blue: active (set up, not opened) ~133, greyed once the store is open ~13


def store_opened(frame, anchor):
    """True if our store window at anchor is OPENED: its OPEN STORE button greyed. One only set up (the permit used and
    named, items being listed, OPEN STORE not pressed yet) shows it orange like CLOSE STORE (measured on
    captures/store_misses/070405 vs captures/store_full_frame.png: 133 vs 13). is_own_store is True for both: a
    restart after a failed listing took a set-up store for an open one (review H2, 2026-10-12)."""
    if not is_own_store(frame, anchor):
        return False
    x, y = anchor[0] + OPEN_STORE_BTN[0], anchor[1] + OPEN_STORE_BTN[1]
    c = frame[max(0, y - 6):y + 6, max(0, x - 30):x + 30].reshape(-1, 3).astype(int)
    if not len(c):
        return False
    b, g, r = c.mean(axis=0)
    return float(r - b) < OPENED_RB_MAX


ON_GONE = [None]   # a callable run the moment close_store sees our booth gone (money_swap's handover: "given" posted)


CLOSE_OK_AGAIN_S = 0.6   # a buy trip's OK clicked if the box is still up this long after its Enter (not taken)
CLOSE_TIMES = []         # the last close's steps: [(what, seconds from its start)] (task_runner logs them)


def _press_close_ok(hwnd, at, enter=False):
    """The close box's OK. enter: Enter instead, the box seen up (owner, 2026-12-04: "speed up the buy order with
    pressing enters anywhere ... everytime there is an ok choice most of the time if you press enter it would accept
    that too"): close_store's first answer on a buy trip; never with no box seen (an Enter then opens the chat). On a
    buy trip (sr.rush()) else a plain click at the trip's pace (owner, 2026-12-04: "faster store close": the lit wait
    below, up to 1 s, and its 0.25 s hold were the slow part of closing for an order); else, on the Mac and Linux,
    hovered until lit, then pressed, as the open box's (its picture the Mac's own, store_close_confirm_mac.png: Windows'
    scored 0.56 there, Brahma 2026-10-16 16:08)."""
    if enter:
        sr.press_key("enter")
    elif sr.gio.WINE and not sr.rush():
        import trade
        trade._click_rel(hwnd, at, CLOSE_OK, *DIALOG_OK_JITTER)
    else:
        sr.click(hwnd, at[0] + CLOSE_OK[0], at[1] + CLOSE_OK[1], jitter_x=3, jitter_y=2)


def _record_sales():
    """Our store's sales from the game server's SOLD ITEMS list: logged at each close, after it (owner, 2026-12-04: not
    before, holding the close up), so a sale since the last 10 s log isn't lost (audit 2026-11-29: Tania Gloves, Fluffy
    Cat Hood, Mokbi Throwing Stars): only the next store's set-up replaces that list in the recording."""
    try:
        import store_policy
        store_policy.record_packet_sales(print)
    except Exception as e:   # noqa: BLE001  (logging never holds up the close)
        print(f"  store sales not logged at its close: {type(e).__name__}: {e}")


def close_store(hwnd):
    """CLOSE STORE and its confirmation (the unsold items go back to the inventory): True once the store window is
    gone (or there was none). The box closes by itself after a while (2026-10-12 00:33), so it's answered at once.
    CLOSE_TIMES has its steps."""
    t0 = time.time()
    CLOSE_TIMES[:] = []
    f = sr.grab(hwnd)
    a = sr.find_anchor(f)
    if a is None:
        return True
    if not is_own_store(f, a):
        return False   # (another player's shop window: nothing of ours to close)
    stamp = time.strftime("%m%d_%H%M%S")
    for again in (False, True):
        if again:   # (no box: the window moved since it was seen, found again and clicked once more; 2026-11-30 21:45 on
            a = sr.find_anchor(sr.grab(hwnd))   # :8, a held mouse button dragged it up-left and the click missed it)
            if a is None:
                return True
        sr.click(hwnd, a[0] + CLOSE_STORE_BTN[0], a[1] + CLOSE_STORE_BTN[1], jitter_x=STORE_BTN_JITTER[0],
                 jitter_y=STORE_BTN_JITTER[1])
        if not again:
            _closed_shot(f, stamp, "open")   # (our store up, at its spot: the frame from before the click, saved while
        k, at = wait_for(hwnd, [CLOSE_CONFIRM])   # the box comes)
        if at is not None:
            break
    else:
        _record_sales()
        return False
    CLOSE_TIMES.append(("box", time.time() - t0))
    _press_close_ok(hwnd, at, enter=sr.rush())   # (a buy trip: Enter on the box, OK clicked below if it stays)
    t_ok, again = time.time(), False
    CLOSE_TIMES.append(("Enter" if sr.rush() else "OK", t_ok - t0))
    deadline = t_ok + 3.0
    while time.time() < deadline:
        time.sleep(0.04 if sr.rush() else 0.1)
        f = sr.grab(hwnd)
        if sr.find_anchor(f) is None:
            CLOSE_TIMES.append(("gone", time.time() - t0))
            if ON_GONE[0] is not None:   # (a handover: the new shop told the moment our booth is gone, before the pause
                try:                      #  and the picture below; owner, 2026-10-17: the gap is when the spot can be lost)
                    ON_GONE[0]()
                except Exception:   # noqa: BLE001  (not told now: the caller tells it after, as before)
                    pass
            if not sr.RUSH:   # (a buy order waits: no pause, the picture as it is)
                time.sleep(0.4)   # (the booth gone from the view)
                f = sr.grab(hwnd)
            _closed_shot(f, stamp, "closed", record=True)
            if sr.RUSH:   # (a buy order waits: logged while we walk out)
                threading.Thread(target=_record_sales, daemon=True).start()
            else:
                _record_sales()
            return True
        if sr.rush() and not again and time.time() - t_ok >= CLOSE_OK_AGAIN_S and find(f, CLOSE_CONFIRM) is not None:
            again = True   # (the box still up: the Enter wasn't taken, its OK clicked)
            CLOSE_TIMES.append(("OK clicked", time.time() - t0))
            _press_close_ok(hwnd, at)
    _record_sales()
    return False


CLOSED_DIR = os.path.join(sr.ROOT, "captures", "store_closed")   # every store closed: the view before and after
CLOSED_LOG = os.path.join(sr.ROOT, "logs", "store_closed.jsonl")


def _closed_shot(frame, stamp, what, record=False):
    """A store we close (owner, 2026-10-15: "each time you close a shop, save a screenshot of that. that atleast tells
    you what a successful spot looks like"): the view with our store up ("open") and just after it's gone ("closed": the
    character on the spot, the stores around it), in CLOSED_DIR; with record, a line in CLOSED_LOG (where it stood,
    when it opened, the shots), for the spot finding to learn from. Never in the way of closing: written in the
    background (a PNG of the screen took ~50-100 ms before the walk out)."""
    closed_at = datetime.now().isoformat(timespec="seconds")
    threading.Thread(target=_write_closed_shot, args=(frame, stamp, what, record, closed_at), daemon=True).start()


def _write_closed_shot(frame, stamp, what, record, closed_at):
    try:
        where = store_location()
        os.makedirs(CLOSED_DIR, exist_ok=True)
        tag = f"ch{where[0]}_fm{where[1]}" if where else "unknown"
        path = os.path.join(CLOSED_DIR, f"{stamp}_{tag}_{what}.png")
        cv2.imwrite(path, frame)
        if record:
            opened = None
            try:
                import store_watch
                ts = store_watch.opened_since(now_if_unknown=False)
                opened = datetime.fromtimestamp(ts).isoformat(timespec="seconds") if ts else None
            except Exception:   # noqa: BLE001
                pass
            rec = {"closed_at": closed_at, "opened_at": opened,
                   "channel": where[0] if where else None, "room": where[1] if where else None,
                   "shot_open": os.path.join(CLOSED_DIR, f"{stamp}_{tag}_open.png"), "shot_closed": path}
            with open(CLOSED_LOG, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")
    except Exception:   # noqa: BLE001
        pass


def name_store(hwnd, at, log=print):
    """The name box is up (at: its prompt): type store_name(), Enter. "open" once the store window shows; "refused" when
    the game says "You can't open a store here" only now (its OK clicked: the name box comes for a spot it then
    refuses, 2026-10-12 00:55, booths 167 and 171 px either side); "error" when neither shows."""
    if at is not None and not sr.gio.WINE:   # (the Mac, Linux, or found by its text: no click, the field has the
        sr.click(hwnd, at[0] + NAME_FIELD[0], at[1] + NAME_FIELD[1], jitter_x=10, jitter_y=1)   # keys already)
    name = store_name()
    log(f"  the store's name: {name}")
    type_text(name, NAME_PACE)
    sr.press_key("enter")
    for _ in range(130):   # (~4 s, a look every ~30 ms: the store window or the refusal seen at once)
        time.sleep(0.01)
        f = sr.grab(hwnd)
        if sr.find_anchor(f) is not None:
            # (a plan names only the store it was made for: a relist reopened with the last store's plan of 18 equips,
            #  listed 9 scrolls too and was named "Equips"; Brahma 2026-12-11 08:15, owner: "it had eq and scrolls. it
            #  should just be named items")
            PLANNED_KINDS[0] = None
            return "open"
        box = find(f, CANT_OPEN)
        if box is not None:
            if sr.gio.WINE:
                import trade
                trade._click_rel(hwnd, box, CANT_OPEN_OK, jitter_x=2, jitter_y=1)
            else:
                sr.click(hwnd, box[0] + CANT_OPEN_OK[0], box[1] + CANT_OPEN_OK[1], jitter_x=3, jitter_y=2)
            time.sleep(0.3)
            close_inventory(hwnd)
            return "refused"
    log("  named, but neither the store window nor a refusal showed")
    return "error"


TITLE_FIELD = (-72, -48)   # (from the store window's anchor) the title field above the window (the Mac, 2026-10-16)


def set_title(hwnd, anchor, log=print):
    """The Mac: the permit opens the store window straight away (no name box) with the keys in its title field: the
    name typed at once, nothing clicked first (2026-10-16: the stray I's went into it then; a click on the field
    and typing later changed nothing: the title is set when the store is made)."""
    name = store_name()
    type_text(name, NAME_PACE)
    PLANNED_KINDS[0] = None   # (the plan named this store only: name_store)
    log(f"  the store's title: {name}")


def open_store(hwnd):
    """OPEN STORE and its confirmation: True once the confirmation was answered, or the store is open already (OPEN
    STORE greyed: clicking it gives no confirmation)."""
    import packet_shop
    a = sr.find_anchor(sr.grab(hwnd))
    if a is None:
        return False
    if store_opened(sr.grab(hwnd), a):
        return True
    sr.click(hwnd, a[0] + OPEN_STORE_BTN[0], a[1] + OPEN_STORE_BTN[1], jitter_x=STORE_BTN_JITTER[0], jitter_y=STORE_BTN_JITTER[1])
    k, at = wait_for(hwnd, [OPEN_CONFIRM])
    if at is None:
        return False
    for _ in range(3):
        if sr.gio.WINE:   # (the Mac, Linux: a plain click on the box's OK didn't take, Brahma 2026-10-16 14:20;
            import trade  #  hovered until lit, then pressed and held, as the trade's buttons: it did)
            trade._click_rel(hwnd, at, CONFIRM_OK, *DIALOG_OK_JITTER)
        else:
            sr.click(hwnd, at[0] + CONFIRM_OK[0], at[1] + CONFIRM_OK[1], jitter_x=3, jitter_y=2)
        end = time.time() + 0.6   # (our store's sign opened, by the game server's own message: done; else, as before,
        while time.time() < end:  #  the box gone from the screen; owner, 2026-11-29: packets first)
            if packet_shop.own_store_sign() == "opened":
                return True
            time.sleep(0.03)
        if find(sr.grab(hwnd), OPEN_CONFIRM) is None:
            return True
    return False


# ---------- stage 4b: a free spot, from what the crawls saw (owner, 2026-10-11 night: "you have a crap ton of saved
# screenshots of rooms ... that should tell you if a room has space ... and then try that space") ----------
# From the room's entrance (the view every crawl's look had: room_crawler.look_round after room_mover.enter_room), the
# stores' sign points line up by floor. A place (SPOT_BIN wide) where stores stood SPOT_MIN_SEEN times in earlier crawls
# is one the game allows (not on a portal or ladder); it's free when no store stands within MIN_GAP of it now, and we
# try the middle of each free stretch. (First version merged sign points 24 px apart into one spot: a whole stretch of
# floor became one spot at its middle, and two stores standing now covered every "spot": 0 free in 8 rooms, 23:28.)
# A store blocks across heights too (room 3: a store on the step above the bottom floor at x 940-1040 and one on the
# floor below it were never there together in 153 crawls; the owner: "that is actually not a real spot"). Which ones,
# the crawls tell (blocks_now): a store standing now blocks a spot if, in the crawls where a store stood at its place,
# one at the spot almost never stood too, though it would have often by chance. (A fixed rule, any store within
# MIN_GAP sideways and VERT_GAP up or down, left 0-18% chance of space in every room: booths' sign points sit higher
# than balloons' on one floor, and rooms 7-11 have a level ~90 px up whose stores stand over the ones below; it's only
# the fallback where the crawls saw too little.) Only the permit tells for sure: every try is saved (SPOT_LOG, with the stores around
# it), and a place the game refused that it never took is skipped after (owner: "each time you try a spot and it
# doesn't work you should save it and improve spot finding logic"). Our own sign lands SIGN_FROM_TAG from our name tag
# (owner's store, 2026-10-11: sign (359, 494), name tag centre (401, 582)).
def _tag_picture(n):
    """n's name-tag picture: on the Mac (and Linux, game_io.LOOK) its own first (name_tag_<n>_mac.png), else the shared
    one (trade._known_tag's rule; MM_PICTURES=windows: the Windows ones)."""
    mac = sr.gio.LOOK == "mac" and os.environ.get("MM_PICTURES") != "windows"
    for fname in ([f"name_tag_{n}_mac.png"] if mac else []) + [f"name_tag_{n}.png"]:
        p = os.path.join(sr.ROOT, "templates", fname)
        if os.path.exists(p):
            return cv2.imread(p, cv2.IMREAD_GRAYSCALE)
    return None


NAME_TAGS = {n: t for n in ("AMWF", "Thrifty", "Brahma", "Counterfeits", "Illusionists")
             if (t := _tag_picture(n)) is not None}   # (owner,
#   2026-10-12: two store accounts; Brahma the third, 2026-10-16; Counterfeits, :8 on linux-home-2-D, 2026-12-01: its
#   store found no spot, "our name tag isn't in view", without one; white letters, binarised. Illusionists, :6 on
#   mini-6, 2026-12-04: cut the same way from :6's screen, the status bar's name matching it 1.0, the others' 0.28-0.45)
STATUS_BAR_NAME = (735, 768, 300, 520)   # rows, columns of the status bar's character name (below the level)


def _local_cfg():
    """config.local.json as it stands ({} when there is none or it can't be read): never sync_client.load_config's
    exit for a config without the server's details."""
    try:
        import sync_client
        with open(sync_client.CONFIG, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _me_first():
    """Whose name tag to look for before the status bar has told: this PC's buyer/seller account (config trade_account)
    when there's a picture of it, else AMWF (as before)."""
    a = _local_cfg().get("trade_account")
    return a if a in NAME_TAGS else "AMWF"


_ME = [_me_first()]


def our_name(frame):
    """Which of our characters is logged in: the name the status bar shows (its letters as in a name tag); the last
    one seen when it can't be told."""
    y0, y1, x0, x1 = STATUS_BAR_NAME
    bar = ((frame[y0:y1, x0:x1].min(axis=2) > 190).astype(np.uint8) * 255)
    scores = {n: float(cv2.matchTemplate(bar, t, cv2.TM_CCOEFF_NORMED).max()) for n, t in NAME_TAGS.items()}
    best = max(scores, key=scores.get)
    if scores[best] >= 0.85:
        _ME[0] = best
    return _ME[0]
SIGN_FROM_TAG = (-42, -88)
MIN_GAP = 130        # neighbouring stores on one floor are 125-130 px apart at least (5th percentile, 1,787 crawls)
BAND_TOL = 25        # sign points this close in height are on the same floor
VERT_GAP = 150       # a store this close in height (and within MIN_GAP sideways) blocks a spot: under 150 px apart,
                     # stores within MIN_GAP sideways almost never stood together (all crawls: ~160 such pairs in rooms
                     # 1-6 against thousands 160-240 px apart, one floor up)
SPOT_LOG = os.path.join(sr.ROOT, "logs", "store_spots.jsonl")   # every permit try: where, what stood around, the answer
SPOT_BIN = 10        # the floor in stretches this wide
SPOT_MIN_SEEN = 3    # a stretch where stores stood this often: the game allows a store there
SCREEN_W = 1366
UNDER_MINIMAP = (160, 130)   # the room's minimap stays open (owner: "never toggle it"): what's left of x and above y
                             # of this corner is ignored (upper floors only; our floor is the bottom one)
SPOTS_TRIED = 4      # free spots tried in a room before it counts as full
NARROW_PX = 16      # a free stretch narrower than this (the walk lands within about +-8 px) is tried after the wider ones
CLIMB_SLACK = 8      # extra clearance a spot needs from the entrance view when reaching it takes a climb or a portal (owner: 8 px;
                     # openings of the 2026-10-13 test pass: the tightest, ch 12 room 7 middle, was 143 px)


def name_tag(frame):
    """Centre (x, y) of our character's name tag (white letters, the status bar left out), or None."""
    tag = NAME_TAGS[our_name(frame)]
    g = ((frame[:700].min(axis=2) > 190).astype(np.uint8) * 255)
    r = cv2.matchTemplate(g, tag, cv2.TM_CCOEFF_NORMED)
    _, best, _, at = cv2.minMaxLoc(r)
    return (at[0] + tag.shape[1] // 2, at[1] + tag.shape[0] // 2) if best >= 0.9 else None


def known_spots(db, room, sign_y):
    """[(x, times seen)] of the SPOT_BIN-wide stretches (x: the middle) of the floor at sign height sign_y where stores
    stood at least SPOT_MIN_SEEN times in the room's complete crawls (any channel: every channel's room N is the same
    map), left to right."""
    seen = {}
    for (x,) in db.execute("SELECT cs.x FROM crawl_shops cs JOIN crawls c ON c.id = cs.crawl_id "
                           "WHERE c.room = ? AND c.finished_all = 1 AND abs(cs.y - ?) <= ?", (room, sign_y, BAND_TOL)):
        seen[x // SPOT_BIN] = seen.get(x // SPOT_BIN, 0) + 1
    return [(b * SPOT_BIN + SPOT_BIN // 2, n) for b, n in sorted(seen.items()) if n >= SPOT_MIN_SEEN]


CELL = 10             # the occupancy grid's cell (px)
_OCC = {}


def occupancy(db, room):
    """[crawl, y cell, x cell] -> a store's sign point within a cell of there, in the room's complete crawls."""
    if room not in _OCC:
        ids, pts = {}, []
        for cid, x, y in db.execute("SELECT cs.crawl_id, cs.x, cs.y FROM crawl_shops cs JOIN crawls c ON c.id = cs.crawl_id "
                                    "WHERE c.room = ? AND c.finished_all = 1", (room,)):
            pts.append((ids.setdefault(cid, len(ids)), x, y))
        occ = np.zeros((len(ids), 768 // CELL + 1, SCREEN_W // CELL + 1), bool)
        for k, x, y in pts:
            yb, xb = _cell(y, occ.shape[1]), _cell(x, occ.shape[2])
            occ[k, max(0, yb - 1):yb + 2, max(0, xb - 1):xb + 2] = True
        _OCC[room] = occ
    return _OCC[room]


def _cell(v, n):
    return int(min(max(v // CELL, 0), n - 1))


def blocks_now(occ, xs, sign_y, store, gap=MIN_GAP):
    """Which candidate spots (sign x positions xs on the floor at sign_y) a store standing now (its sign point) blocks:
    within MIN_GAP sideways and VERT_GAP up or down; farther up or down (to 2 x VERT_GAP), within MIN_GAP sideways if
    the crawls where a store stood at its place had one at the spot together under a tenth as often as chance would
    give (with at least 5 such crawls and 2 by chance). (The crawls let stores closer in height through until the
    permit said otherwise, 2026-10-12 00:40: a booth 3 px aside and 26 px higher, its sign above a balloon's, and a
    store 95 px aside on the step 107 px up; the spots taken had none within these.)"""
    sx, sy = store
    near = np.abs(xs - sx) < gap
    dy = abs(sign_y - sy)
    if not near.any() or dy >= 2 * VERT_GAP:
        return np.zeros(len(xs), bool)
    if dy < VERT_GAP:
        return near
    if occ is None or len(occ) == 0:
        return np.zeros(len(xs), bool)
    at = occ[:, _cell(sign_y, occ.shape[1]), [_cell(x, occ.shape[2]) for x in xs]].astype(int)   # crawls x spots
    there = occ[:, _cell(sy, occ.shape[1]), _cell(sx, occ.shape[2])].astype(int)
    n, both = there.sum(), there @ at
    chance = n * at.mean(axis=0)
    return near & (n >= 5) & (chance >= 2) & (both <= 0.1 * chance)


# Learning where a store may open (owner, 2026-10-12: "testing and trying spots and see what is not allowed and what is
# allowed ... storing that into your shop opening algorithm ... iteratively improving and a logged thing"):
#  - shops: the crawls are 31,000+ placements the game allowed: within 150 px up or down, shops stand 123-146 px apart
#    sideways at the least (5th percentile per height band; 2026-10-12), farther up or down they stack freely; hence
#    MIN_GAP / VERT_GAP;
#  - players: learned from our tries (learn_rule): the gap that best tells our opened tries from refusals no shop
#    explains;
#  - places: a refusal neither shops nor players explain marks the place bad (bad_places).
# Every try is measured from where we stand (measure_here) and saved with its screenshot; the rule is rewritten to
# RULE_FILE after each try and read at the start of each search.
RULE_FILE = os.path.join(sr.ROOT, "logs", "store_rule.json")
TRY_SHOTS = os.path.join(sr.CAPTURE_DIR, "store_tries")
PLAYER_ROW = 30      # a player this close in height is on our floor
_RULE = {"player_gap": None}


def _shop_explains(t):
    """True if a shop stood within the shop rule of this try (the refusal needs nothing else)."""
    return bool(spot_model.near_stores(t.get("stores_near_dx_dy") or []))   # (v2's learned spacing)


def _nearest_player(t):
    """|dx| of the nearest player on our floor at the try (None: none seen)."""
    ps = t.get("players_near") or [[dx, 0] for dx in t.get("players_near_dx") or []]
    d = [abs(dx) for dx, dy in ps if abs(dy) <= PLAYER_ROW]
    return min(d) if d else None


def _player_dx(t):
    """_nearest_player, "none seen" as farther than any gap."""
    d = _nearest_player(t)
    return 10 ** 6 if d is None else d


RULE_MIN_TRIES = 8   # permit tries (taken or refused) before a player gap is learned from them


def learn_rule(log=print):
    """The player gap from the tries so far: of 0, 10, ... 400 px, the one that explains most refusals no shop explains
    (a player nearer than it) while blocking fewest opened tries (a player nearer than it), the smallest on a tie;
    written to RULE_FILE with what it rests on. Returns the gap."""
    tries = [t for t in spot_tries() if t["result"] == "taken" or t["result"].startswith("refused")]
    taken = [t for t in tries if t["result"] == "taken"]
    unexplained = [t for t in tries if t["result"] != "taken" and not _shop_explains(t)]

    def errors(g):
        missed = sum(1 for t in unexplained if _player_dx(t) >= g)
        wrong = sum(1 for t in taken if _player_dx(t) < g)
        return missed + 2 * wrong, missed, wrong
    best = min(range(0, 401, 10), key=lambda g: (errors(g)[0], g))
    if len(tries) < RULE_MIN_TRIES:   # (one refusal with a player 374 px off made a 380 px gap on the Mac, 2026-10-16:
        best = 0                      #   nearly every spot blocked; no gap until there's something to learn from)
    _, missed, wrong = errors(best)
    _RULE["player_gap"] = best
    rule = {"updated": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "shop_gap_px": MIN_GAP, "shop_vertical_px": VERT_GAP,
            "shop_rule_from": "crawls: shops within 150 px up/down stand 123-146 px apart sideways at the least",
            "player_gap_px": best,
            "tries": len(tries), "opened": len(taken),
            "refused_explained_by_shops": sum(1 for t in tries if t["result"] != "taken" and _shop_explains(t)),
            "refused_explained_by_players": len(unexplained) - missed,
            "refused_unexplained_bad_places": missed,
            "opened_with_a_player_nearer_than_the_gap": wrong}
    try:
        with open(RULE_FILE, "w", encoding="utf-8") as f:
            json.dump(rule, f, indent=1)
    except OSError as e:
        log(f"  (couldn't save the rule: {e})")
    return best


def player_gap():
    return _RULE["player_gap"] if _RULE["player_gap"] is not None else learn_rule(lambda *_: None)


def measure_here(hwnd, fy):
    """Where we stand, measured now (a look round: shops' sign points and name tags): ({stores_near_dx_dy, players_near
    as [dx, dy] from our sign / our tag}, the frame) or (None, frame) if our tag isn't seen."""
    import room_crawler
    room_crawler.park_for_room_shot(hwnd)
    look = room_crawler.look_round(hwnd)
    f = look["frame"] if look else sr.grab(hwnd)
    me = name_tag(f)
    if me is None or look is None:
        return None, f
    ox, oy = me[0] + SIGN_FROM_TAG[0], me[1] + SIGN_FROM_TAG[1]
    signs = [look["location"].get(p, p) for p in look["shops"]]
    signs = [(x, y) for x, y in signs if not (x < UNDER_MINIMAP[0] and y < UNDER_MINIMAP[1])]
    owners = lambda tx, ty: any(abs(tx - (sx - SIGN_FROM_TAG[0])) < 50 and 40 < ty - sy < 150 for sx, sy in signs)
    players = [[tx - me[0], ty - me[1]] for tx, ty in name_tags(f)
               if not (abs(tx - me[0]) < 15 and abs(ty - me[1]) < 8) and not owners(tx, ty)]
    stores = [[x - ox, y - oy] for x, y in signs if abs(x - ox) < 400 and abs(y - oy) < 400]
    return {"stores_near_dx_dy": sorted(stores, key=lambda d: abs(d[0]) + abs(d[1])),
            "players_near": sorted(players, key=lambda d: abs(d[0]) + abs(d[1]))}, f


def spot_tries(room=None):
    """The saved permit tries (SPOT_LOG), of one room or all."""
    rows = []
    try:
        with open(SPOT_LOG, encoding="utf-8") as f:
            for line in f:
                try:
                    if line.strip():
                        rows.append(json.loads(line))
                except ValueError:   # (a line cut short by a kill)
                    continue
    except OSError:
        return []
    return [r for r in rows if room is None or r["room"] == room]


def bad_places(room, sign_y):
    """Sign x positions on the floor at sign_y the game refused (with no store near by our rules) and never took:
    something there (a portal, a ladder) or a rule of the game's we don't know yet; skipped (within SPOT_BIN)."""
    tries = [r for r in spot_tries(room) if r.get("sign_x") is not None and abs(r["sign_y"] - sign_y) <= BAND_TOL]
    taken = [r["sign_x"] for r in tries if r["result"] == "taken"]
    gap = player_gap()
    explained = lambda r: _shop_explains(r) or _player_dx(r) < gap
    # ("nothing": the permit brought neither the name box nor a refusal: 3 of 3 at the middle floor's east end past
    # the down portal, rooms 10-11, channels 11-12, 2026-10-13: the game doesn't take a store there)
    return [r["sign_x"] for r in tries if ((r["result"].startswith("refused") and not explained(r))
                                           or r["result"] in ("unreachable", "nothing"))
            and all(abs(r["sign_x"] - t) > SPOT_BIN for t in taken)]


RECENT_REFUSED_S = 60 * 60   # a place refused in this channel and room this recently isn't tried again (its neighbours
                             # haven't moved: 2026-10-16, Brahma tried ch10 r7's bottom x 312 three times, refused each time)


def recently_refused(room, sign_y, now=None):
    """Sign x positions on this channel's room floor at sign_y the game refused within RECENT_REFUSED_S (any reason)."""
    now = now or time.time()
    out = []
    for r in spot_tries(room):
        if r.get("channel") != sr.CHANNEL or r.get("sign_x") is None or abs(r["sign_y"] - sign_y) > BAND_TOL:
            continue
        if not str(r.get("result", "")).startswith("refused"):
            continue
        try:
            at = datetime.strptime(r["at"], "%Y-%m-%dT%H:%M:%S").timestamp()
        except (KeyError, TypeError, ValueError):
            continue
        if now - at < RECENT_REFUSED_S:
            out.append(r["sign_x"])
    return out


def save_view(hwnd, room, what, frame=None, log=print):
    """A walk-over's view where no permit was used (a shop or a balloon too close, couldn't walk there) to TRY_SHOTS,
    with no SPOT_LOG record (owner via desk2, 2026-10-13: the Store spots tab shows what every walk-over saw)."""
    try:
        os.makedirs(TRY_SHOTS, exist_ok=True)
        cv2.imwrite(os.path.join(TRY_SHOTS, f"{time.strftime('%m%d_%H%M%S')}_ch{sr.CHANNEL}_fm{room}_{what}.png"),
                    frame if frame is not None else sr.grab(hwnd))
    except Exception as e:   # noqa: BLE001  (never stops the search)
        log(f"  (couldn't save the view: {e})")


def save_try(room, sign_x, sign_y, signs, result, here=None, frame=None, log=print):
    """One permit try to SPOT_LOG: where (entrance-view sign point: the place, for bad_places), what stood around it
    (here: measure_here's, from where we stood; else from the entrance's look), the answer, and its screenshot; then
    the rule learned again."""
    near = sorted(([x - sign_x, y - sign_y] for x, y in signs if abs(x - sign_x) < 300 and abs(y - sign_y) < 300),
                  key=lambda d: abs(d[0]) + abs(d[1]))
    rec = {"v": 2, "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "channel": sr.CHANNEL, "room": room, "sign_x": sign_x,
           "sign_y": sign_y, "result": result, "measured": "where we stood" if here else "from the entrance",
           "stores_near_dx_dy": (here or {}).get("stores_near_dx_dy", near), "players_near": (here or {}).get("players_near", []),
           "stores_from_entrance_dx_dy": near}
    if frame is not None:
        try:
            os.makedirs(TRY_SHOTS, exist_ok=True)
            rec["shot"] = os.path.join(TRY_SHOTS, f"{time.strftime('%m%d_%H%M%S')}_ch{sr.CHANNEL}_fm{room}_"
                                                  f"{result.replace(' ', '_')}.png")
            cv2.imwrite(rec["shot"], frame)
        except Exception as e:
            log(f"  (couldn't save the try's screenshot: {e})")
    try:
        with open(SPOT_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
    except OSError as e:
        log(f"  (couldn't save the try: {e})")
    gap = learn_rule(log)
    log(f"  rule now: shops {MIN_GAP} px aside / {VERT_GAP} px up-down (crawls); players {gap} px "
        f"(from {len(spot_tries())} tries; {RULE_FILE})")


# Players: the owner (2026-10-11 night): "a lot of time when you are rejected ... is if there is a player near you or
# another shop or it's too close to ... a portal or ladder". The crawls only saw shops, so players are told by their
# name tags (white letters on a see-through dark box; a pet's too) on our row that aren't ours or a shop owner's.
# Every try saves the players near it, to learn the game's distance.


def name_tags(frame):
    """Centres (x, y) of the name tags in view (white letters, a dark box just above and below them); a face with
    sunglasses can pass too, but not on a name row."""
    f = frame[:700]
    white = (f.min(axis=2) > 200).astype(np.uint8)
    dark, dim = f.max(axis=2) < 80, f.max(axis=2) < 120
    n, _, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(white, np.ones((1, 9), np.uint8)))
    out = []
    for k in range(1, n):
        x, y, w, h, _ = st[k]
        if not (7 <= h <= 14 and 14 <= w <= 240):
            continue
        above, below = dim[max(0, y - 3):y - 1, x + 4:x + w - 4], dark[y + h + 1:y + h + 3, x + 4:x + w - 4]
        if above.size and below.size and above.mean() > 0.5 and below.mean() > 0.6:
            out.append((int(x + w // 2), int(y + h // 2)))
    return out


def players_on_row(tags, signs, row_y, ours=None):
    """The name tags on the row at row_y (a floor's name tags) that aren't ours (x ours) or a shop owner's (under a
    sign seen now)."""
    def owner(tx, ty):
        return any(abs(tx - (sx - SIGN_FROM_TAG[0])) < 50 and 40 < ty - sy < 150 for sx, sy in signs)
    return [(tx, ty) for tx, ty in tags if abs(ty - row_y) <= 10 and not (ours is not None and abs(tx - ours) < 15)
            and not owner(tx, ty)]


def free_spots(signs, spots, sign_y, here_x, bad=(), occ=None, gap=MIN_GAP):
    """The middles of the free stretches of known spots: no store standing now blocks it (blocks_now; signs: the sign
    points seen now), not a place the game refused before (bad), and on screen with MIN_GAP to spare (a store just
    past the edge can't be seen), nearest to here_x (where our sign would be if we opened where we stand) first."""
    if not spots:
        return []
    xs = np.array([x for x, _ in spots])
    free = (xs >= MIN_GAP) & (xs <= SCREEN_W - MIN_GAP)
    for b in bad:
        free &= np.abs(xs - b) > SPOT_BIN
    for st in signs:
        if free.any():
            free &= ~blocks_now(occ, xs, sign_y, st, gap)
    ok = [int(x) for x in xs[free]]
    runs = []
    for x in ok:
        if runs and x - runs[-1][-1] <= SPOT_BIN:
            runs[-1].append(x)
        else:
            runs.append([x])
    return sorted((r[len(r) // 2] for r in runs), key=lambda x: abs(x - here_x))


def _server_signs(room):
    """The sign points of the room's stores by the game server's own list (packet_shop.room_view), as the entrance
    view shows them (room_crawler.view_offset: the points the crawls keep), or None: no fresh list, the room's view
    not learned, a store without a place."""
    try:
        import packet_shop
        import room_crawler
        view, off = packet_shop.room_view(room), room_crawler.view_offset(room)
        if view is None or off is None or any(s.get("x") is None for s in view.values()):
            return None
        return [(s["x"] - off[0], s["y"] - off[1]) for s in view.values()]
    except Exception:   # noqa: BLE001  (the screen's look then)
        return None


def look_for_space(hwnd, room, db, log=print, look=None, door_only=False):
    """At the room's entrance: (free spots [(sign x, the floor's sign height)] in the order to try: the floor we're
    on, then in rooms 7-11 the bottom floor, each nearest first with players near last; our tag; the signs seen) or
    ([], tag, signs). look: a look at the room just taken (room_crawler.look_round: the crawl's, for the pre-shop's
    space_check), else one is taken. door_only: door spots only (a room tried for its door spot, door_places)."""
    import room_crawler
    if look is None:
        room_crawler.park_for_room_shot(hwnd)
        look = room_crawler.look_round(hwnd)
    if look is None:
        return [], None, []
    tag = name_tag(look["frame"])
    if tag is None:
        log("  space: our name tag isn't in view")
        try:   # (the view kept: why the tag wasn't seen, e.g. the Mac in ch10 r11 three times, 2026-10-16)
            os.makedirs(os.path.join(sr.ROOT, "captures", "store_space"), exist_ok=True)
            cv2.imwrite(os.path.join(sr.ROOT, "captures", "store_space",
                                     time.strftime("%H%M%S") + f"_ch{sr.CHANNEL}_fm{room}_notag.png"), look["frame"])
        except Exception:   # noqa: BLE001
            pass
        return [], None, []
    sign_y = tag[1] + SIGN_FROM_TAG[1]
    if abs(sign_y - ARRIVAL_SIGN_Y[room]) > BAND_TOL:
        log(f"  space: our floor's signs would be at y {sign_y}, not {ARRIVAL_SIGN_Y[room]} as on arrival: "
            f"not the crawls' view, skipped")
        return [], tag, []
    seen = [look["location"].get(p, p) for p in look["shops"]]
    seen = [(x, y) for x, y in seen if not (x < UNDER_MINIMAP[0] and y < UNDER_MINIMAP[1])]
    # (The crawls' heights: the camera can sit a little higher or lower than on arrival, e.g. in the room we started
    # in, 2026-10-12 00:04: 17 px, and the bottom floor's signs fell out of its band; shifted by our tag's offset.)
    shift = sign_y - ARRIVAL_SIGN_Y[room]
    signs = [(x, y - shift) for x, y in seen]
    # (owner, 2026-11-25: "make everything that can be packet packet logic": the stores are the game server's list,
    #  every one of them, hidden or not; the screen's kept when the list doesn't sit on the signs seen)
    served = _server_signs(room)
    if served is not None:
        off = sorted(min(abs(x - a) + abs(y - b) for a, b in served) for x, y in signs) if signs and served else []
        if off and off[len(off) // 2] > 25:
            log(f"  space: the game server's list doesn't sit on the signs seen ({off[len(off) // 2]} px off at the "
                f"median): the screen's {len(signs)} used")
        else:
            log(f"  space: {len(served)} stores by the game server's list (the screen look found {len(signs)})")
            signs = served
    tags = name_tags(look["frame"])
    occ, out, notes = occupancy(db, room), [], []
    for k, fy in enumerate(floors(room)):
        # The v2 model (spot_model, research/spotfind; owner, 2026-10-13: "use the v2 model in the live store search"):
        # the learned spacing (120 px within ~150 px in height) against every sign seen, inside the room's own floor,
        # outside its no-store zones (portals, their landing spots, the entrance), at places stores take; most often
        # taken first. A refusal logged where v2 says no store can stand at all (a zone, past the floor's end: e.g.
        # 'nothing' at the middle floor's x 1161, inside the down arrow's zone) is explained, so it doesn't block the
        # real place beside it (x 1151-1154).
        bad = [b for b in bad_places(room, fy) if spot_model.allowed(room, fy, b)] + recently_refused(room, fy)
        # (a spot off the floor we arrive on costs a climb or a portal: only with CLIMB_SLACK to spare, the walk landing
        # up to ~16 px off; owner, 2026-10-13: a climb up the steps in room 1 for a spot 120 px from a shop was waste)
        found = spot_model.free_spots(room, fy, signs, CLIMB_SLACK if k else 0, bad, SPOT_BIN)
        width = {x: w for x, _, w in found}
        rate = {x: r for x, r, _ in found}
        free = [x for x, _, _ in found]
        people = players_on_row(tags, seen, fy + shift - SIGN_FROM_TAG[1], tag[0] if k == 0 else None)
        if fy in TOP_FLOORS:   # (the owner's balloon rule: a player there with no sign in view is a store)
            free = [x for x in free if not any(abs(px - (x - SIGN_FROM_TAG[0])) < spot_model.exclusion(0)
                                               for px, _ in people)]
        crowded = lambda x: any(abs(px - (x - SIGN_FROM_TAG[0])) < player_gap() for px, _ in people)
        # (a door spot first, the nearest first: on the floor we arrive on, within room_space.DOOR_NEAR of where we
        #  stand, the door; owner, 2026-11-26: "a door spot or within the closest 2 shops")
        here_x = tag[0] + SIGN_FROM_TAG[0]
        far = lambda x: k != 0 or abs(x - here_x) > room_space.DOOR_NEAR
        if door_only:   # (owner, 2026-11-27: "a higher priority for closer to portal spots ... a little too far from
            free = [x for x in free if not far(x)]   #  portal for my linking": a room tried for its door spot, none else)
        # (on our floor the nearest the door first, door spot or not (owner, 2026-11-27, above; was: most often taken
        #  first past DOOR_NEAR); other floors stable, most often taken first; a stretch narrower than the walk lands
        #  (~16 px) after the rest)
        free.sort(key=lambda x: (crowded(x), far(x), width[x] < NARROW_PX, abs(x - here_x) if k == 0 else 0))
        out += [(x, fy) for x in free]
        notes.append(f"{'our floor' if k == 0 else FLOOR_NAME[fy] + ' floor'}: free at sign x "
                     f"{[f'{x} ({rate[x]:.2f}, {width[x]} px)' for x in free]}"
                     + (f" ({sum(map(crowded, free))} with a player near)" if any(map(crowded, free)) else "")
                     + (f", {len(bad)} refused places skipped" if bad else ""))
    log(f"  space in room {room}: {len(signs)} stores in view; " + "; ".join(notes))
    try:   # (the look, marked, to check by eye: red = stores, green = free, magenta = players)
        dump = os.path.join(sr.CAPTURE_DIR, "store_space")
        os.makedirs(dump, exist_ok=True)
        f = look["frame"].copy()
        for x, y in seen:
            cv2.circle(f, (x, y), 14, (0, 0, 255), 2)
        for x, y in out:
            cv2.circle(f, (x, y + shift), 14, (0, 200, 0), 3)
        for x, y in tags:
            cv2.rectangle(f, (x - 25, y - 9), (x + 25, y + 9), (255, 0, 255), 1)
        cv2.imwrite(os.path.join(dump, f"{time.strftime('%H%M%S')}_ch{sr.CHANNEL}_fm{room}.png"), f)
    except Exception as e:
        log(f"  (couldn't save the look: {e})")
    return out, tag, signs


SPACE_ONLY = False   # a test: try the permit at the free spots, and CANCEL the name box at the first the game takes
ROOM_ONLY = None     # (room, the crawl's look of it): tests/store_open_live.py tries that room's free spots only (the
                     # pre-shop's space_check, OWNER_DECISIONS 43); None: the usual search (open_somewhere)
NAME_CANCEL = (218, 76)   # the name box's CANCEL, from its prompt (owner's recording, 2026-10-11)


CENTRE_TOL_PX = 3   # rooms 7-11: on the planned spot within this many screen px (owner, 2026-10-18: "in the real shop
#   finding logic you want to go exactly where you think you can open shop and not a few pixels left or right"; the
#   minimap alone lands within +-8 px: one dot pixel is 16 screen px)


TAPS = ((14, 0.08), (5, 0.06), (0, 0.03))   # (px off at least, the tap): 0.08 s moves ~16 px, 0.06 s ~7, 0.02-0.04 s 2
#   (tests/move_calib_live.py, 2026-10-18 07:12, both ways)


def centre_on_spot(hwnd, ref_from_tag, d, dot0, log=print, tries=6):
    """After the minimap walk: onto the planned spot to the screen pixel. The spot was planned at the entrance as d px
    right of a store's sign (ref: ref_from_tag px right of our name tag there, our dot dot0); that store is found again
    (where it should be from how far our dot moved, on our floor), followed by its picture, and short taps line our sign
    point (our name tag + SIGN_FROM_TAG) up on the spot. The px still off (+: the spot is to the right), or None (our tag
    or the store not found: left where the minimap put us)."""
    import room_mover as rm
    import room_crawler as rc
    track, off, sx, sy = None, None, None, None
    for i in range(tries + 1):
        f = sr.grab(hwnd)
        me = name_tag(f)
        if me is None:
            log("  centring: our name tag isn't in view")
            return None
        if track is None:
            p = rm.room_dot(f)
            if p is None:
                return None
            expect = me[0] + ref_from_tag - (p[0] - dot0[0]) * rm.MINIMAP_SCALE
            pts = [rc.STANDS_FOR.get(q, q) for q in rc.find_shops(f)]
            near = [(x, y) for x, y in pts if 70 <= me[1] - y <= 120 and abs(x - expect) <= 60]
            if not near:
                log(f"  centring: the store the spot was planned from isn't near x {expect:.0f}")
                return None
            sx, sy = min(near, key=lambda s: abs(s[0] - expect))
            y0, x0 = max(0, sy - 12), max(0, sx - 20)
            track = (f[y0:sy + 12, x0:sx + 20].copy(), sx - x0, sy - y0)
        else:   # (the same store followed by its picture, near where it was: the view scrolls a little with each tap;
            #   booths look alike, the whole row matched a neighbour's, 2026-10-18 07:14: tapped away 27 px)
            pic, ox, oy = track
            y0, x0 = max(0, sy - 40), max(0, sx - 70)
            r = cv2.matchTemplate(f[y0:sy + 40, x0:sx + 70], pic, cv2.TM_CCOEFF_NORMED)
            _, best, _, at = cv2.minMaxLoc(r)
            if best < 0.7:
                log("  centring: lost the store")
                return off
            sx, sy = x0 + at[0] + ox, y0 + at[1] + oy
        off = sx + d - SIGN_FROM_TAG[0] - me[0]
        if abs(off) <= CENTRE_TOL_PX or i == tries:
            break
        key = "right" if off > 0 else "left"
        sr.key_down(key)
        time.sleep(next(t for at, t in TAPS if abs(off) >= at))
        sr.key_up(key)
        time.sleep(0.25)
    log(f"  centring: {off:+d} px from the spot" + (f" ({i} taps)" if i else ""))
    return off


def planned_from(x, fy, signs):
    """The store (its sign point, from the entrance view) a spot at sign x on floor fy is planned from: the nearest on
    that floor, or None."""
    on = [s for s in signs if abs(s[1] - fy) <= BAND_TOL and abs(s[0] - x) <= 400]
    return min(on, key=lambda s: abs(s[0] - x)) if on else None


def open_at_free_spot(hwnd, room, db, log=print, look=None, door_only=False):
    """From the room's entrance: try the free spots (look_for_space's order, up to SPOTS_TRIED); name the store at the
    first the game takes. "named", "full" (no free spot taken: the caller tries another room) or "error". The spots are
    turned into minimap positions once, at the entrance (one minimap pixel = 16 screen pixels; after the first walk
    the camera has moved, so the entrance view's screen positions no longer apply). The bottom floor of rooms 7-11:
    walking toward the spot drops us off the central rock; if we're still up, Down + jump."""
    import room_mover
    free, tag, signs = look_for_space(hwnd, room, db, log, look=look, door_only=door_only)
    if not free:
        return "full"
    slot = None   # (the permit found by its icon when it's used: try_open_here)
    ready = None  # (the inventory left open on the Cash tab with the permit found: ready_permit, kept from spot to spot)
    dot = room_mover.show_room_minimap(hwnd)
    if dot is None:
        log("  can't see our dot on the room's minimap")
        return "error"
    targets = [(x, fy, dot[0] + ((x - SIGN_FROM_TAG[0]) - tag[0]) / room_mover.MINIMAP_SCALE) for x, fy in free]
    is_door = lambda x, fy: (fy == floors(room)[0]   # noqa: E731  (look_for_space's door spot: try_last_spot)
                             and abs(x - tag[0] - SIGN_FROM_TAG[0]) <= room_space.DOOR_NEAR)
    # (a spot at a floor's very end: from just inside the end, which the walk can't overshoot: room 11's middle-floor
    # spot right of the down portal fell off at 102.6; one well past the end isn't on that floor)
    span = lambda fy: FLOOR_SPAN.get(FLOOR_NAME[fy], (-1e9, 1e9))
    past = [(x, fy, t) for x, fy, t in targets if not span(fy)[0] - SPAN_REACH <= t <= span(fy)[1] + SPAN_REACH]
    if past:
        log(f"  past their floor's end (not reachable on it): " + ", ".join(f"{FLOOR_NAME[fy]} x {x} (minimap {t:.1f})"
                                                                          for x, fy, t in past))
    targets = [(x, fy, min(max(t, span(fy)[0] + 0.5), span(fy)[1] - 0.5)) for x, fy, t in targets
               if (x, fy, t) not in past][:SPOTS_TRIED]
    if not targets:
        return "full"
    for k, (x, fy, target) in enumerate(targets):
        if STOP_SEARCH is not None and STOP_SEARCH():   # (a buy order: no further spot walked to; was: every spot of
            log("  the search stopped: a buy order came")   # the room first, up to 4, then the walk back out)
            close_inventory(hwnd)
            return "error"
        where = f"spot {k + 1} (sign x {x}, y {fy}, minimap {target:.1f})"
        floor = FLOOR_NAME[fy]
        if not SPACE_ONLY and _still_ready(hwnd, ready) is None:   # (owner, 2026-10-16: "TOO FUCKING SLOW": the
            ready = ready_permit(hwnd)   # inventory opened on the permit BEFORE the walk, kept open on it; on the spot
            #   only the double-click is left)
        if room_mover.go_to_floor(hwnd, room, floor, log) is None:   # (its floor first: by the portals)
            log(f"  {where}: couldn't get to the {floor} floor")
            continue
        got = (room_mover.fast_walk_to_x if room in room_mover.JUMP_ROOMS else room_mover.walk_to_x)(hwnd, target, log)
        if got is None or abs(got[0] - target) > 1.0 or room_mover.floor_of(room, got) != floor:
            log(f"  {where}: couldn't walk there ({got})")
            save_view(hwnd, room, "not_tried_couldnt_walk", log=log)
            if got is not None and room_mover.floor_of(room, got) != floor:
                save_try(room, x, fy, signs, "unreachable", None, None, log)   # (fell off it: skipped from now on)
            continue
        stood = x + round((got[0] - target) * room_mover.MINIMAP_SCALE)   # (our sign's x, as reached)
        stood_dot = got
        ref = planned_from(x, fy, signs) if room in room_mover.JUMP_ROOMS else None
        if ref is not None:   # (rooms 7-11: onto the spot to the screen pixel, from a store beside it)
            off = centre_on_spot(hwnd, ref[0] - tag[0], x - ref[0], dot, log)
            if off is not None:
                stood = x - off
                stood_dot = room_mover.room_dot(sr.grab(hwnd)) or got
        if not spot_model.allowed(room, fy, stood) and spot_model.allowed(room, fy, x) and \
                abs(got[0] - target) <= room_mover.AT_ENTRANCE_X / 2:
            # (within the minimap's resolution (one dot pixel = 16 px): we stand on the planned spot as far as the dot can
            # tell; Brahma 2026-10-16, ch13 and ch11 r8's middle x 1153 "landed at 1159" by the down portal, given up twice)
            stood = x
        if not spot_model.allowed(room, fy, stood):
            log(f"  {where}: landed at sign x {stood}, where the v2 model has no store place (a no-store zone or past "
                f"the floor's end): not tried")
            save_view(hwnd, room, "not_tried_zone", None, log)
            continue
        if stop_now():   # (a buy order came on the walk: the permit not used, no store to close after)
            log("  the search stopped: a buy order came")
            close_inventory(hwnd)
            return "error"
        here, frame = None, sr.grab(hwnd)
        if not SPACE_ONLY:
            # (owner, 2026-10-16: "the moment you get to the spot you think can work, immediately open inventory and
            # double click the permit": the permit at once, the inventory kept open on it from spot to spot (found once:
            # ready_permit); what stands around is measured only when the game says no, for the rule and a step away)
            if _still_ready(hwnd, ready) is None:
                ready = ready_permit(hwnd)
            got, at = try_open_here(hwnd, slot, ready=ready, keep_inventory=True)
            if got == "named":
                got = {"open": "taken", "refused": "refused after naming"}.get(name_store(hwnd, at, log), "error")
            elif got == "window":   # (the Mac: the permit opens the store window at once: its name typed now)
                set_title(hwnd, at, log)
                got = "taken"
            if got not in ("refused", "nothing"):
                log(f"  {where}: {got} (tried on arrival)")
                save_try(room, stood, fy, signs, got, None, frame, log)
                if got == "taken":
                    close_inventory(hwnd)
                    save_last_spot(room, fy, stood_dot, door=is_door(x, fy))
                    return "named"
                return "error"
            close_inventory(hwnd)   # (the view clear for the look round)
            ready = None
            here, frame = measure_here(hwnd, fy)
            save_try(room, stood, fy, signs, got, here, frame, log)
            log(f"  {where}: {got} on arrival; around us: shops (dx, dy) {(here or {}).get('stores_near_dx_dy', [])[:4]}, "
                f"players {(here or {}).get('players_near', [])[:4]}")
            near = spot_model.near_stores((here or {}).get("stores_near_dx_dy", []))
            if not (near and len(near) == 1 and abs(near[0][0]) >= spot_model.exclusion(near[0][1]) - 40):
                continue   # (nothing a step would fix: the next spot)
            # a shop just inside the rule: a step away and the permit once more (below)
        else:
            here, frame = measure_here(hwnd, fy)
        # The rule from where we stand (the entrance view said free; walking lands +-16 px off: 2026-10-12 09:20, two
        # refusals with a shop 123 and 117 px aside), v2's learned spacing: a shop just inside it, a step away (not
        # into a no-store zone); still blocked, not tried.
        near = spot_model.near_stores((here or {}).get("stores_near_dx_dy", []))
        if near and len(near) == 1 and abs(near[0][0]) >= spot_model.exclusion(near[0][1]) - 40:
            dx, dy = near[0]
            px = spot_model.exclusion(dy) - abs(dx) + 12
            if spot_model.allowed(room, fy, stood + (-px if dx > 0 else px)):
                step = px / room_mover.MINIMAP_SCALE * (-1 if dx > 0 else 1)
                got2 = room_mover.walk_to_x(hwnd, stood_dot[0] + step, log)
                if got2 is not None:
                    stood += round((got2[0] - stood_dot[0]) * room_mover.MINIMAP_SCALE)
                    stood_dot = got2
                    here, frame = measure_here(hwnd, fy)
                    near = spot_model.near_stores((here or {}).get("stores_near_dx_dy", []))
                    log(f"  {where}: a shop {abs(dx)} px aside: stepped {abs(step) * room_mover.MINIMAP_SCALE:.0f} px away")
        if not spot_model.allowed(room, fy, stood):
            log(f"  {where}: landed at sign x {stood}, where the v2 model has no store place (a no-store zone or past "
                f"the floor's end): not tried")
            save_view(hwnd, room, "not_tried_zone", frame, log)
            continue
        if near:
            log(f"  {where}: a shop within the rule from here {near}: not tried")
            save_view(hwnd, room, "not_tried_shop_near", frame, log)
            continue
        balloons = [d for d in (here or {}).get("players_near", []) if abs(d[0]) < spot_model.exclusion(0)
                    and abs(d[1]) < PLAYER_ROW]
        if SPACE_ONLY and fy in TOP_FLOORS and balloons:
            log(f"  {where}: a player stands near on the top floor {balloons} (a balloon store, its sign above): not tried")
            save_view(hwnd, room, "not_tried_balloon", frame, log)
            continue
        got, at = try_open_here(hwnd, slot)
        if got == "named" and SPACE_ONLY:
            # (the test confirms the spot the only way the game does: named and Enter; owner, 2026-10-13: "just getting
            # to name area is not confirmation shop can be open there". Then the set-up store window is closed at once:
            # nothing listed, nothing for sale)
            named = name_store(hwnd, at, log)
            got = {"open": "taken", "refused": "refused after naming"}.get(named, "error")
            save_try(room, stood, fy, signs, got, here, frame, log)
            if got == "taken":
                closed = close_store(hwnd)
                close_inventory(hwnd)
                log(f"  {where}: named and Enter: the game took it (space test: the set-up store closed again: "
                    f"{closed})")
                return "space test"
            log(f"  {where}: {got} (space test)")
            if got == "error":
                return "error"
            continue
        if got == "named":
            got = {"open": "taken", "refused": "refused after naming"}.get(name_store(hwnd, at, log), "error")
        elif got == "window":   # (the Mac: the store window at once, its name typed now)
            set_title(hwnd, at, log)
            got = "taken"
        log(f"  {where}: {got}; around us: shops (dx, dy) {(here or {}).get('stores_near_dx_dy', [])[:4]}, "
            f"players {(here or {}).get('players_near', [])[:4]}")
        save_try(room, stood, fy, signs, got, here, frame, log)
        if got == "taken":
            save_last_spot(room, fy, stood_dot, door=is_door(x, fy))
            return "named"
        if got == "error":
            return "error"
    return "full"


def crawl_db(central=True):
    """Where the crawls come from: config.local.json's "crawl_db" (a buyer's checkout crawls nothing: a scraper's
    database on the same PC; a list of them: the one with the most complete crawls in the last 12 hours, as the
    scraping moves from one display's account to another's, :6 to :7 on 2026-11-25), else the central snapshot (every
    PC's crawls; refresh_scalp.py) when under a day old (central), else this PC's own database."""
    import sqlite3
    import sync_client
    try:
        p = sync_client.load_config().get("crawl_db")
    except Exception:   # noqa: BLE001
        p = None
    since = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 12 * 3600))
    best = None
    for path in (p if isinstance(p, list) else [p] if p else []):
        path = os.path.expanduser(path)
        if not os.path.exists(path):
            continue
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            n = db.execute("SELECT COUNT(*) FROM crawls WHERE finished_all = 1 AND started_at >= ?", (since,)).fetchone()[0]
        except sqlite3.Error:
            n = -1
        if best is None or n > best[0]:
            best = (n, db)
    if best is not None:
        return best[1]
    p = os.path.join(sr.ROOT, "central", "research.db")
    if central and os.path.exists(p) and time.time() - os.path.getmtime(p) < 24 * 3600:
        return sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    return sr.open_db()


ROOMY = (2, 4)      # a room with this many free store spots at its last look is tried first (roomy_places; owner,
                    # 2026-11-25 11:00: "choose the rooms with 2 to 4 free spots to go check and set up shop"; 1-3 before)
ROOMY_FULL = 0.70   # ... when it is busy: its shops / (its shops + its free spots) at least this
ROOMY_FRESH_H = 4   # ... and that look is this fresh (a room that barely has room fills)
ROOMY_HISTORY_H = 12   # ... and the look before it, within these hours, had a free spot too (a spot that stays)


NO_SPOT = {}          # {(channel, room): when} a store search looked into it and found no spot (open_somewhere)
NO_SPOT_S = 60 * 60   # ... not tried first again for this long (a search 10 minutes later walked the same 5 rooms)


def crawl_dbs():
    """Every scraper's database of config.local.json's "crawl_db" that is there (a list or one path), else crawl_db's
    one: for what reads the rooms' looks across scrapers (roomy_places)."""
    import sqlite3
    import sync_client
    try:
        p = sync_client.load_config().get("crawl_db")
    except Exception:   # noqa: BLE001
        p = None
    paths = [os.path.expanduser(x) for x in (p if isinstance(p, list) else [p] if p else [])]
    return [sqlite3.connect(f"file:{x}?mode=ro", uri=True) for x in paths if os.path.exists(x)] or [crawl_db(central=False)]


def count_free(room, signs):
    """The free store spots of a room whose stores' sign points (as its entrance view shows them) are signs: NARROW_PX
    wide or more, on every floor the opener tries (spot_model.free_spots: what look_for_space counts in the room, the
    places refused to one PC aside). None for a room the spot model doesn't know (12-20)."""
    if room not in ARRIVAL_SIGN_Y:
        return None
    return sum(w >= NARROW_PX for k, fy in enumerate(floors(room))
               for _, _, w in spot_model.free_spots(room, fy, signs, CLIMB_SLACK if k else 0, [], SPOT_BIN))


def report_room_spots(channel, room, signs, wait=False, stores=None, setup=None, ids=None):
    """A room's free store spots, counted now from its stores' sign points, to the server's table of every channel's
    rooms (POST /api/rooms/spots; owner, 2026-11-25: "room data in the server ... how many spots is free for a new
    shop"), in the background: a crawl never waits for it (wait: for a test). The count sent, or None (not sent).
    stores: the owners' places on the map [(x, y)] by the game server's list: with them the room's free door spot goes
    too ("door": how far from the door it is, px; None: none free, or no list; room_space.door_spot).
    setup: the room's shops being set up by the game server's list, [[owner id, shop number]] ([]: none; None: no
    list): sent with it for the setup patrol (central_server.setup_shops; OWNER_DECISIONS 96), and alone for a room
    the spot model doesn't count (12-20).
    ids: every shop number in the room by that list (None: no list), for the skip rule: the server tells a room's new
    shops by them (central_server.room_seen; OWNER_DECISIONS 97)."""
    import sync_client
    try:
        free = count_free(room, signs) if channel is not None else None
    except Exception:   # noqa: BLE001  (a count that fails never stops a crawl)
        free = None
    if channel is None or (free is None and setup is None) or not sync_client.configured():
        return None
    try:
        door = room_space.door_spot(room, stores) if stores is not None else None
    except Exception:   # noqa: BLE001
        door = None

    def send():
        try:
            cfg = sync_client.load_config()
            sync_client.post(cfg, "/api/rooms/spots", {"machine": cfg.get("machine"), "rooms": [
                {"channel": int(channel), "room": int(room), "free": free, "shops": len(signs), "door": door,
                 **({} if setup is None else {"setup": setup}), **({} if ids is None else {"ids": ids})}]},
                             timeout=10)
        except Exception:   # noqa: BLE001  (the next visit sends the room's count again)
            pass
    t = threading.Thread(target=send, daemon=True)
    t.start()
    if wait:
        t.join()
    return free


def server_rooms():
    """The server's table of the rooms' free store spots (GET /api/rooms/spots): [{channel, room, free, shops, age_min}],
    or None (no answer in 5 s, or nothing counted yet)."""
    import sync_client
    try:
        return sync_client.get(sync_client.load_config(), "/api/rooms/spots", timeout=5).get("rooms") or None
    except Exception:   # noqa: BLE001  (this PC's own crawls then: roomy_places)
        return None


DOOR_ROOMS = range(1, 7)   # a store at the door: in these rooms (owner, 2026-11-26: "in rooms 1 to 7"; 2026-12-01: "lets
#                            make it just 1 to 6 now")
DOOR_FRESH_MIN = 60        # ... seen free this lately: of the door spots free at a look, 46% were still free at the
                           # room's next look 30-90 min later, 15% at 90-180 min (12,588 looks, 2026-11-18..26)


DOOR_PICKS = set()   # the pairs roomy_places last put first for their door spot: there, a door spot only (look_for_space)


def almost_full(r):
    """A room of the server's table with ROOMY_FULL of its places taken (its shops / (its shops + its free spots))."""
    return r.get("shops", 0) >= ROOMY_FULL * (r.get("shops", 0) + r["free"])


def door_places(table, rooms=None):
    """The channel-room pairs of the server's table whose door spot was free when last counted (room_space.door_spot:
    on the door's floor, one of the 2 store places nearest the door on either side), in DOOR_ROOMS, counted under
    DOOR_FRESH_MIN ago, not just looked into for nothing: the best channel first (room_space.CHANNEL_TRAFFIC), then the
    newest count. Owner, 2026-11-26: "a door spot or within the closest 2 shops ... in rooms 1 to 7 ... in best
    channels". Rare: free in 2.6% of the looks at rooms 1-7, 0.3% in channels 1-5, 8.5% in room 6. Only an almost full
    room (almost_full, up to ROOMY[1] free; owner, 2026-11-27, after a store opened in ch 32 room 6 with 3 shops: "goes
    for a almost full room with near portal spot")."""
    want = set(DOOR_ROOMS) & set(ARRIVAL_SIGN_Y if rooms is None else rooms)
    return [p for _, _, p in sorted((-room_space.CHANNEL_TRAFFIC.get(r["channel"], 1.0), r["age_min"], (r["channel"], r["room"]))
                                    for r in table or ()
                                    if r.get("door") is not None and r["room"] in want and r["age_min"] <= DOOR_FRESH_MIN
                                    and r["free"] <= ROOMY[1] and almost_full(r)
                                    and time.time() - NO_SPOT.get((r["channel"], r["room"]), 0.0) > NO_SPOT_S)]


def roomy_places(db=None, rooms=None):
    """The channel-room pairs to try first for a store: the rooms with a free door spot (door_places), then, the newest
    look first: ROOMY free spots at the room's last complete
    crawl (under ROOMY_FRESH_H hours old) and one or more at the crawl before it, ROOMY_FULL of its shops and free
    spots together taken. A free spot: spot_model.free_spots on the signs the crawl saw (what look_for_space counts in
    the room), NARROW_PX wide or more (a 9 px one was walked to and not taken). rooms: only these (default: the rooms
    a store is opened in, ARRIVAL_SIGN_Y). [(channel, room)]; [] when the crawls can't be read. ~2 s.

    Owner, 2026-11-25: "a room ... that is not full and historically not full but is mostly full ... a busy one but not
    have to keep walking to find spot"; "there should be atleast 2 to 4 spots you can open shop without leaving the
    room"; "you didn't choose the most best room. which is where it barely had spots. so try to aim for 1 to 3 spots";
    then, after 5 rooms walked before a spot: "there really shouldn't be this much looking for a shop. you should pick
    rooms that are as full as possible but it should only take maybe 2 or 3 shops or atmost 5 you visit to have a
    spot". By the crawls since 2026-11-10 (a spot still there at the room's next look, rooms ROOMY_FULL full): 1 free
    spot 39% (55% when the look before had one too, 30% when it was full), 2 free 53% (64%), 3 free 65% (73%). So the
    spot must have stayed from one look to the next: at 55% and over, a spot within 3 rooms 9 times in 10. What was
    tried before: shop counts against the most ever seen (rooms 70-90% "full" had no spot at all), the older
    free_spots (it counted spots the room's own look doesn't), the newest look first (a room of 7 shops)."""
    table = server_rooms() if db is None else None
    DOOR_PICKS.clear()
    if table is not None:
        # (the server's table first: every scraper's latest count of each room, from the game server's own list of its
        #  shops; ROOMY free spots, ROOMY_FULL of the room taken, counted under ROOMY_FRESH_H hours ago, the newest count
        #  first. Owner, 2026-11-25 23:2x: "i always want just few spots from full rooms": ch 29 room 6, 6 shops and 3
        #  free, passed before the fullness check)
        want = set(ARRIVAL_SIGN_Y if rooms is None else rooms)
        picks = [p for _, p in sorted((r["age_min"], (r["channel"], r["room"])) for r in table
                                      if r["room"] in want and ROOMY[0] <= r["free"] <= ROOMY[1] and almost_full(r)
                                      and r["age_min"] <= ROOMY_FRESH_H * 60
                                      and time.time() - NO_SPOT.get((r["channel"], r["room"]), 0.0) > NO_SPOT_S)]
        door = door_places(table, rooms)
        DOOR_PICKS.update(door)
        if door or picks:   # (none: a table just begun, 6 rooms an hour after its first count; this PC's crawls then, below)
            return door + [p for p in picks if p not in door]
    since = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - ROOMY_HISTORY_H * 3600))
    fresh = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - ROOMY_FRESH_H * 3600))
    looks = {}
    try:
        for room in sorted(ARRIVAL_SIGN_Y if rooms is None else rooms):
            tried = [(fy, CLIMB_SLACK if k else 0, [b for b in bad_places(room, fy) if spot_model.allowed(room, fy, b)])
                     for k, fy in enumerate(floors(room))]
            # (every scraper's crawls together: a room's last look by the display scraping now, the one before it by
            #  the display that scraped until this morning; with one database the looks were 2 h old and 5 rooms in a
            #  row had no spot, 2026-11-25 10:54)
            for one in ([db] if db is not None else crawl_dbs()):
                for cid, ch, at in one.execute("SELECT id, channel, started_at FROM crawls WHERE room = ? AND finished_all = 1"
                                               " AND channel IS NOT NULL AND started_at >= ?", (room, since)).fetchall():
                    signs = one.execute("SELECT x, y FROM crawl_shops WHERE crawl_id = ?", (cid,)).fetchall()
                    looks.setdefault((ch, room), []).append(
                        (at, sum(w >= NARROW_PX for fy, slack, bad in tried
                                 for _, _, w in spot_model.free_spots(room, fy, signs, slack, bad, SPOT_BIN)), len(signs)))
    except Exception:   # noqa: BLE001  (no crawls here: the usual search order)
        return []
    fits = []
    for p, v in looks.items():
        v.sort()
        at, free, shops = v[-1]
        if (len(v) > 1 and v[-2][1] >= 1 and at >= fresh and ROOMY[0] <= free <= ROOMY[1]
                and shops / (shops + free) >= ROOMY_FULL
                and time.time() - NO_SPOT.get(p, 0.0) > NO_SPOT_S):   # (not one we just looked into for nothing)
            fits.append((at, shops / (shops + free), p))
    # (the newest look first, then the fullest: every one of these barely has room, and it is the look's age that
    #  loses the spot: 5 rooms last seen 2-3 h before had none, 2026-11-25 10:54)
    return [p for _, _, p in sorted(fits, reverse=True)]


CHANNEL_RATE = {}   # the channels' chance of a free spot in rooms 7-11 (space_chances fills it)


def space_chances(db, prior_weight=5.0, into=None):
    """{(channel, room): chance one of its floors we try (floors()) has a free spot}: that channel-room's complete crawls,
    ALL of them (owner, 2026-10-12: "choose channels that have a real chance": over 1,810 crawls of rooms 7-11, channels
    1-4 had a free spot 0-3% of the time, 9-16 24-44%; one day's few visits per channel had looked like noise), pulled
    toward the room's rate over every channel with prior_weight visits' worth. Also fills CHANNEL_RATE (or `into`).
    Returns (chances, the rooms' rates). Takes ~30 s: the store search uses cached_space_chances."""
    into = CHANNEL_RATE if into is None else into
    seen = {}
    for room in range(1, 12):
        occ = occupancy(db, room)
        tried = [(fy, known_spots(db, room, fy), bad_places(room, fy)) for fy in floors(room)]
        for cid, ch in db.execute("SELECT id, channel FROM crawls WHERE room = ? AND finished_all = 1 AND channel IS NOT NULL",
                                  (room,)).fetchall():
            signs = db.execute("SELECT x, y FROM crawl_shops WHERE crawl_id = ?", (cid,)).fetchall()
            h = seen.setdefault((ch, room), [0, 0])
            h[0] += any(free_spots(signs, spots, fy, 600, bad, occ) for fy, spots, bad in tried)
            h[1] += 1
    rate = {}
    for room in range(1, 12):
        hits = sum(h[0] for (c, r), h in seen.items() if r == room)
        n = sum(h[1] for (c, r), h in seen.items() if r == room)
        rate[room] = hits / n if n else 0.5
    chances = {}
    for ch in range(1, 41):   # (40 channels since 2026-11; 20 from 2026-10-14)
        for room in range(1, 12):
            hits, n = seen.get((ch, room), (0, 0))
            chances[(ch, room)] = (hits + prior_weight * rate[room]) / (n + prior_weight)
        h = sum(seen.get((ch, r), (0, 0))[0] for r in SWEEP_ROOMS)
        n = sum(seen.get((ch, r), (0, 0))[1] for r in SWEEP_ROOMS)
        base = sum(rate[r] for r in SWEEP_ROOMS) / len(SWEEP_ROOMS)
        into[ch] = (h + prior_weight * base) / (n + prior_weight)
    return chances, rate


CHANCES_FRESH_S = 30 * 60   # the spot chances worked out again (in the background) when older than this
_chances = {"at": 0.0, "value": None, "channel_rate": None, "busy": False}
_chances_lock = threading.Lock()


def _work_out_chances():
    """space_chances on its own connection (a background thread may run it), the results kept in _chances."""
    rates = {}
    try:
        value = space_chances(crawl_db(), into=rates)
        with _chances_lock:
            _chances.update(at=time.time(), value=value, channel_rate=rates)
    finally:
        _chances["busy"] = False


def prefetch_space_chances():
    """The spot chances worked out in the background now if they're missing or old (the next search then needn't
    wait: money_swap.open_store calls it first, while it counts the listings)."""
    with _chances_lock:
        if _chances["busy"] or (_chances["value"] is not None and time.time() - _chances["at"] < CHANCES_FRESH_S):
            return
        _chances["busy"] = True
    threading.Thread(target=_work_out_chances, daemon=True).start()


def cached_space_chances():
    """space_chances for a store search without standing still for it (owner, 2026-10-16: "after thrifty closed store
    and made a buy, it just did nothing for a while": ~40 s of it before every search): the last ones worked out, a
    fresh working-out started in the background when they're older than CHANCES_FRESH_S; only when there are none yet
    (or one is being worked out right now) is it waited for. Fills CHANNEL_RATE."""
    prefetch_space_chances()
    with _chances_lock:
        if _chances["value"] is None:   # (none worked out yet: the search doesn't wait; only its log lines use them)
            return None, None
        value, rates = _chances["value"], dict(_chances["channel_rate"])
    CHANNEL_RATE.clear()
    CHANNEL_RATE.update(rates)
    return value


ARRIVAL_SIGN_Y = {**{r: 490 for r in range(1, 7)}, **{r: 455 for r in range(7, 12)}}   # the floor we arrive on's
# signs (rooms 7-11: the top of the central rock, 2026-10-11 crawl pictures; it was 545, the bottom floor, by mistake)
GROUND_SIGN_Y = 548   # rooms 7-11: the bottom floor below the rock (a drop, no ladder)


# Every floor's signs from the entrance view (crawls' sign heights, 2026-10-13: rooms 7-11 top 0-10, middle 200-215,
# rock ~450, bottom ~545; rooms 1-6 third 20-55, second 240-255, ground ~480) and its room_mover.FLOOR_MAP name. The
# upper floors by the owner's portals (2026-10-13: "we need to put upper floor logic in"; the crawls had a free spot on
# the middle and top floors of rooms 7-11 18-29% of the time against the rock's 3-14%). The tree's steps in rooms 1-6
# (jumps) aren't tried.
FLOOR_NAME = {455: "rock", 548: "bottom", 207: "middle", 5: "top", 490: "ground", 247: "second", 35: "third",
              430: "step1", 305: "step2"}
FLOOR_SPAN = {"middle": (38.9, 101.6), "top": (41.8, 98.6), "second": (34.7, 81.8), "third": (40.3, 101.8),
              "step1": (81.5, 90.0), "step2": (93.0, 117.0)}
SPAN_REACH = 1.5   # a spot this far past its floor's end (minimap px) is tried from the end, just inside it
# (the minimap x a floor can be walked along, from its portals' ends in the owner's demo and the floors test on desk1,
# 2026-10-13: a spot past it isn't reachable on that floor (room 9: a middle-floor spot at 102.6 walked off its end to
# the bottom). The ground, bottom and rock floors: no limit)
TOP_FLOORS = (5, 35)   # the owner's balloon rule there: a player standing near with no sign in view is a store (its
                       # sign is a balloon above the screen)


def floors(room):
    """The floors (sign heights) we try in a room, in order: the one we arrive on, then the others lowest first (rooms
    7-11: bottom, middle, top; rooms 1-6: second, third). The top floor (TOP_FLOORS: 'top', 'third') only in the
    searches after a whole one found no spot (SEARCH_LATER; owner, 2026-10-15: "i don't want you to consider 3rd floor
    anymore. only exception is if we went through all 20 channels and rooms 7 to 11. then you can consider 3rd floor")."""
    fl = [ARRIVAL_SIGN_Y[room]] + ([GROUND_SIGN_Y, 207, 5] if room >= 7 else [430, 305, 247, 35])
    return fl if SEARCH_LATER else [f for f in fl if f not in TOP_FLOORS]


ROOM_VISIT_S = 8.0   # entering a room, looking, leaving (2026-10-11 logs: entering ~4 s, looking ~1.5 s, leaving ~2.5 s)


def travel_s(a, b):
    """Walking seconds between two Entrance positions (map x, floor y): along a floor, or through the up portal
    (ground floor's left end) / the down portal (upper floor's right end) to the other floor."""
    import room_mover as rm
    w = rm.WALK_SPEED
    upper = lambda p: abs(p[1] - rm.UPPER_Y) < 60
    if upper(a) == upper(b):
        return abs(a[0] - b[0]) / w + 1.0
    if not upper(a):   # ground -> upper: the up portal (415) leads to x 462
        return abs(a[0] - rm.UP_PORTAL) / w + 2.0 + abs(462 - b[0]) / w + 1.0
    return abs(a[0] - rm.DOWN_PORTAL) / w + 2.0 + abs(1455 - b[0]) / w + 1.0   # upper -> ground: the down portal


CHANNEL_S = 5.0      # changing channel, from the Entrance (2026-10-11 logs: 4.6-5.0 s)


LANDING = [(560, 3)]   # where a channel change puts us in the Entrance (its ground floor: every change was followed
                       # by "to the upper floor", 2026-10-12 00:38; measured again after each change)


SWEEP_ROOMS = (7, 8, 9, 10, 11)   # a channel's rooms: 7-11 along the upper floor; rooms 1-6 not searched (owner,
                                  # 2026-10-15: "for the shop finding protocol lets skip room1. just 7 to 11"; was 1,
                                  # then 7-11 from 2026-10-13)
CHANNEL_ORDER = tuple(range(10, 21)) + tuple(range(1, 10))   # the channels in order (owner, 2026-10-13: "the new
                                                             # order is channel 10 to 18 the 1 to 9"; 10 to 20 since
                                                             # the game has 20 channels, 2026-10-14)


# After a search found no spot, the next ones (and every one after, until a spot is found: the runner never stops for
# want of a spot, owner 2026-10-13): the same search again, channels 10-20 then 1-9, rooms 7-11 (owner, 2026-10-15:
# "if after all channel 7 to 11 no spot, try it again. lets just drop 6 to 2 or channel 1 fall back"; was channels
# 1-20, rooms 1, 7-11, 6-2). money_swap.open_store sets SEARCH_LATER for them.
LATER_CHANNEL_ORDER = CHANNEL_ORDER
LATER_ROOMS = SWEEP_ROOMS
# Two stores at once (both_shops): the 2nd searches the other way round, channels 9 down to 1 then 20 down to 10, and
# doesn't wait for the 1st to stand (owner, 2026-10-15: "double store logic shouldnt stall the 2nd store ... first store
# is channel 10 to 20 to 1 to 10 in that order, shop 2 should just be 9 to 1 to 20 to 10"). money_swap sets SECOND_STORE.
SECOND_CHANNEL_ORDER = tuple(range(9, 0, -1)) + tuple(range(20, 9, -1))
SECOND_STORE = False
SEARCH_LATER = False


def next_place(at, channel, places, chances, order=CHANNEL_ORDER, rooms_order=SWEEP_ROOMS):
    """The next (channel, room): the first channel in `order` with rooms left, its rooms in `rooms_order` (owner,
    2026-10-13: "channel 10 to 18 the 1 to 9. you search rooms 1 then 7 to 11"; later searches: LATER_*)."""
    for c in order:
        rooms = [r for r in rooms_order if (c, r) in places]
        if rooms:
            return c, rooms[0]
    return best_place(at, channel, places, chances)


def best_place(at, channel, places, chances):
    """Of places (channel, room), the one with the most chance of space per second (owner, 2026-10-11 night: "walk
    less", "factor channel in as well"): the lowest (a channel change if another + walking to the room's portal from
    where we are, or from where a channel change lands us + a room visit) / its chance of a free spot."""
    import room_mover as rm

    def cost(p):
        if p[0] == channel:
            return travel_s(at, rm.ENTRANCE_PORTALS[p[1]]) + ROOM_VISIT_S
        return CHANNEL_S + travel_s(LANDING[0], rm.ENTRANCE_PORTALS[p[1]]) + ROOM_VISIT_S
    return min(places, key=lambda p: cost(p) / max(chances[p], 0.01))


def entrance_position(hwnd):
    """Our map position in the Entrance (from its minimap), or None."""
    import room_mover as rm
    for _ in range(3):   # (after a channel change the minimap wasn't up once: "can't see our dot", 2026-10-12 02:02)
        rm.set_minimap(hwnd, "compact")
        dot = rm.find_dot(hwnd)
        if dot is not None:
            break
        time.sleep(0.5)
    if dot is None:
        return None
    return dot[0] * rm.MINIMAP_SCALE - rm.MINIMAP_CENTER[0], dot[1]   # (find_dot's y is the floor already: GROUND_Y /
                                                                      # UPPER_Y; it was scaled again, "618, -818")


LAST_SPOT = os.path.join(sr.ROOT, "logs", "store_last_spot.json")
LAST_SPOT_MAX_S = 10 * 60   # a spot older than this isn't gone back to first (owner, 2026-10-13: 10 min; was 12 h)


def save_last_spot(room, fy, dot, door=None):
    """Where our store opened (owner, 2026-10-12: reopening, the spot just left is the best bet): channel, room, the
    floor's sign height, our dot on the room's minimap, and whether it was a door spot (None: not known)."""
    try:
        with open(LAST_SPOT, "w", encoding="utf-8") as f:
            json.dump({"channel": sr.CHANNEL, "room": room, "sign_y": fy, "dot": [dot[0], dot[1]], "at": time.time(),
                       "door": door}, f)
    except Exception:
        pass


FIRST_MAX_S = 30 * 60   # a full relist's spot (keep_last_spot) is tried first at an opening this soon after its close


def keep_last_spot(log=print):
    """A full relist (task_runner, store_relist_full.txt; owner, 2026-12-11: "in the full relist can you see if you can
    make it check same spot first before looking for new fresh spot"): the spot of the store just closed, LAST_SPOT,
    marked to be tried first at the next opening (try_last_spot: once, whatever its age or the door rooms, within
    FIRST_MAX_S of now). Only when LAST_SPOT is where our store stood (STORE_LOCATION's channel and room): True if marked."""
    try:
        last = json.load(open(LAST_SPOT, encoding="utf-8"))
        where = json.load(open(STORE_LOCATION, encoding="utf-8"))
    except (OSError, ValueError):
        log("  our store's spot isn't known: the usual search after the storage step")
        return False
    if (last.get("channel"), last.get("room")) != (where.get("channel"), where.get("room")):
        log(f"  our store's spot isn't known (the last spot saved, ch {last.get('channel')} room {last.get('room')}, isn't "
            f"where it stood, ch {where.get('channel')} room {where.get('room')}): the usual search after the storage step")
        return False
    last.update(at=time.time(), first=True)
    with open(LAST_SPOT, "w", encoding="utf-8") as f:
        json.dump(last, f)
    return True


def try_last_spot(hwnd, ch, log=print):
    """Go back to the last spot our store opened at (LAST_SPOT, under LAST_SPOT_MAX_S old) and open there:
    ("named" | "refused" | "skip", channel now, room or None). A full relist's spot (keep_last_spot's mark) is tried
    whatever its age or the door rooms, once: the mark is dropped here."""
    import room_mover as rm
    try:
        last = json.load(open(LAST_SPOT, encoding="utf-8"))
    except (OSError, ValueError):
        return "skip", ch, None
    marked = last.pop("first", False)
    if marked:   # (once: a later opening goes by the usual rules)
        with open(LAST_SPOT, "w", encoding="utf-8") as f:
            json.dump(last, f)
    first = marked and time.time() - last["at"] <= FIRST_MAX_S
    if not first and time.time() - last["at"] > LAST_SPOT_MAX_S:
        return "skip", ch, None
    if not first and last.get("door") is False and DOOR_PICKS:   # (owner, 2026-11-27: "a higher priority for closer
        log(f"  the last spot wasn't by the door: {len(DOOR_PICKS)} rooms with a free door spot tried first")   # to portal spots")
        return "skip", ch, None
    lc, room, fy, dot = last["channel"], last["room"], last["sign_y"], last["dot"]
    if not claim_room(lc, room, log):
        return "skip", ch, None
    log(f"Ch {lc} room {room}: " + ("the spot our store was just closed on (a full relist): trying it first" if first else
                                    f"the last spot our store opened at ({(time.time() - last['at']) / 60:.0f} min ago): "
                                    "trying it first"))
    here = rm.where_am_i(hwnd, fresh=True, log=log)
    if not (here == room and ch == lc):
        if here != "entrance" and not rm.back_to_entrance(hwnd, log):
            return "skip", ch, None
        if ch != lc:
            if not rm.change_channel_persistently(hwnd, lc, log, stop=STOP_SEARCH):
                return "skip", ch, None
            import channel as chan
            ch = sr.CHANNEL = chan.STATE.get("channel") or lc
        if not rm.enter_room(hwnd, room, log, keep_minimap=True):
            return "skip", ch, None
    rm.show_room_minimap(hwnd)
    floor = rm.floor_of(room, dot)
    if floor is not None and rm.go_to_floor(hwnd, room, floor, log) is None:
        log(f"  couldn't get to its floor ({floor})")
        return "refused", ch, room
    got = (rm.fast_walk_to_x if room in rm.JUMP_ROOMS else rm.walk_to_x)(hwnd, dot[0], log)
    if got is None or abs(got[0] - dot[0]) > 1.0 or abs(got[1] - dot[1]) > 2:
        log(f"  couldn't get back onto it ({got} for {dot})")
        return "refused", ch, room
    # (the permit at once, no look round or permit lookup first: owner, 2026-10-16; looked at only if refused)
    here_m, frame = None, sr.grab(hwnd)
    got, at = try_open_here(hwnd, None, ready=ready_permit(hwnd))
    if got in ("refused", "nothing"):
        here_m, frame = measure_here(hwnd, fy)
    if got == "named":
        got = {"open": "taken", "refused": "refused after naming"}.get(name_store(hwnd, at, log), "error")
    elif got == "window":   # (the Mac: the store window at once: its title typed in it)
        set_title(hwnd, at, log)
        got = "taken"
    save_try(room, None, fy, [], got, here_m, frame, log)
    log(f"  the last spot: {got}")
    if got == "taken":
        save_last_spot(room, fy, dot)
        return "named", ch, room
    return "refused", ch, room


def go_to_spot(hwnd, spot, ch, log=print):
    """To a store spot ({"channel", "room", "sign_y", "dot"}: save_last_spot's, e.g. the other money account's store
    for a handover, owner 2026-10-16) from anywhere in the Free Market: its channel, room, floor and minimap x, as
    try_last_spot goes back to ours. (True | False, the channel now)."""
    import room_mover as rm
    lc, room, dot = spot["channel"], spot["room"], spot["dot"]
    here = rm.where_am_i(hwnd, fresh=True, log=log)
    if not (here == room and ch == lc):
        if here != "entrance" and not rm.back_to_entrance(hwnd, log):
            return False, ch
        if ch != lc:
            if not rm.change_channel_persistently(hwnd, lc, log):
                return False, ch
            import channel as chan
            ch = sr.CHANNEL = chan.STATE.get("channel") or lc
        if not rm.enter_room(hwnd, room, log, keep_minimap=True):
            return False, ch
    rm.show_room_minimap(hwnd)
    floor = rm.floor_of(room, dot)
    if floor is not None and rm.go_to_floor(hwnd, room, floor, log) is None:
        log(f"  couldn't get to its floor ({floor})")
        return False, ch
    got = (rm.fast_walk_to_x if room in rm.JUMP_ROOMS else rm.walk_to_x)(hwnd, dot[0], log)
    if got is None or abs(got[0] - dot[0]) > 1.0 or abs(got[1] - dot[1]) > 2:
        log(f"  couldn't get onto it ({got} for {dot})")
        return False, ch
    return True, ch


ALIGN_TOL_PX = 2      # a handover's spot: our sign point this close (screen px) to the old store's sign point
ALIGN_MAX_DX = 80     # the old store: the sign within this far aside of ours, on our floor (ALIGN_MAX_DY)
ALIGN_MAX_DY = 30


def align_under_store(hwnd, log=print, tol=ALIGN_TOL_PX, tries=10):
    """Stand exactly where the store just above us was set up (a handover, before the old shop closes; owner
    2026-10-17: "the position you moved to was slightly right by a few pixels which is too close to the shop next to
    you. You should have move to the exact location as the original shop owner": swap 65 stood 11 px right of
    Thrifty's spot and was refused twice). go_to_spot gets onto the spot's minimap x, which is 16 screen px a pixel:
    this then matches our sign point (our name tag + SIGN_FROM_TAG) to that store's sign point (room_crawler.find_shops)
    on the same screen, with short taps (a tap's length from the gap at WALK_SPEED; halved after an overshoot). Name
    tags can't be used: ours and the old owner's overlap there. (True, dx) within tol px; (False, dx or None) if the
    store or our tag isn't seen, or it didn't get within tol."""
    import room_crawler as rc
    import room_mover as rm
    dx, best, scale, last_sign = None, None, 1.0, 0
    for _ in range(tries):
        f = sr.grab(hwnd)
        me = name_tag(f)
        if me is None:
            time.sleep(0.2)
            continue
        ox, oy = me[0] + SIGN_FROM_TAG[0], me[1] + SIGN_FROM_TAG[1]
        near = [(x - ox, y - oy) for x, y in rc.find_shops(f) if abs(y - oy) <= ALIGN_MAX_DY and abs(x - ox) <= ALIGN_MAX_DX]
        if not near:
            log(f"  lining up: no store sign within {ALIGN_MAX_DX} px of ours on our floor")
            return False, None
        dx = min(near, key=lambda d: abs(d[0]))[0]
        best = dx if best is None or abs(dx) < abs(best) else best
        if abs(dx) <= tol:
            return True, dx
        sign = 1 if dx > 0 else -1
        if last_sign and sign != last_sign:
            scale *= 0.5   # (overshot: shorter taps)
        last_sign = sign
        sr.hold_key("right" if dx > 0 else "left", max(0.01, min(0.6, scale * abs(dx) / rm.WALK_SPEED)))
        time.sleep(0.35)   # (stopped, the camera settled)
    return False, best


def try_here(hwnd, ch, log=print):
    """Where we stand, first (owner, 2026-10-12: "assess the map you are in right now for if theres a shop ... first":
    the owner had put us on a free spot and the search walked off to the last spot instead): in a room, the store opened
    right here when no store stands too close (measure_here: within MIN_GAP aside and VERT_GAP up or down); no walking,
    no minimap toggled. ("named" | "refused" | "skip", the room or None)."""
    import room_mover as rm
    here = rm.where_am_i(hwnd, fresh=True, log=log)
    if not isinstance(here, int):
        return "skip", None
    room = here
    if not claim_room(ch, room, log):   # (after a race every account stands in the same room: one tries it)
        return "skip", room
    log(f"Ch {ch} room {room}: where we stand, first")
    m, frame = measure_here(hwnd, None)
    me = name_tag(frame) if frame is not None else None
    if m is None or me is None:
        log("  our name tag isn't seen here: not tried")
        return "skip", room
    near = spot_model.near_stores(m["stores_near_dx_dy"])   # (v2's learned spacing)
    if near:
        log(f"  a store stands too close here {near}: not tried")
        return "skip", room
    slot = permit(hwnd)
    if slot is None:
        return "skip", room
    got, at = try_open_here(hwnd, slot)
    if got == "named":
        got = {"open": "taken", "refused": "refused after naming"}.get(name_store(hwnd, at, log), "error")
    fy = me[1] + SIGN_FROM_TAG[1]   # (our sign's height on screen, from here: not an entrance-view place)
    save_try(room, None, fy, [], got, m, frame, log)
    log(f"  here: {got}")
    if got == "taken":
        dot = rm.room_dot(sr.grab(hwnd))   # (only if the room's minimap is open: it isn't toggled for this)
        if dot is not None:
            save_last_spot(room, fy, dot)
        return "named", room
    return "refused", room


HANDOVER = None   # set by money_swap._open_here for tests/store_open_live.py: {"room": the old store's, "ready": ready_permit's,
                  #   "given_at": when the old store was seen closed}
HANDOVER_FIRST_S = 0.5    # a handover's first permit double-click: this long after the old store closed (owner,
                          # 2026-10-17: "lets do fixed 0.5s wait. i don't want to get a refusal"; was 1.0)
HANDOVER_SETTLE_S = 0.3   # ... and after a refusal, the popups closed, this long before the next try
                          # a refusal (its box and any other closed first), before the usual slower way (owner, 2026-10-16:
                          # "1s after old store closes and if it doesn't work, immediately try again 1s later")


def _handover_tries(hwnd, ready, given_at, log, tries=3):
    """A handover's quick tries (try_open_here's result): HANDOVER_FIRST_S after the old store closed, the
    double-click on the readied permit; refused (or nothing came), the popups closed, HANDOVER_SETTLE_S more, again, up
    to `tries` times (since 2026-10-17: 0.5 s first, retries 0.3 s apart; was two tries 1 s apart).
    The inventory stays open between them and is closed after the last refusal (the usual way starts clean)."""
    import room_crawler
    time.sleep(max(0.0, (given_at or 0) + HANDOVER_FIRST_S - time.time()))
    for k in range(tries):
        last = k == tries - 1
        got, at = try_open_here(hwnd, ready=ready, keep_inventory=not last)
        if got in ("named", "window") or last:
            return got, at
        log(f"  the old store's spot: {got} at try {k + 1}: popups closed, again in {HANDOVER_SETTLE_S:.1f} s")
        try:
            room_crawler.dismiss_popup(hwnd)
        except Exception as e:   # noqa: BLE001  (a box left open: the try below shows it)
            log(f"  (a popup didn't close: {type(e).__name__}: {e})")
        time.sleep(HANDOVER_SETTLE_S)
    return got, at


def open_right_here(hwnd, log=print, room=None, ready=None, given_at=None):
    """The store permit where we stand, whatever our rules say (the owner chose the spot): named there -> True. Nothing
    walked or toggled; the try saved like the others (save_try: what the game said, what stood around) so the rules
    learn from it. A handover (room given: the old store's, just closed) goes straight to the permit (ready: already
    found, the inventory open on it): the room isn't read again and what stands around isn't measured first (the old
    store just left the spot; owner, 2026-10-16: the gap between the two stores "takes too long"). The permit is found
    once, by try_open_here (no separate look first: the same 2026-10-16 complaint)."""
    import room_mover as rm
    here = room if room is not None else rm.where_am_i(hwnd, fresh=True, log=log)
    if not isinstance(here, int):
        log(f"  not in a room ({here}): not tried")
        return False
    m, frame, me = None, None, None
    if room is None:
        m, frame = measure_here(hwnd, None)
        me = name_tag(frame) if frame is not None else None
    got, at = _handover_tries(hwnd, ready, given_at, log) if room is not None else try_open_here(hwnd, ready=ready)
    if got == "nothing":
        log("  no store permit found on the Cash tab")
    if got == "named":
        got = {"open": "taken", "refused": "refused after naming"}.get(name_store(hwnd, at, log), "error")
    if room is not None:   # (a handover: nothing measured around us, so no try saved: one with no shops or players
        log(f"  room {here}, the old store's spot: {got}")   # near it would teach the rules a wrong "space here")
    else:
        near = (m or {}).get("stores_near_dx_dy", [])[:4]
        log(f"  room {here}, where we stand: {got}; around us: shops (dx, dy) {near}, players {(m or {}).get('players_near', [])[:4]}")
        save_try(here, None, (me[1] + SIGN_FROM_TAG[1]) if me else None, [], got, m, frame, log)
    if got == "taken":
        dot = rm.room_dot(sr.grab(hwnd))
        if dot is not None and me is not None:
            save_last_spot(here, me[1] + SIGN_FROM_TAG[1], dot)
        import channel as chan
        set_store_location(chan.STATE.get("channel"), here, "the old store's spot" if room is not None else "the owner's spot", log)
        return True
    return False


def open_in_room(hwnd, log=print):
    """ROOM_ONLY's room, where we stand at its entrance: its free spots in the crawl's look (open_at_free_spot), the
    store named at the first the game takes. True when the store window is up."""
    import channel as chan
    room, look = ROOM_ONLY
    got = open_at_free_spot(hwnd, room, crawl_db(central=False), log, look=look)
    if got == "named":
        ch = chan.STATE.get("channel") or sr.CHANNEL
        log(f"  store up in channel {ch} room {room} (a spot seen while scraping)")
        set_store_location(ch, room, "a spot seen while scraping (the pre-shop)", log)
        return True
    return False


STOP_SEARCH = None    # a callable: when it answers True the store search stops before the next room, and the filling
                      # before the next item (the lone buyer's runner: orders.pending, a buy order comes first)
SEARCH_ROOMS = None   # the rooms one search may look into before it gives up (None: no limit; the lone buyer's runner:
                      # 5, owner 2026-11-25: "it should only take maybe 2 or 3 shops or atmost 5 you visit")
ROOMY_ONLY = False    # only roomy_places (ROOMY free spots), no "where we stand" or "the last spot" first, no other room
                      # (the lone buyer's runner; owner 2026-11-25: "always choose a just barely not full room ... remove
                      # the step of your last spot. and just choose one from almost full like 2-4 shop space open")


def open_own(hwnd, log=print):
    """Our store set up and opened with whatever we hold that has a fair price (tests/store_open_live.py, run as
    money_swap.open_store runs it; a store already open counts): True when it stands open, False when not (nothing to
    list, no spot in SEARCH_ROOMS rooms, a buy order came, a listing that didn't check: logged). The lone buyer's, between
    buy orders (owner, 2026-11-25: "set up shop whenever you can between buy orders. then get the buy orders and set up
    shop again")."""
    import runpy
    try:   # (what we sell to an NPC sold there first, when it brings NPC_TRIP_MIN: npc_trip.sell_held)
        import npc_trip
        if sr.find_anchor(sr.grab(hwnd)) is None:   # (not with our store's window up: 2026-11-28 04:22, a runner started
            npc_trip.sell_held(hwnd, log)           #  on an open store walked off for 65,600 of Opal and was stuck in it)
    except Exception as e:   # noqa: BLE001  (never in the way of the store)
        log(f"  the NPC sale didn't run: {type(e).__name__}: {e}")
    try:
        return bool(runpy.run_path(os.path.join(sr.ROOT, "tests", "store_open_live.py"), run_name="__main__").get("opened"))
    except SystemExit as e:
        log(f"  store: {e}")
        return False


SPOT_CLAIMS = True   # our accounts never set up in the same channel and room at once (central_server.claim_spot; owner,
#                      2026-12-10: "you need to make it aware and not overlap"). False: as before, each on its own


def claim_room(ch, room, log=print):
    """True when this account may try channel ch, room `room` for its store: no other account of ours claimed it in the
    last 2 minutes (the server's spot claims, central_server.claim_spot; the claim is ours then). True too when that
    isn't known: no trader account, or the server out of reach or older (each on its own, as before)."""
    import traders
    a = traders.account()
    if not SPOT_CLAIMS or a is None or ch is None or room is None:
        return True
    try:
        import sync_client
        got = sync_client.post(sync_client.load_config(), "/api/traders/spot",
                               {"account": a, "channel": int(ch), "room": int(room)}, timeout=5)
    except Exception as e:   # noqa: BLE001  (never in the way of the store)
        log(f"  spot claim: the server didn't answer ({type(e).__name__}): channel {ch} room {room} tried anyway")
        return True
    if not isinstance(got, dict) or got.get("ok", True):
        return True
    log(f"Ch {ch} room {room}: {got.get('by')} is setting up its store there (claimed {got.get('age_s')} s ago): "
        f"not ours to try")
    return False


def release_room(log=print):
    """This account's spot claim dropped (a search over without a store), so the room is free for the others at once."""
    import traders
    a = traders.account()
    if not SPOT_CLAIMS or a is None:
        return
    try:
        import sync_client
        sync_client.post(sync_client.load_config(), "/api/traders/spot", {"account": a, "channel": None, "room": None},
                         timeout=5)
    except Exception:   # noqa: BLE001  (it ends by itself in 2 minutes)
        pass


def open_somewhere(hwnd, log=print, skip=(), later=None):
    """_open_somewhere; a search that ends without a store drops our spot claim (claim_room) at once."""
    up = False
    try:
        up = _open_somewhere(hwnd, log, skip, later)
        return up
    finally:
        if not up:
            release_room(log)


def _open_somewhere(hwnd, log=print, skip=(), later=None):
    """From anywhere in the Free Market: the room we're in first (no walking), then the channel and room with the most
    next channel and room in order (next_place); in each, from its entrance, the free spots on the arrival
    floor (open_at_free_spot); the store named at the first spot the game takes. True when the store window is up."""
    import channel as chan
    import room_mover as rm
    db = crawl_db(central=False)   # (where stores stood before: a buyer's own database has no crawls, 2026-11-25)
    gap = learn_rule(log)
    log(f"  spot rule: the v2 model ({os.path.basename(spot_model.MODEL)}: shops {spot_model.exclusion(0):.0f} px aside "
        f"within ~150 px up-down, each room's no-store zones), players {gap} px (from "
        f"{len(spot_tries())} tries), places refused for no seen reason skipped ({RULE_FILE})")
    chances, rate = cached_space_chances()
    if chances is not None:
        log("  chance of space by room (every channel): " + ", ".join(f"{r} {rate[r]:.0%}" for r in range(1, 12)))
        log("  by channel (rooms 7-11): " + ", ".join(f"{c} {CHANNEL_RATE[c]:.0%}" for c in
                                                      sorted(CHANNEL_RATE, key=lambda c: -CHANNEL_RATE[c])))
    ch = chan.STATE.get("channel") or chan.current_channel(hwnd, log)
    if ch is None:
        log("  couldn't read the channel")
        return False
    sr.CHANNEL = ch
    later = SEARCH_LATER if later is None else later
    order, rooms_order = (LATER_CHANNEL_ORDER, LATER_ROOMS) if later else (CHANNEL_ORDER, SWEEP_ROOMS)
    if SECOND_STORE:   # (the 2nd of two stores: the other way round, at the same time as the 1st; owner 2026-10-15)
        order = SECOND_CHANNEL_ORDER
    log(f"  search order: channels {', '.join(map(str, order))}; rooms {', '.join(map(str, rooms_order))} in each")
    # (two shops may share a channel and a room: owner, 2026-10-16 "you don't have to avoid same channel or same room
    #  anymore. just search in the usual way"; was 2026-10-14: they "can't overlap")
    roomy = [p for p in roomy_places() if p not in skip]   # (tried first, then the usual order)
    if roomy:
        log(f"  {len(roomy)} channel-room pairs tried first: a free door spot seen in the last {DOOR_FRESH_MIN} min (rooms "
            f"{DOOR_ROOMS[0]}-{DOOR_ROOMS[-1]}, the best channel first), then {ROOMY[0]}-{ROOMY[1]} free spots seen in the last "
            f"{ROOMY_FRESH_H} h, {ROOMY_FULL:.0%}+ full, the newest look first: "
            + ", ".join(f"ch {c} room {r}" for c, r in roomy[:8]) + (" ..." if len(roomy) > 8 else ""))
    left = (set(roomy) if ROOMY_ONLY else {(c, r) for c in order for r in rooms_order} | set(roomy)) - set(skip)
    if not SPACE_ONLY and not ROOMY_ONLY:   # (a space test only tries free spots: these two would open a store for real)
        got, here_room = try_here(hwnd, ch, log)
        if got == "named":
            log(f"  store up in channel {ch} room {here_room}, where we stood")
            set_store_location(ch, here_room, "where we stood", log)
            return True
        got, ch, last_room = try_last_spot(hwnd, ch, log)
        if got == "named":
            log(f"  store up in channel {ch} room {last_room}")
            set_store_location(ch, last_room, "the last spot", log)
            return True
    sr.CHANNEL = ch
    here = rm.where_am_i(hwnd, fresh=True, log=log)   # (in the last spot's room: its other spots next)
    at, landed, looked = None, False, 0
    while left:
        if STOP_SEARCH is not None and STOP_SEARCH():
            log("  the search stopped: a buy order came")
            return False
        if SEARCH_ROOMS is not None and looked >= SEARCH_ROOMS:
            log(f"  the search stopped: no spot in the {looked} rooms looked into")
            return False
        if isinstance(here, int) and (ch, here) in left and not claim_room(ch, here, log):
            left.discard((ch, here))   # (another account of ours sets up here: out to the Entrance, the next place)
            continue
        if isinstance(here, int) and (ch, here) in left:
            room = here
            log(f"Ch {ch} room {room} (we're in it): looking for space")
            if not rm.back_to_room_entrance(hwnd, room, log, keep_minimap=True):
                log("  couldn't get to the room's entrance")
                return False
            if room in rm.JUMP_ROOMS:
                sr.press_key("shift")   # (the arrival jump: the camera rises to the crawls' view)
                time.sleep(1.0)
        else:
            if here != "entrance" and not rm.back_to_entrance(hwnd, log):
                log("  couldn't get to the Entrance")
                return False
            if at is None:
                at = entrance_position(hwnd)
                if at is not None and landed:
                    LANDING[0] = at
                    log(f"  landed at Entrance {at[0]:.0f}, {at[1]:.0f}")
                landed = False
            if at is None:
                log("  can't see our dot on the Entrance's minimap")
                return False
            nch, room = (next((p for p in roomy if p in left), None)
                         or next_place(at, ch, left, chances, order, rooms_order))
            if not claim_room(nch, room, log):   # (another account of ours is on its way there or setting up)
                left.discard((nch, room))
                continue
            log(f"Ch {nch} room {room}" + (f": {chances[(nch, room)]:.0%} chance of space" if chances else "")
                + (f", from channel {ch}" if nch != ch else f", {travel_s(at, rm.ENTRANCE_PORTALS[room]):.0f} s away"))
            if nch != ch:
                if not rm.change_channel_persistently(hwnd, nch, log, stop=STOP_SEARCH):
                    log(f"  couldn't change to channel {nch}")
                    left = {p for p in left if p[0] != nch}
                    here = rm.where_am_i(hwnd, fresh=True, log=log)
                    continue
                ch = sr.CHANNEL = chan.STATE.get("channel") or nch
                at, landed = None, True   # (the minimap again: a channel change lands us on the ground floor)
                here = "entrance"
                continue
            if not rm.enter_room(hwnd, room, log, keep_minimap=True):
                log(f"  couldn't get into room {room}")
                left.discard((ch, room))
                at, here = None, rm.where_am_i(hwnd, fresh=True, log=log)
                continue
        left.discard((ch, room))
        looked += 1
        got = open_at_free_spot(hwnd, room, db, log, door_only=(ch, room) in DOOR_PICKS)
        if got != "named":
            NO_SPOT[(ch, room)] = time.time()
        if got == "space test":
            return False
        if got == "named":
            log(f"  store up in channel {ch} room {room}")
            set_store_location(ch, room, "found a spot", log)
            return True
        if got == "error":
            return False
        if not rm.back_to_room_entrance(hwnd, room, log, keep_minimap=True) \
                or not rm.leave_room(hwnd, log, keep_minimap=True):
            log("  couldn't leave the room")
            return False
        here, at = "entrance", rm.ENTRANCE_PORTALS[room]   # (out of a room: on its portal)
    log("  no channel or room had space")
    return False
