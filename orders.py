"""Buy orders between the accounts (owner, 2026-10-11): three accounts scrape, one of them holds the mesos (the money
account). A scraping PC without the mesos that sees a buy (buyer.py's rules, the same on every PC) sends a buy order to
the central server; the money account drops what it's doing at once (between two shops), goes to that channel (trying
again until it gets in) and room, opens the shop, buys it by its own reading and rules, reports, and goes back to what
it was scraping (room_mover.serve_orders).

config.local.json, per PC (never print it: it holds the upload token):
    "money_account": true       this PC holds the mesos: it buys what it sees itself ("buy_live": true) and serves
                                orders from the other PCs
    "send_buy_orders"           a scraping PC without the mesos: its buys become orders (the default since 2026-11-25;
                                false: dry runs only)
    "scrape_only": true         scrape and send buy orders, nothing else (owner, 2026-10-25): overrides the keys above
                                and "account" (never the money account, never buys, no store, no swaps)
    "money_channel_retry_min"   how long the money account keeps trying a full or busy channel for an order
                                (default 30): then that order is reported failed, so one dead channel can't hold it

Server endpoints (central_server.py): POST /api/orders, POST /api/orders/claim, POST /api/orders/result,
GET /api/orders/pending.
"""
import json
import os
import threading
import time
from datetime import datetime

import sync_client

ROOT = os.path.dirname(os.path.abspath(__file__))
POLL_S = 0.5               # the money account asks the server for waiting orders this often (in the background)
POLL_TIMEOUT_S = 3        # one poll request's limit (was 10: a hung request held the poll 10 s)
POLL_TRIES = 4            # a failed poll tried again at once, this many tries in all
POLL_RETRY_S = 0.5        # the pause between tries (a server restart is back within ~1 s)
HOLD_S = 20               # while none wait, the server holds the poll up to this long and answers the moment one comes
                          # (owner, 2026-11-25: "the fastest shortest reaction possible"; was a 0.5 s poll: up to 0.5 s
                          # late, ~0.25 s on average)
ORDER_LOG = os.path.join(ROOT, "logs", "orders.jsonl")
CLAIM_TIMEOUT_S = 300     # a claim's answer waited for this long (was 120 s): a slow server still hands the orders over
                          # (owner, 2026-12-04, orders 1252/1253: the claim written at 120 s just as the runner gave up,
                          # held as ours for 10 min with nobody going; "the simplest fix with 80% of the results")
_state = {"open": 0, "polling": False, "warned": None}
WAKE = threading.Event()  # set while orders wait: the buy-order runner's idle loop wakes on it (wait)


def _cfg():
    try:
        return json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def scrape_only():
    return bool(_cfg().get("scrape_only"))


def is_money():
    c = _cfg()
    return bool(c.get("money_account")) and not c.get("scrape_only")


PATROL = [False]   # True while the buyer walks its patrol (buyer_patrol.py): what it sees goes out as orders like a
#                    scraper's, and comes back to it by the server's routing (buys come from orders alone, 2026-11-24)


def sends_orders():
    c = _cfg()
    # (on by default: every scraper that isn't a money account sends its buys as orders, owner 2026-11-25: "set it up so
    #  all scrapers automatically send buy orders"; "send_buy_orders": false turns it off)
    return (bool(c.get("scrape_only")) or PATROL[0]
            or (bool(c.get("send_buy_orders", True)) and not c.get("money_account")))


def still_open(result):
    """True for an order's result that may leave its offer still up, so the order stays open for any account (owner,
    2026-12-02: "if a buy order was not acted on for whatever reason. or acted on and not completed and is still active,
    then it just stays as an outstanding buy order which whichever account can get it should go to get it within the 60
    minutes its last seen"): failed, an error, no box, can't afford, the login limit. Not: bought, sold (before we got
    there or the click), not seen there, too old or cancelled (skipped), declined by the buy rule, our own store."""
    r = (result or "").lower()
    return not (r.startswith(("bought", "skipped", "declined")) or "sold" in r or "not seen" in r
                or "own money account" in r)


def max_age_s():
    """Orders seen longer ago than this aren't served: config order_max_age_min, 60 by default (owner, 2026-10-14: 1 h,
    was 30 min; 2026-10-13: "stale after 30 min"; 2026-10-12: 3 min). The newest are served first (the server's
    claim)."""
    return 60.0 * float(_cfg().get("order_max_age_min") or 60)


def age_s(order):
    """Seconds since the scraping PC saw the order (seen_at, else the server's created_at); 0 if unreadable."""
    t = order.get("seen_at") or order.get("created_at")
    try:
        when = datetime.fromisoformat(str(t).replace("Z", "+00:00"))
        return max(0.0, (datetime.now(when.tzinfo) - when).total_seconds())
    except (TypeError, ValueError):
        return 0.0


def channel_retry_s():
    return 60.0 * float(_cfg().get("money_channel_retry_min") or 30)


def _log(rec):
    os.makedirs(os.path.dirname(ORDER_LOG), exist_ok=True)
    with open(ORDER_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(rec, logged_at=datetime.now().astimezone().isoformat(timespec="seconds"))) + "\n")


def _warn(msg):
    if _state["warned"] != msg:
        _state["warned"] = msg
        print(f"      orders: {msg}", flush=True)


# ---------- a scraping PC: send ----------
# A buy order goes the moment it's seen, on a thread of its own: never behind the minute's upload (sync_client, its own
# process) nor the scraper's next step, and from this PC's own line (the runner is outside the sandbox and its VPN). On
# the server it goes into ops.db under ops_lock, not behind the uploads' write_lock on central.db.
# A send that fails is sent again, whatever the failure but the server's own refusal: the server keeps one order per
# offer while it's open or claimed (central_server.post_orders: the same channel, room, seller, slot, item and price give
# back the same id), so a send that did arrive and only lost its answer (a timeout, a 500, a reset) makes no second
# order. Was: only a send that surely never arrived (502, 503, refused) was sent again, after 3 and 10 s; any other
# failure lost the order until the scraper read that shop again, maybe hours later, and one try could hang 120 s (owner,
# 2026-11-29: "buy orders are most important to get right. and sent fast and immediately and correct").
SEND_TIMEOUT_S = 20          # one try's limit (the server answers in ~0.1 s; 30 s at its slowest, 2026-11-29 07:05, and
                             # the order a timed-out try carried is still made: the next try gets its id)
SEND_RETRY_S = (2, 5, 15, 30)   # waits before each try again: ~2.5 min of a server down, restarting or overloaded


def _retryable(e):
    """False only for the server's own refusal of the order (a 4xx but 408 and 429): sent again, it's refused again."""
    import urllib.error
    if isinstance(e, urllib.error.HTTPError):
        return e.code >= 500 or e.code in (408, 429)
    return True   # (no answer: refused, reset, timed out, a name that didn't resolve, a proxy's page that isn't JSON)


def send(order):
    """Send one buy order (in the background: the scraper doesn't wait for the server). Its shop closing within
    CLOSED_AT_ONCE_S of our being in it is told the server at once, which cancels the order (tell_quick_close)."""
    t0 = watch_close(order)

    def go():
        tries = 0
        try:
            for wait in SEND_RETRY_S + (None,):
                tries += 1
                try:
                    r = sync_client.post(sync_client.load_config(), "/api/orders", {"orders": [order]},
                                         timeout=SEND_TIMEOUT_S)
                    break
                except Exception as e:   # noqa: BLE001
                    if wait is None or not _retryable(e):
                        raise
                    time.sleep(wait)
            _log({"sent": order, "ids": r.get("ids"), **({"tries": tries} if tries > 1 else {})})
        except Exception as e:   # (logged; the next visit of the shop sends it again if it's still there)
            _log({"send_failed": order, "error": f"{type(e).__name__}: {e}", "tries": tries})
            _warn(f"couldn't send a buy order after {tries} tries ({type(e).__name__}: {e})")
            return
        if t0 is not None and not order.get("bought") and not order.get("no_order"):
            tell_quick_close(order, t0)   # (after the order's own answer: the server has it to cancel)
    threading.Thread(target=go, daemon=True).start()


LOG_BOUGHT_TIMEOUT_S = 5   # the after-the-fact order's one try at once (then sent in the background as any order)


def log_bought(order, result):
    """An offer the buyer's patrol bought on the spot, sent after the fact as a done order with its result
    (central_server.post_orders "bought"; owner, 2026-12-13, OWNER_DECISIONS 203: "BUY on the SPOT. but add it as a buy
    order so server logs it after the fact"). Returns its order id, or None when the server didn't answer at once (then
    sent in the background, retried as any order)."""
    o = dict(order, bought=result)
    try:
        r = sync_client.post(sync_client.load_config(), "/api/orders", {"orders": [o]}, timeout=LOG_BOUGHT_TIMEOUT_S)
        _log({"sent": o, "ids": r.get("ids")})
        return (r.get("ids") or [None])[0]
    except Exception as e:   # noqa: BLE001
        _log({"send_failed_once": o, "error": f"{type(e).__name__}: {e}"})
        send(o)
        return None


# ---------- a scraping PC: its orders' shops closing in sight ----------
# (owner, 2026-12-13, order 4845, a 1-mesos shop shut 0.5 s after mini-1.2 opened it: "can we track like the time of shop
# being close after we visit if we are in the room at time of scrape. because if they lightning close it then thats
# important information for us to know. so in the buyers tab you can say shop not there. and if you have the info like
# closed in .5 s"): every order sent is kept until we have left its room; then, for any whose shop went while we were
# still there (the packets: packet_shop.Feed.gone_since), how long after we were in the shop it went goes to the server,
# beside the order (shop_closed_s: the Buyers tab). A shop that goes after we left isn't seen: nothing is sent for it.
_SENT_HERE = []   # (the order's seen_at, the shop owner's account, time_ns we were in the shop from, channel, room)


def watch_close(order):
    """Keep an order just sent, to tell the server if its shop goes before we leave the room (report_closes). Returns
    when we were in its shop from (time_ns); None for an order without its owner's account."""
    if order.get("seller_id") is None:
        return None
    t0 = time.time_ns()
    try:
        import packet_shop
        entered = packet_shop.FEED.entered if packet_shop.FEED is not None else None
        if entered and 0 <= t0 - entered[0] < 30e9:   # (the shop we were just in: its open, not the order's sending)
            t0 = entered[0]
    except Exception:   # noqa: BLE001  (no packets: from the order's sending)
        pass
    _SENT_HERE.append((order["seen_at"], int(order["seller_id"]), t0, order.get("channel"), order.get("room")))
    del _SENT_HERE[:-50]   # (a runner that never sweeps: never more than this)
    return t0


# A shop that closes the moment we've looked into it is gone before any buyer gets there (owner, 2026-12-15, order 5482, its
# shop closed 0.12 s after mini-5-13 was in it: "anything like it where we see the shop close before we left the room and it
# closed within 1 second of us being in it, we should just cancel the buy order instead of following through on it"). Told
# after the room (report_closes), it came a minute or two late: the buyer was there after 7 s. So each order's own thread
# looks for its shop's close for that first second and tells the server at once.
CLOSED_AT_ONCE_S = 1.0   # central_server.CANCEL_CLOSED_S: a close this soon cancels the order
CLOSE_LAG_S = 1.0        # ... looked for this much longer: the sweep reads the packets between its steps


def tell_quick_close(order, t0):
    """Wait up to CLOSED_AT_ONCE_S (and CLOSE_LAG_S) from t0 (time_ns, watch_close's) for the order's shop to go from the
    room, and tell the server at once when it went within CLOSED_AT_ONCE_S: it cancels the shop's orders
    (central_server.order_closes). Only looks at what the sweep has read (gone_shops): the packet feed is the sweep's own,
    never polled from this thread. Returns the close sent, or None."""
    try:
        import packet_shop
        feed, seller = packet_shop.FEED, int(order["seller_id"])
        if feed is None:
            return None
        while True:
            t = min((t for t, a, _ in list(feed.gone_shops) if a == seller and t >= t0), default=None)
            if t is not None or time.time_ns() > t0 + (CLOSED_AT_ONCE_S + CLOSE_LAG_S) * 1e9:
                break
            time.sleep(0.05)
        if t is None or t - t0 > CLOSED_AT_ONCE_S * 1e9:
            return None   # (a later close: told after the room, the order stands)
        close = {"seen_at": order["seen_at"], "seller_id": seller, "channel": order.get("channel"),
                 "room": order.get("room"), "closed_s": round((t - t0) / 1e9, 2)}
        cfg = sync_client.load_config()
        r = sync_client.post(cfg, "/api/orders/closed", {"machine": cfg.get("machine"), "closes": [close]}, timeout=5)
        _log({"closed_at_once": close, "cancelled": (r or {}).get("cancelled")})
        print(f"      orders: {order.get('seller')}'s shop closed {close['closed_s']:.2f} s after we were in it: its order "
              f"cancelled", flush=True)
        return close
    except Exception as e:   # noqa: BLE001  (told again after the room: report_closes)
        _log({"closed_at_once_failed": order.get("seen_at"), "error": f"{type(e).__name__}: {e}"})
        return None


def report_closes(log=print):
    """After leaving a room (room_mover.sweep, before the next): the orders sent there whose shop went while we were in the
    room, each with how long after we were in its shop, to the server (POST /api/orders/closed), in the background."""
    sent, _SENT_HERE[:] = list(_SENT_HERE), []
    if not sent:
        return []
    try:
        import packet_shop
        feed = packet_shop.FEED
        if feed is None:
            return []
        closes = []
        for seen_at, seller, t0, channel, room in sent:
            t = feed.gone_since(seller, t0)
            if t is not None:
                closes.append({"seen_at": seen_at, "seller_id": seller, "channel": channel, "room": room,
                               "closed_s": round((t - t0) / 1e9, 2)})
    except Exception as e:   # noqa: BLE001
        log(f"  (the shops' closes couldn't be read: {type(e).__name__}: {e})")
        return []
    if closes:
        log("  " + "; ".join(f"the shop of an order seen {c['seen_at'][11:23]} closed {c['closed_s']:.2f} s after we were "
                             "in it" for c in closes))
        body = {"machine": sync_client.load_config().get("machine"), "closes": closes}

        def go():
            try:
                sync_client.post(sync_client.load_config(), "/api/orders/closed", body, timeout=SEND_TIMEOUT_S)
                _log({"closes": closes})
            except Exception as e:   # noqa: BLE001  (a note on the Buyers tab only: not sent again)
                _log({"closes_failed": closes, "error": f"{type(e).__name__}: {e}"})
        threading.Thread(target=go, daemon=True).start()
    return closes


# ---------- the money account: watch, claim, report ----------
def start_polling():
    """Ask the server every POLL_S whether orders wait (a background thread; pending() reads the answer)."""
    if _state["polling"] or not is_money() or not sync_client.configured():
        return
    _state["polling"] = True
    cfg = sync_client.load_config()
    threading.Thread(target=resend_unreported, daemon=True).start()   # (results a stopped runner never sent)

    def ask(first=False):
        # (owner, 2026-10-15: "we need order polls to always work": a short timeout and quick tries again, so one slow
        # request or a server restart (a 502 for ~1 s while desk1 deploys) costs a second, not a 10 s poll)
        last = None
        hold = 0 if first or _state["open"] else HOLD_S   # (orders waiting: asked every POLL_S, to see them go)
        for attempt in range(POLL_TRIES):
            try:
                n = int(sync_client.get(cfg, f"/api/orders/pending?max_age_s={max_age_s():.0f}&wait={hold}" + _for_me(),
                                        timeout=POLL_TIMEOUT_S + hold).get("open") or 0)   # (fresh ones only; ours too)
            except Exception as e:
                last = e
                time.sleep(POLL_RETRY_S)
                continue
            if n and not _state["open"]:
                _state["since"] = time.time()   # (when the poll first saw an order: the reaction is measured from it)
            _state["open"] = n
            (WAKE.set if n else WAKE.clear)()
            if attempt:
                print(f"      orders: the poll answered on try {attempt + 1} ({type(last).__name__}: {last})", flush=True)
            _state["warned"] = None
            return
        _warn(f"couldn't ask the server for orders, {POLL_TRIES} tries ({type(last).__name__}: {last})")

    ask(first=True)   # (the first answer now: the 2026-10-12 test order waited a whole walk to room 1, 59 s, for the thread's)

    def loop():
        while True:
            t = time.time()
            ask()
            if _state["open"] or time.time() - t < POLL_S:   # (orders waiting, or a server that doesn't hold the poll)
                time.sleep(POLL_S)
    threading.Thread(target=loop, daemon=True).start()


def wait(timeout):
    """The buy-order runner's idle pause: `timeout` seconds, or less the moment the poll sees an order."""
    if not WAKE.wait(timeout):
        return
    if not pending():   # (orders, but not ours to serve now: the whole pause, never a busy loop)
        time.sleep(timeout)


def _for_me():
    """The pending count's ?account=: this money account's own orders (for_account) count for it; racing (two buyers,
    no shop) also &race=1&machine=: an order the other buyer claimed still counts while this one can race for it
    (owner, 2026-10-14: order 334, desk1's poll dropped to 0 when desk2 claimed it and desk1 never went)."""
    import money_swap
    import traders
    from urllib.parse import quote
    a = money_swap.account() or traders.account()   # (a buyer/seller account: only the orders routed to it count)
    q = f"&account={quote(a)}" if a else ""
    if money_swap.races_orders():
        q += f"&race=1&machine={quote(str(_cfg().get('machine') or ''))}"
    return q


def pending():
    """True if orders are waiting (the money account only; with two money accounts, the one that takes the orders now:
    money_swap.serves_orders)."""
    return (_state["open"] > 0 or bool(LATER)) and is_money() and _serves()


FORCE_SERVE = [False]   # (money_swap: both accounts shops, the richer serves the buy orders: its store closed meanwhile)


def _serves():
    import money_swap
    import traders
    if traders.sell_only():   # (shop sell only mode: no buy order for this account, none claimed; traders.sell_only)
        return False
    return FORCE_SERVE[0] or money_swap.serves_orders()


def noticed_note():
    """For the log where the scraper stops for an order: how long since the poll saw it."""
    since = _state.get("since")
    return f" (the poll saw it {time.time() - since:.2f}s ago)" if since else ""


LATER = []   # batches claimed during a trip that it doesn't take (room_crawler.more_here): the next trips, _serve_orders

CANCELLED = {}         # {order id: why}: the orders of our trips the server cancelled on the way (watch_cancel)
CANCEL_WATCH_S = 10    # a trip's orders are watched this long: the buyer is in the shop ~7 s after it's off


def cancelled(order):
    """Why the server cancelled this order of our trip (its shop closed as the scraper looked into it), or None."""
    return CANCELLED.get(order.get("id"))


def watch_cancel(batch):
    """As a trip starts: hear from the server, in the background, the moment one of its orders is cancelled
    (central_server.cancelled_orders holds the answer until then), so the trip can turn back (room_mover.order_trip asks
    cancelled() before each step: a dict, no wait). No answer, or a server from before it: the trip goes on as before."""
    ids = [o["id"] for o in batch if isinstance(o.get("id"), int)]

    def go():
        end = time.time() + CANCEL_WATCH_S
        try:
            while True:
                left, hold = [i for i in ids if i not in CANCELLED], end - time.time()
                if not left or hold <= 0:
                    return
                r = sync_client.get(sync_client.load_config(), f"/api/orders/cancelled?ids={','.join(map(str, left))}"
                                    f"&wait={hold:.1f}", timeout=hold + POLL_TIMEOUT_S)
                CANCELLED.update({int(k): str(v) for k, v in (r.get("cancelled") or {}).items()})
        except Exception as e:   # noqa: BLE001
            _log({"watch_cancel_failed": ids, "error": f"{type(e).__name__}: {e}"})
    if ids:
        threading.Thread(target=go, daemon=True).start()


def claim(shop=None):
    """The next trip's orders: the oldest open one and the others in its channel and room ([] if none). Orders older
    than max_age_s() are reported "skipped" (so they don't stay open) and the next batch claimed. None claimed by a
    money account that doesn't take the orders now (two money accounts: money_swap.serves_orders).
    shop: {"channel", "room", "seller"}: that shop's open orders only (room_crawler.more_here, the buyer in it), one
    try. A server from before 2026-12-07 doesn't know it and answers as for any claim: the caller checks."""
    if not _serves():
        return []
    while True:
        try:
            import money_swap
            import traders
            body = {"machine": _cfg().get("machine"), "race": money_swap.races_orders(), "max_age_s": max_age_s(),
                    "account": money_swap.account() or traders.account() or None}
            if shop:
                body["shop"] = shop
            r = sync_client.post(sync_client.load_config(), "/api/orders/claim", body, timeout=CLAIM_TIMEOUT_S)
        except Exception as e:
            _warn(f"couldn't claim orders ({type(e).__name__}: {e})")
            return []
        got = r.get("orders") or []
        if r.get("feed"):   # (the orders' items' price now, from the server: our copy may be minutes behind)
            import buyer
            buyer.take_prices(r["feed"], r.get("feed_snapshot_ms"))
        if not got:
            if not shop:   # (none in that one shop says nothing of the others)
                _state["open"] = 0   # (none to take: the idle loop waits again, not claiming over and over; the poll
                WAKE.clear()         #  tells the next one)
            return []
        _state["open"] = max(0, _state["open"] - len(got))
        if not _state["open"]:
            WAKE.clear()
        _log({"claimed": got, **({"in_shop": shop} if shop else {})})
        limit = max_age_s()
        age = {o["id"]: age_s(o) for o in got}   # (once: the report below can take minutes)
        stale = [o for o in got if age[o["id"]] > limit]
        if stale:
            report(stale, {o["id"]: f"skipped: seen {age[o['id']] / 60:.0f} min before the money account got to it "
                                    f"(over {limit / 60:.0f} min old)" for o in stale})
        fresh = [o for o in got if age[o["id"]] <= limit]
        if fresh or shop:
            return fresh


def report(batch, results, passing=False, to_account=None, units=None, release=False, retry=False):
    """results: {order id: text}. passing: this account couldn't afford them and leaves them to the other buyer (two
    buyers, neither the shop: the orders stay open for it; central_server.order_results). Returns {order id (str):
    [machines that have passed it]} for passed orders ({} otherwise, or if the server couldn't be told). release: we
    can't afford them: open again for any account that can (central_server._goes_to). retry: our own trip was cut short
    (a restart, an error) before it could look: open again for every account, this one too (central_server.order_results;
    owner, 2026-12-06: "orders are never just dropped randomly ... after the restart the buyer should be going for it").
    A retry is also sent as a release, so a server from before retry still opens it again, for the other accounts."""
    extra = {**({"pass": True} if passing else {}), **({"to_account": to_account} if passing and to_account else {}),
             **({"release": True} if release or retry else {}), **({"retry": True} if retry else {})}
    units = units or {}   # ({order id: units left}: a partly bought order's whole bundles handed on, 2026-10-15)
    body = {"results": [dict({"id": o["id"], "result": results.get(o["id"], "no result")}, **extra,
                             **({"units": units[o["id"]]} if o["id"] in units else {})) for o in batch],
            "machine": _cfg().get("machine")}   # (to_account: handed to that account, open for it only)
    for _ in range(3):
        try:
            r = sync_client.post(sync_client.load_config(), "/api/orders/result", body)
            _log({"results": body["results"], "sent": True})
            return (r or {}).get("passed") or {}
        except Exception as e:
            _warn(f"couldn't report order results ({type(e).__name__}: {e})")
            time.sleep(2)
    _log({"results": body["results"], "sent": False})   # (sent again at the next start: resend_unreported)
    return {}


RESEND_DAYS = 7   # an order claimed this recently with no result sent is reported again at a start


def resend_unreported(log=print):
    """The orders this PC claimed whose result never reached the server, reported now from what logs/buys.jsonl says
    (outcomes): a runner stopped between a buy and its report left the order claimed for good (audit 2026-11-29: order
    257, bought 2026-11-28 04:24:54, its runner gone 30 s later). Run once as the money account starts polling. Returns
    the order ids reported."""
    claimed, sent = {}, set()
    try:
        with open(ORDER_LOG, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:   # (a line cut short by a kill)
                    continue
                for o in r.get("claimed") or ():
                    claimed[o["id"]] = o
                if r.get("sent", True):   # (a line from before "sent" was logged: it was sent then)
                    sent.update(x.get("id") for x in r.get("results") or ())
    except OSError:
        return []
    cutoff = time.time() - RESEND_DAYS * 86400
    left = []
    for i, o in claimed.items():
        try:
            made = datetime.fromisoformat(o["created_at"].replace("Z", "+00:00"))
        except (KeyError, TypeError, ValueError):
            continue
        if i not in sent and made.timestamp() >= cutoff:
            left.append((o, made.astimezone().isoformat(timespec="seconds")))
    done = []
    for o, since in left:
        res = outcomes([o], since)
        cut = res[o["id"]].startswith("not seen") or still_open(res[o["id"]])
        if cut:   # (nothing in the buy log, or not got: the runner stopped before or during its trip, so nobody looked;
            #  open again for every account, this one too: owner, 2026-12-06, order 1650 claimed 3 s before a restart and
            #  closed "not seen" at the next start, the Black Yellow-Lined Shoes at 9,999 lost)
            res = {o["id"]: f"open again: {('the runner stopped before its trip' if res[o['id']].startswith('not seen') else res[o['id']])}"}
        if report([o], res, retry=cut) is not None:
            done.append(o["id"])
            log(f"  order {o['id']} ({o.get('item_name')}): its result sent again: {res[o['id']]}")
    return done


def outcomes(batch, since):
    """{order id: what the money account's buyer did with it}, from logs/buys.jsonl since the trip started: "bought ..."
    when it bought that seller's item at that price, else its last skip or outcome for it, else "not seen"."""
    import buyer
    recs = []
    try:
        with open(buyer.BUY_LOG, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:   # (a line cut short by a kill: the rest still read)
                    continue
                if r.get("at", "") >= since:
                    recs.append(r)
    except OSError:
        pass
    out = {}
    for o in batch:
        # (a record of another order's buy is never this one's: 2026-12-14 05:39, 11 Snowball orders in one shop, the
        #  shop closed after 3 were bought and the 7 never tried were each reported "bought 4", the others' buys)
        free = [r for r in recs if r.get("order_id") in (None, o["id"]) and r.get("test_order") in (None, o["id"])]
        mine = ([r for r in recs if r.get("test_order") == o["id"]]       # (a test order: its own record)
                or [r for r in recs if r.get("order_id") == o["id"]]       # (the order's own buy: buy_order_now)
                # (else that seller's item in the order's slot, then anywhere: two orders for the same item in one shop,
                # 2026-10-13 orders 319/320, Bunny Ears in slots 7 and 8, were each reported "bought 2")
                or [r for r in free if r.get("seller") == o["seller"] and r.get("item_id") == o["item_id"]
                    and r.get("slot") == o.get("slot")]
                or [r for r in free if r.get("seller") == o["seller"] and r.get("item_id") == o["item_id"]])
        bought = [r for r in mine if r.get("outcome") == "bought"]
        if bought:
            out[o["id"]] = f"bought {sum(r['units'] for r in bought)} at {bought[-1]['price_each']:g}"
        elif mine:
            last = mine[-1]
            out[o["id"]] = f"not bought: {last.get('skipped') or last.get('outcome')}"
        else:
            out[o["id"]] = "not seen: the shop or the offer wasn't there when the money account looked"
    return out
