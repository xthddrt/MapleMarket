"""The bid on the price our store would really list at (owner, 2026-12-14: "whatever the store lists thats the list price
and we should accurately use that for our buy trigger. so all logic flow that way"; OWNER_DECISIONS 213): the server
asks the buy rule again at our list fair cut by the stores' 30-minute rule (list_rule.target) when another seller's
offer under it was read in the last 30 minutes (central_server._list_cut, from _judge_order and _judge_no_order).
Offline: a temp server database, the feed and the equipment table stood in. Prints each check and ends with "FAILURES: n"."""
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
import buy_rule as BR  # noqa: E402
import buyers  # noqa: E402
import central_server as cs  # noqa: E402
import equip_feed as EF  # noqa: E402
import low_offers  # noqa: E402

checks = []
NOW = int(time.time() * 1000)
SCROLL, NXI, EQ = 2040804, 5000000, 1302000
rows = {SCROLL: {"item_id": SCROLL, "kind": "stackable", "fair": 100_000.0, "s_n": 50.0},
        NXI: {"item_id": NXI, "kind": "NX piece", "group": "NX", "fair": 3_000_000.0, "s_n": 50.0}}
cs._feed_load = lambda: {"rows": rows, "fair": {}, "snapshot_ms": None}
group = {"s": [[5_000_000, k, f"{i:02d}", NOW - 3_600_000] for i, k in enumerate("abcde")], "a": [], "w": [], "ns": 5.0,
         "nt": NOW}
STATS = {"Type": "Sword", "Weapon Attack": {"value": 20}, "Remaining Enhancements": {"value": 7}}
KEQ = low_offers.key_of(EQ, STATS, True)
cs._equip_table = lambda: {"items": {str(EQ): {KEQ.split("|", 1)[1]: group}}}


def cut(item, each, low, key=None, units=1, purpose=None):
    lows = {"30": [low, 1] if low else None, "60": None}
    why = cs._list_cut({"item_id": item, "units": units, "bundle_size": 1, "purpose": purpose, "seller": "Dave",
                        "serial": None}, key or str(item), each, lows, NOW)
    return why, lows.get("list"), lows.get("cut")


# a scroll listed at 100,000: another offer at 96,000 in the 30 minutes, the store lists at 96,000 (at the offer)
b100, b96 = BR.limit_price(None, True, 100_000.0, None, item_id=SCROLL), BR.limit_price(None, True, 96_000.0, None, item_id=SCROLL)
mid = round((b96 + b100) / 2)
w = cut(SCROLL, mid, 96_000)
checks.append(("an item: a price under the bid at 100,000 but over the bid at the cut 96,000 refused; the list 96,000",
               (w[0] is not None and w[0].startswith("skipped: over the bid at our cut list"), w[1], w[2]),
               (True, 96_000.0, True)))
w = cut(SCROLL, 60_000, 96_000)
checks.append(("... under the bid at 96,000 and bringing its 20,000 at the 96,000 list: still a buy, the list kept", w,
               (None, 96_000.0, False)))
w = cut(SCROLL, round(b96) - 1, 96_000)
checks.append(("... under the bid at 96,000 but bringing under 20,000 at the 96,000 list: refused (the profit at the cut "
               "list too)", (w[0] is not None, w[2]), (True, True)))
checks.append(("an offer 10% under fair: the store lists 5% under, never lower", cut(SCROLL, 1, 90_000)[1], 95_000.0))
checks.append(("no cut: no offer read, or none under our list fair", (cut(SCROLL, mid, None), cut(SCROLL, mid, 120_000)),
               ((None, None, None), (None, None, None))))
checks.append(("NX lists at fair whatever another seller offers: no cut", cut(NXI, 1, 2_000_000), (None, None, None)))

# an equipment copy: 5 sales at 5.0M, its list price and chance from the table; an offer 10% under it: listed 5% under
p = EF.price(group, "Dave", None, now_ms=NOW)
c = 0.95 * p["sell"]
base = c * p["chance"]
bid_c = EF.share(base) * base
w = cut(EQ, round((bid_c + p["bid"]) / 2), 0.9 * p["sell"], KEQ)
checks.append(("equipment: under the bid on its list price, over the bid on the cut list x chance: refused",
               (w[0] is not None, w[1], w[2], bid_c < p["bid"]), (True, round(c, 1), True, True)))
checks.append(("... under the bid on the cut list: a buy", cut(EQ, round(bid_c) - 1000, 0.9 * p["sell"], KEQ)[0], None))

# _judge_order: an order still a buy carries the cut list price as its fair and its profit at it; one over is closed
cs.LOW_EQUIP.add(EQ)
cs.LOWS.add_scan(NOW - 60_000, 77, "Zed", [{"item_id": SCROLL, "price": 96_000, "bundle_size": 1, "sold": 0}])
order = {"item_id": SCROLL, "price": 60_000, "bundle_size": 1, "units": 1, "low_key": None, "seller_id": 12,
         "seller": "Dave", "purpose": None, "serial": None, "fair": 100_000.0, "expected_profit": 0}
lows, refused = cs._judge_order(order)
checks.append(("_judge_order: a buy at the cut list; the order's fair and profit at it",
               (refused, order["fair"], order["expected_profit"] == round(BR.list_profit(96_000.0, 60_000))),
               (None, 96_000.0, True)))
cs.LOWS.add_scan(NOW - 30_000, 78, "Yan", [{"item_id": SCROLL, "price": 96_000, "bundle_size": 1, "sold": 0}])
order2 = dict(order, price=mid, seller="Eve", seller_id=13, fair=100_000.0)
lows, refused = cs._judge_order(order2)
checks.append(("... over the bid at the cut list: refused, the Buyers tab's verdict list_cut",
               (buyers.no_trip(refused), lows["cut"]), ("list_cut", True)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
