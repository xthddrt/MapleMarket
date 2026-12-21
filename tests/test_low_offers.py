"""The lowest offers of the last hour and the buy line on them (low_offers.py; owner, 2026-12-10: 60 minutes, 12.5% under
the lowest other offer (20% for an hour that evening; 30 minutes and 12.5% from 12-09, 15% before), every item and equipment, nothing to compare
against: bought as now).
Made-up scans, and the star crash of 2026-12-08 as it was read. Prints each case and ends with "FAILURES: n"."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import equip_feed  # noqa: E402
import fair_formula  # noqa: E402
import low_offers as L  # noqa: E402
import pricing  # noqa: E402
import trade_items  # noqa: E402

checks = []
MIN, T = L.MIN, 1_800_000_000_000
STEELY, CAPPED = 2070005, next(iter(fair_formula.PRICE_MAX))


def li(item, price, bundle=1, sold=0, **k):
    return dict({"item_id": item, "price": price, "bundle_size": bundle, "sold": sold}, **k)


s = L.Store()
s.add_scan(T - 60 * MIN, 1, "Old", [li(5, 100)])          # exactly 60 minutes back: out
s.add_scan(T - 60 * MIN + 1, 1, "A", [li(5, 900)])
s.add_scan(T - 30 * MIN, 2, "B", [li(5, 700)])            # exactly 30 minutes back: out of the 30
s.add_scan(T - 30 * MIN + 1, 2, "B", [li(5, 2000, 2)])    # 2 for 2000: 1000 each
s.add_scan(T - 10 * MIN + 1, 3, "C", [li(5, 1200), li(5, 50, sold=1), li(5, 0), li(None, 5)])
checks.append(("the two windows: lowest price each and how many offers", s.lows("5", T),
               {"30": [1000.0, 2], "60": [700.0, 4]}))
checks.append(("an item nobody offers: nothing in any window", s.lows("6", T), {"30": None, "60": None}))
checks.append(("the order's own seller never counts (by account number)", s.lows("5", T, seller_id=2)["30"], [1200.0, 1]))
checks.append(("... or by name when the order has no number", s.lows("5", T, seller="c")["30"], [1000.0, 1]))
checks.append(("shop reads held for the last 30 minutes", s.scans_30(T), 2))
checks.append(("the buy line: over 0.90 x the lowest of the 60 minutes (700) is refused (OWNER_DECISIONS 308; 0.875 before)", L.over_line(631, s.lows("5", T)), True))
checks.append(("... exactly 10% under is bought", L.over_line(630, s.lows("5", T)), False))
checks.append(("... the 60 minutes' lowest, not the 30's (1,000): 800 refused", L.over_line(800, s.lows("5", T)), True))
checks.append(("... nothing to compare against: bought as now", L.over_line(10 ** 9, s.lows("6", T)), False))
checks.append(("the line and its window are pricing's: 0.90 x the lowest other offer of the 60 minutes (low_of)",
               (pricing.BUY_LINE, L.LINE_WINDOW, L.low_of(s.lows("5", T)), L.low_of(s.lows("6", T))), (0.90, "60", 700.0, None)))
checks.append(("the snapshot for the history: every key with an offer in the hour",
               s.snapshot(T), {"5": ((1000.0, 2), (700.0, 4))}))

# our own stores, an offer we took, expiring copies, star sets, the one capped item
s = L.Store()
ours = trade_items.OUR_SELLERS[0]
def same_for(*names):
    """The store's whole answer with that name on one shop's offers (and on one sold), for each name."""
    out = []
    for who in names:
        o = L.Store()
        o.add_scan(T - 5 * MIN, 9, who, [li(5, 1000), li(6, 70), li(7, 400, sold=1)])
        o.add_scan(T - 6 * MIN, 9, who, [li(7, 400)])
        o.add_scan(T - 4 * MIN, 1, "A", [li(5, 1100), li(7, 500), li(7, 520)])
        o.add_scan(T - 3 * MIN, 2, "B", [li(7, 510)])
        out.append((o.lows("5", T), o.lows("6", T), o.credible("5", T, 100), o.cheapest("5", T, 100), o.credible("7", T, 100),
                    o.lows("5", T, seller_id=9), o.scans_30(T), o.snapshot(T)))
    return out


mine, theirs = same_for(ours.upper(), "Zed")
checks.append(("our own store's offers count exactly as another shop's: the lowest, the credible low, the cheapest, one sold, the "
               "history (owner, 2026-12-15: \"without discrimination as one of the market\"; OWNER_DECISIONS 251)", mine, theirs))
checks.append(("... the lowest of the hour ours, one of the credible low's pair", (mine[0]["60"], mine[2]), ([1000.0, 2], 1000.0)))
s.add_scan(T - 9 * MIN, 1, "A", [li(5, 500), li(5, 800)])
s.add_scan(T - 8 * MIN, 2, "B", [li(5, 500)])
s.take(T - 8 * MIN, 1, "A", "5", 500.0)
checks.append(("an offer one of our orders took is left out; the same price at another shop stays",
               s.lows("5", T)["30"], [500.0, 2]))
s.take(T - 8 * MIN, 2, "B", "5", 500.0)
checks.append(("both taken: the next cheapest", s.lows("5", T)["30"], [800.0, 1]))
s.add_scan(T - 9 * MIN + 30_000, 1, "A", [])   # (the order's own scan reaching the server after the order: read before it)
s.add_scan(T - 3 * MIN, 1, "A", [li(5, 500)])
checks.append(("read again after the order (bought in part, or missed): it stands again", s.lows("5", T)["30"], [500.0, 2]))
s = L.Store()
s.add_scan(T - 5 * MIN, 1, "A", [li(7, 100, expires_at="2026-12-20", listed_quantity=1)])
checks.append(("an expiring copy counts while the item was never seen without an expiry", s.lows("7", T)["30"], [100.0, 1]))
s.add_scan(T - 4 * MIN, 2, "B", [li(7, 900, listed_quantity=1)])
checks.append(("... and is another product once it was", s.lows("7", T)["30"], [900.0, 1]))
s.add_scan(T - 4 * MIN, 1, "A", [li(STEELY, 15_000_000, 800), li(CAPPED, fair_formula.PRICE_MAX[CAPPED] + 1), li(CAPPED, 200_000)])
checks.append(("a star set is one item at its listing's price", s.lows(str(STEELY), T)["30"], [15_000_000.0, 1]))
checks.append(("an offer over the item's PRICE_MAX is no offer", s.lows(str(CAPPED), T)["30"], [200_000.0, 1]))

# equipment: identical copies only
A = '{"Type": "Shoes", "STR": {"value": 1}, "Weapon Def.": {"value": 20}, "Remaining Enhancements": {"value": 5}}'
B = A.replace('"STR": {"value": 1}', '"STR": {"value": 2}')
NO_SLOTS = '{"Type": "Shoes", "STR": {"value": 1}}'
EQ = 1302000
ka, kb = L.key_of(EQ, A, True), L.key_of(EQ, B, True)
checks.append(("an equipment copy's key: item id | equip_feed's copy key", ka, f"{EQ}|{equip_feed.copy_key(A)}"))
checks.append(("another copy's stats: another key", ka != kb and kb is not None, True))
checks.append(("no slots left read: no key", L.key_of(EQ, NO_SLOTS, True), None))
checks.append(("stats that are no stats: no key, no error", L.key_of(EQ, "STR : +3", True), None))
s = L.Store()
s.add_scan(T - 5 * MIN, 1, "A", [li(EQ, 1_000_000, stats=A), li(EQ, 100_000, stats=B), li(EQ, 5, stats=NO_SLOTS), li(EQ, 5, stats="x"), li(EQ, 5)], equip={EQ})
checks.append(("an identical copy is the offer; a different copy is not", s.lows(ka, T)["30"], [1_000_000.0, 1]))
checks.append(("equipment is never under its bare item id", s.lows(str(EQ), T)["60"], None))

# the star crash as it was read: every Steely offer of 2026-12-08 23:25 to 2026-12-09 01:21 UTC (the evening of 12-08
# in Regina): (seconds after 00:00 UTC, seller, the set's price, sets), sellers numbered in order. WANTED: the 17 of them
# today's buy rule ordered that night (research/offer_filter/market.py's replay), in order.
READS = [(-877, 1, 21900000, 1), (-646, 2, 21999998, 1), (529, 3, 20999999, 1), (603, 4, 21000000, 5), (660, 5, 21000000, 3),
         (763, 6, 20500000, 1), (831, 7, 20800000, 2), (860, 4, 20399999, 5), (933, 8, 22000000, 1), (999, 3, 19999999, 1),
         (1140, 5, 20999999, 3), (1155, 9, 20499999, 1), (1332, 10, 18999999, 1), (1378, 11, 20000000, 7),
         (1391, 5, 19999999, 3), (1397, 12, 19000000, 1), (1413, 9, 20499999, 1), (1443, 13, 19999999, 1),
         (1514, 3, 18999999, 1), (1579, 14, 16999999, 5), (1633, 15, 18999999, 2), (1673, 9, 19999999, 1),
         (1680, 16, 18999999, 2), (1742, 7, 19999999, 2), (1743, 17, 14499999, 1), (1795, 18, 21000000, 2),
         (1879, 19, 21499999, 1), (1982, 20, 18999999, 1), (1983, 21, 18500000, 1), (2079, 22, 19749999, 1),
         (2348, 1, 21900000, 1), (2353, 13, 18999999, 1), (2361, 23, 19000000, 1), (2382, 15, 17999999, 2),
         (2481, 7, 18949999, 1), (2595, 22, 18989999, 1), (2727, 24, 17999999, 7), (2937, 25, 19999999, 1),
         (2937, 25, 20499999, 1), (2937, 25, 20999999, 1), (2937, 25, 21999999, 1), (2937, 25, 22499999, 1),
         (2937, 25, 22999999, 1), (2937, 25, 23499999, 1), (2937, 25, 23999999, 1), (3000, 26, 13999999, 1),
         (3261, 27, 17000000, 1), (3270, 3, 16999999, 1), (3279, 23, 18500000, 1), (3292, 28, 21999999, 1),
         (3521, 22, 16989999, 1), (3547, 20, 17500000, 1), (3700, 29, 17000000, 1), (3780, 30, 19999999, 1),
         (4031, 16, 17000000, 2), (4326, 31, 16999999, 1), (4413, 8, 20000000, 1), (4548, 16, 15000000, 1),
         (4624, 32, 17999999, 3), (4775, 16, 16899999, 1), (4828, 20, 16499999, 1)]
WANTED = [(1579, 14, 16999999, 5), (1743, 17, 14499999, 1), (3000, 26, 13999999, 1), (3261, 27, 17000000, 1),
          (3270, 3, 16999999, 1), (3521, 22, 16989999, 1), (3700, 29, 17000000, 1), (4031, 16, 17000000, 2),
          (4326, 31, 16999999, 1), (4548, 16, 15000000, 1), (4775, 16, 16899999, 1), (4828, 20, 16499999, 1)]


def crash(line=None):
    """The night's orders through the store at this line (None: the buy line as it stands, over_line): the prices let
    through. The server has what was read a minute before an order (the replay's lag; live a median ~25 s); an order let
    through takes its offer."""
    s, bought, j = L.Store(), [], 0
    for t, who, price, n in WANTED:
        while j < len(READS) and READS[j][0] + 60 <= t:
            rt, rw, rp, rn = READS[j]
            s.add_scan(T + rt * 1000, rw, None, [li(STEELY, rp, 800)] * rn)
            j += 1
        for _ in range(n):
            lows = s.lows(str(STEELY), T + t * 1000, seller_id=who)
            low = L.low_of(lows)
            if not (L.over_line(price, lows) if line is None else bool(low) and price > line * low):
                bought.append(price)
                s.take(T + t * 1000, who, None, str(STEELY), float(price))
    return bought


checks.append(("the crash night's Steely orders, as read: at 12.5% only the 14.5M and then the 14.0M are bought, as the replay had it",
               crash(0.875), [14499999, 13999999]))
# (at 10%, the line since OWNER_DECISIONS 308: the five 16,999,999 orders and the 15.0M one get through too; the night's
#  other rules, the fair and the chance, aren't in this replay)
checks.append(("... at 10% (the line as it stands) the 17.0M ones and the 15.0M too",
               crash(), [16999999] * 5 + [14499999, 13999999, 15000000]))

# the credible low (owner, 2026-12-10: the fair is the lower of the formula's and it): each other seller's cheapest offer
# of the hour, not read sold since, over our buy limit, the cheapest with another within 10% over it
s = L.Store()
s.add_scan(T - 50 * MIN, 1, "A", [li(5, 5_000)])                       # (a bargain: under our limit)
s.add_scan(T - 40 * MIN, 2, "B", [li(5, 70_000), li(5, 99_000)])        # (B's cheapest only)
s.add_scan(T - 30 * MIN, 3, "C", [li(5, 75_000)])
s.add_scan(T - 20 * MIN, 4, "D", [li(5, 60_000)])                       # (alone: 70,000 is over 10% above it)
checks.append(("credible low: the bargain and the lone 60,000 left out; 70,000 with 75,000 within 10%",
               s.credible("5", T, 54_191), 70_000.0))
checks.append(("... none over the limit in pairs: none", s.credible("5", T, 72_000), None))
checks.append(("the cheapest of those offers over the limit (feed_cl's blend): the lone 60,000 counts; over 72,000 C's; none",
               (s.cheapest("5", T, 54_191), s.cheapest("5", T, 72_000), s.cheapest("6", T, 0)), (60_000.0, 75_000.0, None)))
checks.append(("... an item nobody offers: none", s.credible("6", T, 0), None))
s.add_scan(T - 10 * MIN, 2, "B", [li(5, 70_000, sold=1)])               # (B's 70,000 read sold)
checks.append(("... B's 70,000 read sold since: it no longer counts (75,000 then stands alone)", s.credible("5", T, 54_191), None))
s.add_scan(T - 5 * MIN, 2, "B", [li(5, 70_000)])                        # (listed again after: it counts again)
checks.append(("... listed again after the sale: it counts again", s.credible("5", T, 54_191), 70_000.0))
checks.append(("... the hour only: at T + 21 min A's and B's first reads are out; B's read after its sale stands with C's "
               "75,000", s.credible("5", T + 21 * MIN, 54_191), 70_000.0))
s.take(T - 4 * MIN, 2, "B", "5", 70_000.0)
checks.append(("... an offer our order took is no offer (B's 70,000 at T-5 min: left with C 75,000 alone)",
               s.credible("5", T, 54_191), None))

# ageing out
s = L.Store()
s.add_scan(T, 1, "A", [li(5, 100)])
for i in range(L.SWEEP_EVERY):
    s.add_scan(T + 61 * MIN + i, 2, "B", [li(6, 100)])
checks.append(("what is older than the hour is dropped from memory", ("5" in s.by, s.size()[0]), (False, 1)))

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"\n       got  {got!r}\n       want {want!r}"))
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
