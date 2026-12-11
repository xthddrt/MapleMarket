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
import difflib
import json
import os
import re
import time
from datetime import datetime

import room_mover as rm
import shop_reader as sr

HENESYS, WEAPON_STORE = 10001040, 10001041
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


def open_shop(hwnd, log=print):
    t0 = time.time()
    sr.click(hwnd, *SHOPKEEPER, double=True, jitter_x=4, jitter_y=4)
    if not _wait_text(hwnd, SHOP_TOP, "sellitem"):
        raise Failed("the shopkeeper's shop didn't open")
    log(f"  shop open ({time.time() - t0:.1f}s)")


_SCROLLED = {}   # (this trip: notches each tab's list was turned down; trip() clears it)


def _wheel(hwnd, down, notches=1):
    """The mouse wheel over our items' list (the cursor moved there first)."""
    left, top, _, _ = sr.client_rect(hwnd)
    cx, cy = sr.gio.cursor_pos()
    if abs(cx - left - WHEEL_AT[0]) > 4 or abs(cy - top - WHEEL_AT[1]) > 4:
        sr.move_mouse(left + WHEEL_AT[0], top + WHEEL_AT[1])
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


def sell(hwnd, tab, name, units, npc_price, log=print):
    """Sell every unit of `name` from `tab`: its row found by name (the list turned down while it isn't in view:
    _find_row), double-clicked, the box's OK (Enter); checked by our mesos on the game server's messages. Returns the
    mesos it brought."""
    import packet_shop
    sr.click(hwnd, *TABS[tab], jitter_x=3, jitter_y=1)
    time.sleep(0.3)
    x, y = _find_row(hwnd, tab, name, log)
    before = packet_shop.mesos_now()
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
            return got
        time.sleep(0.1)
    raise Failed(f"no mesos came for {name}")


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
    """items: [(tab, name, units, npc_price)]. The mesos the NPC paid. Raises Failed with where it stopped. An item the
    list doesn't show, scrolled to its end (NotListed), is left (MISSING, no trip for it for MISSING_S) and the others
    are still sold (it stopped the whole trip before, every time)."""
    t0 = time.time()
    _SCROLLED.clear()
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


FORCED_EVERY_S = 1800   # an npc_only copy held: a trip whatever it brings, at most this often (one the NPC won't take
_FORCED_AT = [0.0]      #  isn't tried again every minute)


def owner_held():
    """True while we hold an equipment copy of config.local.json's npc_only (the owner's one-offs) and a trip for it is
    due (FORCED_EVERY_S since the last forced one)."""
    import store
    if time.time() - _FORCED_AT[0] < FORCED_EVERY_S:
        return False
    return any(store.npc_only(s.get("copy")) for s in store.server_tab("equip") or [])


SELL_ALL_FROM = 1796947920   # 2026-12-11 00:12 UTC: the first trip after this sells all we sell to an NPC, whatever it
                             # brings (owner, 2026-12-10: "before next shop list sell all the npc items"); once one is
                             # logged after it (SALES_LOG), NPC_TRIP_MIN again


def sell_all_due(now=None):
    """True until a trip is logged after SELL_ALL_FROM (the owner's one-off: everything to the NPC before the next
    store)."""
    if (time.time() if now is None else now) < SELL_ALL_FROM:
        return False
    try:
        with open(SALES_LOG, encoding="utf-8") as f:
            for line in f:
                try:
                    if datetime.fromisoformat(json.loads(line)["at"]).timestamp() >= SELL_ALL_FROM:
                        return False
                except (ValueError, KeyError, TypeError):
                    continue
    except OSError:
        pass
    return True


def sell_held(hwnd, log=print):
    """Before a store opens (store.open_own; owner, 2026-11-25): what we sell to an NPC (store.npc_bound) sold there
    when it brings store.NPC_TRIP_MIN or more, or at once whatever it brings while we hold an npc_only copy (owner,
    2026-12-02, orders 795, 796, 797 and 799: "they are garbage ... whichever account owns them on the next run they
    should go to npc and directly liquidate them"). The mesos it brought (0: no trip)."""
    import store
    import store_policy
    import sync_client
    inv = {tab: store.server_tab(tab) for tab in store.STOCK_TABS}
    if any(v is None for v in inv.values()):
        return 0   # (not the game server's data: no trip on a screen read)
    inv["equip"] = store.server_tab("equip") or []
    # (the store's plan first: an NPC buy it lists, in a slot nothing else needs, stays; owner, 2026-11-29)
    try:
        feed = {r["item_id"]: r for r in sync_client.get(sync_client.load_config(), "/api/feed", timeout=60)["items"]}
        listing = store.plan(inv, feed, store_policy._buys(), split=store.partner_held_ids())[0]
    except Exception as e:   # noqa: BLE001  (no plan: no trip, so nothing the store would list goes to the NPC)
        log(f"  the NPC trip waits: no store plan ({type(e).__name__}: {e})")
        return 0
    items = store.npc_bound(inv, listing)
    left = [n for _, n, _, _ in items if missing(n)]   # (not on the NPC's list last trip: no trip for it yet)
    if left:
        items = [it for it in items if it[1] not in left]
    value = sum(units * npc for _, _, units, npc in items)
    forced = bool(items) and (owner_held() or sell_all_due())   # (nothing the NPC would take: no trip, forced or not)
    if value < store.NPC_TRIP_MIN and not forced:
        if items:
            log(f"  to sell to an NPC: {len(items)} items, {value:,} there (a trip from {store.NPC_TRIP_MIN:,})")
        return 0
    if forced:
        _FORCED_AT[0] = time.time()
    log(f"=== to the NPC first{' (forced: whatever it brings)' if forced and value < store.NPC_TRIP_MIN else ''}: "
        f"{len(items)} items, {value:,} there: " + ", ".join(f"{u} x {n}" for _, n, u, _ in items))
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
                                "items": [{"tab": t, "name": n, "units": u, "npc_each": p} for t, n, u, p in items]}) + "\n")
    except OSError:
        pass
    return got
