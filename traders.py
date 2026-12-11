"""Two or more buyer/seller accounts (owner, 2026-12-01; cut to this 2026-12-05): every account that buys on orders and
runs our store (task_runner --orders-only) tells the server, every BEAT_S and right after each trip, its mesos (the game
server's number), whether it can take an order now, its store's slots, how many items it holds, its fullest inventory
tab and whether its store is open (central_server.trader_beat). The server answers with this account's role:

- "both": the only live account: buyer and seller at once, as the lone buyer always was;
- "buyer": no store of ours; it waits in the Free Market's Entrance for orders (room_mover.to_wait_spot). With dual
  sellers (the server's "dual", central_server.DUAL_SELLERS, however many are live; owner, 2026-12-10: "so a dual
  seller logic", and with three: "where all 3 are sellers and there is one that is priority buyer that alternates") it keeps a
  store as the seller does, closed for each buy trip and set up again after; it is still the one the orders go to first,
  unless the two take turns (the server's "turns", central_server.TAKE_TURNS: the one whose last trip is older goes);
- "seller": our store between orders; it buys too (a room the buyer can't take, and every room whose orders together
  are worth central_server.HOT_PROFIT or more).

The server makes one live account the buyer and swaps it by itself: when the buyer is full (25 slots used in a tab) or
can't afford an order a seller can, a seller with room becomes the buyer (central_server._swap_if_full, _swap_for_mesos;
owner: "if an account has 25 or more items in any one slot it should automatically swap with a seller"). An order this
account can't take after all is opened again for the others and not offered here again (release). No items change
hands between the accounts.

config.local.json, per PC:
    "trade_account": "Counterfeits"   this account's name (the character's): turns this on (with "money_account")
    "store_slots": 12                 its store permit's slots (18 if not given)
    "role": "seller_only"             our store only, no buy orders (shop sell only mode; "shop_sell_only": true too)
    "role": "buyer_only"              buy orders only, never a store of ours: the buyer even as the only live account
Each beat tells the server this PC's "role" ("role_set"), read as it's sent: a config change counts at the next beat,
no restart (owner, 2026-12-11: "why don't you automatically coordinate what the pc sets and what the server knows").
The server routes by it (central_server.route_room): a buyer_only account gets every room it can take; a HOT_PROFIT
room goes to every account; seller_only takes no orders (its beat says it can't).

The buy triggers stay the one-account ones (buy_rule.ACCOUNTS 1). A server without traders (an older one) answers
nothing: then this account is buyer and seller, as before.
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

STATUS = {"store_open": False, "store_setup": False, "in_game": True, "available": True, "held": None, "tabs": None,
          "stock": None, "note": None}   # (the runner's loop)
STOCK_EVERY_S = 60   # the store rows our stock would fill (note_held's "stock") counted again only this often (a
#                      store plan reads the buy log)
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
    body = {"account": a, "machine": _cfg().get("machine"), "mesos": _mesos(), "slots": slots(), "channel": _channel(),
            "role_set": role_set(), **STATUS}
    if _cfg_sell_only():   # (shop sell only mode by config: can't take orders, so the server routes none here and doesn't
        body.update(available=False, note=sell_only_note())   # count it live. Its shift's last hour: the server knows)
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
    """"buyer", "seller" or "both" (one live account, or nothing known from the server). Config "role": "buyer_only":
    always "buyer", alone too (owner, 2026-12-10: "keep brahma as just a buyer only ... in this time period only 1
    account is buyer seller and that is brahma"): no store of ours, it waits in the Entrance for orders, what it buys
    stays in its inventory."""
    if account() is not None and _cfg().get("role") == "buyer_only":
        return "buyer"
    st = state()
    if account() is None or st is None:
        return "both"
    return st.get("you") or "both"


def multi():
    """True while two or more accounts are live (an order this one can't afford is opened again for another: release)."""
    st = state()
    return account() is not None and st is not None and len(st.get("live") or []) >= 2


def no_store():
    """True while this account is the buyer of two or more: no store of ours, and never logged out for holding nothing;
    it waits in the Entrance (room_mover.to_wait_spot). The server's role, read as it's needed. Not with dual sellers
    (the server's "dual"): the buyer keeps a store too. Config "role": "buyer_only": never a store."""
    if account() is not None and _cfg().get("role") == "buyer_only":
        return True
    return role() == "buyer" and not (state() or {}).get("dual")


def may_list():
    """Our store may stand: as a seller, or as the only live account."""
    return not no_store()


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


def role_set():
    """This PC's own role for the server's routing (beat): "buyer_only", "seller_only" (or the old "shop_sell_only"),
    or None (buyer and seller, as the server decides)."""
    c = _cfg()
    r = c.get("role")
    if r in ("buyer_only", "seller_only"):
        return r
    return "seller_only" if c.get("shop_sell_only") else None


def _cfg_sell_only():
    c = _cfg()
    return c.get("role") == "seller_only" or bool(c.get("shop_sell_only"))


def _shift_sell_only():
    """The server's word that this account's 12 h shift is in its last hour or over (central_server.trade_shift; owner,
    2026-12-07: "1h before to be seller only. That way they sell out all the inventory"): {"until": its logout, epoch
    seconds}; None: not so, or nothing known from the server."""
    return (state() or {}).get("sell_only")


def sell_only():
    """Shop sell only mode: config "role": "seller_only", or "shop_sell_only" (no buy orders; our store only), or its
    shift's last hour (the server's word, then turned off at its logout time: sell_only_over)."""
    return _cfg_sell_only() or bool(_shift_sell_only())


def sell_only_until():
    """When shop sell only mode turns the account off (config "shop_sell_only_until": an ISO time, local when it names no
    zone, or epoch seconds), as epoch seconds; None: not given, or not a time."""
    v = _cfg().get("shop_sell_only_until")
    if v is None or v == "" or isinstance(v, bool):
        s = _shift_sell_only()   # (none in the config: its shift's logout time, when the server gave one)
        try:
            return float(s["until"]) if s else None
        except (KeyError, TypeError, ValueError):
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
    """(go, cant): the orders our mesos cover whole, the most profitable listing first (owner, 2026-12-10: "in order from
    most expected profit"; the batch's order breaks a tie; was the batch's order alone); the rest, whole, for another
    account. Orders for one
    listing (one seller's slot: a listing repriced, two orders for it, e.g. 427/428 on 2026-10-15) go or are handed on
    together, as one: only one of them can be bought, so none goes to another account for a listing we travel to
    (HOME-1's review, 2026-12-01). A listing goes when its cheapest order is covered; it sets aside the dearest of its
    orders we can cover (room_mover.split_affordable's shared budget)."""
    groups = {}
    for o in batch:
        key = (o.get("seller"), o.get("slot"))
        groups.setdefault(key if None not in key else ("order", id(o)), []).append(o)   # (no listing named: its own)
    go, cant, left = [], [], mesos
    for os_ in sorted(groups.values(), key=lambda g: -max((o.get("expected_profit") or 0) for o in g)):
        costs = [order_cost(o) for o in os_]
        if min(costs) <= left:
            go += os_
            left -= max(c for c in costs if c <= left)
        else:
            cant += os_
    order = {id(o): k for k, o in enumerate(batch)}   # (each list in the batch's own order)
    return sorted(go, key=lambda o: order[id(o)]), sorted(cant, key=lambda o: order[id(o)])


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


TABS_30 = {1: "equip", 2: "use", 4: "etc"}   # (an item id's millions: its tab, the ones with 30 slots; buyers.SLOT_LIMIT)


def _row_tab(item_id):
    """The 30-slot tab one of our store's rows comes back to when the store closes; None: an NX item (Deco), another tab."""
    try:
        iid = int(item_id)
    except (TypeError, ValueError):
        return None   # (a row without a known id: not counted)
    try:
        import buyer
        if buyer.traded(iid) and buyer._trade.get(iid) == "NX":
            return None
    except Exception:   # noqa: BLE001  (the kinds not known here: by its id alone)
        pass
    return TABS_30.get(iid // 1_000_000)


def note_held():
    """Our item count and our slots used by tab for the beat (the main loop's thread: the game server's data is read
    there only): every inventory slot the store could list from, and our open store's rows (they come back to their
    tabs when it closes). Tabs: Equip, Use and Etc, the ones with 30 slots (the server's swap at FULL_AT in the fullest,
    and no order for a tab that is full: central_server)."""
    import store
    import store_policy
    n, tabs, inventory = 0, {}, {}
    for tab in store.STOCK_TABS + ("equip",):
        rows = store.server_tab(tab)
        if rows is None:
            return   # (not known this way now: the last count stays)
        n += len(rows)
        tabs[tab] = len(rows)
        inventory[tab] = rows
    if STATUS.get("store_open"):
        try:
            d = json.load(open(store_policy.OPEN_ROWS, encoding="utf-8"))
            rows = d.get("rows") or []
            n += len(rows)
            for r in rows:
                tab = None if r.get("sold") else _row_tab(r.get("item_id"))
                if tab:
                    tabs[tab] = tabs.get(tab, 0) + 1
        except (OSError, ValueError, TypeError):
            pass
    STATUS["tabs"] = {t: tabs.get(t, 0) for t in TABS_30.values()}
    STATUS["held"] = n
    if time.time() - _stock_at[0] >= STOCK_EVERY_S:
        _stock_at[0] = time.time()
        STATUS["stock"] = _stock(inventory)


_stock_at = [0.0]


def _stock(inventory):
    """The store rows our stock would fill (the server's short-stock swap, central_server._swap_if_short; owner,
    2026-12-06): our open store's unsold rows and what the store's plan would list from what we hold (store.plan, as the
    store is filled: the feed's fair, every rule of what is listed). None: not known (no fresh pricing feed)."""
    import buyer
    import store
    import store_policy
    feed = buyer.feed()
    if not feed:
        return None
    try:
        listings, _ = store.plan(inventory, feed, store_policy._buys())
    except Exception:   # noqa: BLE001  (not known this time: the server's swap waits for a count)
        return None
    unsold = 0
    if STATUS.get("store_open"):
        try:
            unsold = sum(1 for r in json.load(open(store_policy.OPEN_ROWS, encoding="utf-8")).get("rows") or []
                         if not r.get("sold"))
        except (OSError, ValueError, TypeError):
            pass
    return unsold + len(listings)
