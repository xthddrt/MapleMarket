"""The owner's hold list (2026-12-16, OWNER_DECISIONS 252): its items (trade_items.HOLD_IDS, HOLD_COPIES; 4 since 2026-12-23, 316) are bought at
a share of the blend, the smoothed fair (since 2026-12-18, OWNER_DECISIONS 291 on: 0.95 x for the ring, the scepter and GFA 60%,
0.97 x for the Work Gloves copy (OWNER_DECISIONS 340); pricing.held_bid; a copy's blend equip_feed's, the refresh's smoothing in it), in place of the usual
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
RING, SCEPTER, GFA, OTHER, EQ = 1112223, 1702048, 2040801, 5000000, 1302000
rows = {RING: {"item_id": RING, "kind": "NX piece", "group": "NX", "fair": 10_000_000.0, "blend": 10_500_000.0, "n_sales": 50},
        SCEPTER: {"item_id": SCEPTER, "kind": "NX piece", "group": "NX", "fair": 20_000_000.0, "blend": 25_000_000.0, "n_sales": 50},
        GFA: {"item_id": GFA, "kind": "stackable", "group": "Scroll", "fair": 2_000_000.0, "blend": 2_200_000.0, "n_sales": 50},
        OTHER: {"item_id": OTHER, "kind": "NX piece", "group": "NX", "fair": 10_000_000.0, "blend": 10_500_000.0, "n_sales": 50},
        EQ: {"item_id": EQ, "kind": "equip piece", "group": "Equipment", "fair": 5_000_000.0, "n_sales": 50}}
cs._feed_load = lambda: {"rows": rows, "fair": {}, "snapshot_ms": None}
group = {"s": [[5_000_000, k, f"{i:02d}", NOW - 3_600_000] for i, k in enumerate("abcde")], "a": [], "w": [], "ns": 5.0,
         "nt": NOW}
BASE = EF.price(group, "Dave", None, NOW)["blend"]
HELD = dict(group, bl=round(1.05 * BASE, 6), bl0=BASE)   # (the refresh's smoothed blend 5% over the blend it came from)
STATS = {"Type": "Sword", "Weapon Attack": {"value": 20}, "Remaining Enhancements": {"value": 7}}
KEQ = low_offers.key_of(EQ, STATS, True)
KOTHER = low_offers.key_of(EQ, dict(STATS, **{"Weapon Attack": {"value": 21}}), True)
TABLE = {"items": {str(EQ): {KEQ.split("|", 1)[1]: HELD, KOTHER.split("|", 1)[1]: HELD}}}
cs._equip_table = lambda: TABLE
EF.excluded = lambda: {}
trade_items.HOLD_COPIES[EQ] = {KEQ.split("|", 1)[1]}   # (this sword's copy held, as the Work Gloves variant is live)
P.HOLD_BIDS[EQ] = P.HOLD_BIDS[1082000]   # (... at the Work Gloves copy's share, 0.97: OWNER_DECISIONS 298)


def rule(item, each, key=None):
    """central_server._rule's refusal (None: a buy) of an order at `each`, no other offers known."""
    return cs._rule({"item_id": item, "units": 1, "bundle_size": 1, "purpose": None, "seller": "Dave", "serial": None},
                    key or str(item), each, {"30": None, "60": None}, NOW)[0]


checks.append(("held ring: a buy at 0.95 x the blend (9.975M, under fair here), not a mesos over; another NX at it refused (the 0.80 cap)",
               (rule(RING, 9_975_000), rule(RING, 9_975_001) is not None, rule(OTHER, 10_185_000) is not None,
                rule(OTHER, 7_000_000)), (None, True, True, None)))
checks.append(("held scepter: a buy at 0.95 x the blend (23.75M; OWNER_DECISIONS 340, 0.90 from 325), not a mesos over",
               (rule(SCEPTER, 23_750_000), rule(SCEPTER, 23_750_001) is not None), (None, True)))
checks.append(("held GFA 60%: a buy at 0.95 x the blend (2.09M; OWNER_DECISIONS 340, 0.90 from 325), not a mesos over; a stack of 3 bought whole",
               (rule(GFA, 2_090_000), rule(GFA, 2_090_001) is not None,
                P.units(rows[GFA], 3, 2_090_000, item_id=GFA)[0]), (None, True, 3)))
p0 = EF.price(HELD, "Dave", None, NOW)
ff, bl = p0["fair_formula"], p0["blend"]
held_ok = EF.decide_key(TABLE, EQ, KEQ.split("|", 1)[1], 0.97 * bl, "Dave", None, now_ms=NOW)
held_no = EF.decide_key(TABLE, EQ, KEQ.split("|", 1)[1], 0.97 * bl + 1, "Dave", None, now_ms=NOW)
other = EF.decide_key(TABLE, EQ, KOTHER.split("|", 1)[1], 0.97 * bl, "Dave", None, now_ms=NOW)
checks.append(("held copy: a buy at 0.97 x its smoothed blend (5% over the formula's: bid_now so), not over; the other copy refused at it",
               (round(bl) == round(1.05 * BASE), held_ok[0], round(held_ok[2]["bid_now"]) == round(0.97 * bl), held_no[0], other[0]),
               (True, True, True, False, False)))
checks.append(("... the server asks the same: the held copy's order a buy, the other's refused",
               (rule(EQ, 0.97 * bl, KEQ), rule(EQ, 0.97 * bl, KOTHER) is not None), (None, True)))
# the buy line (12.5% under the lowest other offer of 60 min), switched on: a held item's order is never refused by it
open(cs.LOW_LINE_ON, "w").close()
cs.LOW_EQUIP.add(EQ)
cs.LOWS.add_scan(NOW - 60_000, 77, "Zed", [{"item_id": RING, "price": 8_000_000, "bundle_size": 1, "sold": 0},
                                          {"item_id": OTHER, "price": 8_000_000, "bundle_size": 1, "sold": 0}])
order = {"item_id": RING, "price": 9_400_000, "bundle_size": 1, "units": 1, "low_key": None, "seller_id": 12,
         "seller": "Dave", "purpose": None, "serial": None, "fair": 1.0, "expected_profit": 0}
_, refused = cs._judge_order(order)
_, refused_other = cs._judge_order(dict(order, item_id=OTHER, seller="Eve", seller_id=13))
checks.append(("_judge_order with the line on: the held ring at 9.4M (over 1.125 x an 8M offer) bought; another NX refused",
               (refused, (refused_other or "").startswith("skipped: over the line")), (None, True)))
_lows, _ = cs._judge_order(dict(order, item_id=OTHER, price=7_000_000, seller="Fay", seller_id=14))
_lowe, _ = cs._judge_order(dict(order, item_id=EQ, price=1, low_key=KOTHER, seller="Fay", seller_id=14))
checks.append(("an order keeps the page's fair of then (lows \"blend\"; an item, a copy), read by the buyer for its log (OWNER_DECISIONS 324)",
               (_lows["blend"], _lowe["blend"] == round(bl), buyer.order_blend({"lows": '{"blend": 5200000}'}), buyer.order_blend({})),
               (10_500_000, True, 5_200_000, None)))
# the buyer's own check: the held copy's order goes by the server's word, the other copy by the usual cap
buyer.feed = lambda: rows
buyer.know_item, buyer.is_equip, buyer.traded = lambda i: None, lambda i: i == EQ, lambda i: True   # (no game_items in the temp database)
eqo = {"item_id": EQ, "price": round(0.97 * bl), "bundle_size": 1, "units": 1, "fair": ff, "low_key": KEQ}
checks.append(("buyer.order_units: held copy at 0.97 x its blend let through; the other copy at it refused by the cap",
               (buyer.order_units(eqo)[0], buyer.order_units(dict(eqo, low_key=KOTHER))[0]), (None, 0)))
checks.append(("... the held ring at 0.95 x the blend a buy here too, the scepter at 0.95 x; another NX at it not",
               (buyer.order_units({"item_id": RING, "price": 9_975_000, "bundle_size": 1, "units": 1})[0],
                buyer.order_units({"item_id": RING, "price": 9_975_001, "bundle_size": 1, "units": 1})[0],
                buyer.order_units({"item_id": SCEPTER, "price": 23_750_000, "bundle_size": 1, "units": 1})[0],
                buyer.order_units({"item_id": SCEPTER, "price": 23_750_001, "bundle_size": 1, "units": 1})[0],
                buyer.order_units({"item_id": OTHER, "price": 10_185_000, "bundle_size": 1, "units": 1})[0]), (1, 0, 1, 0, 0)))
checks.append(("hold list: the 2 NX, GFA 60% and the Work Gloves WATK 10 / WDEF 6 / CR 2 / 0 slots copy, nothing else",
               (sorted(trade_items.HOLD_IDS), sorted(trade_items.HOLD_COPIES[1082000]), sorted(cs.HOLD_IDS)),
               ([1112223, 1702048, 2040801], ['[[["CR", 2], ["WATK", 10], ["WDEF", 6]], 0]'], [1112223, 1702048, 2040801])))
# the bid line (buy_level: the Fair and Variants tabs' green line and We'd pay now): the formula's for every item, the held
# ones too, as if they weren't held (owner, 2026-12-21: "lets just keep the buy trigger line to be the generalized logic we
# have for all items. which is the formula. so even the held items list will show that line"); what we really pay for them,
# the held share of the blend, beside it as a note (central_server.held_now)
import buy_level  # noqa: E402
lv = {i: buy_level.item_level(rows[i], 1_000_000.0) for i in (RING, SCEPTER)}
plain = {i: buy_level.item_level(dict(rows[i], item_id=OTHER), 1_000_000.0) for i in (RING, SCEPTER)}
cv = cs.buy_level_now(EQ, KEQ.split("|", 1)[1])
checks.append(("the bid line: the ring, the scepter and the held copy by the formula, as any item (never \"held\")",
               ([lv[i]["why"] == "held" for i in (RING, SCEPTER)], [(round(lv[i]["pay"]), lv[i]["why"]) for i in (RING, SCEPTER)],
                cv["why"] == "held"),
               ([False, False], [(round(plain[i]["pay"]), plain[i]["why"]) for i in (RING, SCEPTER)], False)))
checks.append(("...what we really pay beside it: 0.95 x the blend (the ring, the scepter), the held copy 0.97 x its own; none for another item or copy",
               (cs.held_now(RING), cs.held_now(SCEPTER), cs.held_now(EQ, KEQ.split("|", 1)[1])[0] == round(0.97 * bl),
                cs.held_now(OTHER), cs.held_now(EQ, KOTHER.split("|", 1)[1])),
               ([round(0.95 * P.row_blend(rows[RING])), round(P.row_blend(rows[RING]))],
                [round(0.95 * P.row_blend(rows[SCEPTER])), round(P.row_blend(rows[SCEPTER]))], True, None, None)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {bad}")
