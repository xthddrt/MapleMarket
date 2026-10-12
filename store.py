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
import os
import re
import time

import cv2
import numpy as np

import shop_reader as sr

INVENTORY_TITLE = cv2.imread(os.path.join(sr.ROOT, "templates", "inventory_title.png"))
TITLE_MIN_MATCH = 0.85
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


FEE = 0.03


def sell_price(fair):
    """Our store's price (owner, 2026-10-11 night): fair less 3%, rounded DOWN to a price ending in 999 (fair 44,876 ->
    43,530 -> 42,999); under 999, to one ending in 99 (816 -> 791 -> 699); under 99, the whole mesos."""
    p = int(fair * (1 - FEE))
    if p >= 999:
        return (p + 1) // 1000 * 1000 - 1
    if p >= 99:
        return (p + 1) // 100 * 100 - 1
    return max(1, p)


def find_inventory(frame):
    """Top-left (x, y) of the ITEM INVENTORY window's title bar, or None."""
    res = cv2.matchTemplate(frame, INVENTORY_TITLE, cv2.TM_CCOEFF_NORMED)
    _, best, _, at = cv2.minMaxLoc(res)
    return at if best >= TITLE_MIN_MATCH else None


def ensure_open(hwnd):
    """The inventory's anchor, opening it with I if it isn't open; None if it won't open."""
    for _ in range(2):
        a = find_inventory(sr.grab(hwnd))
        if a is not None:
            return a
        sr.press_key("i")
        time.sleep(0.5)
    return find_inventory(sr.grab(hwnd))


def click_tab(hwnd, anchor, tab):
    dx, dy = TABS[tab]
    sr.click(hwnd, anchor[0] + dx, anchor[1] + dy, jitter_x=3, jitter_y=1)
    time.sleep(0.3)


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


def traded_names():
    """{name: item_id} of the items we trade."""
    if not _traded_names:
        import sqlite3
        import trade_items
        db = sqlite3.connect(f"file:{sr.DB_PATH}?mode=ro", uri=True)
        ids = trade_items.tradeable_ids(db)
        for iid, name in db.execute("SELECT item_id, name FROM game_items"):
            if iid in ids:
                _traded_names.setdefault(name, iid)
    return _traded_names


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
    return None, f"title {title!r} fits {close[:4]} about equally"


def park(hwnd):
    """The cursor on the bottom status bar (the level and name: nothing pops up there), off the inventory."""
    left, top, _, _ = sr.client_rect(hwnd)
    sr.move_mouse(left + 340, top + 748)


def hover_name(hwnd, anchor, i, save_dir=None):
    """(name, title OCR, why) of slot i's item, from its tooltip."""
    park(hwnd)
    time.sleep(0.25)
    ref = sr.grab(hwnd)
    x, y = slot_xy(anchor, i)
    cx, cy = x + SLOT_SIZE // 2, y + SLOT_SIZE // 2
    left, top, _, _ = sr.client_rect(hwnd)
    sr.move_mouse(left + cx, top + cy)
    end, found = time.time() + TOOLTIP_WAIT_S, None
    while time.time() < end and found is None:
        time.sleep(0.12)
        f = sr.grab(hwnd)
        found = sr.read_tooltip(f, cx, cy, ref)
    if found is None:
        return None, "", "no tooltip"
    line, box = found
    title = sr.tooltip_title_text(line) if line is not None else ""
    text = ""
    if save_dir:
        cv2.imwrite(os.path.join(save_dir, f"slot{i:02d}_tooltip.png"), box)
    name, why = match_name(title)
    if name is None and "equally" in why:
        res, _ = sr.stats_ocr(cv2.resize(box, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC))
        text = " ".join(r[1] for r in (res or []))
        name, why = match_name(title, text)
    return name, title, why


def read_tab(hwnd, tab, save_dir=None):
    """[{slot, count, name, title_ocr, why}] of a tab's occupied slots (the shown page)."""
    anchor = ensure_open(hwnd)
    if anchor is None:
        raise RuntimeError("the ITEM INVENTORY didn't open")
    click_tab(hwnd, anchor, tab)
    park(hwnd)
    time.sleep(0.3)
    frame = sr.grab(hwnd)
    if save_dir:
        cv2.imwrite(os.path.join(save_dir, f"{tab}.png"), frame)
    out = []
    for i in range(COLS * ROWS):
        if not occupied(frame, anchor, i):
            continue
        name, title, why = hover_name(hwnd, anchor, i, save_dir)
        out.append({"slot": i, "count": slot_count(frame, anchor, i), "name": name, "title_ocr": title, "why": why})
    return out
