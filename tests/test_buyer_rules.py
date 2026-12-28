"""The buy decision (buyer.on_page) on made-up pages and a made-up pricing feed, as a dry run (nothing is clicked;
the would-buy log goes to a temporary file), around the buy rule (pricing.py; OWNER_DECISIONS 219): only the traded
items, never an NX item untradable after a transaction, never from our own store, at least the kind's sales known
(pricing.KINDS's "sales"); the buyer's own check of an order (buyer.order_units: an item, an equipment copy, an NPC
lot); the mesos confirmation and the rush click. Prints each case and ends with "FAILURES: n"."""
import json
import os
import sqlite3
import sys
import tempfile
from conclude import conclude

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pricing  # noqa: E402
import buyer
import equip_value
import orders
# Never send real buy orders from these made-up pages (2026-10-11: run on a PC whose config sends orders, 4 of them
# reached the live server)
orders.send = lambda order: None
orders.sends_orders = lambda: False
import shop_reader as sr

# Real game item ids (the buyer checks their game category). SCROLL: Hat Accuracy Scroll: Intermediate; RING: Kitty Chat
# Ring (NX); STARS: Ilbi Throwing Stars (Subi is on the not-traded list)
CUTLUS, ORE, SCROLL, RING, STARS = 1302010, 4010001, 2040001, 1112215, 2070006
SLOTS = equip_value.load_slots(sqlite3.connect(sr.DB_PATH)).get(CUTLUS)   # (7: the game data's)
TF = {   # the feed's rows (group: the row's pricing kind)
    ORE: {"item_id": ORE, "kind": "stackable", "group": "Etc", "fair": 1000.0},
    CUTLUS: {"item_id": CUTLUS, "kind": "equip piece", "group": "Equipment", "fair": 100_000.0},
    SCROLL: {"item_id": SCROLL, "kind": "stackable", "group": "Scroll", "fair": 100_000.0, "n_sales": 50},
    RING: {"item_id": RING, "kind": "NX piece", "group": "NX", "fair": 100_000.0, "n_sales": 50},
}


def offer(item_id, name, price, quantity=1):
    return {"item_name": name, "item_id": item_id, "price": price, "bundle_size": 1, "quantity": quantity, "sold": 0,
            "name_checked": True, "price_checked": True, "item_id_checked": True}


def scroll(price, quantity=1):
    return offer(SCROLL, "Hat Accuracy Scroll: Intermediate", price, quantity)


def cutlus(price, attack):
    return dict(offer(CUTLUS, "Cutlus", price), stats_checked=True,
                stats={"Type": "One-handed Sword", "Weapon Attack": {"value": attack}, "Remaining Enhancements": {"value": SLOTS}})


def changed(item_id, **kw):
    """TF with these values of the item's row changed."""
    return {**TF, item_id: dict(TF[item_id], **kw)}


def decide(items, feed, seller="Tester"):
    """[(position, units, skipped)] the dry run decided for a page of items."""
    for i, it in enumerate(items):
        it["position"] = i
    log = tempfile.NamedTemporaryFile(delete=False, suffix=".jsonl").name
    buyer.DRY_LOG = log
    buyer.feed = lambda: feed
    buyer._feed["meta"] = {"snapshot_ms": 0}
    buyer.buys_live = lambda: False
    buyer.on_page(items, 0, None, (0, 0), seller, 1)
    out = [json.loads(line) for line in open(log, encoding="utf-8")]
    os.remove(log)
    return [(r["slot"] - 1, r["units"], r["skipped"]) for r in out]


def order_units(feed, item_id, price, units=1, **kw):
    """What the buyer says to an order of these units at price each, on this feed."""
    buyer.feed = lambda: feed
    return buyer.order_units(dict({"item_id": item_id, "item_name": "x", "price": price, "bundle_size": 1, "units": units}, **kw))


checks = []
checks.append(("traded list: ore (Etc) under its limit: not bought", decide([offer(ORE, "Iron Ore", 600, 100)], feed=TF), []))
checks.append(("traded list: a typical Cutlus (regular equipment) under its limit: not bought",
               decide([cutlus(65_000, 30)], feed=TF), []))
checks.append(("traded list: a stat scroll under its limit: bought", decide([scroll(13_000)], feed=TF), [(0, 1, None)]))
_low = {**changed(SCROLL, fair=39_999.0), STARS: dict(TF[RING], item_id=STARS, fair=39_999.0)}
checks.append(("no piece floor since 2026-12-13 (OWNER_DECISIONS 201): a piece (Ilbi stars, NX in this feed) with fair 39,999 "
               "at 100: a buy; a stackable scroll at that fair, 2 at 15,000 (~23.8k a unit, over MIN_PROFIT 20,000): a buy",
               (decide([offer(STARS, "Subi Throwing Stars", 100)], feed=_low), decide([scroll(15_000, 2)], feed=_low)),
               ([(0, 1, None)], [(0, 2, None)])))
checks.append(("... and the buyer takes such an order", order_units(_low, STARS, 100), (1, "the rule buys it")))
# No minimum fair: an offer is a buy only when ONE UNIT brings its kind's minimum profit (pricing.KINDS) at our list price,
# however many units (owner, 2026-12-10 and 12-13; OWNER_DECISIONS 163, 201)
_cheap, _ten = changed(SCROLL, fair=9_999.0), changed(SCROLL, fair=10_000.0)
_WHY = "not a buy by the rule here (the feed changed since it was sent?): "   # (buyer.order_units's refusal)
checks.append(("a stackable scroll with fair 9,999, 1,000 at 100: not a buy; at fair 10,000 not either (one unit brings 9,599, "
               "under MIN_PROFIT a unit, however many units)",
               (decide([scroll(100, 1_000)], feed=_cheap), decide([scroll(100, 1_000)], feed=_ten)), ([], [])))
MIN_PROFIT = pricing.KINDS["Scroll"]["min_profit"]
_pm = int(pricing.profit(100_000, 0) - MIN_PROFIT)   # (one unit at it brings MIN_PROFIT or a little more: the bid, 76,999)
checks.append((f"... at fair 100,000: 3 at {_pm:,} a buy, all 3 (one unit brings MIN_PROFIT); 1 at {_pm + 1:,}: a mesos "
               f"under it: no order; 2 at {_pm + 1:,}: none either (no shop total since 2026-12-13)",
               (decide([scroll(_pm, 3)], feed=TF), decide([scroll(_pm + 1)], feed=TF), decide([scroll(_pm + 1, 2)], feed=TF)),
               ([(0, 3, None)], [], [])))
checks.append(("... and the buyer declines such an order sent by a PC on older code, before any trip, whatever its units",
               order_units(_ten, SCROLL, 100, 1_000),
               (0, _WHY + f"a unit brings {pricing.profit(10_000, 100):,.0f} at our list price 9,999, under the {MIN_PROFIT:,} "
                          "a unit of Scroll needs; 100 each, our list price 10,000")))
checks.append((f"... at fair 100,000 and {_pm:,} it takes the 3", order_units(TF, SCROLL, _pm, 3), (3, "the rule buys it")))
# ... every kind, each its own minimum: an NX piece at fair 40,000 (29,000 is under 0.80 x it), an equipment copy
_nx40 = changed(RING, fair=40_000.0)
checks.append(("... and the buyer declines such an NX order before any trip", order_units(_nx40, RING, 29_000),
               (0, _WHY + f"a unit brings {pricing.profit(40_000, 29_000):,.0f} at our list price 39,999, under the "
                          f"{pricing.KINDS['NX']['min_profit']:,} a unit of NX needs; 29,000 each, our list price 40,000")))
checks.append(("... at 13,000 it brings an NX piece's 10,000 and more (25,799): taken", order_units(_nx40, RING, 13_000),
               (1, "the rule buys it")))
# (an equipment order: the same bid here on the list price it carries, the chance taken as 1, and pricing.why_not's words
#  for whichever line is the bid there; its chance and its list price are the server's)
_is_equip = buyer.is_equip
buyer.is_equip = lambda i: i == 1302000
MIN_TOP = pricing.KINDS["Equipment"]["min_profit"]
_eq_ok = int(pricing.profit(200_000, 0) - MIN_TOP) - 1_000   # (brings a little over equipment's 80,000)
checks.append((f"... an equipment order bringing under equipment's 80,000 at our list (160,000 or 120,000 on 200,000), "
               f"or over 0.80 x its list price where that is the bid (800,001 on 1,000,000): declined before the trip; "
               f"at {_eq_ok:,} on 200,000: the server's rule decided it",
               tuple(order_units(TF, 1302000, price, fair=fair) for price, fair in (
                   (160_000, 200_000.0), (120_000, 200_000.0), (_eq_ok, 200_000.0), (800_001, 1_000_000.0))),
               ((0, f"not a buy at our list price: a unit brings {pricing.profit(200_000, 160_000):,.0f} at our list "
                    f"price 199,999, under the {MIN_TOP:,} a unit of Equipment needs"),
                (0, f"not a buy at our list price: a unit brings {pricing.profit(200_000, 120_000):,.0f} at our list "
                    f"price 199,999, under the {MIN_TOP:,} a unit of Equipment needs"),
                (None, "equipment: the server's rule decided it"),
                (0, "not a buy at our list price: over the bid 800,000: 0.8 x our list price 1,000,000 x chance 1.00"))))
buyer.is_equip = _is_equip
checks.append(("... and the buyer declines such an order, before any trip: no floor since 2026-12-13, its unit's profit",
               order_units(_cheap, SCROLL, 100),
               (0, _WHY + f"a unit brings {pricing.profit(9_999, 100):,.0f} at our list price 9,999, under the "
                          f"{MIN_PROFIT:,} a unit of Scroll needs; 100 each, our list price 9,999")))
# The list price an order carries (the server's, cut when another seller offers it for less) decides when it is under
# this PC's own: 3 scrolls at 70,000 are a buy at our 100,000 (bid 76,999), not at an order's 90,000 (a unit brings 17,299)
checks.append(("order_units: judged at the order's list price when it is under ours (90,000: declined), at ours when "
               "it is over (200,000) or not given: all 3",
               (order_units(TF, SCROLL, 70_000, 3, fair=90_000.0), order_units(TF, SCROLL, 70_000, 3, fair=200_000.0),
                order_units(TF, SCROLL, 70_000, 3)),
               ((0, _WHY + f"a unit brings {pricing.profit(90_000, 70_000):,.0f} at our list price 89,999, under the "
                           f"{MIN_PROFIT:,} a unit of Scroll needs; 70,000 each, our list price 90,000"),
                (3, "the rule buys it"), (3, "the rule buys it"))))
# An NPC lot's order (purpose "npc", buyer.npc_offer's; or an item not on the buy list): the NPC rule (buyer.npc_buy),
# whatever the item, an equipment copy too
SHIELD, ORI = 1092020, 4010005   # Steel Ancient Shield (NPC 38,000), Orihalcon Ore (NPC 100; on the not-traded list)
checks.append(("order_units, an NPC order: an equipment copy at half its NPC price a buy, at 0.80 of it not; 1,000 ores at "
               "50 (NPC 100) a buy, with the purpose or without (not on the buy list), at 80 not",
               (buyer.npc_price(SHIELD), buyer.is_equip(SHIELD), buyer.npc_price(ORI),
                order_units(TF, SHIELD, 19_000, purpose="npc", fair=38_000.0),
                order_units(TF, SHIELD, 30_400, purpose="npc", fair=38_000.0),
                order_units(TF, ORI, 50, 1_000, purpose="npc"), order_units(TF, ORI, 50, 1_000),
                order_units(TF, ORI, 80, 1_000, purpose="npc")),
               (38_000, True, 100,
                (1, "a buy to sell to an NPC"), (0, "not a buy to sell to an NPC (1 x 30,400, NPC 38,000)"),
                (1_000, "a buy to sell to an NPC"), (1_000, "a buy to sell to an NPC"),
                (0, "not a buy to sell to an NPC (1000 x 80, NPC 100)"))))
# NX items: never one untradable after a transaction (owner, 2026-10-13): by its record in the shop's packet, else, as here,
# by its tooltip (buyer.nx_ready, nx_trade.py)
import nx_trade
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

# Time-limited items aren't bought at all (owner, 2026-10-17; OWNER_DECISIONS 34)
for iid, name in ((2430045, "Mystery Palette Exchange Coupon"), (5222001, "Founder's Mystery Fashion Crate")):
    TF[iid] = dict(TF[RING], item_id=iid)
    checks.append((f"buy list: {name} (time-limited) under its limit: not bought",
                   decide([offer(iid, name, 13_000)], feed=TF), []))
# ... nor a copy the shop's packet says expires, of an item we do buy
checks.append(("a time-limited copy (the packet's expires_at) of a scroll we buy, under its limit: not bought, not logged",
               decide([dict(scroll(13_000), expires_at="2026-12-20T00:00:00")], feed=TF), []))

# At least the kind's sales of the item known (pricing.KINDS's "sales"; OWNER_DECISIONS 201)
_four, _five = changed(SCROLL, n_sales=4), changed(SCROLL, n_sales=5)
checks.append(("an item with 4 sales known (minimum 5): skipped", decide([scroll(13_000)], feed=_four),
               [(0, 1, "fewer than 5 sales of the item known (4)")]))
checks.append(("...with 5 sales known: bought", decide([scroll(13_000)], feed=_five), [(0, 1, None)]))
checks.append(("order_units: an order of an item with 4 sales known here: declined for the sales; one over the bid: "
               "for its price (the price is asked first: no word of the sales); with 5 sales: taken",
               (order_units(_four, SCROLL, 13_000), order_units(_four, SCROLL, 90_000), order_units(_five, SCROLL, 13_000)),
               ((0, _WHY + "fewer than 5 sales of the item known (4); 13,000 each, our list price 100,000"),
                (0, _WHY + "a unit brings 6,999 at our list price 99,999, under the 20,000 a unit of Scroll needs; "
                           "90,000 each, our list price 100,000"),
                (1, "the rule buys it"))))

# Our other money account's store (AMWF / Thrifty) is never bought from, nor sent as an order (2026-10-12)
checks.append(("our own store (Thrifty): a scroll under its limit: not bought",
               decide([scroll(13_000)], feed=TF, seller="Thrifty"), []))
checks.append(("...the same offer from another seller: bought", decide([scroll(13_000)], feed=TF), [(0, 1, None)]))

# Mesos confirmed before a low value may start a swap (2026-10-12: one 10x misread must not)
buyer.LAST_MESOS[0], buyer._MESOS_OK[0] = None, False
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
# (owner, 2026-11-26: the server's list says the row is the offer: bought)
checks.append(("rush: the server's list has the offer there, the row read as another: clicked all the same",
               rush("rush_row_read", False, dict(AXE, price=99_999), listed=True), ("no confirmation box", 1)))
# (order 626, 2026-11-30: the server's list had the row unsold, another buyer took it as we clicked: no box, and the greyed
#  row was double-clicked twice more; the next try stops on a greyed row)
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

# Equipment in the buy triggers (owner, 2026-11-25): a copy the equipment rule buys (equip_feed.decide on its table: 3 sales
# of copies with its stats) is decided for one unit and sent as a buy order by a PC that doesn't buy, with its copy's list
# price and its bid; one over the bid isn't; and the buyer takes such an order as sent.
import equip_feed  # noqa: E402
_group = {"s": [[200_000, "a", "01"], [210_000, "b", "02"], [190_000, "c", "03"]], "a": []}
_table = {"items": {str(CUTLUS): {equip_feed.copy_key(cutlus(1, 30)["stats"]): _group}}}
_saved = buyer.equip_table, orders.send, orders.sends_orders, sr.CURRENT_SIGN, buyer._row_ref
sent = []
buyer.equip_table = lambda: _table
orders.send, orders.sends_orders, sr.CURRENT_SIGN, buyer._row_ref = sent.append, (lambda: True), (10, 20), (lambda *a: None)
try:
    # (3 sales without times: chance 3 x 200,000 / (3 x 200,000 + 250,000) = 0.706, pricing.chance; the bid ~112,900: the
    #  lower of 0.80 x 200,000 x the chance and what leaves equipment's 80,000, 113,999)
    got = decide([cutlus(30_000, 30), cutlus(190_000, 30)], feed=TF)
    # a new item (first sold 3 h ago by the feed's row): its list price cut 27% (pricing.KINDS's new_cut) to ~146,900,
    # the bid what leaves 80,000 there, ~61,600: a copy at 85,000 (a buy were the item not new) isn't one
    TFN = changed(CUTLUS, first_seen_ms=buyer.time.time() * 1000 - 3 * 3_600_000)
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

# The "no order" offers (owner, 2026-12-09): a sold slot the rule takes, and an offer skipped here, sent the order's way at
# once
sent = []
orders.sends_orders, orders.send = (lambda: True), sent.append
buyer.sync_client.load_config = lambda: {"machine": "test"}
sr.CURRENT_SIGN, sr.CHANNEL = (1, 2), 5
_logged = decide([dict(scroll(13_000), sold=1), dict(scroll(90_000), sold=1), scroll(13_000), scroll(13_000)], feed=TF)
_logged8 = decide([scroll(13_000)], feed=_four)
checks.append(("no orders: a sold slot the rule takes (slot 1) and an offer skipped here (4 sales known) go the order's "
               "way with why; a sold slot it doesn't take (slot 2) nothing; sold slots never in the would-buy log",
               ([(o["slot"], o.get("no_order"), o.get("sold")) for o in sent], [r[0] for r in _logged], _logged8),
               ([(1, "sold before we read it", True), (3, None, None), (4, None, None),
                 (1, "fewer than 5 sales of the item known (4)", False)], [2, 3], [(0, 1, "fewer than 5 sales of the item known (4)")])))
# a sold slot the rule takes by its price is a "sold before we read it" row whatever the sales known; less than one bundle
# left of a stack is nothing to buy: no log line, nothing sent
del sent[:]
_logged = decide([dict(scroll(13_000), sold=1)], feed=_four)
_logged += decide([dict(scroll(5 * 13_000, 3), bundle_size=5)], feed=TF)
checks.append(("a sold slot of an item with 4 sales known: a \"sold before we read it\" row all the same; 3 left of a "
               "5-bundle at a buy's price: nothing logged, nothing sent",
               ([(o["slot"], o.get("no_order"), o.get("sold")) for o in sent], _logged),
               ([(1, "sold before we read it", True)], [])))
# an order sent as an NPC buy of something we trade that has no NPC price here: the item's own rule decides
_untradable, nx_trade.untradable = nx_trade.untradable, (lambda iid: False)
checks.append(("order_units, purpose npc, a traded item without an NPC price here: its own rule",
               (buyer.npc_price(RING) > 1, order_units(TF, RING, 13_000, purpose="npc")), (False, (1, "the rule buys it"))))
nx_trade.untradable = _untradable
orders.sends_orders, orders.send = (lambda: False), (lambda order: None)

conclude(checks)
