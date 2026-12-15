"""The buy check (owner, 2026-10-10/11). While a shop is read, at the end of each page (its rows read, cut-off names
completed by hovering, the list still on that page), every offer is checked against the pricing feed
(research/optimize/export_feed.py, refreshed every 15 minutes on desk1, pulled from the server's /api/feed with this
PC's upload token). An offer at or below its item's buy limit (fair x 10^(-b x sigma), the settled rule) is a buy.

DRY RUN unless config.local.json says "buy_live": true: a would-buy is printed in the crawl log and written to
logs/would_buy.jsonl, nothing is clicked. Live there's no mesos limit (owner, 2026-10-11), and each offer is decided
on its own (owner, 2026-10-11: after a "not enough mesos", a cheaper buy we can pay for is still bought): with our mesos
read from the shop window, an offer we can't pay for is skipped and a stack is cut to the bundles we can pay for; with
them unreadable, the buy is tried, and after the game's "not enough mesos" only offers costing at least what it refused
are skipped (until the next reading). A refusal of a buy we thought we could pay for makes the reading unknown.
"buy_keep_trying": true (for watching the logic) tries every buy anyway, a stack we can't pay for with one bundle.

LIVE (the owner's steps, 2026-10-11): double-click the offer's row -> "Are you sure you want to buy it?" (a game
message box with O K / CANCEL) -> Enter -> either bought (the row turns grey: sold out) or a message box ("You do not
have enough Mesos.", or another one when the seller is changing the shop) -> Esc, or its OK if Esc doesn't close it
(room_crawler.dismiss_popup). After a buy attempt Esc no longer leaves the shop: room_crawler.leave_shop then clicks
LEAVE STORE (it tries Esc first, then LEAVE STORE). Every attempt and its outcome go to logs/buys.jsonl.

THE BUY TRIGGER (owner, 2026-11-19, OWNER_DECISIONS 56): buy_rule.units_trigger, the S-curve: a unit is bought at or
under fair x buy_rule.s_share(stackable, fair, item_id), the Deviation tab's rule (the owner's Etc items,
trade_items.is_etc, on their own Etc curve: buy_rule.S_CURVE_ETC), a stackable only at a fair of
buy_rule.STACK_MIN_FAIR (10,000) or more and a piece at PIECE_MIN_FAIR (40,000) or more (owner, 2026-11-26), and an
offer of any kind only when one unit brings buy_rule.min_profit or more at our list (owner, 2026-12-03; per unit by
kind since 2026-12-10, OWNER_DECISIONS 163 and 168; equipment too, its table's sell price as the fair): NX 20,000,
equipment and star sets 80,000, the rest 40,000. An NX piece: 1; a stat scroll: the whole offer. The same answer
on every PC. Equipment: equip_feed.decide, the Equipment tab's rule on a copy's identical sales (owner, 2026-11-21).

An item is bought only once at least the feed's min_sales (the backtest's K = 10) of its sales are known
(owner, 2026-10-11).

Only offers read exactly count (name, price and game item verified): a misread price could look like a bargain. A stack
offer is bought whole, every bundle, or as much as our mesos pay for (owner, 2026-10-11), up to the feed's stock_cap
when it has one (owner, 2026-10-11: no stock limit, stock_cap None; strategy.CAP_FRAC). With one, "held" is what this
PC bought of it in the last 12 h (logs/buys.jsonl); a dry run counts its would-buys of this run.
"""
import collections
import json
import os
import queue
import random
import re
import threading
import time
from datetime import datetime

import cv2
import numpy as np

import font_reader
import shop_reader as sr
import buy_rule
import equip_feed
import equip_value
import sync_client
import mem_trim

ROOT = os.path.dirname(os.path.abspath(__file__))
DRY_LOG = os.path.join(ROOT, "logs", "would_buy.jsonl")
BUY_LOG = os.path.join(ROOT, "logs", "buys.jsonl")
PULL_EVERY_S = 300        # the feed changes every 15 minutes: look for a newer one every 5
MAX_AGE_MIN = 240         # no decisions on a feed older than this (its snapshot), e.g. desk1 off (owner, 2026-10-13:
                          #   4 h; 2026-10-12: 3 h, no haircut; was 45: an outage then stopped all buying after 45 min.
                          #   Measured on the 2026-10-12 snapshot: a 3 h old feed keeps ~92% of the rule's value, no
                          #   mesos-losing buy; 4 h not measured)
FEED_TIMEOUT_S = 10       # (pulled while a shop is open: a slow server mustn't hold the scan up)
POPUP_WAIT_S = 2.5        # for the confirmation box after the double-click
QTY_CONFIRM_WAIT_S = 5.0  # for the "total price" confirmation after the quantity box (2026-10-11: 2.5 s missed one)
BUY_TRIES = 2             # a buy that got no confirmation is tried again (the row re-checked first)
# Test orders (owner, 2026-10-11 night: check that a buy signal from one PC makes the money account buy for real;
# tests/order_test_send.py): an order from a machine named "<pc>-test" is bought as it is, one bundle of exactly that
# offer (item, price, bundle; that seller or that slot), only when the bundle costs under TEST_MAX_MESOS, with the
# usual live checks (the row re-read, the total price checked) but not the pricing rules. Never on a dry run.
# OFF unless this PC's config.local.json says "accept_test_orders": true (owner, 2026-10-11 night: only the logic we
# set up buys); otherwise a test order is an ordinary order, bought only if it passes every pricing rule.
TEST_TAG = "-test"
TEST_MAX_MESOS = 51   # (owner, 2026-10-12: test with an order of 50 mesos or less; was 100)
TEST_ORDERS = []          # the money account's test orders of the current trip (room_mover.serve_orders)
ORDERS = []               # the trip's real orders the fast way couldn't reach: bought as the room is read (_orders)
RESULT_WAIT_S = 1.5       # for a message box after Enter (none: bought)
_feed = {"items": {}, "meta": None, "pulled": 0.0, "warned": None}
# Equipment (owner, 2026-11-21: "whatever those logic would have said to bought we buy and rest we dont"): the Equipment
# tab's rule (equip_feed.py) on its price table (/api/equip-feed). EQUIP_LIVE: on (owner, 2026-11-25: "make sure
# equipment buying logic is also turned on. i want to be buying equipments as well that hit buy trigger"); False:
# decided and logged (logs/would_buy.jsonl, "equip") but never bought nor sent as an order, as from 2026-11-21. Both the
# PC that sends the order and the buyer need it on. Our own store doesn't list equipment yet (store.STOCK_TABS).
EQUIP_LIVE = True
_equip = {"table": None, "pulled": 0.0}
# Any piece (not stackable: equipment, an NX piece, a set of stars) is a buy only at a fair of this or more, as the
# Equipment tab's rule has it (owner, 2026-11-25: "anything that is not a stackable needs fair of 40k or more to be
# considered a buy trigger"; Subi Throwing Stars at 100, fair 316, cost Brahma a store close and a trip for ~650)
# A stackable's minimum is the rule's own: buy_rule.STACK_MIN_FAIR, 10,000 (owner, 2026-11-26).
PIECE_MIN_FAIR = buy_rule.PIECE_MIN_FAIR   # 40,000: an NX piece's or a star set's least fair worth a trip (equipment's
                                           # own: equip_feed.MIN_FAIR, 100,000 since 2026-12-09)
_held = {}                # item_id -> units that would have been bought this run (dry run)
# Bought to sell to an NPC (owner, 2026-11-25: "the orders should just be normal orders. and you should trigger a buy
# trigger if its a good enough order ... and you should just have all those items classified as npc sell"): an offer of
# an item we don't trade (not NX, a stat scroll or stars, not an equipment copy the Equipment tab prices) is a buy when
# it is at least 25% under its NPC price (NPC_CEILING) and its units bring at least NPC_MIN_PROFIT more at the NPC than
# they cost, so a smaller lot needs a deeper discount: at exactly 25% under it takes 100,000 at the NPC, at half price
# 50,000, and a lot worth 25,000 or less there is never a buy. 25,000 since 2026-12-10 ~17:00 (OWNER_DECISIONS 163; 50,000
# that afternoon, 162). 15,000 from 2026-12-10 morning, with buy_rule.MIN_PROFIT (owner:
# "increase minimum profit needed from 10k to 15k for all buy order across everything"; OWNER_DECISIONS 161). 10,000 from
# 2026-12-07, with buy_rule.MIN_PROFIT (owner:
# "lets set NPC trip to 10k as well"; OWNER_DECISIONS 95). 15,000 from 2026-12-03 ("add it for npc trips too. need 15k
# min"; OWNER_DECISIONS 81: of the 18 such orders of 2026-11-27 to 12-04, 3 brought under 15,000, 34k together). 10,000
# from 2026-11-26: "for npc buy triggers lets
# increase it from 2k to 10k minimum"; a trip closes our store for 1.7 to 3.5 minutes, 3,400 to 7,000 of its sales:
# research/optimize/stackable_floor/README.md). Until then an S-curve on the
# lot's NPC value (floor 0, half-way 3,342, steepness 4.15), fitted so an order brought about 2,000: 10.6 orders a day
# bringing 54k over 2026-11-15..25. Of the 3 real orders of 2026-11-26 (3,400 to 6,000 each) none reaches 10,000.
NPC_CEILING = 0.75        # the most it pays: 25% under the NPC price
NPC_MIN_PROFIT = 10_000   # (owner, 2026-12-13: "npc lot you can reduce profit needed to 10k as well"; OWNER_DECISIONS 201; 15,000 below)
#                           the least a lot must bring at the NPC over its cost, the WHOLE lot's (owner, 2026-12-12: "you can
#                           also reduce npc lot min to 15k as well"; OWNER_DECISIONS 200; 25,000 from 2026-12-10, decision
#                           163). At 25% under it takes 60,000 at the NPC, at half price 30,000.
_npc = {}                 # item_id -> the game's NPC price each (game_items.npc_price; 0: none)
HOLD_WINDOW_S = 12 * 3600  # live: units bought in this window count against the stock limit
_bought = None            # live: [(time, item_id, units)] bought (logs/buys.jsonl, then this run's), loaded when first needed
_refused = {"cost": None}  # the least the game refused for "not enough mesos" while our mesos couldn't be read


_GAME_NAME = {}   # item id -> its game name (sr.GAME_ITEMS turned round, built when first needed)


def game_name(item_id, name=None):
    """An item's full game name by its id (a listing's can be cut short: "Dagger Attack Scroll: Les..."), else name."""
    if not _GAME_NAME:
        for n, entries in sr.GAME_ITEMS.items():
            for e in entries:
                _GAME_NAME.setdefault(e[0], n)
    return _GAME_NAME.get(item_id, name) if item_id is not None else name


def rule_params():
    """The buy rule's parameters: always buy_rule.SAVED (owner, 2026-10-17: "no fall back on any old rules, we only use
    the parameters discussed"; the feed's mesos_filter, factors and buy_limit no longer decide anything)."""
    return dict(buy_rule.SAVED)


def live_factors():
    """The feed's factors (OWNER_DECISIONS 27), or None: the feed pulled if due (the store prices by them too)."""
    feed()
    return (_feed["meta"] or {}).get("factors")


def trading_mesos(mf):
    """M: this PC's config.local.json "trading_mesos", else the feed's (strategy.TRADING_MESOS)."""
    try:
        v = json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8")).get("trading_mesos")
        if v:
            return float(v)
    except (OSError, ValueError):
        pass
    return float(mf["trading_mesos"])


ORDERS_RUNNER = False   # True only in a buy-order runner (task_runner.py --orders-only, the order scripts in tests/): the one
                        # process that may buy (owner, 2026-11-24: "buys must happen only on buy-order runners, and plain
                        # data scrapers must never buy"; the buyer "does absolutely nothing except execute on buy orders")


def settings():
    """(live, keep trying after "not enough mesos") from config.local.json; never live outside a buy-order runner
    (ORDERS_RUNNER), whatever the config says."""
    try:
        cfg = json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return False, False
    return bool(cfg.get("buy_live")) and not cfg.get("scrape_only") and ORDERS_RUNNER, bool(cfg.get("buy_keep_trying"))


def held_recent(item_id):
    """Units of item_id bought live in the last HOLD_WINDOW_S (logs/buys.jsonl's "bought" lines, then this run's)."""
    global _bought
    if _bought is None:
        _bought = []
        try:
            with open(BUY_LOG, encoding="utf-8") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                        if r.get("outcome") == "bought":
                            _bought.append((datetime.fromisoformat(r["at"]).timestamp(), r["item_id"], r["units"]))
                    except (ValueError, KeyError, TypeError):
                        continue
        except OSError:
            pass
    cut = time.time() - HOLD_WINDOW_S
    return sum(u for t, i, u in _bought if i == item_id and t >= cut)


_stock = {"mtime": None, "rec": None}


def stock_held(item_id):
    """Units of item_id the money account holds: the last stock record (store.record_inventory, logs/inventory.json:
    read item by item when the store closes or opens; owner, 2026-10-12) plus the units bought since. No record yet:
    the units bought in the last 12 h (held_recent), as before."""
    path = os.path.join(ROOT, "logs", "inventory.json")
    try:
        mtime = os.path.getmtime(path)
        if mtime != _stock["mtime"]:
            _stock["rec"], _stock["mtime"] = json.load(open(path, encoding="utf-8")), mtime
    except (OSError, ValueError):
        return held_recent(item_id)
    rec = _stock["rec"]
    t0 = datetime.fromisoformat(rec["taken_at"]).timestamp()
    held_recent(item_id)   # (loads the buy log)
    return sum(i["units"] for i in rec["items"] if i.get("item_id") == item_id) +         sum(u for t, i, u in _bought if i == item_id and t > t0)


def order_units(order):
    """(units the buy rule takes of a buy order's offer with this PC's own stack, why) before going for it: the
    sending PC decided too; 2026-10-12 08:00: two orders
    travelled to (25-30 s each, a room interrupted) were left by the rule with our stack of 0 and reported "not seen".
    None when the rule can't be applied here (no fresh feed, not the rule by trading mesos, an unknown item): go."""
    # (an order of purpose "shop": an offer under its kind's minimum a unit, sent for its shop's total, buy_rule.SHOP_MIN:
    #  taken at buy_rule.SHOP_SHARE of the minimum; the shop's total isn't asked again, owner 2026-12-10: "if some are gone
    #  you still buy what you agreed to go buy")
    share = buy_rule.SHOP_SHARE if order.get("purpose") == "shop" else 1.0
    know_item(order.get("item_id"))
    if order.get("item_id") is not None and is_equip(order["item_id"]):
        if not EQUIP_LIVE:
            return 0, "equipment buying is off (buyer.EQUIP_LIVE)"
        if order.get("fair") and order.get("price") and not buy_rule.lot_pays(False, order["fair"], order["price"], equip=True,
                                                                               share=share):
            return 0, (f"an equipment copy bringing {buy_rule.list_profit(order['fair'], order['price']):,.0f} at our list "
                       f"(at {order['price']:,}, fair {order['fair']:,.0f}), under "
                       f"{buy_rule.min_profit(equip=True, share=share):,.0f}: not worth a trip")
        return None, "equipment: the Equipment tab's rule decided it on the sending PC"
    if order.get("item_id") is not None and not traded(order["item_id"]):
        units, each = int(order.get("units") or order["bundle_size"]), order["price"] / order["bundle_size"]
        if npc_buy(order["item_id"], each, units):   # (an item we sell to an NPC: npc_buy)
            return units, "a buy to sell to an NPC"
        return 0, (f"not a buy to sell to an NPC ({units} x {each:,.0f}, NPC {npc_price(order['item_id']):,})"
                   if npc_price(order["item_id"]) > 1 else
                   "not an item we buy (trade_items.buy_ids; the sending PC hasn't pulled the list?)")
    if order.get("item_id") is not None and sr.ITEM_IS_CASH.get(order["item_id"]):
        import nx_trade
        if nx_trade.untradable(order["item_id"]):
            return 0, "an NX item untradable after a transaction (its record in the shop's packet, or its tooltip): never bought"
    items = feed()
    mf = rule_params() if items is not None else None
    row = items.get(order.get("item_id")) if items else None
    if row is not None:   # (our list price, the bid's and the profit's: buy_rule.list_fair, OWNER_DECISIONS 212)
        row = dict(row, fair=buy_rule.list_fair(row))
    if mf is None or row is None or row["kind"] == "equip piece" or not order.get("price") or not order.get("bundle_size"):
        return None, "the rule can't be applied here"
    if row["kind"] != "stackable" and (row.get("fair") or 0) < PIECE_MIN_FAIR:
        return 0, f"a piece with fair {row['fair'] or 0:,.0f}, under {PIECE_MIN_FAIR:,}: not worth a trip"
    each = order["price"] / order["bundle_size"]
    stackable = row["kind"] == "stackable"
    if not buy_rule.min_fair_ok(stackable, row.get("fair"), order.get("item_id")):   # (said plainly: a PC on older code sent it)
        return 0, f"a stackable with fair {row['fair'] or 0:,.0f}, under {buy_rule.STACK_MIN_FAIR:,}: not worth a trip"
    fair = buy_rule.trigger_fair(row)   # (a new item's is cut: buy_rule.NEW_CUTS)
    if not fair and row.get("fair"):   # (buy_rule.traded_enough: not NX, sales N x fair at most 1M)
        return 0, (f"sales N {row.get('s_n') or 0:.2f} x fair {row['fair']:,.0f} at most {buy_rule.TRADED_MIN:,}: "
                   f"too little traded")
    lot = int(order.get("units") or order["bundle_size"])
    nx = buy_rule.is_nx(row)   # (an NX piece: buy_rule.MIN_PROFIT_NX)
    if not buy_rule.lot_pays(stackable, fair, each, lot, order.get("item_id"), nx=nx, share=share):   # (said plainly: a PC on older code sent it)
        return 0, (f"a unit bringing {buy_rule.list_profit(fair, each):,.0f} at our list "
                   f"(at {each:,.0f}, fair {row['fair']:,.0f}), under "
                   f"{buy_rule.min_profit(nx, order.get('item_id'), share=share):,.0f} a unit: not worth a trip")
    want = buy_rule.units_trigger(mf, stackable, lot, fair, each,
                                  trading_mesos(mf), row.get("sigma_log10"), game_name(order.get("item_id"),
                                                                                       order.get("item_name")),
                                  item_id=order.get("item_id"), nx=nx, share=share)   # (an Etc item: its own curve, buy_rule.s_curve)
    if want <= 0 or (stackable and want < order["bundle_size"]):
        return 0, (f"declined by the buy rule here (the feed or M changed since it was sent?): margin "
                   f"{buy_rule.list_profit(row['fair'], each):,.0f} at {each:,.0f} (fair {row['fair']:,.0f}"
                   + (f", {fair:,.0f} for the trigger: a new NX item" if fair != row["fair"] else "") + ")")
    return want, "the rule buys it"


def stock_now():
    """[{item_id, units}]: the last stock record plus what was bought since (stock_held, item by item)."""
    ids = set()
    if _stock["rec"] is None:
        stock_held(0)   # (loads the record)
    if _stock["rec"]:
        ids |= {i["item_id"] for i in _stock["rec"]["items"] if i.get("item_id")}
    held_recent(0)      # (loads the buy log)
    ids |= {i for _, i, _ in _bought}
    return [{"item_id": i, "units": stock_held(i)} for i in ids if stock_held(i) > 0]


def _pull_feed():
    try:
        d, lm = sync_client.get_new(sync_client.load_config(), "/api/feed", _feed.get("lm") if _feed["meta"] else None,
                                    timeout=FEED_TIMEOUT_S)
        if d is not None:   # (None: the copy we hold is the server's)
            _feed["items"], _feed["meta"], _feed["lm"] = {r["item_id"]: r for r in d["items"]}, d["meta"], lm
    except Exception as e:   # keep the last one (its age decides)
        note(f"couldn't pull the pricing feed ({type(e).__name__}: {e})")


def take_prices(rows, snapshot_ms):
    """The rows of the feed the server sent with a claim (central_server.with_prices: the orders' items' price now)
    taken into our copy, so the order's check and the shop's at the trip's end use them; the rest of our copy as it
    is. A server too slow to answer sends none: our most recent copy decides (owner, 2026-12-06: "if the server is very
    lagged out just use the most recent price you have"). Not taken: no copy of ours yet (feed() pulls one), or rows
    older than ours."""
    held = (_feed["meta"] or {}).get("snapshot_ms")
    if _feed["meta"] is None or not rows or (held and snapshot_ms and snapshot_ms < held):
        return 0
    for k, row in rows.items():
        try:
            _feed["items"][int(k)] = row
        except (TypeError, ValueError):
            pass
    return len(rows)


def feed():
    """{item_id: row} of a fresh enough feed, or None (no feed, or too old: then nothing is decided)."""
    now = time.time()
    if now - _feed["pulled"] >= PULL_EVERY_S and sync_client.configured():
        _feed["pulled"] = now
        if _feed["meta"] is None:
            _pull_feed()
        else:   # (a newer one fetched meanwhile, this answer from the one held: the pull took ~0.5 s of an order's
            threading.Thread(target=_pull_feed, daemon=True).start()   # trip before its store close, 2026-12-04)
    m = _feed["meta"]
    if m is None:
        note("no pricing feed: buy check skipped")
        return None
    age = (now * 1000 - m["snapshot_ms"]) / 60000
    if age > MAX_AGE_MIN:
        note(f"the pricing feed is {age:.0f} min old (over {MAX_AGE_MIN}): buy check skipped")
        import alerts   # (owner, 2026-10-12: nothing is bought while the feed is stale: flagged at once)
        if now - _feed.get("alerted", 0.0) >= 60:
            _feed["alerted"] = now
            alerts.record("feed_stale", f"the pricing feed is {age:.0f} min old: this PC buys nothing until it's fresh "
                                        "(the central server's mm-refresh-fair, every 15 min; python deploy/setup_refresh_server.py --status)")
        return None
    return _feed["items"]


class TextItems:
    """The equipment table's items, each kept as its JSON text and parsed when it's looked up (owner, 2026-12-11: "what
    is using all that memory [in the runner]. and what is actually needed vs we can cut or tighten" / "Yes, build
    them"): parsed whole, the table took 65-78 MB in every runner for 12 MB of text (860 items, 27,000 stat groups),
    and every use reads one item: .get(str(item_id)) (equip_feed.decide, store.equip_fair). The last KEEP items looked
    up stay parsed (a page's offers ask for the same item again). The groups are read, never changed."""
    KEEP = 64

    def __init__(self, items):
        self._text = {k: json.dumps(v, separators=(",", ":")).encode() for k, v in items.items()}
        self._parsed = collections.OrderedDict()
        self._lock = threading.Lock()

    def get(self, key, default=None):
        with self._lock:
            v = self._parsed.get(key)
            if v is not None:
                self._parsed.move_to_end(key)
                return v
        text = self._text.get(key)
        if text is None:
            return default
        v = json.loads(text)
        with self._lock:
            self._parsed[key] = v
            while len(self._parsed) > self.KEEP:
                self._parsed.popitem(last=False)
        return v

    def __getitem__(self, key):
        v = self.get(key)
        if v is None:
            raise KeyError(key)
        return v

    def __contains__(self, key):
        return key in self._text

    def __iter__(self):
        return iter(self._text)

    def __len__(self):
        return len(self._text)

    def keys(self):
        return self._text.keys()


_EQUIP_LOCK = threading.Lock()   # (one pull at a time; a caller during a pull waits for it: the trip's background pull
                                 # left the table None to the store's NPC check meanwhile, which then took every piece
                                 # of equipment for an NPC sale, 2026-11-29 07:51)


def equip_table():
    """The equipment price table (equip_feed.py), pulled as the feed is; None when there's none or it's older than
    MAX_AGE_MIN (then no equipment is decided)."""
    with _EQUIP_LOCK:
        return _equip_table()


def _equip_table():
    now = time.time()
    if now - _equip["pulled"] >= PULL_EVERY_S and sync_client.configured():
        _equip["pulled"] = now
        try:
            t, lm = sync_client.get_new(sync_client.load_config(), "/api/equip-feed",
                                        _equip.get("lm") if _equip["table"] else None, timeout=FEED_TIMEOUT_S)
            if t is not None:   # (None: the copy we hold is the server's)
                _equip["table"], _equip["lm"] = dict(t, items=TextItems(t.get("items") or {})), lm
                del t
                mem_trim.trim(force=True)   # (the whole table was parsed once to split it: handed back)
        except Exception as e:   # keep the last one (its age decides)
            note(f"couldn't pull the equipment feed ({type(e).__name__}: {e})")
    t = _equip["table"]
    if not t or (now * 1000 - t["meta"]["snapshot_ms"]) / 60000 > MAX_AGE_MIN:
        return None
    return t


def note(msg):
    """A warning, printed once until it changes."""
    if _feed["warned"] != msg:
        _feed["warned"] = msg
        print(f"      buy check: {msg}", flush=True)


def verified(it):
    """Read exactly enough to act on: name, price and game item verified (the buy rule uses the item's fair price,
    not a copy's stats)."""
    return bool(it.get("name_checked") and it.get("price_checked") and it.get("item_id_checked")
                and it.get("item_id") is not None)


def _log(path, rec):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")


DIGIT_SLIPS = {"E": "6", "G": "6", "b": "6", "O": "0", "o": "0", "D": "0", "I": "1", "l": "1", "|": "1", "S": "5",
               "s": "5", "B": "8", "Z": "2", "z": "2", "g": "9"}   # OCR's letters for this box's digits ("90E" = 906)


def read_mesos(frame, anchor, right=80):
    """Our mesos, from the shop window's coin box (under the seller's name; it shows the visitor's own mesos: 2,355 ->
    956 after a 1,399 buy, 2026-10-11), by OCR: the box as drawn and cleaned to black on white, each at four sizes,
    letters OCR reads for digits mapped back; the first reading 3 of them agree on, else None. (A wrong
    reading only buys less, or gets the game's "not enough mesos"; the purchase box's total is checked anyway.)"""
    box = frame[anchor[1] + 73:anchor[1] + 88, anchor[0] - 4:anchor[0] + right]   # (right: our own store's box is
                                                                                    # wider; 77 cut its last digit)
    clean = np.where((box.max(axis=2) < 110)[..., None], 0, 255).astype(np.uint8).repeat(3, axis=2)
    votes = {}
    for img in (box, clean):
        for scale in (3, 4, 5, 6):
            big = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            t = sr.ocr_text(cv2.copyMakeBorder(big, 20, 20, 20, 20, cv2.BORDER_REPLICATE))
            d = "".join(DIGIT_SLIPS.get(c, c) for c in re.sub(r"[,.\s]", "", t))
            if d.isdigit():
                votes[int(d)] = votes.get(int(d), 0) + 1
                if votes[int(d)] >= 3:
                    return int(d)
    return None


_slots = {}


def upgrade_slots(item_id):
    """The item's enhancement slots from the game data (None: not known)."""
    if not _slots:
        import sqlite3
        _slots.update(equip_value.load_slots(sqlite3.connect(f"file:{sr.DB_PATH}?mode=ro", uri=True)))
    return _slots.get(item_id)


_trade = {}


def nx_blocked(item_id):
    """True for an NX item we must not buy: untradable after a transaction (its record in the shop's packet, or its
    tooltip: nx_trade.untradable), or an NX item neither says yet (fail closed: the scan reads it the first time it's seen; owner,
    2026-10-13: "we can't actually buy any items that is liek that or we won't be able to sell it")."""
    import nx_trade
    if not sr.ITEM_IS_CASH.get(item_id):
        return False
    return nx_trade.untradable(item_id) is not False


NX_TOOLTIP_TRIES = 4   # hovers at an NX item's row before its tooltip counts as unreadable (two heights, twice)


def nx_ready(hwnd, anchor, row, item_id, name):
    """(True, None) if this NX item may be bought. The packet first (owner, 2026-11-26: "packets are just the most
    accurate ... everything that can be packeted be done as a primary"): the item's record in the shop's packet
    (nx_trade.record_status: an Elizabeth Dress at 6,000, fair 56,638, was skipped for its tooltip on 2026-11-25),
    unless a tooltip read showed "Untradable after transaction" (never bought). No record (a shop read off the screen):
    its tooltip, read before by any PC, else hovered now (the row in the shop window open, on the first page), read,
    logged (nx_trade.learn) and decided on that ("if its tooltip is not logged, then log it. and then redecide").
    (False, why) if it's untradable, or nothing says. The cursor is left off the list (the buy's own row check reads
    the row)."""
    import nx_trade
    st = nx_trade.status(item_id)
    rec = nx_trade.record_status(item_id)
    if st is not True and rec is not None:
        return (False, "an NX item untradable after a transaction (its record in the shop's packet): never bought") if rec \
            else (True, None)
    if st is None and row < sr.VISIBLE_ROWS:
        import store   # (its park: the bottom bar below the cursor)
        left, top, _, _ = sr.client_rect(hwnd)
        store.park(hwnd)   # (off the list: the reference shot has no tooltip)
        time.sleep(0.25)
        ref = sr.grab(hwnd)
        a = sr.find_anchor(ref) or anchor
        for dy in (12, 24, 12, 24)[:NX_TOOLTIP_TRIES]:
            # (the second try glided to straight from the first, its reference kept: owner, 2026-10-18, "you don't have
            # to move mouse out of the way then move back"; gliding even on a FAST buy order trip: no tooltip for a jump)
            cx, cy = a[0] + sr.TEXT_X0 + 60, a[1] + sr.ROW_TOP + row * sr.ROW_H + dy
            sr.glide_to(left + cx, top + cy)
            got = None
            end = time.time() + 1.6
            while time.time() < end and got is None:
                time.sleep(0.15)
                got = sr.read_tooltip(sr.grab(hwnd), cx, cy, ref)
            if got is not None:
                ids = [e[0] for e in sr.GAME_ITEMS.get(name, []) if e[2]] or [item_id]
                st = nx_trade.learn(set(ids) | {item_id}, name, got[1], f"ch{sr.CHANNEL} buy check")
                print(f"      NX {name!r}: tooltip read now: " + ("UNTRADABLE after a transaction" if st else
                                                                "tradable"), flush=True)
                break
        store.park(hwnd)
        time.sleep(0.15)
    if st is None:
        return False, "an NX item whose tooltip couldn't be read (untradable after a transaction or not): not bought"
    if st:
        return False, "an NX item untradable after a transaction (its tooltip): never bought"
    return True, None


def npc_price(item_id):
    """The game's NPC price each for this item (0 when it has none: NX, a scroll's 1 is kept as 1)."""
    if not _npc:
        import sqlite3
        db = sqlite3.connect(f"file:{sr.DB_PATH}?mode=ro", uri=True)
        _npc.update((i, p or 0) for i, p in db.execute("SELECT item_id, npc_price FROM game_items"))
        _npc.setdefault(None, 0)
    return _npc.get(item_id, 0)


def npc_share(total):
    """The most an offer of an item we sell to an NPC pays per unit, as a share of its NPC price, for an offer whose
    units bring `total` at the NPC: NPC_CEILING, or less for a lot that would bring under NPC_MIN_PROFIT at it (0: no
    price brings that much). For the limit an order shows; npc_buy decides."""
    if total <= 0:
        return 0.0
    return max(0.0, min(NPC_CEILING, 1 - NPC_MIN_PROFIT / total))


def npc_buy(item_id, each, units):
    """True when `units` of an item at `each` are a buy to sell to an NPC: NPC_CEILING of its NPC price or less, and
    NPC_MIN_PROFIT or more over their cost there (in whole mesos: a lot bringing exactly that much is a buy)."""
    npc = npc_price(item_id)
    return npc > 1 and each <= NPC_CEILING * npc and units * (npc - each) >= NPC_MIN_PROFIT


# THE SHOP BEING READ (buy_rule.SHOP_MIN; owner, 2026-12-10 ~17:30, OWNER_DECISIONS 165): its offers' expected profit
# (orders sent, and the offers held), and the held ones: under their kind's full minimum a unit but over
# buy_rule.SHOP_SHARE of it, sent as orders of purpose "shop" once the total comes to SHOP_MIN. key: the shop (channel,
# room, seller, title); a new shop, or a page 1, starts it again. A shop read from the server's data comes in one call
# (packet_shop), one read on the screen a page at a time: the held ones are logged as not ordered at the end of each call
# (DRY_LOG), and again as ordered if a later page brings the shop to SHOP_MIN.
_SHOP = {"key": None, "total": 0.0, "held": []}


def _shop_for(first_slot, room, seller):
    """The shop being read (_SHOP), started again for a new shop or its first page."""
    key = (sr.CHANNEL, room, seller, sr.CURRENT_TITLE)
    if first_slot == 0 or _SHOP["key"] != key:
        _SHOP.update(key=key, total=0.0, held=[])
    return _SHOP


def _shop_release(shop, room, seller):
    """The held offers sent as orders (purpose "shop") once the shop's offers bring SHOP_MIN or more together."""
    if shop["total"] < buy_rule.SHOP_MIN or not shop["held"]:
        return
    held, shop["held"] = shop["held"], []
    for rec, it, row, units, each, held_before, ref in held:
        _held[it["item_id"]] = _held.get(it["item_id"], held_before) + units
        rec = {k: v for k, v in dict(rec, shop_total=round(shop["total"]), purpose="shop").items() if k != "_logged"}
        _log(DRY_LOG, rec)
        send_order(rec, it, row, units, each, room, seller, ref, purpose="shop")


def send_order(rec, it, row, units, each, room, seller, ref, purpose=None):
    """A buy order for the money account (orders.py, owner 2026-10-11): only from a shop the crawler opened (its sign
    point says where it is), never from a test page. purpose: "shop" for an offer bought for its shop's total
    (buy_rule.SHOP_MIN)."""
    import orders
    if not orders.sends_orders() or sr.CURRENT_SIGN is None:
        return False
    o = order_of(rec, it, row, units, each, room, seller, ref)
    if purpose:
        o["purpose"] = purpose
    orders.send(o)
    print(f"      BUY ORDER sent: {it['item_name']} slot {rec['slot']}: {units} x {each:,.0f}"
          + (f" (the shop's offers bring {rec.get('shop_total', 0):,} together)" if purpose == "shop" else ""), flush=True)
    return True


def order_of(rec, it, row, units, each, room, seller, ref):
    """The buy order of an offer the rule takes, in the shop being read (send_order, spot_buy)."""
    sign = sr.CURRENT_SIGN or (None, None)
    return {"machine": sync_client.load_config().get("machine"),
         "seen_at": datetime.now().astimezone().isoformat(timespec="milliseconds"),   # (to the ms: how fast the money
         # account reacts is measured from it, owner 2026-10-12)
         "channel": sr.CHANNEL, "room": room, "seller": seller, "title": sr.CURRENT_TITLE,
         "seller_id": sr.CURRENT_SELLER_ID,   # (the owner's account number: the shop by packets)
         "sign_x": sign[0], "sign_y": sign[1], "slot": rec["slot"], "item_id": it["item_id"],
         "item_name": it["item_name"], "price": it["price"], "bundle_size": it["bundle_size"],
         "units": units, "buy_limit": decided_limit(rec, row), "fair": row["fair"],
         "expected_profit": rec["expected_profit"], "serial": it.get("serial"),
         "low_key": low_key(it, row), "ref_image": ref() if callable(ref) else ref}


SPOT_LOWS_TIMEOUT_S = 3   # the patrol's ask of the server's lowest offers before a spot buy (from memory, a few ms)


def over_low_line(batch):
    """The ids of the spot-buy orders (batch: order_of's, each with its "id") the server's low line would refuse (owner,
    2026-12-13, order 4884 bought on the spot at 0.90 of the hour's lowest other offer: "Yes, add the check"; the line:
    low_offers.over_line, 12.5% under the lowest other offer of the last 60 minutes), asked of the server's memory as a
    store asks it (POST /api/lows), each order's key and price each as the server takes an order's
    (central_server._order_key). None: no answer within SPOT_LOWS_TIMEOUT_S, or no seller account number to leave the
    shop's own offers out by (bought as before; the server still writes the line's verdict on its order)."""
    import low_offers
    sid = batch[0].get("seller_id") if batch else None
    if sid is None:   # shortcut: /api/lows leaves a seller out by account number only; without it the shop's own listing
        return set()  # could be its "lowest other offer"
    keys = {}
    for o in batch:
        iid = int(o["item_id"])
        each = low_offers.price_each(iid, o["price"], o["bundle_size"])
        lk = str(o.get("low_key") or "")
        if each is not None:
            keys[o["id"]] = (lk if lk.startswith(f"{iid}|") else str(iid), each)
    if not keys:
        return set()
    try:
        import sync_client
        d = sync_client.post(sync_client.load_config(), "/api/lows",
                             {"keys": sorted({k for k, _ in keys.values()}), "exclude": sid}, timeout=SPOT_LOWS_TIMEOUT_S)
        lows = d["lows"]
    except (Exception, SystemExit):   # noqa: BLE001  (no server, no config: never in the way of the buy)
        return set()
    return {i for i, (k, each) in keys.items() if low_offers.over_line(each, lows.get(k) or {})}


def spot_buy(cands, first_slot, room, seller, hwnd, anchor):
    """The buyer's patrol (owner, 2026-12-13, OWNER_DECISIONS 203: "BUY on the SPOT. but add it as a buy order so server
    logs it after the fact"): the offers the rule takes in the shop being read, cands [(rec, it, row, units, each)],
    bought now the way an order's offers are in an open shop: from the list's first page (first_slot 0: the server's list
    read whole, or the screen's first page), all at once by room_crawler.buy_in_shop (each one's slot by the server's
    list, the list turned to its page, the most profitable first); on a later page read from the screen, from the rows
    shown (buy_order_now). Then each one's order goes to the server: done with its result when bought
    (orders.log_bought; its id in the buy record), else, unless the server's list says it's gone, as any order for the
    server to route (orders.send). One over the server's low line (over_low_line) isn't bought: its order goes out as
    any order, for the server to refuse. Returns [(order, outcome)]."""
    import orders
    import room_crawler
    import trade_items
    by_id, batch, rows = {}, [], {}
    for rec, it, row, units, each in cands:
        if trade_items.not_traded(it["item_id"]):
            continue
        k = -(len(by_id) + 1)   # (an id of its own until the server's: buy_in_shop keeps its orders apart by id)
        by_id[k] = order_of(rec, it, row, units, each, room, seller, lambda it=it: _row_ref(hwnd, anchor, it["position"]))
        batch.append(dict(by_id[k], id=k))
        rows[k] = it
    over = over_low_line(batch)
    batch = [o for o in batch if o["id"] not in over]
    tried = {}

    def after(r):   # (each try's record: only a buy sends now; a miss waits for buy_in_shop's second try)
        k = r.get("order_id")
        tried.setdefault(k, []).append(r.get("outcome") or f"not bought: {r.get('skipped')}")
        if k in by_id and r.get("outcome") == "bought":
            return orders.log_bought(by_id[k], f"bought {r['units']} at {r['price_each']:g}")
        return None
    if first_slot == 0 and batch:
        left = {o["id"] for o in room_crawler.buy_in_shop(hwnd, anchor, batch, room_crawler.SHOP_SINCE[0], room,
                                                          after=after)}
    else:
        left = set()
        for o in batch:
            buy_order_now(hwnd, anchor, o, rows[o["id"]]["position"], rows[o["id"]].get("quantity"), room, after=after)
            clear_box(hwnd)
    out = []
    for k, o in by_id.items():
        got = tried.get(k, [])
        if k in over:
            orders.send(o)   # (the server refuses it: "skipped: over the line", the Buyers tab's Low 60m)
            out.append((o, "over the low line: not bought (sent as an order, for the server to refuse)"))
        elif "bought" in got:
            out.append((o, "bought"))
        elif not got and k not in left:   # (the server's list of this shop has no such offer now: sold, nothing sent)
            out.append((o, "not bought: gone by the server's list"))
        else:
            orders.send(o)   # (not bought here: an order like a scraper's, for whichever account can go)
            out.append((o, f"{got[-1] if got else 'not reached'} (sent as an order)"))
    return out


def no_order(it, first_slot, room, seller, row, units, why):
    """An offer the buy rule takes that gets no order (sold before we read it, or skipped here: why) sent the buy order's
    way at the same moment, the Buyers tab's "no order" row (owner, 2026-12-09: "when we scan a shop it should immediately
    tell us a buy order or no-order and have them share a path"; was: a server pass over the uploaded shops, minutes late).
    The server keeps it beside the orders, never as one (central_server.post_orders)."""
    import orders
    if not orders.sends_orders() or sr.CURRENT_SIGN is None:   # (as an order: only from a shop the crawler opened)
        return
    slot = first_slot + it["position"] + 1
    orders.send({"machine": sync_client.load_config().get("machine"),
                 "seen_at": datetime.now().astimezone().isoformat(timespec="milliseconds"),
                 "channel": sr.CHANNEL, "room": room, "seller": seller, "seller_id": sr.CURRENT_SELLER_ID, "slot": slot,
                 "item_id": it["item_id"], "item_name": it["item_name"], "price": it["price"],
                 "bundle_size": it["bundle_size"], "units": units, "fair": row["fair"], "serial": it.get("serial"),
                 "low_key": low_key(it, row),   # (judged by the low line as an order: central_server._judge_no_order)
                 "no_order": why, "sold": bool(it.get("sold"))})
    print(f"      no order: {it['item_name']} slot {slot}: {why}", flush=True)


def npc_offer(it, each, slot, room, seller, hwnd=None, anchor=None):
    """An offer of an item we don't trade: sent as a buy order when it's a buy to sell to an NPC (npc_buy; a PC that
    sends orders, a shop the crawler opened)."""
    import orders
    units = int((it.get("quantity") or 0) or it["bundle_size"])
    if sr.CURRENT_SIGN is None or not orders.sends_orders() or not npc_buy(it["item_id"], each, units):
        return
    npc, sign = npc_price(it["item_id"]), sr.CURRENT_SIGN
    orders.send({"machine": sync_client.load_config().get("machine"),
                 "seen_at": datetime.now().astimezone().isoformat(timespec="milliseconds"), "channel": sr.CHANNEL,
                 "room": room, "seller": seller, "title": sr.CURRENT_TITLE, "sign_x": sign[0], "sign_y": sign[1],
                 "seller_id": sr.CURRENT_SELLER_ID, "slot": slot, "item_id": it["item_id"], "item_name": it["item_name"], "price": it["price"],
                 "bundle_size": it["bundle_size"], "units": units, "buy_limit": npc_share(npc * units) * npc,
                 "fair": npc, "expected_profit": round((npc - each) * units), "serial": it.get("serial"),
                 "purpose": "npc",   # (bought to sell to an NPC: the only things ever sold there, store.npc_sell)
                 "ref_image": _row_ref(hwnd, anchor, it["position"]) if hwnd is not None else None})
    print(f"      BUY ORDER sent (to sell to an NPC): {it['item_name']} slot {slot}: {units} x {each:,.0f} "
          f"(NPC {npc:,}, {(npc - each) * units:,.0f} more there)", flush=True)


_trade_gen = [None]   # (the game_items read-in _trade was made from: shop_reader.GAME_ITEMS_GEN)


def traded(item_id):
    """True if we buy this item (trade_items.buy_ids: NX items and the stat scrolls we buy, owner 2026-10-11 / 12; stars
    and bullets, 2026-11-19; the Etc and Use items, trade_items.is_etc, 2026-12-06; less trade_items.NOT_TRADED). Made
    again when game_items is read in again (a game patch's new items: shop_reader.game_items_current)."""
    if not _trade or _trade_gen[0] != sr.GAME_ITEMS_GEN[0]:
        import sqlite3
        import trade_items
        _trade.clear()
        _trade.update(trade_items.buy_ids(sqlite3.connect(f"file:{sr.DB_PATH}?mode=ro", uri=True)))
        _trade_gen[0] = sr.GAME_ITEMS_GEN[0]
    return item_id in _trade


def know_item(item_id):
    """An order's item our game_items hasn't (the sending PC's has: a game patch since ours was built): game_items built
    again from this display's game data, once per change of it (packet_shop.refresh_items), so the order is decided on
    the item as the scraper saw it (owner, 2026-12-14: "make sure traders can trade what scrapers send and all new items
    are automatically included"; order 5103, an Ascetic Path, turned down as "not an item we buy"). True when known."""
    if item_id is None or item_id in sr.ITEM_CATEGORIES or item_id in sr.ITEM_IS_CASH:   # (both read in together)
        return True
    import packet_shop
    return packet_shop.refresh_items(item_id, log=lambda s: print(s, flush=True))


def is_equip(item_id):
    """Regular equipment (not NX): priced and bought by the Equipment tab's rule (equip_feed.py), not by the feed."""
    return sr.ITEM_CATEGORIES.get(item_id) == "Equip" and not sr.ITEM_IS_CASH.get(item_id)


def is_test_order(order):
    return str(order.get("machine") or "").endswith(TEST_TAG)


def accepts_test_orders():
    """True only if config.local.json says "accept_test_orders": true (default off)."""
    try:
        cfg = json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return cfg.get("accept_test_orders") is True


def _test_orders(page, first_slot, hwnd, anchor, seller, room):
    """Buy this page's offer of each waiting test order (TEST_ORDERS), one bundle; each order is done after one
    look at its offer (bought or not). Returns the buy attempts made."""
    live, _ = settings()
    attempts = 0
    for o in list(TEST_ORDERS):
        for it in page:
            if it.get("sold") or not verified(it) or not it.get("bundle_size"):
                continue
            if (it["item_id"], it.get("price"), it["bundle_size"]) != (o["item_id"], o["price"], o["bundle_size"]):
                continue
            slot = first_slot + it["position"] + 1
            if seller != o["seller"] and slot != o["slot"]:
                continue
            rec = {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "channel": sr.CHANNEL, "room": room,
                   "seller": seller, "slot": slot, "item_id": it["item_id"], "name": it["item_name"], "kind": "test order",
                   "price_each": round(it["price"] / it["bundle_size"], 2), "bundle_size": it["bundle_size"],
                   "units": it["bundle_size"], "cost": it["price"], "test_order": o["id"], "order_machine": o["machine"],
                   "skipped": None}
            if it["price"] >= TEST_MAX_MESOS:
                rec["skipped"] = f"test order: the bundle costs {it['price']:,}, not under {TEST_MAX_MESOS}"
            elif not live:
                rec["skipped"] = "test order: buying is off on this PC (buy_live)"
            elif _stopped():
                rec["skipped"] = f"test order: buying stopped: {_stopped()}"
            else:
                available = (it.get("quantity") or 0) or it["bundle_size"]
                try:
                    rec["outcome"] = buy_row(hwnd, anchor, it["position"], 1, it["price"], available - it["bundle_size"],
                                             expect=it)
                except Exception as e:   # a box may be left open: closed, so the shop's reading carries on
                    _cancel(hwnd)
                    rec["outcome"] = f"error: {type(e).__name__}: {e}"
                attempts += 1
            _log(BUY_LOG, rec)
            print(f"      TEST ORDER {o['id']} (from {o['machine']}): {it['item_name']} slot {slot} at {it['price']:,}: "
                  f"{rec['skipped'] or rec.get('outcome')}", flush=True)
            TEST_ORDERS.remove(o)
            break
    return attempts


def _orders(page, first_slot, hwnd, anchor, seller, room):
    """The careful way's buy (room_crawler.crawl_room for the orders fast_order_visit couldn't reach): this page's
    offer of each such order, bought as sent (buy_order_now). Until 2026-11-25 nothing bought them there: order 124
    read its offer in the shop, "WOULD BUY (dry run)", and was reported not seen. Returns the buy attempts made."""
    attempts = 0
    for o in sorted(ORDERS, key=lambda o: -(o.get("expected_profit") or 0)):   # (the most profitable first, as
        #  room_crawler.next_order: owner, 2026-12-10, "in order from most expected profit")
        for it in page:
            if it.get("sold") or not verified(it) or not it.get("bundle_size"):
                continue
            if (it["item_id"], it.get("price"), it["bundle_size"]) != (o["item_id"], o["price"], o["bundle_size"]):
                continue
            if seller != o["seller"] and first_slot + it["position"] + 1 != o["slot"]:
                continue
            outcome = buy_order_now(hwnd, anchor, o, it["position"], it.get("quantity"), room)
            print(f"      BUY {outcome}: {o['item_name']} slot {first_slot + it['position'] + 1} (order {o['id']}, "
                  "the careful way)", flush=True)
            clear_box(hwnd)
            ORDERS.remove(o)
            attempts += 1
            break
    return attempts


def on_page(page, first_slot, hwnd, anchor, seller, room):
    """shop_reader.BUY_HOOK: called at the end of each page of a shop being read. Returns the number of buy attempts
    made (live; 0 in a dry run): the page may have changed (shop_reader then looks at it again before turning it)."""
    if TEST_ORDERS:
        tried = _test_orders(page, first_slot, hwnd, anchor, seller, room)
        if tried:
            return tried   # (the page changed: shop_reader looks again and calls this with the new page)
    if ORDERS:
        tried = _orders(page, first_slot, hwnd, anchor, seller, room)
        if tried:
            return tried
    if own_store(seller):
        return 0   # (our other money account's store: never bought from, nor sent as an order)
    # (an offer this PC sees is never bought here, only sent as an order or logged: buys come from orders alone, owner
    #  2026-11-24; a buy-order runner that opens a shop for its order buys only that order's offer: _test_orders, buy_order_now)
    live, keep_trying = False, settings()[1]
    mesos, mesos_read = None, False   # (read when an offer first qualifies; None: unknown, the game's message decides)
    if live and not mesos_confirmed():
        # (no confirmed reading yet, e.g. a fresh start: read on every page until two agree, so a low balance starts a
        # swap without waiting for a deal; desk2, 2026-10-13: Thrifty at 102 mesos never asked, its mesos None. Before
        # the feed check: with a stale feed it never read them and never asked, 2026-10-13 20:42)
        mesos, mesos_read = checked_mesos(hwnd, anchor), True
        if mesos is not None:
            _refused["cost"] = None
            set_mesos(mesos, "read")
    items = feed()
    if items is None:
        return 0
    if live and _stopped():
        note(f"buying stopped: {_stopped()}")
        return 0
    n = attempts = 0
    spot = []   # (the buyer's patrol: what the rule takes, bought on the spot after the page: spot_buy)
    shop = _shop_for(first_slot, room, seller)
    for it in page:
        if not it.get("price") or not it.get("bundle_size") or not verified(it):
            continue
        half = False   # (over SHOP_SHARE of its kind's minimum a unit, under the whole: bought for its shop's total only)
        gone = bool(it.get("sold"))   # (sold before we read it: judged the same, a "no order" if the rule takes it)
        each = it["price"] / it["bundle_size"]
        if it.get("expires_at"):   # (a copy the shop's packet says expires: time-limited, never traded, OWNER_DECISIONS 34)
            continue
        eq = None
        if is_equip(it["item_id"]):
            # The Equipment tab's rule (equip_feed.py; owner, 2026-11-21): a copy priced from 3+ identical sales (equip_feed.IDENT_MIN), fair
            # 100,000+ (equip_feed.MIN_FAIR), at or under its S-curve bid. Time-limited copies never; unread stats never (fail closed).
            tab = equip_table()
            if tab is None or not it.get("stats_checked"):
                continue
            ok, why, eq = equip_feed.decide(tab, it["item_id"], it.get("stats"), each, seller, it.get("serial"))
            if not ok and eq is None and not gone:   # (a copy the Equipment tab doesn't price: one we don't trade)
                npc_offer(it, each, first_slot + it["position"] + 1, room, seller, hwnd, anchor)
            # (a new item: its bid and fair cut by the hours since its first sale, the feed's; buy_rule.NEW_CUTS)
            share = buy_rule.new_share("Equipment", ((items or {}).get(it["item_id"]) or {}).get("first_seen_ms"),
                                       time.time() * 1000)
            if ok and each > eq["bid"] * share:
                ok, why = False, f"a new item: over the bid cut {(1 - share) * 100:.0f}% to {eq['bid'] * share:,.0f}"
            if ok and not buy_rule.lot_pays(False, eq["sell"] * share, each, equip=True):   # (buy_rule.MIN_PROFIT_TOP)
                if buy_rule.lot_pays(False, eq["sell"] * share, each, equip=True, share=buy_rule.SHOP_SHARE):
                    half = True   # (counted toward its shop's SHOP_MIN)
                else:
                    ok, why = False, (f"brings {buy_rule.list_profit(eq['sell'] * share, each):,.0f} at our list, under the "
                                      f"{buy_rule.min_profit(equip=True, share=buy_rule.SHOP_SHARE):,.0f} an equipment "
                                      f"copy needs even in a shop of {buy_rule.SHOP_MIN:,}+ "
                                      f"({buy_rule.MIN_PROFIT_TOP:,} alone)")
            if not ok:
                if eq and not gone and each <= NEAR_MISS * eq["bid"]:
                    print(f"      near miss (equipment): {it['item_name']} slot {first_slot + it['position'] + 1} at "
                          f"{each:,.0f}: {why} (fair {eq['fair']:,.0f}, {eq['n']} identical sales)", flush=True)
                continue
            if not EQUIP_LIVE and not gone:   # (logged only: never bought nor sent as an order; no mesos read for it)
                _log(DRY_LOG, {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "channel": sr.CHANNEL,
                               "room": room, "seller": seller, "slot": first_slot + it["position"] + 1,
                               "item_id": it["item_id"], "name": it["item_name"], "kind": "equip piece",
                               "price_each": each, "serial": it.get("serial"), "equip": eq,
                               "skipped": "equipment buying is off (buyer.EQUIP_LIVE)"})
                print(f"      WOULD BUY (equipment, off): {it['item_name']} slot {first_slot + it['position'] + 1} at "
                      f"{each:,.0f} (fair {eq['fair']:,.0f}, bid {eq['bid']:,.0f}, {eq['n']} identical sales)", flush=True)
                continue
            # (its fair, the order's too: what it sells for, equip_feed's "sell"; owner, 2026-11-26)
            row = {"kind": "equip piece", "fair": eq["sell"], "buy_limit": eq["bid"], "sell_at": eq["sell"],
                   "sigma_log10": None, "stock_cap": None, "n_sales": None}
        else:
            if not traded(it["item_id"]):
                if not gone:
                    npc_offer(it, each, first_slot + it["position"] + 1, room, seller, hwnd, anchor)
                continue   # only NX items, the stat scrolls, stars and the owner's Etc items (trade_items.buy_ids)
            row = items.get(it["item_id"])
            if row is None:
                continue   # the model can't price this item
            row = dict(row, fair=buy_rule.list_fair(row))   # (our list price, the bid's, the profit's and the order's:
            #                                                 buy_rule.list_fair, OWNER_DECISIONS 212)
            if row["kind"] == "equip piece":
                continue   # (another piece, e.g. a chair: no rule for it, never bought)
            if row["kind"] != "stackable" and (row.get("fair") or 0) < PIECE_MIN_FAIR:
                continue   # (a piece, NX or a set of stars, under 40,000 fair: not worth a trip; PIECE_MIN_FAIR)
        held = stock_held(it["item_id"]) if live else _held.get(it["item_id"], 0)
        available = (it.get("quantity") or 0) or it["bundle_size"]
        mf = rule_params() if row["kind"] != "equip piece" else None
        want = None
        if eq is not None:
            want = 1   # (one copy: the rule decided above)
        elif mf is not None:
            # The rule by trading mesos (buy_rule.py): how many units; 0 = not a buy. A PC that sends orders holds no
            # stock: the most the rule would buy at any stack the money account might hold.
            M = trading_mesos(mf)
            stackable = row["kind"] == "stackable"
            want = buy_rule.units_trigger(mf, stackable, int(available), buy_rule.trigger_fair(row), each, M, row.get("sigma_log10"),
                                          game_name(it["item_id"], it["item_name"]), item_id=it["item_id"],
                                          nx=buy_rule.is_nx(row), share=buy_rule.SHOP_SHARE)
            if want <= 0 or (stackable and want < it["bundle_size"]):
                if not gone:
                    near_miss(it, first_slot, row, mf, stackable, each, M)
                continue
            half = not buy_rule.lot_pays(stackable, buy_rule.trigger_fair(row), each, int(available), it["item_id"],
                                         nx=buy_rule.is_nx(row))   # (a buy for its shop's total only)
        else:
            continue   # (no rule for it, e.g. an equipment piece: never bought; no fallback to the feed's buy_limit)
        if gone:
            if not half:   # (a shop-total offer gone: never a buy on its own, no "no order" row)
                no_order(it, first_slot, room, seller, row, min(want, available) if want else available,
                         "sold before we read it")
            continue
        cap = row.get("stock_cap")   # (None: no stock limit)
        room_units = float("inf") if cap is None else max(0.0, cap - held)
        if want is not None:
            room_units = min(room_units, want)
        if live and not mesos_read:
            mesos, mesos_read = checked_mesos(hwnd, anchor), True
            if mesos is not None:
                _refused["cost"] = None   # (a reading: it decides now)
                set_mesos(mesos, "read")
        if row["kind"] == "stackable":   # the whole offer (or the rule's units), up to the stock limit, as our mesos pay for
            fits = min(int(available // it["bundle_size"]), int(room_units // it["bundle_size"] + 1e-9)
                       if room_units != float("inf") else 10 ** 9)
            bundles = fits
            if live and mesos is not None:
                bundles = min(bundles, int(mesos // it["price"]))
            elif live and _refused["cost"] is not None:   # unreadable mesos, but less than the least the game refused
                bundles = min(bundles, int((_refused["cost"] - 1) // it["price"]))
            if live and not bundles and fits and keep_trying:
                bundles = 1   # can't pay for one: tried anyway, to meet the game's "not enough mesos" (owner, 2026-10-11)
        else:                            # a piece, if the stock limit has room for it
            bundles = fits = 1 if room_units >= 1 - 1e-9 else 0
        units = bundles * it["bundle_size"]
        rec = {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "channel": sr.CHANNEL, "room": room,
               "seller": seller, "slot": first_slot + it["position"] + 1, "item_id": it["item_id"], "name": it["item_name"],
               "kind": row["kind"], "price_each": round(each, 2), "bundle_size": it["bundle_size"], "available": available,
               "fair": row["fair"], "buy_limit": row["buy_limit"], "sell_at": row["sell_at"], "sigma_log10": row["sigma_log10"],
               "below_fair_pct": round(100 * (1 - each / row["fair"]), 1), "stock_cap": row["stock_cap"], "held_before": held,
               "units": units, "cost": round(units * each), "expected_profit": round(buy_rule.list_profit(row["fair"], each, units)),
               "feed_snapshot_ms": _feed["meta"]["snapshot_ms"], "mesos_before": mesos, "skipped": None,
               "item_fair": row.get("item_fair"), "copy_factor": row.get("copy_factor"), "equip": eq}
        if mf is not None:   # (the S-curve's numbers, and the profit at our store's price)
            rec.update(rule="mesos", rule_M=M,
                       rule_limit=round(buy_rule.limit_price(mf, row["kind"] == "stackable", buy_rule.trigger_fair(row), M,
                                                             game_name(it["item_id"], it["item_name"]),
                                                             item_id=it["item_id"]), 1),
                       rule_units=want, margin_each=round(buy_rule.list_profit(row["fair"], each), 1),
                       expected_profit=round(buy_rule.list_profit(row["fair"], each, units)),
                       price_to_fair=round(each / row["fair"], 4) if row["fair"] else None)
        short = (f"not enough mesos ({mesos:,})" if mesos is not None else
                 f"not enough mesos (the game refused {_refused['cost']:,})" if _refused["cost"] is not None else None)
        min_sales = buy_rule.MIN_SALES   # (the saved parameter, owner 2026-10-17: kept; was the feed's min_sales)
        if min_sales is not None and row.get("n_sales") is not None and row["n_sales"] < min_sales:
            # (owner, 2026-10-11: as the backtest, an item isn't bought before min_sales of its sales are known)
            rec["skipped"] = f"fewer than {min_sales} sales of the item known ({row['n_sales']})"
        elif not units:
            rec["skipped"] = (f"stock limit reached ({held:g} of {cap:g} held)" if room_units < it["bundle_size"]
                              else short if live and short and row["kind"] == "stackable" else "no whole bundle")
        elif live and not keep_trying and mesos is not None and it["price"] > mesos:
            rec["skipped"] = short
        elif live and not keep_trying and mesos is None and _refused["cost"] is not None and rec["cost"] >= _refused["cost"]:
            rec["skipped"] = short
        if not rec["skipped"] and units and sr.ITEM_IS_CASH.get(it["item_id"]):
            # (an NX deal: bought only if tradable after a transaction; its tooltip read now if this PC hasn't yet, so a
            # good buy isn't skipped for want of it; owner, 2026-10-13: "read tool tip if havent yet. then buy it if its
            # is tradable. don't skip good buys". Also before a PC sends it as a buy order.)
            ok, why = nx_ready(hwnd, anchor, it["position"], it["item_id"], it["item_name"])
            if not ok:
                rec["skipped"] = why
        trace = _new_trace("trigger", dict(rec, live=live, position=it["position"], page_first_slot=first_slot,
                                           bundles=bundles), hwnd)
        rec["trace"] = trace.dir if trace else None
        if not live and half:
            # (under its kind's minimum a unit but over SHOP_SHARE of it: counted toward the shop's SHOP_MIN, held until
            #  the shop's offers come to it, then sent with the rest: _shop_release)
            _end_trace(trace, f"dry run: {'skipped: ' + rec['skipped'] if rec['skipped'] else 'counted toward the shop'}")
            if rec["skipped"] or not units:
                _log(DRY_LOG, rec)
                continue
            import orders
            ref = _row_ref(hwnd, anchor, it["position"]) if orders.sends_orders() and sr.CURRENT_SIGN is not None else None
            shop["held"].append((rec, it, row, units, each, held, ref))   # (its row as shown now: a later page turns it)
            shop["total"] += rec["expected_profit"]
            print(f"      shop check: {it['item_name']} slot {rec['slot']}: {units} x {each:,.0f} brings "
                  f"{rec['expected_profit']:,} (a unit {buy_rule.list_profit(row['fair'], each):,.0f}, under its "
                  f"minimum alone): counted toward the shop's {buy_rule.SHOP_MIN:,}, {shop['total']:,.0f} so far",
                  flush=True)
            _shop_release(shop, room, seller)
            n += 1
            continue
        if not live:
            _end_trace(trace, f"dry run: {'skipped: ' + rec['skipped'] if rec['skipped'] else 'would buy'}")
            if units:
                _held[it["item_id"]] = held + units
            _log(DRY_LOG, rec)
            import orders
            if not rec["skipped"] and units and orders.PATROL[0]:
                # (the buyer's patrol: bought on the spot once the page is read, its order sent after the fact,
                #  OWNER_DECISIONS 203)
                spot.append((rec, it, row, units, each))
                n += 1
                continue
            if not rec["skipped"] and units:
                # A PC without the mesos: the money account buys it (orders.py, owner 2026-10-11)
                send_order(rec, it, row, units, each, room, seller, lambda it=it: _row_ref(hwnd, anchor, it["position"]))
                shop["total"] += rec["expected_profit"]   # (the shop's total: its held offers go once it reaches SHOP_MIN)
                _shop_release(shop, room, seller)
            elif rec["skipped"]:
                no_order(it, first_slot, room, seller, row, units or available, rec["skipped"])
            print(f"      WOULD BUY (dry run): {it['item_name']} slot {rec['slot']}: {units} x {each:,.0f} "
                  f"(fair {row['fair']:,.0f}, limit {decided_limit(rec, row):,.0f}, {rec['below_fair_pct']}% below fair)"
                  + (f" ; skipped: {rec['skipped']}" if rec["skipped"] else f" ; cost {rec['cost']:,}, expected profit "
                     f"{rec['expected_profit']:,} after the 3% fee"), flush=True)
            n += 1
            continue
        if rec["skipped"]:
            _end_trace(trace, f"skipped: {rec['skipped']}", hwnd)
            _log(BUY_LOG, rec)
            print(f"      buy skipped: {it['item_name']} slot {rec['slot']}: {rec['skipped']}", flush=True)
            if live and short and rec["skipped"] == short:   # (we can't pay for it: the shop may; owner, 2026-10-14)
                for_shop(rec, it, row, room, seller, (fits if row["kind"] == "stackable" else 1) * it["bundle_size"],
                         ref=lambda it=it: _row_ref(hwnd, anchor, it["position"]))
            continue
        if _stopped():   # (stopped by a box earlier on this page: nothing more is bought)
            rec["outcome"] = f"buying stopped: {_stopped()}"
            _end_trace(trace, rec["outcome"], hwnd)
            _log(BUY_LOG, rec)
            break
        _TRACE[0] = trace
        try:
            try:
                rec["outcome"] = _buy_fast(hwnd, anchor, it["position"], bundles, it["price"], available - units,
                                           expect=it)
            except Exception as e:   # a box may be left open: closed, so the shop's reading carries on
                _tr(f"error: {type(e).__name__}: {e}", sr.grab(hwnd))
                _cancel(hwnd)
                rec["outcome"] = f"error: {type(e).__name__}: {e}"
            import room_crawler as _rc
            if _rc.retry_worth(rec["outcome"]) and clear_box(hwnd):
                # (owner, 2026-10-15: a failed buy doesn't end it: the row read again by buy_row; still offered -> bought)
                print(f"      BUY {rec['outcome']}: {it['item_name']} slot {rec['slot']}: trying once more", flush=True)
                _tr(f"once more after: {rec['outcome']}", sr.grab(hwnd))
                try:
                    rec["outcome"] = _buy_fast(hwnd, anchor, it["position"], bundles, it["price"], available - units,
                                               expect=it)
                except Exception as e:   # noqa: BLE001
                    _tr(f"error: {type(e).__name__}: {e}", sr.grab(hwnd))
                    _cancel(hwnd)
                    rec["outcome"] = f"error: {type(e).__name__}: {e}"
                clear_box(hwnd)
        finally:
            _TRACE[0] = None
        _end_trace(trace, rec["outcome"], hwnd)
        attempts += 1
        if rec["outcome"] == "bought":
            _bought.append((time.time(), it["item_id"], units))
            n += 1
            mesos = None if mesos is None else mesos - bundles * it["price"]   # (what's left, for the next offer)
            rec["mesos_after"] = mesos
            if mesos is not None:
                set_mesos(mesos, "spent")
            elif LAST_MESOS[0] is not None:
                set_mesos(max(0, LAST_MESOS[0] - bundles * it["price"]), "spent")
        elif out_of_mesos(rec["outcome"]):
            # (we couldn't pay rec["cost"]: if the reading said we could, it was wrong; from now on the refusals decide,
            # until the next page's reading)
            for_shop(rec, it, row, room, seller, (fits if row["kind"] == "stackable" else 1) * it["bundle_size"],
                         ref=lambda it=it: _row_ref(hwnd, anchor, it["position"]))
            mesos = None
            _refused["cost"] = min(_refused["cost"] or rec["cost"], rec["cost"])
            if rec["cost"] <= STORE_AT_MESOS:   # (we have less than that: low)
                set_mesos(rec["cost"] - 1, "refused")
        _log(BUY_LOG, rec)
        print(f"      BUY {rec['outcome']}: {it['item_name']} slot {rec['slot']}: {units} x {each:,.0f} "
              f"(fair {row['fair']:,.0f}, limit {row['buy_limit']:,.0f})", flush=True)
    if spot:
        for o, outcome in spot_buy(spot, first_slot, room, seller, hwnd, anchor):
            print(f"      BUY {outcome} (on the spot, the buyer's patrol): {o['item_name']} slot {o['slot']}: "
                  f"{o['units']} x {o['price'] / o['bundle_size']:,.0f} (fair {o['fair']:,.0f}, expected profit "
                  f"{o['expected_profit']:,})", flush=True)
        clear_box(hwnd)
    new = [h for h in shop["held"] if not h[0].get("_logged")]
    for h in new:   # (a shop read a page at a time may still bring more on its next page: then logged again, ordered)
        _log(DRY_LOG, dict(h[0], skipped=f"the shop's offers bring {shop['total']:,.0f} together, under "
                                         f"{buy_rule.SHOP_MIN:,} (buy_rule.SHOP_MIN)"))
        h[0]["_logged"] = True
    if shop["held"]:
        print(f"      shop check: {len(shop['held'])} offer(s) under their minimum alone, the shop's offers "
              f"{shop['total']:,.0f} together so far, under {buy_rule.SHOP_MIN:,}: no order for them", flush=True)
    return attempts if live else 0


NEAR_MISS = 1.10   # an offer priced under this x the trigger's limit that isn't a buy: logged (near_miss)


def near_miss(it, first_slot, row, mf, stackable, each, M):
    """An offer close to the trigger that it didn't buy: a line with the numbers that decided it (owner, 2026-10-15:
    "not acted on, i don't understand why were they not": the live feed's fair, the limit it gives and the feed's age,
    so every "why not" can be answered afterwards, tools/missed_triggers.py; the server keeps these lines)."""
    try:
        lim = buy_rule.limit_price(mf, stackable, buy_rule.trigger_fair(row), M, game_name(it["item_id"], it["item_name"]),
                                   item_id=it["item_id"])
        if not lim or each > NEAR_MISS * lim:
            return
        age = (time.time() * 1000 - _feed["meta"]["snapshot_ms"]) / 60000
        lot = int((it.get("quantity") or 0) or it["bundle_size"]) if stackable else 1
        if each <= lim and not buy_rule.lot_pays(stackable, buy_rule.trigger_fair(row), each, lot, it["item_id"],
                                                 nx=buy_rule.is_nx(row), share=buy_rule.SHOP_SHARE):
            # (under the price limit, but a unit brings too little even toward a shop's total: buy_rule.min_profit)
            need = buy_rule.min_profit(buy_rule.is_nx(row), it["item_id"])
            print(f"      buy check: not a buy: {it['item_name']} slot {first_slot + it['position'] + 1}: {lot} x {each:,.0f}, "
                  f"a unit brings {buy_rule.list_profit(buy_rule.trigger_fair(row), each):,.0f} at our list, under the "
                  f"{need:,} a unit needs ({buy_rule.SHOP_SHARE * need:,.0f} in a shop of {buy_rule.SHOP_MIN:,}+; "
                  f"limit {lim:,.0f}, fair {row['fair']:,.0f}, feed {age:.0f} min old)", flush=True)
            return
        print(f"      buy check: not a buy: {it['item_name']} slot {first_slot + it['position'] + 1}: 1 x {each:,.0f} "
              f"(limit {lim:,.0f}, fair {row['fair']:,.0f}, feed {age:.0f} min old)", flush=True)
    except Exception:   # noqa: BLE001  (a log line only: never in the way of buying)
        pass


def decided_limit(rec, row):
    """The limit that decided the buy, for its order and log line: the buy rule's (buy_rule.limit_price, rec's
    rule_limit), else the row's (an equipment piece: its S-curve bid). Not the feed's buy_limit, which decides nothing
    (2026-11-28, order 319: 60,000 under the rule's 60,358 read as over its "limit" 57,419, the feed's 0.75 x fair)."""
    return rec.get("rule_limit") or row["buy_limit"]


def low_key(it, row):
    """An equipment order's copy as the server's lowest-offer store names it (low_offers.key_of on the stats the scan
    uploads; owner, 2026-12-09: the buy line against identical copies only). None for anything else: the server goes by
    the item id."""
    import low_offers
    return low_offers.key_of(it["item_id"], it.get("stats"), True) if row["kind"] == "equip piece" else None


def for_shop(rec, it, row, room, seller, units, ref=None):
    """A deal this buyer can't pay for: a buy order for the other money account only, shop or not (owner, 2026-10-14:
    "it should make the shop if they have enough mesos to go close the store and buy it"; money_swap.shop_loop closes
    the store and buys it if its mesos cover it. 2026-10-15: also when the other is a buyer too, no shop: on 10-14 12:56
    to 17:32 Thrifty, at 2,341 mesos, skipped 14 deals while AMWF had mesos; the other buyer's order poll counts the
    orders for it). Not sent while the other isn't running, or when its last mesos reading says it can't pay either.
    Returns True if one was sent."""
    import money_swap
    import orders
    st = money_swap._last["state"]
    if not money_swap.dual() or st is None or not units or sr.CURRENT_SIGN is None:
        return False
    me = money_swap.account()
    shop = money_swap.order_to(st, units // it["bundle_size"] * it["price"])   # (two accounts: the partner; three:
    if shop is None or me in money_swap.shops(st) or not money_swap.running(st, shop):   # the richest other that can pay)
        return False
    theirs = ((st.get("accounts") or {}).get(shop) or {}).get("mesos")
    if theirs is not None and theirs < units // it["bundle_size"] * it["price"]:
        return False
    whom = "the shop" if shop in money_swap.shops(st) else "the other buyer"
    sign = sr.CURRENT_SIGN
    orders.send({"machine": sync_client.load_config().get("machine"),
                 "seen_at": datetime.now().astimezone().isoformat(timespec="milliseconds"),
                 "channel": sr.CHANNEL, "room": room, "seller": seller, "title": sr.CURRENT_TITLE,
                 "seller_id": sr.CURRENT_SELLER_ID,
                 "sign_x": sign[0], "sign_y": sign[1], "slot": rec["slot"], "item_id": it["item_id"],
                 "item_name": it["item_name"], "price": it["price"], "bundle_size": it["bundle_size"], "units": units,
                 "buy_limit": decided_limit(rec, row), "fair": row["fair"],
                 "expected_profit": round(buy_rule.list_profit(row["fair"], rec["price_each"], units)), "for_account": shop,
                 "serial": it.get("serial"), "low_key": low_key(it, row), "ref_image": ref() if ref else None})
    print(f"      BUY ORDER for {whom} ({shop}) sent: {it['item_name']} slot {rec['slot']}: {units} x "
          f"{rec['price_each']:,.0f} (we can't pay for it)", flush=True)
    try:   # (OWNER_DECISIONS 31: a deal we couldn't pay for makes us the shop when there's none)
        money_swap._last["couldnt_afford_at"] = time.time()
    except Exception:   # noqa: BLE001
        pass
    return True


def own_store(seller):
    """True if the seller is one of our own characters (money_swap.ACCOUNTS and trade_items.OUR_SELLERS: AMWF, Thrifty,
    Brahma, Counterfeits): its store sells our own stock, buying it back pays the 3% fee for nothing (review L5,
    2026-10-12)."""
    import money_swap
    import trade_items
    return (seller or "").strip().lower() in {a.lower() for a in tuple(money_swap.ACCOUNTS) + trade_items.OUR_SELLERS}


def clear_box(hwnd):
    """A message box left open before a buy (a failed buy's own box, a game message such as "The room could not be
    found."): closed with Esc only, never its OK (a purchase box's OK buys; Esc cancels it). True if none is open now.
    Owner, 2026-10-15: orders 442/443 were lost because the first buy's box stayed open and every later buy in that
    shop refused to click ("a message box is already open")."""
    import room_crawler as rc
    try:
        rc.dismiss_popup(hwnd, allow_ok=False)
    except Exception:   # noqa: BLE001  (BoxLeftOpen: still there after the Escs)
        return False
    return rc.popup_ok_button(sr.grab(hwnd)) is None


def buy_order_now(hwnd, anchor, order, row, quantity, room, listed=False, after=None):
    """A buy order's offer, bought on the spot (owner, 2026-10-12: "don't re-assess the buy, just buy it asap"): the
    order's units, as many as are still offered (the buy rule decided them on the sending PC, and here before the trip:
    order_units), from the row shown now. Not re-decided and no mesos read first (the game says if they're short);
    still buy_row's own checks before its click: the row is the order's offer (same bundle, price and name, row_matches)
    and not sold, and the total the game asks is the one expected. Logged as any buy (BUY_LOG: the stock, the profit
    ledger, the order's outcome). listed: the server's list says this row is the offer (packet_shop.order_slot) and its
    page is shown: no reading of the row refuses it (owner, 2026-11-26: "if packets fully agree then you should buy";
    order 155's cut name "...Gl..." read "...GI..." lost it). after(rec): called with the record once it has its
    outcome, before it is logged; what it returns, the order's id (spot_buy: the order sent after the fact). Returns the
    outcome."""
    live, _ = settings()
    if own_store(order.get("seller")):
        return "not bought: our own money account's store"
    bundle = order["bundle_size"]
    available = quantity or bundle
    test = is_test_order(order)
    bundles = min(int(order.get("units") or bundle), int(available)) // bundle
    if test:   # (a test order: as many bundles as it asks for while they cost under TEST_MAX_MESOS together)
        bundles = min(bundles, max(1, (TEST_MAX_MESOS - 1) // max(1, order["price"])))
    units = bundles * bundle
    each = order["price"] / bundle
    row_feed = ((_feed["items"] or feed()) or {}).get(order["item_id"]) or {}
    rec = {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "channel": sr.CHANNEL, "room": room,
           "seller": order["seller"], "slot": order["slot"], "item_id": order["item_id"], "name": order["item_name"],
           "kind": row_feed.get("kind"), "price_each": round(each, 2), "bundle_size": bundle, "available": available,
           "fair": order.get("fair"), "buy_limit": order.get("buy_limit"), "sell_at": row_feed.get("sell_at"),
           "below_fair_pct": round(100 * (1 - each / order["fair"]), 1) if order.get("fair") else None,
           "held_before": stock_held(order["item_id"]) if live else None, "units": units, "cost": round(units * each),
           "expected_profit": round((order.get("expected_profit") or 0) * units / max(1, int(order.get("units") or 1))),
           "mesos_before": LAST_MESOS[0], "skipped": None, "order_id": order["id"], "order_machine": order.get("machine"),
           "rule": "order (bought as sent)", "purpose": order.get("purpose"), "serial": order.get("serial")}
    if test:
        rec.update(kind="test order", test_order=order["id"])
    if test and not accepts_test_orders():
        rec["skipped"] = "test order: this PC doesn't accept them (accept_test_orders)"
    elif test and bundles * order["price"] >= TEST_MAX_MESOS:
        rec["skipped"] = f"test order: it costs {bundles * order['price']:,}, not under {TEST_MAX_MESOS}"
    elif not live:
        rec["skipped"] = "buying is off on this PC (buy_live)"
    elif _stopped():
        rec["skipped"] = f"buying stopped: {_stopped()}"
    elif not bundles:
        rec["skipped"] = "no whole bundle left"
    if not rec["skipped"] and sr.ITEM_IS_CASH.get(order["item_id"]):   # (an NX order: its tooltip read first if not yet)
        ok, why = nx_ready(hwnd, anchor, row, order["item_id"], order["item_name"])
        if not ok:
            rec["skipped"] = why
    trace = _new_trace("order", dict(rec, row=row, bundles=bundles), hwnd, "buy order: the page at the offer")
    rec["trace"] = trace.dir if trace else None
    if rec["skipped"]:
        _end_trace(trace, f"skipped: {rec['skipped']}", hwnd)
        if after is not None:
            rec["order_id"] = after(rec)
        _log(BUY_LOG, rec)
        return f"not bought: {rec['skipped']}"
    expect = {"item_name": order["item_name"], "price": order["price"], "bundle_size": bundle,
              "item_id": order["item_id"]}
    _TRACE[0] = trace
    try:
        rec["outcome"] = buy_row_rush(hwnd, anchor, row, bundles, order["price"], available - units, expect=expect,
                                      listed=listed)
    except Exception as e:   # a box may be left open: closed
        _tr(f"error: {type(e).__name__}: {e}", sr.grab(hwnd))
        _cancel(hwnd)
        rec["outcome"] = f"error: {type(e).__name__}: {e}"
    finally:
        _TRACE[0] = None
    _end_trace(trace, rec["outcome"], hwnd)
    if rec["outcome"] != "bought":
        miss_shot(hwnd, order["id"], rec["outcome"], (trace.first if trace else None,))
    if rec["outcome"] == "bought":
        held_recent(order["item_id"])   # (loads _bought if it isn't yet)
        _bought.append((time.time(), order["item_id"], units))
        if LAST_MESOS[0] is not None:   # (what's left, as on_page does: else the reading after a buy that spent ~90%
            set_mesos(max(0, LAST_MESOS[0] - rec["cost"]), "spent")   # of it looked like a dropped digit, discarded)
        frame = sr.grab(hwnd)

        def read_left():   # (after the buy, in the background: what's left, for the store's STORE_AT_MESOS trigger; the trip
            one = read_mesos(frame, anchor)   # doesn't wait for the reading, ~2 s)
            known = LAST_MESOS[0]
            if one is not None and not (known and abs(one * 10 - known) <= max(5_000, 0.03 * known)):
                set_mesos(one, "read")
        if not mesos_from_server():   # (the server's own number when its messages are recorded: nothing to read)
            import threading
            threading.Thread(target=read_left, daemon=True).start()
    elif out_of_mesos(rec["outcome"]):
        _refused["cost"] = min(_refused["cost"] or rec["cost"], rec["cost"])
        if rec["cost"] <= STORE_AT_MESOS:
            set_mesos(rec["cost"] - 1, "refused")
    if after is not None:
        rec["order_id"] = after(rec)
    _log(BUY_LOG, rec)
    return rec["outcome"]


def order_gone(order, why):
    """An order whose offer isn't there to buy (why), logged as buy_order_now logs a skip (orders.outcomes reports it)."""
    _log(BUY_LOG, {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "channel": sr.CHANNEL,
                   "seller": order["seller"], "slot": order["slot"], "item_id": order["item_id"],
                   "name": order["item_name"], "order_id": order["id"], "order_machine": order.get("machine"),
                   "skipped": why})


STORE_AT_MESOS = 25_000   # at or under this, the scrape stops and the store opens (owner, 2026-10-12: 25,000, was
                          #   50,000, before that 10,000); with two money accounts money_swap.SWAP_AT_MESOS (the same)
                          #   asks for a swap instead
LAST_MESOS = [None]       # the money account's mesos as last read (or left after a buy); None: not known yet
_MESOS_OK = [False]       # LAST_MESOS confirmed (mesos_confirmed)
_SUBSTITUTED = [False]    # checked_mesos's last answer was the tracked value (its reading a dropped digit), not a reading
MESOS_AGREE = (2_000, 0.03)   # two readings agree within max(2,000, 3%)


def set_mesos(value, how):
    """LAST_MESOS = value, and whether it's confirmed (mesos_confirmed): how "read" (a reading of the shop window: it
    confirms only when it agrees with the value tracked before it, MESOS_AGREE; the first reading, or one that jumps,
    waits for the next), "refused" (the game's own "not enough mesos": the value is below that cost), "spent" (the tracked
    value less a buy: as confirmed as the value it came from), "confirmed" (read twice alike already, e.g. the store
    window's cash). Review M7, 2026-10-12: one 10x misread (79,640 read 2,564) must not start a swap."""
    prev, prev_ok = LAST_MESOS[0], _MESOS_OK[0]
    if how == "read":
        if _SUBSTITUTED[0]:
            ok = prev_ok   # (the tracked value kept: nothing new about it)
        else:
            ok = prev is not None and abs(value - prev) <= max(MESOS_AGREE[0], MESOS_AGREE[1] * max(value, prev))
    elif how in ("refused", "confirmed"):
        ok = True
    elif how == "spent":
        ok = prev_ok
    else:
        raise ValueError(f"how {how!r}")
    LAST_MESOS[0], _MESOS_OK[0] = value, ok


_SERVER_MESOS_AT = [0]   # (time_ns of the server's reading LAST_MESOS last took: mesos_from_server)


def mesos_from_server():
    """LAST_MESOS from the game's own messages when they hold a newer value than the one taken (packet_shop.mesos_now;
    owner, 2026-11-25: "it should be in packet data. so just have that number because you need to only follow a buy
    trigger if you have enough mesos for it"). True if the messages tell our mesos at all (then nothing is read off
    the screen for them). Never stops a buy: guarded."""
    try:
        import packet_shop
        got = packet_shop.mesos_now()
    except Exception:   # noqa: BLE001
        got = None
    if got is None:
        return False
    if got[0] > _SERVER_MESOS_AT[0]:
        _SERVER_MESOS_AT[0] = got[0]
        set_mesos(got[1], "confirmed")
    return True


def mesos_confirmed():
    """True if LAST_MESOS is known and confirmed (set_mesos): a low value may then start a swap (money_swap)."""
    return LAST_MESOS[0] is not None and _MESOS_OK[0]


def mesos_low():
    return LAST_MESOS[0] is not None and LAST_MESOS[0] <= STORE_AT_MESOS


class StoreTime(Exception):
    """Raised between rooms when mesos_low(): the run stops scraping and opens the store (task_runner)."""


def checked_mesos(hwnd, anchor):
    """Our mesos from the shop window, checked: a reading about a tenth of the one tracked (LAST_MESOS, after the buys
    since) is a dropped last digit (2026-10-12 09:18: 85,640 read 8,564 and the scrape stopped "under 10,000" with
    79,640 left; 21,539 for ~215,000), so the tracked one is used. (read_mesos's box now 3 px wider: the cut digit.)"""
    one = read_mesos(sr.grab(hwnd), anchor)
    known = LAST_MESOS[0]
    # (a reading that agrees with the tracked one is never a dropped digit: at 102 mesos, 1,020 is within 5,000 of 102
    # and every reading was taken for one, so it never confirmed, 2026-10-13)
    agrees = one is not None and known is not None and abs(one - known) <= max(MESOS_AGREE[0], MESOS_AGREE[1] * known)
    if one is not None and known and not agrees and abs(one * 10 - known) <= max(5_000, 0.03 * known):
        note(f"mesos read {one:,}: a dropped digit of the {known:,} tracked; using {known:,}")
        _SUBSTITUTED[0] = True
        return known
    _SUBSTITUTED[0] = False
    return one


def out_of_mesos(outcome):
    """True for the game's "You do not have enough Mesos." only. (Any "meso" in the outcome also matched a buy
    cancelled over a misread total, "...The total price is 2,500 mesos...", and stopped every buy for the run.)"""
    return outcome.startswith("message:") and re.search(r"enough\s*meso", outcome, re.I) is not None


def row_matches(row, it):
    """True if a row shown now is the offer read (it): its price line reads the same bundle and price, and its name,
    where readable, is the same (or the start of it, cut off by the list). Reading the page and buying are seconds
    apart: nothing is double-clicked on the strength of an index alone, with no limit on what a buy can cost."""
    tx = sr.TEXT_X0 - sr.ROW_X0
    name, price_line = sr.exact_lines(row)
    price_line = price_line or sr.price_from_visible(row[21:38, tx:sr.TEXT_END])
    if price_line is None or sr.parse_qty_price(price_line) != (it["bundle_size"], it["price"]):
        return False
    shown = re.sub(r"(\.+|…)$", "", name or "").rstrip()
    same = lambda s: s.replace("I", "l")   # noqa: E731  (capital I and small l are one shape: font_reader.fix_capital_i)
    return name is None or same(name) == same(it["item_name"]) or (
        shown != name and same(it["item_name"]).startswith(same(shown)))


def _box_text(frame, ok):
    """The text of the message box whose OK button is at ok (room_crawler.popup_text: the same crop the box check reads)."""
    import room_crawler as rc
    return rc.popup_text(frame, ok)


def _type_number(n):
    for ch in str(int(n)):
        sr.press_key(ch)   # (a digit's key name is the digit)


def _shot(hwnd, tag, frames):
    """Screenshots of a failed buy's steps (captures/<date>/failed/<time>_buy_<tag>_<n>.png), to see what the game
    showed."""
    try:
        import cv2
        folder = os.path.join(sr.CAPTURE_DIR, datetime.now().strftime("%Y-%m-%d"), "failed")
        os.makedirs(folder, exist_ok=True)
        stamp = datetime.now().strftime("%H%M%S")
        for n, (label, f) in enumerate(frames + [("after", sr.grab(hwnd))]):
            cv2.imwrite(os.path.join(folder, f"{stamp}_buy_{tag}_{n}_{label}.png"), f)
        return folder
    except Exception:
        return None


def _row_ref(hwnd, anchor, position):
    """The offer's row as the screen shows it now (icon, name, price: ~204x38 px), as base64 WebP (~2-5 KB), for its buy
    order: the one picture the server keeps (owner, 2026-11-24: "for reference for buy trigger see what is the minimal
    storage we need"). None when the row isn't on screen (past the first page) or anything fails: never in a buy's way."""
    try:
        import base64
        import cv2
        if anchor is None or position is None or not 0 <= int(position) < sr.VISIBLE_ROWS:
            return None
        row = sr.row_images(sr.grab(hwnd), anchor)[int(position)]
        ok, buf = cv2.imencode(".webp", row, [cv2.IMWRITE_WEBP_QUALITY, 80])
        return base64.b64encode(buf.tobytes()).decode("ascii") if ok else None
    except Exception:   # noqa: BLE001
        return None


# ---------- every buy trigger recorded (owner, 2026-10-17: "fully record each buy trigger and screenshot and log every
# action we do with a corresponding screenshot ... we need to have a very accurate way of knowing exactly why we missed
# what we missed") ----------
# One folder per trigger (a buy order's buy too): captures/<date>/triggers/<time>_<kind>_<item>/ with trigger.json (the
# offer and the rule's numbers), actions.jsonl (every step: time since the trigger, what was done or seen, its
# screenshot's file) and the screenshots; the outcome last. The pictures are written by a background thread, so the buy
# isn't slowed by them. Nothing here may stop a buy: every call is guarded.
TRIGGER_DIR = "triggers"
_SAVE_Q = queue.Queue()


def _saver():
    while True:
        path, frame = _SAVE_Q.get()
        try:
            cv2.imwrite(path, frame)
        except Exception:   # noqa: BLE001
            pass


threading.Thread(target=_saver, daemon=True, name="trigger-shots").start()

# A buy order not bought, on screen (owner, 2026-12-02: "make sure when we are getting new error or missing trades we are
# taking screenshot for investigation"): the page at its offer (if we got that far) and the screen as it ended, in
# captures/<day>/failed/<time>_order<id>_<n>_<why>.png; pc_share sends those to the server (kept a week, as every failure
# shot) and the Buyers tab shows them with the order. Only misses: a bought order keeps none (SAVE_SHOP_IMAGES, the owner's
# 2026-11-24 "don't have it screenshot anything that isn't going to be saved in server").
MISS_SHOTS = True
_SHOT_IDS = set()   # the orders shot already (one set of pictures an order)


def miss_shot(hwnd, order_id, why, frames=()):
    """A buy order not bought (why): frames taken before (its offer's page) and the screen now, saved as failure shots.
    Never in the way of the trip."""
    if not MISS_SHOTS or order_id is None or order_id in _SHOT_IDS or (isinstance(order_id, int) and order_id < 0):
        return
    _SHOT_IDS.add(order_id)
    try:
        shots = [f for f in frames if f is not None] + ([sr.grab(hwnd)] if hwnd is not None else [])
        for n, f in enumerate(shots, 1):
            _SAVE_Q.put((sr.capture_path("failed", what=f"order{order_id}_{n}_{str(why)[:40]}"), f))
    except Exception:   # noqa: BLE001
        pass


class Trace:
    """One buy trigger's record (see TRIGGER_DIR above)."""

    def __init__(self, kind, info):
        now = datetime.now()
        name = re.sub(r"[^A-Za-z0-9]+", "_", str(info.get("name") or info.get("item_name") or ""))[:40].strip("_")
        self.dir = os.path.join(sr.CAPTURE_DIR, now.strftime("%Y-%m-%d"), TRIGGER_DIR,
                                f"{now.strftime('%H%M%S_%f')[:10]}_{kind}_{name}")
        os.makedirs(self.dir, exist_ok=True)
        self.t0, self.n, self.first = time.time(), 0, None   # (first: the opening screen, kept for a miss: miss_shot)
        with open(os.path.join(self.dir, "trigger.json"), "w", encoding="utf-8") as fh:
            json.dump(info, fh, indent=1, default=str)

    def step(self, what, frame=None, **info):
        self.n += 1
        png = None
        if frame is not None and sr.SAVE_SHOP_IMAGES:   # (no screenshots kept since 2026-11-24: the steps' text only)
            png = f"{self.n:02d}_{re.sub(r'[^A-Za-z0-9]+', '_', what)[:40].strip('_')}.png"
            _SAVE_Q.put((os.path.join(self.dir, png), frame))
        rec = {"n": self.n, "at": datetime.now().astimezone().isoformat(timespec="milliseconds"),
               "dt": round(time.time() - self.t0, 3), "step": what, "png": png, **info}
        with open(os.path.join(self.dir, "actions.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, default=str) + "\n")


_TRACE = [None]   # the trigger being bought now (its steps go to it)


def _tr(what, frame=None, **info):
    """A step of the current trigger's record (none: nothing)."""
    t = _TRACE[0]
    if t is None:
        return
    try:
        t.step(what, frame, **info)
    except Exception:   # noqa: BLE001  (a record only: never in the way of buying)
        pass


def _new_trace(kind, info, hwnd=None, what="trigger: the page as read"):
    """A new trigger record, its first picture the screen now (the page just read); None if it can't be made."""
    try:
        t = Trace(kind, info)
        frame = sr.grab(hwnd) if hwnd is not None and (sr.SAVE_SHOP_IMAGES or MISS_SHOTS and kind == "order") else None
        t.first = frame if MISS_SHOTS else None
        t.step(what, frame)
        return t
    except Exception:   # noqa: BLE001
        return None


def _end_trace(t, outcome, hwnd=None, **info):
    """The trigger's last step: its outcome, with the screen as it ends."""
    if t is None:
        return
    try:
        t.step(f"OUTCOME: {outcome}", sr.grab(hwnd) if hwnd is not None and sr.SAVE_SHOP_IMAGES else None, outcome=outcome, **info)
    except Exception:   # noqa: BLE001
        pass


def _row_reads(rows):
    """What each visible row reads as now (name line, price line, sold): for a refused buy's record."""
    out = []
    for k, r in enumerate(rows):
        try:
            name, price = sr.exact_lines(r)
            out.append({"row": k, "name": name, "price_line": price, "sold": bool(sr.row_is_sold(r))})
        except Exception as e:   # noqa: BLE001
            out.append({"row": k, "error": f"{type(e).__name__}: {e}"})
    return out


_stop = {"why": None}   # set when a purchase box couldn't be closed: no more buys this run


def _stopped():
    """Why buying is stopped (None: it isn't): a box left open this run, or in an earlier run (the flag file
    room_crawler.NEVER_OK_FLAG, kept across restarts until the owner closes the box by hand and deletes it)."""
    import room_crawler as rc
    if _stop["why"]:
        return _stop["why"]
    if os.path.exists(rc.NEVER_OK_FLAG):
        return f"a message box was left open in an earlier run (close it by hand, then delete {rc.NEVER_OK_FLAG})"
    return None


def _cancel(hwnd):
    """Close the box open now without buying: Esc only, its OK is never clicked inside a buy (whatever OCR reads its
    text as). A box still open after that stops all buying, also after a restart (the flag file NEVER_OK_FLAG, until
    the owner closes the box by hand and deletes it): the next buy's Enter would confirm it (code review
    2026-10-11)."""
    import room_crawler as rc
    try:
        rc.dismiss_popup(hwnd, allow_ok=False)
    except rc.BoxLeftOpen as e:
        _stop["why"] = str(e)
    if _stop["why"] is None and rc.popup_ok_button(sr.grab(hwnd)) is not None:
        _stop["why"] = "a message box is still open"
    if _stop["why"]:
        rc.NEVER_OK[0] = True   # (the box may be a purchase box: nobody clicks a box's OK from now on, also after a
        try:                    # restart, until the owner closes it by hand and deletes the flag file)
            os.makedirs(os.path.dirname(rc.NEVER_OK_FLAG), exist_ok=True)
            with open(rc.NEVER_OK_FLAG, "w", encoding="utf-8") as f:
                f.write(f"{datetime.now().astimezone().isoformat(timespec='seconds')} {_stop['why']}\n")
        except OSError:
            pass
        print(f"      !!! BUYING STOPPED: {_stop['why']}: close it by hand, then delete {rc.NEVER_OK_FLAG} and restart "
              f"the scraper", flush=True)


def _close_boxes(hwnd):
    """Close any game message box left open (a failed buy must never leave one: the next buy's Enter would confirm it)."""
    import room_crawler as rc
    for _ in range(3):
        if rc.popup_ok_button(sr.grab(hwnd)) is None:
            return
        sr.press_key("esc")
        time.sleep(0.4)
    _cancel(hwnd)


# A buy counts only when our mesos change (owner, 2026-10-14: orders 329 and 333 were logged bought by both money
# accounts racing for them, but only AMWF paid: the row greys out for the slower one too when the other buys it). The
# shop window's coin box shows the visitor's own mesos (read_mesos); nothing else changes it while we look at someone's
# shop. Its picture before the click is compared with the screen after "bought" was seen: unchanged MESOS_CONFIRM_S
# later (a message box closed first) = nothing was spent.
MESOS_CONFIRM_S = 3.0
MESOS_BOX_PIXELS = 6     # this many of the coin box's pixels changed sharply (MESOS_PIXEL_DIFF) = the mesos changed:
MESOS_PIXEL_DIFF = 60    #   a real buy changed 33-38 (desk1 08:44, 96,809 -> 86,810 and 86,810 -> 66,811), no buy 0; the
                         #   first rule, a mean difference over 8, missed both (mean 7.7 and 6.7: only a few digits move)


def _coin_box(frame, anchor):
    if frame is None or anchor is None:
        return None
    return frame[anchor[1] + 73:anchor[1] + 88, anchor[0] - 4:anchor[0] + 80].astype(np.int16)


def _box_changed(a, b):
    return (a is not None and b is not None and a.shape == b.shape
            and int((np.abs(a - b).max(axis=2) > MESOS_PIXEL_DIFF).sum()) >= MESOS_BOX_PIXELS)


def _spent(hwnd, anchor, before):
    """(True: our coin box changed after the buy, the mesos went down; False: unchanged MESOS_CONFIRM_S after any message
    box was read and closed: nothing was spent; the message's text or None). before None: not checked, True."""
    if before is None:
        return True, None
    import room_crawler as rc
    said, end = None, time.time() + MESOS_CONFIRM_S
    while time.time() < end:
        f = sr.grab(hwnd)
        ok = rc.popup_ok_button(f)
        if ok is not None:   # (e.g. the item sold out under us: read, then closed)
            said = said or _box_text(f, ok)
            _cancel(hwnd)
            time.sleep(0.2)
            continue
        a = sr.find_anchor(f)
        # (no shop window: its coin box isn't there to read, and what shows at its place isn't our mesos; 2026-12-14 the
        #  seller closed the shop under our click and that change was read as our mesos spent: two buys that weren't)
        if a is not None and (_box_changed(_coin_box(f, a), before) or _digits_down(f, a, before)):
            return True, said
        time.sleep(0.1)
    return False, said


def _digits_down(frame, anchor, before):
    """True if only a few of the coin box's pixels changed (1 to MESOS_BOX_PIXELS - 1) and its mesos, read by OCR, went
    down from the reading of `before`: one digit for a look-alike (2026-10-17 22:59, Brahma: 308,116 -> 303,116 changed 5
    pixels, an 8 to a 3; the buy of Hat Accuracy Scroll: Greater was logged "sold before the click", the unit left out
    of the ledger and so never listed). No reading on either side: not decided here (False)."""
    after = _coin_box(frame, anchor)
    if before is None or after is None or before.shape != after.shape:
        return False
    n = int((np.abs(after - before).max(axis=2) > MESOS_PIXEL_DIFF).sum())
    if not 0 < n < MESOS_BOX_PIXELS:
        return False
    was, now = _box_mesos(before), _box_mesos(after)
    return was is not None and now is not None and now < was


def _box_mesos(box):
    """read_mesos of a coin box picture (_coin_box): the box put back where read_mesos looks for it."""
    pad = np.zeros((box.shape[0] + 73, box.shape[1] + 4, 3), np.uint8)
    pad[73:73 + box.shape[0], 4:4 + box.shape[1]] = np.clip(box, 0, 255).astype(np.uint8)
    return read_mesos(pad, (4, 0), right=box.shape[1] - 4)


def _game_bought(since, expect, wait_s=0.0):
    """Our buy on a try started at since by the game's own messages: True (our buy request, then the item in our
    inventory: _server_bought; or then our mesos down), False (no buy request of ours, or one the game answered with
    no mesos taken: nothing was bought, whatever the screen shows), None (not told: the screen decides). Never stops a
    buy: guarded. (2026-12-14, every buy of this PC's traders checked against their recordings: 9 logged bought that
    the game never made, all decided on the screen after a try that didn't buy.)"""
    if _server_bought(since, expect):
        return True
    try:
        import packet_shop
        return packet_shop.buy_result_since(since, wait_s)
    except Exception:   # noqa: BLE001
        return None


def _confirm_bought(hwnd, anchor, before, since=None, expect=None):
    """'bought' if our mesos changed, else the outcome of a row that greyed out under another buyer. since (time.time()
    before the try): the game's own messages first (_game_bought): no buy request of ours since then is never a buy
    (2026-12-14 05:39: Brahma's 4th Snowball and Illusionists' 1st were logged bought, 2 of the 3 the game had, when the
    seller's shop closed under the double-click and the screen at the shop window's place changed)."""
    if since is not None:
        game = _game_bought(since, expect, 0.5)
        if game is not None:
            if game:
                return "bought"
            note("the game's messages have no buy of ours (no request, or no mesos taken): not bought")
            return "sold before the click: the game's messages have no buy of ours (no request, or no mesos taken; " \
                   "the shop closed, or another buyer got it first)"
    spent, said = _spent(hwnd, anchor, before)
    if spent:
        return "bought"
    note(f"the row went grey but our mesos didn't change in {MESOS_CONFIRM_S:g} s"
         + (f" (the game said: {said})" if said else "") + ": not bought (another buyer got it first)")
    return ("sold before the click: the row went grey but our mesos didn't change (another buyer got it first)"
            + (f"; the game said: {said}" if said else ""))


def _buy_fast(hwnd, anchor, row, bundles=1, price=None, left=None, expect=None):
    """A buy trigger's purchase at exactly a buy order's speed (owner, 2026-10-16: "when we have a buy trigger, the
    speed of the inputs should be exactly as fast as the speed of purchase inputs as the buy order itself"):
    buy_row_rush, with the scraper's own mouse and key speeds as a buy order's (owner, 2026-11-24: "the entire buy
    process is too fast. i want it humanized in terms of input speed")."""
    return buy_row_rush(hwnd, anchor, row, bundles, price, left, expect=expect)


def buy_row(hwnd, anchor, row, bundles=1, price=None, left=None, expect=None):
    """buy_row_once, tried again when it got no confirmation box (2026-10-11: a 34 Garnet Ore stack's quantity box
    wasn't followed by the total-price box within 2.5 s and the buy was missed). Any box left open is closed, and the
    steps' screenshots are saved, after every try that didn't buy. A buy seen counts only if the game's own messages
    have it (_server_bought), else if our mesos changed (_confirm_bought)."""
    outcome = None
    for attempt in range(BUY_TRIES):
        if _stopped():
            return outcome or f"buying stopped: {_stopped()}"
        frames, t_try = [], time.time()
        f0 = sr.grab(hwnd)
        before = _coin_box(f0, sr.find_anchor(f0) or anchor)
        outcome = buy_row_once(hwnd, anchor, row, bundles, price, left, expect, frames)
        if outcome == "bought" and _server_bought(t_try, expect, 0.3):
            return outcome
        if outcome == "bought":
            outcome = _confirm_bought(hwnd, anchor, before, t_try, expect)
            if outcome != "bought":
                _shot(hwnd, f"slot{row}_greyed_not_spent", frames)
            return outcome
        if outcome.startswith(("sold before", "row ")):
            return outcome
        _close_boxes(hwnd)
        where = _shot(hwnd, f"slot{row}_try{attempt + 1}", frames)
        print(f"      buy try {attempt + 1}: {outcome}" + (f" (screenshots in {where})" if where else ""), flush=True)
        if not outcome.startswith("no confirmation"):
            return outcome
        time.sleep(0.5)
    return outcome


def buy_row_once(hwnd, anchor, row, bundles=1, price=None, left=None, expect=None, frames=None):
    """The owner's buy steps on a row of the page shown (row 0-5); expect: the offer as read (row_matches is checked
    before the click). Returns "bought", "sold before the click", "row isn't the offer read ...",
    "no confirmation box", "unexpected box: <text>", "message: <text>" (e.g. not enough mesos; the box closed) or
    "not bought".
    A stack's quantity box (not seen yet; recognised by "how many" / "quantity" in its text): the number of bundles is
    typed and confirmed, then the confirmation box is expected as usual."""
    import room_crawler as rc   # (the message-box helpers)
    STEPS[:] = [("start", time.time())]
    # The cursor off the list first (after a buy it's on the row bought, and that row's tooltip can cover this one).
    sr.park_cursor(hwnd, anchor)
    time.sleep(0.05 if sr.FAST else 0.25)
    f = sr.grab(hwnd)   # sold to someone else since the page was read (the row grey now): not clicked
    if _stopped():
        return f"buying stopped: {_stopped()}"
    if rc.popup_ok_button(f) is not None:   # (a box open now: the Enter below would answer it, not this buy's box)
        if not clear_box(hwnd):
            return "a message box is already open: not clicked"
        f = sr.grab(hwnd)
    rows = sr.row_images(f, sr.find_anchor(f) or anchor)
    if row >= len(rows):
        return "row not shown"
    if sr.row_is_sold(rows[row]):
        return "sold before the click"
    if expect is not None and not row_matches(rows[row], expect):
        return "row isn't the offer read (changed, or not readable now): not clicked"
    x = anchor[0] + sr.TEXT_X0 + 60
    y = anchor[1] + sr.ROW_TOP + row * sr.ROW_H + sr.ROW_H // 2
    STEPS.append(("checked", time.time()))
    sr.click(hwnd, x, y, double=True)
    STEPS.append(("clicked", time.time()))
    rc.AFTER_BUY = True   # (leave_shop: LEAVE STORE's middle first)
    end, ok = time.time() + POPUP_WAIT_S, None
    while time.time() < end and ok is None:
        time.sleep(0.1)
        ok = rc.popup_ok_button(sr.grab(hwnd))
    frames = [] if frames is None else frames
    if ok is None:
        return "no confirmation box"
    STEPS.append(("first box", time.time()))
    f = sr.grab(hwnd)
    frames.append(("first_box", f))
    text = _box_text(f, ok)
    if "how many" in text.lower():   # a stack's quantity box: "How many are you willing to buy?" (its field holds a
        # selected "1", 2026-10-11): cleared, then the number of bundles typed, checked in the box before Enter
        first = text
        qty = int(bundles) * int(expect["bundle_size"] if expect and expect.get("bundle_size") else 1)   # (items, not
        for typing in range(2):                                                    # lots: owner 2026-10-12)
            for _ in range(6):
                sr.press_key("backspace")
            _type_number(qty)
            time.sleep(0.2)
            f = sr.grab(hwnd)
            ok2 = rc.popup_ok_button(f)
            typed = _box_text(f, ok2) if ok2 is not None else ""
            frames.append((f"typed{typing + 1}", f))
            if str(qty) in re.sub(r"[,.\s]", "", typed):
                break
        STEPS.append(("typed", time.time()))
        sr.press_key("enter")
        # The total-price box: a box that mentions the total or the purchase, not "how many" (the quantity box)
        end, ok = time.time() + QTY_CONFIRM_WAIT_S, None
        while time.time() < end and ok is None:
            time.sleep(0.15)
            f = sr.grab(hwnd)
            ok = rc.popup_ok_button(f)
            if ok is not None:
                text = _box_text(f, ok)
                if "how many" in text.lower() or not re.search(r"total|purchase|price", text, re.I):
                    ok = None   # still the quantity box, or not yet the confirmation
        frames.append(("after_enter", f))
        if ok is None:
            return f"no confirmation after the quantity box ({first}; last box read: {text})"
        # "The total price is 25 mesos. Will you make the purchase?": it must be the price expected for that many
        m = re.search(r"total price is ([\d,.\s]+?)\s*m", text, re.I)   # ("mes0s": OCR's 0 for o)
        total = int(re.sub(r"\D", "", m.group(1))) if m and re.sub(r"\D", "", m.group(1)) else None
        if price is not None and total != bundles * price:
            _cancel(hwnd)   # (Esc: cancelled)
            return f"cancelled: the total read ({total}) isn't {bundles} x {price} ({text})"
    if not any(w in text.lower() for w in ("buy", "purchase")):   # not a confirmation (the seller changing the shop): close it
        _cancel(hwnd)
        return f"unexpected box: {text}"
    STEPS.append(("confirm box", time.time()))
    sr.press_key("enter")
    # a message box instead of the item ("You do not have enough Mesos." and the like), or the row grey (sold out) /
    # showing the quantity left (part of a stack bought): whichever shows first; neither within RESULT_WAIT_S: not bought
    end, confirm = time.time() + RESULT_WAIT_S, text
    while time.time() < end:
        time.sleep(0.1)
        f = sr.grab(hwnd)
        ok = rc.popup_ok_button(f)
        if ok is not None:
            text = _box_text(f, ok)
            if text == confirm:
                continue   # the confirmation box still closing
            _cancel(hwnd)
            return f"message: {text}"
        a = sr.find_anchor(f) or anchor
        rows = sr.row_images(f, a)
        if row < len(rows) and (sr.row_is_sold(rows[row]) or (left and sr.read_quantity(rows[row]) == left)):
            STEPS.append(("bought seen", time.time()))
            return "bought"
    return "not bought"


RUSH_TRIES = 3          # a buy order's buy tried up to this often while the offer is still there and not confirmed bought
RUSH_SETTLE_S = (0.04, 0.058)   # a box fully drawn, then at least and typically this long before its first key, now and
#   then longer (shop_reader.quick_wait; owner, 2026-12-14: "Yes, all three"; OWNER_DECISIONS 218): the buy request
#   leaves ~0.17 s after the box shows, as on 2026-12-04 (92 boxes, 0.145 s the soonest, no Enter lost). Was
#   shop_reader.RUSH_LOOK_S from 2026-12-05: ~0.30 s. Never at once: 0.04 s was lost (order 227)
RUSH_REPRESS_S = 0.5   # an Enter whose box is still there this long after: pressed again (it was lost)
QTY_FIELD = (-166, -52, 224, 15)   # the quantity box's field, inside its border, from the box's OK button (x, y, w, h)
QTY_LOOK_S = 0.15      # the typed number not in the field yet: looked again for this long


def _typed_number(frame, ok):
    """What the quantity box's field holds, read exactly: the game draws it in the shop list's font. Digits, or '?...'
    where something else is there (the 1 it opens with, still highlighted); '' for an empty field."""
    x, y, w, h = ok[0] + QTY_FIELD[0], ok[1] + QTY_FIELD[1], QTY_FIELD[2], QTY_FIELD[3]
    field = frame[y:y + h, x:x + w].copy()
    if field.shape[:2] != (h, w):
        return "?"
    dark = field.max(axis=2) < 140
    field[:, dark.sum(axis=0) > 9] = 255   # (the text cursor: taller than a digit's 9 px)
    field = np.vstack([field, np.full((2, w, 3), 255, np.uint8)])   # (as high as the list's price line, read the same way)
    read = font_reader.read_line(field, sr.FONT, guess=lambda img: "?")
    return read[0].replace(" ", "") if read else ""


def _rush_key(key):
    """A key as the scraper presses one (shop_reader.press_key: held 40-80 ms) and as long a gap after (owner,
    2026-11-24: the buy's inputs at the scraper's speeds; was 40 ms and 40 ms, fixed)."""
    sr.press_key(key)
    time.sleep(random.uniform(0.04, 0.08) * sr.press_pace())


AFTER_BUY_PAUSE_S = (0.4, 0.9)   # before leaving the shop, and again before leaving the room, once a trip's buying is
                                 # done (owner, 2026-11-24: "its the speed to buy that matters the most ... once bought
                                 # everything you need from store exit speed can be slower")


TOP_PROFIT = 0         # an order expected to make this much or more: its whole trip at top speed (shop_reader.TOP): every
                       # order since 2026-12-04 (owner: "as fast as what is reasonably humanly possible. with some human
                       # variance. we have been losing alot of orders due to our speed"; was 100,000 from 2026-12-03, as
                       # central_server.HOT_PROFIT is the routing's own)
_PACE = [None]         # the runner's own pace while TOP is on


def top_speed(orders):
    """A trip's pace: shop_reader.TOP (BUYER_PACE = TOP_PACE) when any of its orders is worth TOP_PROFIT or more, the
    runner's own pace back otherwise (orders empty: the trip's buying done). True when on."""
    on = any((o.get("expected_profit") or 0) >= TOP_PROFIT for o in orders)
    if on and not sr.TOP:
        _PACE[0], sr.BUYER_PACE[0] = sr.BUYER_PACE[0], sr.TOP_PACE
    elif sr.TOP and not on:
        sr.BUYER_PACE[0] = _PACE[0]
    sr.TOP = on
    return on


def after_buy_pause():
    sr.RUSH = False   # (the buying done: a person's pace from here, shop_reader.human)
    top_speed(())
    time.sleep(random.uniform(*AFTER_BUY_PAUSE_S) * sr.BUYER_PACE[0])


# Alone in the shop (owner, 2026-11-28: "the part slower i want is when you are in the shop itself ... use packet data
# to see if anyone else is in the shop, if is keep same speed as now. if nobody else is in, can you add some variability
# to the speed and make it slightly slower. if someone comes into the shop ... resume the fast speed"): nobody can buy
# from a shop without being in it, so while the game's messages say nobody but its owner and us is (packet_shop
# Feed.alone_in_shop), a person's pauses; someone coming in ends them at once. Not known: full speed, as before.
CALM_CLICK_S = (0.2, 0.6)     # before the row's double-click
CALM_SETTLE_S = (0.05, 0.25)  # after each box is drawn, before its Enter
CALM_OFF = "calm_off.txt"     # this file in the checkout: never (the switch, read at every buy: no restart needed)
CALM_SLOWER = 1.125           # those two pauses times this (owner, 2026-11-28: "the calm buy part where you are in store and
#                               nobody else is there, you can slow that down by 10-15% ish")
ORDER_PACE = 1.075   # every input of the buy-order runner, shop_reader.BUYER_PACE (task_runner --orders-only sets it; owner,
#                      2026-11-28: "see all the actions it takes and slow it down by 5 to 10%. its just a little too fast")
QTY_PACE = 0.925     # a buy of more than 1, from its quantity box to the end: every input, settle and calm pause at this
#                      instead (owner: "the part where if it did have more than 1 quantity that entire entry needs to be
#                      speed up 5 to 10%"); buy_row_rush puts ORDER_PACE back


def _alone():
    if sr.TOP or os.path.exists(os.path.join(ROOT, CALM_OFF)):   # (top speed: no calm pauses)
        return False
    try:
        import packet_shop
        return packet_shop.FEED is not None and packet_shop.FEED.alone_in_shop()
    except Exception:   # noqa: BLE001  (never stops a buy: full speed)
        return False


def _calm_pause(lo, hi):
    """A pause of lo..hi s while we're alone in the shop, cut short the moment someone comes in. True if still alone."""
    end = time.time() + random.uniform(lo, hi)
    while time.time() < end:
        time.sleep(0.03)
        if not _alone():
            return False
    return True


def _server_bought(since, expect, wait_s=0.0):
    """True if the game's own messages show our buy of the offer (expect, with its item_id) since
    (packet_shop.bought_since). Never stops a buy: guarded."""
    try:
        import packet_shop
        return packet_shop.bought_since(since, (expect or {}).get("item_id"), wait_s) is not None
    except Exception:   # noqa: BLE001
        return False


def _box_crop(frame, ok):
    x, y = ok
    return frame[max(0, y - 75):y - 10, max(0, x - 210):x + 70].astype(int)


def buy_row_rush(hwnd, anchor, row, bundles=1, price=None, left=None, expect=None, checked=False, listed=False):
    """_buy_row_rush, once more straight away if the double-click opened no box (the row is checked again first: not
    sold, still the offer); the screens of a try that didn't buy saved (captures/<day>/failed/*_buy_*). A buy is
    confirmed by the game's own messages (_server_bought), else by our mesos on the screen (_confirm_bought)."""
    outcome = None
    for attempt in range(RUSH_TRIES):
        if attempt and listed:
            # (the server's list was asked before the first try only: a row another buyer took meanwhile shows greyed;
            #  2026-11-30 23:13 order 626, Butterfly Ball Mask: double-clicked twice more after it greyed, 7 s lost)
            f = sr.grab(hwnd)
            rows = sr.row_images(f, sr.find_anchor(f) or anchor)
            if row < len(rows) and sr.row_is_sold(rows[row]):
                _tr("sold before the click: the row greyed after a try that opened no box", f, row=row)
                return "sold before the click"
        frames, t_try = [], time.time()
        f0 = sr.grab(hwnd)
        before = _coin_box(f0, sr.find_anchor(f0) or anchor)
        _tr(f"try {attempt + 1}: start", f0, row=row, bundles=bundles, price=price, checked=checked)
        saved_pace = sr.BUYER_PACE[0]
        try:
            outcome = _buy_row_rush(hwnd, anchor, row, bundles, price, left, expect, frames, checked, listed)
        finally:
            sr.BUYER_PACE[0] = saved_pace   # (QTY_PACE only for a quantity box's entry)
        checked = checked or any(name == "before" for name, _ in frames)
        _tr(f"try {attempt + 1}: {outcome}", None, steps=steps_text())
        if outcome == "bought" and any(name == "typed_not_read" for name, _ in frames):   # (bought all the same: kept to see)
            _shot(hwnd, f"rush_slot{row}_typed_not_read", [x for x in frames if x[0] == "typed_not_read"])
        if outcome == "bought" and _server_bought(t_try, expect, 0.3):
            _tr("bought: the game's messages have our buy and the item in our inventory", None)
            return outcome
        if outcome == "bought":   # (no such messages: only if our mesos changed, _confirm_bought)
            outcome = _confirm_bought(hwnd, anchor, before, t_try, expect)
            _tr(f"mesos check: {outcome}", sr.grab(hwnd))
            if outcome != "bought":
                _shot(hwnd, f"rush_slot{row}_greyed_not_spent", frames)
            return outcome
        if outcome.startswith(("sold before", "row ", "buying stopped", "a message box", "message:")):
            return outcome
        f1 = sr.grab(hwnd)
        a1, game = sr.find_anchor(f1), _game_bought(t_try, expect, 0.3)
        if game or (game is None and a1 is not None and _box_changed(_coin_box(f1, a1), before)):
            # (the shop window still there: a window gone, closed by its seller, leaves no coin box to compare)
            _tr("our mesos changed after all: confirming", f1)
            return _confirm_bought(hwnd, anchor, before, t_try, expect)   # (it bought; never bought twice)
        _close_boxes(hwnd)
        _tr("boxes closed after a try that didn't buy", sr.grab(hwnd))
        where = _shot(hwnd, f"rush_slot{row}_try{attempt + 1}", frames)
        print(f"      buy try {attempt + 1}: {outcome}" + (f" (screenshots in {where})" if where else ""), flush=True)
        # (not confirmed: before walking off, the row is looked at again by the next try: still the offer, not sold:
        # bought again; owner 2026-10-12: "check that we actually got the order before just walking off")
    return outcome


def _buy_row_rush(hwnd, anchor, row, bundles=1, price=None, left=None, expect=None, frames=None, checked=False,
                  listed=False):
    """A buy order's buy, the fastest way (owner, 2026-10-12: "if it is quantity 1 ... double click and don't retype the
    quantity ... just press enter enter ... if it is multiple you can type it very fast and then enter enter"): the
    row checked (not sold, the offer read: row_matches), double-clicked; on the first box, the number of bundles typed
    only if more than 1 (over the highlighted 1 the quantity box opens with, then read back), Enter; on the next box
    (the total price), Enter; then the row sold or showing what's left. Nothing else read from the boxes
    (each Enter waits only for a box to show, by its OK button's picture: an Enter with no box open would open the chat); a
    message box instead of the result is read
    (that's the "not enough mesos" kind) and closed. Returns as buy_row_once.

    checked: this row was read as the offer by an earlier try in this visit. A click that opened no box leaves the row
    selected (orange), and a selected row can't be read (2026-10-13 order 264: the next try refused it and the buy was
    lost): unreadable then is taken as unchanged (a store's rows don't move while it's open, a sold one stays greyed);
    a row read as something else is still refused.

    listed: the server's list says this row is the offer (buy_order_now): its reading never refuses it."""
    import room_crawler as rc
    STEPS[:] = [("start", time.time())]
    if _stopped():
        return f"buying stopped: {_stopped()}"
    # The cursor off the list first, and the rows read only once the game shows it there: the page's last hover (a
    # cut-off name's tooltip, read before the buy check) leaves it on a row, and that row's tooltip covers the rows
    # under it (2026-10-17: 6 offers lost, the row bought unreadable under its own or another row's tooltip; owner:
    # "if a buy trigger is hit you then re-examine ... there was a mouse hover and mouse either cut off the item listing
    # or the tooltip did"). The item is already matched by then (the hover read its full name): the row is checked for
    # its price, bundle and the start of its name.
    # listed: the server's list just had the row unsold (room_crawler): nothing on it is read, so the cursor goes straight
    # to it, not parked first (owner, 2026-11-28: "you constantly move the mouse away to the scroll bar before buying
    # the next one")
    if listed:
        f = sr.grab(hwnd)
        _tr("unsold by the server's list: the cursor not parked", f)
    else:
        try:
            sr.park_cursor(hwnd, anchor)
            f, _, parked = sr.parked_screen(hwnd, anchor)
            _tr("cursor parked off the list" + ("" if parked else " (the game didn't show it there: read anyway)"), f)
        except Exception as e:   # noqa: BLE001
            _tr(f"parking the cursor failed: {type(e).__name__}: {e}", None)
            f = sr.grab(hwnd)
    if rc.popup_ok_button(f) is not None:
        _tr("a message box was open before the click: closing it", f)
        if not clear_box(hwnd):
            _tr("the message box wouldn't close: not clicked", sr.grab(hwnd))
            return "a message box is already open: not clicked"
        f = sr.grab(hwnd)
    a = sr.find_anchor(f) or anchor
    rows = sr.row_images(f, a)
    if row >= len(rows):
        _tr("row not shown", f, row=row, rows_shown=len(rows), anchor=a)
        return "row not shown"
    if not listed and sr.row_is_sold(rows[row]):   # (listed: the server's list says unsold; a tooltip may cover it)
        _tr("sold before the click", f, row=row, reads=_row_reads(rows))
        return "sold before the click"
    if expect is not None and not listed and not row_matches(rows[row], expect) and \
            not (checked and sr.exact_lines(rows[row]) == (None, None)):
        # The row isn't the offer read now: the offer looked for on the other rows shown (the list can move while the
        # store is open; owner 2026-10-17: "missing actionable trigger buys is completely unacceptable"); found -> that
        # row bought; not found -> every row's reading recorded, so the miss says why.
        # First the cursor parked off the list and the rows read again: the cursor (or the tooltip of the row under it)
        # can cover rows (2026-10-17 14:11, AMWF: Wand MA Intermediate at 159,999 under its own tooltip, rows 4-5
        # unreadable, refused twice).
        _tr("the row doesn't read as the offer: cursor parked off the list, rows read again", f, row=row,
            reads=_row_reads(rows))
        try:
            sr.park_cursor(hwnd, a)
            f, a, _ = sr.parked_screen(hwnd, a)
            rows = sr.row_images(f, a)
        except Exception as e:   # noqa: BLE001
            _tr(f"parking the cursor failed: {type(e).__name__}: {e}", None)
        if row >= len(rows):
            _tr("row not shown after parking the cursor", f, row=row, rows_shown=len(rows))
            return "row not shown"
        if sr.row_is_sold(rows[row]):
            _tr("sold before the click", f, row=row, reads=_row_reads(rows))
            return "sold before the click"
    if expect is not None and not listed and not row_matches(rows[row], expect) and \
            not (checked and sr.exact_lines(rows[row]) == (None, None)):
        reads = _row_reads(rows)
        alt = [k for k, r in enumerate(rows) if k != row and not sr.row_is_sold(r) and row_matches(r, expect)]
        want = {k: expect.get(k) for k in ("item_name", "price", "bundle_size")}
        if not alt:
            _tr("row isn't the offer read: refused (no other row shows it)", f, row=row, expect=want, reads=reads)
            return "row isn't the offer read (changed, or not readable now): not clicked"
        _tr("row isn't the offer read: the offer found on another row, bought there", f, row=row, found_rows=alt,
            expect=want, reads=reads)
        row = alt[0]
    frames = [] if frames is None else frames
    frames.append(("before", f))
    STEPS.append(("checked", time.time()))
    _tr("row checked: the offer" + (" by the server's list" if listed else "") + ", not sold", f, row=row)
    calm, quick = [_alone()], [False]
    if calm[0]:
        calm[0] = _calm_pause(*(t * CALM_SLOWER for t in CALM_CLICK_S))
        _tr("alone in the shop: a person's pause before the click" if calm[0] else
            "someone came into the shop: full speed from here", None)
    t_click = time.time()
    sr.click(hwnd, a[0] + sr.TEXT_X0 + 60, a[1] + sr.ROW_TOP + row * sr.ROW_H + sr.ROW_H // 2, double=True, looked=True)
    rc.AFTER_BUY = True
    STEPS.append(("clicked", time.time()))
    _tr("double-clicked the row", None, row=row)

    def wait_box(timeout, unlike=None):
        """The OK button of a box showing (unlike: not the box whose picture that is), or None."""
        end = time.time() + timeout
        while time.time() < end:
            f = sr.grab(hwnd)
            ok = rc.popup_ok_button(f)
            if ok is not None:
                crop = _box_crop(f, ok)
                if unlike is None or crop.shape != unlike.shape or float(abs(crop - unlike).mean()) > 6:
                    return ok, f, crop
            time.sleep(0.02)
        return None, None, None

    def bought_now():
        if _server_bought(t_click, expect):   # (the game's messages first; without them the row: sold, or its units left)
            return True
        f = sr.grab(hwnd)
        rs = sr.row_images(f, sr.find_anchor(f) or a)
        return row < len(rs) and (sr.row_is_sold(rs[row]) or (left and sr.read_quantity(rs[row]) == left))

    def settled(ok, crop):
        """The box drawn completely (two looks alike) and a moment more: an Enter while it's still opening is lost
        (2026-10-12 order 227: Enter 0.04 s after the quantity box showed did nothing, and that box redrawn was taken for
        the next one). Returns its picture as it stands."""
        end = time.time() + 0.5
        while time.time() < end:
            time.sleep(0.04)
            f = sr.grab(hwnd)
            ok2 = rc.popup_ok_button(f)
            if ok2 is None:
                break
            now = _box_crop(f, ok2)
            if now.shape == crop.shape and float(abs(now - crop).mean()) < 2:
                crop = now
                break
            crop = now
        time.sleep(sr.quick_wait(*RUSH_SETTLE_S))
        if calm[0]:
            calm[0] = _calm_pause(*(t * (QTY_PACE if quick[0] else CALM_SLOWER) for t in CALM_SETTLE_S))
            if not calm[0]:
                _tr("someone came into the shop: full speed from here", None)
        return crop

    def enter_until_gone(crop, then_unlike_is_result=False):
        """Enter on the box showing (crop), again if it's still there RUSH_REPRESS_S later (the press was lost), up to 3
        times: (outcome or None, the next box's (ok, frame) or None)."""
        for k in range(3):
            _rush_key("enter")
            _tr(f"Enter pressed ({k + 1})", None)
            end = time.time() + RUSH_REPRESS_S
            while time.time() < end:
                if bought_now():
                    STEPS.append(("bought seen", time.time()))
                    _tr("bought: the row sold or its units left", sr.grab(hwnd))
                    return "bought", None
                f = sr.grab(hwnd)
                ok = rc.popup_ok_button(f)
                if ok is not None:
                    c = _box_crop(f, ok)
                    if c.shape != crop.shape or float(abs(c - crop).mean()) > 6:
                        _tr("another box came", f)
                        return None, (ok, f)   # another box
                time.sleep(0.03)
            if rc.popup_ok_button(sr.grab(hwnd)) is None:   # (gone, nothing new yet: wait for what comes)
                _tr("the box went, nothing new yet", sr.grab(hwnd))
                return None, None
            _tr("the box is still there: Enter again", sr.grab(hwnd))
        return None, None

    ok, f, first = wait_box(POPUP_WAIT_S)
    if ok is None:
        frames.append(("no_box", sr.grab(hwnd)))
        _tr("no confirmation box after the double-click", frames[-1][1], waited_s=POPUP_WAIT_S)
        return "no confirmation box"
    frames.append(("first_box", f))
    STEPS.append(("first box", time.time()))
    _tr("first box", f)
    qty = int(bundles) * int(expect["bundle_size"] if expect and expect.get("bundle_size") else 1)
    if qty > 1:   # (its quantity box: from here to the end of the buy at QTY_PACE)
        quick[0], sr.BUYER_PACE[0] = True, min(QTY_PACE, sr.BUYER_PACE[0])   # (top speed's if faster)
    first = settled(ok, first)
    if qty > 1:   # (the box asks how many ITEMS: a "7 for 50,000" lot is 7, owner 2026-10-12)
        # It opens with a 1, highlighted, whatever is for sale: the number typed over it, no Backspace (was 4: ~0.5 s; owner,
        # 2026-12-14, 218), and read back before the Enter. Not the number: cleared and typed again, as it was.
        for again in (False, True):
            for _ in range(max(4, len(str(qty)) + 1) if again else 0):
                _rush_key("backspace")
            for ch in str(qty):
                _rush_key(ch)
            end = time.time() + QTY_LOOK_S
            while True:
                f = sr.grab(hwnd)
                holds = _typed_number(f, ok)
                if holds == str(qty) or time.time() >= end:
                    break
                time.sleep(0.02)
            if holds == str(qty):
                break
            frames.append(("typed_not_read", f))
            _tr(f"the quantity box reads {holds!r}, not {qty}", f)
        STEPS.append(("typed", time.time()))
        if holds.isdigit() and holds != str(qty):   # (another number, read exactly, twice: never bought)
            _cancel(hwnd)
            return f"message: the quantity box reads {holds}, not {qty}: cancelled"
        _tr(f"typed the quantity {qty}" + (" (after Backspaces)" if again else ""), f)
        ok2 = rc.popup_ok_button(f)
        first = _box_crop(f, ok2) if ok2 is not None else first
    outcome, nxt = enter_until_gone(first)
    if outcome:
        return outcome
    if nxt is None:   # the first box gone: the next one (the total price), or the result (a piece's box was the confirmation)
        end = time.time() + QTY_CONFIRM_WAIT_S
        while time.time() < end and nxt is None:
            if bought_now():
                STEPS.append(("bought seen", time.time()))
                return "bought"
            ok, f, _ = wait_box(0.05)
            if ok is not None:
                nxt = (ok, f)
    if nxt is None:
        _tr("no confirmation after the first box", sr.grab(hwnd), waited_s=QTY_CONFIRM_WAIT_S)
        return "no confirmation after the first box"
    ok, f = nxt
    frames.append(("second_box", f))
    STEPS.append(("second box", time.time()))
    _tr("second box", f)
    second_box = (f, ok)
    second = settled(ok, _box_crop(f, ok))
    outcome, after = enter_until_gone(second)
    if outcome:
        return outcome
    end, extra = time.time() + RESULT_WAIT_S, 0
    while time.time() < end:
        if bought_now():
            STEPS.append(("bought seen", time.time()))
            return "bought"
        if after is None:
            ok, f, _ = wait_box(0.03, unlike=second)
            after = (ok, f) if ok is not None else None
        if after is not None and extra < 2:
            # One more purchase box (2026-10-17 13:58, AMWF: a Mystery Palette Exchange Coupon, a time-limited NX item,
            # showed "Have you checked the time limit?", then "How many?", then "The total price is 99,999 mesos. Will
            # you make the purchase?": that third box was cancelled as a message and the buy lost): OK'd when it's a
            # purchase box and its total, where readable, is what this buy costs; any other total: cancelled.
            text = _box_text(after[1], after[0])
            if rc.PURCHASE_BOX.search(text) and not rc.INFO_BOX.search(text):
                m = re.search(r"total\s*price\s*is\s*([\d,\. ]+)", text, re.I)
                total = int(re.sub(r"\D", "", m.group(1))) if m and re.sub(r"\D", "", m.group(1)) else None
                cost = int(bundles) * int(price) if price else None
                if total is not None and cost is not None and total != cost:
                    _tr(f"a purchase box asks {total:,}, not this buy's {cost:,}: cancelled", after[1], text=text)
                    _cancel(hwnd)
                    return f"message: the total asked ({total:,}) isn't this buy's ({cost:,})"
                _tr("one more purchase box: OK'd", after[1], text=text, total=total, cost=cost)
                crop = settled(after[0], _box_crop(after[1], after[0]))
                outcome, after = enter_until_gone(crop)
                if outcome:
                    return outcome
                extra += 1
                end = time.time() + RESULT_WAIT_S
                continue
        if after is not None:   # a message instead of the item: read now (the only reading), closed
            text = _box_text(after[1], after[0])
            _tr("a message instead of the item", after[1], text=text)
            _cancel(hwnd)
            return f"message: {text}"
    text = _box_text(*second_box)
    if rc.INFO_BOX.search(text) and not rc.PURCHASE_BOX.search(text):   # (the "second box" was the game's answer)
        _tr("the second box was the game's answer", second_box[0], text=text)
        return f"message: {text}"
    _tr("not bought: no sale seen after the boxes", sr.grab(hwnd), waited_s=RESULT_WAIT_S)
    return "not bought"


STEPS = []   # (step, time) of the last buy_row_once: the order trips print them (where a buy's seconds go)


def steps_text():
    return ", ".join(f"{a} {t - STEPS[0][1]:.2f}s" for a, t in STEPS[1:]) if STEPS else ""
