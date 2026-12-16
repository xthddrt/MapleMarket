"""Selling to an NPC (owner, 2026-11-25: "we can sell alot of things per trip"): from the Free Market Entrance out to
Henesys, into its Weapon Store, the shopkeeper's shop, each item sold by its name on the list, and back into the Entrance.

The route is the owner's own trip on :6 (2026-11-25 14:11:59-14:12:41, 42 s; client-server recording
sandbox-6-20261125-115420): the Entrance's exit (room_mover.EXIT_PORTAL_X) leads to Henesys (map 10001040) at x ~727;
right to the Weapon Store's door 'in00' at x 1884 (Up only there: a ladder at ~1770); the store (10001041) leaves us on
its door 'out00' at x 244 with the shopkeeper (NPC 541) to the left; Esc closes his shop; Up on the door back to
Henesys at 1889; left, up the step at ~1221, to the market portal 'market00' at 838 (room_mover.back_into_market).
Outside the Free Market the walking is by our own position (room_mover.walk_to_map_x: our client's move messages,
off a ladder first), each map change checked on the game server's own map messages. The shop's
places are the owner's clicks, in the game window (its client area at (4, 30) on :6): it doesn't scroll (760 px wide).

    python tests/npc_trip_live.py [item_id ...]    the trip on this display, selling those items (all their units)
"""
import contextlib
import difflib
import json
import os
import re
import time
from datetime import datetime

import room_mover as rm
import shop_reader as sr

HENESYS, WEAPON_STORE = 10001040, 10001041
EXIT_X_TOL = 8              # the Entrance's exit (room_mover.EXIT_PORTAL_X) by our own x: this close (its zone is ~1-2
                            # minimap px; Brahma's dot walk stopped at x 177, back from a trip, and Up there did nothing
                            # three times, 2026-12-10 19:55; the owner: "you just werent at portal location")
DOOR_X = 1884               # Henesys: the Weapon Store's door ('in00'); a ladder stands at ~1770, so Up only here
SHOPKEEPER = (402, 537)     # the Weapon Store's shopkeeper, double-clicked (window coordinates)
TABS = {"equip": (709, 302), "use": (754, 302), "setup": (798, 302), "etc": (844, 302)}   # our items' tabs
LIST = (686, 318, 886, 558)     # our items' list: x0, y0, x1, y1 (6 rows of 40 px: a name over its price; below it
                                # a player's name tag was read as an item, 2026-11-25 14:49)
SHOP_TOP = (556, 215, 1036, 300)   # the shop's top: "BUY ITEM" and "SELL ITEM"
BOX = (556, 330, 860, 470)      # the box after a double-click: "How many are you willing to sell?" (or a yes/no)
# The list shows 6 of a tab's items; one further down is reached with the mouse wheel over the list (owner, 2026-12-04:
# "counterfeits constantly go to npc but not sell anything ... either it doesn't know how to scroll down items to find
# what to sell or something else": Power Elixir sat below 6 scrolls on the use tab, every trip stopped on it, the Silver
# Ingots unsold too, and the next store tried again ~10 min later). The cursor rests in the list's lower right corner
# (the game's hand is drawn down-right of its point, so it covers no item's name); one notch at a time, read again,
# until the name shows or the list stops moving (its end).
WHEEL_AT = (LIST[2] - 8, LIST[3] - 8)
WHEEL_MAX = 30                  # notches down at most (a full tab is 96 items)
WHEEL_SETTLE_S = 0.3            # the list redrawn after a notch
MATCH = 0.8                     # a row's name this alike (difflib) is the item
MISSING_S = 6 * 3600            # an item the list didn't show even scrolled: no trip for it for this long (it stays
                                # held; a runner restart tries it again)
# The shop's Buy Back tab (owner, 2026-12-10: "go back to the npc and buy it back ... double click to get it back"): what
# we sold this NPC, top to bottom as the game server lists it (packet_shop.parse_npc_shop: each copy's own record), on the
# NPC's side of the shop. Illusionists' clicks there, 2026-12-10 19:33-19:36: 4 Blue Sauna Robes and a
# Black Napoleon bought back, each a double-click on its row and Enter on "Are you sure you want to buy it?".
BUY_BACK_TAB = (543, 302)       # beside "All", over the NPC's own list
BB_LIST = (456, 318, 656, 558)  # Buy Back's list: LIST's twin on the NPC's side, 6 rows of 40 px
BB_WHEEL_AT = (BB_LIST[2] - 8, BB_LIST[3] - 8)
ROWS, ROW_H = 6, 40             # a shop list's rows in view, and their pitch (a name over its price)
NAME_DY, NAME_DX = 14, 93       # a row's name line from the row's top, and the click's x from the list's left (the rows'
                                # names at 332, 372, ... on Illusionists' screen; x 549 on Buy Back's)
NOTCH_ROWS = 1                  # rows one wheel notch moves a shop's list
ROW_NAME_MIN = 0.6              # a row's name as read, this alike the game server's name for it (or 4 letters of it and
                                # more, inside it: a highlighted row read "Robe" for Blue Sauna Robe)
BUYBACK_LOG = os.path.join(sr.ROOT, "logs", "npc_buybacks.jsonl")
NPC_PACE = 1.2                  # a trip's looks, glides and keys: a person's (shop_reader.HUMAN) times this, whoever starts it
#                                 (owner, 2026-12-15: "the npc mouse movements were slightly inhumanely fast, slow it down":
#                                 a script by hand had left HUMAN off, so 300 px took the scraper's 0.15 s; now ~0.4 s)


@contextlib.contextmanager
def pace():
    """Everything inside at a person's pace (NPC_PACE), the paces set before put back after it."""
    was = sr.HUMAN, sr.RUSH, sr.HUMAN_PACE[0]
    sr.HUMAN, sr.RUSH, sr.HUMAN_PACE[0] = True, False, NPC_PACE
    try:
        yield
    finally:
        sr.HUMAN, sr.RUSH, sr.HUMAN_PACE[0] = was


class Failed(Exception):
    pass


class NotListed(Failed):
    """The item isn't on the shop's list, scrolled to its end: the trip goes on with the other items."""


def _words(hwnd, box):
    x0, y0, x1, y1 = box
    res, _ = sr.ocr(sr.grab(hwnd)[y0:y1, x0:x1])
    return [(t.strip(), x0 + int((b[0][0] + b[2][0]) / 2), y0 + int((b[0][1] + b[2][1]) / 2)) for b, t, _ in res or []]


def _letters(s):
    return re.sub(r"[^a-z]", "", s.lower())


def _wait_text(hwnd, box, word, timeout=4.0):
    end = time.time() + timeout
    while time.time() < end:
        if any(word in _letters(w) for w, _, _ in _words(hwnd, box)):
            return True
        time.sleep(0.15)
    return False


def _map_after(t0, wait_s=rm.PORTAL_MAP_S):
    import packet_shop
    return packet_shop.map_now(since=t0, wait_s=wait_s)


def to_store(hwnd, log=print):
    """From the Free Market Entrance into the Weapon Store. Raises Failed (outside the market: back in first)."""
    rm.clear_leftovers(hwnd, log)   # (a game menu or box left up takes Up: the exit then led nowhere, 2026-11-28 04:28)
    if rm.where_am_i(hwnd, fresh=True, log=log) != "entrance" and not rm.to_entrance(hwnd, log):
        raise Failed("not in the Free Market Entrance")
    if not rm.walk_to_dot(hwnd, rm.EXIT_DOT, log):
        raise Failed("couldn't get to the Entrance's exit")
    import packet_shop
    p = packet_shop.position()   # (our own x: the minimap's dot read a pixel off once, and Up there did nothing)
    if p is not None and abs(p[0] - rm.EXIT_PORTAL_X) > EXIT_X_TOL:
        log(f"  at x {p[0]} by our own moves, not the exit's {rm.EXIT_PORTAL_X}: walked there by them")
        if not rm.walk_to_map_x(hwnd, rm.EXIT_PORTAL_X, log, tol=EXIT_X_TOL):
            raise Failed("couldn't get to the Entrance's exit")
    t0 = time.time()
    sr.press_key("up")
    m = _map_after(t0)
    if m != HENESYS:
        if m is not None:   # (the exit leads where we came from: not Henesys, so back in at once, on its market portal)
            sr.press_key("up")
            _map_after(time.time())
        raise Failed(f"the Entrance's exit led to map {m}, not Henesys")
    log(f"  Henesys ({time.time() - t0:.1f}s)")
    time.sleep(0.5)   # (its fade-in: keys before it are lost)
    t1 = time.time()
    # (by our own position, Up only at the door: by the clock, Up started early and climbed the ladder, 2026-11-25 14:37)
    if not rm.walk_to_map_x(hwnd, DOOR_X, log):
        raise Failed("couldn't walk to the Weapon Store's door")
    t2 = time.time()
    sr.press_key("up")
    m = _map_after(t2)
    if m != WEAPON_STORE:
        raise Failed(f"didn't get into the Weapon Store (map {m})")
    log(f"  the Weapon Store ({time.time() - t1:.1f}s)")
    time.sleep(0.6)


_OPENED = [0.0]   # when open_shop double-clicked the shopkeeper (epoch s): his shop's list comes after it


def open_shop(hwnd, log=print):
    t0 = _OPENED[0] = time.time()
    _TAB[0] = None
    sr.click(hwnd, *SHOPKEEPER, double=True, jitter_x=4, jitter_y=4)
    if not _wait_text(hwnd, SHOP_TOP, "sellitem"):
        raise Failed("the shopkeeper's shop didn't open")
    log(f"  shop open ({time.time() - t0:.1f}s)")


_SCROLLED = {}   # (this trip: notches each tab's list was turned down; trip() clears it)
_TAB = [None]    # our items' tab the shop shows, once an item was found on it (None: not known); open_shop and trip() clear it


def _wheel(hwnd, down, notches=1, at=WHEEL_AT):
    """The mouse wheel over a list (our items' unless at says another; the cursor moved there first)."""
    left, top, _, _ = sr.client_rect(hwnd)
    cx, cy = sr.gio.cursor_pos()
    if abs(cx - left - at[0]) > 4 or abs(cy - top - at[1]) > 4:
        sr.move_mouse(left + at[0], top + at[1])
        time.sleep(0.15)
    sr.require_game_in_front()
    (sr.gio.wheel_down if down else sr.gio.wheel_up)(notches)
    time.sleep(WHEEL_SETTLE_S)


def _find_row(hwnd, tab, name, log=print):
    """(x, y) of `name`'s row on the list, the list turned down notch by notch while it isn't in view. Raises NotListed
    (with the names read) when the list's end comes first."""
    want = _letters(name)

    def look():
        words = _words(hwnd, LIST)
        names = [w for w, _, _ in words if "meso" not in _letters(w)]
        rows = [(difflib.SequenceMatcher(None, want, _letters(w)).ratio(), x, y) for w, x, y in words
                if "meso" not in _letters(w)]
        return max(rows, default=(0, 0, 0)), names

    if _SCROLLED.get(tab):   # (turned down for an item before: back to the top, the item may sit above)
        _wheel(hwnd, False, _SCROLLED[tab] + 1)
        _SCROLLED[tab] = 0
    best, names = look()
    seen = list(names)
    known = {_letters(n) for n in names}
    notches = 0
    while best[0] < MATCH and notches < WHEEL_MAX:
        _wheel(hwnd, True)
        notches += 1
        _SCROLLED[tab] = _SCROLLED.get(tab, 0) + 1
        best, names = look()
        if best[0] >= MATCH:
            break
        new = [n for n in names if _letters(n) not in known]
        if not new:   # (no name not read before: the list didn't move, its end; spaces and case aside, as OCR reads them)
            break
        known |= {_letters(n) for n in new}
        seen += new
    if best[0] < MATCH:
        raise NotListed(f"{name} isn't on the shop's {tab} list"
                        + (f", turned down {notches} notches" if notches else "") + f" ({seen[:30]})")
    if notches:
        log(f"  {name}: {notches} notches down the {tab} list")
    return best[1], best[2]


def _rows_seen(hwnd, box):
    """{row in view: (its name's letters as read, its price as read or None)} of a shop list's rows with a word read:
    the name line's words left to right, the price the price line's first number (its "Mesos" read "0OS" and "Mes0s":
    the digits after it aren't the price's)."""
    rows = {}
    for w, x, y in sorted(_words(hwnd, box), key=lambda t: t[1]):
        r, dy = divmod(y - box[1], ROW_H)
        if not 0 <= r < ROWS:
            continue
        name, price = rows.get(r, ("", None))
        if dy < ROW_H // 2 + 3:
            name += _letters(w)
        elif price is None and re.search(r"\d", w):   # (its first number only: "12,600 Mes0s", "13.500Mes0s" on
            price = int(re.sub(r"\D", "", re.search(r"\d[\d,.]*", w).group()))   # Brahma's Buy Back, 19:57)
        rows[r] = (name, price)
    return rows


def _fits(want, seen):
    """A row read (seen: _rows_seen's) is the row wanted ((name, price)): nothing read in it says otherwise."""
    (name, price), (read, p) = want, seen
    if p is not None and price is not None and p != price:
        return False
    w = _letters(name or "")
    return not read or difflib.SequenceMatcher(None, w, read).ratio() >= ROW_NAME_MIN or (len(read) >= 4 and read in w)


def _show_row(hwnd, box, at, rows, k, log=print):
    """(x, y) to double-click row k of a shop list whose rows the game server told (rows: [(name, price)] top to bottom):
    a list longer than its ROWS wheeled to its top, then down until k is in view (NOTCH_ROWS a notch), and the rows the screen shows checked
    against the server's there: the row wanted read and fitting, none read that doesn't. By the place, not the name
    (owner, 2026-12-10: the trip sold a Black Napoleon of 270,000 for the one of 100,000 by its name: the first row
    named so). Raises Failed when the screen doesn't fit."""
    over = len(rows) - ROWS   # (the rows out of view, as far as it can be turned: no 30 notches up a list of 5)
    if over > 0:
        _wheel(hwnd, False, min(WHEEL_MAX, over // NOTCH_ROWS + 2), at=at)
    top = 0
    if k >= ROWS:
        notches = -(-(k - ROWS + 1) // NOTCH_ROWS)
        _wheel(hwnd, True, notches, at=at)
        top = min(notches * NOTCH_ROWS, max(0, len(rows) - ROWS))
    seen = _rows_seen(hwnd, box)
    bad = sorted(r for r, v in seen.items() if top + r >= len(rows) or not _fits(rows[top + r], v))
    if bad or k - top not in seen:
        raise Failed(f"the list's rows {top + 1}-{top + ROWS} don't read as the game server's ("
                     + (f"row {top + bad[0] + 1} read {seen[bad[0]]}, is {rows[top + bad[0]] if top + bad[0] < len(rows) else 'none'}"
                        if bad else f"row {k + 1} not read") + ")")
    if top:
        log(f"  {rows[k][0]}: {top} rows down the list")
    return box[0] + NAME_DX, box[1] + (k - top) * ROW_H + NAME_DY


def _equip_row(hwnd, slot, name, log=print):
    """(x, y) of the equipment copy in our inventory's place slot + 1 on the shop's Equip list (our equipment in its
    places' order: Illusionists' list 2026-12-10 19:33 was places 1, 2, 5, 6, 8, 10, ...), found by its place (_show_row).
    Raises Failed: the inventory not known, or that place not holding `name`."""
    import buyer
    import packet_shop
    inv = (packet_shop.inventory_now() or {}).get("equip")
    if not inv:
        raise Failed(f"{name}: our inventory isn't known from the game server")
    held = sorted(p for p in inv if 0 < p < 0x8000)
    if slot + 1 not in held or packet_shop.item_name(inv[slot + 1][0]) != name:
        raise Failed(f"{name}: not in inventory place {slot + 1} by the game server")
    _SCROLLED["equip"] = WHEEL_MAX - 1   # (moved here: _find_row turns it back to the top first)
    return _show_row(hwnd, LIST, WHEEL_AT, [(packet_shop.item_name(inv[p][0]) or "", buyer.npc_price(inv[p][0]))
                                            for p in held], held.index(slot + 1), log)


def _sold_place(t0_ns):
    """The inventory place our latest sale to the NPC since t0_ns was of, by our request to the shop, else None (not
    recorded: a proxy started before its number was named, and client-server not recording)."""
    got = None
    import packet_shop
    f = packet_shop.npc_shop_since(int((_OPENED[0] - 2) * 1e9))
    if f is not None:
        got = next((q.get("position") for t, q in reversed(f[0].npc_requests) if t >= t0_ns and q.get("mode") == "sell"),
                   None)
    return got


def sell(hwnd, tab, name, units, npc_price, slot=None, log=print):
    """Sell every unit of `name` from `tab`: its row found by name (the list turned down while it isn't in view:
    _find_row), an equipment copy by its place (slot: server_tab's, the inventory's place - 1; _equip_row: copies of one
    item differ), double-clicked, the box's OK (Enter); checked by our mesos on the game server's messages, and an
    equipment copy by the place our request named (another copy sold: Failed, the trip stops). Returns the mesos it
    brought."""
    import packet_shop
    if _TAB[0] != tab:   # (clicked once: the shop stays on it; owner, 2026-12-15: "i see it clicks the equip tab each
        _TAB[0] = None   #  time. it should only click it once it stays in equip tab until you move it")
        sr.click(hwnd, *TABS[tab], jitter_x=3, jitter_y=1)
        time.sleep(0.3)
    by_place = tab == "equip" and slot is not None
    x, y = _equip_row(hwnd, slot, name, log) if by_place else _find_row(hwnd, tab, name, log)
    _TAB[0] = tab
    before, t0_ns = packet_shop.mesos_now(), time.time_ns()
    sr.click(hwnd, x, y, double=True, jitter_x=3, jitter_y=2)
    if not _wait_text(hwnd, BOX, "sell", timeout=3.0):
        raise Failed(f"no box after double-clicking {name}")
    sr.press_key("enter")
    end = time.time() + 4.0
    while time.time() < end:
        now = packet_shop.mesos_now()
        if now and before and now[0] > before[0]:
            got = now[1] - before[1]
            ok = got == npc_price * units
            log(f"  sold {units} x {name}: +{got:,} mesos" + ("" if ok else f" (expected {npc_price * units:,})"))
            place = _sold_place(t0_ns) if by_place else None
            if place is not None and place != slot + 1:
                raise Failed(f"sold the copy in inventory place {place}, not {name} in place {slot + 1} (its Buy Back "
                             "row: tools/npc_buyback.py)")
            return got
        time.sleep(0.1)
    raise Failed(f"no mesos came for {name}")


def _mesos(feed, before, timeout):
    """Our mesos once the game server tells them changed since before ((time_ns, mesos)), else None."""
    end = time.time() + timeout
    while time.time() < end:
        try:
            feed.poll()
        except OSError:
            pass
        now = feed.mesos
        if now and before and now[0] > before[0]:
            return now[1]
        time.sleep(0.1)
    return None


def buy_back(hwnd, want, log=print):
    """In the NPC's shop (open_shop): each Buy Back row want(row) takes (row: packet_shop.parse_npc_shop's, "item" the
    copy we sold him, with its stats and serial) bought back: the Buy Back tab, its row found by its place in the game
    server's list (_show_row), double-clicked, the box's OK (Enter); checked by our mesos (down by its price) and our
    request (that row's index and item). Returns the rows bought. Raises Failed where it stopped (what it bought stays
    bought)."""
    import packet_shop
    got = packet_shop.npc_shop_since(int((_OPENED[0] - 2) * 1e9))
    if got is None:
        raise Failed("the shop's list isn't in the game server's messages")
    feed, _, shop = got
    own = sum(1 for e in shop if e["item"] is None)
    rows = [e for e in shop if e["item"] is not None]
    todo = [e for e in rows if want(e)]
    if not todo:
        return []
    sr.click(hwnd, *BUY_BACK_TAB, jitter_x=3, jitter_y=1)
    time.sleep(0.4)
    done = []
    for e in todo:
        k = next(i for i, r in enumerate(rows) if r is e)
        name = packet_shop.item_name(e["item_id"]) or str(e["item_id"])
        x, y = _show_row(hwnd, BB_LIST, BB_WHEEL_AT, [(packet_shop.item_name(r["item_id"]) or "", r["price"]) for r in rows],
                         k, log)
        before, t0_ns = feed.mesos, time.time_ns()
        sr.click(hwnd, x, y, double=True, jitter_x=3, jitter_y=2)
        if not _wait_text(hwnd, BOX, "buyit", timeout=3.0):
            raise Failed(f"no box after double-clicking {name} in Buy Back")
        sr.press_key("enter")
        now = _mesos(feed, before, 4.0)
        if now is None:
            raise Failed(f"no mesos went for {name}")
        req = next((q for t, q in feed.npc_requests if t >= t0_ns and q.get("mode") == "buy"), None)
        if req is not None and (req["index"] != own + k or req["item_id"] != e["item_id"]):
            raise Failed(f"bought Buy Back row {req['index'] - own + 1} (item {req['item_id']}), not row {k + 1} ({name})")
        del rows[k]
        done.append(e)
        paid = before[1] - now
        log(f"  bought back {name} {_copy_text(e['item'])}: -{paid:,} mesos"
            + ("" if paid == e["price"] else f" (its price {e['price']:,})"))
    return done


def _copy_text(item):
    """A copy's stats and slots, short: "LUK 3, Weapon Def. 23, Accuracy 4, 5 slots"."""
    return ", ".join(f"{k} {v}" for k, v in (item.get("stats") or {}).items()) + f", {item.get('slots_left', 0)} slots"


BUYBACK_MIN = 60_000   # only a copy whose formula fair is this or more is bought back (owner, 2026-12-10: "only buy
                       # back whats 60k or more. fair without credible lows")


def sold_by_mistake(row):
    """True for a Buy Back row (parse_npc_shop's) that is an equipment copy not bought to sell to an NPC (store.npc_sell:
    the only things that go there, decision 177) whose fair by the formula, by its own stats (store._equip_price's
    "fair_formula", never the credible low), is BUYBACK_MIN or more and over what it costs back. (Owner, 2026-12-10: Blue Sauna Robes of 115,000 went to the NPC at
    5,400 on a credible low of 49,999, decision 173; a Black Napoleon of 270,000 went for the one of 100,000 meant.)"""
    import store
    it = row.get("item") or {}
    if it.get("kind") != 1:
        return False
    try:
        if store.npc_sell("equip", row["item_id"], it):
            return False
        p = store._equip_price(row["item_id"], it)
    except Exception:   # noqa: BLE001  (no table: not known)
        return False
    f = None if p is None else p.get("fair_formula", p.get("fair"))
    return f is not None and f >= BUYBACK_MIN and f > row["price"]


def log_buybacks(rows, paid):
    """One line in BUYBACK_LOG (logs/npc_buybacks.jsonl, kept here: not in git) for a visit that bought rows back."""
    import packet_shop
    try:
        os.makedirs(os.path.dirname(BUYBACK_LOG), exist_ok=True)
        with open(BUYBACK_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": datetime.now().astimezone().isoformat(timespec="seconds"), "mesos": -paid,
                                "items": [{"item_id": r["item_id"], "name": packet_shop.item_name(r["item_id"]),
                                           "price": r["price"], "serial": r["item"].get("serial"),
                                           "copy": _copy_text(r["item"])} for r in rows]}) + "\n")
    except OSError:
        pass


def back_to_market(hwnd, log=print):
    """Shop closed (Esc), out of the store and back into the Free Market Entrance. Raises Failed."""
    sr.press_key("esc")
    time.sleep(0.5)
    t0 = time.time()
    sr.press_key("up")
    if _map_after(t0) != HENESYS:
        raise Failed("didn't get out of the Weapon Store")
    time.sleep(0.5)
    if not rm.back_into_market(hwnd, log):   # (to the market portal by our position: up the step on the way)
        raise Failed("didn't get back into the Free Market")


MISSING = {}   # {item name: until (epoch s)}: not on the NPC's list even scrolled to its end (MISSING_S)


def trip(hwnd, items, log=print):
    """items: [(tab, name, units, npc_price[, inventory slot])]. The mesos the NPC paid. Raises Failed with where it stopped. An item the
    list doesn't show, scrolled to its end (NotListed), is left (MISSING, no trip for it for MISSING_S) and the others
    are still sold (it stopped the whole trip before, every time). At a person's pace (pace)."""
    with pace():
        return _trip(hwnd, items, log)


def _trip(hwnd, items, log):
    t0 = time.time()
    _SCROLLED.clear()
    _TAB[0] = None
    to_store(hwnd, log)
    open_shop(hwnd, log)
    got, sold = 0, 0
    for it in items:
        try:
            got += sell(hwnd, *it, log=log)
            sold += 1
        except NotListed as e:
            MISSING[it[1]] = time.time() + MISSING_S
            log(f"  {e}: left, no trip for it for {MISSING_S // 3600} h")
    back_to_market(hwnd, log)
    log(f"  NPC trip: {sold} of {len(items)} items sold, +{got:,} mesos, {time.time() - t0:.0f}s")
    return got


def missing(name, now=None):
    """True while `name` is left out of the trips (MISSING)."""
    return MISSING.get(name, 0) > (time.time() if now is None else now)


SALES_LOG = os.path.join(sr.ROOT, "logs", "npc_sales.jsonl")


def _recover(hwnd, log):
    """After a trip that stopped: the shop closed, out of the store, back into the Free Market when we're outside it."""
    import packet_shop
    if packet_shop.map_now() == WEAPON_STORE:
        sr.press_key("esc")   # (the NPC's shop window; only there: elsewhere Esc opens the game menu, which then takes
        time.sleep(0.4)       #  the arrow keys, 2026-11-28 04:29: the store search after a stopped trip couldn't walk)
        rm.clear_leftovers(hwnd, log)
        t0 = time.time()
        sr.press_key("up")
        _map_after(t0)
    m = packet_shop.map_now()
    if m is not None and not 0 <= m - packet_shop.FM_MAP < 100:
        rm.back_into_market(hwnd, log)


def sell_held(hwnd, log=print):
    """Before a store opens or restarts (store.open_own), and the buyer's after a buy trip (task_runner): what we sell to
    an NPC (store.npc_bound: only what was bought to sell there, decision 177) sold there, whatever it brings
    (store.NPC_TRIP_MIN; OWNER_DECISIONS 254). The mesos it brought (0: no trip)."""
    import store
    import store_policy
    import sync_client
    inv = {tab: store.server_tab(tab) for tab in store.STOCK_TABS}
    if any(v is None for v in inv.values()):
        return 0   # (not the game server's data: no trip on a screen read)
    inv["equip"] = store.server_tab("equip") or []
    if not store.npc_bound(inv):
        return 0   # (nothing bought for an NPC: no feed fetched, no plan; the buyer asks every minute)
    # (the store's plan first: an NPC buy it lists, in a slot nothing else needs, stays; owner, 2026-11-29)
    try:
        feed = {r["item_id"]: r for r in sync_client.get(sync_client.load_config(), "/api/feed", timeout=60)["items"]}
        listing = store.plan(inv, feed, store_policy._buys())[0]   # (the set-up's own list prices)
    except Exception as e:   # noqa: BLE001  (no plan: no trip, so nothing the store would list goes to the NPC)
        log(f"  the NPC trip waits: no store plan ({type(e).__name__}: {e})")
        return 0
    items = store.npc_bound(inv, listing)
    left = [it[1] for it in items if missing(it[1])]   # (not on the NPC's list last trip: no trip for it yet)
    if left:
        items = [it for it in items if it[1] not in left]
    value = sum(it[2] * it[3] for it in items)
    if value < store.NPC_TRIP_MIN:
        if items:
            log(f"  to sell to an NPC: {len(items)} items, {value:,} there (a trip from {store.NPC_TRIP_MIN:,})")
        return 0
    log(f"=== to the NPC first: {len(items)} items, {value:,} there: " + ", ".join(f"{it[2]} x {it[1]}" for it in items))
    try:
        got = trip(hwnd, items, log)
    except Failed as e:
        log(f"  the NPC trip stopped: {e}")
        _recover(hwnd, log)
        return 0
    try:
        os.makedirs(os.path.dirname(SALES_LOG), exist_ok=True)
        with open(SALES_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": datetime.now().astimezone().isoformat(timespec="seconds"), "mesos": got,
                                "items": [{"tab": t, "name": n, "units": u, "npc_each": p} for t, n, u, p, *_ in items]})
                    + "\n")
    except OSError:
        pass
    return got
