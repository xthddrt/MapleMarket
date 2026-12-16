"""The owner's hold list (2026-12-16, OWNER_DECISIONS 252): its 3 items (trade_items.HOLD_IDS, HOLD_COPIES) are bought at
0.99 x fair, the lower of the sales median and the quote median / premium (pricing.HOLD_BID), in place of the usual
rule (cap, minimum profit, chance, sales count, the 12.5% buy line), by the server (_rule, _judge_order), the
equipment rule (equip_feed.decide_key) and the buyer's own check (buyer.order_units); every other item as before.
Offline: a temp server database, the feed and the equipment table stood in. Prints each check and ends with "FAILURES: n"."""
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_hold_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import buyer  # noqa: E402
import central_server as cs  # noqa: E402
import equip_feed as EF  # noqa: E402
import low_offers  # noqa: E402
import pricing as P  # noqa: E402
import trade_items  # noqa: E402

checks = []
NOW = int(time.time() * 1000)
RING, OTHER, EQ = 1112223, 5000000, 1302000
rows = {RING: {"item_id": RING, "kind": "NX piece", "group": "NX", "fair": 10_000_000.0, "n_sales": 50},
        OTHER: {"item_id": OTHER, "kind": "NX piece", "group": "NX", "fair": 10_000_000.0, "n_sales": 50},
        EQ: {"item_id": EQ, "kind": "equip piece", "group": "Equipment", "fair": 5_000_000.0, "n_sales": 50}}
cs._feed_load = lambda: {"rows": rows, "fair": {}, "snapshot_ms": None}
group = {"s": [[5_000_000, k, f"{i:02d}", NOW - 3_600_000] for i, k in enumerate("abcde")], "a": [], "w": [], "ns": 5.0,
         "nt": NOW}
STATS = {"Type": "Sword", "Weapon Attack": {"value": 20}, "Remaining Enhancements": {"value": 7}}
KEQ = low_offers.key_of(EQ, STATS, True)
KOTHER = low_offers.key_of(EQ, dict(STATS, **{"Weapon Attack": {"value": 21}}), True)
TABLE = {"items": {str(EQ): {KEQ.split("|", 1)[1]: group, KOTHER.split("|", 1)[1]: group}}}
cs._equip_table = lambda: TABLE
EF.excluded = lambda: {}
trade_items.HOLD_COPIES[EQ] = {KEQ.split("|", 1)[1]}   # (this sword's copy held, as the Work Gloves variant is live)


def rule(item, each, key=None):
    """central_server._rule's refusal (None: a buy) of an order at `each`, no other offers known."""
    return cs._rule({"item_id": item, "units": 1, "bundle_size": 1, "purpose": None, "seller": "Dave", "serial": None},
                    key or str(item), each, {"30": None, "60": None}, NOW)[0]


checks.append(("held NX: a buy at 0.99 x fair, not a mesos over; another NX at 0.99 x fair refused (the 0.80 cap)",
               (rule(RING, 9_900_000), rule(RING, 9_900_001) is not None, rule(OTHER, 9_900_000) is not None,
                rule(OTHER, 7_000_000)), (None, True, True, None)))
ff = EF.price(group, "Dave", None, NOW)["fair_formula"]
held_ok = EF.decide_key(TABLE, EQ, KEQ.split("|", 1)[1], 0.99 * ff, "Dave", None, now_ms=NOW)
held_no = EF.decide_key(TABLE, EQ, KEQ.split("|", 1)[1], 0.99 * ff + 1, "Dave", None, now_ms=NOW)
other = EF.decide_key(TABLE, EQ, KOTHER.split("|", 1)[1], 0.99 * ff, "Dave", None, now_ms=NOW)
checks.append(("held copy: a buy at 0.99 x the formula's fair (bid_now so), not over; the other copy refused at it",
               (held_ok[0], round(held_ok[2]["bid_now"]) == round(0.99 * ff), held_no[0], other[0]), (True, True, False, False)))
checks.append(("... the server asks the same: the held copy's order a buy, the other's refused",
               (rule(EQ, 0.99 * ff, KEQ), rule(EQ, 0.99 * ff, KOTHER) is not None), (None, True)))
# the buy line (12.5% under the lowest other offer of 60 min), switched on: a held item's order is never refused by it
open(cs.LOW_LINE_ON, "w").close()
cs.LOW_EQUIP.add(EQ)
cs.LOWS.add_scan(NOW - 60_000, 77, "Zed", [{"item_id": RING, "price": 8_000_000, "bundle_size": 1, "sold": 0},
                                          {"item_id": OTHER, "price": 8_000_000, "bundle_size": 1, "sold": 0}])
order = {"item_id": RING, "price": 9_500_000, "bundle_size": 1, "units": 1, "low_key": None, "seller_id": 12,
         "seller": "Dave", "purpose": None, "serial": None, "fair": 1.0, "expected_profit": 0}
_, refused = cs._judge_order(order)
_, refused_other = cs._judge_order(dict(order, item_id=OTHER, seller="Eve", seller_id=13))
checks.append(("_judge_order with the line on: the held ring at 9.5M (over 1.125 x an 8M offer) bought; another NX refused",
               (refused, (refused_other or "").startswith("skipped: over the line")), (None, True)))
# the buyer's own check: the held copy's order goes by the server's word, the other copy by the usual cap
buyer.feed = lambda: rows
eqo = {"item_id": EQ, "price": round(0.99 * ff), "bundle_size": 1, "units": 1, "fair": ff, "low_key": KEQ}
checks.append(("buyer.order_units: held copy at 0.99 x fair let through; the other copy at it refused by the cap",
               (buyer.order_units(eqo)[0], buyer.order_units(dict(eqo, low_key=KOTHER))[0]), (None, 0)))
checks.append(("... the held ring at 0.99 x fair a buy here too; another NX at it not",
               (buyer.order_units({"item_id": RING, "price": 9_900_000, "bundle_size": 1, "units": 1})[0],
                buyer.order_units({"item_id": OTHER, "price": 9_900_000, "bundle_size": 1, "units": 1})[0]), (1, 0)))
checks.append(("hold list: the 2 NX and the Work Gloves WATK 10 / WDEF 6 / CR 2 / 0 slots copy, nothing else",
               (sorted(trade_items.HOLD_IDS), sorted(trade_items.HOLD_COPIES[1082000]), sorted(cs.HOLD_IDS)),
               ([1112223, 1702048], ['[[["CR", 2], ["WATK", 10], ["WDEF", 6]], 0]'], [1112223, 1702048])))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {bad}")
