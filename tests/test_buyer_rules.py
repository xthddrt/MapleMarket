"""The buy decision (buyer.on_page) on made-up pages and a made-up pricing feed, as a dry run (nothing is clicked;
the would-buy log goes to a temporary file), around the buy rule (pricing.py, owner 2026-12-14, OWNER_DECISIONS 219:
the bid, the lower of cap x our list price and what leaves the kind's minimum profit a unit; no other rule): only the
traded items (stat scrolls, NX), never an NX item untradable after a transaction, never from our own store, at least
the kind's sales known (pricing.KINDS's "sales"); the buyer's own check of an order (buyer.order_units: an item, an
equipment copy, an NPC lot); the mesos confirmation and the rush click.
(Retired 2026-10-17, owner: "retire any that isn't relevant": equipment pricing by stats, the feed's buy_limit and the
item filters v2: production no longer buys by them.) Prints each case and ends with "FAILURES: n"."""
import json
import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pricing  # noqa: E402
import buyer
import orders
# Never send real buy orders from these made-up pages (2026-10-11 night: run on desk1, whose config sends orders, they
# reached the live server as 4 orders for a shop "Tester" in channel 1 room 1)
orders.send = lambda order: None
orders.sends_orders = lambda: False
import equip_value as ev
import shop_reader as sr

CUTLUS, ORE, CHAIR = 1302010, 4010001, 3010003   # real game item ids (the buyer checks their game category)
SLOTS = buyer.upgrade_slots(CUTLUS)   # (7: the game data's)
CUTLUS_TYPICAL = 30 * math.log10(ev.ATTACK_FACTOR)   # its typical copy: 30 attack
FEED = {
    ORE: {"item_id": ORE, "kind": "stackable", "group": "Etc", "fair": 1000.0, "buy_limit": 700.0, "sell_at": 1000.0, "sigma_log10": 0.15,
        "stock_cap": None, "net_24h": 50_000, "roi_24h": 0.3},
    CUTLUS: {"item_id": CUTLUS, "kind": "equip piece", "group": "Equipment", "fair": 100_000.0, "buy_limit": 70_000.0, "sell_at": 100_000.0,
        "sigma_log10": 0.15, "stock_cap": None, "net_24h": 50_000, "roi_24h": 0.3, "stat_typical": CUTLUS_TYPICAL},
    CHAIR: {"item_id": CHAIR, "kind": "equip piece", "group": "Setup", "fair": 100_000.0, "buy_limit": 70_000.0, "sell_at": 100_000.0,
            "sigma_log10": 0.15, "stock_cap": None, "net_24h": 50_000, "roi_24h": 0.3, "stat_typical": None},
}
FACTORS = {"attack": ev.ATTACK_FACTOR, "main": ev.MAIN_FACTOR, "wdef": ev.WDEF_FACTOR}   # (the feed's meta equip_factors)
META = {"snapshot_ms": 0, "equip_factors": FACTORS}


def cutlus(price, attack, verified=True, left=SLOTS):
    stats = {"Type": "One-handed Sword", "Weapon Attack": {"value": attack}}
    if left is not None:
        stats["Remaining Enhancements"] = {"value": left}
    return {"item_name": "Cutlus", "item_id": CUTLUS, "price": price, "bundle_size": 1, "quantity": 1, "sold": 0,
            "name_checked": True, "price_checked": True, "item_id_checked": True,
            "stats": stats, "stats_checked": verified}


def ore(price, quantity=100):
    return {"item_name": "Iron Ore", "item_id": ORE, "price": price, "bundle_size": 1, "quantity": quantity, "sold": 0,
            "name_checked": True, "price_checked": True, "item_id_checked": True}


def decide(items, feed=FEED, meta=META, seller="Tester"):
    """[(position, units, skipped)] the dry run decided for a page of items."""
    for i, it in enumerate(items):
        it["position"] = i
    log = tempfile.NamedTemporaryFile(delete=False, suffix=".jsonl").name
    buyer.DRY_LOG = log
    buyer.feed = lambda: feed
    buyer._feed["meta"] = meta
    buyer.settings = lambda: (False, False)
    buyer.on_page(items, 0, None, (0, 0), seller, 1)
    out = [json.loads(line) for line in open(log, encoding="utf-8")]
    os.remove(log)
    return [(r["slot"] - 1, r["units"], r["skipped"]) for r in out]


# Only stat scrolls and NX items are traded (trade_items.py, owner 2026-10-11)
checks = []
SCROLL, RING = 2040001, 1112215   # Hat Accuracy Scroll: Intermediate, Kitty Chat Ring (NX)
def offer(item_id, name, price, quantity=1):
    return {"item_name": name, "item_id": item_id, "price": price, "bundle_size": 1, "quantity": quantity, "sold": 0,
            "name_checked": True, "price_checked": True, "item_id_checked": True}
TF = dict(FEED)
for iid, kind, group in ((SCROLL, "stackable", "Scroll"), (RING, "NX piece", "NX")):   # (group: the row's pricing kind)
    TF[iid] = {"item_id": iid, "kind": kind, "group": group, "fair": 100_000.0, "buy_limit": 14_000.0, "sell_at": 100_000.0,
               "sigma_log10": 0.15, "stock_cap": None, "net_24h": 50_000, "roi_24h": 0.3, "slot_units": 1, "n_sales": 50}
checks.append(("traded list: ore (Etc) under its limit: not bought", decide([ore(600)], feed=TF), []))
checks.append(("traded list: a typical Cutlus (regular equipment) under its limit: not bought",
               decide([cutlus(65_000, 30)], feed=TF), []))
checks.append(("traded list: a stat scroll under its limit: bought",
               decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 13_000)], feed=TF), [(0, 1, None)]))
# A piece (not stackable) is a buy only at a fair of 40,000 or more, as equipment (owner, 2026-11-25: "anything that
# is not a stackable needs fair of 40k or more to be considered a buy trigger")
STARS = 2070006   # Ilbi Throwing Stars (Subi is on the not-traded list): an NX piece in the feed (a set)
_lowF = dict(TF)
_lowF[STARS] = dict(TF[RING], item_id=STARS, fair=39_999.0, sell_at=39_999.0, buy_limit=10_000.0)
_lowF[SCROLL] = dict(TF[SCROLL], fair=39_999.0, sell_at=39_999.0)
_p15 = 15_000   # (a scroll at fair 39,999 bought here brings ~23.8k a unit: over half MIN_PROFIT, under the whole)
checks.append(("no piece floor since 2026-12-13 (OWNER_DECISIONS 201): a piece (Ilbi stars, NX in this feed) with fair 39,999 "
               "at 100: a buy; a stackable scroll at that fair, 2 at 15,000 (~23.8k a unit, over MIN_PROFIT 20,000): a buy",
               (decide([offer(STARS, "Subi Throwing Stars", 100)], feed=_lowF),
                decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", _p15, 2)], feed=_lowF)),
               ([(0, 1, None)], [(0, 2, None)])))
_saved_feed = buyer.feed
buyer.feed = lambda: _lowF
try:
    checks.append(("... and the buyer takes such an order",
                   buyer.order_units({"item_id": STARS, "item_name": "Subi Throwing Stars", "price": 100,
                                      "bundle_size": 1, "units": 1}),
                   (1, "the rule buys it")))
finally:
    buyer.feed = _saved_feed
# No minimum fair (the floors of 2026-11-26, 10,000 a stackable and 40,000 a piece, went 2026-12-13, OWNER_DECISIONS 201,
# and their code 2026-12-14): the minimum profit a unit decides alone
_cheap, _ten = dict(TF), dict(TF)
_cheap[SCROLL] = dict(TF[SCROLL], fair=9_999.0, sell_at=9_999.0)
_ten[SCROLL] = dict(TF[SCROLL], fair=10_000.0, sell_at=10_000.0)
# An offer is a buy only when ONE UNIT brings its kind's minimum profit (pricing.KINDS) or more at our list (owner, 2026-12-10 ~17:00,
# OWNER_DECISIONS 163: "minimum profit needed per trip (by trip i mean per unit ...) 25k for NX, 50k for Scrolls and ETC
# and all others, 100k+ for Equipments and Stars"; a whole lot's from 2026-12-03 to that day): a scroll at fair 10,000
# never (one unit brings 9,599 at 100), however many units; one at fair 100,000 at _pm or under
_one = pricing.profit(10_000, 100)
_WHY = "not a buy by the rule here (the feed changed since it was sent?): "   # (buyer.order_units's refusal)
checks.append(("a stackable scroll with fair 9,999, 1,000 at 100: not a buy; at fair 10,000 not either (one unit brings 9,599, "
               "under MIN_PROFIT a unit, however many units)",
               (decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 100, 1_000)], feed=_cheap),
                decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 100, 1_000)], feed=_ten)), ([], [])))
MIN_PROFIT = pricing.KINDS["Scroll"]["min_profit"]   # (20,000 a unit; NX 10,000, equipment and stars 80,000)
_pm = int(pricing.profit(100_000, 0) - MIN_PROFIT)   # (one unit at it brings MIN_PROFIT or a little more: the bid, 76,999)
checks.append((f"... at fair 100,000: 3 at {_pm:,} a buy, all 3 (one unit brings MIN_PROFIT); 1 at {_pm + 1:,}: a mesos "
               f"under it: no order; 2 at {_pm + 1:,}: none either (no shop total since 2026-12-13)",
               (decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", _pm, 3)], feed=TF),
                decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", _pm + 1, 1)], feed=TF),
                decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", _pm + 1, 2)], feed=TF)),
               ([(0, 3, None)], [], [])))
buyer.feed = lambda: _ten
try:
    checks.append(("... and the buyer declines such an order sent by a PC on older code, before any trip, whatever its units",
                   (buyer.order_units({"item_id": SCROLL, "item_name": "Hat Accuracy Scroll: Intermediate", "price": 100,
                                       "bundle_size": 1, "units": 1_000})),
                   (0, _WHY + f"a unit brings {_one:,.0f} at our list price 9,999, under the {MIN_PROFIT:,} a unit of Scroll "
                       "needs; 100 each, our list price 10,000")))
finally:
    buyer.feed = _saved_feed
buyer.feed = lambda: TF
try:
    checks.append((f"... at fair 100,000 and {_pm:,} it takes the 3",
                   buyer.order_units({"item_id": SCROLL, "item_name": "Hat Accuracy Scroll: Intermediate", "price": _pm,
                                      "bundle_size": 1, "units": 3}), (3, "the rule buys it")))
finally:
    buyer.feed = _saved_feed
# ... every kind, each its own: an NX piece at fair 40,000 under 0.80 x it but bringing under an NX piece's 10,000 at our
# list, and an equipment copy under equipment's 80,000
_nx50 = dict(TF)
_nx50[RING] = dict(TF[RING], fair=40_000.0, sell_at=40_000.0)
_nx_one = pricing.profit(40_000, 29_000)
buyer.feed = lambda: _nx50
try:
    checks.append(("... and the buyer declines such an NX order before any trip",
                   buyer.order_units({"item_id": RING, "item_name": "Kitty Chat Ring", "price": 29_000, "bundle_size": 1,
                                      "units": 1}),
                   (0, _WHY + f"a unit brings {_nx_one:,.0f} at our list price 39,999, under the "
                       f"{pricing.KINDS['NX']['min_profit']:,} a unit of NX needs; 29,000 each, our list price 40,000")))
    checks.append(("... at 13,000 it brings an NX piece's 10,000 and more (25,799): taken",
                   buyer.order_units({"item_id": RING, "item_name": "Kitty Chat Ring", "price": 13_000, "bundle_size": 1,
                                      "units": 1}), (1, "the rule buys it")))
finally:
    buyer.feed = _saved_feed
# (an equipment order: the same bid here on the list price it carries, the chance taken as 1, pricing.why_not, said by
#  whichever line is the bid there; its chance and its list price are the server's. Until 2026-12-14 only the minimum
#  profit was asked here: 160,000 on 200,000 was declined for bringing 33,999, as now; 800,000 on 1,000,000, which
#  brings 169,999, went on to the server's rule; at 0.80 x 1,000,000 the cap's bid now, so 800,001 is over it)
_is_equip = buyer.is_equip
buyer.is_equip = lambda i: i == 1302000
try:
    MIN_TOP = pricing.KINDS["Equipment"]["min_profit"]
    _eq = pricing.profit(200_000, 120_000)
    _eq_ok = int(pricing.profit(200_000, 0) - MIN_TOP) - 1_000   # (brings a little over equipment's 80,000)
    _sword = lambda price: buyer.order_units({"item_id": 1302000, "item_name": "Sword", "price": price,   # noqa: E731
                                              "bundle_size": 1, "units": 1, "fair": 200_000.0})
    checks.append((f"... an equipment order bringing under equipment's 80,000 at our list (160,000 or 120,000 on 200,000), "
                   f"or over 0.80 x its list price where that is the bid (800,001 on 1,000,000): declined before the trip; "
                   f"at {_eq_ok:,} on 200,000: the server's rule decided it",
                   (_sword(160_000), _sword(120_000), _sword(_eq_ok),
                    buyer.order_units({"item_id": 1302000, "item_name": "Sword", "price": 800_001, "bundle_size": 1,
                                       "units": 1, "fair": 1_000_000.0})),
                   ((0, f"not a buy at our list price: a unit brings {pricing.profit(200_000, 160_000):,.0f} at our list "
                        f"price 199,999, under the {MIN_TOP:,} a unit of Equipment needs"),
                    (0, f"not a buy at our list price: a unit brings {_eq:,.0f} at our list price 199,999, under the "
                        f"{MIN_TOP:,} a unit of Equipment needs"),
                    (None, "equipment: the server's rule decided it"),
                    (0, "not a buy at our list price: over the bid 800,000: 0.8 x our list price 1,000,000 x chance 1.00"))))
finally:
    buyer.is_equip = _is_equip
buyer.feed = lambda: _cheap
try:
    checks.append(("... and the buyer declines such an order, before any trip: no floor since 2026-12-13, its unit's profit",
                   buyer.order_units({"item_id": SCROLL, "item_name": "Hat Accuracy Scroll: Intermediate", "price": 100,
                                      "bundle_size": 1, "units": 1}),
                   (0, _WHY + f"a unit brings {pricing.profit(9_999, 100):,.0f} at our list price 9,999, under the "
                       f"{MIN_PROFIT:,} a unit of Scroll needs; 100 each, our list price 9,999")))
finally:
    buyer.feed = _saved_feed
# The list price an order carries (the server's, cut when another seller offers it for less) decides when it is under
# this PC's own (buyer.order_units: never above the order's): 3 scrolls at 70,000 are a buy at our 100,000 (bid 76,999),
# not at an order's 90,000 (a unit brings 17,299); an order's higher one changes nothing
buyer.feed = lambda: TF
try:
    _o70 = {"item_id": SCROLL, "item_name": "Hat Accuracy Scroll: Intermediate", "price": 70_000, "bundle_size": 1, "units": 3}
    checks.append(("order_units: judged at the order's list price when it is under ours (90,000: declined), at ours when "
                   "it is over (200,000) or not given: all 3",
                   (buyer.order_units(dict(_o70, fair=90_000.0)), buyer.order_units(dict(_o70, fair=200_000.0)),
                    buyer.order_units(_o70)),
                   ((0, _WHY + f"a unit brings {pricing.profit(90_000, 70_000):,.0f} at our list price 89,999, under the "
                        f"{MIN_PROFIT:,} a unit of Scroll needs; 70,000 each, our list price 90,000"),
                    (3, "the rule buys it"), (3, "the rule buys it"))))
finally:
    buyer.feed = _saved_feed
# An NPC lot's order (purpose "npc", buyer.npc_offer's; or an item not on the buy list): the NPC rule, 25% or more under
# its NPC price and 10,000 or more over its cost there, whatever the item; an equipment copy's too since 2026-12-14 (it
# was judged by the equipment rule, its NPC price as the fair: never 80,000 a unit, so always declined)
SHIELD, ORI = 1092020, 4010005   # Steel Ancient Shield (NPC 38,000), Orihalcon Ore (NPC 100; on the not-traded list)
_npc = lambda iid, price, units=1, **kw: buyer.order_units(dict(   # noqa: E731
    {"item_id": iid, "item_name": "x", "price": price, "bundle_size": 1, "units": units}, **kw))
checks.append(("order_units, an NPC order: an equipment copy at half its NPC price a buy, at 0.80 of it not; 1,000 ores at "
               "50 (NPC 100) a buy, with the purpose or without (not on the buy list), at 80 not",
               (buyer.npc_price(SHIELD), buyer.is_equip(SHIELD), buyer.npc_price(ORI),
                _npc(SHIELD, 19_000, purpose="npc", fair=38_000.0), _npc(SHIELD, 30_400, purpose="npc", fair=38_000.0),
                _npc(ORI, 50, 1_000, purpose="npc"), _npc(ORI, 50, 1_000), _npc(ORI, 80, 1_000, purpose="npc")),
               (38_000, True, 100,
                (1, "a buy to sell to an NPC"), (0, "not a buy to sell to an NPC (1 x 30,400, NPC 38,000)"),
                (1_000, "a buy to sell to an NPC"), (1_000, "a buy to sell to an NPC"),
                (0, "not a buy to sell to an NPC (1000 x 80, NPC 100)"))))
# NX items: bought only once their tooltip was read without "Untradable after transaction" (nx_trade.py, owner 2026-10-13)
import nx_trade
import tempfile
nx_trade.FILE = os.path.join(tempfile.mkdtemp(), "nx_trade.json")   # (not this PC's record)
nx_trade.SHARE = False   # (nothing sent to or read from the server)
nx_trade._data.clear()
# (not read yet: the tooltip is read at the deal (buyer.nx_ready hovers the row); here a stand-in reads a saved tooltip)
import cv2
_fx = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "nx")
real_ready = buyer.nx_ready
def fake_ready(fixture):
    def ready(hwnd, anchor, row, item_id, name):
        if nx_trade.status(item_id) is None:
            nx_trade.learn([item_id], name, cv2.imread(os.path.join(_fx, fixture)), "test")
        return real_ready(hwnd, anchor, row, item_id, name)
    return ready
buyer.nx_ready = fake_ready("hearts_tights_tradable.png")
checks.append(("traded list: an NX item under its limit, its tooltip not read yet: read at the deal, tradable: bought",
               decide([offer(RING, "Kitty Chat Ring", 13_000)], feed=TF), [(0, 1, None)]))
nx_trade._data.clear(); nx_trade.FILE = os.path.join(tempfile.mkdtemp(), "nx_trade.json")
buyer.nx_ready = fake_ready("safety_charm_untradable.png")
checks.append(("traded list: an NX item under its limit, read at the deal, untradable after a transaction: skipped, logged why",
               decide([offer(RING, "Kitty Chat Ring", 13_000)], feed=TF), [(0, 1, 'an NX item untradable after a transaction (its tooltip): never bought')]))
buyer.nx_ready = real_ready

# Time-limited items aren't bought at all (owner, 2026-10-17: "i plan on not trading time limited items period")
for iid, name in ((2430045, "Mystery Palette Exchange Coupon"), (5222001, "Founder's Mystery Fashion Crate")):
    TF[iid] = dict(TF[RING], item_id=iid)
    checks.append((f"buy list: {name} (time-limited) under its limit: not bought",
                   decide([offer(iid, name, 13_000)], feed=TF), []))
# ... nor a copy the shop's packet says expires, of an item we do buy (OWNER_DECISIONS 34)
checks.append(("a time-limited copy (the packet's expires_at) of a scroll we buy, under its limit: not bought, not logged",
               decide([dict(offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 13_000), expires_at="2026-12-20T00:00:00")],
                      feed=TF), []))

# At least the kind's sales of the item known (pricing.KINDS's "sales", 5; the saved parameter, owner 2026-10-17: kept)
TF9 = dict(TF)
TF9[SCROLL] = dict(TF[SCROLL], n_sales=4)   # (MIN_SALES 5 since 2026-12-13, OWNER_DECISIONS 201; 10 before)
checks.append(("an item with 4 sales known (minimum 5): skipped",
               decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 13_000)], feed=TF9),
               [(0, 1, "fewer than 5 sales of the item known (4)")]))
TF9[SCROLL] = dict(TF[SCROLL], n_sales=5)
checks.append(("...with 5 sales known: bought", decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 13_000)], feed=TF9),
               [(0, 1, None)]))
# (the buyer's own check asks the sales too since 2026-12-14, as the scraper always did: pricing.units, the price first)
_o13 = {"item_id": SCROLL, "item_name": "Hat Accuracy Scroll: Intermediate", "price": 13_000, "bundle_size": 1, "units": 1}
buyer.feed = lambda: {**TF9, SCROLL: dict(TF[SCROLL], n_sales=4)}
try:
    _few = buyer.order_units(_o13)
    _dear = buyer.order_units(dict(_o13, price=90_000))
    buyer.feed = lambda: TF9
    checks.append(("order_units: an order of an item with 4 sales known here: declined for the sales; one over the bid: "
                   "for its price (the price is asked first: no word of the sales); with 5 sales: taken",
                   (_few, _dear, buyer.order_units(_o13)),
                   ((0, _WHY + "fewer than 5 sales of the item known (4); 13,000 each, our list price 100,000"),
                    (0, _WHY + "a unit brings 6,999 at our list price 99,999, under the 20,000 a unit of Scroll needs; "
                               "90,000 each, our list price 100,000"),
                    (1, "the rule buys it"))))
finally:
    buyer.feed = _saved_feed

# Our other money account's store (AMWF / Thrifty) is never bought from, nor sent as an order (review L5, 2026-10-12)
checks.append(("our own store (Thrifty): a scroll under its limit: not bought",
               decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 13_000)], feed=TF, seller="Thrifty"), []))
checks.append(("...the same offer from another seller: bought",
               decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 13_000)], feed=TF), [(0, 1, None)]))

# Mesos confirmed before a low value may start a swap (review M7, 2026-10-12: one 10x misread must not)
buyer.LAST_MESOS[0], buyer._MESOS_OK[0], buyer._SUBSTITUTED[0] = None, False, False
buyer.set_mesos(2564, "read")
m1 = buyer.mesos_confirmed()
buyer.set_mesos(79640, "read")
m2 = buyer.mesos_confirmed()
buyer.set_mesos(79500, "read")
m3 = buyer.mesos_confirmed()
buyer.set_mesos(70000, "spent")
m4 = buyer.mesos_confirmed()
checks.append(("mesos: a first reading, then a jump: not confirmed; a reading that agrees: confirmed; less a buy: still",
               (m1, m2, m3, m4), (False, False, True, True)))
buyer.LAST_MESOS[0], buyer._MESOS_OK[0] = None, False
buyer.set_mesos(24999, "refused")
checks.append(("mesos: the game's 'not enough mesos' confirms at once", buyer.mesos_confirmed(), True))
buyer.LAST_MESOS[0], buyer._MESOS_OK[0] = None, False

# A rush retry on a row left selected (orange, unreadable) by a click that opened no box: bought if an earlier try this
# visit read it as the offer, refused otherwise; a row read as another offer is refused either way (2026-10-13 order 264)
import cv2
import room_crawler as rc
_shop = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "shop")
AXE = {"item_name": "One-Handed Axe Attack Scroll: Intermediate", "bundle_size": 1, "price": 18_300}
real = (sr.grab, sr.click, rc.popup_ok_button, buyer.POPUP_WAIT_S)
clicks = []
sr.click = lambda *a, **k: clicks.append(a)
rc.popup_ok_button = lambda f: None
buyer.POPUP_WAIT_S = 0.05


def rush(fixture, checked, expect=AXE, listed=False):
    frame = cv2.imread(os.path.join(_shop, fixture + ".png"))
    sr.grab = lambda hwnd: frame
    clicks.clear()
    out = buyer._buy_row_rush(None, sr.find_anchor(frame), 5, expect=expect, checked=checked, listed=listed)
    return out.split(":")[0], len(clicks)


checks.append(("rush: the row read as the offer: clicked", rush("rush_row_read", False), ("no confirmation box", 1)))
checks.append(("rush: the row selected, not read before: not clicked", rush("rush_row_selected", False),
               ("row isn't the offer read (changed, or not readable now)", 0)))
checks.append(("rush: the row selected, read by the try before: clicked", rush("rush_row_selected", True),
               ("no confirmation box", 1)))
checks.append(("rush: the row read as another offer, even after a try: not clicked",
               rush("rush_row_read", True, dict(AXE, price=99_999)),
               ("row isn't the offer read (changed, or not readable now)", 0)))
# (owner, 2026-11-26: "if packets fully agree then you should buy": the server's list says the row is the offer)
checks.append(("rush: the server's list has the offer there, the row read as another: clicked all the same",
               rush("rush_row_read", False, dict(AXE, price=99_999), listed=True), ("no confirmation box", 1)))
# (2026-11-30 23:13 order 626: the server's list had the row unsold, another buyer took it as we clicked: no box, and the
#  greyed row was double-clicked twice more; now the next try sees it greyed and stops)
_mask = [cv2.imread(os.path.join(_shop, n + ".png")) for n in ("rush_listed_unsold", "rush_listed_greyed")]
sr.grab = lambda hwnd: _mask[1 if clicks else 0]
real_shot, buyer._shot = buyer._shot, lambda *a, **k: None
clicks.clear()
out = buyer.buy_row_rush(None, sr.find_anchor(_mask[0]), 2, expect=dict(AXE, item_name="Butterfly Ball Mask", price=25_000),
                         listed=True)
checks.append(("rush: listed, no box, the row greyed by then: not clicked again", (out, len(clicks)),
               ("sold before the click", 1)))
buyer._shot = real_shot
sr.grab, sr.click, rc.popup_ok_button, buyer.POPUP_WAIT_S = real
real_lines = sr.exact_lines
sr.exact_lines = lambda row: ("Orange Hard-Rimmed GI...", "1 for 70,000 mesos")   # (order 155: its cut "Gl..." read so)
checks.append(("row_matches: a cut name whose small l reads as a capital I is still the offer",
               buyer.row_matches(None, {"item_name": "Orange Hard-Rimmed Glasses", "price": 70_000, "bundle_size": 1}),
               True))
sr.exact_lines = real_lines

# Equipment in the buy triggers (owner, 2026-11-25: "i want to be buying equipments as well that hit buy trigger"; "make
# sure equipments are now in the buy triggers when a good deal comes"): a copy the equipment rule buys (equip_feed.decide
# on its table: 3 sales of copies with its stats) is decided for one unit and sent as a buy order by a PC that doesn't
# buy, with its copy's list price and its bid; one over the bid isn't; and the buyer takes such an order as sent.
import equip_feed  # noqa: E402
_group = {"s": [[200_000, "a", "01"], [210_000, "b", "02"], [190_000, "c", "03"]], "a": []}
_table = {"items": {str(CUTLUS): {equip_feed.copy_key(cutlus(1, 30)["stats"]): _group}}}
_saved = buyer.equip_table, orders.send, orders.sends_orders, sr.CURRENT_SIGN, buyer._row_ref
sent = []
buyer.equip_table = lambda: _table
orders.send, orders.sends_orders, sr.CURRENT_SIGN, buyer._row_ref = sent.append, (lambda: True), (10, 20), (lambda *a: None)
try:
    # (3 sales without times: chance 3 x 200,000 / (3 x 200,000 + bar), pricing.chance; the bid the lower of 0.75 x 200,000 x chance and what
    #  leaves equipment's 80,000, 113,999 (since 2026-12-18, bar 500,000, OWNER_DECISIONS 293: chance 0.545, the cap's 87,273; 96,000 at
    #  400,000 from 2026-12-16). Until 2026-12-14 the equipment S-curve's ~65,700)
    got = decide([cutlus(30_000, 30), cutlus(190_000, 30)], feed=TF)
    # a new item (first sold 3 h ago by the feed's row): its list price cut 27% (pricing.KINDS's new_cut) to ~146,900,
    # the bid what leaves 80,000 there, ~61,600: a copy at 85,000 (a buy were the item not new) isn't one
    TFN = {**TF, CUTLUS: dict(TF[CUTLUS], first_seen_ms=buyer.time.time() * 1000 - 3 * 3_600_000)}
    _sent = len(sent)
    got_new = (decide([cutlus(100_000, 30)], feed=TFN), decide([cutlus(25_000, 30)], feed=TFN),
               decide([cutlus(85_000, 30)], feed=TF))
    sent_new = [o["price"] for o in sent[_sent:]]
    del sent[_sent:]
finally:
    buyer.equip_table, orders.send, orders.sends_orders, sr.CURRENT_SIGN, buyer._row_ref = _saved
_p = equip_feed.price(_group, "Tester", None)
_fair = round(_p["fair"])
checks.append(("equipment: a copy at 30,000 under the equipment rule's bid: one unit, sent as a buy order with its copy's "
               "list price (200,000) and its bid (the lower of 0.75 x 200,000 x its chance and 0.97 x 199,999 - "
               "80,000); the same copy at 190,000: nothing",
               ((_fair, round(_p["chance"], 6)), got,
                [(o["item_id"], o["price"], o["units"], round(o["fair"]), round(o["buy_limit"])) for o in sent]),
               ((200_000, round(equip_feed.P.chance(3, 0, 200_000), 6)), [(0, 1, None)],
                [(CUTLUS, 30_000, 1, _fair, round(equip_feed.P.bid("Equipment", 200_000, equip_feed.P.chance(3, 0, 200_000))))])))
checks.append(("... a new item's copy (first sold 3 h ago): at 100,000 over its cut bid, nothing; at 25,000 under it, sent; "
               "at 85,000 when the item isn't new: sent",
               (got_new, sent_new), (([], [(0, 1, None)], [(0, 1, None)]), [25_000, 85_000])))
checks.append(("... and the buyer takes an equipment order as sent (the sending PC's rule decided it)",
               buyer.order_units({"item_id": CUTLUS, "price": 40_000, "bundle_size": 1, "units": 1})[0], None))

bad = 0
# The "no order" offers (owner, 2026-12-09: "when we scan a shop it should immediately tell us a buy order or no-order and
# have them share a path"): a sold slot the rule takes, and an offer skipped here, sent the order's way at once
sent = []
orders.sends_orders, orders.send = (lambda: True), sent.append
buyer.sync_client.load_config = lambda: {"machine": "test"}
sr.CURRENT_SIGN, sr.CHANNEL = (1, 2), 5
TF8 = dict(TF)
TF8[SCROLL] = dict(TF[SCROLL], n_sales=4)
_sold, _dear = (dict(offer(SCROLL, "Hat Accuracy Scroll: Intermediate", p), sold=1) for p in (13_000, 90_000))
_logged = decide([_sold, _dear, offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 13_000), offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 13_000)], feed=TF)
_logged8 = decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 13_000)], feed=TF8)
checks.append(("no orders: a sold slot the rule takes (slot 1) and an offer skipped here (4 sales known) go the order's "
               "way with why; a sold slot it doesn't take (slot 2) nothing; sold slots never in the would-buy log",
               ([(o["slot"], o.get("no_order"), o.get("sold")) for o in sent], [r[0] for r in _logged], _logged8),
               ([(1, "sold before we read it", True), (3, None, None), (4, None, None),
                 (1, "fewer than 5 sales of the item known (4)", False)], [2, 3], [(0, 1, "fewer than 5 sales of the item known (4)")])))
# as before the one pricing module (2026-12-14): a sold slot the rule takes by its price is a "sold before we read it" row
# whatever the sales known; less than one bundle left of a stack is nothing to buy: no log line, nothing sent
del sent[:]
_logged = decide([dict(offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 13_000), sold=1)], feed=TF8)
_part = dict(offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 5 * 13_000, quantity=3), bundle_size=5)
_logged += decide([_part], feed=TF)
checks.append(("a sold slot of an item with 4 sales known: a \"sold before we read it\" row all the same; 3 left of a "
               "5-bundle at a buy's price: nothing logged, nothing sent",
               ([(o["slot"], o.get("no_order"), o.get("sold")) for o in sent], _logged),
               ([(1, "sold before we read it", True)], [])))
# an order sent as an NPC buy of something we trade that has no NPC price here: the item's own rule decides (not "not
# an item we buy")
_untradable, nx_trade.untradable = nx_trade.untradable, (lambda iid: False)
checks.append(("order_units, purpose npc, a traded item without an NPC price here: its own rule",
               (buyer.npc_price(RING) > 1,
                buyer.order_units({"item_id": RING, "item_name": "Kitty Chat Ring", "price": 13_000, "bundle_size": 1,
                                   "units": 1, "purpose": "npc"})),
               (False, (1, "the rule buys it"))))
nx_trade.untradable = _untradable
orders.sends_orders, orders.send = (lambda: False), (lambda order: None)

for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
