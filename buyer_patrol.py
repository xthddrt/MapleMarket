"""The buyer's patrol (owner, 2026-12-07: "there should be a scraper patrol code where you go into a channel and then
check all the stores another account showed was middle of listing the store itself. i think you should choose 1.5min to
2min as time where if theres atleast 2 (maybe 3? what do you think) shops an account goes patrol it. and instead of a
scraper doing it, i think you should code it so the buyer account who normally doesn't do anything in FM goes do it";
OWNER_DECISIONS 99; then 2026-12-13, OWNER_DECISIONS 203: "add a toggle for the trader when they are in buyer mode that
they also go patrol ... roughly 60s to 90s since (you should always aim for the half mark range of the full revisit
which currently is ~160s)"; "of course you open any other shops in the room you go and that is also logged in the
scanned shop list so the other scrapers don't rescrape something the buyer did. and ofcourse buyer can buy whatever
gets buy triggered"; "BUY on the SPOT. but add it as a buy order so server logs it after the fact").

The buyer of two or more live accounts keeps no store and waits in the Entrance for buy orders (the server's buyer).
While it waits, it asks the server every ASK_S for a patrol stop (POST /api/patrol/buyer; central_server.buyer_patrol):
a channel where shops were first seen being set up by the scrapers half their revisit ago, give or take 15 s (the
setup_shops table, the scrapers' patrol's; ~65-95 s at a 160 s revisit), and every room of it with a shop seen being
set up since. It goes there and reads every shop of those rooms as a scraper does (room_mover.sweep, room_crawler; a
shop read before skipped, and what it reads goes up as a scraper's reads do, so the scrapers skip it in turn), the
rooms in the least walk (room_mover.route_order). What the buy rule takes it buys on the spot (buyer.spot_buy), and the
order goes to the server after the fact, done; one it couldn't buy goes as a scraper's order (orders.PATROL: a money
account sends none otherwise). A buy order for us ends the patrol at once (room_mover.ORDER_ENDS_SWEEP): the runner
serves it the usual way (task_runner), then waits again.

The switch is the server's (one for whichever account is the buyer): the file buyer_patrol_on in its data folder, its
number the least shops a stop needs (central_server.BUYER_PATROL_ON). Off: the server answers "off" to every ask.
"""
import json
import os
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
ASK_S = 10           # the idle buyer asks the server for a stop this often
ASK_TIMEOUT_S = 5    # one ask's limit: a slow server costs the wait for orders nothing more
CHANNEL_TRIES = 2    # the stop's channel tried this many times while full, then the stop is given up
OFF_ASK_S = 60       # while the server's switch is off (its answer "off ..."): asked only this often
_state = {"warned": None, "why": None, "off_until": 0.0}
_DB = [None]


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
    server out of reach; a failure is logged once until one answers). While the switch is off, asked every OFF_ASK_S."""
    import sync_client
    import traders
    if time.time() < _state["off_until"]:
        return None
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
    if str(r.get("why") or "").startswith("off") != str(_state["why"] or "").startswith("off"):
        log(f"      the buyer's patrol: {'off on the server' if str(r.get('why') or '').startswith('off') else 'on'}")
    _state["why"] = r.get("why")
    if str(r.get("why") or "").startswith("off"):
        _state["off_until"] = time.time() + OFF_ASK_S
    if r.get("channel") is None or not r.get("rooms"):
        return None
    return {"channel": int(r["channel"]), "rooms": [int(x) for x in r["rooms"]], "shops": r.get("shops"),
            "window": r.get("window")}


def run(hwnd, job, log=print):
    """One stop: to its channel (CHANNEL_TRIES while full), through its rooms in the least walk reading every shop, what
    the rule takes bought on the spot (buyer.spot_buy). A buy order for us ends it between two shops. True: walked (to
    the end, or to an order); False: the channel or the Entrance couldn't be reached."""
    import channel
    import orders
    import room_crawler
    import room_mover
    import shop_reader as sr
    ch, rooms = job["channel"], job["rooms"]
    known = [r for r in rooms if r in room_mover.ENTRANCE_PORTALS]
    todo = room_mover.route_order(known) + [r for r in rooms if r not in known]   # (each floor's way by the least walk)
    log(f"=== the buyer's patrol, {time.strftime('%H:%M:%S')}: channel {ch} rooms {todo} "
        f"({job.get('shops')} shops seen being set up"
        + (f" {job['window'][0]}-{job['window'][1]} s ago" if job.get("window") else "") + ")")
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
