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


# ---------- stage 2: what goes into the store ----------
SLOTS = 18
STORE_NAME = "NX and Scrolls"   # (owner, 2026-10-11 night)


def plan(inventory, feed, buys):
    """The store's listings, in store order: [{tab, slot, name, item_id, count, price, cost_each, profit, kind}].
    Only what the buyer bought and is still held (owner: "only sell what the buyer bought": at most the units bought,
    at their average cost); the price is sell_price(the feed's fair); a listing that would sell below cost after the
    fee is left out (owner's rule: never below cost / 0.97). The SLOTS with the most profit if all sell, then NX items
    first, scrolls second (owner, 2026-10-11 night). inventory: {tab: read_tab()}; feed: {item_id: row}; buys:
    buyer.py's logs/buys.jsonl records. Returns (listings, notes)."""
    names = traded_names()
    bought = {}
    for r in buys:
        if r.get("outcome") == "bought":
            b = bought.setdefault(r["item_id"], [0, 0.0])
            b[0] += r["units"]
            b[1] += r["cost"]
    out, notes = [], []
    for tab, slots in inventory.items():
        for s in slots:
            iid = names.get(s["name"]) if s["name"] else None
            if iid is None:
                notes.append(f"{tab} slot {s['slot']}: {s['name'] or 'unknown'} ({s['why']}): not listed")
                continue
            if iid not in bought:
                notes.append(f"{s['name']}: not bought by the buyer: not listed")
                continue
            row = feed.get(iid)
            if row is None:
                notes.append(f"{s['name']}: no fair price in the feed: not listed")
                continue
            units_bought, cost = bought[iid]
            count = min(s["count"], units_bought)
            cost_each = cost / units_bought
            price = sell_price(row["fair"])
            if price * (1 - FEE) < cost_each:
                notes.append(f"{s['name']}: {price:,} would sell below cost ({cost_each:,.0f}): not listed")
                continue
            out.append({"tab": tab, "slot": s["slot"], "name": s["name"], "item_id": iid, "count": count, "price": price,
                        "fair": row["fair"], "cost_each": round(cost_each),
                        "profit": round(count * (price * (1 - FEE) - cost_each)),
                        "kind": "NX" if tab == "deco" else "scroll"})
    out.sort(key=lambda e: -e["profit"])
    for e in out[SLOTS:]:
        notes.append(f"{e['name']}: not in the {SLOTS} most profitable slots")
    chosen = out[:SLOTS]
    chosen.sort(key=lambda e: (e["kind"] != "NX", -e["profit"]))
    return chosen, notes


# ---------- stage 3: filling the store (before it's opened) ----------
def _template(name):
    return cv2.imread(os.path.join(sr.ROOT, "templates", name))


TO_SELL = _template("store_to_sell_title.png")          # the TO SELL box's title (its top-left: the offsets below)
CANT_OPEN = _template("store_cant_open_here.png")       # "You can't open a store here"
NAME_PROMPT = _template("store_name_prompt.png")        # "Please enter the name of your store."
OPEN_CONFIRM = _template("store_open_confirm.png")      # "Are you sure you want to open your store?"
TO_SELL_COUNT, TO_SELL_PRICE, TO_SELL_OK = (165, 34), (165, 54), (153, 123)
TO_SELL_FIELD = (112, 26, 108, 15)                       # the count field's box from the title (x, y, w, h); price +20
CANT_OPEN_OK = (180, 52)
NAME_FIELD = (114, 31)
CONFIRM_OK = (155, 69)
OPEN_STORE_BTN = (41, 38)                                # from the store window's anchor (shop_reader.find_anchor)
STORE_LIST_POINT = (-62, 117)                            # a point inside the store's item list
BOX_WAIT_S = 3.0
MATCH = 0.9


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
        time.sleep(0.1)
    return None, None


def type_text(text):
    for ch in text:
        if ch == " ":
            sr.press_key("space")
        elif ch.isupper():
            sr.key_down("shift")
            sr.press_key(ch.lower())
            sr.key_up("shift")
        else:
            sr.press_key(ch)
        time.sleep(0.03)


def set_field(hwnd, x, y, value, width=12):
    """Click a text box at (x, y) (its right part: the caret goes to the end), clear it and type value."""
    sr.click(hwnd, x + 30, y, jitter_x=2, jitter_y=1)
    for _ in range(width):
        sr.press_key("backspace")
    type_text(str(value))


def field_digits(frame, at, dy):
    """The digits typed in a TO SELL box field (OCR), or ''."""
    x, y, w, h = TO_SELL_FIELD
    crop = frame[at[1] + y + dy:at[1] + y + dy + h, at[0] + x:at[0] + x + w]
    big = cv2.resize(crop, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    # the first group of digits: the text cursor after them reads as more ("199999999 19", 2026-10-11)
    groups = re.findall(r"[0-9Oo]+", sr.ocr_text(big))
    return groups[0].replace("O", "0").replace("o", "0") if groups else ""


def store_rows(hwnd):
    """(the store's listings as read: shop_reader.parse_rows on the store window, its anchor) or ([], None)."""
    f = sr.grab(hwnd)
    a = sr.find_anchor(f)
    return (sr.parse_rows(sr.row_images(f, a)), a) if a is not None else ([], None)


def add_listing(hwnd, e, n_before):
    """Put one planned listing in the store and check it: (ok, why)."""
    inv = ensure_open(hwnd)
    if inv is None:
        return False, "the inventory didn't open"
    click_tab(hwnd, inv, e["tab"])
    x, y = slot_xy(inv, e["slot"])
    sr.click(hwnd, x + SLOT_SIZE // 2, y + SLOT_SIZE // 2, jitter_x=3, jitter_y=3)   # (the item follows the cursor)
    time.sleep(0.25)
    _, store_anchor = store_rows(hwnd)
    if store_anchor is None:
        return False, "the store window isn't open"
    sr.click(hwnd, store_anchor[0] + STORE_LIST_POINT[0], store_anchor[1] + STORE_LIST_POINT[1], jitter_x=6, jitter_y=6)
    k, at = wait_for(hwnd, [TO_SELL])
    if at is None:
        sr.press_key("esc")
        return False, "the TO SELL box didn't open"
    if e["kind"] != "NX" or e["count"] != 1:
        set_field(hwnd, at[0] + TO_SELL_COUNT[0], at[1] + TO_SELL_COUNT[1], e["count"], width=6)
    set_field(hwnd, at[0] + TO_SELL_PRICE[0], at[1] + TO_SELL_PRICE[1], e["price"])
    time.sleep(0.2)
    f = sr.grab(hwnd)
    got_count, got_price = field_digits(f, at, 0), field_digits(f, at, 20)
    if got_count != str(e["count"]) or got_price != str(e["price"]):
        sr.press_key("esc")   # (CANCEL: nothing listed)
        return False, f"the box reads count {got_count!r} price {got_price!r}, not {e['count']} / {e['price']}: cancelled"
    sr.click(hwnd, at[0] + TO_SELL_OK[0], at[1] + TO_SELL_OK[1], jitter_x=3, jitter_y=2)
    time.sleep(0.6)
    rows, _ = store_rows(hwnd)
    if len(rows) != n_before + 1:
        return False, f"the store shows {len(rows)} listings after adding, not {n_before + 1}"
    r = rows[-1]
    shown = re.sub(r"(\.+|…)$", "", r["item_name"]).rstrip()
    if not (r["item_name"] == e["name"] or e["name"].startswith(shown)) or r["price"] != e["price"] \
            or (r["quantity"] or 1) != e["count"]:
        return False, (f"the store shows {r['item_name']!r} x{r['quantity']} at {r['price']} for {e['name']!r} "
                       f"x{e['count']} at {e['price']}: check it by hand")
    return True, "listed"


# ---------- stage 4: a spot, the permit, the name, open ----------
STEP_S = 0.35            # one step along the floor between tries
TRIES_RIGHT, TRIES_LEFT = 4, 8


def permit_slot(hwnd):
    """The Cash tab slot holding the store permit (its tooltip's title says permit), or None."""
    inv = ensure_open(hwnd)
    click_tab(hwnd, inv, "cash")
    park(hwnd)
    time.sleep(0.3)
    frame = sr.grab(hwnd)
    for i in range(COLS * ROWS):
        if not occupied(frame, inv, i):
            continue
        park(hwnd)
        time.sleep(0.2)
        ref = sr.grab(hwnd)
        x, y = slot_xy(inv, i)
        cx, cy = x + SLOT_SIZE // 2, y + SLOT_SIZE // 2
        left, top, _, _ = sr.client_rect(hwnd)
        sr.move_mouse(left + cx, top + cy)
        time.sleep(0.5)
        found = sr.read_tooltip(sr.grab(hwnd), cx, cy, ref)
        title = sr.tooltip_title_text(found[0]) if found and found[0] is not None else ""
        if "permit" in title.lower():
            return i
    return None


def try_open_here(hwnd, slot):
    """Double-click the permit: ("named", box) with the name box up, ("refused", None) after closing the game's
    "You can't open a store here", or ("nothing", None)."""
    inv = ensure_open(hwnd)
    click_tab(hwnd, inv, "cash")
    x, y = slot_xy(inv, slot)
    sr.click(hwnd, x + SLOT_SIZE // 2, y + SLOT_SIZE // 2, double=True, jitter_x=3, jitter_y=3)
    k, at = wait_for(hwnd, [NAME_PROMPT, CANT_OPEN])
    if k == 0:
        return "named", at
    if k == 1:
        sr.click(hwnd, at[0] + CANT_OPEN_OK[0], at[1] + CANT_OPEN_OK[1], jitter_x=3, jitter_y=2)
        time.sleep(0.3)
        return "refused", None
    return "nothing", None


def find_spot_and_name(hwnd, log=print):
    """Step along the floor until the game takes the permit (up to TRIES_RIGHT steps right, then back past the start
    up to TRIES_LEFT steps left), then name the store. True when the store window is up."""
    slot = permit_slot(hwnd)
    if slot is None:
        log("  no store permit found on the Cash tab")
        return False
    moves = [None] + ["right"] * TRIES_RIGHT + ["left"] * (TRIES_RIGHT + TRIES_LEFT)
    for k, move in enumerate(moves):
        if move:
            sr.hold_key(move, STEP_S)
            time.sleep(0.3)
        got, at = try_open_here(hwnd, slot)
        log(f"  spot try {k + 1}: {got}")
        if got == "named":
            sr.click(hwnd, at[0] + NAME_FIELD[0], at[1] + NAME_FIELD[1], jitter_x=10, jitter_y=1)
            type_text(STORE_NAME)
            sr.press_key("enter")
            for _ in range(30):
                time.sleep(0.1)
                if store_rows(hwnd)[1] is not None:
                    return True
            log("  named, but the store window didn't open")
            return False
    log("  no spot here took the permit")
    return False


def open_store(hwnd):
    """OPEN STORE and its confirmation: True once the confirmation was answered."""
    _, a = store_rows(hwnd)
    if a is None:
        return False
    sr.click(hwnd, a[0] + OPEN_STORE_BTN[0], a[1] + OPEN_STORE_BTN[1], jitter_x=4, jitter_y=2)
    k, at = wait_for(hwnd, [OPEN_CONFIRM])
    if at is None:
        return False
    sr.click(hwnd, at[0] + CONFIRM_OK[0], at[1] + CONFIRM_OK[1], jitter_x=3, jitter_y=2)
    time.sleep(0.6)
    return find(sr.grab(hwnd), OPEN_CONFIRM) is None
