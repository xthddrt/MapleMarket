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


class Failed(Exception):
    pass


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


def sell(hwnd, tab, name, units, npc_price, log=print):
    """Sell every unit of `name` from `tab`: its row found by name, double-clicked, the box's OK (Enter); checked by our
    mesos on the game server's messages. Returns the mesos it brought."""
    import packet_shop
    sr.click(hwnd, *TABS[tab], jitter_x=3, jitter_y=1)
    time.sleep(0.3)
    want = _letters(name)
    rows = [(difflib.SequenceMatcher(None, want, _letters(w)).ratio(), x, y) for w, x, y in _words(hwnd, LIST)
            if "meso" not in _letters(w)]
    best = max(rows, default=(0, 0, 0))
    if best[0] < 0.8:
        raise Failed(f"{name} isn't on the shop's {tab} list ({[w for w, _, _ in _words(hwnd, LIST)]})")
    before = packet_shop.mesos_now()
    sr.click(hwnd, best[1], best[2], double=True, jitter_x=3, jitter_y=2)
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


def trip(hwnd, items, log=print):
    """items: [(tab, name, units, npc_price)]. The mesos the NPC paid. Raises Failed with where it stopped."""
    t0 = time.time()
    to_store(hwnd, log)
    open_shop(hwnd, log)
    got = sum(sell(hwnd, *it, log=log) for it in items)
    back_to_market(hwnd, log)
    log(f"  NPC trip: {len(items)} items, +{got:,} mesos, {time.time() - t0:.0f}s")
    return got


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
    value = sum(units * npc for _, _, units, npc in items)
    forced = bool(items) and owner_held()   # (nothing the NPC would take: no trip, forced or not)
    if value < store.NPC_TRIP_MIN and not forced:
        if items:
            log(f"  to sell to an NPC: {len(items)} items, {value:,} there (a trip from {store.NPC_TRIP_MIN:,})")
        return 0
    if forced:
        _FORCED_AT[0] = time.time()
    log(f"=== to the NPC first{' (an npc_only copy held: whatever it brings)' if forced and value < store.NPC_TRIP_MIN else ''}: "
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
