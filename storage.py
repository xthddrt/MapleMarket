"""Storage: the Storage Keeper keeps items for us (owner, 2026-12-10: "i put items into the storage and took it out. it
takes 100mesos to put in. so in the future you can do this. to have inventory management").

The owner's own trip on Counterfeits (:8, 2026-12-09 20:31:13-20:32:08 CST; tools/record_display.py's clicks and
screenshots, and :8's packet recording):
  - our store closed, out of its room into the Free Market Entrance (map 80002000);
  - Scrooge, the Storage Keeper (on the top ledge, beside Fredrick the Store Banker, above dot x ~54.5), double-clicked
    from where we stood: his window opens at once, no talk;
  - its right half is our inventory (tabs Equip, Use, Set-up, Etc.; no Cash or Deco), a tab's items drawn in their
    slots' order with no gaps (the owner double-clicked the first cell 22 times: slots 1, 2, 3, 4, 5, 6, 8, 9, ... 29
    went in, in that order); one double-clicked: a stack asks "How many will you store?" (all of it filled in: Enter),
    then "It costs 100 mesos to store the item(s). Are you sure ...?" (Enter). The game server: an inventory message
    emptying that slot, and our mesos 100 less (49,586,358 -> 49,584,158 for the 22);
  - its left half is what's stored ("All"), in the order it went in; one double-clicked: a stack asks how many, then
    "Are you sure you want to recover the item(s) from storage?" (Enter); free. The game server: an inventory message
    with the item in a new slot. The owner's 5 (cells 15, 17, 12, 12, 8 as the list closed up) were each the item that
    order says: Earring LUK Scroll: Greater, Earring INT Scroll: Greater, Two-handed Sword Attack Scroll: Greater, Pet
    Equip Speed Scroll: Greater x2, Wand Magic Attack Scroll: Greater;
  - EXIT (top of the left half) closes it.

The places are measured on those screenshots, in the game window (its client area at (4, 30) on the display): cells
32 px square, 36 across and 34 down, 5 wide and 6 rows in view (more need the list scrolled: not done here). Before
each double-click the cell's tooltip names the item (OCR), so a wrong cell is never stored or taken.

The packet recording keeps no storage message of its own (packet_numbers: none named), so what's stored is kept here,
logs/storage.json, in the order it went in, from each step the game server confirmed (inventory message, mesos);
logs/storage.jsonl has every step.

    MM_DISPLAY=:8 linux/own_display.sh .venv/bin/python tests/storage_live.py put <item_id> | take <item_id> | show
"""
import contextlib
import difflib
import functools
import json
import os
import re
import time
from datetime import datetime

import room_mover as rm
import shop_reader as sr

FEE = 100                       # mesos for each item stored (taking out is free)
KEEPER_TAG = "storagekeeper"    # his name tag's second line ("Scrooge" over "Storage Keeper")
TAG_BOX = (0, 0, 1366, 420)     # where his tag is looked for: the top of the screen (the ledge)
ABOVE_TAG = 45                  # his body this far above the tag's middle (the owner's double-click: y 103, tag at 147)
KEEPER_DOT = 54.5               # the minimap x under him (Counterfeits stood there, his tag straight above, 20:40)
WINDOW_BOX = (560, 205, 900, 275)   # EXIT, TAKE OUT, ORGANIZE ITEM (left), STORE (right): his window is open
EXIT = (641, 222)
TABS = {"equip": (711, 310), "use": (756, 309), "setup": (799, 310), "etc": (844, 310)}   # our inventory's tabs
STORED_CELL0 = (498, 346)       # what's stored ("All"): the first cell's middle
HELD_CELL0 = (706, 346)         # our inventory's open tab: the first cell's middle
PITCH = (36, 34)
COLS, ROWS = 5, 6
BOX = (560, 330, 830, 445)      # the boxes after a double-click ("How many ...", the fee's, "recover ...")
TIP = (6, -6, 360, 26)          # a tooltip's first line (the item's name), from the cursor: x0, y0, x1, y1
MATCH = 0.8                     # a tooltip's name this alike (difflib, letters only) is the item
OPEN_S, BOX_S, SERVER_S = 4.0, 3.0, 4.0
LEDGER = os.path.join(sr.ROOT, "logs", "storage.json")
STEPS_LOG = os.path.join(sr.ROOT, "logs", "storage.jsonl")


class Failed(Exception):
    pass


_TAB = [None]   # our inventory's tab open in his window (None: not known, or the window closed)


def switch_tab(tab):
    """True when `tab` must be clicked: another one is open, or none known since the window opened. The tab stays open
    for the next item (owner, 2026-12-10: "you don't have to constantly reclick the tab. you stay in that same tab until
    you switch it")."""
    if _TAB[0] == tab:
        return False
    _TAB[0] = tab
    return True


def _paced(f):
    @functools.wraps(f)
    def run(*a, **kw):
        with pace():
            return f(*a, **kw)
    return run


@contextlib.contextmanager
def pace():
    """Storage at the fastest people's pace, never faster (owner, 2026-12-10: "make sure when you use storage to use
    humanized speed, you went lightning fast. so just a variance top 90 percentile fast not unhuman fast"): sr.RUSH, the
    buy trip's top-10% timings (shop_reader.RUSH_*: the look at a new target or box, glides by distance, the rest before
    a press, keys held, each random within its range), whatever pace the process had (a scraper's has none of these)."""
    was = sr.RUSH
    sr.RUSH = True
    try:
        yield
    finally:
        sr.RUSH = was


def _letters(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def cell(origin, index):
    """(x, y) of the index-th cell (from 0) of a 5-wide grid starting at origin; None past the rows in view."""
    if not 0 <= index < COLS * ROWS:
        return None
    return origin[0] + PITCH[0] * (index % COLS), origin[1] + PITCH[1] * (index // COLS)


def held_index(tab_slots, pos):
    """The cell our item at slot pos is drawn in: the tab's items in slot order, no gaps."""
    return sorted(tab_slots).index(pos)


def held_units(inv, tab, item_id):
    """Units of item_id in our inventory's tab (inv: packet_shop.inventory_now()'s; None counts 0)."""
    return sum(v[1] for v in ((inv or {}).get(tab) or {}).values() if v[0] == item_id)


def box_kind(text):
    """Which box the words are: "count" (how many), "fee" (store, 100 mesos), "recover" (take out), or None."""
    t = _letters(text)
    if "howmany" in t:
        return "count"
    if "costs" in t or "storetheitem" in t:
        return "fee"
    if "recover" in t:
        return "recover"
    return None


def same_name(read, want):
    return difflib.SequenceMatcher(None, _letters(read), _letters(want)).ratio() >= MATCH


# --- what's stored (in the order it went in: the order of the window's list)

def stored():
    """[{"item_id", "name", "units", "tab", "at"}] in storage, oldest first."""
    try:
        return json.load(open(LEDGER, encoding="utf-8")).get("items") or []
    except (OSError, ValueError):
        return []


def _save(items):
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    tmp = LEDGER + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"items": items, "at": datetime.now().isoformat(timespec="seconds")}, f, indent=1)
    os.replace(tmp, LEDGER)


def _step(kind, **kw):
    os.makedirs(os.path.dirname(STEPS_LOG), exist_ok=True)
    with open(STEPS_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "step": kind, **kw}) + "\n")


def stored_index(items, item_id):
    """The cell of the first stored stack of item_id, or None: not stored."""
    return next((i for i, it in enumerate(items) if it["item_id"] == item_id), None)


# --- the screen

def _words(hwnd, box):
    x0, y0, x1, y1 = box
    res, _ = sr.ocr(sr.grab(hwnd)[max(y0, 0):y1, max(x0, 0):x1])
    return [(t.strip(), max(x0, 0) + int((b[0][0] + b[2][0]) / 2), max(y0, 0) + int((b[0][1] + b[2][1]) / 2))
            for b, t, _ in res or []]


def is_open(hwnd):
    t = _letters(" ".join(w for w, _, _ in _words(hwnd, WINDOW_BOX)))
    return "takeout" in t or "organize" in t


def _keeper(hwnd):
    """(x, y) of his name tag's "Storage Keeper" line, or None: not in view."""
    return next(((x, y) for w, x, y in _words(hwnd, TAG_BOX) if KEEPER_TAG in _letters(w)), None)


def _box(hwnd, timeout=BOX_S):
    """The box up now ("count", "fee", "recover"), waited for up to timeout; None: none came."""
    end = time.time() + timeout
    while True:
        kind = box_kind(" ".join(w for w, _, _ in _words(hwnd, BOX)))
        if kind or time.time() >= end:
            return kind
        time.sleep(0.15)


def _tooltip(hwnd, x, y):
    """The item's name in the tooltip of cell (x, y): the cursor rested there first."""
    left, top, _, _ = sr.client_rect(hwnd)
    cx, cy = sr.gio.cursor_pos()
    if abs(cx - left - x) < PITCH[0] and abs(cy - top - y) < PITCH[1]:
        # (the cursor on that cell already, the list closed up under it after a take-out: the old item's tooltip stays
        #  until the cursor moves, so off the cell and back; 2026-12-09 20:43:49, cell 17 still named the scroll just
        #  taken out)
        sr.move_mouse(left + x, top + y - PITCH[1])
        time.sleep(0.15)
    sr.move_mouse(left + x, top + y)
    time.sleep(0.45)
    words = _words(hwnd, (x + TIP[0], y + TIP[1], x + TIP[2], y + TIP[3]))
    return words[0][0] if words else ""


@_paced
def open_window(hwnd, log=print):
    """His window open, from anywhere in the Free Market (out to the Entrance first; our own store must be closed
    before). Raises Failed."""
    import packet_shop
    if is_open(hwnd):
        return
    if packet_shop.map_now() != packet_shop.FM_MAP and not rm.to_entrance(hwnd, log):
        raise Failed("not in the Free Market Entrance")
    tag = _keeper(hwnd)
    if tag is None:
        log("  the Storage Keeper isn't in view: walking under him")
        rm.walk_to_dot(hwnd, KEEPER_DOT, log)
        tag = _keeper(hwnd)
    if tag is None:
        raise Failed("no Storage Keeper in view")
    t0 = time.time()
    _TAB[0] = None
    sr.click(hwnd, tag[0], tag[1] - ABOVE_TAG, double=True, jitter_x=3, jitter_y=3)
    end = time.time() + OPEN_S
    while not is_open(hwnd):
        if time.time() >= end:
            raise Failed("his window didn't open")
        time.sleep(0.2)
    log(f"  storage open ({time.time() - t0:.1f}s)")


@_paced
def close_window(hwnd, log=print):
    _TAB[0] = None
    if not is_open(hwnd):
        return True
    sr.click(hwnd, *EXIT, jitter_x=3, jitter_y=2)
    end = time.time() + 2.0
    while time.time() < end:
        time.sleep(0.25)
        if not is_open(hwnd):
            log("  storage closed")
            return True
    log("  storage: EXIT didn't close it")
    return False


def _through_boxes(hwnd, last, what):
    """Enter on each box of a double-click until `last` ("fee" or "recover"): a stack's count box first (all of it)."""
    for _ in range(3):
        kind = _box(hwnd)
        if kind is None:
            raise Failed(f"no box after double-clicking {what}")
        sr.react()   # (the box seen before its Enter: the owner's came ~0.2 s after it showed)
        sr.press_key("enter")
        if kind == last:
            return
        time.sleep(0.3)
    raise Failed(f"the boxes for {what} didn't end")


@_paced
def put(hwnd, item_id, name=None, log=print):
    """One stack of item_id from our inventory into storage (its window open): its tab, its cell (checked by the
    tooltip's name), double-click, the boxes; done when the game server empties its slot and takes FEE mesos. Returns
    the units stored. Raises Failed."""
    import packet_shop
    inv = packet_shop.inventory_now()
    if inv is None:
        raise Failed("our inventory isn't known (no fresh packet recording)")
    found = [(tab, pos, v) for tab in TABS for pos, v in sorted((inv.get(tab) or {}).items()) if v[0] == item_id]
    if not found:
        raise Failed(f"item {item_id} isn't in our inventory's {', '.join(TABS)} tabs")
    tab, pos, v = found[0]
    name = name or packet_shop.item_name(item_id) or str(item_id)
    units = v[1]
    at = cell(HELD_CELL0, held_index(inv[tab], pos))
    if at is None:
        raise Failed(f"{name} is past the {COLS * ROWS} cells in view of the {tab} tab (slot {pos})")
    if switch_tab(tab):
        sr.click(hwnd, *TABS[tab], jitter_x=3, jitter_y=1)
        time.sleep(0.3)
    read = _tooltip(hwnd, *at)
    if not same_name(read, name):
        raise Failed(f"the {tab} tab's cell for slot {pos} shows {read!r}, not {name}")
    before = packet_shop.mesos_now()
    sr.click(hwnd, *at, double=True, jitter_x=3, jitter_y=3)
    _through_boxes(hwnd, "fee", name)
    end = time.time() + SERVER_S
    while time.time() < end:
        inv2, now = packet_shop.inventory_now() or {}, packet_shop.mesos_now()
        if pos not in (inv2.get(tab) or {}) and now and before and now[1] == before[1] - FEE:
            items = stored() + [{"item_id": item_id, "name": name, "units": units, "tab": tab,
                                 "at": datetime.now().isoformat(timespec="seconds")}]
            _save(items)
            _step("put", item_id=item_id, name=name, units=units, tab=tab, slot=pos, mesos=now[1])
            log(f"  stored {units} x {name} ({tab} slot {pos}): -{FEE} mesos, {now[1]:,} left")
            return units
        time.sleep(0.1)
    raise Failed(f"the game server didn't confirm {name} stored (slot {pos} still held, or no -{FEE} mesos)")


@_paced
def take(hwnd, item_id, log=print):
    """The first stored stack of item_id back into our inventory (his window open): its cell (the order it went in,
    checked by the tooltip's name), double-click, the boxes; done when the game server puts it in a slot. Returns the
    units. Raises Failed."""
    import packet_shop
    items = stored()
    i = stored_index(items, item_id)
    if i is None:
        raise Failed(f"item {item_id} isn't in storage (logs/storage.json)")
    it = items[i]
    at = cell(STORED_CELL0, i)
    if at is None:
        raise Failed(f"{it['name']} is past the {COLS * ROWS} stored cells in view (cell {i})")
    read = _tooltip(hwnd, *at)
    if not same_name(read, it["name"]):
        raise Failed(f"stored cell {i} shows {read!r}, not {it['name']} (logs/storage.json out of step?)")
    had = held_units(packet_shop.inventory_now(), it["tab"], item_id)
    sr.click(hwnd, *at, double=True, jitter_x=3, jitter_y=3)
    _through_boxes(hwnd, "recover", it["name"])
    end = time.time() + SERVER_S
    while time.time() < end:
        now = held_units(packet_shop.inventory_now(), it["tab"], item_id)
        if now > had:   # (into a new slot, or onto a stack of it we hold)
            _save(items[:i] + items[i + 1:])
            _step("take", item_id=item_id, name=it["name"], units=now - had, tab=it["tab"])
            log(f"  took out {now - had} x {it['name']} (now {now} held)")
            return now - had
        time.sleep(0.1)
    raise Failed(f"the game server didn't put {it['name']} back in our inventory")
