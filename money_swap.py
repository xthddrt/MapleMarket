"""The two money accounts' shop swap (owner, 2026-10-12): Thrifty (desk1) and AMWF (desk2) hold the money. At most one
shop at any time: the SHOP account holds all our stock and keeps its store open; the other (the BUYER) scrapes, buys
what it finds and serves the buy orders the other scraping PCs send (the Mac only sends orders). When the buyer's
mesos are at or under SWAP_AT_MESOS, or a buy order comes that it can't afford, the two swap: the shop closes its
store, buys that order's item if the order is still fresh (orders.max_age_s, 3 min), and trades ALL its stock to the
buyer, which becomes the shop and opens its store (tests/store_open_live.py); the old shop, holding the sale mesos,
scrapes and buys. Mesos are never traded. With no shop (both scraping) both go for every order: a race. This replaces
store_policy.py's store-or-buy timing on these two PCs.

Where they meet: the Free Market Entrance of channel MEET_CHANNEL (13): Thrifty at the far right end of the map, AMWF at
the right end of the raised ledge (the owner's screenshot, 2026-10-12). The receiver double-clicks the giver,
checks the name in its CHARACTER INFO, presses REQUEST TRADE; the giver accepts only that name; both check both names
on the trade window, pixel for pixel, before anything goes in and before TRADE and its OK (trade.py), and the giver
waits for the receiver's PC to confirm through the server that it sees the same window. Up to 9 items a round.

The server keeps the state (central_server.py, /api/money*): who holds the stock (the shop), each account's heartbeat
(role, mesos; a background thread keeps it fresh while a swap or a store opening takes minutes), and the open swap with
each side's latest step. Both sides go step by step, each waiting for the other's. A round that fails is tried again,
up to ROUND_ATTEMPTS times in all (owner, OWNER_DECISIONS 8: "look to complete the swap if possible. if failed and two
retry still doesn't work then ... start the hour then"); then the swap is marked failed, an alert shows (alerts.py),
and both go on in their roles (the giver keeps the shop unless it gave everything, the server's money_shop follows the
stock); the server holds the next swap for an hour (SWAP_COOLDOWN_S), done or failed. Received items go into the
receiver's buy log round by round, so a swap that fails half way leaves every moved item on record. What can't be
mended by trying again (the store won't open, the server names another shop while our store is open) stops the
runner (Stop). A server that doesn't answer is tried again for SERVER_RETRY_S before anything gives up.

Config (config.local.json, per PC): "account": "Thrifty" / "AMWF" turns this on; "money_account": true, "buy_live": true.
"""
import json
import os
import time
from datetime import datetime

import shop_reader as sr

ACCOUNTS_THREE = ("AMWF", "Thrifty", "Brahma")
ACCOUNTS = ACCOUNTS_THREE   # three money accounts (owner, 2026-10-16, OWNER_DECISIONS 19: "Yes, switch on now", "let
#   the rules run"); everything three-account keys off len(ACCOUNTS) (three()); two accounts: ("AMWF", "Thrifty")
NO_SWAPS = False   # (task_runner --orders-only: buy orders served, no swap asked for)
SWAP_AT_MESOS = 100_000           # owner: the buyer at or under this asks for a swap (becomes the shop; both at or under:
                                  #   the one with fewer); 2026-10-14: "set 100k or less is also a trigger for an account
                                  #   to be designated as shop" (was 25,000; replaces buyer.STORE_AT_MESOS 50,000)
MEET_CHANNEL = 13
SPOT = {"Thrifty": 130.5, "AMWF": 120.5, "Brahma": 125.5}   # Entrance minimap x: Thrifty at the map's right end (the owner's 130.5),
                                           # AMWF on the ledge a step left of where the owner stood (~121.6, near its
                                           # edge). The dot reads in half pixels and a tap moves about one: 121.0 was
                                           # never read (desk2's live test, 2026-10-12 21:29, 120.5 <-> 121.5), so a
                                           # spot counts as reached within SPOT_TOL; Brahma between
                                           # them on the ground (the Mac's trade tests, 2026-10-16)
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
ROUND_ATTEMPTS = 3                # a round is tried this often in all (owner: two retries)
SERVER_RETRY_S = 90               # a server call that fails (timeout, connection, 5xx) is tried again for this long
SETTLE_S = 1.5                    # after the last item goes in (or the partner's goes in), before TRADE
LEDGER = os.path.join(sr.ROOT, "logs", "buys.jsonl")   # received items go here as "bought" lines (via "swap"): the store
                                                       # lists them (store.plan) and stock_held counts them


class SwapFailed(Exception):
    """The swap couldn't be done (each round tried ROUND_ATTEMPTS times): marked failed, alerted; the runner goes on in
    its role (the hour before the next swap starts)."""


class Stop(SwapFailed):
    """Something outside a swap went wrong for good (the store won't open, ...): alerted, the runner stops."""


class ServerDown(Exception):
    """The server didn't answer for SERVER_RETRY_S."""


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
    """This PC's money account name ("Thrifty" / "AMWF"), or None: not in the two-account setup (nor "scrape_only")."""
    if _cfg().get("scrape_only"):
        return None
    a = _cfg().get("account")
    return a if a in ACCOUNTS else None


def dual():
    return account() is not None


def partner(me=None):
    me = me or account()
    return next(a for a in ACCOUNTS if a != me)


def three():
    """True with three money accounts (OWNER_DECISIONS 19): the rules below for three, not the two-account ones."""
    return len(ACCOUNTS) >= 3


def others(me=None):
    """The other money accounts."""
    me = me or account()
    return [a for a in ACCOUNTS if a != me]


def running(st, a):
    """True if account a's heartbeat is fresh (under PARTNER_FRESH_S)."""
    x = (st.get("accounts") or {}).get(a)
    return x is not None and x.get("age_s") is not None and x["age_s"] <= PARTNER_FRESH_S


def machine_of(st, a):
    """The machine account a runs on (its heartbeat), or None."""
    return ((st.get("accounts") or {}).get(a) or {}).get("machine")


def passed_by(order):
    """The machines that have passed a buy order already (the server's passed_by)."""
    try:
        return set(json.loads(order.get("passed_by") or "[]"))
    except (TypeError, ValueError):
        return set()


def order_to(st, cost=None, passed=()):
    """Who a buy order we can't pay goes to (owner, 2026-10-15: "always a path for all accounts who can go get it"):
    two accounts: the partner; three: of the other running accounts whose machine hasn't passed it and whose mesos
    (their heartbeat's) cover cost when known, the one with the most mesos; None: nobody."""
    if not three():
        return partner()
    mesos = lambda a: ((st.get("accounts") or {}).get(a) or {}).get("mesos")
    ok = [a for a in others() if a not in shops(st) and running(st, a) and machine_of(st, a) not in passed   # (never
          #   a shop: OWNER_DECISIONS 28, the runners send orders only to each other)
          and (cost is None or mesos(a) is None or mesos(a) >= cost)]
    if not ok and len(shops(st)) >= 2:   # (two shops, no other runner: the richer shop that can pay goes for it,
        ok = [a for a in shops(st) if a != account() and running(st, a) and machine_of(st, a) not in passed   # its store
              and (cost is None or mesos(a) is None or mesos(a) >= cost)]   # closed and opened again; OWNER_DECISIONS 44)
    return max(ok, key=lambda a: (mesos(a) or 0, -ACCOUNTS.index(a))) if ok else None


# ---------- the server ----------

_last = {"state": None, "at": 0.0, "beat": 0.0}
_hb = {"role": None, "mesos": None, "note": None}   # what the background heartbeat sends (the latest beat()'s)


def _retrying(call, what):
    """call() again while the server doesn't answer (timeout, connection refused, 5xx), for SERVER_RETRY_S; then
    ServerDown. (Swap 8, 2026-10-12: one 15 s timeout ended a swap half way, the trade window left open.) Every money
    endpoint can be called twice safely: a swap request returns the open one, steps and beats overwrite."""
    import http.client
    import urllib.error
    end, wait = time.time() + SERVER_RETRY_S, 2.0
    while True:
        try:
            return call()
        except urllib.error.HTTPError as e:
            if e.code < 500:
                raise   # (refused: a bad request, trying again won't help)
            err = e
        except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
            err = e
        if time.time() + wait > end:
            raise ServerDown(f"the server didn't answer ({what}) for {SERVER_RETRY_S} s: {err}")
        time.sleep(wait)
        wait = min(wait * 2, 15.0)


def _get(retry=True):
    import sync_client
    call = lambda: sync_client.get(sync_client.load_config(), "/api/money", timeout=15)
    return _retrying(call, "GET /api/money") if retry else call()


def _post(path, body, retry=True):
    import sync_client
    call = lambda: sync_client.post(sync_client.load_config(), path, body, timeout=15)
    return _retrying(call, f"POST {path}") if retry else call()


def state(max_age_s=1.0):
    """/api/money (cached max_age_s): {"shop", "accounts": {...}, "swap": open or None, "last_swap", "cooldown_s"}."""
    if _last["state"] is None or time.time() - _last["at"] > max_age_s:
        _last["state"], _last["at"] = _get(), time.time()
    return _last["state"]


def beat(role, mesos=None, note=None, force=False, retry=True):
    """The heartbeat (role "shop" / "buyer" / "swap"); returns the state. At most every BEAT_EVERY_S unless forced. The
    background heartbeat (start_heartbeat) repeats the latest one while nothing else beats."""
    if mesos is None:   # (never a None over a value we know: one None made every 3-account decision wait; review,
        mesos = known_mesos()   # 2026-10-16: the swap and store-search beats, the shop's first)
    _hb.update(role=role, mesos=mesos, note=note)
    if not force and time.time() - _last["beat"] < BEAT_EVERY_S and _last["state"] is not None:
        return state()
    import sync_client
    st = _post("/api/money/beat", {"account": account(), "machine": sync_client.load_config().get("machine"),
                                   "role": role, "mesos": mesos, "note": note}, retry=retry)
    _last["state"], _last["at"], _last["beat"] = st, time.time(), time.time()
    return st


def known_mesos():
    """Our mesos as last confirmed (buyer.mesos_confirmed: two readings alike, or our store window's cash, which the
    shop keeps there), or None."""
    try:
        import buyer
        return buyer.LAST_MESOS[0] if buyer.mesos_confirmed() else None
    except Exception:   # noqa: BLE001
        return None


def start_heartbeat():
    """A background thread: the latest heartbeat again whenever none was sent for BEAT_EVERY_S, so a partner never
    looks gone while we're on a long step (a swap's rounds, the store opening, an order trip; the review, 2026-10-12:
    the partner then stopped with "isn't running")."""
    import threading

    def run():
        import sync_client
        while True:
            time.sleep(5)
            hb, fresh = dict(_hb), False
            if hb["role"] == "buyer":   # (a buyer's mesos sent as soon as confirmed, not at the next room: the 3-account
                try:                    #   decisions need every account's; 2026-10-16, AMWF's None held Thrifty's store)
                    import buyer
                    if buyer.mesos_confirmed() and buyer.LAST_MESOS[0] != hb["mesos"]:
                        hb["mesos"] = _hb["mesos"] = buyer.LAST_MESOS[0]
                        fresh = True
                except Exception:   # noqa: BLE001
                    pass
            if hb["role"] and (fresh or time.time() - _last["beat"] >= BEAT_EVERY_S):
                try:
                    _post("/api/money/beat", {"account": account(), "machine": sync_client.load_config().get("machine"),
                                              "role": hb["role"], "mesos": hb["mesos"], "note": hb["note"]}, retry=False)
                    _last["beat"] = time.time()
                except Exception:   # noqa: BLE001  (next time)
                    pass
    threading.Thread(target=run, daemon=True).start()


# How many shops, by the two accounts' mesos together (owner, 2026-10-15; replaces the 2026-10-13/14 rules: the 100k
# swap trigger, both-low, the 300k / net-worth shares): "1. we have 1 shop at all times if total mesos is less than 600k
# 2. swap lowest meso account to be shop. shop only open for 1 hour. after that 1 hour, another account is chosen for
# shop. 3. shop account gets traded top 18 items. 4. if we have less than 200k mesos, we do 2 shops. with top 18 and next
# top 18. unless there is less than 36 in total. in which case you only do two shops if total mesos between two account
# less than 50k. 5. if we have more than 600k between both accounts, then we do 3 scrapers and no shop." With the
# owner's answers: the next shop at the hour mark is whoever has fewer mesos (the shop stays if it still has); two
# shops: the one with more mesos takes the top 18; a line crossed opens a shop at once, a shop closes at its hour mark.
NO_SHOP_AT = 800_000         # total mesos at or over this: no shop (both desks scrape; owner, 2026-10-16: 800k, was 600k)
TWO_SHOPS_UNDER = 400_000    # under this: two shops ... (owner, 2026-10-16: 400k; was 300k, 200k before 2026-10-15 evening)
TWO_SHOPS_LISTINGS = 36      #   ... if both stocks make this many listings together (the server's worth "listings")
TWO_SHOPS_FEW_UNDER = 100_000  #   ... else only under this (owner, 2026-10-15: 100k, was 50k)
MAC_OFF_TWO_UNDER = 200_000  # the Mac not scraping: two shops only under this (owner, 2026-10-16; was: one shop at most)
MAC = "mac"                  # the scrape-only machine: two shops only while it scrapes (owner, 2026-10-15: "yes add the
                             # mac off cap"; else nobody would scrape); the server's "scraping" (a crawl in the last 10 min)
# Three money accounts (owner, 2026-10-16, OWNER_DECISIONS 19): the shop count by all three's mesos together; a buyer
# under ROTATE_UNDER swaps in for the shop with the most mesos (if that one has more than it), a top-18 trade from the
# other buyer first; more shops wanted: the poorest buyer opens one (a top-18 trade first); fewer: the richest shop closes
THREE_NO_SHOP_AT = 1_350_000   # all three at or over this together: no shop
THREE_ONE_SHOP_AT = 450_000    # ... at or over this: one shop + two buyers
THREE_TWO_SHOPS_AT = 150_000   # ... at or over this: two shops + one buyer; under it: three shops
ROTATE_UNDER = 100_000         # a buyer under this swaps in for the richest shop ("lets keep it at 100k for trigger")
TOP18_FRESH_S = 30 * 60        # a top-18 trade this recent still counts (the handover / the new store follows it)
SHOP_HOLD_S = 60 * 60  # a store stays open this long (owner, 2026-10-15: "shop only open for 1 hour"), then the choice
                       # is made again (_hour_decision); buy orders don't wait for it (_serve_as_shop)


def _mesos_of(st):
    """{account: mesos} from the server's worth, or None unless both accounts' mesos are known."""
    accts = (st.get("worth") or {}).get("accounts") or {}
    if not all((accts.get(a) or {}).get("mesos_known") for a in ACCOUNTS):
        return None
    return {a: int(accts[a].get("mesos") or 0) for a in ACCOUNTS}


def active(st):
    """Three accounts: the money accounts that count now, us, the running ones (fresh heartbeat) and the shops (desk2's
    review, 2026-10-17: AMWF scrape-only, no heartbeat, must not stall the other two)."""
    return [a for a in ACCOUNTS if a == account() or running(st, a) or a in shops(st)]


def _mesos_active(st):
    """{account: mesos} of the active accounts (active), or None unless all of theirs are known."""
    accts = (st.get("worth") or {}).get("accounts") or {}
    act = active(st)
    if not all((accts.get(a) or {}).get("mesos_known") for a in act):
        return None
    return {a: int(accts[a].get("mesos") or 0) for a in act}


def target_shops(st):
    """How many shops there should be now (0, 1 or 2), and why; (None, why) when it can't be decided (an account's
    mesos not known)."""
    m = _mesos_of(st)
    if m is None:
        return None, "an account's mesos not known"
    total = sum(m.values())
    if three():   # (owner, 2026-10-16: all three accounts' mesos, their stores' included)
        if total >= THREE_NO_SHOP_AT:
            return 0, f"total mesos {total:,} (at or over {THREE_NO_SHOP_AT:,}): no shop"
        if total >= THREE_ONE_SHOP_AT:
            return 1, f"total mesos {total:,} (at or over {THREE_ONE_SHOP_AT:,}): one shop"
        if total < THREE_TWO_SHOPS_AT:   # (owner: "3rd store no guard"; nobody scraping then is accepted)
            return 3, f"total mesos {total:,} (under {THREE_TWO_SHOPS_AT:,}): three shops"
        # (a 2nd store only with the stock for it, owner 2026-10-16: "2nd store yes": the stocks make ~18 x 2 listings
        # together; not known (the server's worth): one shop, the safe side)
        n = (st.get("worth") or {}).get("listings")
        if n is not None and n >= TWO_SHOPS_LISTINGS:
            return 2, f"total mesos {total:,} (under {THREE_ONE_SHOP_AT:,}), {n} listings: two shops"
        return 1, f"total mesos {total:,} (under {THREE_ONE_SHOP_AT:,}), but {n} listings (under {TWO_SHOPS_LISTINGS}): one shop"
    if total >= NO_SHOP_AT:
        return 0, f"total mesos {total:,} (at or over {NO_SHOP_AT:,}): no shop"
    if total >= TWO_SHOPS_UNDER:
        return 1, f"total mesos {total:,} (under {NO_SHOP_AT:,}): one shop"
    n = (st.get("worth") or {}).get("listings")   # (from each account's last stock record: a buyer's buys since then
    #   aren't in it, so it can be low; then one shop, the safe side)
    if MAC not in (st.get("scraping") or ()):   # (not known: as off)
        if total < MAC_OFF_TWO_UNDER:   # (owner, 2026-10-16: "Allow two stores while the Mac is off, if the total is under
            return 2, (f"total mesos {total:,} (under {MAC_OFF_TWO_UNDER:,}), the Mac not scraping: two shops")  # 200k")
        return 1, f"total mesos {total:,} (under {TWO_SHOPS_UNDER:,}), but the Mac isn't scraping: one shop (at most)"
    if n is not None and n >= TWO_SHOPS_LISTINGS:
        return 2, f"total mesos {total:,} (under {TWO_SHOPS_UNDER:,}), {n} listings: two shops"
    if total < TWO_SHOPS_FEW_UNDER:
        return 2, f"total mesos {total:,} (under {TWO_SHOPS_FEW_UNDER:,}), {n} listings: two shops"
    return 1, (f"total mesos {total:,} (under {TWO_SHOPS_UNDER:,}), but only {n} listings (under {TWO_SHOPS_LISTINGS}) "
               f"and {TWO_SHOPS_FEW_UNDER:,} or more: one shop")


def _fewer(m):
    """The account with fewer mesos (a tie: the first in ACCOUNTS)."""
    return min(ACCOUNTS, key=lambda a: (m[a], ACCOUNTS.index(a)))


def shops(st):
    """The accounts that are shops now (the server's "shops"; an older server: its one "shop")."""
    sh = st.get("shops")
    if sh is None:
        sh = [st["shop"]] if st.get("shop") else []
    return list(sh)


def worth(st):
    """The server's net worth {"accounts", "mesos", "stock_value", "net_worth"}, or None when it can't be decided on:
    an account's mesos not known (desk1: "treat mesos_known false as don't decide"), or no stock value or net worth."""
    w = st.get("worth") or {}
    accts = w.get("accounts") or {}
    if not w.get("net_worth") or not w.get("stock_value") or not all((accts.get(a) or {}).get("mesos_known")
                                                                       for a in ACCOUNTS):
        return None   # (no stock value known yet either: not decided on)
    return w


def shop_since_s(st, who):
    """Seconds since `who` became a shop (the server's shops_at), or None."""
    from datetime import datetime
    try:
        at = datetime.fromisoformat(str((st.get("shops_at") or {})[who]).replace("Z", "+00:00"))
        now = datetime.fromisoformat(str(st["now"]).replace("Z", "+00:00"))
    except (KeyError, TypeError, ValueError):
        return None
    return (now - at).total_seconds()


def partner_holding(st):
    """True if the partner is a shop in its first SHOP_HOLD_S: it gives no swap then."""
    if partner() not in shops(st):
        return False
    since = shop_since_s(st, partner())
    return since is not None and since < SHOP_HOLD_S


def role(st=None):
    """"shop" if this account is a shop now (one of two, maybe), else "buyer"."""
    st = st or state()
    return "shop" if account() in shops(st) else "buyer"


def serves_orders():
    """True if this PC takes the buy orders now: the buyer while the other is the shop, and with no shop both (a race:
    races_orders). (No server answer: False.)"""
    if not dual():
        return True
    st = _last["state"]
    if st is None or time.time() - _last["at"] > 120:   # (kept fresh by the heartbeat thread and before every room)
        return False
    return role(st) == "buyer"


def races_orders():
    """True if both money accounts go for every order, the first there gets it: neither is the shop (owner,
    2026-10-13: "lets actually have the logic to be both go for it. so its a race to see who gets it first. this is
    assuming neither are in shop mode"; was: AMWF only, PRIORITY)."""
    st = _last["state"]
    return RACE[0] or (dual() and st is not None and not shops(st))


def my_swap(st=None):
    """The open swap this account is in, or None."""
    st = st or state()
    sw = st.get("swap")
    return sw if sw and account() in (sw["receiver"], sw["giver"]) else None


def partner_running(st):
    a = (st.get("accounts") or {}).get(partner())
    return a is not None and a.get("age_s") is not None and a["age_s"] <= PARTNER_FRESH_S


def request(reason, order=None, log=print, owner=False):
    """Ask for a swap with us as the receiver (we take the stock and open the store). The open swap (ours, maybe one
    already open), or None: not now (within the hour after the last switch: OWNER_DECISIONS 8; or the partner isn't
    running: alerted, asked again at the next room)."""
    st = state(max_age_s=0)
    sw = my_swap(st)
    if sw:
        return sw
    if not partner_running(st):
        log(f"  {reason}, but {partner()} isn't running (no heartbeat for over {PARTNER_FRESH_S // 60} min): no swap now")
        _alert(f"{account()}: {reason}, but {partner()} isn't running (no heartbeat): no swap, asked again later",
               kind="partner_not_running")
        return None
    got = _post("/api/money/swap", {"account": account(), "giver": partner(), "reason": reason, "order": order,
                                    "owner": owner})
    _last["state"] = None   # (the next look sees it)
    sw = got.get("swap")
    if sw is None:
        log(f"  {reason}, but no swap for {(got.get('cooldown_s') or 0) / 60:.0f} min more: at least an hour between "
            "switches")
        return None
    log(f"  SWAP {sw['id']} asked for: {reason}" + ("" if got.get("created") else " (one was open already)"))
    return sw


def step(sw, name, info=None, status=None, result=None):
    """Post our step. A swap the server has closed meanwhile (the partner failed it, or it expired): SwapFailed, so
    nothing more is done for it (the review, 2026-10-12: a side kept walking and trading for a closed swap)."""
    body = {"swap_id": sw["id"], "account": account(), "step": name}
    if info is not None:
        body["info"] = info
    if status:
        body["status"], body["result"] = status, result or name
    got = _post("/api/money/step", body)["swap"]
    _last["state"] = None
    if got.get("status") != "open" and got.get("status") != status:
        raise SwapFailed(f"swap {sw['id']} was closed ({got.get('status')}: {got.get('result')})")
    return got


def fail(sw, why, log=print):
    """Mark the swap failed (once is enough), alert, and raise SwapFailed."""
    log(f"  SWAP {sw['id']} FAILED: {why}")
    try:
        step(sw, f"failed: {why}"[:200], status="failed", result=why)
    except Exception as e:   # noqa: BLE001
        log(f"  (couldn't tell the server: {e})")
    _alert(f"swap {sw['id']} ({sw['giver']} -> {sw['receiver']}) failed: {why}. Both go on in their roles; the next "
           "swap in an hour at the earliest", kind=f"swap_{sw['id']}_failed")
    raise SwapFailed(why)


def _alert(msg, kind="swap_failed"):
    # (a kind is shown at most every 30 min (alerts.REPEAT_MIN): the warnings have their own, and each swap's failure
    # its own, or one would hide the next: swaps 3-6's failures were never shown, 2026-10-12)
    try:
        import alerts
        alerts.record(kind, msg)
    except Exception:   # noqa: BLE001
        pass


class Late(Exception):
    """The partner didn't get to a step in time (inside a round: that attempt failed)."""


def wait_partner(sw, test, timeout, what, log=print, poll=1.0):
    """Poll the swap until test(swap) is truthy (returns the swap), every `poll` s. The partner failing it: SwapFailed;
    the timeout: Late. A server that doesn't answer is no news until the timeout."""
    side = "giver" if account() == sw["receiver"] else "receiver"
    end = time.time() + timeout
    while True:
        try:
            st = state(max_age_s=0)
        except ServerDown:
            st = None
        if st is not None:
            cur = st.get("swap")
            if cur is None or cur["id"] != sw["id"]:
                last = st.get("last_swap") or {}
                if last.get("id") == sw["id"] and last.get("status") == "failed":
                    why = f"{sw[side]} failed the swap: {last.get('result')}"
                    log(f"  SWAP {sw['id']}: {why}")
                    raise SwapFailed(why)
                if last.get("id") == sw["id"] and test(last):
                    return last
                raise SwapFailed(f"swap {sw['id']} closed while waiting for {what}")
            if test(cur):
                return cur
        if time.time() > end:
            took = f"{timeout / 60:.0f} min" if timeout >= 60 else f"{timeout:.0f} s"
            last_step = (cur or {}).get(side + "_step") if st is not None else "(the server didn't answer)"
            raise Late(f"{sw[side]} didn't get to '{what}' within {took} (its last step: {last_step})")
        time.sleep(poll)


def _other_step(sw):
    return (sw.get("giver_step") if account() == sw["receiver"] else sw.get("receiver_step")) or ""


def round_step(step):
    """(kind, round, attempt) of a round's step: "window k.a" / "placed k.a" / "retry k.a" (attempt a of round k;
    "retry k.a": that attempt failed on the side that posted it), "received k" / "given k" / "given k all" (round k
    done; attempt 0), "received all" ("received", 999, 0); anything else (None, 0, 0)."""
    import re
    m = re.match(r"^(window|placed|retry) (\d+)\.(\d+)$", step or "")
    if m:
        return m.group(1), int(m.group(2)), int(m.group(3))
    if step == "received all":
        return "received", 999, 0
    m = re.match(r"^(received|given) (\d+)( all)?$", step or "")
    return (m.group(1), int(m.group(2)), 0) if m else (None, 0, 0)


def done_round(step, k):
    """True if step says round k (or a later one) is done on that side: "received/given j" with j >= k, or a later
    round's step."""
    kind, j, _ = round_step(step)
    return kind is not None and (j > k or (j == k and kind in ("received", "given")))


def retried(step, k, a):
    """True if step is "retry k.b" with b >= a: the partner gave up attempt a (or a later one) of round k."""
    kind, j, b = round_step(step)
    return kind == "retry" and j == k and b >= a


def _state_once(max_age_s):
    """state() with a single try (a UI poll can't stand still for the retries)."""
    if _last["state"] is None or time.time() - _last["at"] > max_age_s:
        _last["state"], _last["at"] = _get(retry=False), time.time()
    return _last["state"]


def _closed(sw):
    """For trade.accept_request: True once the swap isn't open any more (the partner failed it: stop waiting)."""
    def abort():
        try:
            cur = _state_once(2.0).get("swap")
        except Exception:   # noqa: BLE001
            return False
        return cur is None or cur["id"] != sw["id"]
    return abort


def _partner_retries(sw, k, a):
    """For trade.wait_success: True once the partner has given up attempt a of round k (it cancelled its side)."""
    def abort():
        try:
            cur = _state_once(1.0).get("swap") or {}
        except Exception:   # noqa: BLE001
            return False
        return cur.get("id") == sw["id"] and retried(_other_step(cur), k, a)
    return abort


# ---------- between rooms (room_mover.sweep, on a money account) ----------

def gave_all(sw):
    """True if we're the swap's giver and have given everything (the receiver closes it once it has checked)."""
    return sw["giver"] == account() and (sw.get("giver_step") or "").startswith("given") and         (sw.get("giver_step") or "").endswith("all")


def between_rooms(mesos, log=print):
    """Before each room while scraping and buying: the heartbeat; an open swap with us in it, or a new one when the
    shop policy wants more shops than there are (_policy_buyer). Returns the swap to do now, or None."""
    st = beat("buyer", mesos, TOO_FEW_NOTE if _too_few_lately() else None)
    sw = my_swap(st)
    if sw and not gave_all(sw):
        return sw
    if sw is None and account() in shops(st):
        # (we hold the stock but we're scraping: a store that ended, a swap that failed, or set by hand) -> the store
        log("  we hold the stock (the shop): back to the store")
        raise ShopTime()
    if sw is None:
        return _policy_buyer(st, log)
    return None


TOO_FEW_WAIT_S = 60 * 60   # after our store was given up for too few listings: our own store not asked for this long
TOO_FEW_NOTE = "too few to list"   # (a buyer's heartbeat note meanwhile: three accounts, the others pass it over)


def _too_few_lately():
    return time.time() - _last.get("too_few_at", 0) < TOO_FEW_WAIT_S


def _too_few(st, a):
    """True if account a can't open a store now (its stock made too few listings lately): ours from _last, another's
    from its heartbeat note."""
    if a == account():
        return _too_few_lately()
    return (((st.get("accounts") or {}).get(a) or {}).get("note") or "").startswith(TOO_FEW_NOTE)


def _policy_buyer(st, log):
    """Scraping: target_shops wants more shops than there are -> at once (owner, 2026-10-15: "act at once"). No shop,
    one wanted: a swap, the account with fewer mesos the receiver (it takes the top 18, the other everything else). No
    shop, two wanted: the both_shops swap, the one with more mesos taking the top 18, the other opening its store with
    the next. The partner a shop already, two wanted: we open our store with what we hold (ShopTime). Returns our side of
    a swap made, or None (nothing to do, or not now: a swap open, the partner not running, the hour after a switch)."""
    if three():
        return _policy_three(st, log)
    n, why = target_shops(st)
    cur = shops(st)
    if n is None or n <= len(cur) or st.get("swap") or not partner_running(st):
        return None
    if cur:   # (one shop, two wanted: the partner's; ours opens with our own stock)
        if cur != [partner()]:
            return None
        since = time.time() - _last.get("too_few_at", 0)
        if since < TOO_FEW_WAIT_S:   # (our stock made too few listings lately: not asked again every room; owner,
            if time.time() - _last.get("said_too_few", 0) > 600:   # 2026-10-16, the review's add/remove loop)
                _last["said_too_few"] = time.time()
                log(f"  {why}, but our stock made too few listings {since / 60:.0f} min ago: our store not opened for "
                    f"{(TOO_FEW_WAIT_S - since) / 60:.0f} min more")
            return None
        log(f"  {why}: {partner()} is a shop already, {account()} opens its store too")
        _post("/api/money/shop", {"account": account(), "op": "add", "why": why})
        _last["state"] = None
        _alert(f"{account()}: {why} ({partner()} is one already)", kind="both_shops")
        raise ShopTime()
    if st.get("cooldown_s"):
        if time.time() - _last.get("said_cooldown", 0) > 600:
            _last["said_cooldown"] = time.time()
            log(f"  {why}, but no swap for {st['cooldown_s'] / 60:.0f} min more (an hour between switches)")
        return None
    m = _mesos_of(st)
    low = _fewer(m)
    if n == 1:
        recv, giver, both = low, (ACCOUNTS[1] if low == ACCOUNTS[0] else ACCOUNTS[0]), False
        reason = f"{why}: {recv} (fewer mesos) is the shop, taking the 18 most valuable"
    else:
        giver = low
        recv, both = (ACCOUNTS[1] if low == ACCOUNTS[0] else ACCOUNTS[0]), True
        reason = f"{why}: {recv} (more mesos) takes the 18 most valuable, {giver} opens with the next"
    got = _post("/api/money/swap", {"account": recv, "giver": giver, "both_shops": both, "reason": reason})
    _last["state"] = None
    sw = got.get("swap")
    if sw:
        log(f"  {reason}: swap {sw['id']}")
        _alert(f"{reason}: swap {sw['id']}", kind="shop_policy")
    return sw if sw and account() in (sw["receiver"], sw["giver"]) else None


def _top18_done(st):
    """True if this account's own top-18 trade is done and recent (TOP18_FRESH_S): the handover or its store next."""
    from datetime import datetime
    last = st.get("last_swap") or {}
    if last.get("receiver") != account() or last.get("status") != "done" or \
            (last.get("info") or {}).get("mode") != "top18":
        return False
    try:
        done = datetime.fromisoformat(str(last["done_at"]).replace("Z", "+00:00"))
        now = datetime.fromisoformat(str(st["now"]).replace("Z", "+00:00"))
    except (KeyError, TypeError, ValueError):
        return False
    return (now - done).total_seconds() < TOP18_FRESH_S


def _swap_with(giver, mode, reason, log, then=None):
    """Ask for a swap, this account the receiver, in `mode` ("top18" / "handover"; then: a top-18 trade's next step,
    "store" / "handover:<shop>", kept on the swap so it's done right after even if a mesos reading is missing then):
    ours, or None (not now)."""
    got = _post("/api/money/swap", {"account": account(), "giver": giver, "mode": mode, "reason": reason,
                                    **({"then": then} if then else {})})
    _last["state"] = None
    sw = got.get("swap")
    if sw is None:
        if time.time() - _last.get("said_cooldown", 0) > 600:
            _last["said_cooldown"] = time.time()
            log(f"  {reason}, but " + (f"refused: {got['refused']}" if got.get("refused") else
                                       f"no swap for {(got.get('cooldown_s') or 0) / 60:.0f} min more (an hour between swaps)"))
        return None
    log(f"  {reason}: swap {sw['id']} ({mode})")
    _alert(f"{reason}: swap {sw['id']} ({mode})", kind="shop_policy")
    return sw if account() in (sw["receiver"], sw["giver"]) else None


OPEN_AT_MESOS = 50_000    # three accounts, no shop (owner, 2026-10-17, OWNER_DECISIONS 31): all scrape until a running
                          #   account is at or under this, or had to send a buy order for a deal it couldn't pay for
                          #   (AFFORD_S); it opens the shop (after the top 18 from the others). No item count to open
                          #   (owner: "not when you have 18 to list to sell"; was OPEN_MIN_ITEMS 18, decision 30)
AFFORD_S = 15 * 60        # a buy order sent for a deal we couldn't pay for counts as the trigger this long
PRESHOP_AT_MESOS = 100_000   # three runners, no shop (owner, 2026-10-18, OWNER_DECISIONS 43): the poorest running account at
                             #   or under this is the pre-shop: it takes the top 18 from the others at once (giving back
                             #   the rest), scrapes and buys on, and opens its store at the first free spot it sees on
                             #   entering a room (space_check); at OPEN_AT_MESOS or an unpayable deal (after the buy
                             #   orders) it searches for a spot as before, with no second swap
CLOSE_AT_ITEMS = 12       # a shop closes (back to scraping) when the items for sale across the accounts are this few


def _orders_waiting(accounts):
    """The fresh buy orders (orders.max_age_s) not done yet that the accounts could go for: open, or claimed and on the
    way. Before a no-shop account starts its top-18 chain or opens (owner, 2026-10-18: "if there is a buy order, the
    scraping accounts always go for buy order first"; swap 66 started a minute after Brahma's order 528 for Thrifty).
    None if the server can't be asked (then not decided: waited)."""
    import orders
    import sync_client
    from urllib.parse import quote
    try:
        cfg = sync_client.load_config()
        age, me = f"{orders.max_age_s():.0f}", quote(str(cfg.get("machine") or ""))
        # (race=1 with our machine: claimed ones count too, as long as another machine claimed them; our own orders are
        # never claimed by us)
        return sum(int(sync_client.get(cfg, f"/api/orders/pending?max_age_s={age}&account={quote(a)}&race=1&machine={me}",
                                       timeout=10).get("open") or 0) for a in accounts)
    except Exception:   # noqa: BLE001
        return None


def _short_lately():
    """True if this account sent a buy order for a deal it couldn't pay for in the last AFFORD_S (buyer.for_shop)."""
    return time.time() - _last.get("couldnt_afford_at", 0) <= AFFORD_S


def _open_trigger(st, m):
    """(True, why) if this account should be the shop when there's none (OWNER_DECISIONS 31): its mesos at or under
    OPEN_AT_MESOS, or a buy order sent lately for a deal it couldn't pay for."""
    me = account()
    if m is not None and m.get(me) is not None and m[me] <= OPEN_AT_MESOS:
        return True, f"{m[me]:,} mesos (at most {OPEN_AT_MESOS:,})"
    if _short_lately():
        return True, "it sent a buy order for a deal it couldn't pay for"
    return False, ""


def items_for_sale(st, own=None):
    """The items for sale across the active accounts (OWNER_DECISIONS 30): each one's latest stock record on the server
    (own: our rows instead), counted as the store lists them: a scroll kind once (its stacks merged), an NX item once
    (one of each per store); held NX (trade_items.HOLD_IDS) and items the feed doesn't price don't count. None if it
    can't be read."""
    import sync_client
    import trade_items
    try:
        cfg = sync_client.load_config()
        recs = sync_client.get(cfg, "/api/inventory", timeout=20).get("inventories") or []
        feed = {int(r["item_id"]): r for r in sync_client.get(cfg, "/api/feed", timeout=60)["items"]
                if r.get("item_id") is not None}
    except Exception:   # noqa: BLE001
        return None
    by_machine = {r.get("machine"): r.get("items") or [] for r in recs}
    ids = set()
    for a in active(st):
        rows = own if (a == account() and own is not None) else by_machine.get(machine_of(st, a)) or []
        for r in rows:
            iid = r.get("item_id")
            if iid is None or int(r.get("units") or 0) <= 0:
                continue
            iid = int(iid)
            if iid not in trade_items.HOLD_IDS and float((feed.get(iid) or {}).get("fair") or 0) > 0:
                ids.add(iid)
    return len(ids)


def _shop_rows(hwnd, st):
    """Our rows as the shop holds them now: the store's unsold rows (read now, by store_all_rows) and the inventory part
    of our latest stock record (what isn't in the store). None if the store's list can't be read."""
    import store
    import sync_client
    try:
        rows, a = store.store_all_rows(hwnd)
        if a is None:
            return None
        store.record_store_rows(rows, "store look", lambda *_: None)   # (the sales tracker: read anyway, recorded)
        feed = {int(r["item_id"]): r for r in sync_client.get(sync_client.load_config(), "/api/feed", timeout=60)["items"]
                if r.get("item_id") is not None}
        recs = sync_client.get(sync_client.load_config(), "/api/inventory", timeout=20).get("inventories") or []
    except Exception:   # noqa: BLE001
        return None
    mine = next((r.get("items") or [] for r in recs if r.get("machine") == sync_client.load_config().get("machine")), [])
    listed = [{"where": "store", "item_id": store.item_id_of_row(r["item_name"], r["price"], feed),
               "units": r.get("quantity") or 1} for r in rows if not r.get("sold")]
    _last["store_rows"] = listed   # (the last unsold rows seen: a store gone without our close counts them)
    return [r for r in mine if r.get("where") != "store"] + listed


SWAP_MESOS_MAX = 50_000   # three runners (OWNER_DECISIONS 28): a runner at or under this ...
SWAP_SHOP_SHARE = 0.5     # ... and at or under this share of the shop's mesos starts the chain (it becomes the shop)


def preshop(st):
    """The pre-shop (OWNER_DECISIONS 43) from the server's state, or None: only while it's running (a stopped one doesn't
    hold the others back) and there's no shop."""
    a = (st or {}).get("preshop")
    return a if a and not shops(st) and (a == account() or running(st, a)) else None


def preshop_me():
    """True if we're the pre-shop (the latest state seen: between rooms): each room entered is looked at for a store
    spot first (space_check)."""
    return three() and preshop(_last.get("state")) == account()


def _policy_preshop(st, m, live, log):
    """Three runners, no shop, nobody at OPEN_AT_MESOS nor short (OWNER_DECISIONS 43, owner 2026-10-18: "if you have 100k
    or less in 3 runner situation, you pre-emptively swap the top 18 for rest with the 2 other runners and then any shop
    space you see while you enter a new room, you go for the shop spot instead of scraping"): the poorest running account
    at or under PRESHOP_AT_MESOS becomes the pre-shop, after the buy orders: the top-18 start chain from the others,
    nothing opened by it ("pre"); nobody else running: the pre-shop with what it holds. Its chain failed: tried again
    once the hour between swaps is up. Returns our side of a swap made, or None."""
    me, pre = account(), preshop(st)
    last = st.get("last_swap") or {}
    retry = (pre == me and (last.get("info") or {}).get("pre") and last.get("receiver") == me
             and last.get("status") == "failed" and not st.get("cooldown_s"))
    if pre is not None and not retry:
        return None
    if pre is None:
        cand = [a for a in live if not _too_few(st, a) and m.get(a) is not None and m[a] <= PRESHOP_AT_MESOS]
        if min(cand, key=lambda a: (m[a], ACCOUNTS.index(a)), default=None) != me:
            return None
    givers = [a for a in live if a != me]
    waiting = _orders_waiting(givers or [me])
    if waiting != 0:   # (buy orders first, as every swap: OWNER_DECISIONS 42)
        if time.time() - _last.get("said_orders", 0) > 300:
            _last["said_orders"] = time.time()
            log(f"  pre-shop: {me} would take the top 18, but " + ("the buy orders can't be checked" if waiting is None
                else f"{waiting} buy order(s) wait to be bought") + ": buy orders first")
        return None
    reason = (f"pre-shop: {me} has {m[me]:,} mesos (at most {PRESHOP_AT_MESOS:,}): "
              + (f"takes the top 18 from {' and '.join(givers)}" if givers else "no other runner: with what it holds")
              + ", then the first store spot it sees while scraping" + (" (its last top-18 trade failed: again)"
                                                                        if retry else ""))
    if not givers:
        _post("/api/money/preshop", {"account": me, "op": "set", "why": reason})
        _last["state"] = None
        log(f"  {reason}")
        _alert(reason, kind="shop_policy")
        return None
    got = _post("/api/money/start", {"account": me, "givers": givers, "reason": reason, "pre": True})
    _last["state"] = None
    sw = got.get("swap")
    if not sw:
        log(f"  {reason}, but not now: {got.get('refused') or got}")
        return None
    log(f"  {reason}: from swap {sw['id']}")
    _alert(f"{reason}: from swap {sw['id']}", kind="shop_policy")
    return sw if me in (sw["receiver"], sw["giver"]) else None


def space_check(hwnd, db, room, look, log=print):
    """The pre-shop, in a room just entered (room_crawler.SPACE_CHECK, right after the crawl's look of the room): a free
    store spot in that look -> our store opened there (tests/store_open_live.py with store.ROOM_ONLY: that room's
    spots only), then ShopTime (the store is up: the shop from now). None: no free spot (the room is crawled as
    usual). The spots there all refused: back to the room's entrance, room_crawler.SpaceTried (the room is crawled
    from a fresh look). OWNER_DECISIONS 43."""
    import room_crawler
    import room_mover
    import runpy
    import store
    free, _, _ = store.look_for_space(hwnd, room, db, log, look=look)
    if not free:
        return None
    me = account()
    log(f"  pre-shop: a free store spot in room {room}: going for it instead of scraping")
    store.ROOM_ONLY = (room, look)
    store.MIN_LISTINGS = None   # (any number of listings: the three-account shop, as open_store)
    opened = False
    try:
        opened = bool(runpy.run_path(os.path.join(sr.ROOT, "tests", "store_open_live.py"), run_name="__main__")
                      .get("opened"))
    except SystemExit as e:
        log(f"  store: {e}")
    finally:
        store.ROOM_ONLY, store.MIN_LISTINGS = None, None
        sr.FAST = False
    if opened:
        why = f"pre-shop: our store opened at a free spot seen in channel {sr.CHANNEL} room {room} while scraping"
        _post("/api/money/shop", {"account": me, "op": "add", "why": why})
        _last["state"], _last["opening"] = None, time.time()
        log(f"  {why}: the shop now")
        _alert(f"{me}: {why}", kind="shop_policy")
        raise ShopTime()
    if store.store_all_rows(hwnd)[1] is not None:   # (a store window up but not opened: the store's way, by hand)
        stop(f"the store window is up in room {room} but not opened (see above): check it by hand", log)
    if not room_mover.back_to_room_entrance(hwnd, room, log):
        raise RuntimeError(f"couldn't get back to room {room}'s entrance after its store spots")
    if room in room_mover.JUMP_ROOMS:
        sr.press_key("shift")   # (the arrival jump: the camera up to the crawls' view again)
        time.sleep(1.0)
    raise room_crawler.SpaceTried(room)


def max_shops(st):
    """How many shops may stand (the server's; 1 unless the owner said two: OWNER_DECISIONS 44)."""
    return int((st or {}).get("max_shops") or 1)


def _richer(st, cur, m):
    """The shop with the more mesos of two (a tie: the later in ACCOUNTS)."""
    return max(cur, key=lambda a: (m.get(a) if m.get(a) is not None else -1, ACCOUNTS.index(a)))


def _policy_two_shops(st, cur, runners, m, log):
    """Two shops and a runner (OWNER_DECISIONS 44, owner 2026-10-18: "richer shop closes, swaps top 18 with only runner,
    and only runner takes the shop location of poorer shop"): the runner at most SWAP_MESOS_MAX and at most
    SWAP_SHOP_SHARE of the richer shop's mesos asks for the chain (money_chain with r2_shop: give18 richer shop ->
    runner, its store closed first; then take, the poorer shop's spot to the runner): one shop after, max shops back
    at 1. Both shops must be running (each does its step). Returns our side of a swap made, or None."""
    me = account()
    if not all(running(st, a) for a in cur):
        return None
    richer = _richer(st, cur, m)
    poorer = next(a for a in cur if a != richer)
    cand = [a for a in runners if m[a] <= SWAP_MESOS_MAX and m[a] <= m[richer] * SWAP_SHOP_SHARE]
    r1 = min(cand, key=lambda a: (m[a], ACCOUNTS.index(a))) if cand else None
    if r1 != me:
        return None
    reason = (f"two shops: {me} has {m[me]:,} mesos (at most {SWAP_MESOS_MAX:,} and half of {richer}'s {m[richer]:,}): "
              f"{richer} (the richer shop) closes and gives {me} the top 18, then {me} takes {poorer}'s spot: one shop")
    got = _post("/api/money/chain", {"r1": me, "r2": richer, "shop": poorer, "r2_shop": True, "reason": reason})
    _last["state"] = None
    sw = got.get("swap")
    if not sw:
        if time.time() - _last.get("said_chain", 0) > 600:
            _last["said_chain"] = time.time()
            log(f"  {reason}, but no chain now: {got.get('refused') or got}")
        return None
    log(f"  {reason}: chain from swap {sw['id']}")
    _alert(f"{reason}: chain from swap {sw['id']}", kind="shop_policy")
    return sw if me in (sw["receiver"], sw["giver"]) else None


def _policy_three(st, log):
    """The runner's move with three money accounts (owner, 2026-10-17, OWNER_DECISIONS 28: "An account is a shop at all
    times ... 2 runner 1 shop"), between rooms:
    - no shop: the poorest running account first takes its top 18 from the other running accounts (central_server.
      money_start: one give18 per giver; owner 2026-10-17: "get the 18 top item swap first from all other 2 accounts
      before starting shop"), then opens; no other account running, or that chain failed: it opens with what it holds
      (ShopTime);
    - one shop: when a runner has at most SWAP_SHOP_SHARE of the shop's mesos and at most SWAP_MESOS_MAX, the poorer
      such runner (R1) asks for the chain (central_server.money_chain, OWNER_DECISIONS 45: R1 takes the top 18 of the
      two runners' stock, R2 takes the shop's spot and holds it, R1 takes the top 18 of its and the old shop's stock, R1
      takes R2's spot); only R1 asks. One runner active (the third account stopped or scrape-only): the take alone;
    - two shops (the owner's word, OWNER_DECISIONS 44): when the runner has at most SWAP_MESOS_MAX and at most
      SWAP_SHOP_SHARE of the richer shop's mesos, the chain: the richer shop closes its store and gives the runner the
      top 18 of their two stocks (give18, "r2_shop"), then the runner takes the poorer shop's spot (take): one shop
      after; both shops must be running. (With max shops back at 1, the richer shop also closes at its hour mark:
      _hour_decision.)
    Returns our side of a swap made, or None."""
    if st.get("swap"):
        return None
    cur, me, m = shops(st), account(), _mesos_active(st)
    if m is None:
        return None
    runners = [a for a in active(st) if a not in cur]   # (us and the running ones: a stopped account sits out)
    if not cur:
        # (OWNER_DECISIONS 31, owner 2026-10-17: "if all 3 are scraping then we have 1 set up shop when it hits <= 50k
        # mesos or sent a buy order as it couldn't afford an item. not when you have 18 to list to sell": the accounts at
        # or under OPEN_AT_MESOS, and we if we sent such an order lately; the poorest of them opens)
        live = [a for a in runners if a == me or running(st, a)]
        can = [a for a in live if not _too_few(st, a) and (m[a] <= OPEN_AT_MESOS or (a == me and _short_lately()))]
        poorest = min(can, key=lambda a: (m[a], ACCOUNTS.index(a))) if can else None
        if poorest != me:
            return None if can else _policy_preshop(st, m, live, log)
        waiting = _orders_waiting([a for a in live if a != me] or [me])
        if waiting != 0:   # (buy orders first: the chain, or the opening, waits for them; asked again between rooms)
            if time.time() - _last.get("said_orders", 0) > 300:
                _last["said_orders"] = time.time()
                log(f"  no shop: {me} would set up shop, but " + ("the buy orders can't be checked" if waiting is None
                    else f"{waiting} buy order(s) wait to be bought") + ": buy orders first, the swap after")
            return None
        _, trig = _open_trigger(st, m)
        n = items_for_sale(st)
        givers = [a for a in live if a != me]
        if preshop(st) == me:   # (the pre-shop holds its top 18 already: no second swap, straight to the spot search;
            givers = []          #  owner, 2026-10-18, OWNER_DECISIONS 43)
        last = st.get("last_swap") or {}
        failed = (_last.get("start_chain") is not None and (last.get("info") or {}).get("chain_id") == _last["start_chain"]
                  and last.get("status") == "failed")
        if givers and not failed:
            reason = (f"no shop: {me} ({trig}; {n} items for sale) takes the top 18 from {' and '.join(givers)}, "
                      f"then opens")
            got = _post("/api/money/start", {"account": me, "givers": givers, "reason": reason})
            _last["state"] = None
            sw = got.get("swap")
            if not sw:
                log(f"  {reason}, but not now: {got.get('refused') or got}")
                return None
            _last["start_chain"] = (sw.get("info") or {}).get("chain_id", sw["id"])
            log(f"  {reason}: from swap {sw['id']}")
            _alert(f"{reason}: from swap {sw['id']}", kind="shop_policy")
            return sw if me in (sw["receiver"], sw["giver"]) else None
        _last["start_chain"] = None
        why = ((f"no shop: {me} ({trig}), the pre-shop, holds its top 18: opens one, no second swap ({n} items for "
                f"sale)" if preshop(st) == me else f"no shop: {me} ({trig}) opens one ({n} items for sale)")
               if not givers else "no shop: the top-18 trade before our store failed: we open with what we hold")
        log(f"  {why}: {me}")
        _post("/api/money/shop", {"account": me, "op": "add", "why": why})
        _last["state"] = None
        _last["opening"] = time.time()   # (a fresh opening: shop_loop opens the store)
        _alert(f"{me}: {why}", kind="shop_policy")
        raise ShopTime()
    if len(cur) == 2 and runners:
        return _policy_two_shops(st, cur, runners, m, log)
    if len(cur) != 1 or not runners:
        return None
    shop = cur[0]
    if not running(st, shop):
        return None
    cand = [a for a in runners if m[a] <= m[shop] * SWAP_SHOP_SHARE and m[a] <= SWAP_MESOS_MAX]
    if not cand:
        return None
    r1 = min(cand, key=lambda a: (m[a], ACCOUNTS.index(a)))
    if r1 != me:
        return None
    r2 = next((a for a in runners if a != r1), None)
    reason = (f"{r1} has {m[r1]:,} mesos (at most {SWAP_MESOS_MAX:,} and half of {shop}'s {m[shop]:,}): {r1} becomes "
              f"the shop" + (f" (it takes the top 18 from {r2} and then from {shop} while {r2} holds the spot)" if r2
                             else " (no other runner: the handover alone)"))
    got = _post("/api/money/chain", {"r1": r1, "r2": r2, "shop": shop, "reason": reason})
    _last["state"] = None
    sw = got.get("swap")
    if not sw:
        if time.time() - _last.get("said_chain", 0) > 600:
            _last["said_chain"] = time.time()
            log(f"  {reason}, but no chain now: {got.get('refused') or got}")
        return None
    log(f"  {reason}: chain from swap {sw['id']}")
    _alert(f"{reason}: chain from swap {sw['id']}", kind="shop_policy")
    return sw if me in (sw["receiver"], sw["giver"]) else None


def ask_for_order(order, cost, mesos, log=print):
    """A buy order we can't afford (room_mover._serve_orders): (the swap with it: the shop buys it if still fresh, None)
    or (None, why not: within the hour after the last switch; the partner can't afford it either (its last mesos);
    the partner not running)."""
    if NO_SWAPS:
        return None, "no swaps in orders-only mode"
    st = state(max_age_s=0)
    if partner_holding(st):
        return None, f"{partner()}'s store is in its first hour (no swap then)"
    if st.get("cooldown_s"):
        return None, f"no swap for {st['cooldown_s'] / 60:.0f} min more (an hour between switches)"
    theirs = ((st.get("accounts") or {}).get(partner()) or {}).get("mesos")
    if theirs is not None and theirs < cost:
        return None, f"{partner()} can't afford it either ({theirs:,} mesos)"
    sw = request(f"{account()} can't afford order {order['id']} ({order['item_name']} at {order['price']:,}, cost "
                 f"{cost:,}" + (f", mesos {mesos:,})" if mesos is not None else ")"), order=order, log=log)
    return (sw, None) if sw else (None, "no swap now")


class ShopTime(Exception):
    """This account holds the stock: the runner goes to (or back to) the store."""


BOTH_LOW = "[both low]"        # in the shop's why: both accounts were low, the store opens with any number of listings
BOTH_LOW_FIRST_S = 60 * 60     #   for its first hour (owner, 2026-10-13: "listed even with less than 12 items as shop for
                               #   atleast 1 hour")


def designate_lower(mesos, why, both_low, log=print):
    """Neither account can buy (both buyers, no shop): the one with fewer mesos is made the shop (owner, 2026-10-13: "if
    both fails, one with less meso is now designated as shop"; "you pick the one with less meso, that one is shop. gets
    all the items"); it then takes all the other's stock (run_turn) and opens its store. Our mesos: mesos; the
    partner's: its heartbeat (unknown: us). Raises ShopTime if it's us; returns the account made the shop, or None (a
    shop is set already, a swap is open, or within the hour after the last switch: the stock couldn't move)."""
    st = state(max_age_s=0)
    if shops(st) or st.get("swap"):
        return None
    if target_shops(st)[0] == 0:   # (owner, 2026-10-15: 600k or more together, no shop)
        log(f"  {why}: no shop made ({target_shops(st)[1]})")
        return None
    if st.get("cooldown_s"):
        log(f"  {why}: the shop is picked when the hour after the last switch is over "
            f"({st['cooldown_s'] / 60:.0f} min more)")
        return None
    theirs = ((st.get("accounts") or {}).get(partner()) or {}).get("mesos")
    me_lower = theirs is None or mesos is None or (mesos, account()) <= (theirs, partner())
    shop = account() if me_lower else partner()
    full = f"{why}: {shop} has fewer mesos, made the shop" + (f" {BOTH_LOW}" if both_low else "")
    try:
        _post("/api/money/shop", {"account": shop, "why": full})
    except Exception as e:   # noqa: BLE001  (e.g. a swap opened just now: the next look decides again)
        log(f"  {why}: the shop couldn't be set ({type(e).__name__}: {e})")
        return None
    _last["state"] = None
    log(f"  {full}")
    _alert(full, kind="shop_designated")
    if me_lower:
        raise ShopTime()
    return shop


BOTH_LOW_FIRST_ON = False   # (owner, 2026-10-15 rule cleanup: off)


def _both_low_first_hour(st):
    """True if we were made the shop because both accounts were low, under BOTH_LOW_FIRST_S ago: any number of
    listings. TURNED OFF (owner, 2026-10-15 rule cleanup): always False, the store needs MIN_LISTINGS like any other;
    BOTH_LOW_FIRST_ON True turns it back on."""
    if not BOTH_LOW_FIRST_ON:
        return False
    if account() not in shops(st) or BOTH_LOW not in (st.get("shop_why") or ""):
        return False
    from datetime import datetime
    try:
        at = datetime.fromisoformat(str(st["shop_at"]).replace("Z", "+00:00"))
        now = datetime.fromisoformat(str(st["now"]).replace("Z", "+00:00"))
    except (KeyError, TypeError, ValueError):
        return False
    return (now - at).total_seconds() < BOTH_LOW_FIRST_S


# ---------- getting to the meeting spot ----------

def meet(hwnd, log=print):
    """To the Entrance of channel MEET_CHANNEL and our spot there. True when standing on it (on the ledge for AMWF)."""
    import channel
    import login
    import room_mover
    if not login.ensure_in_game(hwnd, log):   # (disconnected: back in first; the review, 2026-10-12)
        log("  not in the game (and couldn't log back in)")
        return False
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
    # (both spots are on the ground floor: the upper floor's right end is at the same minimap x as AMWF's ledge spot,
    # and from up there the double-click on the partner misses; swap 20, 2026-10-14: AMWF stood up there "at the spot")
    pos = room_mover.find_dot(hwnd)
    if pos is not None and pos[1] != room_mover.GROUND_Y:   # (any of the upper floors, since 2026-11)
        log("  on the Entrance's upper floor: down to the ground floor first")
        if not room_mover.change_floor(hwnd, room_mover.GROUND_Y, log):
            log(f"  couldn't get down to the ground floor; screenshot: {_shot(hwnd, 'meet_floor')}")
            return False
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
    if dot is None or abs(dot[0] - SPOT[account()]) > SPOT_TOL or dot[1] != room_mover.GROUND_Y:
        log(f"  not on our spot ({dot}{'; the upper floor' if dot and dot[1] != room_mover.GROUND_Y else ''}); "
            f"screenshot: {_shot(hwnd, 'meet')}")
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
    """Our stock in the inventory's Use, Deco and Cash tabs (the permit left out): ([{tab, slot, name, item_id, units}],
    [unknown slots])."""
    import store
    inv = {}
    for tab in ("use", "deco", "cash"):
        inv[tab] = store.read_tab(hwnd, tab)   # (it opens the inventory, picks the tab and scrolls it to the top)
    return _stock_from_tabs(inv)


def _stock_from_tabs(inv, tag=None):
    """read_stock's ([items], [unknown]) from {tab: store.read_tab()}; kept as the latest read (_last["stock_read"], with
    tag: the chain whose step it ended; _stock_now reuses it)."""
    import store
    items, unknown = [], []
    names = store.traded_names()
    for tab in ("use", "deco", "cash"):
        got = inv.get(tab) or []
        for s in got:
            iid = names.get(s["name"]) if s["name"] else None
            if iid is None:
                unknown.append(f"{tab} slot {s['slot']}: {s['name'] or s.get('title_ocr') or '?'} ({s['why']})")
            else:
                items.append({"tab": tab, "slot": s["slot"], "name": s["name"], "item_id": iid, "units": s["count"]})
        if len(got) >= store.COLS * store.ROWS - (tab == "cash"):   # (the permit fills one Cash slot)
            # (only the shown page is read: what's below it would be left behind, unseen; the review, 2026-10-12)
            unknown.append(f"{tab}: its first page is full ({len(got)} slots): items further down aren't read")
    _last["stock_read"] = (time.time(), [dict(it) for it in items], list(unknown), tag)
    return items, unknown


STOCK_REUSE_S = 120   # a chain's next step starting this soon after the read that ended our previous step of the same
                      # chain (nothing traded, bought or listed since) takes that read, not another (owner, 2026-10-18:
                      # "they both checked their entire inventory twice ... it seems like that is redundant")


def _stock_now(hwnd, log, chain=None):
    """read_stock, or the read that ended our previous step of this chain (chain: its id) when at most STOCK_REUSE_S
    old."""
    got = _last.get("stock_read")
    if chain is not None and got and got[3] == chain and time.time() - got[0] <= STOCK_REUSE_S:
        log(f"  the stock as read {time.time() - got[0]:.0f} s ago (nothing moved since): not read again")
        return [dict(it) for it in got[1]], list(got[2])
    return read_stock(hwnd, log)


def free_slots(hwnd):
    """{tab: empty slots on its first page} for Use, Deco and Cash."""
    import store
    out = {}
    for tab in ("use", "deco", "cash"):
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


def _held_costs(items):
    """{item_id: cost per unit} of the stock we hold (read_stock's items): each item's own newest buys, as many units as
    we hold (store_policy.lot_costs; owner, 2026-10-14), so a swap passes what those units cost, not the all-time
    average."""
    held = {}
    for it in items:
        if it.get("item_id") is not None:
            held[it["item_id"]] = held.get(it["item_id"], 0) + (it.get("units") or 0)
    try:
        import store_policy
        return store_policy.lot_costs(held)
    except Exception:   # noqa: BLE001
        return _costs()


def _record(hwnd, reason, log, tag=None):
    import store
    inv = {}
    for tab in store.STOCK_TABS:
        inv[tab] = store.read_tab(hwnd, tab)
    store.close_inventory(hwnd)
    _stock_from_tabs(inv, tag)   # (kept: a chain's next step starts from it, _stock_now)
    return store.record_inventory(inv, reason, log=log)


# ---------- the swap plan (owner, 2026-10-14) ----------
# "when we initiate a swap. both desk1 and desk2 assess their entire stock and quantity. and scrolls are stackable. so
# from there the server decides what are the 18 most liquidatble asset in total mesos that it wuold list based on fair*
# total stock, then trade all those to the shop. and shop trade everything else it doesn't need to the scrape buyer."
# Both sides post their whole stock at the meeting spot (info "stock"); the server adds info "plan" = {"receiver_gives",
# "giver_gives", "listings", "made_at", "error"}; each round is ONE trade with both sides' items in the window at once
# ("as long as in a trade both sides simultaneously put their stock in"): up to SLOTS_PER_ROUND of giver_gives from the
# giver and of receiver_gives from the receiver. No plan (an older server, or "error"): the old way, all to the receiver.
PLAN_WAIT_S = 90


def _stock_rows(items):
    """read_stock's items as the server wants them (store.record_inventory's rows)."""
    return [{"where": it["tab"], "slot": it["slot"], "name": it["name"], "item_id": it["item_id"], "units": it["units"],
             "cost_each": it.get("cost_each")} for it in items]   # (the cost rides along: the other side's buy log)


def wait_plan(sw, log=print, timeout=PLAN_WAIT_S):
    """The server's plan for this swap once both stocks are in, or None (its "error": the old way). None in `timeout`
    s: the swap failed (SwapFailed)."""
    try:
        cur = wait_partner(sw, lambda s: (s.get("info") or {}).get("plan"), timeout, "the swap plan", log)
    except Late:   # (the plan comes as soon as both stocks are in: none means the partner never posted its stock;
        #            failed now, before either store is closed; owner, 2026-10-16: was the old way, then 15 min more)
        other = sw["giver"] if account() == sw["receiver"] else sw["receiver"]
        fail(sw, f"{other} posted no stock in {timeout / 60:.0f} min (no swap plan): no store closed", log)
    plan = cur["info"]["plan"]
    if plan.get("error") and (cur.get("info") or {}).get("mode"):   # (top18 / handover: the old way would move all of
        fail(sw, f"no swap plan ({plan['error']}): nothing moved", log)   # a shop's stock; review, 2026-10-16)
    if plan.get("error"):
        log(f"  no swap plan ({plan['error']}): the old way (all the stock to the receiver)")
        return None
    return plan


def rounds_of(gives, takes):
    """[(round k, our batch, their batch)]: both lists cut in SLOTS_PER_ROUND, as many rounds as the longer one needs."""
    n = max(-(-len(gives) // SLOTS_PER_ROUND), -(-len(takes) // SLOTS_PER_ROUND))
    return [(k + 1, gives[k * SLOTS_PER_ROUND:(k + 1) * SLOTS_PER_ROUND], takes[k * SLOTS_PER_ROUND:(k + 1) * SLOTS_PER_ROUND])
            for k in range(n)]


# ---------- as few swaps as possible (owner, 2026-10-16) ----------
# "When there are no stores, the accounts each check their inventory when a swap is triggered, aggregate all stock in
# both accounts. now if the store account has atleast 18 of the top 36 items, then they go and sell it directly ...
# When there is 1 store. Exact same logic, except the store account checks the inventory left while store is open ...
# Then if there is no need for a trade, you should coordinate if you have a spot ... then the non shop account will go
# to that location where your shop is, wait right under you, when you close shop, they open asap and then list their 18
# within top 36 items. if you need to make a trade then do so." Both sides post their stock where they are (_post_stock:
# a shop's store rows too); the server's plan says whether anything moves (central_server.fill_plan; two stores:
# the tiers as before). No trade: no meeting (_give_nothing / _take_over), the new shop under the old store when that's
# on any floor but the top ("everything except the top 3rd floor"; not after a trade, owner). A trade: the meeting as
# before, each side's plan rows found in its inventory by item id (_ours_by_plan).
HANDOVER_WAIT_S = 10 * 60   # the shop keeps its store open this long for the new shop to come under it
_after_refresh = [False]    # (a refresh swap with no trade: the store stays; the hour starts again with the relist check)


def _my_spot():
    """Our open store's spot (store.LAST_SPOT: channel, room, sign_y, dot) if it's where our store stands now, or None."""
    import store
    try:
        spot = json.load(open(store.LAST_SPOT, encoding="utf-8"))
    except (OSError, ValueError):
        return None
    loc = store.store_location()
    return spot if loc and (spot.get("channel"), spot.get("room")) == tuple(loc) else None


def _handover(spot):
    """True if the new shop takes the old one's spot: every floor, the top one too (owner, 2026-10-16: "2B", "always the
    exact previous spot"; was: any floor but the top, store.TOP_FLOORS)."""
    return bool(spot) and spot.get("dot") is not None


def _post_stock(hwnd, sw, log):
    """Our stock posted at once, wherever we are: the inventory's tabs (read_stock), and our open store's listed rows
    (where "store": its list scrolled and read as any store's; each row's item by its name and price), with our store's
    spot when one is open (a handover). Returns our inventory's items."""
    import buyer
    import store
    import store_watch
    info = sw.get("info") or {}
    items, unknown = _stock_now(hwnd, log, info.get("chain_id") if info.get("chain_step", 1) > 1 else None)
    costs = _held_costs(items)
    for it in items:
        it["cost_each"] = costs.get(it["item_id"])
    rows, spot = _stock_rows(items), None
    store.close_inventory(hwnd)   # (the store's list read with nothing over it)
    if store_watch.own_store_open():
        listed, _ = store.store_all_rows(hwnd)
        store.record_store_rows(listed, "closing: swap", log)   # (the sales tracker: the store's last state before it closes)
        feed, held = buyer.feed() or {}, set(_costs())
        for r in listed:
            if not r.get("sold"):
                rows.append({"where": "store", "slot": None, "name": r["item_name"], "units": r["quantity"] or 1,
                             "item_id": store.item_id_of_row(r["item_name"], r["price"], feed, held)})
        spot = _my_spot()
    if unknown:
        log(f"  not identified, not counted: {unknown}")
    n_store = sum(1 for r in rows if r["where"] == "store")
    log(f"  our stock posted: {len(items)} inventory rows" + (f", {n_store} listed in our store" if n_store else "")
        + (f"; our store's spot: channel {spot['channel']} room {spot['room']}" if spot else ""))
    step(sw, "stock", info={"stock": rows, "spot": spot})
    return items, unknown


def _ours_by_plan(plan_rows, items):
    """Our inventory rows (items: read now) for the plan's rows of our side, by item id: the plan was made from the
    stock posted before (our store's rows are back in the inventory since, stacks may have joined). A stackable item:
    every row of it; a piece: one row for each of the plan's."""
    import buyer
    feed = buyer.feed() or {}
    want = {}
    for r in plan_rows or []:
        want[r["item_id"]] = want.get(r["item_id"], 0) + 1
    out = []
    for iid, n in want.items():
        mine = [it for it in items if it["item_id"] == iid]
        out += mine if (feed.get(iid) or {}).get("kind") == "stackable" else mine[:n]
    return out


def _buy_swap_order(hwnd, sw, log):
    """The buy order the receiver couldn't afford (ask_for_order): bought now if still fresh, else reported skipped."""
    import orders
    order, other = sw.get("order"), sw["receiver"]
    if not order:
        return
    if orders.age_s(order) <= orders.max_age_s():
        import room_mover
        log(f"  the order {other} couldn't afford: {order['item_name']} at {order['price']:,} "
            f"(seen {orders.age_s(order):.0f} s ago): buying it")
        sr.FAST = True   # (as every buy order trip: room_mover.serve_orders)
        retry_s = orders.channel_retry_s
        orders.channel_retry_s = lambda: 120.0   # (the receiver waits at the spot: no half hour on one channel)
        try:
            results = room_mover.order_trip(hwnd, [order], log)
        finally:
            sr.FAST = False
            orders.channel_retry_s = retry_s
        orders.report([order], results)
        log(f"  order {order['id']}: {results.get(order['id'])}")
    else:
        orders.report([order], {order["id"]: f"skipped: {orders.age_s(order) / 60:.1f} min old when the shop "
                                              f"could go for it (swap {sw['id']})"})
        log(f"  the order {other} couldn't afford is {orders.age_s(order) / 60:.1f} min old: skipped")


def _close_ours(hwnd, sw, log):
    import store
    for _ in range(2):
        if store.close_store(hwnd):
            return
        log("  the store didn't close: once more")
    fail(sw, "our store won't close", log)


def _give_nothing(hwnd, sw, plan, log):
    """No trade (the new shop holds its 18 of the top 36): our store, if one is open, closed: once the new shop stands
    under it for a handover (it opens there at once), else now (no spot known: the new shop finds its own). A
    both-shops swap keeps our store."""
    import store_watch
    other = sw["receiver"]
    log(f"  the plan: no trade: {other} holds its {len(plan.get('listings') or [])} listings itself")
    came = None
    if store_watch.own_store_open() and not sw.get("both_shops"):
        # (the richer of two shops giving the runner its top 18, OWNER_DECISIONS 44: the runner takes the OTHER shop's
        #  spot, never ours: closed now, no handover wait)
        if _handover(_my_spot()) and not (sw.get("info") or {}).get("r2_closes"):
            log(f"  handover: our store stays open until {other} stands under it")
            try:
                came = (wait_partner(sw, lambda s: (s.get("receiver_step") or "") in ("under the store", "no handover"),
                                     HANDOVER_WAIT_S, "under our store", log, poll=HANDOVER_POLL_S)
                        .get("receiver_step") == "under the store")
            except Late as e:
                came = False
                log(f"  {e}: closing it anyway")
        import store
        posted = []
        if came:   # (a handover: "given" posted the moment our booth is gone, not after close_store's pause and picture;
            #   owner, 2026-10-17: the new shop's gap is when the spot can be lost)
            store.ON_GONE[0] = lambda: (step(sw, "given 0 all", info={"given": [], "receiver_came": came}),
                                        posted.append(1))
        try:
            _close_ours(hwnd, sw, log)
        finally:
            store.ON_GONE[0] = None
        log("  our store closed" + (" (the new shop told the moment our booth was gone)" if posted else ""))
        if posted:
            _buy_swap_order(hwnd, sw, log)
            return []
    # (receiver_came False: the server doesn't make the receiver a shop if the swap then fails; review, 2026-10-16)
    step(sw, "given 0 all", info={"given": [], **({"receiver_came": came} if came is not None else {})})   # (at once: the new shop opens on it; any order bought after)
    _buy_swap_order(hwnd, sw, log)
    return []


HANDOVER_POLL_S = 0.1   # a handover's waits (the old store closed, the new one opened at once): polled this often (0.3
                        # until 2026-10-17: the gap is when the spot can be lost)
                        # (owner, 2026-10-16: the gap between the two stores "takes too long")


def _wait_given(sw, given, log, timeout=5 * 60, poll=1.0):
    """Wait for the giver's "given 0 all" (its store closed first, if one was open) before we close the swap: True, or
    False after `timeout` (logged; we go on)."""
    try:
        wait_partner(sw, given, timeout, "given 0 all", log, poll=poll)
        return True
    except Late as e:
        log(f"  {e}")
        return False


def _open_here(hwnd, log, tries=3, room=None, ready=None, given_at=None):
    """Our store opened where we stand (tests/store_open_live.py with store_here_only.txt: the permit here, then the
    listings): the old shop's character may stand here a moment more, so a few tries a few seconds apart. True if
    opened; False if the game wouldn't take the spot or too few to list (the usual opening follows). A handover passes
    the room (known: not read again) and `ready` (store.ready_permit's inventory left open on the permit: only the
    double-click left)."""
    import runpy
    import store
    store.HANDOVER = {"room": room, "ready": ready, "given_at": given_at} if room is not None else None
    for k in range(tries):
        if k:
            time.sleep(4)
        open(os.path.join(sr.ROOT, "store_here_only.txt"), "w").close()
        store.MIN_LISTINGS = MIN_LISTINGS
        try:
            if runpy.run_path(os.path.join(sr.ROOT, "tests", "store_open_live.py"), run_name="__main__").get("opened"):
                return True
            return False
        except SystemExit as e:
            log(f"  store here: {e}")
            if not str(e).startswith("STOPPED: no store window"):
                return False
        finally:
            store.MIN_LISTINGS = None
            store.HANDOVER = None
    return False


def _take_over(hwnd, sw, plan, log):
    """No trade: we hold our 18 of the top 36 ("they go and sell it directly"). The shop already (an hourly refresh):
    our store stays, the usual relist check next. The other's store open, on a known spot: a handover (we go
    under it; it closes; ours opens there at once). Else our store opened the usual way (a spot searched). The swap
    closed (done) either way: we're the shop."""
    import channel as chan
    import store
    import store_watch
    other, n = sw["giver"], len(plan.get("listings") or [])
    log(f"  the plan: no trade: we hold our {n} listings ourselves")
    given = lambda s: (s.get("giver_step") or "").startswith("given")   # (its store closed, if one was open)
    if store_watch.own_store_open():
        _after_refresh[0] = True
        _wait_given(sw, given, log)
        step(sw, "no trade", status="done", result=f"no trade: {account()} holds its {n} listings; its store stays")
        return []
    cur = state(max_age_s=0).get("swap") or sw
    spot = ((cur.get("info") or {}).get("giver") or {}).get("spot")
    opened = False
    if _handover(spot) and not sw.get("both_shops"):
        log(f"  handover: to {other}'s store (channel {spot['channel']} room {spot['room']}, minimap x {spot['dot'][0]})")
        ok, _ = store.go_to_spot(hwnd, spot, chan.STATE.get("channel"), log)
        if ok:
            # (exactly under the old store, to the pixel, while it still stands: the minimap's x is 16 px a pixel;
            # owner, 2026-10-17: swap 65 stood 11 px right of Thrifty's spot and the game refused it twice)
            try:
                lined, dx = store.align_under_store(hwnd, log)
                log(f"  lined up under its store: {'exact' if lined else 'NOT exact'} (sign dx {dx} px)")
            except Exception as e:   # noqa: BLE001  (the usual way on)
                log(f"  (lining up failed: {type(e).__name__}: {e})")
            try:   # (our stock read now, while the old store still stands: tests/store_open_live.py takes it from
                #   logs/store_preread.json, so after it closes only the permit, the listings and OPEN are left; owner,
                #   2026-10-16: the handover ~40 s faster, "no inventory re-scan")
                pre = {tab: store.read_tab(hwnd, tab) for tab in store.STOCK_TABS}
                with open(os.path.join(sr.ROOT, "logs", "store_preread.json"), "w", encoding="utf-8") as fh:
                    json.dump({"at": time.time(), "inventory": pre}, fh)
            except Exception as e:   # noqa: BLE001  (not read: the opening reads it, as before)
                log(f"  (stock not read before the handover: {type(e).__name__}: {e})")
            ready = None   # (the permit found now and the inventory left open on it: once the old store closes, only the
            try:           #  double-click; owner, 2026-10-16: "two checks of the inventory and inventory permit before
                ready = store.ready_permit(hwnd)   # clicking it")
            except Exception as e:   # noqa: BLE001  (not found now: the opening finds it, as before)
                log(f"  (the permit not readied: {type(e).__name__}: {e})")
            if ready is None:
                store.close_inventory(hwnd)
            step(sw, "under the store")
            if _wait_given(sw, given, log, HANDOVER_WAIT_S + 60, poll=HANDOVER_POLL_S):
                opened = _open_here(hwnd, log, room=spot.get("room"), ready=ready, given_at=time.time())
            elif ready is not None:
                store.close_inventory(hwnd)
            if opened:   # (the old shop's spot is ours now: kept as our store's spot, so our heartbeat note says its floor
                try:     #  (spot_rank) and a later handover from us knows it; 2026-10-16 swap 54: AMWF's note had none)
                    with open(store.LAST_SPOT, "w", encoding="utf-8") as fh:
                        json.dump({**{k: spot.get(k) for k in ("channel", "room", "sign_y", "dot")}, "at": time.time()}, fh)
                except (OSError, TypeError) as e:
                    log(f"  (the spot not saved as ours: {e})")
            log("  handover: " + ("our store is open on its spot" if opened else "the spot didn't take ours: a search"))
        else:
            step(sw, "no handover")
            log("  couldn't get under its store: ours opens the usual way")
    if not opened:
        _wait_given(sw, given, log)
    step(sw, "no trade", status="done",
         result=f"no trade: {account()} holds its {n} listings" + ("; it took the store spot" if opened else ""))
    return []


# ---------- the giver ----------

def _cleanup(hwnd):
    """No trade window or trade box left open (after a failure: the partner's waits end on their own)."""
    try:
        import trade
        trade.cancel(hwnd, lambda *a: None)
    except Exception:   # noqa: BLE001
        pass


def _guarded(fn, hwnd, sw, log):
    """fn(); anything unexpected in it (a bug, the server gone for good) fails THIS swap after closing any trade window,
    instead of leaving the swap open and a window up (swap 8, 2026-10-12: an uncaught timeout)."""
    try:
        return fn()
    except SwapFailed:
        _cleanup(hwnd)
        raise
    except Exception as e:   # noqa: BLE001
        import traceback
        log(traceback.format_exc())
        _cleanup(hwnd)
        fail(sw, f"{type(e).__name__}: {e}", log)


def give(hwnd, sw, log=print):
    """We hold the stock (or we're the other buyer): close the store, buy the order if fresh, meet, trade every stock
    item to the receiver. Returns what was given (we're the buyer then). Raises SwapFailed."""
    _not_second_store()
    beat("swap", None, f"swap {sw['id']}: giving", force=True)
    sr.FORCE_FRONT[0] += 1   # (the game to the front at once during the swap, even with the owner at the PC)
    try:
        given = _guarded(lambda: _give(hwnd, sw, log), hwnd, sw, log)
    finally:
        sr.FORCE_FRONT[0] -= 1
    # (our mesos stay as they were: an item trade moves none. A shop's are its store window's, kept by _store_cash
    # (it once kept a reading from before its store, and a stale low value asked for a swap straight back: the review,
    # 2026-10-12); a buyer's its own readings (swap 53, 2026-10-16: AMWF's forgotten after its top-18 give, and
    # Thrifty's store waited on them))
    return given


def _again(hwnd, posted, moved, log):
    """Our stock at the meeting spot: read again only if it moved since it was posted (posted: _post_stock's (items,
    unknown); moved: a store closed or an order bought on the way). Otherwise the same read (owner, 2026-10-18: "they
    both checked their entire inventory twice. one after they got the swap command ... and another right before the
    swap"; walking to the spot moves no item)."""
    if moved:
        return read_stock(hwnd, log)
    log("  the stock as posted (nothing moved since): not read again")
    return [dict(it) for it in posted[0]], list(posted[1])


def _give(hwnd, sw, log):
    import store
    import store_watch
    me, other = account(), sw["receiver"]
    log(f"=== SWAP {sw['id']}: giving the stock to {other} ({sw.get('reason')})")
    posted = _post_stock(hwnd, sw, log)
    plan = wait_plan(sw, log, WAIT_AT_SPOT_S)
    if plan is not None and not plan.get("trade"):
        return _give_nothing(hwnd, sw, plan, log)
    step(sw, "closing the store")
    moved = bool(sw.get("order"))   # (the inventory changed since it was posted: an order bought, a store closed)
    if store_watch.own_store_open():
        _close_ours(hwnd, sw, log)
        moved = True
    _buy_swap_order(hwnd, sw, log)
    step(sw, "going to the spot")
    _meet_twice(hwnd, sw, log)
    items, unknown = _again(hwnd, posted, moved, log)
    costs = _held_costs(items)
    for it in items:
        it["cost_each"] = costs.get(it["item_id"])
    if plan is not None:
        items = _ours_by_plan(plan.get("giver_gives"), items)
    elif unknown:
        _alert(f"swap {sw['id']}: {me} has items it can't identify, not given: {unknown}", kind="swap_items_unknown")
    tabs = {t: sum(1 for it in items if it["tab"] == t) for t in ("use", "deco", "cash")}
    log(f"  to give: {len(items)} items, {sum(it['units'] for it in items)} units ({tabs})")
    step(sw, "at the spot", info={"manifest": items, "tabs": tabs, "final": True})
    try:
        cur = wait_partner(sw, lambda s: ((s.get("info") or {}).get("receiver") or {}).get("final"), WAIT_AT_SPOT_S,
                           "the meeting spot", log)
    except Late as e:
        fail(sw, str(e), log)
    takes = ((cur.get("info") or {}).get("receiver") or {}).get("mine") or []
    log(f"  the plan: we give {len(items)} items, {other} gives us {len(takes)}")
    given, got, k = [], [], 0
    for k, batch, take in rounds_of(items, takes):
        _give_round(hwnd, sw, k, batch, log, take=take)
        if take:
            _ledger(sw, take, frm=other)   # (what the receiver gave us: ours now, at its cost)
            got += take
        given += batch
        done = k == -(-max(len(items), len(takes)) // SLOTS_PER_ROUND)
        step(sw, f"given {k}" + (" all" if done else ""), info={"given": given, "got": len(got)})
    if not items and not takes:
        step(sw, "given 0 all", info={"given": []})
    store.close_inventory(hwnd)
    log(f"  all given to {other}: {len(given)} items in {k} rounds" + (f"; {len(got)} items from {other}" if got else ""))
    try:
        _record(hwnd, f"swap {sw['id']}: gave everything to {other}", log, tag=(sw.get("info") or {}).get("chain_id"))
    except Exception as e:   # noqa: BLE001
        log(f"  (stock not recorded after giving: {e})")
    # (the receiver closes the swap once it has checked what it got; we're the buyer from now on)
    return given


def _give_round(hwnd, sw, k, batch, log, take=()):
    """Round k: the receiver's request accepted, its PC's confirmation of the window, the batch put in, TRADE, OK,
    "Trade successful". take: the receiver's items in the same window (the plan): we wait for its "placed k.a" and count
    them on its side before TRADE. An attempt that fails on either side is posted as "retry k.a" (the receiver then
    asks again, attempt a+1; the attempt numbers follow its requests); ROUND_ATTEMPTS in all, then the swap fails."""
    import store
    import trade
    me, other = account(), sw["receiver"]
    a = 1
    while True:
        try:
            win = trade.accept_request(hwnd, other, me, WAIT_REQUEST_S if (k, a) == (1, 1) else 180, log,
                                       abort=_closed(sw))

            def confirmed(s):   # (the receiver's PC sees this window: "window k.b" for its attempt b >= ours)
                kind, j, b = round_step(s.get("receiver_step"))
                return j == k and b >= a and kind in ("window", "placed", "retry")
            cur = wait_partner(sw, confirmed, WAIT_CONFIRM_S, f"window {k}.{a}", log)
            kind, _, a = round_step(cur.get("receiver_step"))
            if kind == "retry":
                raise trade.TradeError(f"{other} gave up attempt {a}")
            inv = store.ensure_open(hwnd)
            if inv is None:
                raise trade.TradeError("the inventory won't open")
            if trade.overlaps_window(win, inv):
                raise trade.TradeError("the inventory window is over the trade window")
            for j, it in enumerate(batch):
                if not trade.put_item(hwnd, inv, it["tab"], it["slot"], win, j, log):
                    raise trade.TradeError(f"{it['name']} ({it['tab']} slot {it['slot']}) didn't go in")
            if take:   # (the receiver's items in this window too: its "placed", then counted on its side)
                step(sw, f"placed {k}.{a}", info={"placed": batch})
                cur = wait_partner(sw, lambda s: round_step(s.get("receiver_step"))[0] in ("placed", "retry")
                                   and round_step(s.get("receiver_step"))[1:] >= (k, a), WAIT_PLACED_S,
                                   f"{other}'s items in round {k}", log)
                if round_step(cur.get("receiver_step"))[0] == "retry":
                    raise trade.TradeError(f"{other} gave up attempt {a}")
            win, f = trade.verify_window(hwnd, other, me, partner_side_empty=not take)
            n = len(trade.filled(f, win, "R"))
            if n != len(batch):
                raise trade.TradeError(f"{n} items on our side, {len(batch)} put in")
            m = len(trade.filled(f, win, "L"))
            if take and m != len(take):
                raise trade.TradeError(f"{m} items on {other}'s side, {len(take)} expected")
            time.sleep(SETTLE_S)
            trade.press_trade(hwnd, other, me, log)
            if not take:
                step(sw, f"placed {k}.{a}", info={"placed": batch})
            if not trade.wait_success(hwnd, WAIT_SUCCESS_S, log, abort=_partner_retries(sw, k, a)):
                # (the box missed, or the partner gave up: did the items go anyway? only then did they leave our slots)
                if not _batch_gone(hwnd, batch, log):
                    raise trade.TradeError("no \"Trade successful\"")
                log("    \"Trade successful\" not seen, but the batch has left our inventory: given")
            log("  round %d: gave %s" % (k, ", ".join(f"{it['name']} x{it['units']}" for it in batch) or "nothing")
                + ("; got " + ", ".join(f"{it['name']} x{it['units']}" for it in take) if take else ""))
            return
        except (trade.TradeError, Late) as e:
            _cleanup(hwnd)
            if a >= ROUND_ATTEMPTS:
                fail(sw, f"round {k}: {e} ({ROUND_ATTEMPTS} attempts)", log)
            log(f"  round {k} attempt {a} on our side: {e}: again")
            step(sw, f"retry {k}.{a}")
            a += 1


def _batch_gone(hwnd, batch, log):
    """True if every slot of the batch is empty in our inventory now (the trade went through), False if every one still
    holds its item (it didn't). Some gone, some not: raises (the swap fails; the alert says to check by hand)."""
    import store
    inv = store.ensure_open(hwnd)
    if inv is None:
        return False
    left = []
    for tab in sorted({it["tab"] for it in batch}):
        store.click_tab(hwnd, inv, tab)
        store.tab_to_top(hwnd, inv)
        store.park(hwnd)
        time.sleep(0.3)
        f = sr.grab(hwnd)
        left += [it for it in batch if it["tab"] == tab and store.occupied(f, inv, it["slot"])]
    if left and len(left) < len(batch):
        raise RuntimeError(f"after the trade {len(left)} of the batch's {len(batch)} items are still here: check by hand")
    return not left


# ---------- the receiver ----------

def receive(hwnd, sw, log=print):
    """We'll be the shop: meet the giver, take every stock item it has (rounds of up to 9; each round's items into our
    buy log as soon as they're here), check what arrived, record it. Returns the items received. Raises SwapFailed."""
    _not_second_store()
    beat("swap", None, f"swap {sw['id']}: receiving", force=True)
    sr.FORCE_FRONT[0] += 1   # (the game to the front at once during the swap, even with the owner at the PC)
    try:
        return _guarded(lambda: _receive(hwnd, sw, log), hwnd, sw, log)
    finally:
        sr.FORCE_FRONT[0] -= 1


def _receive(hwnd, sw, log):
    import room_crawler as rc
    import store
    import store_watch
    me, other = account(), sw["giver"]
    log(f"=== SWAP {sw['id']}: taking the stock from {other} ({sw.get('reason')})")
    posted = _post_stock(hwnd, sw, log)
    plan = wait_plan(sw, log, WAIT_AT_SPOT_S)
    if plan is not None and not plan.get("trade"):
        return _take_over(hwnd, sw, plan, log)
    moved = False   # (the inventory changed since it was posted: a store closed)
    if store_watch.own_store_open():   # (a trade: our store closed first; it opens again after, as any store)
        _close_ours(hwnd, sw, log)
        moved = True
    step(sw, "going to the spot")
    _meet_twice(hwnd, sw, log)
    free = free_slots(hwnd)
    before, _ = _again(hwnd, posted, moved, log)   # (what we hold now: what arrived is checked against it at the end)
    held_costs = _held_costs(before)
    for it in before:
        it["cost_each"] = held_costs.get(it["item_id"])
    mine = _ours_by_plan(plan.get("receiver_gives"), before) if plan is not None else []
    store.close_inventory(hwnd)
    step(sw, "at the spot", info={"free": free, "mine": mine, "final": True})
    try:
        cur = wait_partner(sw, lambda s: ((s.get("info") or {}).get("giver") or {}).get("final"), WAIT_AT_SPOT_S,
                           "the meeting spot", log)
    except Late as e:
        fail(sw, str(e), log)
    g = (cur.get("info") or {}).get("giver") or {}
    manifest, tabs = g.get("manifest") or [], g.get("tabs") or {}
    log(f"  the plan: {other} gives us {len(manifest)} items, we give it {len(mine)}")
    short = {t: n for t, n in tabs.items() if n > free.get(t, 0)} if not mine else {}
    if short:
        # (owner, 2026-10-14: "you should not be cancelling a swap because slots free ... just log as a concern ... there
        # are overlapping scrolls so run the swap regardless": swap 19 failed here with use 8 free for 9, two of them
        # scrolls we already held, which stack)
        held = {r["item_id"] for r in before}
        new_slots = {}
        for m in manifest:
            if m.get("item_id") not in held or m.get("tab") != "use":
                new_slots[m.get("tab")] = new_slots.get(m.get("tab"), 0) + 1
        log(f"  CONCERN: {me} has room for {free}, {other} gives {tabs} (new slots, stacking on what we hold: "
            f"{new_slots}): trading anyway")
        _alert(f"swap {sw['id']}: {me} has room for {free}, {other} gives {tabs} (new slots after stacking: {new_slots}): "
               "trading anyway", kind="swap_room_concern")
    log(f"  {other} gives {len(manifest)} items ({tabs}); room here {free}")
    received, gave, k = [], [], 0
    for k, batch, ours in rounds_of(manifest, mine):
        _receive_round(hwnd, sw, k, batch, log, mine=ours)
        _ledger(sw, batch)   # (now: a later round failing leaves these on record; the review, 2026-10-12)
        received += batch
        gave += ours
        step(sw, f"received {k}", info={"received": len(received), "gave": gave})
        try:
            wait_partner(sw, lambda s: done_round(s.get("giver_step"), k), 60, f"given {k}", log)
        except Late as e:
            fail(sw, str(e), log)
    rc.close_character_info(hwnd)
    try:
        rec = _record(hwnd, f"swap {sw['id']}: received from {other}", log, tag=(sw.get("info") or {}).get("chain_id"))
        _check_arrival(sw, before, rec, received, log, gave=gave)
    except Exception as e:   # noqa: BLE001
        log(f"  (stock not recorded or checked after receiving: {e})")
    step(sw, "received all", info={"received": len(received)}, status="done",
         result=f"{other} gave {me} {len(received)} items" + (f", {me} gave {other} {len(gave)}" if gave else ""))
    log(f"  SWAP {sw['id']} done: {len(received)} items from {other}; {me} holds the stock now")
    return received


def _receive_round(hwnd, sw, k, batch, log, mine=()):
    """Round k from our side: REQUEST TRADE (attempt a), our window confirmed to the giver ("window k.a"), our own items
    put in (mine: the plan's receiver_gives for this round; "placed k.a"), the giver's items counted, TRADE, OK,
    "Trade successful". A failed attempt: "retry k.a" and ask again; ROUND_ATTEMPTS in all."""
    import store
    import trade
    me, other = account(), sw["giver"]
    a = 1
    while True:
        try:
            if a > 1:
                st = state(max_age_s=0)
                cur = st.get("swap")
                if cur is None or cur["id"] != sw["id"]:   # (closed meanwhile: why, as wait_partner says it)
                    last = st.get("last_swap") or {}
                    if last.get("id") != sw["id"]:
                        raise SwapFailed(f"swap {sw['id']} closed before round {k} attempt {a}")
                    if last.get("status") == "failed":
                        raise SwapFailed(f"{other} failed the swap: {last.get('result')}")
                    cur = last
                if done_round(_other_step(cur), k):
                    return   # (the giver says the round went through after all: its batch left it; desk2's review R1)
            win = trade.request_trade(hwnd, other, me, ON_SCREEN.get(other), 30.0, log)   # (no point for Brahma yet:
            #   its name tag only)
            step(sw, f"window {k}.{a}")
            if mine:   # (our items in the same window: the plan)
                inv = store.ensure_open(hwnd)
                if inv is None:
                    raise trade.TradeError("the inventory won't open")
                if win is not None and trade.overlaps_window(win, inv):
                    raise trade.TradeError("the inventory window is over the trade window")
                for j, it in enumerate(mine):
                    if not trade.put_item(hwnd, inv, it["tab"], it["slot"], win, j, log):
                        raise trade.TradeError(f"{it['name']} ({it['tab']} slot {it['slot']}) didn't go in")
                step(sw, f"placed {k}.{a}", info={"placed": list(mine)})
            cur = wait_partner(sw, lambda s: s.get("giver_step") == f"placed {k}.{a}" or retried(s.get("giver_step"), k, a)
                               or done_round(s.get("giver_step"), k), WAIT_PLACED_S, f"placed {k}.{a}", log)
            if done_round(cur.get("giver_step"), k):
                _cleanup(hwnd)   # (this window isn't round k's: the giver settled round k as given)
                log(f"    {other} says round {k} went through after all: received")
                return
            if retried(cur.get("giver_step"), k, a):
                raise trade.TradeError(f"{other} gave up attempt {a}")
            win, f = trade.verify_window(hwnd, other, me, my_side_empty=not mine)
            n = len(trade.filled(f, win, "L"))
            if n != len(batch):
                _shot(hwnd, f"count_L_{n}_of_{len(batch)}")
                raise trade.TradeError(f"{n} items on {other}'s side, {len(batch)} expected")
            m = len(trade.filled(f, win, "R"))
            if mine and m != len(mine):
                raise trade.TradeError(f"{m} items on our side, {len(mine)} put in")
            time.sleep(SETTLE_S)
            trade.press_trade(hwnd, other, me, log)
            if not trade.wait_success(hwnd, WAIT_SUCCESS_S, log, abort=_partner_retries(sw, k, a)):
                # (the box missed, or the giver gave up: its verdict, from whether the batch left its inventory)
                # (longer than the giver's own wait for the box, which started before ours: it has decided by then)
                cur = wait_partner(sw, lambda s: done_round(s.get("giver_step"), k) or retried(s.get("giver_step"), k, a),
                                   WAIT_SUCCESS_S + 60, f"given {k}", log)
                if not done_round(cur.get("giver_step"), k):
                    raise trade.TradeError("no \"Trade successful\"")
                log(f"    \"Trade successful\" not seen, but {other} says the batch left it: received")
            log("  round %d: received %s" % (k, ", ".join(f"{it['name']} x{it['units']}" for it in batch) or "nothing")
                + ("; gave " + ", ".join(f"{it['name']} x{it['units']}" for it in mine) if mine else ""))
            return
        except (trade.TradeError, Late) as e:
            _cleanup(hwnd)
            if a >= ROUND_ATTEMPTS:
                fail(sw, f"round {k}: {e} ({ROUND_ATTEMPTS} attempts)", log)
            log(f"  round {k} attempt {a} on our side: {e}: again")
            step(sw, f"retry {k}.{a}")
            a += 1
            time.sleep(3)


def _check_arrival(sw, before, rec, received, log, gave=()):
    """What our inventory gained against what the giver said it gave (units per item), less what we gave it (the
    plan): a difference is alerted (the buy log has the giver's manifest: check it by hand)."""
    was, now, want = {}, {}, {}
    for r in before:
        was[r["item_id"]] = was.get(r["item_id"], 0) + r["units"]
    for r in gave:
        was[r["item_id"]] = was.get(r["item_id"], 0) - r["units"]
    for r in rec["items"]:
        if r.get("item_id") is not None and r.get("where") in ("use", "deco", "cash"):
            now[r["item_id"]] = now.get(r["item_id"], 0) + r["units"]
    for r in received:
        want[r["item_id"]] = want.get(r["item_id"], 0) + r["units"]
    off = {i: (now.get(i, 0) - was.get(i, 0), n) for i, n in want.items() if now.get(i, 0) - was.get(i, 0) != n}
    if off:
        names = {r["item_id"]: r["name"] for r in received}
        what = "; ".join(f"{names[i]}: {got} arrived, {n} given" for i, (got, n) in off.items())
        log(f"  arrival check: {what}")
        _alert(f"swap {sw['id']}: what arrived doesn't match what {sw['giver']} gave: {what} (the buy log has what it "
               "gave: check by hand)", kind="swap_items_mismatch")
    else:
        log(f"  arrival check: every item and unit arrived ({sum(want.values())} units)")


def _ledger(sw, items, frm=None):
    """The received items as "bought" lines in our buy log (via "swap", at their cost): the store lists them
    (store.plan: what the buyer bought) and stock_held counts them. frm: who gave them (default the swap's giver)."""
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
            cost = (it.get("cost_each") or here.get(it["item_id"])
                    or 0.6 * ((feed.get(it["item_id"]) or {}).get("fair") or 0))
            f.write(json.dumps({"at": now, "outcome": "bought", "via": "swap", "swap_id": sw["id"], "from": frm or sw["giver"],
                                "item_id": it["item_id"], "name": it["name"], "units": it["units"],
                                "price_each": round(cost, 2), "cost": round(cost * it["units"])}) + "\n")
    try:
        import store
        store._traded_names.clear()   # (a name two items share is told by what we bought: these count from now;
                                      # White Jeans read as unknown right after swap 10's rounds, 2026-10-13)
    except Exception:   # noqa: BLE001
        pass


# ---------- the shop ----------

STORE_LOOK_S = 15 * 60   # how often the shop looks at its store (still open? its rows) and, in the same look, reads the
                         #   mesos in its store window (owner, 2026-10-17: "i want mesos read and store look to be every
                         #   15min. and dont have two jobs do it all together in one": each look brings the game to the
                         #   front; were every 10 min and every 5 min, apart)
CASH_LOOK_S = STORE_LOOK_S   # (the mesos read: part of the store look; until 2026-10-17 its own, every 300 s; owner, 2026-10-16:
                         #   "lets do 5 mins instead of 2.5 mins": each read brings the game to the front; 2026-10-14:
                         #   "meso update on each account right now its 30 seconds, lets do every 2.5minutes"; first
                         #   "your meso tracker is stale": Thrifty had 226,349, the server said 159,421; read every 10
                         #   min and never below the last reading, so a buy order's spending never showed)
RELIST_EVERY_S = 60 * 60  # owner, 2026-10-13: "at the 1h mark check, if you have more than 4 items sold out (greyed)
RELIST_SOLD = 4           #   then you should relist" (closed and opened again on the same spot, the stock listed anew)
MIN_LISTINGS = 12         # owner, 2026-10-13: "if you can only list in total 12 items or less, then you should go back to
                          #   scrape and buy" (store.MIN_LISTINGS while the runner opens its store)


class TooFew(Exception):
    """The store could list MIN_LISTINGS or fewer: not opened (or closed again); back to scraping and buying."""


def stop(why, log=print):
    """Something outside a swap went wrong for good: alert and stop (Stop)."""
    log(f"  {why}")
    _alert(f"{account()}: {why}; stopping", kind="money_account_stopped")
    raise Stop(why)


def open_store(hwnd, log=print, min_listings=MIN_LISTINGS, listable=None):
    """Our store, opened the usual way (tests/store_open_live.py; a store already open counts). No spot found is never
    the end (owner, 2026-10-13: "you never turn a runner off ... you keep looking for shop location"): the first search
    in the usual order, then search after search again in the same order (store.LATER_* = the first search's: channels 10-20, 1-9; rooms 7-11) until the
    store is up, the heartbeat going between them; returns early, store or not, when a swap names us (we give the
    stock: shop_loop sees it). Any other failure (nothing to list, a listing that doesn't check, an error) twice:
    Raises Stop (those need the owner). min_listings None: any number of listings (both accounts low: the first hour).
    listable: the listings just counted (the caller did: not counted again)."""
    import login
    import runpy
    import store
    import store_watch
    store.prefetch_space_chances()   # (the search's spot chances worked out meanwhile: no standing still for them)
    if min_listings is None:
        log("  both accounts were low: the store opens with any number of listings (its first hour)")
    try:   # (no store window up: the listings counted before any search; not known, the opening decides after its plan)
        n = listable if listable is not None else (
            store.count_listable(hwnd) if store_watch.own_store_state() is None and sr.find_anchor(sr.grab(hwnd)) is None
            else None)
    except Exception as e:   # noqa: BLE001
        n = None
        log(f"  (the listings couldn't be counted first: {type(e).__name__}: {e})")
    if n is not None:
        if min_listings is not None and n <= min_listings:
            raise TooFew(f"the stock makes only {n} listings ({min_listings} or fewer)")
        log(f"  the stock makes {n} listings: looking for a spot")
    searches, other = 0, 0
    while True:
        later = searches > 0
        log("=== opening the store (tests/store_open_live.py)"
            + (f": search {searches + 1} (the same: channels 10-20, 1-9; rooms 7-11)" if later else ""))
        no_spot = False
        if not login.ensure_in_game(hwnd, log):   # (disconnected: back in first)
            log("  not in the game (and couldn't log back in)")
            other += 1
        else:
            store.SEARCH_LATER = later
            store.MIN_LISTINGS = min_listings
            sr.FAST = False   # (the opening glides, at hover speed: owner, 2026-10-17: "the shop open speed is jumpy without
            #   any smooth mouse movements. that can lead to incorrect hovers ... you need to have shop open logic speed of
            #   hovering"; was FAST, owner 2026-10-16 "TOO FUCKING SLOW")
            try:
                if runpy.run_path(os.path.join(sr.ROOT, "tests", "store_open_live.py"), run_name="__main__").get("opened"):
                    return
            except SystemExit as e:
                log(f"  store: {e}")
                if str(e).startswith("STOPPED: too few to list"):
                    raise TooFew(str(e)[len("STOPPED: "):])
                no_spot = str(e).startswith("STOPPED: no store window")
                other += not no_spot
            except Exception as e:   # noqa: BLE001  (e.g. the feed out of reach: tried again)
                log(f"  store: {type(e).__name__}: {e}")
                other += 1
            finally:
                store.SEARCH_LATER = False
                store.MIN_LISTINGS = None
                sr.FAST = False
        if other >= 2:
            stop("the store didn't open (twice, not for want of a spot)", log)
        if no_spot:
            searches += 1
            if searches == 2:
                _alert(f"{account()}: no store spot found in 2 searches; still searching (it never stops for that)",
                       kind="store_searching")
        try:   # (between searches: the heartbeat, and a swap that names us is done now: no store needed to give)
            st = beat("shop", None, f"no store spot yet ({searches} searches): searching again", force=True)
            if my_swap(st):
                log("  a swap names us: giving the stock now, store or not")
                return
        except Exception as e:   # noqa: BLE001  (the server out of reach: search on)
            log(f"  (heartbeat failed: {e})")


def shop_loop(hwnd, log=print):
    """We hold the stock: the store opened (filled and opened if it's only set up or not there), our heartbeat every
    few seconds with the store's mesos, the store looked at every STORE_LOOK_S; returns the swap that makes us the
    giver, or None when the store could list too few (TooFew: the shop given up, back to scraping and buying). Every
    RELIST_EVERY_S (the hour mark): the shop policy decides (_hour_decision): closed (no shop wanted, or two shops
    to one and we have the more mesos), a swap (the partner has fewer mesos: it's the shop next), or another hour
    (then more than RELIST_SOLD rows sold out -> relisted). Made the shop because both accounts were low: any number of listings for the
    first hour (_both_low_first_hour). A buy order for us (the buyer couldn't pay for a deal: buyer.for_shop) that our
    mesos cover: the store closed, the shop given up, None (the order is ours to buy, as a buyer). Raises Stop."""
    import store_watch
    least = lambda: (None if three() or (BOTH_LOW_FIRST_ON and _both_low_first_hour(state(max_age_s=0)))   # (three:
                     else MIN_LISTINGS)   # the store opens with any number of listings, never given up; owner 2026-10-17)
    listed_at = time.time()    # (opened or relisted: the hourly check counts from it)
    if three() and store_watch.own_store_state() != "opened" and time.time() - _last.get("opening", 0) > 10 * 60:
        # (a shop with no store open that isn't a fresh opening, e.g. after the game closed, is no shop: the no-shop rule
        #  decides again, and a new shop always gets the top 18 from the other accounts first; owner, 2026-10-17: "if you
        #  get trigger with low mesos to open shop then you get traded all the items up to top 18 from other 2 accounts")
        why = "no store open: the shop given up, the no-shop rule decides (the top 18 from the others first)"
        give_up_shop(hwnd, why, log, kind="shop_policy", alert=f"{account()}: {why}")
        return None
    _last["opening"] = 0
    _last["relisted"] = False   # (a new shop turn: one relist allowed again, three accounts: _relist_check)
    try:
        if store_watch.own_store_state() != "opened":   # (None, or only set up: nothing for sale; review H2)
            open_store(hwnd, log, least())
            listed_at = time.time()
        else:
            listed_at = _opened_at() or listed_at   # (a restart doesn't put the hourly check off: from the opening)
    except TooFew as e:
        give_up_shop(hwnd, str(e), log)
        return None
    if _after_refresh[0]:   # (a refresh swap with no trade: the hour starts again, after the usual relist check)
        _after_refresh[0] = False
        if not _relist_check(hwnd, log, least):
            return None
        listed_at = time.time()
    log(f"=== {account()} is the shop: store open, waiting for a swap (heartbeat every few seconds)")
    try:   # (the sales tracker: the list as it opens, the first record of this store's listings)
        import store
        _rows, _a = store.store_all_rows(hwnd)
        if _a is not None:
            store.record_store_rows(_rows, "opened", log)
    except Exception as e:   # noqa: BLE001  (never in the store's way)
        log(f"  (store rows not read at the opening: {type(e).__name__}: {e})")
    cash, looked, cash_at = None, 0.0, 0.0   # (the store's mesos read at once: the buyer's swap decision wants them)
    try:   # (our mesos are the store window's from now on: a buyer reading from before it is stale; read before the
        import buyer   # first beat, so the server never gets a None for us: review, 2026-10-16)
        buyer.LAST_MESOS[0], buyer._MESOS_OK[0] = None, False
        cash, cash_at = _store_cash(hwnd, None, log), time.time()
    except Exception:   # noqa: BLE001
        pass
    while True:
        try:
            st = beat("shop", cash, _store_note(), force=True)
        except Exception as e:   # noqa: BLE001  (the server out of reach: keep the store, try again)
            log(f"  (heartbeat failed: {e})")
            time.sleep(10)
            continue
        sw = my_swap(st)
        if sw:
            return sw   # (we give, or we receive: a trade closes our store first, no trade keeps it; _receive)
        try:
            if (not three() or len(shops(st)) >= 2) and _serve_as_shop(hwnd, st, cash, log):   # (three runners: the
                #   shop never chases orders; two shops: the ones handed to it, OWNER_DECISIONS 44)
                listed_at = time.time()
                cash, cash_at = None, 0.0   # (we spent mesos: read afresh, a lower reading taken)
                continue
        except TooFew:
            return None
        if account() not in shops(st):
            stop(f"the server says {st.get('shop')} is the shop now, but our store is open", log)
        if time.time() - looked > STORE_LOOK_S or time.time() - listed_at >= RELIST_EVERY_S:   # (the hour mark on time)
            looked = time.time()
            import chat_box
            chat_box.keep_minimized(hwnd, log)   # (owner, 2026-10-13: the chat box always minimized)
            a = sr.find_anchor(sr.grab(hwnd))
            if time.time() - cash_at > CASH_LOOK_S - 60:   # (the mesos in the same look: one trip to the game)
                cash_at = time.time()
                try:
                    cash = _store_cash(hwnd, cash, log, a)
                except Exception:   # noqa: BLE001
                    pass
            standing = store_watch.still_own_store(hwnd, a) if three() else True
            if three() and standing and len(shops(st)) <= 1:
                pass   # (the only shop keeps its spot whatever the items for sale, owner 2026-10-17, OWNER_DECISIONS 37:
                #   "remove the 12-or-fewer close ... when there is only 1 spot"; its rows aren't read for the count: no
                #   scrolling through the store)
            elif three():   # (OWNER_DECISIONS 30: "if there is already a shop then you close it if theres 12 items or less")
                if standing:
                    own = _shop_rows(hwnd, st)   # (the store's unsold rows read now, our inventory's from the record)
                else:   # (sold out and closed by the game, or a disconnect: the unsold rows seen last are back in hand)
                    own = [r for r in _own_record_rows() if r.get("where") != "store"] + (_last.get("store_rows") or [])
                n = items_for_sale(st, own=own)
                # (a store standing closes at CLOSE_AT_ITEMS or fewer; one gone: the shop given up, the no-shop rule
                #  decides, so a new shop gets the top 18 from the others first, OWNER_DECISIONS 31)
                if (n is not None and n <= CLOSE_AT_ITEMS) or not standing:
                    why = (f"only {n} items for sale across the accounts ({CLOSE_AT_ITEMS} or fewer): all scrape"
                           if n is not None and n <= CLOSE_AT_ITEMS
                           else "our store is gone: the shop given up, the no-shop rule decides (the top 18 from the "
                                "others first)")
                    give_up_shop(hwnd, why, log, kind="shop_policy", alert=f"{account()}: {why}", mesos=cash)
                    return None
            if not store_watch.still_own_store(hwnd, a):   # (it looks again itself: a cursor over CLOSE once fooled one)
                log("  our store is gone (disconnected?): opening it again")
                try:
                    open_store(hwnd, log, least())
                except TooFew as e:
                    give_up_shop(hwnd, str(e), log)
                    return None
                listed_at = time.time()
            elif time.time() - listed_at >= RELIST_EVERY_S:
                listed_at = time.time()
                try:
                    cash = _store_cash(hwnd, cash, log, a)
                    st = beat("shop", cash, _store_note(), force=True)   # (the decision on fresh mesos)
                except Exception:   # noqa: BLE001
                    pass
                if my_swap(st):   # (a swap naming us came in meanwhile: that first, not a close under it; review)
                    listed_at = time.time() - RELIST_EVERY_S + 5 * 60
                    continue
                act, why = _hour_decision(st)
                undecided = act is None and ((_mesos_active(st) if three() else target_shops(st)[0]) is None)   # (an
                #   account's mesos not known: again in 5 min, not an hour later; review, 2026-10-16)
                log(f"  hourly check: {why}")
                if act == "close":
                    give_up_shop(hwnd, f"hourly check: {why}", log, kind="shop_policy",
                                 alert=f"back to scraping and buying with {cash} mesos", mesos=cash)
                    return None
                if act == "swap":
                    got = _post("/api/money/swap", {"account": partner(), "giver": account(), "reason": f"hourly check: {why}"})
                    _last["state"] = None
                    if got.get("swap"):
                        log(f"  swap {got['swap']['id']} asked for: {partner()} takes the 18 most valuable")
                        continue   # (the next beat sees it: we give)
                    log(f"  no swap now ({(got.get('cooldown_s') or 0) / 60:.0f} min to the hour after the last switch): "
                        "asked again in 5 min")
                    listed_at = time.time() - RELIST_EVERY_S + 5 * 60
                    looked = 0.0
                    continue
                if act == "refresh":   # (we stay the shop: we take the top 18 of both stocks again, then relist)
                    got = _post("/api/money/swap", {"account": account(), "giver": partner(),
                                                    "reason": f"hourly check: {why}"})
                    _last["state"] = None
                    if got.get("swap"):
                        log(f"  refresh swap {got['swap']['id']} asked for: {account()} takes the 18 most valuable "
                            "again, then relists")
                        continue   # (the next beat sees it: our store closed, we receive, the store opened anew)
                    log(f"  no refresh swap now ({(got.get('cooldown_s') or 0) / 60:.0f} min to the hour after the last "
                        "switch): the usual relist check instead")
                import client_refresh
                if three():   # (OWNER_DECISIONS 28: no restart while the shop: once a runner and no swap open)
                    pass
                elif client_refresh.due() and _refresh_handover(log):
                    # (owner, 2026-10-16: "if an account is to be logged off for the 12 hours, then they must have a
                    # shop swap first if they are in a shop to retain the shop position": a buyer takes our spot first;
                    # we restart later, as a buyer, between rooms. Looked at again in REFRESH_SWAP_WAIT_S)
                    listed_at = time.time() - RELIST_EVERY_S + REFRESH_SWAP_WAIT_S
                    continue
                if client_refresh.due() and not three():
                    # (every 12 h of the game client, owner 2026-10-15: "at its next hourly check": the store closed,
                    # the client restarted; GameRestarted -> the next turn opens the store again, as the shop; with
                    # three accounts only when no buyer took our spot first: _refresh_handover)
                    import store
                    if store_watch.own_store_open() and not store.close_store(hwnd):
                        log("  the game client is due its 12-hour restart, but the store didn't close: next hour")
                    else:
                        log(f"  the game client has run {client_refresh.age_h():.1f} h: store closed, restarting it")
                        client_refresh.refresh(log)   # (returns only if it couldn't: alerted)
                        raise Stop("the 12-hour client restart couldn't be done after closing the store (alerted)")
                if not _relist_check(hwnd, log, least):
                    return None
                listed_at = time.time() - (RELIST_EVERY_S - 5 * 60 if undecided else 0)
        time.sleep(3)


def _own_record_rows():
    """Our latest stock record's rows on the server ([] if it can't be read)."""
    import sync_client
    try:
        recs = sync_client.get(sync_client.load_config(), "/api/inventory", timeout=20).get("inventories") or []
    except Exception:   # noqa: BLE001
        return []
    me = sync_client.load_config().get("machine")
    return next((r.get("items") or [] for r in recs if r.get("machine") == me), [])


def _store_cash(hwnd, last, log, a=None):
    """Our store window's mesos (store_watch.read_cash: two looks alike, never below the last), also kept as our mesos
    (buyer.set_mesos "confirmed", as give_up_shop does): known_mesos sends it, and a shop that gives keeps it."""
    import buyer
    import store_watch
    cash = store_watch.read_cash(hwnd, sr.find_anchor(sr.grab(hwnd)) or a, last, log)
    if cash is not None:
        buyer.set_mesos(int(cash), "confirmed")
    return cash


def _relist_check(hwnd, log, least):
    """The hour mark's relist check: more than RELIST_SOLD rows sold out -> closed and opened again on the same spot.
    False if the store then had too few to list (the shop given up).
    Three accounts (owner, 2026-10-17: "we don't end up in a situation where we try to relist but say have less than 12
    items or some other logic that kicks you out of the shop ... make sure we don't lose shop spots"): a relist closes
    the store, and a store that doesn't open again loses the spot (new stock comes in swaps, which list it anyway). So
    at most once per shop turn (_last["relisted"]: a swap or a restart starts a new turn), with any number of listings:
    never given up for too few (least None)."""
    sold = sold_out_rows(hwnd, log)
    if three() and sold is not None and sold > RELIST_SOLD:
        if _last.get("relisted"):
            log(f"  hourly check: {sold} rows sold out, but this shop turn has relisted once already: kept as it is "
                "(the spot kept)")
            return True
        _last["relisted"] = True
        log(f"  {sold} rows sold out (over {RELIST_SOLD}): relisting, once this shop turn (closed and opened again "
            "here, any number of listings)")
        _mark_reprice()
        try:
            open_store(hwnd, log, None)
        except TooFew as e:   # (least None: shouldn't happen; the store given up only if it really can't open)
            give_up_shop(hwnd, str(e), log)
            return False
        return True
    if sold is not None and sold > RELIST_SOLD:
        log(f"  {sold} rows sold out (over {RELIST_SOLD}): relisting (closed and opened again here)")
        _mark_reprice()
        try:
            open_store(hwnd, log, least())
        except TooFew as e:
            give_up_shop(hwnd, str(e), log)
            return False
    elif sold is not None:
        log(f"  hourly check: {sold} rows sold out ({RELIST_SOLD} or fewer): kept as it is")
    return True


def _hour_decision(st):
    """The shop at its hour mark (SHOP_HOLD_S after its store opened; owner, 2026-10-15: "shop only open for 1 hour.
    after that 1 hour, another account is chosen for shop"): ("close", why) -> back to scraping and buying;
    ("swap", why) -> the partner (fewer mesos) is the shop next: a swap, we give; (None, why) -> we stay the shop for
    another hour (fewer mesos ourselves, two shops still wanted, or not decidable now)."""
    if three():   # (OWNER_DECISIONS 28; owner, 2026-10-17: "there should only be shop closing if it is a swap nothing
        #   else": the hour mark never closes a store, whatever the shops and mesos)
        cur = shops(st)
        if len(cur) >= 2 and max_shops(st) < 2:   # (OWNER_DECISIONS 44: two shops with max shops 1: the richer closes)
            m = _mesos_active(st) or {}
            if any(m.get(a) is None for a in cur):
                return None, "two shops, max shops 1: a shop's mesos not known yet"
            if _richer(st, cur, m) == account():
                return "close", (f"two shops, max shops 1: we're the richer shop ({m[account()]:,} vs "
                                 + ", ".join(f"{a} {m[a]:,}" for a in cur if a != account()) + "): back to scraping")
            return None, "two shops, max shops 1: the richer shop closes at its hour, not us"
        return None, (f"one shop at all times: a store closes only in a swap ({len(cur)} open"
                      + (", max shops 2" if max_shops(st) >= 2 else "") + ")")
    n, why = target_shops(st)   # (the two-account rules, as before)
    if n is None:
        return None, why
    if n == 0:
        return "close", why
    m = _mesos_of(st)
    if len(shops(st)) >= 2:
        if n >= 2:
            return None, why
        if (m[account()], account() != ACCOUNTS[0]) >= (m[partner()], partner() != ACCOUNTS[0]):
            return "close", f"{why}: we have the more mesos ({m[account()]:,} vs {m[partner()]:,})"
        return None, f"{why}: {partner()} has the more mesos, it goes back to buying"
    if _fewer(m) == partner() and partner_running(st):
        return "swap", f"{why}: {partner()} has fewer mesos ({m[partner()]:,} vs {m[account()]:,}): it's the shop next"
    if partner_running(st):   # (owner, 2026-10-15: stay, but the top 18 of both stocks again and relisted: a refresh swap)
        return "refresh", (f"{why}: we still have fewer mesos ({m[account()]:,} vs {m[partner()]:,}): the shop another "
                           f"hour, with the top 18 again (a refresh swap) and relisted")
    return None, f"{why}: we still have fewer mesos ({m[account()]:,} vs {m[partner()]:,}): the shop another hour"


REFRESH_SWAP_WAIT_S = 30 * 60   # a shop due its 12-hour restart waits this long for the handover it asked for


def _refresh_handover(log):
    """A shop due its 12-hour client restart (owner, 2026-10-16: "they must have a shop swap first if they are in a shop
    to retain the shop position"): a buyer takes our store spot before we close. Two buyers running: the poorer one
    gets the top 18 of the buyers' stock from the other first (mode top18, then the handover with us); one: the
    handover straight away. Asked without the hour between swaps (it's the owner's rule; else the spot is lost).
    True while that's on its way (asked now, or asked under REFRESH_SWAP_WAIT_S ago); False: no buyer, three accounts
    off, or nothing came of it in time (then the store closes and the client restarts as before)."""
    if not three():
        return False
    asked = _last.get("refresh_swap_at", 0)
    if asked:
        if time.time() - asked < REFRESH_SWAP_WAIT_S:
            return True
        log("  no buyer took our spot in time: the store closes and the client restarts as before")
        _last["refresh_swap_at"] = 0
        return False
    st = state(max_age_s=0)
    if st.get("swap"):
        return False
    me, cur = account(), shops(st)
    m = _mesos_of(st) or {}
    buyers = sorted((a for a in ACCOUNTS if a not in cur and a != me and running(st, a)),
                    key=lambda a: (m.get(a, 0), ACCOUNTS.index(a)))
    if not buyers:
        return False
    why = f"{me}'s game client is due its 12-hour restart: a buyer keeps its store spot"
    if len(buyers) >= 2:
        body = {"account": buyers[0], "giver": buyers[1], "mode": "top18", "then": f"handover:{me}",
                "reason": f"{why}: {buyers[0]} (the poorer buyer) takes the top 18 from {buyers[1]}, then our spot"}
    else:
        body = {"account": buyers[0], "giver": me, "mode": "handover", "reason": f"{why}: {buyers[0]} takes it"}
    got = _post("/api/money/swap", {**body, "owner": True})
    _last["state"] = None
    sw = got.get("swap")
    if not sw:
        log(f"  {why}, but no swap now: the store closes and the client restarts as before")
        return False
    _last["refresh_swap_at"] = time.time()
    log(f"  {body['reason']}: swap {sw['id']} ({body['mode']})")
    _alert(f"{body['reason']}: swap {sw['id']}", kind="shop_policy")
    return True


def _store_note():
    """The shop's heartbeat note: "store open: channel C room R [floor F]" (the other accounts read where our store
    stands; the floor, from the spot it opened on, ranks it for a handover: spot_rank)."""
    import store
    loc = store.store_location()
    if not loc:
        return "store open"
    floor = None
    try:
        with open(store.LAST_SPOT, encoding="utf-8") as fh:
            sp = json.load(fh)
        if (sp.get("channel"), sp.get("room")) == tuple(loc):
            if sp.get("dot"):   # (the dot on the room's minimap: its floor)
                import room_mover
                floor = room_mover.floor_of(loc[1], sp["dot"])
            if floor is None and sp.get("sign_y") is not None:   # (else the sign height: the nearest floor's, within
                y = min(store.FLOOR_NAME, key=lambda f: abs(f - sp["sign_y"]))   # store.BAND_TOL; the name tag's
                floor = store.FLOOR_NAME[y] if abs(y - sp["sign_y"]) <= store.BAND_TOL else None   # y is not exact)
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return f"store open: channel {loc[0]} room {loc[1]}" + (f" floor {floor}" if floor else "")


SPOT_TIERS = {"rock": 1, "bottom": 2, "middle": 2, "ground": 2, "second": 2}   # anything else (the top floors, not
# known): 3. Owner, 2026-10-16 (a room 8 picture): "right next to the portal the 2 spots there. Those are highest
# priority. Then within the first two levels is second priority. Then rest is all other spaces including 3rd level"


def spot_rank(st, a):
    """How valuable account a's store spot is, for picking the shop a buyer takes over (owner, 2026-10-16: "if you
    have two shops within same shop spot circle, then you prioritize a smaller room more ... and if it is same circle
    and room, then you pick the lower channel"): (tier, room, channel), lower = more valuable; its heartbeat note."""
    import re
    note = ((st.get("accounts") or {}).get(a) or {}).get("note") or ""
    m = re.search(r"channel (\d+) room (\d+)(?: floor (\w+))?", note)
    if not m:
        return (9, 99, 99)
    return (SPOT_TIERS.get(m.group(3), 3), int(m.group(2)), int(m.group(1)))


def partner_store(st):
    """(channel, room) of the partner's store while it's a shop (its heartbeat note), or None."""
    got = other_stores(st)
    return got[0] if got else None


def other_stores(st):
    """[(channel, room)] of the other accounts' stores while they're shops (their heartbeat notes)."""
    import re
    out = []
    for a in others():
        if a not in shops(st):
            continue
        m = re.search(r"channel (\d+) room (\d+)", ((st.get("accounts") or {}).get(a) or {}).get("note") or "")
        if m:
            out.append((int(m.group(1)), int(m.group(2))))
    return out


REOPEN_MIN = 18   # owner, 2026-10-14: the shop that closed for a buy order opens again "as long as there is 18 items
                  #   for sale"; fewer: back to scraping and buying


def _serve_as_shop(hwnd, st, cash, log):
    """A shop and buy orders (owner, 2026-10-15: "always a path for all accounts who can go get it in a prompt time ...
    we will do everything to try to get it"): orders handed to us (for_account: the other account couldn't pay) or the
    other account not running -> ours at once; two shops -> the one with more mesos; else (a lone shop: the scraper
    first; two shops: the richer first) after BACKUP_AFTER_S unclaimed we go too. Only what our store's mesos cover:
    the rest is handed back (pass_on). Was (2026-10-14, two shops only):
    Both accounts shops, buy orders waiting: the one with more mesos closes its store, buys them and opens it again
    (owner, 2026-10-14: "when both are in shop mode, both accounts can be called for buy order. And the one that closes
    shop and gets the buy order is the one with more mesos. And so would close shop, buy the buy order, then open shop
    again as long as there is 18 items for sale. So yes this does go against the earlier min 1 h logic. but i also
    don't want to miss any buy orders."). True if it did (the store opened again, or the shop given up: fewer than
    REOPEN_MIN listings)."""
    if time.time() - _orders_looked2[0] < ORDER_LOOK_S:
        return False
    _orders_looked2[0] = time.time()
    two = len(shops(st)) >= 2
    accts = st.get("accounts") or {}
    other = partner() if not three() else next((a for a in shops(st) if a != account()), partner())
    theirs = (accts.get(other) or {}).get("mesos")
    import orders
    import sync_client
    from urllib.parse import quote
    cfg = sync_client.load_config()
    age = f"max_age_s={orders.max_age_s():.0f}"
    try:   # (orders handed to us: the other account couldn't pay, or our own deal for us: buyer.for_shop / pass_on)
        for_us = sync_client.get(cfg, f"/api/orders/pending?for={quote(account())}&{age}", timeout=10).get("orders") or []
    except Exception:   # noqa: BLE001
        return False
    if three():   # (three accounts, two shops: only the orders handed to us (order_to: the richer shop when no runner
        #   can go), no racing or backing up; OWNER_DECISIONS 44)
        if not for_us:
            return False
        two = False
        ours = True
    elif two:   # (two shops: of those whose mesos cover it, the one with FEWER mesos goes first, the other backs it up
        #   after BACKUP_AFTER_S; owner, 2026-10-15. What our store's mesos don't cover is handed on below, the store
        #   left open: a shop never closes for an order it can't pay. Was: the one with more mesos)
        we_fewer = (theirs is not None and cash is not None   # (the partner's mesos not read: not decided on a guess)
                    and (cash, ACCOUNTS.index(account())) < (theirs, ACCOUNTS.index(other)))
        ours = bool(for_us) or (cash is not None and (we_fewer or not running(st, other)))
    else:     # (a lone shop, owner 2026-10-15: "always a path for all accounts who can go get it": the scraper first; ours
        ours = bool(for_us) or not any(running(st, a) for a in others() if a not in shops(st))   # when handed to us
        #   or no scraper is running)
    # (not ours: two shops count the orders the partner claimed too (raced after BACKUP_AFTER_S); a lone shop only the
    #   orders nobody has claimed: claimed, the scraper is on its way (76% within 15 s, the rest after 12 min or more))
    race = f"&race=1&machine={quote(str(cfg.get('machine') or ''))}" if two and not ours else ""
    try:
        n = int(sync_client.get(cfg, f"/api/orders/pending?{age}&account={quote(account())}{race}",
                                timeout=10).get("open") or 0)
    except Exception:   # noqa: BLE001
        return False
    if not n or (two and not ours and _partner_moving(st, other)):
        _backup["since"] = None
        return False
    if not ours:   # (owner, 2026-10-14: "if there is a buy order and the designated buy account doesnt move within 15
        #   seconds, the other account automatically moves for it too"; a lone shop too since 2026-10-15)
        if _backup["since"] is None:
            _backup["since"] = time.time()
        if time.time() - _backup["since"] < BACKUP_AFTER_S:
            return False
    _backup["since"] = None
    if cash is None:   # (our store's mesos not read yet: can't tell what we can pay for; the next look)
        return False
    import buyer
    import room_mover
    import store
    # Claimed before the store closes (desk1, 2026-10-15: never close the store for an order we can't pay): what our
    # store's mesos don't cover goes back to the other account (or "neither can afford"), the rest we go and buy
    global NO_SWAPS
    saved = NO_SWAPS
    NO_SWAPS, orders.FORCE_SERVE[0], RACE[0] = True, True, two and not ours
    try:
        batch = orders.claim()
    finally:
        orders.FORCE_SERVE[0], RACE[0] = False, False
        NO_SWAPS = saved
    if not batch:
        return False
    _go, cant, _rest = room_mover.split_affordable(batch, cash)   # (partial buys, 2026-10-15: whole bundles; the trip
    batch = [o for o in batch if o not in cant]                   #   cuts and hands on the rest itself: _serve_orders)
    if cant:
        log(f"  {len(cant)} buy order(s) cost more than our store's {cash:,} mesos: handed on")
        buyer.set_mesos(cash, "confirmed")   # (pass_on's note gives our store's mesos)
        try:
            room_mover.pass_on(hwnd, cant, log)
        except ShopTime:   # (no: we're a shop already)
            pass
    if not batch:
        return False
    buyer.set_mesos(cash, "confirmed")   # (the trip's own checks go by our store's reading)
    why = ("handed to us" if for_us else f"{other} isn't running" if not running(st, other)
           else "we have fewer mesos" if two and ours
           else f"{other} (the one to buy them) hasn't moved for {BACKUP_AFTER_S} s: we go for them too (the first "
                "there gets them)")
    log(f"  {len(batch)} buy order(s) for us ({why}; {cash:,} mesos): closing our store to buy, then opening it again")
    try:   # (the heartbeat note during the trip: the store closed, not "store open: channel C room R"; the background
        beat("shop", cash, "store closed: buying a buy order", force=True)   # heartbeat repeats the latest; owner,
    except Exception:   # noqa: BLE001                                     #   2026-10-14)
        pass
    # (the game in front first, and the store checked gone after: 2026-10-14 22:19 the Claude window covered the game,
    # close_store saw no store window and said "closed", and Thrifty tried to walk with its store open: stuck on room
    # 10's middle floor for its orders 389 and 390)
    import store_watch
    sr.bring_to_front(hwnd)
    time.sleep(0.3)
    if not store.close_store(hwnd) or store_watch.own_store_state() is not None:
        log("  our store didn't close: the orders claimed go back to the other account")
        try:
            room_mover.pass_on(hwnd, batch, log)   # (claimed by us: not left stuck)
        except ShopTime:
            pass
        try:
            beat("shop", cash, _store_note(), force=True)   # (still open: the note back to where it stands)
        except Exception:   # noqa: BLE001
            pass
        return False
    saved = NO_SWAPS
    NO_SWAPS, orders.FORCE_SERVE[0], RACE[0] = True, True, two and not ours
    try:
        orders.start_polling()
        orders._state["open"] = n
        room_mover.serve_orders(hwnd, log, first=batch)
    finally:
        NO_SWAPS, orders.FORCE_SERVE[0], RACE[0] = saved, False, False
    try:
        listable = store.count_listable(hwnd)
    except Exception as e:   # noqa: BLE001
        listable = None
        log(f"  (the listings couldn't be counted: {e})")
    if listable is not None and listable < REOPEN_MIN:
        give_up_shop(hwnd, f"after the buy orders only {listable} listings (under {REOPEN_MIN})", log,
                     kind="store_too_few", alert="back to scraping and buying")
        raise TooFew(f"{listable} listings after the buy orders")
    log("  the buy orders done: opening our store again")
    open_store(hwnd, log, listable=listable)
    return True


_orders_looked2 = [0.0]
BACKUP_AFTER_S = 15     # both shops: the one not meant to buy an order goes for it too when the other hasn't moved by then
_backup = {"since": None}   # (when the backup shop first saw orders the other should take)
RACE = [False]          # (the backup shop's trip: its claims race the other's, races_orders)


def _partner_moving(st, who=None):
    """True if the partner's (or who's) heartbeat says it closed its store to buy the orders (_serve_as_shop's note)."""
    return (((st.get("accounts") or {}).get(who or partner()) or {}).get("note") or "").startswith("store closed: buying")


def _opened_at():
    """When our store opened (store_policy.OPEN_ROWS, written by the opening), or None."""
    import store_policy
    try:
        return float(json.load(open(store_policy.OPEN_ROWS, encoding="utf-8"))["opened_at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


ORDER_LOOK_S = 5   # how often the shop asks the server for buy orders meant for it


def _mark_reprice():
    """The next store opening closes our store and opens it again on the same spot (tests/store_open_live.py)."""
    open(os.path.join(sr.ROOT, "store_reprice.txt"), "w").close()


def sold_out_rows(hwnd, log=print):
    """How many of our store's rows are sold out (greyed) now; None if the list can't be read."""
    import store
    try:
        rows, a = store.store_all_rows(hwnd)
    except RuntimeError as e:
        log(f"  (the store's list couldn't be read: {e})")
        return None
    if a is None:
        return None
    store.record_store_rows(rows, "hourly check", log)   # (the sales tracker: the list as it is now)
    return sum(1 for r in rows if r.get("sold"))


def _not_second_store():
    """We're not the 2nd of two stores (any more): the store search back to its usual order (store.SECOND_STORE)."""
    try:
        import store
        store.SECOND_STORE = False
    except Exception:   # noqa: BLE001
        pass


def give_up_shop(hwnd, why, log=print, kind="store_too_few", alert="the store is closed, both accounts scrape and buy",
                 mesos=None):
    """Too few to list (TooFew), or mesos enough at the hourly check: our store closed if one is up, the server's shop
    set to none (both accounts scrape and buy, racing for orders; whoever becomes the shop next takes all the stock),
    alerted. mesos: the store window's last reading (read_cash: two looks alike), the buyer's mesos from now on."""
    _not_second_store()
    import store
    try:
        import buyer
        # (the buyer's own reading is from before we were the shop: 2026-10-15 04:39 Thrifty kept 158,736 for its real
        # 644,339 and the next policy check made a swap on a total of 245,001 for ~730,000. The store's reading, else
        # not known until read again, as give() does)
        if mesos is not None:
            buyer.set_mesos(int(mesos), "confirmed")
        else:
            buyer.LAST_MESOS[0], buyer._MESOS_OK[0] = None, False
    except Exception:   # noqa: BLE001
        pass
    log(f"  {why}: no store; back to scraping and buying (holding the stock)")
    if kind == "store_too_few":
        _last["too_few_at"] = time.time()   # (_policy_buyer: no store of ours asked for again for TOO_FEW_WAIT_S)
    try:   # (the sales tracker: the store's last state before it closes; owner, 2026-10-18)
        import store_watch
        if store_watch.own_store_open():
            _rows, _a = store.store_all_rows(hwnd)
            if _a is not None:
                store.record_store_rows(_rows, "closing: give up", log)
    except Exception as e:   # noqa: BLE001  (never in the close's way)
        log(f"  (store rows not recorded before the close: {type(e).__name__}: {e})")
    if sr.find_anchor(sr.grab(hwnd)) is not None and not store.close_store(hwnd):
        stop(f"{why}, but our store didn't close", log)
    _post("/api/money/shop", {"account": account(), "op": "remove", "why": f"{account()}: {why}"})   # (only us: the
    #   other may be a shop too, owner 2026-10-14)
    _last["state"] = None
    _alert(f"{account()}: {why}: {alert}", kind=kind)


def _rounds_started(sw):
    """True if either side of the swap has posted a round's step (a trade begun)."""
    return any(round_step(sw.get(f"{side}_step"))[0] for side in ("giver", "receiver"))


def run_turn(hwnd, log=print):
    """One turn of the two-account runner before a scraping pass: as the shop, the store until a swap, then give (we're
    the buyer after). Returns when it's time to scrape. Raises SwapFailed (the swap failed: go on) or Stop."""
    st = state(max_age_s=0)   # (was a "starting" beat with mesos None: it wiped our known mesos on the server, and every
    sw = my_swap(st)          #   3-account decision waited; the role's own beat follows at once; review, 2026-10-16)
    if sw and not gave_all(sw):
        if _rounds_started(sw):
            # (we restarted in the middle of its trades: our side's steps are gone with the run, and taking it up
            # against the server's old steps could give or count a round twice; review M2: fail it, the hour starts)
            _cleanup(hwnd)
            fail(sw, f"{account()}'s runner restarted in the middle of the trades", log)
        handle(sw, hwnd, log)
        return
    if sw is None and role(st) == "shop":
        import store_watch
        if not three() and store_watch.own_store_state() is None and partner_running(st) and partner() not in shops(st):
            # (owner, 2026-10-13: "whenever any account is designated as shop. it gets all inventory then open shop.
            # regardless if other account was shop or not": the other's stock first, then the store)
            sw = request(f"{account()} is the shop: taking all the stock first", log=log)
            if sw:
                handle(sw, hwnd, log)
                return
        shop_turn(hwnd, log)


def clean_start(hwnd, log=print):
    """When the runner starts: no trade window left open by an earlier run (the trade is cancelled for both)."""
    import trade
    if trade.trade_window(sr.grab(hwnd)) is not None:
        log("  a trade window is open from before: cancelling it")
        _cleanup(hwnd)


def shop_turn(hwnd, log=print):
    sw = shop_loop(hwnd, log)
    if sw is None:
        log("=== the store is closed (too few to list, enough mesos, or an order to buy): scraping and buying")
        return
    handle(sw, hwnd, log)   # (we take the stock, then our store again; or we give it: a both_shops swap, our store
    #   reopens once the other's stands, apart from it; swap 31 skipped that wait when the shop gave)


def handle(sw, hwnd, log=print):
    """The runner caught SwapTime(sw): give or receive; after receiving, the shop until the next swap."""
    if sw["giver"] == account():
        give(hwnd, sw, log)
        if sw.get("both_shops"):   # (both accounts shops: ours with what the plan left us, once the server says so)
            end = time.time() + 5 * 60
            while time.time() < end and account() not in shops(state(max_age_s=0)):
                time.sleep(3)
            # (the 2nd store: no wait for the receiver's store any more; it searches the other way round, channels 9..1
            # then 20..10, while the 1st searches 10..20, 1..9: owner 2026-10-15, store.SECOND_STORE)
            import store
            store.SECOND_STORE = True
            log("=== both accounts are shops: opening our store with what we hold (the 2nd store: channels 9 to 1, "
                "then 20 to 10)")
            shop_turn(hwnd, log)
            return
        log("=== the stock is with the other account: scraping and buying")
    else:
        receive(hwnd, sw, log)
        mode = (sw.get("info") or {}).get("mode")
        if mode == "top18":   # (three accounts: the top 18 in; the handover or our store next)
            log("=== the top 18 of the buyers' stock is ours: on buying until the handover or our store")
            return
        if mode == "give18" and (sw.get("info") or {}).get("opens"):   # (the start chain's last step: our store now)
            log("=== the top 18 of all three accounts is ours: opening our store")
            _last["opening"] = time.time()   # (a fresh opening: shop_loop opens the store)
            shop_turn(hwnd, log)
            return
        if mode == "give18" and (sw.get("info") or {}).get("pre") and not (sw.get("info") or {}).get("chain"):
            log("=== pre-shop: the top 18 of the runners' stock is ours: scraping and buying on; the first free store "
                "spot seen on entering a room is ours (OWNER_DECISIONS 43)")
            return
        if mode == "give18":   # (the chain, OWNER_DECISIONS 28: its next step is open the moment ours is done: straight
            #   on to it, no room in between; desk2's review, 2026-10-17)
            log(f"=== chain step {(sw.get('info') or {}).get('chain_step')}: the top-18 items are ours; the next step now")
            try:
                nxt = my_swap(state(max_age_s=0))
            except ServerDown:
                nxt = None
            if nxt and nxt["id"] != sw["id"]:
                handle(nxt, hwnd, log)
            return
        shop_turn(hwnd, log)


if __name__ == "__main__":   # python money_swap.py status | set-shop <AMWF|Thrifty|none> | fail-swap "why" | max-shops <1|2>
    import sys
    if sys.argv[1:2] == ["max-shops"]:
        # (OWNER_DECISIONS 44: 2 only on the owner's word; back to 1 by itself when two shops become one)
        why = " ".join(sys.argv[3:]) or "set by hand on the owner's word (money_swap.py max-shops)"
        print(json.dumps({k: v for k, v in _post("/api/money/maxshops", {"n": int(sys.argv[2]), "why": why}).items()
                          if k in ("max_shops", "shops")}, indent=1))
    elif sys.argv[1:2] == ["set-shop"]:
        who = sys.argv[2] if len(sys.argv) > 2 else ""
        print(json.dumps(_post("/api/money/shop", {"account": None if who.lower() == "none" else who,
                                                   "why": "set by hand (money_swap.py set-shop)"}), indent=1))
    elif sys.argv[1:2] == ["fail-swap"]:
        # (by hand: the open swap closed as failed, e.g. both runners stopped in the middle of one)
        sw = _get().get("swap")
        if sw is None:
            print("no swap is open")
        else:
            why = " ".join(sys.argv[2:]) or "failed by hand (money_swap.py fail-swap)"
            print(json.dumps(_post("/api/money/step", {"swap_id": sw["id"], "account": sw["receiver"],
                                                       "step": f"failed: {why}"[:200], "status": "failed",
                                                       "result": why}), indent=1))
    else:
        print(json.dumps(_get(), indent=1))
