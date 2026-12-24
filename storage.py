"""Storage: the Storage Keeper keeps items for us (owner, 2026-12-10: "i put items into the storage and took it out. it
takes 100mesos to put in. so in the future you can do this. to have inventory management"). When to use it:
storage_policy.py.

The owner's own trip on Counterfeits (:8, 2026-12-09 20:31:13-20:32:08 CST; tools/record_display.py's clicks and
screenshots, and :8's packet recording):
  - our store closed, out of its room into the Free Market Entrance (map 80002000);
  - Scrooge, the Storage Keeper (on the top ledge, beside Fredrick the Store Banker, above dot x ~54.5), double-clicked
    from where we stood: his window opens at once, no talk;
  - its right half is our inventory (tabs Equip, Use, Set-up, Etc.; no Cash or Deco), a tab's items drawn in their
    slots' order with no gaps (the owner double-clicked the first cell 22 times: slots 1, 2, 3, 4, 5, 6, 8, 9, ... 29
    went in, in that order); one double-clicked: a stack asks "How many will you store?" (all of it filled in: Enter),
    then "It costs 100 mesos to store the item(s). Are you sure ...?" (Enter);
  - its left half is what's stored ("All"): Equip's first, then Use's, Set-up's and Etc's, each tab's in the order
    they went in (21:03, 21:06); one double-clicked: a stack asks how many, then "Are you sure you want to recover the
    item(s) from storage?" (Enter); free. 5 x 6 cells in view, the wheel moves the list a row a notch (21:06, 31
    stored: 50 slots on Counterfeits); his window opens at the top;
  - an item that can't be stored (an untradeable chair: The Green Relaxer) says "You cannot store this item." (OK);
  - EXIT (top of the left half) closes it.

Packets first (owner, 2026-12-10: "use packet data whenever possible. only fall back on ocr if there is no packet
data"): the game server's own messages (packet_shop.parse_storage: his window opened with every tab's list, and each
item put in or taken out answered with that tab's new list) say what's stored and how many slots there are, that the
window opened, and that each step went through; ours to him (parse_storage_request) that it closed. They come from
MapleMarket's recording once its proxy has the 2026-12-09 numbers, else from client-server's full recording of the
display (packet_shop.display_feed). Our inventory: the game server's too (packet_shop's feed). The screen is read only
where the game sends nothing: Scrooge's name tag (where to double-click), the boxes after a double-click (the client's
own), and, with no packet data, whether the window is open and each cell's tooltip name before a double-click.

What's stored is kept in logs/storage.json (the last the game server said, or the steps since when it said nothing);
every step goes to logs/storage.jsonl and the server (POST /api/storage: the Buyers tab).

    MM_DISPLAY=:8 linux/own_display.sh .venv/bin/python tests/storage_live.py show | put <id> | take <id> | policy
"""
import collections
import contextlib
import difflib
import functools
import json
import os
import re
import threading
import time
from datetime import datetime

import room_mover as rm
import shop_reader as sr

FEE = 100                       # mesos for each item stored (taking out is free)
KEEPER_TAG = "storagekeeper"    # his name tag's second line ("Scrooge" over "Storage Keeper")
TAG_BOX = (0, 0, 1366, 420)     # where his tag is looked for: the top of the screen (the ledge)
ABOVE_TAG = 45                  # his body this far above the tag's middle (the owner's double-click: y 103, tag at 147)
KEEPER_DOT = 54.5               # the minimap x under him (Counterfeits stood there, his tag straight above, 20:40)
SETTLE_S = 1.0                  # under him: the camera's catch-up before his tag is read
KEEPER_FLOOR = 1                # (room_mover.FLOORS index) ... on floor 1: his ledge is above it (the owner's trip, 20:31,
#                                 and ours: all on floor 1). From the ground his tag isn't in view: the runner's first
#                                 trip, 21:36, walked the ground to 54.5 (beside the exit) and gave up
WINDOW_BOX = (560, 205, 900, 275)   # EXIT, TAKE OUT, ORGANIZE ITEM (left), STORE (right): his window is open
EXIT = (641, 222)
TABS = {"equip": (711, 310), "use": (756, 309), "setup": (799, 310), "etc": (844, 310)}   # our inventory's tabs
STORED_CELL0 = (498, 346)       # what's stored ("All"): the first cell's middle
HELD_CELL0 = (706, 346)         # our inventory's open tab: the first cell's middle
PITCH = (36, 34)
COLS, ROWS = 5, 6               # cells in view (our tabs hold 30: never scrolled; what's stored is, a row a notch)
BOX = (560, 330, 830, 445)      # the boxes after a double-click ("How many ...", the fee's, "recover ...")
TIP = (6, -6, 360, 26)          # a tooltip's first line (the item's name), from the cursor: x0, y0, x1, y1
MATCH = 0.8                     # a tooltip's name this alike (difflib, letters only) is the item
OPEN_S, BOX_S, SERVER_S = 4.0, 3.0, 4.0
TAKE_BOX_S = 5.0   # (a take's first box: Brahma's Wooden Top 2026-12-09 23:35 came after the 3 s, right after a put)
LEDGER = os.path.join(sr.ROOT, "logs", "storage.json")
STEPS_LOG = os.path.join(sr.ROOT, "logs", "storage.jsonl")
REFUSED = os.path.join(sr.ROOT, "logs", "storage_refused.json")   # items the game won't store: {item_id: when}


class Failed(Exception):
    pass


_TAB = [None]       # our inventory's tab open in his window (None: not known, or the window closed)
_SCROLL = [None]    # rows the stored list is scrolled down; None: not known (his window just opened, or a step since:
#                     _show_row goes to the top first). Counterfeits, 2026-12-10 09:2x and 10:05: with 43-49 stored (more
#                     rows than fit in view) every take after a put was the wrong cell, scrolls taken out in a row for
#                     the Dark Shadow Pants asked for (22 in two trips); with 30 or fewer stored (no scrolling) none was
HOME_NOTCHES = 12   # wheel notches up that reach the stored list's top from anywhere (50 slots: 10 rows)
_SESSION = {"feed": None}   # the packet feed that told us his window opened (its storage lists are current)
_EVENTS = []        # steps not sent to the server yet (report)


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
    """Units of item_id in our inventory's tab (inv: packet_shop's; None counts 0)."""
    return sum(v[1] for v in ((inv or {}).get(tab) or {}).values() if v[0] == item_id)


def all_index(tabs, tab, i):
    """The place in his "All" list of the i-th stored stack of tab: Equip's first, then Use's, Set-up's, Etc's."""
    return sum(len(tabs.get(t) or []) for t in TABS if list(TABS).index(t) < list(TABS).index(tab)) + i


def scroll_for(row, off):
    """The stored list's scroll (rows down) that shows row, from off: unchanged when it's in view."""
    return row if row < off else row - ROWS + 1 if row >= off + ROWS else off


def box_kind(text):
    """Which box the words are: "count" (how many), "fee" (store, 100 mesos), "recover" (take out), "refused" (the
    game won't: "You cannot store this item."), or None."""
    t = _letters(text)
    if "cannot" in t or "isfull" in t or "notenough" in t:
        return "refused"
    if "howmany" in t or re.search(r"many(willyou|doyou)", t) or "totakeout" in t:   # (the OCR dropped "How": Brahma,
        return "count"                                                                  #  2026-12-11 22:23-23:27, 0 out)
    if "costs" in t or "storetheitem" in t:
        return "fee"
    if "recover" in t or "fromstorage" in t or re.search(r"re[a-z]{1,2}over", t):   # (the OCR's "resover", "reaover",
        return "recover"                                                            #  "rRcover": 4 trips missed, 12-10)
    return None


def same_name(read, want):
    return difflib.SequenceMatcher(None, _letters(read), _letters(want)).ratio() >= MATCH


def _name(item_id):
    import packet_shop
    try:
        return packet_shop.item_name(item_id) or str(item_id)
    except Exception:   # noqa: BLE001
        return str(item_id)


# --- the game server's messages

def _feeds():
    """The packet feeds to read, polled: MapleMarket's recording, and client-server's full one of this display."""
    import packet_shop
    out = []
    if packet_shop.FEED is None:
        packet_shop.start(lambda *_: None)
    for f in (packet_shop.FEED, packet_shop.display_feed()):
        if f is None or f in out:
            continue
        try:
            if f.fresh():
                f.poll()
                out.append(f)
        except OSError:
            continue
    return out


def _message_since(t0, modes, feeds=None):
    """(feed, time_ns, message) of the first storage message of one of modes after t0 in the feeds, else None."""
    for f in feeds if feeds is not None else _feeds():
        for t, m in f.storage_msgs:
            if t > t0 and m["mode"] in modes:
                return f, t, m
    return None


def _request_since(t0, mode, feeds):
    for f in feeds:
        for t, r in f.storage_requests:
            if t > t0 and r.get("mode") == mode:
                return f, t, r
    return None


def _packets_open():
    """True / False: his window open or not by the packets (the last opening, against our last close and the last map
    load); None: they don't say (no opening recorded)."""
    for f in _feeds():
        opens = [t for t, m in f.storage_msgs if m["mode"] == "open"]
        if not opens:
            continue
        closes = [t for t, r in f.storage_requests if r.get("mode") == "close"]
        if (f.room_at or 0) > opens[-1] or (closes and closes[-1] > opens[-1]):
            return False
        if f.client_seen:
            _SESSION["feed"] = f
            return True
    return None


def _inventory():
    """Our inventory by the game server (packet_shop's feed: the character's data and every change since), or None."""
    import packet_shop
    inv = packet_shop.inventory_now()
    if inv is None and packet_shop.FEED is not None and packet_shop.FEED.fresh():
        inv = packet_shop.FEED.inventory   # (current while the proxy records: its changes come as they happen)
    return inv


def _mesos():
    import packet_shop
    m = packet_shop.mesos_now()
    return m[1] if m else None


# --- what's stored

def _stack(it):
    """One stored stack as kept: id, units, name (and an equipment copy's record, for its fair)."""
    out = {"item_id": it["item_id"], "units": it.get("qty") or 1, "name": _name(it["item_id"])}
    if it.get("kind") == 1:
        out["record"] = {k: v for k, v in it.items() if k not in ("bundles", "per", "price")}
    return out


def _ledger():
    try:
        d = json.load(open(LEDGER, encoding="utf-8"))
    except (OSError, ValueError):
        return {"tabs": {}, "slots": None, "from": None, "at": None}
    if "tabs" not in d:   # (the first ledger's form: one list in the order put in; each tab's own order kept)
        tabs = {}
        for it in d.get("items") or []:
            tabs.setdefault(it.get("tab") or "use", []).append(
                {k: it[k] for k in ("item_id", "units", "name") if k in it})
        d = {"tabs": tabs, "slots": None, "from": "steps", "at": d.get("at")}
    return d


def _save(d):
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    tmp = LEDGER + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, LEDGER)


def _remember(storage):
    """What the game server said is stored (a feed's storage), into the ledger."""
    d = {"tabs": {t: [_stack(it) for it in storage["tabs"].get(t) or []] for t in TABS}, "slots": storage["slots"],
         "from": "packets", "at": datetime.now().isoformat(timespec="seconds")}
    _save(d)
    return d


def contents():
    """{"tabs": {tab: [{"item_id", "units", "name"(, "record")}] in his window's order}, "slots": the storage's size (None:
    not told), "from": "packets" (as the game server last said) | "steps" (by our own steps since), "at"}: his feed's
    while his window is open with one (_live), else the ledger."""
    f = _SESSION.get("feed")
    if f is not None and f.storage is not None:
        return _remember(f.storage)
    d = _ledger()
    d["from"] = d.get("from") or "steps"
    return d


def _live():
    """What's stored is the game server's word now (his window opened with a packet feed following it)."""
    f = _SESSION.get("feed")
    return f is not None and f.storage is not None


def stored():
    """Every stored stack, in his "All" list's order: [{"item_id", "units", "name", "tab"}]."""
    tabs = contents()["tabs"]
    return [dict(it, tab=t) for t in TABS for it in tabs.get(t) or []]


def used(d=None):
    d = d or contents()
    return sum(len(d["tabs"].get(t) or []) for t in TABS)


def refused():
    try:
        return {int(k) for k in json.load(open(REFUSED, encoding="utf-8"))}
    except (OSError, ValueError):
        return set()


def _refuse(item_id):
    try:
        d = json.load(open(REFUSED, encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d[str(item_id)] = datetime.now().isoformat(timespec="seconds")
    with open(REFUSED, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)


def _step(kind, **kw):
    rec = {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "step": kind, **kw}
    os.makedirs(os.path.dirname(STEPS_LOG), exist_ok=True)
    with open(STEPS_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    if kind in ("put", "take"):
        _EVENTS.append(rec)


def record_items():
    """What's stored, as a stock record's items (store.record_inventory): "where": "storage"."""
    import trade_items   # (a star or bullet set: one item, whatever its charge; the stock record's own rule)
    rows = stored()
    out = [{"where": "storage", "tab": it["tab"], "name": it.get("name"), "item_id": it["item_id"],
            "units": 1 if it["item_id"] // 10000 in trade_items.RECHARGE else it.get("units") or 1,
            **({"serial": it["record"]["serial"]} if (it.get("record") or {}).get("serial") else {})} for it in rows]
    try:   # (the hold list's, with their fair: the Buyers tab counts and values them apart; owner, 2026-12-17)
        import storage_policy
        import store
        fair = None
        for row, it in zip(out, rows):
            if store.hold_list(it["item_id"], it.get("record")):   # (not what waits for an OK: the server's Others)
                fair = fair or storage_policy.fair_of()
                row.update(held=True, fair=fair(it["item_id"], it.get("record")))
    except Exception:   # noqa: BLE001  (unmarked: the server still knows the held items by id)
        pass
    return out


def report(log=print):
    """What's stored and the steps since the last report, to the server (POST /api/storage: the Buyers tab), in the
    background. Never raises."""
    try:
        import sync_client
        import traders
        cfg = sync_client.load_config()
        d = contents()
        events, _EVENTS[:] = list(_EVENTS), []
        body = {"account": traders.account() or cfg.get("machine"), "machine": cfg.get("machine"),
                "at": datetime.now().astimezone().isoformat(timespec="seconds"), "slots": d.get("slots"),
                "from": d.get("from"), "items": record_items(), "events": events}

        def send():
            try:
                sync_client.post(cfg, "/api/storage", body, timeout=30)
            except Exception as e:   # noqa: BLE001  (an older server: logs/storage.jsonl has them)
                log(f"  (storage not sent to the server: {type(e).__name__}: {e})")
        threading.Thread(target=send, daemon=True).start()
    except Exception as e:   # noqa: BLE001
        log(f"  (storage not reported: {type(e).__name__}: {e})")


# --- the screen (only where the game sends nothing)

def _words(hwnd, box):
    x0, y0, x1, y1 = box
    res, _ = sr.ocr(sr.grab(hwnd)[max(y0, 0):y1, max(x0, 0):x1])
    return [(t.strip(), max(x0, 0) + int((b[0][0] + b[2][0]) / 2), max(y0, 0) + int((b[0][1] + b[2][1]) / 2))
            for b, t, _ in res or []]


def is_open(hwnd):
    """His window open, by the screen (EXIT / TAKE OUT / ORGANIZE ITEM)."""
    t = _letters(" ".join(w for w, _, _ in _words(hwnd, WINDOW_BOX)))
    return "takeout" in t or "organize" in t


def window_open(hwnd):
    """His window open: by the packets, else the screen."""
    p = _packets_open()
    return is_open(hwnd) if p is None else p


def _keeper(hwnd):
    """(x, y) of his name tag's "Storage Keeper" line, or None: not in view."""
    return next(((x, y) for w, x, y in _words(hwnd, TAG_BOX) if KEEPER_TAG in _letters(w)), None)


def _steady_keeper(hwnd, timeout=8.0):
    """His tag where it stays: two reads 0.3 s apart within a few pixels (the camera settles after a walk, a drop or the
    floor's portal; owner, 2026-12-10: "go to first floor portal up and wait you will always see him"), or None: not in
    view by the end. (3 s wasn't enough: 21:41 both came up the portal under him and gave up; an OCR read is ~0.8 s.)"""
    time.sleep(SETTLE_S)
    end, last = time.time() + timeout, None
    while True:
        tag = _keeper(hwnd)
        if tag is not None and last is not None and abs(tag[0] - last[0]) <= 6 and abs(tag[1] - last[1]) <= 6:
            return tag
        if time.time() >= end:
            return None
        last = tag
        time.sleep(0.3)


def _box(hwnd, timeout=BOX_S):
    """The box up now ("count", "fee", "recover", "refused"), waited for up to timeout; None: none came."""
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


def _show_row(hwnd, row):
    """The stored list scrolled (the wheel, a row a notch, the cursor over the list) so its row is in view; the row's
    place in view. Its place not known (_SCROLL None: the window just opened, or a step since): to the top first."""
    want = scroll_for(row, _SCROLL[0] or 0)
    if _SCROLL[0] is None or want != _SCROLL[0]:
        left, top, _, _ = sr.client_rect(hwnd)
        sr.move_mouse(left + STORED_CELL0[0] + 2 * PITCH[0] + 6, top + STORED_CELL0[1] + 2 * PITCH[1] + 12)
        time.sleep(0.12)
        sr.require_game_in_front()
        if _SCROLL[0] is None:   # (past the top does nothing: the top from anywhere)
            sr.gio.wheel_up(HOME_NOTCHES)
            _SCROLL[0] = 0
            time.sleep(0.3)
        if want != _SCROLL[0]:
            (sr.gio.wheel_down if want > _SCROLL[0] else sr.gio.wheel_up)(abs(want - _SCROLL[0]))
            _SCROLL[0] = want
            time.sleep(0.3)
    return row - _SCROLL[0]


@_paced
def open_window(hwnd, log=print, stop=None):
    """His window open, from anywhere in the Free Market (out to the Entrance first, up or down to floor 1, along it
    under him; our own store must be closed before). stop(): a buy order waits: the walk given up at once. Raises
    Failed."""
    import packet_shop
    if window_open(hwnd):
        return
    if packet_shop.map_now() != packet_shop.FM_MAP and not rm.to_entrance(hwnd, log):
        raise Failed("not in the Free Market Entrance")
    old = rm.WALK_INTERRUPT
    rm.WALK_INTERRUPT = stop or old
    try:   # (always under him first: a tag read from elsewhere, the camera still moving after a drop, was clicked
        #     beside him at 21:38, "his window didn't open")
        pos = rm.find_dot(hwnd)
        if pos is not None and pos[1] != rm.FLOORS[KEEPER_FLOOR]:
            log(f"  the Storage Keeper is above floor {KEEPER_FLOOR}: there first")
            if not rm.change_floor(hwnd, rm.FLOORS[KEEPER_FLOOR], log):
                raise Failed(f"didn't get to floor {KEEPER_FLOOR}")
            pos = rm.find_dot(hwnd)
        if pos is None or abs(pos[0] - KEEPER_DOT) > 1.0:
            log("  to the Storage Keeper: walking under him")
            if not rm.walk_to_dot(hwnd, KEEPER_DOT, log):
                raise Failed("the walk under him failed")
    except rm.WalkInterrupted:
        raise Failed("a buy order came: the walk to him given up") from None
    finally:
        rm.WALK_INTERRUPT = old
    tag = _steady_keeper(hwnd)
    if tag is None:
        raise Failed("no Storage Keeper in view")
    feeds = _feeds()
    t0 = time.time_ns()
    _TAB[0], _SCROLL[0], _SESSION["feed"] = None, None, None
    sr.click(hwnd, tag[0], tag[1] - ABOVE_TAG, double=True, jitter_x=3, jitter_y=3)
    end, looked = time.time() + OPEN_S, time.time() + (1.5 if feeds else 0.0)
    while True:
        hit = _message_since(t0, ("open",), _feeds())
        if hit:
            _SESSION["feed"] = hit[0]
            d = _remember(hit[0].storage)
            log(f"  storage open ({(time.time_ns() - t0) / 1e9:.1f}s): {used(d)} of {d['slots']} slots stored "
                f"(the game's message)")
            return
        if time.time() >= looked and is_open(hwnd):   # (no message: the screen; what's stored from the ledger)
            log(f"  storage open ({(time.time_ns() - t0) / 1e9:.1f}s; no storage message recorded: the ledger's "
                f"{used()} stored)")
            return
        if time.time() >= end:
            raise Failed("his window didn't open")
        time.sleep(0.15)


@_paced
def close_window(hwnd, log=print):
    _TAB[0] = None
    p = _packets_open()
    if p is False or (p is None and not is_open(hwnd)):
        return True
    feeds = _feeds()
    # (every box closed first: EXIT does nothing under one; owner, 2026-12-09 23:39: "it needed to close storage asap.
    #  but you need to close all popups before you can click close storage")
    for _ in range(3):
        if not _box(hwnd, 0):
            break
        log("  storage: a box is up: Esc first")
        sr.press_key("esc")
        time.sleep(0.3)
    for k in range(3):
        if k:   # (a box over the window: EXIT does nothing under it; Esc cancels it, then EXIT again)
            log("  storage: EXIT didn't close it: Esc (a box over it?), then EXIT again")
            sr.press_key("esc")
            time.sleep(0.4)
        t0 = time.time_ns()
        sr.click(hwnd, *EXIT, jitter_x=3, jitter_y=2)
        end = time.time() + 2.5
        while time.time() < end:
            time.sleep(0.2)
            if _request_since(t0, "close", _feeds()) or (not feeds or time.time() > end - 1.5) and not is_open(hwnd):
                log("  storage closed")
                _SESSION["feed"] = None
                return True
            if _packets_open() is False:   # (the Esc closed it)
                log("  storage closed")
                _SESSION["feed"] = None
                return True
    log("  storage: EXIT didn't close it")
    return False


def _through_boxes(hwnd, last, what, first_s=BOX_S):
    """Enter on each box of a double-click until `last` ("fee" or "recover"): a stack's count box first (all of it).
    "refused" (the game won't store it): its OK pressed, "refused" returned. None known in time: Esc (a box that came
    late, or one not known, cancelled: EXIT does nothing under it; Brahma 2026-12-09 23:35, Wooden Top: "it tried to
    close storage but it didn't close the popup first"), and what the box's place read is said."""
    for k in range(3):
        kind = _box(hwnd, first_s if k == 0 else BOX_S)
        if kind is None:
            words = " ".join(w for w, _, _ in _words(hwnd, BOX))
            try:   # (the screen as it was, for what the box was: logs/, never pushed)
                sr.grab(hwnd).save(os.path.join(sr.ROOT, "logs", f"storage_nobox_{time.strftime('%Y%m%d_%H%M%S')}.png"))
            except Exception:   # noqa: BLE001
                pass
            sr.press_key("esc")
            time.sleep(0.3)
            raise Failed(f"no box known after double-clicking {what} (its place read {words!r}; Esc pressed)")
        sr.react()   # (the box seen before its Enter: the owner's came ~0.2 s after it showed)
        sr.press_key("enter")
        if kind in (last, "refused"):
            return kind
        time.sleep(0.3)
    raise Failed(f"the boxes for {what} didn't end")


@_paced
def put_slot(hwnd, tab, pos, log=print):
    """Our inventory's stack at tab's slot pos into storage (his window open): the tab (clicked only to switch), its
    cell, double-click, the boxes; done when the game server answers with the tab's new list (else: empties the slot
    and takes FEE mesos). Returns the units stored, 0 when the game won't store it (remembered: REFUSED). Raises
    Failed."""
    inv = _inventory()
    if inv is None:
        raise Failed("our inventory isn't known (no fresh packet recording)")
    v = (inv.get(tab) or {}).get(pos)
    if v is None:
        raise Failed(f"nothing in our {tab} tab's slot {pos}")
    item_id, units = v[0], v[1]
    name = _name(item_id)
    at = cell(HELD_CELL0, held_index(inv[tab], pos))
    if at is None:
        raise Failed(f"{name} is past the {COLS * ROWS} cells of the {tab} tab (slot {pos})")
    if switch_tab(tab):
        sr.click(hwnd, *TABS[tab], jitter_x=3, jitter_y=1)
        time.sleep(0.3)
    before, feeds, d0 = _mesos(), _feeds(), contents()
    packets = bool(feeds) and _SESSION["feed"] is not None
    t0 = time.time_ns()
    sr.click(hwnd, *at, double=True, jitter_x=3, jitter_y=3)
    if _through_boxes(hwnd, "fee", name) == "refused":
        _refuse(item_id)
        _step("refused", item_id=item_id, name=name, tab=tab, slot=pos)
        log(f"  {name}: the game won't store it (\"You cannot store this item.\"): not tried again")
        return 0
    end = time.time() + SERVER_S
    while time.time() < end:
        hit = _message_since(t0, ("put",), _feeds()) if feeds else None
        if hit:   # (the game's answer: that tab's list as it stands now)
            ok = _check(d0, hit, tab, item_id, True, log)
            d, how = _answered(d0, hit), "the game's answer" if ok else "the game's answer: ANOTHER ITEM"
        else:
            inv2, now = _inventory() or {}, _mesos()
            gone = (inv2.get(tab) or {}).get(pos, [None])[0] != item_id
            # (our inventory's message comes ~0.1 s before his answer: with packets, his answer waited for)
            if not (gone and now is not None and before is not None and now == before - FEE
                    and (not packets or time.time() >= end - 1.0)):
                time.sleep(0.1)
                continue
            d0["tabs"].setdefault(tab, []).append({"item_id": item_id, "units": units, "name": name})
            d, how = _by_steps(d0, log if packets else None), "our slot emptied, 100 mesos less"
        _step("put", item_id=item_id, name=name, units=units, tab=tab, slot=pos, fee=FEE, mesos=_mesos())
        log(f"  stored {units} x {name} ({tab} slot {pos}; {how}): {used(d)} of {d.get('slots') or '?'} slots used")
        _SCROLL[0] = None   # (the stored list may have moved to show what came in)
        return units
    raise Failed(f"the game server didn't confirm {name} stored")


def moved(before, after):
    """The item ids one list gained or lost units of (before, after: a tab's stored stacks, "units" or the packet's "qty"):
    (gained, lost) as sorted lists, each id once. By units, not stacks: a scroll put onto a stack of its own kind already
    stored is no new stack (2026-12-10, Counterfeits: two such puts were logged as "ANOTHER ITEM")."""
    def units(rows):
        c = collections.Counter()
        for it in rows:
            c[it["item_id"]] += it.get("units") or it.get("qty") or 1
        return c
    a, b = units(before), units(after)
    return sorted(b - a), sorted(a - b)


def _check(d0, hit, tab, item_id, gained, log):
    """Log it when his answer moved another item than ours (a cell off: the next steps go by his lists anyway)."""
    after = [{"item_id": it["item_id"], "units": it.get("qty") or 1} for it in hit[2]["tabs"].get(tab) or []]
    g, lost = moved(d0["tabs"].get(tab) or [], after)
    got = g if gained else lost
    if got != [item_id]:
        log(f"  (the game's answer moved {[_name(i) for i in got]}, not {_name(item_id)})")
        return False
    return True


def _answered(d0, hit):
    """What's stored after his answer: d0 (before the step) with the answer's tab lists; his feed followed from now."""
    f, _, m = hit
    _SESSION["feed"] = f
    d = {"tabs": dict(d0["tabs"]), "slots": m.get("slots") or d0.get("slots"),
         "from": "packets" if f.storage is not None else d0.get("from"), "at": datetime.now().isoformat(timespec="seconds")}
    d["tabs"].update({t: [_stack(it) for it in v] for t, v in m["tabs"].items()})
    _save(d)
    return d


def _by_steps(d, log=None):
    """What's stored by our own step (no answer from the game): the ledger from now on, not a feed."""
    if log:
        log("  (no answer from the game for that step: what's stored is kept by our steps from here)")
    _SESSION["feed"] = None
    d.update(**{"from": "steps", "at": datetime.now().isoformat(timespec="seconds")})
    _save(d)
    return d


def put(hwnd, item_id, log=print):
    """The first stack of item_id in our tabs into storage (put_slot)."""
    inv = _inventory()
    if inv is None:
        raise Failed("our inventory isn't known (no fresh packet recording)")
    found = [(tab, pos) for tab in TABS for pos, v in sorted((inv.get(tab) or {}).items()) if v[0] == item_id]
    if not found:
        raise Failed(f"item {item_id} isn't in our inventory's {', '.join(TABS)} tabs")
    return put_slot(hwnd, *found[0], log=log)


@_paced
def take_at(hwnd, tab, i, log=print):
    """The i-th stored stack of tab (his window's order) back into our inventory (his window open): scrolled to, its
    cell (its name checked on the tooltip only when what's stored isn't the game server's word), double-click, the
    boxes; done when the game server answers with the tab's new list (else: the units come into our inventory).
    Returns the units. Raises Failed."""
    d = contents()
    items = d["tabs"].get(tab) or []
    if not 0 <= i < len(items):
        raise Failed(f"no stored {tab} stack {i} ({len(items)} stored)")
    it = items[i]
    k = all_index(d["tabs"], tab, i)
    row = _show_row(hwnd, k // COLS)
    at = cell(STORED_CELL0, row * COLS + k % COLS)
    if not _live():   # (no packets now: the ledger could be out of step, the tooltip says)
        read = _tooltip(hwnd, *at)
        if not same_name(read, it["name"]):
            raise Failed(f"stored cell {k} shows {read!r}, not {it['name']} (logs/storage.json out of step?)")
    had, feeds = held_units(_inventory(), tab, it["item_id"]), _feeds()
    packets = bool(feeds) and _SESSION["feed"] is not None
    t0 = time.time_ns()
    sr.click(hwnd, *at, double=True, jitter_x=3, jitter_y=3)
    _through_boxes(hwnd, "recover", it["name"], first_s=TAKE_BOX_S)
    end = time.time() + SERVER_S
    while time.time() < end:
        hit = _message_since(t0, ("take",), _feeds()) if feeds else None
        now = held_units(_inventory(), tab, it["item_id"])
        if hit:
            ok = _check(d, hit, tab, it["item_id"], False, log)
            d2, how = _answered(d, hit), "the game's answer" if ok else "the game's answer: ANOTHER ITEM"
        elif now > had and (not packets or time.time() >= end - 1.0):
            del d["tabs"][tab][i]
            d2, how = _by_steps(d, log if packets else None), "into our inventory"
        else:
            time.sleep(0.1)
            continue
        units = it["units"] if now <= had else now - had
        _step("take", item_id=it["item_id"], name=it["name"], units=units, tab=tab, index=i)
        log(f"  took out {units} x {it['name']} ({how}): {used(d2)} of {d2.get('slots') or '?'} slots used")
        _SCROLL[0] = None   # (the stored list one stack shorter: its place in view may have moved)
        if hit and not ok:   # (a cell off: no more taken out this trip, so one miss can't empty a tab of ours)
            raise Failed(f"another item than {it['name']} came out (the stored list's cell was off): none more taken out")
        return units
    raise Failed(f"the game server didn't put {it['name']} back in our inventory")


def take(hwnd, item_id, log=print):
    """The first stored stack of item_id back out (take_at)."""
    d = contents()
    for tab in TABS:
        for i, it in enumerate(d["tabs"].get(tab) or []):
            if it["item_id"] == item_id:
                return take_at(hwnd, tab, i, log=log)
    raise Failed(f"item {item_id} isn't stored (logs/storage.json)")
