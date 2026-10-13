"""The two money accounts' shop swap (owner, 2026-10-12): Thrifty (desk1) and AMWF (desk2) hold the money. At most one
shop at any time: the SHOP account holds all our stock and keeps its store open; the other (the BUYER) scrapes, buys
what it finds and serves the buy orders the other scraping PCs send (the Mac only sends orders). When the buyer's
mesos are at or under SWAP_AT_MESOS, or a buy order comes that it can't afford, the two swap: the shop closes its
store, buys that order's item if the order is still fresh (orders.max_age_s, 3 min), and trades ALL its stock to the
buyer, which becomes the shop and opens its store (tests/store_open_live.py); the old shop, holding the sale mesos,
scrapes and buys. Mesos are never traded. With no shop (both scraping) AMWF (PRIORITY) serves the orders. This replaces
store_policy.py's store-or-buy timing on these two PCs.

Where they meet: the Free Market Entrance of channel MEET_CHANNEL (13): Thrifty at the far right end of the map, AMWF at
the right end of the raised ledge (the owner's screenshot, 2026-10-12). The receiver double-clicks the giver,
checks the name in its CHARACTER INFO, presses REQUEST TRADE; the giver accepts only that name; both check both names
on the trade window, pixel for pixel, before anything goes in and before TRADE and its OK (trade.py), and the giver
waits for the receiver's PC to confirm through the server that it sees the same window. Up to 9 items a round.

The server keeps the state (central_server.py, /api/money*): who holds the stock (the shop), each account's heartbeat
(role, mesos), and the open swap with each side's latest step. Both sides go step by step, each waiting for the
other's; anything that fails is tried once more, then the swap is marked failed, an alert shows (alerts.py) and both
runners stop (owner: "anything goes wrong retry once then alert and stop").

Config (config.local.json, per PC): "account": "Thrifty" / "AMWF" turns this on; "money_account": true, "buy_live": true.
"""
import json
import os
import time
from datetime import datetime

import shop_reader as sr

ACCOUNTS = ("AMWF", "Thrifty")
PRIORITY = "AMWF"                 # owner: with no shop, this one takes the buy orders
SWAP_AT_MESOS = 25_000            # owner: the buyer at or under this asks for a swap (replaces buyer.STORE_AT_MESOS 50,000)
MEET_CHANNEL = 13
SPOT = {"Thrifty": 130.5, "AMWF": 120.5}   # Entrance minimap x: Thrifty at the map's right end (the owner's 130.5),
                                           # AMWF on the ledge a step left of where the owner stood (~121.6, near its
                                           # edge). The dot reads in half pixels and a tap moves about one: 121.0 was
                                           # never read (desk2's live test, 2026-10-12 21:29, 120.5 <-> 121.5), so a
                                           # spot counts as reached within SPOT_TOL
SPOT_TOL = 1.0
BELOW_LEDGE = 124.5                        # on the ground right of the ledge, near its wall (to climb back from)
ON_SCREEN = {"Thrifty": (1344, 545), "AMWF": (1181, 514)}   # a point on each when both stand there (the camera held at
                                                            # the map's right end): where to double-click if the tag isn't seen
LEDGE_TAG_Y = 575                 # on the ledge a name tag's centre is above this (y ~557; the ground below: ~587)
PARTNER_FRESH_S = 300             # a partner whose heartbeat is older isn't running: no swap with it
BEAT_EVERY_S = 30
WAIT_AT_SPOT_S = 15 * 60          # the receiver waits this long for the giver to arrive (closing its store, maybe a buy)
WAIT_REQUEST_S = 5 * 60           # the giver waits this long for the receiver's trade request
WAIT_PLACED_S = 6 * 60            # the receiver waits this long for the giver's items (9 items, tabs: ~1-2 min)
WAIT_SUCCESS_S = 90
WAIT_CONFIRM_S = 30               # the giver waits this long for the receiver's PC to confirm the trade window
SLOTS_PER_ROUND = 9
LEDGER = os.path.join(sr.ROOT, "logs", "buys.jsonl")   # received items go here as "bought" lines (via "swap"): the store
                                                       # lists them (store.plan) and stock_held counts them


class SwapFailed(Exception):
    """The swap couldn't be done (after one retry): the runner alerts and stops."""


class SwapTime(Exception):
    """A swap with this account in it is open: the runner stops scraping and does it (give or receive)."""
    def __init__(self, swap):
        super().__init__(f"swap {swap['id']}")
        self.swap = swap


def _cfg():
    try:
        return json.load(open(os.path.join(sr.ROOT, "config.local.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def account():
    """This PC's money account name ("Thrifty" / "AMWF"), or None: not in the two-account setup."""
    a = _cfg().get("account")
    return a if a in ACCOUNTS else None


def dual():
    return account() is not None


def partner(me=None):
    me = me or account()
    return next(a for a in ACCOUNTS if a != me)


# ---------- the server ----------

_last = {"state": None, "at": 0.0, "beat": 0.0}


def _get():
    import sync_client
    return sync_client.get(sync_client.load_config(), "/api/money", timeout=15)


def _post(path, body):
    import sync_client
    return sync_client.post(sync_client.load_config(), path, body, timeout=15)


def state(max_age_s=1.0):
    """/api/money (cached max_age_s): {"shop", "accounts": {...}, "swap": open or None, "last_swap", ...}."""
    if _last["state"] is None or time.time() - _last["at"] > max_age_s:
        _last["state"], _last["at"] = _get(), time.time()
    return _last["state"]


def beat(role, mesos=None, note=None, force=False):
    """The heartbeat (role "shop" / "buyer" / "swap"); returns the state. At most every BEAT_EVERY_S unless forced."""
    if not force and time.time() - _last["beat"] < BEAT_EVERY_S and _last["state"] is not None:
        return state()
    import sync_client
    st = _post("/api/money/beat", {"account": account(), "machine": sync_client.load_config().get("machine"),
                                   "role": role, "mesos": mesos, "note": note})
    _last["state"], _last["at"], _last["beat"] = st, time.time(), time.time()
    return st


def role(st=None):
    """"shop" if this account holds the stock now, else "buyer"."""
    st = st or state()
    return "shop" if st.get("shop") == account() else "buyer"


def serves_orders():
    """True if this PC takes the buy orders now: the buyer while the other is the shop, or PRIORITY when there's no
    shop. (No server answer: False.)"""
    if not dual():
        return True
    st = _last["state"]
    if st is None or time.time() - _last["at"] > 120:   # (kept fresh by the heartbeat before every room)
        return False
    if role(st) != "buyer":
        return False
    return st.get("shop") is not None or account() == PRIORITY


def my_swap(st=None):
    """The open swap this account is in, or None."""
    st = st or state()
    sw = st.get("swap")
    return sw if sw and account() in (sw["receiver"], sw["giver"]) else None


def partner_running(st):
    a = (st.get("accounts") or {}).get(partner())
    return a is not None and a.get("age_s") is not None and a["age_s"] <= PARTNER_FRESH_S


def request(reason, order=None, log=print):
    """Ask for a swap with us as the receiver (we take the stock and open the store). The open swap (ours, maybe one
    already open), or raises SwapFailed when the partner isn't running."""
    st = state(max_age_s=0)
    sw = my_swap(st)
    if sw:
        return sw
    if not partner_running(st):
        stop(f"{reason}, but {partner()} isn't running (no heartbeat for over {PARTNER_FRESH_S // 60} min): no one to "
             "swap with", log)
    got = _post("/api/money/swap", {"account": account(), "giver": partner(), "reason": reason, "order": order})
    _last["state"] = None   # (the next look sees it)
    sw = got["swap"]
    log(f"  SWAP {sw['id']} asked for: {reason}" + ("" if got.get("created") else " (one was open already)"))
    return sw


def step(sw, name, info=None, status=None, result=None):
    body = {"swap_id": sw["id"], "account": account(), "step": name}
    if info is not None:
        body["info"] = info
    if status:
        body["status"], body["result"] = status, result or name
    got = _post("/api/money/step", body)["swap"]
    _last["state"] = None
    return got


def fail(sw, why, log=print):
    """Mark the swap failed (once is enough), alert, and raise SwapFailed."""
    log(f"  SWAP {sw['id']} FAILED: {why}")
    try:
        step(sw, f"failed: {why}"[:200], status="failed", result=why)
    except Exception as e:   # noqa: BLE001
        log(f"  (couldn't tell the server: {e})")
    _alert(f"swap {sw['id']} ({sw['giver']} -> {sw['receiver']}) failed: {why}; both money accounts stop")
    raise SwapFailed(why)


def _alert(msg, kind="swap_failed"):
    # (a kind is shown at most every 30 min (alerts.REPEAT_MIN): the warnings have their own, or one would hide a
    # failure that follows)
    try:
        import alerts
        alerts.record(kind, msg)
    except Exception:   # noqa: BLE001
        pass


def wait_partner(sw, test, timeout, what, log=print):
    """Poll the swap until test(swap) is truthy (returns the swap). The partner failing it, or the timeout: SwapFailed."""
    side = "giver" if account() == sw["receiver"] else "receiver"
    end = time.time() + timeout
    while True:
        st = state(max_age_s=0)
        cur = st.get("swap")
        if cur is None or cur["id"] != sw["id"]:
            last = st.get("last_swap") or {}
            if last.get("id") == sw["id"] and last.get("status") == "failed":
                why = f"{sw[side]} failed the swap: {last.get('result')}"
                log(f"  SWAP {sw['id']}: {why}")
                _alert(f"swap {sw['id']} ({sw['giver']} -> {sw['receiver']}): {why}; both money accounts stop")
                raise SwapFailed(why)
            if last.get("id") == sw["id"] and test(last):
                return last
            raise SwapFailed(f"swap {sw['id']} closed while waiting for {what}")
        if test(cur):
            return cur
        if time.time() > end:
            took = f"{timeout / 60:.0f} min" if timeout >= 60 else f"{timeout:.0f} s"
            fail(sw, f"{sw[side]} didn't get to '{what}' within {took} (its last step: {cur.get(side + '_step')})", log)
        time.sleep(1.0)


def _other_step(sw):
    return (sw.get("giver_step") if account() == sw["receiver"] else sw.get("receiver_step")) or ""


PHASE = {"window": 1, "placed": 2, "received": 3, "given": 4}


def progress(step):
    """A round step as (round, phase) to wait for "this one or any later": window k (k, 1), placed k (k, 2),
    received k (k, 3), given k [all] (k, 4); "received all" (999, 9); anything else (0, 0). Steps only move forward in
    a round (each side waits on the other's), but a fast side can post two before the other looks."""
    import re
    if step == "received all":
        return 999, 9
    m = re.match(r"^(window|placed|received|given) (\d+)( all)?$", step or "")
    return (int(m.group(2)), PHASE[m.group(1)]) if m else (0, 0)


def reached(step, k, phase):
    """True if step is (round k, phase) or later."""
    return progress(step) >= (k, PHASE[phase])


def _closed(sw):
    """For trade.accept_request: True once the swap isn't open any more (the partner failed it: stop waiting)."""
    def abort():
        try:
            cur = state(max_age_s=2.0).get("swap")
        except Exception:   # noqa: BLE001
            return False
        return cur is None or cur["id"] != sw["id"]
    return abort


def _partner_redoes(sw, k):
    """For trade.wait_success: True once the partner has posted "retry k" (it cancelled its side of round k)."""
    def abort():
        try:
            cur = state(max_age_s=1.0).get("swap") or {}
        except Exception:   # noqa: BLE001
            return False
        return cur.get("id") == sw["id"] and _other_step(cur) == f"retry {k}"
    return abort


# ---------- between rooms (room_mover.sweep, on a money account) ----------

def gave_all(sw):
    """True if we're the swap's giver and have given everything (the receiver closes it once it has checked)."""
    return sw["giver"] == account() and (sw.get("giver_step") or "").startswith("given") and         (sw.get("giver_step") or "").endswith("all")


def between_rooms(mesos, log=print):
    """Before each room while scraping and buying: the heartbeat; an open swap with us in it, or a new one when our
    mesos are at or under SWAP_AT_MESOS (not when the partner's last mesos were that low too: no swapping back and
    forth). Returns the swap to do now, or None."""
    st = beat("buyer", mesos)
    sw = my_swap(st)
    if sw and not gave_all(sw):
        return sw
    if sw is None and st.get("shop") == account():
        # (we hold the stock but we're scraping: a store that ended, or set by hand) -> back to the store
        log("  we hold the stock (the shop): back to the store")
        raise ShopTime()
    if sw is None and mesos is not None and mesos <= SWAP_AT_MESOS:
        theirs = ((st.get("accounts") or {}).get(partner()) or {}).get("mesos")
        if theirs is not None and theirs <= SWAP_AT_MESOS:
            log(f"  {mesos:,} mesos, but {partner()} has only {theirs:,}: no swap")
            _alert(f"both money accounts are low: {account()} {mesos:,}, {partner()} {theirs:,} mesos",
                   kind="money_accounts_low")
            return None
        return request(f"{account()} has {mesos:,} mesos (at or under {SWAP_AT_MESOS:,})", log=log)
    return None


class ShopTime(Exception):
    """This account holds the stock: the runner goes to (or back to) the store."""


# ---------- getting to the meeting spot ----------

def meet(hwnd, log=print):
    """To the Entrance of channel MEET_CHANNEL and our spot there. True when standing on it (on the ledge for AMWF)."""
    import channel
    import room_mover
    import trade
    if not room_mover.back_to_entrance(hwnd, log):
        return False
    for attempt in range(10):
        if channel.STATE.get("channel") == MEET_CHANNEL:
            break
        if channel.change_channel(hwnd, MEET_CHANNEL, log, confirm=False):
            break
        if channel.MISMATCHES:
            return False
        time.sleep(3)
        room_mover.to_entrance(hwnd, log)
    if channel.STATE.get("channel") != MEET_CHANNEL:
        log(f"  couldn't get into channel {MEET_CHANNEL}")
        return False
    sr.CHANNEL = MEET_CHANNEL
    room_mover.set_location("entrance")
    if not room_mover.set_minimap(hwnd, "compact"):
        return False
    quiet = lambda m: None if "couldn't get the dot onto" in m else log(m)   # (near enough is checked below)
    room_mover.walk_to_dot(hwnd, SPOT[account()], quiet)   # (it wants the exact half pixel: near enough will do)
    if account() == "AMWF":
        where = _ledge(hwnd)
        if where == "below":
            log("  AMWF is below the ledge: back up onto it (left against its wall, jumping)")
            _climb_ledge(hwnd, log)
            room_mover.walk_to_dot(hwnd, SPOT[account()], quiet)
        elif where is None:
            log("  AMWF's name tag is hidden (someone in front of it?): on the spot by the dot, not climbing")
    time.sleep(0.8)
    f = sr.grab(hwnd)
    dot = room_mover.my_dot(f)
    if dot is None or abs(dot[0] - SPOT[account()]) > SPOT_TOL:
        log(f"  not on our spot ({dot}); screenshot: {_shot(hwnd, 'meet')}")
        return False
    if account() == "AMWF" and _ledge(hwnd) == "below":
        log(f"  AMWF isn't on the ledge; screenshot: {_shot(hwnd, 'meet_ledge')}")
        return False
    log(f"  at the meeting spot: channel {MEET_CHANNEL}, minimap x {dot[0]}")
    return True


def _ledge(hwnd, looks=5):
    """Where AMWF stands by its name tag: "ledge" (seen at the ledge's height, ~557 on the screen there), "below" (seen
    lower: the ground under the ledge, ~587), or None (not seen in `looks` looks ~0.4 s apart). (Desk2's live test,
    swap 4, 2026-10-12 22:10: another player stood in front of AMWF on the ledge and hid its tag; that was taken for
    "below", and the climb walked AMWF off the ledge and back twice before the swap failed. The minimap can't tell:
    the dot reads the same height on the ledge and on the ground under it.)"""
    import trade
    for k in range(looks):
        if k:
            time.sleep(0.4)
        tag = trade.name_tag_at(sr.grab(hwnd), "AMWF")
        if tag is not None:
            return "ledge" if tag[1] <= LEDGE_TAG_Y else "below"
    return None


def _on_ledge(hwnd):
    """True unless AMWF's name tag is seen below the ledge (hidden: someone in front; the dot is on the spot)."""
    return _ledge(hwnd) != "below"


def _climb_ledge(hwnd, log):
    """From the ground right of the ledge: to its wall, then left with jumps (Shift) until up on it."""
    import room_mover
    room_mover.walk_to_dot(hwnd, BELOW_LEDGE, log)
    for _ in range(2):
        sr.key_down("left")
        try:
            for _ in range(3):
                time.sleep(0.3)
                sr.press_key("shift")
                time.sleep(0.5)
        finally:
            sr.key_up("left")
        time.sleep(0.5)
        if _on_ledge(hwnd):
            return True
    return False


def _shot(hwnd, what):
    import trade
    return trade._shot(hwnd, what)


def _meet_twice(hwnd, sw, log):
    if meet(hwnd, log):
        return
    log("  the meeting spot: once more")
    if not meet(hwnd, log):
        fail(sw, f"{account()} couldn't get to its spot in channel {MEET_CHANNEL}", log)


# ---------- the stock ----------

def read_stock(hwnd, log=print):
    """Our stock in the inventory's Use and Deco tabs: ([{tab, slot, name, item_id, units}], [unknown slots])."""
    import store
    items, unknown = [], []
    names = store.traded_names()
    for tab in ("use", "deco"):
        a = store.ensure_open(hwnd)
        if a is None:
            raise RuntimeError("the inventory won't open")
        store.click_tab(hwnd, a, tab)
        store.tab_to_top(hwnd, a)
        for s in store.read_tab(hwnd, tab):
            iid = names.get(s["name"]) if s["name"] else None
            if iid is None:
                unknown.append(f"{tab} slot {s['slot']}: {s['name'] or s.get('title_ocr') or '?'} ({s['why']})")
            else:
                items.append({"tab": tab, "slot": s["slot"], "name": s["name"], "item_id": iid, "units": s["count"]})
    return items, unknown


def free_slots(hwnd):
    """{tab: empty slots on its first page} for Use and Deco."""
    import store
    out = {}
    for tab in ("use", "deco"):
        a = store.ensure_open(hwnd)
        if a is None:
            raise RuntimeError("the inventory won't open")
        store.click_tab(hwnd, a, tab)
        store.tab_to_top(hwnd, a)
        store.park(hwnd)
        time.sleep(0.2)
        f = sr.grab(hwnd)
        out[tab] = sum(1 for i in range(store.COLS * store.ROWS) if not store.occupied(f, a, i))
    return out


def _costs():
    try:
        import store_policy
        return store_policy.costs()
    except Exception:   # noqa: BLE001
        return {}


def _record(hwnd, reason, log):
    import store
    inv = {}
    for tab in ("deco", "use"):
        inv[tab] = store.read_tab(hwnd, tab)
    store.close_inventory(hwnd)
    return store.record_inventory(inv, reason, log=log)


# ---------- the giver ----------

def give(hwnd, sw, log=print):
    """We hold the stock (or we're the other buyer): close the store, buy the order if fresh, meet, trade every stock
    item to the receiver. Returns when all is given (we're the buyer then). Raises SwapFailed."""
    import orders
    import store
    import store_watch
    import trade
    me, other = account(), sw["receiver"]
    log(f"=== SWAP {sw['id']}: giving the stock to {other} ({sw.get('reason')})")
    step(sw, "closing the store")
    if store_watch.own_store_open():
        for attempt in range(2):
            if store.close_store(hwnd):
                break
            log("  the store didn't close: once more")
        else:
            fail(sw, "our store won't close", log)
    order = sw.get("order")
    if order:
        if orders.age_s(order) <= orders.max_age_s():
            import room_mover
            log(f"  the order {other} couldn't afford: {order['item_name']} at {order['price']:,} "
                f"(seen {orders.age_s(order):.0f} s ago): buying it")
            sr.FAST = True   # (as every buy order trip: room_mover.serve_orders)
            try:
                results = room_mover.order_trip(hwnd, [order], log)
            finally:
                sr.FAST = False
            orders.report([order], results)
            log(f"  order {order['id']}: {results.get(order['id'])}")
        else:
            orders.report([order], {order["id"]: f"skipped: {orders.age_s(order) / 60:.1f} min old when the shop "
                                                  f"could go for it (swap {sw['id']})"})
            log(f"  the order {other} couldn't afford is {orders.age_s(order) / 60:.1f} min old: skipped")
    step(sw, "going to the spot")
    _meet_twice(hwnd, sw, log)
    items, unknown = read_stock(hwnd, log)
    costs = _costs()
    for it in items:
        it["cost_each"] = costs.get(it["item_id"])
    tabs = {t: sum(1 for it in items if it["tab"] == t) for t in ("use", "deco")}
    log(f"  stock to give: {len(items)} items, {sum(it['units'] for it in items)} units ({tabs})"
        + (f"; not identified, kept: {unknown}" if unknown else ""))
    if unknown:
        _alert(f"swap {sw['id']}: {me} has items it can't identify, not given: {unknown}", kind="swap_items_unknown")
    step(sw, "at the spot", info={"manifest": items, "tabs": tabs, "unknown": unknown})
    given, k = [], 0
    while len(given) < len(items):
        k += 1
        batch = items[len(given):len(given) + SLOTS_PER_ROUND]
        _give_round(hwnd, sw, k, batch, log)
        given += batch
        done = len(given) >= len(items)
        step(sw, f"given {k}" + (" all" if done else ""), info={"given": given})
    if not items:
        step(sw, "given 0 all", info={"given": []})
    store.close_inventory(hwnd)
    log(f"  all given to {other}: {len(given)} items in {k} rounds")
    try:
        _record(hwnd, f"swap {sw['id']}: gave everything to {other}", log)
    except Exception as e:   # noqa: BLE001
        log(f"  (stock not recorded after giving: {e})")
    # (the receiver closes the swap once it has checked what it got; we're the buyer from now on)
    return given


def _give_round(hwnd, sw, k, batch, log):
    import store
    import trade
    me, other = account(), sw["receiver"]
    for attempt in range(2):
        try:
            a = trade.accept_request(hwnd, other, me, WAIT_REQUEST_S if k == 1 and attempt == 0 else 120, log,
                                     abort=_closed(sw))
            # (the receiver's PC must see this same window: else this isn't its trade)
            cur = wait_partner(sw, lambda s: reached(s.get("receiver_step"), k, "window"), WAIT_CONFIRM_S,
                               f"window {k}", log)
            inv = store.ensure_open(hwnd)
            if inv is None:
                raise trade.TradeError("the inventory won't open")
            if inv[0] + store.SLOT0[0] + store.COLS * store.SLOT_PITCH[0] > a[0] - 120:
                raise trade.TradeError("the inventory window is over the trade window")
            for j, it in enumerate(batch):
                if not trade.put_item(hwnd, inv, it["tab"], it["slot"], a, j, log):
                    raise trade.TradeError(f"{it['name']} ({it['tab']} slot {it['slot']}) didn't go in")
            a, f = trade.verify_window(hwnd, other, me, partner_side_empty=True)
            n = len(trade.filled(f, a, "R"))
            if n != len(batch):
                raise trade.TradeError(f"{n} items on our side, {len(batch)} put in")
            trade.press_trade(hwnd, other, me, log)
            step(sw, f"placed {k}", info={"placed": batch})
            if not trade.wait_success(hwnd, WAIT_SUCCESS_S, log, abort=_partner_redoes(sw, k)):
                raise trade.TradeError("no \"Trade successful\"")
            log("  round %d: gave %s" % (k, ", ".join(f"{it['name']} x{it['units']}" for it in batch)))
            return
        except trade.TradeError as e:
            trade.cancel(hwnd, log)
            if _closed(sw)():
                wait_partner(sw, lambda s: False, 0, "the swap", log)   # (raises: the partner failed it)
            if attempt == 0:
                log(f"  round {k} on our side: {e}: once more")
                step(sw, f"retry {k}")
                continue
            fail(sw, f"round {k}: {e}", log)


# ---------- the receiver ----------

def receive(hwnd, sw, log=print):
    """We'll be the shop: meet the giver, take every stock item it has (rounds of up to 9), record it all. Returns the
    items received. Raises SwapFailed."""
    import room_crawler as rc
    import store
    import trade
    me, other = account(), sw["giver"]
    log(f"=== SWAP {sw['id']}: taking the stock from {other} ({sw.get('reason')})")
    step(sw, "going to the spot")
    _meet_twice(hwnd, sw, log)
    free = free_slots(hwnd)
    store.close_inventory(hwnd)
    step(sw, "at the spot", info={"free": free})
    cur = wait_partner(sw, lambda s: (s.get("giver_step") or "").startswith(("at the spot", "given")), WAIT_AT_SPOT_S,
                       "the meeting spot", log)
    g = (cur.get("info") or {}).get("giver") or {}
    manifest, tabs = g.get("manifest") or [], g.get("tabs") or {}
    short = {t: n for t, n in tabs.items() if n > free.get(t, 0)}
    if short:
        fail(sw, f"{me} has room for {free}, {other} gives {tabs}", log)
    log(f"  {other} gives {len(manifest)} items ({tabs}); room here {free}")
    received, k = [], 0
    while len(received) < len(manifest):
        k += 1
        batch = manifest[len(received):len(received) + SLOTS_PER_ROUND]
        _receive_round(hwnd, sw, k, batch, log)
        received += batch
    rc.close_character_info(hwnd)
    _ledger(sw, received)
    try:
        _record(hwnd, f"swap {sw['id']}: received from {other}", log)
    except Exception as e:   # noqa: BLE001
        log(f"  (stock not recorded after receiving: {e})")
    step(sw, "received all", info={"received": len(received)}, status="done",
         result=f"{other} gave {me} {len(received)} items")
    log(f"  SWAP {sw['id']} done: {len(received)} items from {other}; {me} holds the stock now")
    return received


def _receive_round(hwnd, sw, k, batch, log):
    import trade
    me, other = account(), sw["giver"]
    for attempt in range(2):
        try:
            before = (state(max_age_s=0).get("swap") or {}).get("giver_step")   # (a "retry k" already there is old)
            a = trade.request_trade(hwnd, other, me, ON_SCREEN[other], 30.0, log)
            step(sw, f"window {k}")
            cur = wait_partner(sw, lambda s: (s.get("giver_step") == f"retry {k}" and before != f"retry {k}")
                               or reached(s.get("giver_step"), k, "placed"), WAIT_PLACED_S, f"placed {k}", log)
            if cur.get("giver_step") == f"retry {k}":
                raise trade.TradeError(f"{other} is redoing round {k}")
            a, f = trade.verify_window(hwnd, other, me, my_side_empty=True)
            n = len(trade.filled(f, a, "L"))
            if n != len(batch):
                _shot(hwnd, f"count_L_{n}_of_{len(batch)}")
                raise trade.TradeError(f"{n} items on {other}'s side, {len(batch)} expected")
            trade.press_trade(hwnd, other, me, log)
            if not trade.wait_success(hwnd, WAIT_SUCCESS_S, log, abort=_partner_redoes(sw, k)):
                raise trade.TradeError("no \"Trade successful\"")
            step(sw, f"received {k}")
            wait_partner(sw, lambda s: reached(s.get("giver_step"), k, "given"), 60, f"given {k}", log)
            log("  round %d: received %s" % (k, ", ".join(f"{it['name']} x{it['units']}" for it in batch)))
            return
        except trade.TradeError as e:
            trade.cancel(hwnd, log)
            if attempt == 0:
                log(f"  round {k} on our side: {e}: once more")
                step(sw, f"retry {k}")
                time.sleep(3)
                continue
            fail(sw, f"round {k}: {e}", log)


def _ledger(sw, items):
    """The received items as "bought" lines in our buy log (via "swap", at their cost): the store lists them
    (store.plan: what the buyer bought) and stock_held counts them."""
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    here = _costs()   # (what we paid for the same items, if we ever bought them)
    try:
        import buyer
        feed = buyer.feed() or {}
    except Exception:   # noqa: BLE001
        feed = {}
    with open(LEDGER, "a", encoding="utf-8") as f:
        for it in items:
            # the giver's cost; unknown (it came by hand, not bought by a bot): ours for that item, else 60% of its
            # fair (store.py's fallback); never 0, which would pull the item's average cost down (desk2's review)
            cost = it.get("cost_each") or here.get(it["item_id"]) or                 0.6 * ((feed.get(it["item_id"]) or {}).get("fair") or 0)
            f.write(json.dumps({"at": now, "outcome": "bought", "via": "swap", "swap_id": sw["id"], "from": sw["giver"],
                                "item_id": it["item_id"], "name": it["name"], "units": it["units"],
                                "price_each": round(cost, 2), "cost": round(cost * it["units"])}) + "\n")


# ---------- the shop ----------

STORE_LOOK_S = 10 * 60   # how often the shop looks at its store (still open? the mesos in its window)


def stop(why, log=print):
    """Something outside a swap went wrong for good: alert and stop (SwapFailed)."""
    log(f"  {why}")
    _alert(f"{account()}: {why}; stopping")
    raise SwapFailed(why)


def open_store(log=print):
    """Our store, opened the usual way (tests/store_open_live.py), once more if it didn't open. Raises SwapFailed."""
    import runpy
    for attempt in range(2):
        log("=== opening the store (tests/store_open_live.py)" + (": once more" if attempt else ""))
        try:
            if runpy.run_path(os.path.join(sr.ROOT, "tests", "store_open_live.py"), run_name="__main__").get("opened"):
                return
        except SystemExit as e:
            log(f"  store: {e}")
    stop("the store didn't open (twice)", log)


def shop_loop(hwnd, log=print):
    """We hold the stock: the store open (opened if it isn't), our heartbeat every few seconds, the store looked at every
    STORE_LOOK_S; returns the swap that makes us the giver. Raises SwapFailed."""
    import store_watch
    if not store_watch.own_store_open():
        open_store(log)
    log(f"=== {account()} is the shop: store open, waiting for a swap (heartbeat every few seconds)")
    cash, looked = None, time.time()
    while True:
        try:
            st = beat("shop", cash, "store open", force=True)
        except Exception as e:   # noqa: BLE001  (the server out of reach: keep the store, try again)
            log(f"  (heartbeat failed: {e})")
            time.sleep(10)
            continue
        sw = my_swap(st)
        if sw:
            if sw["giver"] != account():
                fail(sw, "the swap names the shop as the receiver", log)
            return sw
        if st.get("shop") != account():
            stop(f"the server says {st.get('shop')} is the shop now, but our store is open", log)
        if time.time() - looked > STORE_LOOK_S:
            looked = time.time()
            a = sr.find_anchor(sr.grab(hwnd))
            if a is None or not store_watch.still_own_store(hwnd, a):
                log("  our store is gone (disconnected?): opening it again")
                open_store(log)
            else:
                try:
                    cash = store_watch.read_cash(hwnd, a, cash, log)
                except Exception:   # noqa: BLE001
                    pass
        time.sleep(3)


def run_turn(hwnd, log=print):
    """One turn of the two-account runner before a scraping pass: as the shop, the store until a swap, then give (we're
    the buyer after). Returns when it's time to scrape. Raises SwapFailed (stop)."""
    st = beat("buyer", None, "starting", force=True)
    sw = my_swap(st)
    if sw and not gave_all(sw):
        handle(sw, hwnd, log)
        return
    if sw is None and role(st) == "shop":
        shop_turn(hwnd, log)


def shop_turn(hwnd, log=print):
    sw = shop_loop(hwnd, log)
    give(hwnd, sw, log)
    log("=== the stock is with the other account: scraping and buying")


def handle(sw, hwnd, log=print):
    """The runner caught SwapTime(sw): give or receive; after receiving, the shop until the next swap."""
    if sw["giver"] == account():
        give(hwnd, sw, log)
        log("=== the stock is with the other account: scraping and buying")
    else:
        receive(hwnd, sw, log)
        shop_turn(hwnd, log)


if __name__ == "__main__":   # python money_swap.py status | set-shop <AMWF|Thrifty|none>
    import sys
    if sys.argv[1:2] == ["set-shop"]:
        who = sys.argv[2] if len(sys.argv) > 2 else ""
        print(json.dumps(_post("/api/money/shop", {"account": None if who.lower() == "none" else who,
                                                   "why": "set by hand (money_swap.py set-shop)"}), indent=1))
    else:
        print(json.dumps(_get(), indent=1))
