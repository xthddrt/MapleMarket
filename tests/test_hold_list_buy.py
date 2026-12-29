"""The owner's hold list (2026-12-16, OWNER_DECISIONS 252): its 4 items (trade_items.HOLD_IDS, HOLD_COPIES) are bought by a rule
of their own (pricing.held_bid, OWNER_DECISIONS 354, 355: a rate that follows the price and drops 3 points a buy) in place of the usual
one (cap, minimum profit, chance, sales count, the 10% buy line), by the server (_rule, _judge_order), the equipment rule
(equip_feed.decide_key) and the scrapers; every other item by the usual rule. Our buys count from the moment of the order
(central_server.held_live, level_store.held_buys); the refresh's part: level_store.held_rule.
Offline: a temp server database, the feed and the equipment table stood in. Prints each check and ends with "FAILURES: n"."""
import json
import os
import sys
import tempfile
import time
from conclude import conclude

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

cs.DB = cs.open_db()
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
CK, CK_OTHER = KEQ.split("|", 1)[1], KOTHER.split("|", 1)[1]   # (the copies' keys without the item id)
TABLE = {"items": {str(EQ): {CK: HELD, CK_OTHER: HELD}}}
cs._equip_table = lambda: TABLE
EF.excluded = lambda: {}
trade_items.HOLD_COPIES[EQ] = {CK}   # (this sword's copy held, as the Work Gloves variant is live)


def numbers(**kw):
    """HELD_FILE as the refresh leaves it: each item's 2-day average level with its 10-day one (rate 0.90), over its blend; kw: by id."""
    got = {str(k): {"at": NOW - 60_000, "a2": 1e9, "a10": 1e9, "points": 0.0} for k in (RING, SCEPTER, GFA, KEQ)}
    for k, v in kw.items():
        got[k.lstrip("_")].update(v)
    with open(cs.HELD_FILE, "w", encoding="utf-8") as fh:
        json.dump(got, fh)


numbers()


def rule(item, each, key=None):
    """central_server._rule's refusal (None: a buy) of an order at `each`, no other offers known."""
    return cs._rule({"item_id": item, "units": 1, "bundle_size": 1, "purpose": None, "seller": "Dave", "serial": None},
                    key or str(item), each, {"30": None, "60": None}, NOW)[0]


checks.append(("held ring at rate 0.90: a buy at 0.90 x the blend (9.45M), not a mesos over; another NX at it refused (the 0.80 cap)",
               (rule(RING, 9_450_000), rule(RING, 9_450_001) is not None, rule(OTHER, 10_185_000) is not None,
                rule(OTHER, 7_000_000)), (None, True, True, None)))
checks.append(("held scepter: a buy at 0.90 x the blend (22.5M), not a mesos over",
               (rule(SCEPTER, 22_500_000), rule(SCEPTER, 22_500_001) is not None), (None, True)))
checks.append(("held GFA 60%: a buy at 0.90 x the blend (1.98M), not a mesos over; a stack of 3 bought whole",
               (rule(GFA, 1_980_000), rule(GFA, 1_980_001) is not None,
                P.units(rows[GFA], 3, 1_980_000, item_id=GFA)[0]), (None, True, 3)))
p0 = EF.price(HELD, "Dave", None, NOW)
ff, bl = p0["fair_formula"], p0["blend"]
held_ok = EF.decide_key(TABLE, EQ, CK, 0.90 * bl, "Dave", None, now_ms=NOW)
held_no = EF.decide_key(TABLE, EQ, CK, 0.90 * bl + 1, "Dave", None, now_ms=NOW)
other = EF.decide_key(TABLE, EQ, CK_OTHER, 0.90 * bl, "Dave", None, now_ms=NOW)
checks.append(("held copy: a buy at 0.90 x its smoothed blend (5% over the formula's: bid_now so), not over; the other copy refused at it",
               (round(bl) == round(1.05 * BASE), held_ok[0], round(held_ok[2]["bid_now"]) == round(0.90 * bl), held_no[0], other[0]),
               (True, True, True, False, False)))
checks.append(("... the server asks the same: the held copy's order a buy, the other's refused",
               (rule(EQ, 0.90 * bl, KEQ), rule(EQ, 0.90 * bl, KOTHER) is not None), (None, True)))
# the buy line (10% under the lowest other offer of 60 min), switched on: a held item's order is never refused by it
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
eqo = {"item_id": EQ, "price": round(0.90 * bl), "bundle_size": 1, "units": 1, "fair": ff, "low_key": KEQ}
checks.append(("buyer.order_units: held copy at 0.90 x its blend let through; the other copy at it refused by the cap",
               (buyer.order_units(eqo)[0], buyer.order_units(dict(eqo, low_key=KOTHER))[0]), (None, 0)))
checks.append(("... a held item's order goes by the server's word too, here never over the blend itself; another NX at it not",
               [buyer.order_units({"item_id": i, "price": p, "bundle_size": 1, "units": 1})[0]
                for i, p in ((RING, 10_400_000), (RING, 10_500_001), (SCEPTER, 25_000_000), (SCEPTER, 25_000_001), (OTHER, 10_185_000))],
               [None, 0, None, 0, 0]))
checks.append(("hold list: the 2 NX, GFA 60% and the Work Gloves WATK 10 / WDEF 6 / CR 2 / 0 slots copy, nothing else",
               (sorted(trade_items.HOLD_IDS), sorted(trade_items.HOLD_COPIES[1082000])),
               ([1112223, 1702048, 2040801], ['[[["CR", 2], ["WATK", 10], ["WDEF", 6]], 0]'])))
# the bid line (buy_level: the Fair and Variants tabs' green line and We'd pay now): the formula's for every item, the held
# ones too (owner, 2026-12-21; OWNER_DECISIONS 307); what we really pay for them beside it as a note (central_server.held_now)
import buy_level  # noqa: E402
lv = {i: buy_level.item_level(rows[i], 1_000_000.0) for i in (RING, SCEPTER)}
plain = {i: buy_level.item_level(dict(rows[i], item_id=OTHER), 1_000_000.0) for i in (RING, SCEPTER)}
cv = cs.buy_level_now(EQ, CK)
checks.append(("the bid line: the ring, the scepter and the held copy by the formula, as any item (never \"held\")",
               ([lv[i]["why"] == "held" for i in (RING, SCEPTER)], [(round(lv[i]["pay"]), lv[i]["why"]) for i in (RING, SCEPTER)],
                cv["why"] == "held"),
               ([False, False], [(round(plain[i]["pay"]), plain[i]["why"]) for i in (RING, SCEPTER)], False)))
checks.append(("...what we really pay beside it: 0.90 x the blend (the ring, the scepter), the held copy 0.90 x its own; none for another item or copy",
               (cs.held_now(RING), cs.held_now(SCEPTER), abs(cs.held_now(EQ, CK)[0] - 0.90 * bl) <= 1,
                cs.held_now(OTHER), cs.held_now(EQ, CK_OTHER)),
               ([9_450_000, 10_500_000, 0.0], [22_500_000, 25_000_000, 0.0], True, None, None)))

# the rate: up as the 2-day average falls under the 10-day one (and the bid on that average), down over it, 0.80 to 1.00
numbers(**{f"_{RING}": {"a2": 10_000_000, "a10": 10_400_000}, f"_{SCEPTER}": {"a2": 30e6, "a10": 25e6}, f"_{GFA}": {"a2": 2_300_000, "a10": 3e6}})
checks.append(("the ring 3.8% under its 10-day average: 0.938 x the 2-day average; the scepter 20% over: 0.80; GFA far under: 1.00",
               ([(rule(i, b), rule(i, b + 10) is not None) for i, b in ((RING, 9_384_615), (SCEPTER, 20_000_000), (GFA, 2_200_000))]), [(None, True)] * 3))


# our buys: each order of a held item counts from the moment it is made (two of one shop at once too), a refused or missed one
# not, one at 0.80 x the blend or less not; other items', other copies' and older ones (in the refresh's points already) neither
def order_at(item, price, seller, **kw):
    return dict({"item_id": item, "item_name": str(item), "price": price, "bundle_size": 1, "units": 1, "channel": 1, "room": 1, "slot": 1,
                 "seller": seller, "seller_id": abs(hash(seller)) % 1000 + 100, "machine": "x", "seen_at": "2026-12-29T12:00:00Z"}, **kw)


def points():
    return {k: round(v["points"], 2) for k, v in cs.held_live().items()}


numbers()
ids = cs.post_orders({"orders": [order_at(RING, 9_450_000, "A1"), order_at(RING, 9_450_000, "A2"), order_at(RING, 9_135_000, "A2", slot=2),
                                 order_at(RING, 8_000_000, "A3"), order_at(OTHER, 1_000_000, "A4")]})["ids"]
state = lambda: [(r[0], (r[1] or "")[:7]) for i in ids[:4] for r in cs.ops().execute("SELECT status, result FROM buy_orders WHERE id = ?", (i,))]   # noqa: E731
checks.append(("two rings at 0.90 at once: the first an order, the second refused (now 0.87); one at 0.87 an order; one under 0.80 too, no points",
               (state(), points()[str(RING)]), ([("open", ""), ("done", "skipped"), ("open", ""), ("open", "")], 6.0)))
cs.ops().execute("UPDATE buy_orders SET status = 'done', result = 'sold out', done_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?", (ids[0],))
cs.ops().execute("UPDATE buy_orders SET status = 'done', result = 'bought 1 at 9135000', done_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?", (ids[2],))
cs.ops().commit()
checks.append(("... the first missed: its points are back; the other bought: still 3; and the feed's meta has them for the scrapers",
               (points()[str(RING)], cs.feed_cl({"items": [], "meta": {}}, NOW)["meta"]["held"][str(RING)]["points"], P.HELD[str(RING)]["points"]), (3.0, 3.0, 3.0)))
_r = cs.ops().execute("SELECT result, lows FROM buy_orders WHERE id = ?", (ids[1],)).fetchone()
checks.append(("... its row for the Buyers tab: judged by the hold list's rule on its own fair, no list price in the words",
               (json.loads(_r[1])["held"], json.loads(_r[1])["blend"], "our list price 1" in _r[0], _r[0].endswith("9,450,000 each")), (True, 10_500_000, False, True)))
numbers(**{f"_{RING}": {"at": int(time.time() * 1000) + 2000, "points": 2.5}})   # (the next refresh, that buy in its points)
checks.append(("... after the next refresh it isn't counted twice", points()[str(RING)], 2.5))
cs.post_orders({"orders": [order_at(EQ, round(0.90 * bl) - 1, "B1", low_key=KEQ), order_at(EQ, 1_000, "B2", low_key=KOTHER)]})
checks.append(("... the held copy's order counts for it, another copy's not", (points()[KEQ], points()[str(SCEPTER)]), (3.0, 0.0)))
os.remove(cs.HELD_FILE)
checks.append(("no numbers (before the first refresh): the lowest rate", (rule(RING, 8_400_000), rule(RING, 8_400_001) is not None), (None, True)))
# a scraper: the feed's meta gives its bids
buyer.sync_client.get_new = lambda *a, **k: ({"items": [], "meta": {"snapshot_ms": NOW, "held": {str(RING): {"at": NOW, "a2": 9e6, "a10": 10e6, "points": 3.0}}}}, "x")
buyer.sync_client.load_config = lambda *a, **k: {}
buyer._pull_feed()
checks.append(("a scraper takes the numbers with the feed: 10% under its 10-day average, 3 points off: 0.97 x the 2-day average",
               round(P.held_bid(10_500_000, str(RING))), 8_730_000))

conclude(checks)
