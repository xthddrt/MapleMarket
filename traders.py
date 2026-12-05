"""Two or more buyer/seller accounts (owner, 2026-12-01): every account that buys on orders and runs our store
(task_runner --orders-only) tells the server, every BEAT_S and right after each trip, its mesos (the game server's
number), whether it can take an order now, its store's slots ("its 18 for brahma and 12 for counterfeits"), how many
items it holds and whether its store is open (central_server.trader_beat). The server routes each buy order:

- one live account: it is buyer and seller at once, as the lone buyer always was ("If there is only 1 account it is
  always functionally the buyer and seller at the same time");
- two or more: the buyer is whichever made the latest purchase ("whoever just made the next purchase is always the
  buyer until switch"). An order goes to it while its mesos cover the WHOLE order, else whole to the other account
  ("Whole order to seller"), whose purchase makes it the buyer: the switch. The server knows before anyone goes ("that
  should be an immediate response to the server and not the buyer finds out they don't have enough mesos at the click
  in the store"); an order an account can't afford (its mesos short since its last beat) is opened again for any
  account that can, now or later in its hour (release). Both list what they hold for now (buyer_store, BUYER_STORE; owner, 2026-12-02: "both open shops"); with
  it off the buyer keeps no store ("the buyer doesn't list a shop"). No items
  change hands between the accounts ("Keep, no trade").

- the top buyer (owner, 2026-12-01: "one is always the buyer if possible ... every buy order they always check if one
  of the accounts which you designate as top buyer has enough mesos. if it does it goes and buys and continues to buy
  and the other account lists items. if it doesn't then the other account buys and stays buyer"; Counterfeits): with
  one account's config saying "top_buyer", every order goes to it while its mesos cover it whole, whoever bought last;
  one it can't goes to the other, which is the buyer until the top buyer next buys. No top buyer: the switch above.

- the alternate priority (owner, 2026-12-03: "just alternate who is priority for each order"): with one live account's
  config saying "alternate_priority" (over a top buyer), each room's orders go whole to the account that would go
  soonest (out of its store first, so no other store closes; then idle in its store; then setting one up), in turn
  when they're even. Both buy, and both keep their store between their own trips (role "both").

In every mode a room is never split: it goes to an account that may take every kind there and afford it all; and a room
with an order worth 100k or more (central_server.HIGH_PROFIT) goes to the account that can get there first (out of its
store and free, then idle in its store, then busy), at top speed (buyer.TOP_PROFIT).

config.local.json, per PC:
    "trade_account": "Counterfeits"   this account's name (the character's): turns this on (with "money_account")
    "store_slots": 12                 its store permit's slots (18 if not given)
    "top_buyer": true                 this account is the top buyer (one account only)
    "alternate_priority": true        the accounts take turns being first for each order (any one account turns it on)
    "hold_kinds": ["NX"]              kinds this account doesn't buy for now (trade_items.tradeable_ids' groups: "NX",
                                      "stat scroll", "stars", "etc"; owner, 2026-12-01: "counterfeit account can get buy
                                      orders for everything except nx. but is still priority. until i release that hold
                                      on nx buys"): never routed to it, even alone; handed on if one comes (held)

The buy triggers stay the one-account ones (buy_rule.ACCOUNTS 1; owner, 2026-12-01: "for now we will just stay with
the 1 account buy triggers ... as i plan on only having 1 account list items for now"). A server without traders
(an older one) answers nothing: then this account is buyer and seller, as before.
"""
import json
import os
import threading
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
BEAT_S = 15               # a beat this often (the server's TRADER_LIVE_S, 60 s, is four of them)
STALE_S = 120             # no answer from the server for this long: this account is buyer and seller again
DEFAULT_SLOTS = 18

STATUS = {"store_open": False, "store_setup": False, "in_game": True, "available": True, "held": None, "note": None}   # (the runner's loop)
_state = {"state": None, "at": 0.0, "thread": False, "warned": None}
_now = threading.Event()   # (set: beat at once, beat_now)


def _cfg():
    try:
        return json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def account():
    """This PC's buyer/seller account name, or None: not one (no "trade_account", a scraper, or not the money account)."""
    c = _cfg()
    if c.get("scrape_only") or not c.get("money_account"):
        return None
    a = c.get("trade_account")
    return str(a) if a else None


def slots():
    """This account's store slots: config "store_slots", else DEFAULT_SLOTS."""
    try:
        return int(_cfg().get("store_slots") or DEFAULT_SLOTS)
    except (TypeError, ValueError):
        return DEFAULT_SLOTS


def holds():
    """The kinds this account holds back (config "hold_kinds")."""
    return [str(k) for k in _cfg().get("hold_kinds") or []]


def order_kind(o):
    """An order's item group as trade_items gives it ("NX", "stat scroll", "stars", "etc"), or None."""
    import buyer
    iid = o.get("item_id")
    return buyer._trade.get(iid) if iid is not None and buyer.traded(iid) else None


def held(o):
    """True if this account holds back the order's kind."""
    h = holds()
    return bool(h) and order_kind(o) in h


def _mesos():
    import buyer
    return buyer.LAST_MESOS[0]


def _channel():
    """The channel we're in (the server's high-profit ties go to an account already there: central_server.route_room):
    the game server's latest set field, else the runner's own (a runner started in its store hasn't changed channel)."""
    import channel
    try:
        import packet_shop
        return packet_shop.channel_now() or channel.STATE.get("channel")
    except Exception:   # noqa: BLE001  (a beat never fails for it)
        return channel.STATE.get("channel")


def beat(log=print):
    """Tell the server now; its answer (central_server.trader_state) kept. False: not sent."""
    a = account()
    if a is None:
        return False
    import sync_client
    body = {"account": a, "machine": _cfg().get("machine"), "mesos": _mesos(), "slots": slots(),
            "top": bool(_cfg().get("top_buyer")), "alt": bool(_cfg().get("alternate_priority")), "holds": holds(),
            "channel": _channel(), "backup": bool(_cfg().get("backup_buyer")), **STATUS}
    if sell_only():   # (shop sell only mode: can't take orders, so the server routes none here and doesn't count it live)
        body.update(available=False, note=sell_only_note())
    try:
        st = sync_client.post(sync_client.load_config(), "/api/traders/beat", body, timeout=10)
    except Exception as e:   # noqa: BLE001  (an older server, or out of reach: buyer and seller here, role())
        msg = f"{type(e).__name__}: {e}"
        if _state["warned"] != msg:
            _state["warned"] = msg
            log(f"      traders: the server didn't take our beat ({msg})")
        return False
    _state["warned"] = None
    old = role()
    _state.update(state=st, at=time.time())
    new = role()
    if new != old:
        log(f"=== {a} is now {'buyer and seller' if new == 'both' else 'the ' + new}"
            + (f" (live: {', '.join(st.get('live') or [])})" if st.get("live") else ""))
    return True


def beat_now():
    """A beat at once (after a trip: our new mesos, and the buyer the server named for it)."""
    _now.set()


def start(log=print):
    """Beat every BEAT_S in the background (and at once on beat_now)."""
    if _state["thread"] or account() is None:
        return
    _state["thread"] = True
    beat(log)

    def loop():
        while True:
            _now.wait(BEAT_S)
            _now.clear()
            try:
                beat(log)
            except Exception as e:   # noqa: BLE001  (never the end of the beats)
                log(f"      traders: beat failed ({type(e).__name__}: {e})")
    threading.Thread(target=loop, daemon=True).start()


def state():
    """The server's last answer, or None when it's older than STALE_S (or there is none)."""
    if _state["state"] is None or time.time() - _state["at"] > STALE_S:
        return None
    return _state["state"]


def role():
    """"buyer", "seller" or "both" (one live account, or nothing known from the server)."""
    st = state()
    if account() is None or st is None:
        return "both"
    return st.get("you") or "both"


def multi():
    """True while two or more accounts are live (an order this one can't afford is opened again for another: release)."""
    st = state()
    return account() is not None and st is not None and len(st.get("live") or []) >= 2


# THE BUYER'S STORE (owner, 2026-12-02: "its currently have the buyer not open a shop. lets have a toggle and the other
# option is both open shops. which is what i want to have implemented for now"): True: every account lists what it holds
# between orders, buyer or seller (the buyer's store closes for each trip and opens again after it, as the lone buyer's
# always has); False: the buyer of two or more accounts keeps no store (owner, 2026-12-01: "the buyer doesn't list a
# shop"), it waits on the Entrance's ground floor after a trip. A PC's config "buyer_store" (true / false) overrides it.
BUYER_STORE = True


def buyer_store():
    """Whether the buyer opens a store too: config "buyer_store", else BUYER_STORE."""
    v = _cfg().get("buyer_store")
    return BUYER_STORE if v is None else bool(v)


def may_list():
    """Our store may stand: never with no_store; always while the buyer keeps one too (buyer_store), else not as the
    buyer of two or more accounts."""
    return not no_store() and (buyer_store() or role() != "buyer")


# NO STORE, AND THE RACE (owner, 2026-12-04: "i want brahma to just be at the fm room now not listed shop. so only
# illusionist list shop. and any order that comes brahma goes for it. and illusionist goes for it. so illusionist has to
# close shop to go for it"): config "no_store": true: no store of ours ever, and never logged out for holding nothing;
# the runner waits in the Entrance (room_mover.to_wait_spot). Config "race_orders": true: this account goes for every
# order the server has, whoever else goes too (orders.py's race claim: each account once; central_server.claim_orders),
# except a kind it holds back; the first there buys it.
def no_store():
    c = _cfg()
    n = c.get("store_every") or 0
    return bool(c.get("no_store")) or (n > 1 and TRIPS[0] % n != 0)


# STORE EVERY N ORDERS (owner, 2026-12-05: "buyer and seller but you only list shop every other buy order. so every 2
# buy orders you list shop"): config "store_every": N: our store is set up at the start and after every Nth buy order's
# trip; after the others, as no_store (no store, waiting by the up portal: room_mover.to_wait_spot). Read as needed.
TRIPS = [0]   # buy-order trips this runner made (task_runner counts them)


# THE BACKUP BUYER (owner, 2026-12-04: "lets have it where there is no race, brahma only goes for items that is nx or
# above what illusionist can afford"): config "backup_buyer": true (its beat's "backup"): the server routes it an order
# or a room only when no other live account may take that kind (hold_kinds) and afford it (central_server.route_room,
# route_order); alone live, it takes everything as before.


def races():
    return account() is not None and bool(_cfg().get("race_orders"))



# SHOP SELL ONLY MODE (owner, 2026-12-02: "lets leave it in shop for 30 minutes to sell some items and then after that
# turn off the account. so still log and track everything but no more executing buy orders and server should consider
# this not an active buyer", "add this as a mode ... call it shop sell only mode"): config "shop_sell_only": true. The
# account takes no buy order (orders.pending and orders.claim: none for it) and its beat says it can't take one
# (available false, note "shop sell only mode"): the server routes it nothing and leaves it out of the live accounts, so
# another live account is the buyer and seller alone. Everything else goes on: our store sells what we hold and is set
# up again, its sales logged (store_policy.record_packet_sales), the beat, the login limit, NPC trips. Holding nothing,
# it logs out as usual and stays out (no buy order brings it back). Config "shop_sell_only_until" (optional; a time,
# "2026-12-02T11:15" local or with its zone, or epoch seconds): then the account is turned off: its store's last sales
# logged, the store closed, logged out, the game and launcher closed, and the runner and its keeper end
# (task_runner, stop_after_pass.txt). Both read from the config as they're needed: no restart to turn it on or off.


def sell_only():
    """Shop sell only mode: config "shop_sell_only" (no buy orders; our store only)."""
    return bool(_cfg().get("shop_sell_only"))


def sell_only_until():
    """When shop sell only mode turns the account off (config "shop_sell_only_until": an ISO time, local when it names no
    zone, or epoch seconds), as epoch seconds; None: not given, or not a time."""
    v = _cfg().get("shop_sell_only_until")
    if v is None or v == "" or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return datetime.fromisoformat(str(v).strip().replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def sell_only_over(now=None):
    """True once shop sell only mode's time is up (sell_only_until passed): the account is turned off now."""
    t = sell_only_until()
    return sell_only() and t is not None and (time.time() if now is None else now) >= t


def sell_only_note():
    """The mode for the beat and the log: "shop sell only mode", and until when."""
    t = sell_only_until()
    v = _cfg().get("shop_sell_only_until")
    return "shop sell only mode" + (f" until {time.strftime('%Y-%m-%d %H:%M', time.localtime(t))}" if t is not None else
                                    f" (shop_sell_only_until {v!r} isn't a time: no end)" if v not in (None, "") else "")

def order_cost(o):
    """An order's whole cost (central_server.order_cost)."""
    bundle = o.get("bundle_size") or 1
    return (o.get("price") or 0) * max(1, int(o.get("units") or bundle) // bundle)


def split_whole(batch, mesos):
    """(go, cant): the orders our mesos cover whole, in turn; the rest, whole, for another account. Orders for one
    listing (one seller's slot: a listing repriced, two orders for it, e.g. 427/428 on 2026-10-15) go or are handed on
    together, as one: only one of them can be bought, so none goes to another account for a listing we travel to
    (HOME-1's review, 2026-12-01). A listing goes when its cheapest order is covered; it sets aside the dearest of its
    orders we can cover (room_mover.split_affordable's shared budget)."""
    groups = {}
    for o in batch:
        key = (o.get("seller"), o.get("slot"))
        groups.setdefault(key if None not in key else ("order", id(o)), []).append(o)   # (no listing named: its own)
    go, cant, left = [], [], mesos
    for os_ in groups.values():
        costs = [order_cost(o) for o in os_]
        if min(costs) <= left:
            go += os_
            left -= max(c for c in costs if c <= left)
        else:
            cant += os_
    order = {id(o): k for k, o in enumerate(batch)}   # (each list in the batch's own order)
    return sorted(go, key=lambda o: order[id(o)]), sorted(cant, key=lambda o: order[id(o)])


def hand_to(cost, kind=None):
    """Another live account whose last mesos cover `cost` and that doesn't hold `kind` back (the fewest items held
    first), or None."""
    st = state() or {}
    me = account()
    live = set(st.get("live") or [])
    rows = [t for t in st.get("traders") or [] if t["account"] in live and t["account"] != me
            and (t.get("mesos") is None or t["mesos"] >= cost) and (kind is None or kind not in (t.get("holds") or []))]
    rows.sort(key=lambda t: (t.get("held") or 0, -(t.get("mesos") or 0), t["account"]))
    return rows[0]["account"] if rows else None


def release(batch, log=print, said=None):
    """Orders we didn't get whose offer may still be up (orders.still_open; said: {order id: why}, default: we can't
    afford it): open again for any account, now or when one comes within its hour, the server giving each only to an
    account whose last mesos cover it (central_server._goes_to; owner, 2026-12-02: "if it is not acted upon by any
    account it stays as a buy order outstanding. any time any account either has the mesos or meets the criteria to
    pursue it they should"). Was: handed to another live account, else closed (order 788, 2026-12-01: Rower at 145,000,
    closed "can't afford" by Counterfeits 20 s before Brahma was back from a restart). Our beat goes first, so the
    server has our mesos now and doesn't give back what we can't afford."""
    import orders
    me, mesos = account(), _mesos()
    beat(log)
    have = f"{mesos:,}" if mesos is not None else "?"
    said = said or {o["id"]: f"{me} can't afford it ({order_cost(o):,}; {have} mesos)" for o in batch}
    orders.report(batch, {k: f"open again: {v}" for k, v in said.items()}, release=True)
    for o in batch:
        log(f"  order {o['id']} ({o['item_name']} at {o['price']:,}): {said[o['id']]}: open again for any account "
            "that can")


def hand_held(batch, log=print):
    """Orders of a kind we hold back (held): each handed whole to another live account that takes it and can afford it,
    else done "not bought" (it was ours only by a hand-on, or a server that can't tell the kind)."""
    import orders
    me = account()
    for o in batch:
        kind, cost = order_kind(o), order_cost(o)
        to = hand_to(cost, kind)
        if to is None:
            orders.report([o], {o["id"]: f"not bought: {me} holds {kind} buys back (the owner's hold) and no other "
                                         f"account can take it"})
            log(f"  order {o['id']} ({o['item_name']} at {o['price']:,}): {kind}: held back here, no other account")
            continue
        orders.report([o], {o["id"]: f"not bought: {me} holds {kind} buys back (the owner's hold): handed to {to}"},
                      passing=True, to_account=to)
        log(f"  order {o['id']} ({o['item_name']} at {o['price']:,}): {kind}: held back here, handed to {to}")
    beat_now()


def note_held():
    """Our item count for the beat (the main loop's thread: the game server's data is read there only): every
    inventory slot the store could list from, and our open store's rows."""
    import store
    import store_policy
    n = 0
    for tab in store.STOCK_TABS + ("equip",):
        rows = store.server_tab(tab)
        if rows is None:
            return   # (not known this way now: the last count stays)
        n += len(rows)
    if STATUS.get("store_open"):
        try:
            d = json.load(open(store_policy.OPEN_ROWS, encoding="utf-8"))
            n += len(d.get("rows") or [])
        except (OSError, ValueError):
            pass
    STATUS["held"] = n
