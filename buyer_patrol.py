"""The buyer's patrol (owner, 2026-12-07: "there should be a scraper patrol code where you go into a channel and then
check all the stores another account showed was middle of listing the store itself. i think you should choose 1.5min to
2min as time where if theres atleast 2 (maybe 3? what do you think) shops an account goes patrol it. and instead of a
scraper doing it, i think you should code it so the buyer account who normally doesn't do anything in FM goes do it";
OWNER_DECISIONS 99).

The buyer of two or more live accounts keeps no store and waits in the Entrance for buy orders (traders.no_store).
While it waits, it asks the server every ASK_S for a patrol stop (POST /api/patrol/buyer; central_server.buyer_patrol):
a channel where 3+ shops were first seen being set up 1.5 to 2 min ago by the scrapers (the setup_shops table, the
scrapers' patrol's), and every room of it with a shop seen being set up in the last 2 min. It goes there and reads
those rooms' shops as a scraper does (room_mover.sweep, room_crawler), in the route's order. What is worth buying goes
out as a buy order like a scraper's (orders.PATROL: a money account sends none otherwise; buys come from orders alone,
owner 2026-11-24), and the server routes it as any order: to this buyer when it can take it. A buy order for us ends
the patrol at once (room_mover.ORDER_ENDS_SWEEP): the runner serves it the usual way (task_runner), then waits again.

config.local.json "buyer_patrol": true turns it on for this PC's account, read at every ask (on and off without a
restart). Off by default.
"""
import json
import os
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
ASK_S = 10           # the idle buyer asks the server for a stop this often
ASK_TIMEOUT_S = 5    # one ask's limit: a slow server costs the wait for orders nothing more
CHANNEL_TRIES = 2    # the stop's channel tried this many times while full, then the stop is given up
_state = {"warned": None, "why": None}
_DB = [None]


def on():
    """True when this PC's config says "buyer_patrol": true."""
    try:
        return bool(json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8")).get("buyer_patrol"))
    except (OSError, ValueError):
        return False


def route_rooms():
    """The rooms in the scrapers' route order (room_mover.ROUTE, e.g. "17-20,16-13,7-12,6-1")."""
    import room_mover
    out = []
    for part in room_mover.ROUTE.split(","):
        a, _, b = part.partition("-")
        a, b = int(a), int(b or a)
        out += list(range(a, b + 1)) if a <= b else list(range(a, b - 1, -1))
    return list(dict.fromkeys(out))


def ask(here=None, log=print):
    """The server's next stop for this buyer: {"channel", "rooms", "shops"}, or None (none due, not the buyer, or the
    server out of reach; a failure is logged once until one answers)."""
    import sync_client
    import traders
    try:
        cfg = sync_client.load_config()
        r = sync_client.post(cfg, "/api/patrol/buyer", {"machine": cfg.get("machine"), "account": traders.account(),
                                                        "here": here}, timeout=ASK_TIMEOUT_S)
    except Exception as e:   # noqa: BLE001  (an older server: 404; out of reach: the next ask in ASK_S)
        msg = f"{type(e).__name__}: {e}"
        if _state["warned"] != msg:
            _state["warned"] = msg
            log(f"      the buyer's patrol: the server didn't answer ({msg})")
        return None
    _state["warned"] = None
    _state["why"] = r.get("why")
    if r.get("channel") is None or not r.get("rooms"):
        return None
    return {"channel": int(r["channel"]), "rooms": [int(x) for x in r["rooms"]], "shops": r.get("shops")}


def run(hwnd, job, log=print):
    """One stop: to its channel (CHANNEL_TRIES while full), through its rooms in the route's order reading every shop,
    what's worth buying sent as orders. A buy order for us ends it between two shops. True: walked (to the end, or to
    an order); False: the channel or the Entrance couldn't be reached."""
    import channel
    import orders
    import room_crawler
    import room_mover
    import shop_reader as sr
    ch, rooms = job["channel"], job["rooms"]
    todo = [r for r in route_rooms() if r in rooms] + [r for r in rooms if r not in route_rooms()]
    log(f"=== the buyer's patrol, {time.strftime('%H:%M:%S')}: channel {ch} rooms {todo} "
        f"({job.get('shops')} shops seen being set up)")
    t0 = time.time()
    channel.MISMATCHES.clear()   # (a channel read that didn't match on an earlier stop ends no later one: room_mover._main)
    if not room_mover.back_to_entrance(hwnd, log):
        log("  the patrol: couldn't get to the Entrance")
        return False
    if channel.STATE["channel"] != ch and not room_mover.change_channel_persistently(
            hwnd, ch, log, stop=orders.pending, tries_max=CHANNEL_TRIES):
        log(f"  the patrol: not in channel {ch}: given up")
        return False
    sr.CHANNEL = channel.STATE["channel"]
    if _DB[0] is None:
        _DB[0] = sr.open_db()
    db = _DB[0]
    was = room_crawler.INTERRUPT
    orders.PATROL[0] = room_mover.ORDER_ENDS_SWEEP[0] = True
    try:
        skipped = room_mover.sweep(hwnd, todo, lambda room, **kw: room_crawler.crawl_room(hwnd, db, room, **kw), log)
    finally:
        orders.PATROL[0] = room_mover.ORDER_ENDS_SWEEP[0] = False
        room_crawler.INTERRUPT = was
    log(f"=== the buyer's patrol done ({time.time() - t0:.0f} s)"
        + (": a buy order came" if orders.pending() else "")
        + (f"; rooms skipped: {skipped}" if skipped else "")
        + ("; couldn't get back to the Entrance" if skipped is None else ""))
    return skipped is not None
