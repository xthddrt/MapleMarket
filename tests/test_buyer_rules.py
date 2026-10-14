"""The buy decision (buyer.on_page) on made-up pages and a made-up pricing feed, as a dry run (nothing is clicked;
the would-buy log goes to a temporary file): stackables by the item's limit, equipment by the copy's stats
(equip_value.py). Prints each case and ends with "FAILURES: n"."""
import json
import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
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
META = {"snapshot_ms": 0, "buy_filter_net": 30_000, "buy_filter_roi": 0.25, "equip_factors": FACTORS}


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


REAL_TRADED = buyer.traded
buyer.traded = lambda item_id: True   # the pricing rules below on any item; the traded list is checked at the end
checks = []
checks.append(("stack at 600 each (limit 700): bought whole", decide([ore(600)]), [(0, 100, None)]))
checks.append(("stack at 800 (over the limit): not", decide([ore(800)]), []))
checks.append(("typical Cutlus (30 att) at 65k (limit 70k): bought", decide([cutlus(65_000, 30)]), [(0, 1, None)]))
checks.append(("Cutlus 2 att under typical at 65k: its limit is 70k x factor^-2 (~53k): not",
               decide([cutlus(65_000, 28)]), []))
checks.append(("Cutlus 2 att over typical at 85k (over the item's 70k): its limit 70k x factor^2 (~92k): bought",
               decide([cutlus(85_000, 32)]), [(0, 1, None)]))
checks.append(("Cutlus with unverified stats at 30k: not", decide([cutlus(30_000, 30, verified=False)]), []))
checks.append(("scrolled Cutlus (one enhancement used) at 30k: not", decide([cutlus(30_000, 30, left=SLOTS - 1)]), []))
checks.append(("Cutlus with more enhancements left than it has (a misread) at 30k: not",
               decide([cutlus(30_000, 30, left=SLOTS + 1)]), []))
checks.append(("Cutlus without its enhancements line at 30k: not", decide([cutlus(30_000, 30, left=None)]), []))
chair = {"item_name": "Sky-blue Wooden Chair", "item_id": CHAIR, "price": 60_000, "bundle_size": 1, "quantity": 1, "sold": 0,
         "name_checked": True, "price_checked": True, "item_id_checked": True}
checks.append(("a chair (a piece, not equipment) at 60k (limit 70k): bought by the item's price", decide([chair]), [(0, 1, None)]))
checks.append(("an item whose slots aren't known isn't taken as unscrolled", ev.scrolled({"Type": "Hat"}, None), None))
old = {k: {c: v for c, v in r.items() if c != "stat_typical"} for k, r in FEED.items()}
checks.append(("a feed without stat pricing: equipment not bought, stacks still are",
               decide([cutlus(30_000, 30), ore(600)], feed=old), [(1, 100, None)]))
checks.append((f"copy factor: {ev.ATTACK_FACTOR} per attack point",
               round(ev.copy_factor({"Type": "Bow", "Weapon Attack": {"value": 31}}, 30 * math.log10(ev.ATTACK_FACTOR), 0), 4),
               round(ev.ATTACK_FACTOR, 4)))
checks.append((f"copy factor: armor {ev.MAIN_FACTOR} per main stat point x {ev.WDEF_FACTOR} per W.Def point",
               round(ev.copy_factor({"Type": "Hat", "DEX": {"value": 1}, "Weapon Def.": {"value": 11}},
                                    10 * math.log10(ev.WDEF_FACTOR), 0), 4), round(ev.MAIN_FACTOR * ev.WDEF_FACTOR, 4)))
thin = {k: dict(r, n_sales=9 if k == ORE else 50) for k, r in FEED.items()}
checks.append(("a stack at 600 of an item with 9 sales known (minimum 10): skipped",
               decide([ore(600)], feed=thin, meta=dict(META, min_sales=10)),
               [(0, 100, "fewer than 10 sales of the item known (9)")]))
checks.append(("the same with 10 sales known: bought",
               decide([ore(600)], feed={k: dict(r, n_sales=10) for k, r in FEED.items()}, meta=dict(META, min_sales=10)),
               [(0, 100, None)]))
checks.append(("a weapon without its attack line can't be priced",
               ev.copy_factor({"Type": "Bow", "Accuracy": {"value": 3}}, 0.0, 0), None))

# The feed's factors decide, not this PC's (2026-10-11: a scraper on x1.17 against a feed on x1.148 priced a typical
# 62-attack Wizard Wand at x3.24). A feed on x1.10 per attack point, its Cutlus typical (30 att) scored with it:
other = {"attack": 1.10, "main": 1.30, "wdef": 1.03}
feed_other = {**FEED, CUTLUS: dict(FEED[CUTLUS], stat_typical=30 * math.log10(1.10))}
META["equip_factors"] = other
checks.append(("a typical Cutlus scored with the feed's factors (not this PC's): bought at 65k (limit 70k)",
               decide([cutlus(65_000, 30)], feed=feed_other), [(0, 1, None)]))
checks.append(("...and 2 att over typical at 80k: its limit 70k x 1.10^2 = 84.7k (the feed's factor): bought",
               decide([cutlus(80_000, 32)], feed=feed_other), [(0, 1, None)]))
del META["equip_factors"]
checks.append(("a feed without equip_factors: no equipment bought", decide([cutlus(30_000, 30)]), []))
META["equip_factors"] = FACTORS

# The filter, second version (owner, 2026-10-11; before the 3% fee): item NET 24 h >= 10k; (fair - price) x one full
# slot's units >= 5k; fair / price - 1 >= 25% (equipment 50%)
F2 = dict(META, buy_filter_net=10_000, buy_filter_slot_gain=5_000, buy_filter_roi=0.25,
          buy_filter_roi_kind={"equip piece": 0.50})
slotted = {k: dict(r, slot_units=100 if k == ORE else 1) for k, r in FEED.items()}
checks.append(("filter v2: ore at 600 (a full 100-slot at this edge makes 40k, ROI 67%): bought",
               decide([ore(600)], feed=slotted, meta=F2), [(0, 100, None)]))
checks.append(("filter v2: the same ore stacking to 10 (a full slot makes 4k < 5k): skipped",
               decide([ore(600)], feed={**slotted, ORE: dict(slotted[ORE], slot_units=10)}, meta=F2),
               [(0, 100, "filter: a full slot (10) at this edge makes 4,000 < 5,000")]))
checks.append(("filter v2: an item whose 24 h NET is 9k (< 10k): skipped",
               decide([ore(600)], feed={**slotted, ORE: dict(slotted[ORE], net_24h=9_000)}, meta=F2),
               [(0, 100, "filter: item NET 24 h 9,000 < 10,000")]))
checks.append(("filter v2: typical Cutlus at 65k (ROI 54% >= equipment's 50%): bought",
               decide([cutlus(65_000, 30)], feed=slotted, meta=F2), [(0, 1, None)]))
checks.append(("filter v2: typical Cutlus at 69k (ROI 45% < equipment's 50%): skipped",
               decide([cutlus(69_000, 30)], feed=slotted, meta=F2), [(0, 1, "filter: this trade's ROI 45% < 50%")]))

# An "equip piece" whose game category this PC doesn't know: not bought (never priced as a non-equipment piece)
saved = sr.ITEM_CATEGORIES.pop(CUTLUS)
checks.append(("an equip piece with its game category unknown: not bought", decide([cutlus(30_000, 30)]), []))
sr.ITEM_CATEGORIES[CUTLUS] = saved

# Only stat scrolls and NX items are traded (trade_items.py, owner 2026-10-11)
buyer.traded = REAL_TRADED
SCROLL, RING = 2040001, 1112215   # Hat Accuracy Scroll: Intermediate, Kitty Chat Ring (NX)
def offer(item_id, name, price):
    return {"item_name": name, "item_id": item_id, "price": price, "bundle_size": 1, "quantity": 1, "sold": 0,
            "name_checked": True, "price_checked": True, "item_id_checked": True}
TF = dict(FEED)
for iid, kind in ((SCROLL, "stackable"), (RING, "NX piece")):
    TF[iid] = {"item_id": iid, "kind": kind, "fair": 20_000.0, "buy_limit": 14_000.0, "sell_at": 20_000.0,
               "sigma_log10": 0.15, "stock_cap": None, "net_24h": 50_000, "roi_24h": 0.3, "slot_units": 1, "n_sales": 50}
checks.append(("traded list: ore (Etc) under its limit: not bought", decide([ore(600)], feed=TF), []))
checks.append(("traded list: a typical Cutlus (regular equipment) under its limit: not bought",
               decide([cutlus(65_000, 30)], feed=TF), []))
checks.append(("traded list: a stat scroll under its limit: bought",
               decide([offer(SCROLL, "Hat Accuracy Scroll: Intermediate", 13_000)], feed=TF), [(0, 1, None)]))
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
nx_trade._load()[str(RING)] = {"name": "Kitty Chat Ring", "untradable": False, "tag": None}
checks.append(("traded list: an NX item under its limit, read as tradable: bought",
               decide([offer(RING, "Kitty Chat Ring", 13_000)], feed=TF), [(0, 1, None)]))
nx_trade._load()[str(RING)] = {"name": "Kitty Chat Ring", "untradable": True, "tag": "Untradable after transaction"}
checks.append(("traded list: an NX item under its limit, untradable after a transaction: skipped, logged why",
               decide([offer(RING, "Kitty Chat Ring", 13_000)], feed=TF), [(0, 1, 'an NX item untradable after a transaction (its tooltip): never bought')]))
# Every stat scroll is bought again (trade_items.buy_ids, owner 2026-10-14): DEF and the accuracy the 10-12 list left out
for iid, name in ((2040401, "Topwear DEF Scroll: Intermediate"), (2040809, "Gloves Accuracy Scroll: Intermediate")):
    TF[iid] = dict(TF[SCROLL], item_id=iid)
    checks.append((f"buy list: {name} under its limit: bought (all stat scrolls again)",
                   decide([offer(iid, name, 13_000)], feed=TF), [(0, 1, None)]))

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


def rush(fixture, checked, expect=AXE):
    frame = cv2.imread(os.path.join(_shop, fixture + ".png"))
    sr.grab = lambda hwnd: frame
    clicks.clear()
    out = buyer._buy_row_rush(None, sr.find_anchor(frame), 5, expect=expect, checked=checked)
    return out.split(":")[0], len(clicks)


checks.append(("rush: the row read as the offer: clicked", rush("rush_row_read", False), ("no confirmation box", 1)))
checks.append(("rush: the row selected, not read before: not clicked", rush("rush_row_selected", False),
               ("row isn't the offer read (changed, or not readable now)", 0)))
checks.append(("rush: the row selected, read by the try before: clicked", rush("rush_row_selected", True),
               ("no confirmation box", 1)))
checks.append(("rush: the row read as another offer, even after a try: not clicked",
               rush("rush_row_read", True, dict(AXE, price=99_999)),
               ("row isn't the offer read (changed, or not readable now)", 0)))
sr.grab, sr.click, rc.popup_ok_button, buyer.POPUP_WAIT_S = real

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
