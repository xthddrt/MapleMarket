"""The bid on the price our store would really list at (owner, 2026-12-14: "whatever the store lists thats the list price
and we should accurately use that for our buy trigger. so all logic flow that way"; OWNER_DECISIONS 213, 219): the server
asks the buy rule for every order at the price our store would list it at now, our list fair cut by the stores' rule
(pricing.cut) when another seller's offer under it was read in the last 60 minutes (central_server._rule, from
_judge_order and _judge_no_order): an item by pricing.units on its feed row, an equipment copy by equip_feed.decide_key
on the buyers' table.
Offline: a temp server database, the feed and the equipment table stood in. Prints each check and ends with "FAILURES: n"."""
import json
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_listcut_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import buyers  # noqa: E402
import central_server as cs  # noqa: E402
import equip_feed as EF  # noqa: E402
import low_offers  # noqa: E402
import pricing as P  # noqa: E402

checks = []
NOW = int(time.time() * 1000)
SCROLL, NXI, EQ, FEW, NEW, NOROW = 2040804, 5000000, 1302000, 2040805, 2040806, 2040807
rows = {SCROLL: {"item_id": SCROLL, "kind": "stackable", "group": "Scroll", "fair": 100_000.0, "n_sales": 50},
        NXI: {"item_id": NXI, "kind": "NX piece", "group": "NX", "fair": 3_000_000.0, "n_sales": 50},
        FEW: {"item_id": FEW, "kind": "stackable", "group": "Scroll", "fair": 100_000.0, "n_sales": 4},
        NEW: {"item_id": NEW, "kind": "stackable", "group": "Scroll", "fair": 100_000.0, "n_sales": 50, "first_seen_ms": NOW},
        EQ: {"item_id": EQ, "kind": "equip piece", "group": "Equipment", "fair": 5_000_000.0, "n_sales": 50}}
cs._feed_load = lambda: {"rows": rows, "fair": {}, "snapshot_ms": None}
group = {"s": [[5_000_000, k, f"{i:02d}", NOW - 3_600_000] for i, k in enumerate("abcde")], "a": [], "w": [], "ns": 5.0,
         "nt": NOW}
STATS = {"Type": "Sword", "Weapon Attack": {"value": 20}, "Remaining Enhancements": {"value": 7}}
KEQ = low_offers.key_of(EQ, STATS, True)
KOTHER = low_offers.key_of(EQ, dict(STATS, **{"Weapon Attack": {"value": 21}}), True)
TABLE = {"items": {str(EQ): {KEQ.split("|", 1)[1]: group}}}
cs._equip_table = lambda: TABLE
excluded = {}
EF.excluded = lambda: excluded   # (the real equip_excluded.json has this sword: decide_key never prices one on it)


def rule(item, each, low, key=None, units=1, low30=None):
    """central_server._rule on an order at `each`, the lowest other offer of the 60 minutes `low`: (why it is refused,
    the list price it was judged on, the lows' "list", the lows' "cut")."""
    lows = {"30": [low30, 1] if low30 else None, "60": [low, 1] if low else None}
    why, lp = cs._rule({"item_id": item, "units": units, "bundle_size": 1, "purpose": None, "seller": "Dave",
                        "serial": None}, key or str(item), each, lows, NOW)
    return why, lp, lows.get("list"), lows.get("cut")


REFUSED = "skipped: not a buy at our list price"
# a scroll listed at 100,000: another offer at 96,000 in the 60 minutes, the store lists at 96,000 (at the offer)
b100, b96 = P.bid("Scroll", 100_000.0), P.bid("Scroll", 96_000.0)
mid = round((b96 + b100) / 2)
w = rule(SCROLL, mid, 96_000)
checks.append(("an item: a buy at the list fair 100,000 but not at the cut list price 96,000 refused; the list 96,000",
               (rule(SCROLL, mid, None)[0], w[0] is not None and w[0].startswith(REFUSED), w[1], w[2], w[3]),
               (None, True, 96_000.0, 96_000.0, True)))
checks.append(("... with why (it brings under 20,000 at the cut list), the price, the list price and the cut", w[0],
               f"{REFUSED}: {P.why_not('Scroll', 96_000.0, mid)}; {mid:,} each, our list price 96,000 (100,000 before the "
               "cut: another seller's offer of 96,000 in the last 60 min)"))
w = rule(SCROLL, 60_000, 96_000)
checks.append(("... under the bid at 96,000 and bringing its 20,000 at the 96,000 list: still a buy, the list kept", w,
               (None, 96_000.0, 96_000.0, False)))
over = round(P.KINDS["Scroll"]["cap"] * 96_000) + 100
w = rule(SCROLL, over, 96_000)
checks.append(("... a buy at the list fair but over 0.80 x the cut list price: refused, by the line that decides at "
               "96,000 (the profit's 73,119, under the cap's 76,800)",
               (rule(SCROLL, over, None)[0], w[0] is not None and w[0].startswith(
                   REFUSED + ": a unit brings 16,219 at our list price 95,999, under the 20,000 a unit of Scroll needs"), w[3]),
               (None, True, True)))
checks.append(("an offer 10% under fair: the store lists 5% under, never lower", rule(SCROLL, 1, 90_000)[1:3],
               (95_000.0, 95_000.0)))
checks.append(("no cut (no offer read, or none under our list fair): asked all the same, on the list fair",
               (rule(SCROLL, mid, None), rule(SCROLL, mid, 120_000)),
               ((None, 100_000.0, None, False), (None, 100_000.0, None, False))))
w = rule(SCROLL, 80_000, None)
checks.append(("... and an order that is no buy on it is refused, no cut named (a PC on an older feed or code)",
               (w[0], w[1:]), (f"{REFUSED}: {P.why_not('Scroll', 100_000.0, 80_000)}; 80,000 each, our list price 100,000",
                               (100_000.0, None, True))))
checks.append(("the cut reads the lowest other offer of the 60 minutes, not the 30's (pricing.OFFERS_MIN)",
               (rule(SCROLL, 1, 96_000, low30=98_000)[2], rule(SCROLL, 1, None, low30=96_000)[2]), (96_000.0, None)))
nx_bid = P.bid("NX", 3_000_000.0)
checks.append(("NX lists at fair whatever another seller offers: no cut, its bid on fair still a buy",
               (rule(NXI, nx_bid, 2_000_000), nx_bid > P.bid("NX", 0.95 * 3_000_000.0)), ((None, 3_000_000.0, None, False), True)))
w = rule(FEW, 60_000, None)
checks.append(("an item with fewer than 5 sales known: refused by the server too; not a buy by its price, the price said first",
               (w[0] is not None and "fewer than 5 sales of the item known (4)" in w[0], w[3],
                "a unit brings 6,999 at our list price 99,999" in rule(FEW, 90_000, None)[0]), (True, True, True)))
checks.append(("a new item: the bid on its list price cut by its kind's curve (a scroll's first hour: 69%)",
               ("cut 69%" in (rule(NEW, 60_000, None)[0] or ""), rule(NEW, round(P.bid("Scroll", 100_000.0, new=0.31)), None)),
               (True, (None, 100_000.0, None, False))))
checks.append(("not judged, the sending PC's decision stands: no feed row for it; an equipment item under its bare id",
               (rule(NOROW, 10 ** 9, 96_000), rule(EQ, 10 ** 9, 96_000)), ((None, None, None, None), (None, None, None, None))))

# an equipment copy: 5 sales at 5.0M, its list price and chance from the table; an offer 10% under it: listed 5% under
p = EF.price(group, "Dave", None, now_ms=NOW)
c = 0.95 * p["sell"]
bid_c = P.bid("Equipment", c, p["chance"])
mid_e = round((bid_c + p["bid"]) / 2)
w = rule(EQ, mid_e, 0.9 * p["sell"], KEQ)
checks.append(("equipment: a buy on its list price, over the bid on the cut list x chance: refused",
               (rule(EQ, mid_e, None, KEQ), w[0] is not None and w[0].startswith(REFUSED), w[1], w[2], w[3], bid_c < p["bid"]),
               ((None, p["sell"], None, False), True, c, round(c, 1), True, True)))
ok, why, pd = EF.decide_key(TABLE, EQ, KEQ.split("|", 1)[1], mid_e, "Dave", None, now_ms=NOW, low=0.9 * p["sell"])
checks.append(("... as equip_feed.decide_key decides it on the buyers' table: its why, its list price and its bid",
               (ok, w[0], w[1], pd["bid_now"]),
               (False, f"{REFUSED}: {why}; {mid_e:,} each, our list price {c:,.0f} ({p['sell']:,.0f} before the cut: another "
                       f"seller's offer of {0.9 * p['sell']:,.0f} in the last 60 min)", pd["list"], bid_c)))
checks.append(("... under the bid on the cut list: a buy", rule(EQ, round(bid_c) - 1000, 0.9 * p["sell"], KEQ)[0], None))
checks.append(("... a copy the table has no group for: not judged", rule(EQ, 10 ** 9, 0.9 * p["sell"], KOTHER),
               (None, None, None, None)))
excluded[EQ] = ["Sword", 0, 0]
checks.append(("... an item on equip_excluded.json: not judged (decide_key prices none)",
               rule(EQ, 10 ** 9, 0.9 * p["sell"], KEQ), (None, None, None, None)))
excluded.clear()

# _judge_order: an order still a buy carries the list price as its fair and its profit at it; one over is closed
cs.LOW_EQUIP.add(EQ)
cs.LOWS.add_scan(NOW - 60_000, 77, "Zed", [{"item_id": SCROLL, "price": 96_000, "bundle_size": 1, "sold": 0}])
order = {"item_id": SCROLL, "price": 60_000, "bundle_size": 1, "units": 1, "low_key": None, "seller_id": 12,
         "seller": "Dave", "purpose": None, "serial": None, "fair": 100_000.0, "expected_profit": 0}
lows, refused = cs._judge_order(order)
checks.append(("_judge_order: a buy at the cut list; the order's fair and profit at it",
               (refused, order["fair"], order["expected_profit"] == round(P.profit(96_000.0, 60_000)), lows["list"], lows["cut"]),
               (None, 96_000.0, True, 96_000.0, False)))
cs.LOWS.add_scan(NOW - 30_000, 78, "Yan", [{"item_id": SCROLL, "price": 96_000, "bundle_size": 1, "sold": 0}])
order2 = dict(order, price=mid, seller="Eve", seller_id=13, fair=100_000.0)
lows, refused = cs._judge_order(order2)
checks.append(("... not a buy at the cut list: refused, the Buyers tab's verdict list_cut; the order's fair the cut list "
               "it was judged on, not the sending PC's",
               (refused.startswith(REFUSED), buyers.no_trip(refused), lows["cut"], order2["fair"]),
               (True, "list_cut", True, 96_000.0)))
checks.append(("... the same verdict for a refusal in the words before 2026-12-14",
               buyers.no_trip("skipped: over the bid at our cut list price: 78,400 each, bid 76,800 on our list price 96,000 "
                              "(100,000 before the cut: another seller's offer of 96,000 in the last 30 min)"), "list_cut"))
order3 = dict(order, item_id=NXI, price=2_000_000, units=3, seller="Fay", seller_id=14, fair=2_900_000.0)
lows, refused = cs._judge_order(order3)
checks.append(("... no cut: the order's fair and profit are our list price's all the same (3 units of an NX item)",
               (refused, order3["fair"], order3["expected_profit"], lows.get("list"), lows["cut"]),
               (None, 3_000_000.0, round(3 * (0.97 * 2_999_999 - 2_000_000)), None, False)))
order4 = dict(order, item_id=NOROW, price=5, seller="Gus", seller_id=15, fair=123.0, expected_profit=7)
lows4, refused4 = cs._judge_order(order4)
order5 = dict(order, price=mid, seller="Hal", seller_id=16, purpose="npc", fair=100_000.0, expected_profit=7)
lows5, refused5 = cs._judge_order(order5)
checks.append(("... no feed row for it, or bought for an NPC: the rule not asked, the order as it was sent",
               ((refused4, "cut" in lows4, order4["fair"], order4["expected_profit"]),
                (refused5, "cut" in lows5, order5["fair"], order5["expected_profit"])),
               ((None, False, 123.0, 7), (None, False, 100_000.0, 7))))
# ... an equipment order by its copy's key: the lowest identical copy of the 60 minutes cuts its list price
eq = dict(order, item_id=EQ, price=mid_e, low_key=KEQ, seller="Ivy", seller_id=17, fair=1.0)
lows, refused = cs._judge_order(eq)
checks.append(("... an equipment copy nobody else offers: a buy on its list price, the order's fair and profit at it",
               (refused, eq["fair"], eq["expected_profit"], lows["cut"]),
               (None, round(p["sell"], 1), round(P.profit(p["sell"], mid_e)), False)))
cs.LOWS.add_scan(NOW - 60_000, 79, "Xia", [{"item_id": EQ, "price": round(0.9 * p["sell"]), "bundle_size": 1, "sold": 0,
                                            "stats": json.dumps(STATS)}], cs.LOW_EQUIP)
eq2 = dict(eq, seller="Jo", seller_id=18)
lows, refused = cs._judge_order(eq2)
checks.append(("... an identical copy offered 10% under it: the list 5% under, the same price refused",
               (buyers.no_trip(refused), lows["list"], lows["cut"]), ("list_cut", round(c, 1), True)))
# a no-order is judged the same way, for the Buyers tab (never taking the offer)
nl = cs._judge_no_order({"item_id": SCROLL, "price": mid, "bundle_size": 1, "low_key": None, "seller_id": 19, "seller": "Kit",
                         "units": 1})
checks.append(("_judge_no_order: the same list price and verdict kept on a no-order", (nl["list"], nl["cut"]), (96_000.0, True)))
few = dict(cs._feed_load()["rows"][SCROLL], n_sales=4)
real, cs._feed_load = cs._feed_load, lambda: {"rows": {SCROLL: few}, "fair": {}, "snapshot_ms": None}
nl = cs._judge_no_order({"item_id": SCROLL, "price": 1_000, "bundle_size": 1, "low_key": None, "seller_id": 19, "seller": "Kit",
                         "units": 1})
cs._feed_load = real
checks.append(("... with which rule said no, for the tab's Refused table; none on one let through",
               ("fewer than 5 sales of the item known (4)" in nl.get("why", ""),
                "why" in cs._judge_no_order({"item_id": SCROLL, "price": 1_000, "bundle_size": 1, "low_key": None,
                                             "seller_id": 19, "seller": "Kit", "units": 1})), (True, False)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
