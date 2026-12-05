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
CLAIM_TIMEOUT_S = 30      # a claim's limit (was sync_client's 120 s). One the server takes after we gave up isn't lost
                          # any more: the poll lists the orders it holds as ours, and one we never got is asked for
                          # again (lost, claim's "recover"; owner, 2026-12-04, orders 1252 and 1253: a 2 min server
                          # stall, the claim written at 120 s just as the runner gave up, the orders held as Counterfeits'
                          # for 10 min with nobody going, both sold by then)
CLAIM_OLD_TIMEOUT_S = 120 # ... while the server doesn't list them yet (its poll without "claimed": deployed before)
_state = {"open": 0, "polling": False, "warned": None, "theirs": set(), "lists": False}
_KNOWN = {"ids": None}    # the order ids this PC got from a claim (logs/orders.jsonl's "claimed", this run's too)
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


def sends_orders():
    c = _cfg()
    # (on by default: every scraper that isn't a money account sends its buys as orders, owner 2026-11-25: "set it up so
    #  all scrapers automatically send buy orders"; "send_buy_orders": false turns it off)
    return bool(c.get("scrape_only")) or (bool(c.get("send_buy_orders", True)) and not c.get("money_account"))


def still_open(result):
    """True for an order's result that may leave its offer still up, so the order stays open for any account (owner,
    2026-12-02: "if a buy order was not acted on for whatever reason. or acted on and not completed and is still active,
    then it just stays as an outstanding buy order which whichever account can get it should go to get it within the 60
    minutes its last seen"): failed, an error, no box, can't afford, the login limit. Not: bought, sold (before we got
    there or the click), not seen there, too old (skipped), declined by the buy rule, our own store."""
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
    line = (json.dumps(dict(rec, logged_at=datetime.now().astimezone().isoformat(timespec="seconds"))) + "\n").encode()
    with open(ORDER_LOG, "ab+") as f:
        f.seek(0, 2)
        if f.tell():   # (a line cut short by a kill has no newline: this one would join it and both be unreadable)
            f.seek(-1, 2)
            if f.read(1) != b"\n":
                line = b"\n" + line
        f.write(line)


def known_ids():
    """The order ids this PC has been given (its claims in logs/orders.jsonl, read once; each claim adds its own)."""
    if _KNOWN["ids"] is None:
        ids = set()
        try:
            with open(ORDER_LOG, encoding="utf-8") as f:
                for line in f:
                    if '"claimed"' not in line:
                        continue
                    try:
                        ids.update(o["id"] for o in json.loads(line).get("claimed") or ())
                    except (ValueError, KeyError, TypeError):   # (a line cut short by a kill)
                        continue
        except OSError:
            pass
        _KNOWN["ids"] = ids
    return _KNOWN["ids"]


def lost():
    """Order ids the server holds as claimed by this PC that it never got (a claim's answer lost): the poll's "claimed"
    less known_ids(). Asked for again by the next claim ("recover")."""
    theirs = _state["theirs"]
    return sorted(theirs - known_ids()) if theirs else []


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
    """Send one buy order (in the background: the scraper doesn't wait for the server)."""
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
    threading.Thread(target=go, daemon=True).start()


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
                got = sync_client.get(cfg, f"/api/orders/pending?max_age_s={max_age_s():.0f}&wait={hold}" + _for_me(),
                                      timeout=POLL_TIMEOUT_S + hold)
                n = int(got.get("open") or 0)   # (fresh ones only; ours too)
                # (the orders the server holds as claimed by this PC, unreported: one we never got is lost())
                _state["theirs"] = {int(i) for i in got.get("claimed") or ()}
                _state["lists"] = "claimed" in got   # (a server that lists them: a late claim isn't lost)
            except Exception as e:
                last = e
                time.sleep(POLL_RETRY_S)
                continue
            if n and not _state["open"]:
                _state["since"] = time.time()   # (when the poll first saw an order: the reaction is measured from it)
            _state["open"] = n
            (WAKE.set if n or lost() else WAKE.clear)()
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
    # (&machine= always: the answer lists the orders claimed by this PC, lost())
    q += f"&machine={quote(str(_cfg().get('machine') or ''))}"
    if money_swap.races_orders() or traders.races():
        q += "&race=1"
    return q


def pending():
    """True if orders are waiting (the money account only; with two money accounts, the one that takes the orders now:
    money_swap.serves_orders)."""
    return (_state["open"] > 0 or bool(lost())) and is_money() and _serves()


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


def claim():
    """The next trip's orders: the oldest open one and the others in its channel and room ([] if none). Orders older
    than max_age_s() are reported "skipped" (so they don't stay open) and the next batch claimed. None claimed by a
    money account that doesn't take the orders now (two money accounts: money_swap.serves_orders)."""
    if not _serves():
        return []
    while True:
        ids = lost()
        try:
            import money_swap
            import traders
            body = {"machine": _cfg().get("machine"), "race": money_swap.races_orders() or traders.races(),
                    "max_age_s": max_age_s(), "account": money_swap.account() or traders.account() or None}
            if ids:   # (the server took these for us and the answer never came: given back first; HOME-1's review,
                body["recover"] = ids   #  2026-12-04: only orders this PC never got, so never one it's on a trip for)
            r = sync_client.post(sync_client.load_config(), "/api/orders/claim", body,
                                 timeout=CLAIM_TIMEOUT_S if _state["lists"] else CLAIM_OLD_TIMEOUT_S)
        except Exception as e:
            _warn(f"couldn't claim orders ({type(e).__name__}: {e}); any the server took for us come back by the poll")
            return []
        got = r.get("orders") or []
        if ids:
            # (given back: off the list; another room's stay lost, asked for by the next claim. None given back
            #  (opened again meanwhile, or a server that doesn't recover): all off, asked for once)
            _state["theirs"] -= {o["id"] for o in got} if r.get("recovered") else set(ids)
            if r.get("recovered"):
                print(f"      orders: {', '.join(str(o['id']) for o in got)}: the server took them for us earlier "
                      f"(its answer lost): ours now", flush=True)
        known_ids().update(o["id"] for o in got)
        if not got:
            _state["open"] = 0   # (none to take: the idle loop waits again, not claiming over and over; the poll
            WAKE.clear()         #  tells the next one)
            return []
        _state["open"] = max(0, _state["open"] - len(got))
        if not _state["open"]:
            WAKE.clear()
        _log({"claimed": got})
        limit = max_age_s()
        age = {o["id"]: age_s(o) for o in got}   # (once: the report below can take minutes)
        stale = [o for o in got if age[o["id"]] > limit]
        if stale:
            report(stale, {o["id"]: f"skipped: seen {age[o['id']] / 60:.0f} min before the money account got to it "
                                    f"(over {limit / 60:.0f} min old)" for o in stale})
        fresh = [o for o in got if age[o["id"]] <= limit]
        if fresh:
            return fresh


def report(batch, results, passing=False, to_account=None, units=None, release=False):
    """results: {order id: text}. passing: this account couldn't afford them and leaves them to the other buyer (two
    buyers, neither the shop: the orders stay open for it; central_server.order_results). Returns {order id (str):
    [machines that have passed it]} for passed orders ({} otherwise, or if the server couldn't be told). release: we
    can't afford them: open again for any account that can (central_server._goes_to)."""
    extra = {**({"pass": True} if passing else {}), **({"to_account": to_account} if passing and to_account else {}),
             **({"release": True} if release else {})}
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
        if report([o], res) is not None:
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
        mine = ([r for r in recs if r.get("test_order") == o["id"]]       # (a test order: its own record)
                or [r for r in recs if r.get("order_id") == o["id"]]       # (the order's own buy: buy_order_now)
                # (else that seller's item in the order's slot, then anywhere: two orders for the same item in one shop,
                # 2026-10-13 orders 319/320, Bunny Ears in slots 7 and 8, were each reported "bought 2")
                or [r for r in recs if r.get("seller") == o["seller"] and r.get("item_id") == o["item_id"]
                    and r.get("slot") == o.get("slot")]
                or [r for r in recs if r.get("seller") == o["seller"] and r.get("item_id") == o["item_id"]])
        bought = [r for r in mine if r.get("outcome") == "bought"]
        if bought:
            out[o["id"]] = f"bought {sum(r['units'] for r in bought)} at {bought[-1]['price_each']:g}"
        elif mine:
            last = mine[-1]
            out[o["id"]] = f"not bought: {last.get('skipped') or last.get('outcome')}"
        else:
            out[o["id"]] = "not seen: the shop or the offer wasn't there when the money account looked"
    return out
