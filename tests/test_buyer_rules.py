"""The buy decision (buyer.on_page) on made-up pages and a made-up pricing feed, as a dry run (nothing is clicked;
the would-buy log goes to a temporary file), around the saved buy rule (buy_rule.SAVED, owner 2026-10-17: no other
rule): only the traded items (stat scrolls, NX), never an NX item untradable after a transaction, never from our own
store, at least buy_rule.MIN_SALES sales known; the mesos confirmation and the rush click.
(Retired 2026-10-17, owner: "retire any that isn't relevant": equipment pricing by stats, the feed's buy_limit and the
item filters v2: production no longer buys by them.) Prints each case and ends with "FAILURES: n"."""
import json
import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buy_rule  # noqa: E402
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
    ORE: {"item_id": ORE, "kind": "stackable", "fair": 1000.0, "buy_limit": 700.0, "sell_at": 1000.0, "sigma_log10": 0.15,
        "stock_cap": None, "net_24h": 50_000, "roi_24h": 0.3},
    CUTLUS: {"item_id": CUTLUS, "kind": "equip piece", "fair": 100_000.0, "buy_limit": 70_000.0, "sell_at": 100_000.0,
        "sigma_log10": 0.15, "stock_cap": None, "net_24h": 50_000, "roi_24h": 0.3, "stat_typical": CUTLUS_TYPICAL},
    CHAIR: {"item_id": CHAIR, "kind": "equip piece", "fair": 100_000.0, "buy_limit": 70_000.0, "sell_at": 100_000.0,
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
    buyer.DRY_LOG, buyer._held = log, {}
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
for iid, kind in ((SCROLL, "stackable"), (RING, "NX piece")):
    TF[iid] = {"item_id": iid, "kind": kind, "fair": 100_000.0, "buy_limit": 14_000.0, "sell_at": 100_000.0,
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
checks.append(("a piece (Subi stars) with fair 39,999, at a quarter of it: not a buy; a stackable scroll at that fair passes "
               "the piece floor but one unit at 15,000 brings ~23.8k, under MIN_PROFIT (per unit since 2026-12-10): counted "
               "toward the shop (half of it, 15,000+) but 2 bring ~47.6k, under its 100,000: no order either",
               (decide([offer(STARS, "Subi Throwing Stars", 100)], feed=_lowF),
                decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", _p15, 2)], feed=_lowF),
                buy_rule.min_fair_ok(True, 39_999.0, SCROLL)),
               ([], [(0, 2, f"the shop's offers bring {buy_rule.list_profit(39_999, _p15, 2):,.0f} together, under 100,000 "
                            "(buy_rule.SHOP_MIN)")], True)))
_saved_feed, _saved_rp = buyer.feed, buyer.rule_params
buyer.feed = lambda: _lowF
try:
    checks.append(("... and the buyer declines such an order sent by a PC on older code",
                   buyer.order_units({"item_id": STARS, "item_name": "Subi Throwing Stars", "price": 100,
                                      "bundle_size": 1, "units": 1}),
                   (0, "a piece with fair 39,999, under 40,000: not worth a trip")))
finally:
    buyer.feed = _saved_feed
# A stackable is a buy only at a fair of 10,000 or more (owner, 2026-11-26: "for stackables the minimum is 10k";
# buy_rule.STACK_MIN_FAIR)
_cheap, _ten = dict(TF), dict(TF)
_cheap[SCROLL] = dict(TF[SCROLL], fair=9_999.0, sell_at=9_999.0)
_ten[SCROLL] = dict(TF[SCROLL], fair=10_000.0, sell_at=10_000.0)
# An offer is a buy only when ONE UNIT brings its kind's buy_rule.min_profit or more at our list (owner, 2026-12-10 ~17:00,
# OWNER_DECISIONS 163: "minimum profit needed per trip (by trip i mean per unit ...) 25k for NX, 50k for Scrolls and ETC
# and all others, 100k+ for Equipments and Stars"; a whole lot's from 2026-12-03 to that day): a scroll at fair 10,000
# never (one unit brings 9,599 at 100), however many units; one at fair 100,000 at _pm or under
_one = buy_rule.list_profit(10_000, 100)
checks.append(("a stackable scroll with fair 9,999, 1,000 at 100: not a buy; at fair 10,000 not either (one unit brings 9,599, "
               "under MIN_PROFIT a unit, however many units)",
               (decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 100, 1_000)], feed=_cheap),
                decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 100, 1_000)], feed=_ten)), ([], [])))
_pm = int(buy_rule.list_profit(100_000, 0) - buy_rule.MIN_PROFIT)   # (one unit at it brings MIN_PROFIT or a little more)
_short = f"the shop's offers bring {buy_rule.list_profit(100_000, _pm + 1):,.0f} together, under 100,000 (buy_rule.SHOP_MIN)"
checks.append((f"... at fair 100,000: 3 at {_pm:,} a buy, all 3 (one unit brings MIN_PROFIT); 1 at {_pm + 1:,}: a mesos "
               f"under it, alone in its shop (under 100,000): no order; 4 at {_pm + 1:,} (~120k): bought for the shop's total",
               (decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", _pm, 3)], feed=TF),
                decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", _pm + 1, 1)], feed=TF),
                decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", _pm + 1, 4)], feed=TF)),
               ([(0, 3, None)], [(0, 1, _short)], [(0, 4, None)])))
buyer.feed = lambda: _ten
try:
    checks.append(("... and the buyer declines such an order sent by a PC on older code, before any trip, whatever its units",
                   (buyer.order_units({"item_id": SCROLL, "item_name": "Hat Accuracy Scroll: Intermediate", "price": 100,
                                       "bundle_size": 1, "units": 1_000})),
                   (0, f"a unit bringing {_one:,.0f} at our list (at 100, fair 10,000), under {buy_rule.MIN_PROFIT:,} a unit: "
                       "not worth a trip")))
finally:
    buyer.feed = _saved_feed
buyer.feed = lambda: TF
try:
    checks.append((f"... at fair 100,000 and {_pm:,} it takes the 3",
                   buyer.order_units({"item_id": SCROLL, "item_name": "Hat Accuracy Scroll: Intermediate", "price": _pm,
                                      "bundle_size": 1, "units": 3}), (3, "the rule buys it")))
finally:
    buyer.feed = _saved_feed
# ... every kind, each its own: an NX piece at fair 40,000 under its bid but bringing under MIN_PROFIT_NX (25,000) at our
# list, and an equipment copy under MIN_PROFIT_TOP (100,000)
_nx50 = dict(TF)
_nx50[RING] = dict(TF[RING], fair=40_000.0, sell_at=40_000.0)
_nx_one = buy_rule.list_profit(40_000, 29_000)
buyer.feed = lambda: _nx50
try:
    checks.append(("... and the buyer declines such an NX order before any trip",
                   buyer.order_units({"item_id": RING, "item_name": "Kitty Chat Ring", "price": 29_000, "bundle_size": 1,
                                      "units": 1}),
                   (0, f"a unit bringing {_nx_one:,.0f} at our list (at 29,000, fair 40,000), under {buy_rule.MIN_PROFIT_NX:,} "
                       "a unit: not worth a trip")))
    checks.append(("... at 13,000 it brings MIN_PROFIT_NX (25,000) and more: taken, though under MIN_PROFIT (an NX piece's own)",
                   buyer.order_units({"item_id": RING, "item_name": "Kitty Chat Ring", "price": 13_000, "bundle_size": 1,
                                      "units": 1}), (1, "the rule buys it")))
finally:
    buyer.feed = _saved_feed
_is_equip, _live = buyer.is_equip, buyer.EQUIP_LIVE
buyer.is_equip, buyer.EQUIP_LIVE = (lambda i: i == 1302000), True
try:
    _eq = buy_rule.list_profit(200_000, 150_000)
    _eq_ok = int(buy_rule.list_profit(200_000, 0) - buy_rule.MIN_PROFIT_TOP) - 1_000   # (brings a little over MIN_PROFIT_TOP)
    checks.append((f"... an equipment order bringing under MIN_PROFIT_TOP at our list (150,000 on a 200,000 sell): declined "
                   f"before the trip; at {_eq_ok:,}: the sending PC's table decided it",
                   (buyer.order_units({"item_id": 1302000, "item_name": "Sword", "price": 150_000, "bundle_size": 1,
                                       "units": 1, "fair": 200_000.0}),
                    buyer.order_units({"item_id": 1302000, "item_name": "Sword", "price": _eq_ok, "bundle_size": 1,
                                       "units": 1, "fair": 200_000.0})),
                   ((0, f"an equipment copy bringing {_eq:,.0f} at our list (at 150,000, fair 200,000), under "
                        f"{buy_rule.MIN_PROFIT_TOP:,}: not worth a trip"),
                    (None, "equipment: the Equipment tab's rule decided it on the sending PC"))))
finally:
    buyer.is_equip, buyer.EQUIP_LIVE = _is_equip, _live
buyer.feed = lambda: _cheap
try:
    checks.append(("... and the buyer declines such an order sent by a PC on older code, before any trip",
                   buyer.order_units({"item_id": SCROLL, "item_name": "Hat Accuracy Scroll: Intermediate", "price": 100,
                                      "bundle_size": 1, "units": 1}),
                   (0, "a stackable with fair 9,999, under 10,000: not worth a trip")))
finally:
    buyer.feed = _saved_feed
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

# At least buy_rule.MIN_SALES sales of the item known (the saved parameter, owner 2026-10-17: kept)
TF9 = dict(TF)
TF9[SCROLL] = dict(TF[SCROLL], n_sales=9)
checks.append(("an item with 9 sales known (minimum 10): skipped",
               decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 13_000)], feed=TF9),
               [(0, 1, "fewer than 10 sales of the item known (9)")]))
TF9[SCROLL] = dict(TF[SCROLL], n_sales=10)
checks.append(("...with 10 sales known: bought", decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 13_000)], feed=TF9),
               [(0, 1, None)]))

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
# sure equipments are now in the buy triggers when a good deal comes"): a copy the Equipment tab's rule buys (its table:
# 3 sales of copies with its stats) is decided for one unit and sent as a buy order by a PC that doesn't buy, with its
# copy's fair; one over the bid isn't; and the buyer takes such an order as sent.
import equip_feed  # noqa: E402
_group = {"s": [[200_000, "a", "01"], [210_000, "b", "02"], [190_000, "c", "03"]], "a": []}
_table = {"items": {str(CUTLUS): {equip_feed.copy_key(cutlus(1, 30)["stats"]): _group}}}
_saved = buyer.equip_table, orders.send, orders.sends_orders, sr.CURRENT_SIGN, buyer._row_ref
sent = []
buyer.equip_table = lambda: _table
orders.send, orders.sends_orders, sr.CURRENT_SIGN, buyer._row_ref = sent.append, (lambda: True), (10, 20), (lambda *a: None)
_traded_min, buy_rule.TRADED_MIN = buy_rule.TRADED_MIN, 0   # (these cases are the bid's: the 1M filter's own below)
try:
    got = decide([cutlus(30_000, 30), cutlus(190_000, 30)], feed=TF)   # (3 sales without times: chance 3 / 5, bid ~51,700)
    # a new item (first sold 3 h ago by the feed's row): the bid (51,673) cut 27% (buy_rule.NEW_CUTS) to ~38,000
    TFN = {**TF, CUTLUS: dict(TF[CUTLUS], first_seen_ms=buyer.time.time() * 1000 - 3 * 3_600_000)}
    _sent = len(sent)
    got_new = (decide([cutlus(40_000, 30)], feed=TFN), decide([cutlus(25_000, 30)], feed=TFN))
    sent_new = [o["price"] for o in sent[_sent:]]
    del sent[_sent:]
    # the 1M filter (owner, 2026-12-10: sales N x fair at most 1M, not traded; NX exempt; off since that day, the
    # filter itself kept): when on, this copy, N 3 x ~200k
    buy_rule.TRADED_MIN = 1_000_000
    _sent = len(sent)
    got_thin = decide([cutlus(30_000, 30)], feed=TF)
    sent_thin = sent[_sent:]
    del sent[_sent:]
finally:
    buy_rule.TRADED_MIN = _traded_min
    buyer.equip_table, orders.send, orders.sends_orders, sr.CURRENT_SIGN, buyer._row_ref = _saved
_fair = round(equip_feed.price(_group, "Tester", None)["fair"])
checks.append(("equipment: a copy at 30,000 under the Equipment tab's bid: one unit, sent as a buy order with its copy's "
               "fair; the same copy at 190,000: nothing",
               (buyer.EQUIP_LIVE, got, [(o["item_id"], o["price"], o["units"], round(o["fair"])) for o in sent]),
               (True, [(0, 1, None)], [(CUTLUS, 30_000, 1, _fair)])))
checks.append(("... a new item's copy (first sold 3 h ago): at 40,000 over its cut bid, nothing; at 25,000 under it, sent",
               (got_new, sent_new), (([], [(0, 1, None)]), [25_000])))
checks.append(("... the same 30,000 copy with its sales N (3) x fair (~200k) under 1M: nothing, no order",
               (got_thin, sent_thin), ([], [])))
# the 1M filter on a feed row: an Etc item with sales N 5 x fair 150,000 (750k): no fair to buy by; N 10: as before;
# an NX piece (group NX) at N 1 x 150,000: as before (no filter for NX)
_etc = {"kind": "stackable", "group": "Etc", "fair": 150_000, "s_n": 5.0}
buy_rule.TRADED_MIN = 1_000_000   # (the filter when on)
checks.append(("1M filter: trigger_fair 0 for a non-NX item at N x fair <= 1M; the fair for N 10 and for an NX piece",
               (buy_rule.trigger_fair(_etc), buy_rule.trigger_fair(dict(_etc, s_n=10.0)),
                buy_rule.trigger_fair({"kind": "NX piece", "group": "NX", "fair": 150_000, "s_n": 1.0}),
                buy_rule.trigger_fair({"kind": "NX piece", "group": "Throwing Stars", "fair": 150_000, "s_n": 1.0}),
                buy_rule.trigger_fair(dict(_etc, s_n=None))),
               (0.0, 150_000, 150_000, 0.0, 150_000)))
buy_rule.TRADED_MIN = _traded_min
checks.append(("1M filter off (owner, 2026-12-10: \"lets remove the 1 mil N * Fair filter. for all items\"): the thin Etc row keeps its fair",
               (buy_rule.TRADED_MIN, buy_rule.trigger_fair(_etc)), (0, 150_000)))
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
TF8[SCROLL] = dict(TF[SCROLL], n_sales=8)
_sold, _dear = (dict(offer(SCROLL, "Hat Accuracy Scroll: Intermediate", p), sold=1) for p in (13_000, 90_000))
_logged = decide([_sold, _dear, offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 13_000), offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 13_000)], feed=TF)
_logged8 = decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 13_000)], feed=TF8)
checks.append(("no orders: a sold slot the rule takes (slot 1) and an offer skipped here (8 sales known) go the order's "
               "way with why; a sold slot it doesn't take (slot 2) nothing; sold slots never in the would-buy log",
               ([(o["slot"], o.get("no_order"), o.get("sold")) for o in sent], [r[0] for r in _logged], _logged8),
               ([(1, "sold before we read it", True), (3, None, None), (4, None, None),
                 (1, "fewer than 10 sales of the item known (8)", False)], [2, 3], [(0, 1, "fewer than 10 sales of the item known (8)")])))
orders.sends_orders, orders.send = (lambda: False), (lambda order: None)

for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
