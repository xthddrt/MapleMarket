"""THE PRICES, the owner's rulebook (pricing.py; owner, 2026-12-14: "lets just delete the S-curve and have it where min .8 *
list_price as a filter and the min profit. for all items", "equipments stars and bullets are all one grouping ... so min
80k profit", "lets do 60min for everything", "again remove all S-curve"; OWNER_DECISIONS 219). Every kind goes through the
same five steps (fair, list fair, list price, bid, buy line) and differs only in its row of pricing.KINDS. The numbers
expected here are written from the rule in words and worked out by hand (the store's rounded prices too: STORE), not read
back from pricing.py: a number changed there fails here until the owner's word changes it here too.
It replaces tests/test_buy_s_curve.py (the S-curves, deleted with buy_rule.py): the rounding, the profit, the minimum
profit by kind, the per-unit rule and the sales needed are carried over. No game, no network.
Run: python tests/test_pricing.py      (prints each case and ends with "FAILURES: n")"""
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import equip_feed as EF  # noqa: E402
import pricing as P  # noqa: E402
import trade_items  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


r2 = lambda x: round(x, 2)   # noqa: E731  (a price to the hundredth: 0.97 x a price ends in .03)
lg = math.log10

# ---------------------------------------------------------------------------------------------------------------------
# THE TABLE (written out again here, the owner's numbers): kind: fair rule, premium, the minutes of other sellers' offers
# its list price reads (None: never moved by them), cap, minimum profit a unit, sales needed. Every kind's bid is x the
# chance it sells since OWNER_DECISIONS 224: no column for it
TABLE = {"NX":        ("lower", 1.10, None, 0.80, 10_000, 5),
         "Scroll":    ("lower", 1.04, 60,   0.80, 20_000, 5),
         "Use":       ("lower", 1.06, 60,   0.80, 20_000, 5),
         "Etc":       ("lower", 1.06, 60,   0.80, 20_000, 5),
         "Stars":     ("lower", 1.06, 60,   0.80, 80_000, 5),
         "Equipment": ("lower", 1.09, 1440, 0.80, 80_000, 3)}   # (premiums: OWNER_DECISIONS 216; cap 222)
CAP = {k: v[3] for k, v in TABLE.items()}
MIN = {k: v[4] for k, v in TABLE.items()}
check("the table has six kinds: NX, Scroll, Use, Etc, Stars, Equipment", sorted(P.KINDS), sorted(TABLE))
for k, want in TABLE.items():
    row = P.KINDS.get(k, {})
    check(f"the table, {k}: fair rule {want[0]}, premium {want[1]}, offers window {want[2]}, cap {want[3]}, "
          f"minimum profit {want[4]:,}, sales needed {want[5]}",
          tuple(row.get(c) for c in ("fair", "premium", "offers", "cap", "min_profit", "sales")), want)
check("the table's new-item cut, by kind (a, h1, b, h2, k); stars and bullets have none",
      {k: P.KINDS[k]["new_cut"] for k in TABLE},
      {"NX": (0.20, 2, 0.16, 16, None), "Scroll": (0.56, 3, 0.13, None, 2), "Use": (0.03, 12, 0.22, 16, None),
       "Etc": (0.17, 5, 0.10, 120, 2), "Stars": None, "Equipment": (0.51, 1.75, 0.11, None, 8)})
check("the numbers every kind shares: the fee 3%, the offers of the last 60 minutes, the credible low's band 15%, the "
      "list cut 2.5% to 5% under, the buy line 10% under the lowest other offer (OWNER_DECISIONS 308; 12.5% before)",
      (P.FEE, P.OFFERS_MIN, P.CL_BAND, P.LIST_UNDER, P.LIST_MOST_UNDER, P.BUY_LINE), (0.03, 60, 0.15, 0.975, 0.95, 0.90))
check("a new item's cut ends 5 days after its first sale; an item first seen in our data's first 3 days is not new",
      (P.NEW_CUT_END_H, P.NEW_DATA_DAYS), (120.0, 3))
check("equipment's sales needed are identical copies' sales, the equipment table's IDENT_MIN: 3",
      (EF.IDENT_MIN, P.KINDS["Equipment"]["sales"]), (3, 3))
check("buy_rule.py and list_rule.py are deleted: pricing.py alone holds the rule",
      [m for m in ("buy_rule", "list_rule") if os.path.exists(os.path.join(ROOT, m + ".py"))], [])
check("no S-curve, no fair floor, no shop total, no sales N x fair filter, no LIST_AT left in pricing.py or equip_feed.py",
      [n for n in ("S_CURVE", "S_CURVE_ETC", "S_CEILING", "s_share", "s_curve", "CURVE", "share", "SHOP_MIN", "SHOP_SHARE",
                   "STACK_MIN_FAIR", "PIECE_MIN_FAIR", "MIN_FAIR", "CONS_N", "min_fair_ok", "TRADED_MIN", "traded_enough",
                   "LIST_AT") if hasattr(P, n) or hasattr(EF, n)], [])

# ---------------------------------------------------------------------------------------------------------------------
# WHAT AN ITEM IS: its feed row's "group" (trade_items.item_group's word) -> its row of the table
WORDS = {"NX": "NX", "Pet": "NX", "Unknown": "NX", "Scroll": "Scroll", "Use": "Use", "Etc": "Etc", "Setup": "Etc",
         "Throwing Stars": "Stars", "Bullets": "Stars", "Equipment": "Equipment"}
check("kind(): NX, Pet and Unknown are NX; Scroll; Use; Etc and Setup are Etc; Throwing Stars and Bullets are Stars; "
      "Equipment", {w: P.kind(w) for w in WORDS}, WORDS)
check("... every word trade_items.item_group can say has its kind", sorted(set(trade_items.GROUPS) | {"Unknown"}), sorted(WORDS))
check("... a word nobody knows, or none at all: NX", (P.kind("Chair"), P.kind(None)), ("NX", "NX"))
check("kind_of(): a feed row's kind is its group's; a feed row without a group is NX",
      (P.kind_of({"group": "Scroll"}), P.kind_of({"group": "Bullets"}), P.kind_of({"kind": "stackable"}), P.kind_of({})),
      ("Scroll", "Stars", "NX", "NX"))
check("... the old is_nx cases: an NX piece of group NX, of group Use (not NX), without a group, a Scroll stackable (not "
      "NX), a pet, an NX stackable (Megaphones), a star set (not NX); a stackable without a group is NX now (it was not)",
      tuple(P.kind_of(row) == "NX" for row in (
          {"kind": "NX piece", "group": "NX"}, {"kind": "NX piece", "group": "Use"}, {"kind": "NX piece"},
          {"kind": "stackable", "group": "Scroll"}, {"kind": "NX piece", "group": "Pet"}, {"kind": "stackable", "group": "NX"},
          {"kind": "NX piece", "group": "Throwing Stars"}, {"kind": "stackable"})),
      (True, False, True, False, True, True, False, True))
# the kind an item's FAIR is worked out as, from the game's table (category, is_cash)
check("fair_kind(): a stat scroll is a Scroll, an Etc item Etc, a Use item Use, a Setup item Etc",
      (P.fair_kind(2040000, "Use", 0), P.fair_kind(4000000, "Etc", 0), P.fair_kind(2000000, "Use", 0),
       P.fair_kind(3010000, "Setup", 0)), ("Scroll", "Etc", "Use", "Etc"))
check("... a throwing star (2070000) and a bullet (2330000) are Stars",
      (P.fair_kind(2070000, "Use", 0), P.fair_kind(2330000, "Use", 0)), ("Stars", "Stars"))
check("... regular equipment is Equipment; cash equipment, a Cash tab item and a pet are NX",
      (P.fair_kind(1002000, "Equip", 0), P.fair_kind(1002000, "Equip", 1), P.fair_kind(5070000, "Cash", 1),
       P.fair_kind(5000000, "Pet", 1)), ("Equipment", "NX", "NX", "NX"))
check("... the palette coupon 2430045: its fair a Use item's, and only its fair (traded as NX: its group, its bid)",
      (P.fair_kind(2430045, "Use", 0), trade_items.item_group(2430045, "Use", 0), P.kind(trade_items.item_group(2430045, "Use", 0))),
      ("Use", "NX", "NX"))
check("... an item the game's table doesn't have: NX", P.fair_kind(1, None, None), "NX")

# ---------------------------------------------------------------------------------------------------------------------
# THE STORE'S PRICE: rounded DOWN to 3 leading digits followed by 9s (owner, 2026-11-27); under 1,000 the whole mesos
check("store_price: 188,600 -> 187,999; 1,880,000 -> 1,879,999; 47,682 -> 47,599; 5,996 -> 5,989; 2,809 -> 2,809",
      [P.store_price(p) for p in (188_600, 1_880_000, 47_682, 5_996, 2_809)], [187_999, 1_879_999, 47_599, 5_989, 2_809])
check("... always down: 100,000 -> 99,999; 1,000 -> 999; a price already 3 digits then 9s stays (99,999; 187,999; 9,999)",
      [P.store_price(p) for p in (100_000, 1_000, 99_999, 187_999, 9_999)], [99_999, 999, 99_999, 187_999, 9_999])
check("... under 1,000 the whole mesos, 1 at least; a price with a fraction loses it first (181,818.18 -> 180,999)",
      [P.store_price(p) for p in (999, 523, 1, 0.4, 181_818.18)], [999, 523, 1, 1, 180_999])
# the store's price of each list price used below, by hand
STORE = {9_999: 9_999, 10_000: 9_999, 20_000: 19_999, 30_000: 29_999, 31_000: 30_999, 35_030: 34_999, 40_000: 39_999,
         50_000: 49_999, 58_000: 57_999, 59_000: 58_999, 64_000: 63_999, 80_000: 79_999, 100_000: 99_999, 117_000: 116_999,
         118_000: 117_999, 118_900: 117_999, 166_872: 165_999, 200_000: 199_999, 300_000: 299_999, 363_000: 362_999,
         364_000: 363_999, 470_000: 469_999, 471_000: 470_999, 1_000_000: 999_999, 5_000_000: 4_999_999,
         28_500_000: 28_499_999}
check("... every list price of this test rounds as worked out by hand", {p: P.store_price(p) for p in STORE}, STORE)

# THE PROFIT: what a unit brings at our store's rounded price after the 3% fee (owner, 2026-11-28: "Only fix the profit")
check("profit: a unit listed at 47,682 (the store shows 47,599) bought at 30,000 brings 0.97 x 47,599 - 30,000 = 16,171.03",
      r2(P.profit(47_682, 30_000)), 16_171.03)
check("... 2 units: twice", r2(P.profit(47_682, 30_000, 2)), 32_342.06)
check("... under the count at the unrounded price (0.97 x 47,682 - 30,000 = 16,251.54)",
      P.profit(47_682, 30_000) < 16_251.54, True)

# ---------------------------------------------------------------------------------------------------------------------
# STEP 1, THE FAIR: the lower of the sales median and the quote median over the kind's premium, NX too
S, NS, NQ = lg(100_000), 5, 100   # (sales median 100,000; 5 sales and 100 quotes: the blend's weight 5 / (5 + 0.05 x 100) = 0.5)
for k, (_, prem, *_rest) in TABLE.items():
    check(f"fair, {k}: quotes at 90,000 x {prem} against sales at 100,000: the quotes over the premium, 90,000, the lower",
          round(10 ** P.fair(k, S, NS, lg(90_000 * prem), NQ)), 90_000)
    check(f"... {k}: quotes at 150,000: the sales median, 100,000, the lower", round(10 ** P.fair(k, S, NS, lg(150_000), NQ)), 100_000)
check("NX buys on the lower, 99,000 / 1.10 = 90,000, and our store lists it at the blend, 100,000 ^ 0.5 x 90,000 ^ 0.5 = 94,868 "
      "(owner, 2026-12-15; OWNER_DECISIONS 250)",
      (round(10 ** P.fair("NX", S, NS, lg(99_000), NQ)), round(10 ** P.blend("NX", S, NS, lg(99_000), NQ)),
       P.store_fair({"group": "NX", "fair": 90_000, "blend": 94_868, "floor": 73_000})), (90_000, 94_868, 94_868))
check("... one side only: that side (no quotes: the sales median; no sales: the quotes over the premium), every kind",
      [(round(10 ** P.fair(k, S, NS, None, 0)), round(10 ** P.fair(k, None, 0, lg(90_000 * TABLE[k][1]), NQ))) for k in TABLE],
      [(100_000, 90_000)] * 6)
check("blend(): the same blend at another kind's premium (a scroll: 100,000 ^ 0.5 x (93,600 / 1.04) ^ 0.5 = 94,868)",
      round(10 ** P.blend("Scroll", S, NS, lg(93_600), NQ)), 94_868)

# THE CREDIBLE LOW: the cheapest other offer over our bargain line with another within 15% over it
check("bargain(): an offer at or under our buy level is no price to go by: cap x our list price whatever the minimum "
      "profit (a scroll at 50,000: 40,000, though we bid 28,499.03)",
      (r2(P.bargain("Scroll", 100_000)), r2(P.bargain("Scroll", 50_000)), r2(P.bid("Scroll", 50_000)),
       r2(P.bargain("Stars", 300_000)), P.bargain("Scroll", None)), (80_000.0, 40_000.0, 28_499.03, 240_000.0, 0.0))
check("... equipment: 0.80 x our list price x the chance it sells, the bid's cap line, where the minimum profit holds "
      "the bid under it too (OWNER_DECISIONS 223): at 1,000,000 chance 1/2 400,000 (the bid); at 300,000 240,000 (we bid "
      "210,999.03); at 100,000 chance 3/4 60,000 (we bid 16,999.03); at 60,000 48,000 (we never buy)",
      (r2(P.bargain("Equipment", 1_000_000, 0.5)), r2(P.bid("Equipment", 1_000_000, 0.5)), r2(P.bargain("Equipment", 300_000)),
       r2(P.bid("Equipment", 100_000, 0.75)), r2(P.bargain("Equipment", 100_000, 0.75)), r2(P.bid("Equipment", 60_000)),
       r2(P.bargain("Equipment", 60_000))),
      (400_000.0, 400_000.0, 240_000.0, 16_999.03, 60_000.0, 0.0, 48_000.0))
check("one line for every kind: cap x list price x the chance it sells (OWNER_DECISIONS 223, 224)",
      [r2(P.bargain(k, 1_000_000, 0.5)) for k in P.KINDS], [400_000.0] * len(P.KINDS))
check("no price read: never a buy", (P.why_not("Scroll", 100_000, 0), P.units({"group": "Scroll", "fair": 100_000, "kind": "stackable"}, 50, 0)[0]),
      ("no price read", 0))
check("credible_low: 100 with 115 exactly 15% over it; 116 is too far: none",
      (P.credible_low([100, 115], 0), P.credible_low([100, 116], 0)), (100, None))
check("... the bargains under our line are left out (Blue Sauna Robe: 5,000, 8,500, 9,000 under 54,191; 70,000 with 75,000)",
      P.credible_low([5_000, 8_500, 9_000, 70_000, 75_000], 54_191), 70_000)
check("... Dark Cleave, 2026-12-10: 1,799,999 with 2,005,000 11.4% over it",
      P.credible_low([2_200_000, 1_799_999, 2_005_000, 2_149_999], 1_592_127), 1_799_999)
check("... no pair within 15% (60,000 and 69,400), one offer, no offer: none",
      (P.credible_low([60_000, 69_400], 21_649), P.credible_low([5], None), P.credible_low([], 0)), (None, None, None))
check("... an offer exactly at the line is a bargain still", P.credible_low([100, 110, 120], 100), 110)

# STEP 2, THE LIST FAIR: the credible low when under fair; the blend when the credible low and the cheapest other offer
# are both over fair (never over the credible low); else fair. NX: fair as it is
CUT_KINDS = ("Scroll", "Use", "Etc", "Stars", "Equipment")
check("list_fair: a credible low under fair (90,000 under 100,000) is the list fair, every kind but NX",
      [P.list_fair(k, 100_000, 120_000, 90_000, 85_000) for k in CUT_KINDS], [90_000] * 5)
check("... the credible low (130,000) and the cheapest other offer (125,000) both over fair: the blend (120,000)",
      [P.list_fair(k, 100_000, 120_000, 130_000, 125_000) for k in CUT_KINDS], [120_000] * 5)
check("... a blend over the credible low: the credible low", P.list_fair("Scroll", 100_000, 140_000, 130_000, 125_000), 130_000)
check("... a cheaper offer under fair (95,000): no blend, fair", P.list_fair("Scroll", 100_000, 120_000, 130_000, 95_000), 100_000)
check("... no blend known, no credible low, no cheapest offer known: fair",
      (P.list_fair("Scroll", 100_000, None, 130_000, 125_000), P.list_fair("Scroll", 100_000, 120_000, None, None),
       P.list_fair("Scroll", 100_000, 120_000, 130_000, None), P.list_fair("Scroll", 100_000)), (100_000,) * 4)
check("... NX: fair, whatever other sellers offer",
      (P.list_fair("NX", 100_000, 120_000, 90_000, 85_000), P.list_fair("NX", 100_000, 120_000, 130_000, 125_000)),
      (100_000, 100_000))
check("row_list_fair: a feed row's \"list_fair\" when the server chose the blend, else its fair",
      (P.row_list_fair({"fair": 100_000, "list_fair": 120_000}), P.row_list_fair({"fair": 100_000}),
       P.row_list_fair({"fair": 100_000, "list_fair": None})), (120_000, 100_000, 100_000))

# STEP 3, THE LIST PRICE: the list fair, or 2.5% to 5% under it when another seller offered it for less in the last 60 minutes
cut = lambda k, lf, low: round(P.cut(k, lf, low)[0])   # noqa: E731
check("cut, step 1: no other offer read, or none under the list fair: the list fair",
      [cut("Scroll", 1_000_000, low) for low in (None, 1_000_000, 1_200_000)], [1_000_000] * 3)
check("cut, step 2: an offer under the list fair but less than 2.5% under (999,999; 975,000): 2.5% under, 975,000",
      [cut("Scroll", 1_000_000, low) for low in (999_999, 980_000, 975_000)], [975_000] * 3)
check("cut, step 3: an offer 2.5% to 5% under (960,000): at that offer", cut("Scroll", 1_000_000, 960_000), 960_000)
check("cut, step 4: an offer 5% or more under (950,000; 500,000; 1): 5% under and never lower, 950,000",
      [cut("Scroll", 1_000_000, low) for low in (950_000, 500_000, 1)], [950_000] * 3)
check("... the same four steps for a Use item, an Etc item, a star set and an equipment copy",
      [[cut(k, 1_000_000, low) for low in (None, 999_999, 960_000, 1)] for k in ("Use", "Etc", "Stars", "Equipment")],
      [[1_000_000, 975_000, 960_000, 950_000]] * 4)
check("... NX never: its list fair whatever another seller offers (85,524 with an offer at 65,000)",
      [cut("NX", 85_524, low) for low in (None, 84_999, 82_000, 65_000, 1)], [85_524] * 5)
check("... each step says what it did, and names the 60 minutes it read",
      [P.cut(k, lf, low)[1] for k, lf, low in (("Scroll", 1_000_000, None), ("Scroll", 1_000_000, 1_000_000),
                                               ("Scroll", 1_000_000, 999_999), ("Scroll", 1_000_000, 960_000),
                                               ("Scroll", 1_000_000, 1), ("NX", 85_524, 65_000), ("Use", 0, 5))],
      ["fair: no other offer read in the 60 minutes", "fair: no other offer under it",
       "2.5% under fair: another seller's offer under fair in the 60 minutes",
       "4.0% under fair: at another seller's offer in the 60 minutes",
       "5% under fair: another seller's offer 5% or more under fair in the 60 minutes",
       "fair: NX lists at fair, whatever another seller offers", "no fair"])
check("low_of: the server's lowest other offer of the last 60 minutes (its \"60\" number, not the \"30\" one); none: None",
      (P.low_of({"30": [5, 1], "60": [4, 2]}), P.low_of({"30": [5, 1], "60": None}), P.low_of({"30": [5, 1]}),
       P.low_of({}), P.low_of(None)), (4, None, None, None, None))
# (our store's own price, the blend and its timed cuts, OWNER_DECISIONS 227: tests/test_store_price.py)

# ---------------------------------------------------------------------------------------------------------------------
# STEP 4, THE BID. No curve: every kind's bid is the lower of cap x the list price (x the chance, equipment) and what
# leaves the kind's minimum profit after the 3% fee at the store's rounded price; 0 when nothing does


def rule(k, lp, chance=1.0):
    """The bid by the rule in words, on this test's own table and hand-rounded store prices."""
    return max(0.0, min(CAP[k] * lp * chance, 0.97 * STORE[lp] - MIN[k]))


LPS = (10_000, 20_000, 50_000, 100_000, 300_000, 1_000_000, 5_000_000)
for k in TABLE:
    check(f"the bid, {k}: the lower of {CAP[k]} x the list price and 0.97 x the store's price - {MIN[k]:,}, at list "
          "prices 10,000 to 5,000,000 (0 where nothing leaves the minimum profit)",
          [r2(P.bid(k, lp)) for lp in LPS], [r2(rule(k, lp)) for lp in LPS])
check("... in numbers, NX at 10,000 / 20,000 / 50,000 / 100,000: 0 (0.97 x 9,999 is under 10,000), 9,399.03, 38,499.03, "
      "80,000 (the cap)", [r2(P.bid("NX", lp)) for lp in (10_000, 20_000, 50_000, 100_000)], [0.0, 9_399.03, 38_499.03, 80_000.0])
check("... a scroll at 20,000 / 50,000 / 1,000,000: 0, 28,499.03, 800,000 (the cap); a Use and an Etc item the same",
      [[r2(P.bid(k, lp)) for lp in (20_000, 50_000, 1_000_000)] for k in ("Scroll", "Use", "Etc")],
      [[0.0, 28_499.03, 800_000.0]] * 3)
check("... a star or bullet set at 80,000 / 300,000 / 1,000,000: 0, 210,999.03, 800,000 (the cap)",
      [r2(P.bid("Stars", lp)) for lp in (80_000, 300_000, 1_000_000)], [0.0, 210_999.03, 800_000.0])
check("... an equipment copy sure to sell (chance 1) at 80,000 / 300,000 / 1,000,000: 0, 210,999.03, 800,000 (the cap)",
      [r2(P.bid("Equipment", lp)) for lp in (80_000, 300_000, 1_000_000)], [0.0, 210_999.03, 800_000.0])
check("no curve: once the cap decides, the bid is the same share of the list price at every list price (600,000 to "
      "100,000,000): 0.80, every kind",
      {k: sorted({round(P.bid(k, lp) / lp, 9) for lp in (600_000, 1_000_000, 3_000_000, 10_000_000, 100_000_000)}) for k in TABLE},
      {k: [CAP[k]] for k in TABLE})
check("no list price, or none over 0: bid 0, never a buy", [P.bid(k, lp) for k in ("NX", "Scroll", "Equipment") for lp in (0, None, -5)],
      [0.0] * 9)
# where each line decides (the list price where 0.97 x the store's price - the minimum crosses cap x the list price)
check("NX: under about 59,000 of list price the minimum profit decides (58,000: 46,259.03, under the cap's 46,400); from "
      "there the cap (59,000: 47,200; 60,000: 48,000)",
      [r2(P.bid("NX", lp)) for lp in (58_000, 59_000, 60_000)], [46_259.03, 47_200.0, 48_000.0])
check("Scroll, Use, Etc: under about 118,000 the minimum profit decides (117,000: 93,489.03, under the cap's 93,600); "
      "from there the cap (118,000: 94,400)",
      [[r2(P.bid(k, lp)) for lp in (117_000, 118_000)] for k in ("Scroll", "Use", "Etc")], [[93_489.03, 94_400.0]] * 3)
check("Stars: under about 471,000 the minimum profit decides (470,000: 375,899.03, under the cap's 376,000); from there "
      "the cap (471,000: 376,800)", [r2(P.bid("Stars", lp)) for lp in (470_000, 471_000)], [375_899.03, 376_800.0])
check("Equipment at chance 1, as Stars: under about 471,000 the minimum profit decides (470,000: 375,899.03, under the "
      "cap's 376,000); from there the cap (471,000: 376,800)",
      [r2(P.bid("Equipment", lp)) for lp in (470_000, 471_000)], [375_899.03, 376_800.0])
check("... the profit is counted at the store's rounded price: a scroll at 118,900 lists at 117,999, so the minimum "
      "profit still decides there (94,459.03, under the cap's 95,120)", r2(P.bid("Scroll", 118_900)), 94_459.03)
# the chance: an equipment copy's, on the cap line only
check("equipment x the chance it sells: 1,000,000 at chance 0.5: 0.80 x 1,000,000 x 0.5 = 400,000; 300,000 at chance 0.85: "
      "204,000 (under the profit line's 210,999.03)",
      (r2(P.bid("Equipment", 1_000_000, 0.5)), r2(P.bid("Equipment", 300_000, 0.85))), (400_000.0, 204_000.0))
check("... on the cap line only: at 200,000 the profit line (0.97 x 199,999 - 80,000 = 113,999.03) decides at chance 1 "
      "and at chance 0.9 alike; at chance 0.5 the cap line, 80,000",
      [r2(P.bid("Equipment", 200_000, c)) for c in (1.0, 0.9, 0.5)], [113_999.03, 113_999.03, 80_000.0])
check("... every kind x its chance (OWNER_DECISIONS 224): 1,000,000 at chance 0.5, 400,000 each",
      [r2(P.bid(k, 1_000_000, 0.5)) for k in ("NX", "Scroll", "Use", "Etc", "Stars")], [400_000.0] * 5)
# a new item: its list price cut first, both lines on the cut price
check("a new item: both lines on the list price x its share (NX 100,000 x 0.64 = 64,000: the cap's 51,200; a scroll "
      "100,000 x 0.31 = 31,000: 0.97 x 30,999 - 20,000 = 10,069.03)",
      (r2(P.bid("NX", 100_000, new=0.64)), r2(P.bid("Scroll", 100_000, new=0.31))), (51_200.0, 10_069.03))
# the old test's cases, on the one rule
check("a 166,872 scroll: the bid is the cap, 133,498 (as under the S-curve); at 133,497 a buy, a mesos over the bid not",
      (round(P.bid("Scroll", 166_872)), P.why_not("Scroll", 166_872, 133_497) is None, P.why_not("Scroll", 166_872, 133_498) is None),
      (133_498, True, False))
check("an NX piece at 35,030 (Tourist T; the store shows 34,999): the bid what leaves 10,000, 23,949.03 (the S-curve "
      "said 27,565 and the minimum profit then refused over 23,949); 6,000 a buy, 28,000 not",
      (r2(P.bid("NX", 35_030)), P.why_not("NX", 35_030, 6_000) is None, P.why_not("NX", 35_030, 28_000) is None),
      (23_949.03, True, False))
check("a 1,000,000 scroll: the bid the cap, 800,000; 800,100 is not a buy, 600,000 is",
      (r2(P.bid("Scroll", 1_000_000)), P.why_not("Scroll", 1_000_000, 800_100) is None, P.why_not("Scroll", 1_000_000, 600_000) is None),
      (800_000.0, False, True))
check("no fair floor: the minimum profit decides alone. A scroll at 9,999 or 10,000 can't bring 20,000 (free it would "
      "bring 0.97 x 9,999 = 9,699.03): bid 0",
      (P.bid("Scroll", 9_999), P.bid("Scroll", 10_000), r2(P.profit(10_000, 0))), (0.0, 0.0, 9_699.03))
check("... a star set at 40,000 can't bring 80,000 (free it would bring 38,799.03): bid 0",
      (P.bid("Stars", 40_000), r2(P.profit(40_000, 0))), (0.0, 38_799.03))
check("the minimum profit a unit by what the item is: a stat scroll (2040000) 20,000; a throwing-star set (Steely, "
      "2070005) and a bullet set (2330000) both 80,000 (bullets needed 20,000 until 2026-12-14); an NX item 10,000; an "
      "equipment copy 80,000",
      [P.KINDS[P.kind(trade_items.item_group(i, cat, cash))]["min_profit"]
       for i, cat, cash in ((2040000, "Use", 0), (2070005, "Use", 0), (2330000, "Use", 0), (5070000, "Cash", 1), (1002000, "Equip", 0))],
      [20_000, 80_000, 80_000, 10_000, 80_000])

# why_not: its three wordings (None: a buy)
check("why_not: a buy says nothing (an NX piece at exactly its bid, 80,000 of 100,000)", P.why_not("NX", 100_000, 80_000), None)
check("why_not, no list price", (P.why_not("Scroll", 0, 5), P.why_not("Scroll", None, 5)), ("no list price for it",) * 2)
check("why_not, over the cap (the chance named, every kind)", P.why_not("NX", 100_000, 80_001),
      "over the bid 80,000: 0.8 x our list price 100,000 x chance 1.00")
check("... an equipment copy's names its chance", P.why_not("Equipment", 1_000_000, 400_001, 0.5),
      "over the bid 400,000: 0.8 x our list price 1,000,000 x chance 0.50")
check("... a new item's names its cut", P.why_not("NX", 100_000, 60_000, new=0.64),
      "over the bid 51,200: 0.8 x our list price 64,000 x chance 1.00, a new item's list price cut 36%")
check("why_not, under the cap but short of the minimum profit", P.why_not("Scroll", 50_000, 30_000),
      "a unit brings 18,499 at our list price 49,999, under the 20,000 a unit of Scroll needs")
check("... a star or bullet set a mesos over what leaves 80,000", P.why_not("Stars", 300_000, 211_000),
      "a unit brings 79,999 at our list price 299,999, under the 80,000 a unit of Stars needs")
check("... a new item's names its cut too", P.why_not("Scroll", 100_000, 20_000, new=0.31),
      "a unit brings 10,069 at our list price 30,999, under the 20,000 a unit of Scroll needs, a new item's list price cut 69%")

# ---------------------------------------------------------------------------------------------------------------------
# A NEW ITEM'S SHARE of its list price: 1 - cut(h), cut(h) = a x 0.5^(h / h1) + b x 0.5^(h / h2) x (1 - (h / 120)^k), h the
# hours since its first sale; worked out by hand at 0, 6, 24 and 120 hours
NOW, H = 1_800_000_000_000, 3_600_000
share = lambda k, hours: round(P.new_share(k, NOW - hours * H, NOW), 4)   # noqa: E731
check("new_share, NX at 0 / 6 / 24 / 120 h: 36%, 14.8%, 5.7% off, then none",
      [share("NX", h) for h in (0, 6, 24, 120)], [0.64, 0.8516, 0.9434, 1.0])
check("new_share, Scroll at 0 / 6 / 24 / 120 h: 69%, 27.0%, 12.7% off, then none",
      [share("Scroll", h) for h in (0, 6, 24, 120)], [0.31, 0.7303, 0.873, 1.0])
check("new_share, Use at 0 / 6 / 24 / 120 h: 25%, 19.1%, 8.5% off, then none",
      [share("Use", h) for h in (0, 6, 24, 120)], [0.75, 0.8091, 0.9147, 1.0])
check("new_share, Etc at 0 / 6 / 24 / 120 h: 27%, 17.0%, 9.0% off, then none",
      [share("Etc", h) for h in (0, 6, 24, 120)], [0.73, 0.8297, 0.9103, 1.0])
check("new_share, Equipment at 0 / 6 / 24 / 120 h: 62%, 15.7%, 11.0% off, then none",
      [share("Equipment", h) for h in (0, 6, 24, 120)], [0.38, 0.8426, 0.89, 1.0])
check("new_share, Stars (throwing stars and bullets): no cut at any hour", [share("Stars", h) for h in (0, 6, 24, 120)], [1.0] * 4)
check("... an item that isn't new (no first sale known): no cut, every kind", [P.new_share(k, None, NOW) for k in TABLE], [1.0] * 6)
check("... long after 5 days: none; a first sale after now (a clock a little off): as at the first sale",
      (share("NX", 336), share("Scroll", 336), share("NX", -1), share("Equipment", -1)), (1.0, 1.0, 0.64, 0.38))
check("... just before 5 days: under 1% off, every kind with a cut",
      [0.99 < P.new_share(k, NOW - 119.9 * H, NOW) < 1.0 for k in ("NX", "Scroll", "Use", "Etc", "Equipment")], [True] * 5)
D0 = NOW - 20 * 24 * H   # (our data's first scan)
check("first_seen_new: an item first seen after our data's first 3 days is new, from that first sight",
      P.first_seen_new(D0 + 4 * 24 * H, D0), D0 + 4 * 24 * H)
check("... first seen while our data was starting (2 days in, or exactly 3): traded all along, not new",
      (P.first_seen_new(D0 + 2 * 24 * H, D0), P.first_seen_new(D0 + 3 * 24 * H, D0)), (None, None))
check("... no first sight, or no data start: not new", (P.first_seen_new(None, D0), P.first_seen_new(NOW, None)), (None, None))

# ---------------------------------------------------------------------------------------------------------------------
# STEP 5, THE BUY LINE: never over 0.90 x the lowest other offer of the last 60 minutes (OWNER_DECISIONS 308; 0.875 before)
check("over_line: 905 is over the line of an offer at 1,000 (900); 900 is at it, not over; no offer known: never refused",
      (P.over_line(905, 1_000), P.over_line(900, 1_000), P.over_line(905, None), P.over_line(905, 0)), (True, False, False, False))

# ---------------------------------------------------------------------------------------------------------------------
# THE BUY DECISION for an item, on its feed row: units(row, the offer's quantity, the price each) -> (units, why, numbers)
scroll = {"fair": 100_000, "group": "Scroll", "kind": "stackable", "n_sales": 9}   # (its bid 0.97 x 99,999 - 20,000 = 76,999.03)
piece = dict(scroll, group="NX", kind="NX piece")                                    # (its bid the cap, 80,000)
check("units: the whole offer of a stackable when one unit is a buy (7 scrolls at 70,000, or at 76,999: one unit brings "
      "just 20,000)", (P.units(scroll, 7, 70_000)[:2], P.units(scroll, 7, 76_999)[:2]), ((7, None), (7, None)))
check("... a mesos more a unit: none of it, by the minimum profit, however large the offer",
      (P.units(scroll, 7, 77_000)[:2], P.units(scroll, 500, 77_000)[0]),
      ((0, "a unit brings 19,999 at our list price 99,999, under the 20,000 a unit of Scroll needs"), 0))
check("... its numbers: the kind, the list price, the cut's step, a new item's share, the bid, sales_short",
      (sorted(P.units(scroll, 7, 70_000)[2]), P.units(scroll, 7, 70_000)[2]["kind"], P.units(scroll, 7, 70_000)[2]["list"],
       P.units(scroll, 7, 70_000)[2]["new"], r2(P.units(scroll, 7, 70_000)[2]["bid"]), P.units(scroll, 7, 70_000)[2]["sales_short"]),
      (["bid", "chance", "kind", "list", "new", "sales_short", "step"], "Scroll", 100_000, 1.0, 76_999.03, False))
check("... a Use and an Etc item the same: 5 at 76,999 all, 500 at 77,000 none",
      [(P.units(dict(scroll, group=g), 5, 76_999)[0], P.units(dict(scroll, group=g), 500, 77_000)[0]) for g in ("Use", "Etc")],
      [(5, 0)] * 2)
check("... one of a piece, whatever the offer's quantity (an NX piece at its bid, 80,000: 1 of 7); a mesos over: none",
      (P.units(piece, 7, 80_000)[:2], P.units(piece, 7, 80_001)[:2]),
      ((1, None), (0, "over the bid 80,000: 0.8 x our list price 100,000 x chance 1.00")))
check("... per unit: 3 scrolls at list 40,000 for 20,000 each bring 18,799.03 each (56,397.09 together): not a buy",
      (r2(P.profit(40_000, 20_000, 3)), P.units(dict(scroll, fair=40_000), 3, 20_000)[0]), (56_397.09, 0))
check("... a scroll at list 10,000 is never a buy, 1 unit or 1,000 (a unit can't bring 20,000)",
      (P.units(dict(scroll, fair=10_000), 1, 3_900)[0], P.units(dict(scroll, fair=10_000), 1_000, 3_900)[0],
       P.units(dict(scroll, fair=9_999), 50, 1)[0]), (0, 0, 0))
check("... an NX piece at list 40,000: 29,000 leaves under 10,000 (9,799.03), not a buy; 13,000 is, one piece of 5",
      (r2(P.profit(40_000, 29_000)), P.units(dict(piece, fair=40_000), 1, 29_000)[0], P.units(dict(piece, fair=40_000), 5, 29_000)[0],
       P.units(dict(piece, fair=40_000), 5, 13_000)[0]), (9_799.03, 0, 0, 1))
check("... the same piece a star set: 13,000 leaves under 80,000, not a buy",
      P.units(dict(piece, fair=40_000, group="Throwing Stars"), 1, 13_000)[0], 0)
for g in ("Throwing Stars", "Bullets"):
    sets = dict(piece, fair=300_000, group=g)
    check(f"a set of {g} at list 300,000: the bid 0.97 x 299,999 - 80,000 = 210,999.03; one set at 210,999, none a mesos "
          "over (80,000 a set, as equipment)",
          (P.units(sets, 3, 210_999)[2]["kind"], r2(P.units(sets, 3, 210_999)[2]["bid"]), P.units(sets, 3, 210_999)[0],
           P.units(sets, 3, 211_000)[:2]),
          ("Stars", 210_999.03, 1, (0, "a unit brings 79,999 at our list price 299,999, under the 80,000 a unit of Stars needs")))
check("a feed row without a group is NX: the cap 80,000 of 100,000, 10,000 a unit; the whole offer if it stacks",
      (P.units({"fair": 100_000, "kind": "stackable", "n_sales": 9}, 7, 80_000)[0],
       P.units({"fair": 100_000, "kind": "stackable", "n_sales": 9}, 7, 80_000)[2]["kind"]), (7, "NX"))
check("the row's list fair when the server chose the blend (120,000 on a fair of 100,000): the bid stays "
      "on the fair (OWNER_DECISIONS 220): 76,999.03, the minimum profit's at 100,000; the refusal names the fair",
      (P.units(dict(scroll, list_fair=120_000), 7, 76_999)[0], P.units(dict(scroll, list_fair=120_000), 7, 90_000)[2]["list"],
       r2(P.units(dict(scroll, list_fair=120_000), 7, 90_000)[2]["bid"]), P.units(dict(scroll, list_fair=120_000), 7, 77_000)[:2]),
      (7, 120_000, 76_999.03, (0, "a unit brings 19,999 at fair 99,999, under the 20,000 a unit of Scroll needs")))
check("... a list fair under the row's fair (a credible low, or the order's lower list price at the buyer): the bid on it",
      r2(P.units(dict(scroll, list_fair=90_000), 7, 1)[2]["bid"]), r2(P.bid("Scroll", 90_000)))
check("bid_on: the list price, never over fair; no fair or no list price: the list price as it is",
      (P.bid_on(120_000, 100_000), P.bid_on(90_000, 100_000), P.bid_on(120_000, None), P.bid_on(None, 100_000), P.bid_on(0, 5)),
      (100_000, 90_000, 120_000, None, 0))
# the sales needed: checked after the price ("sales_short": a buy by its price, waiting for sales)
short = dict(scroll, n_sales=4)
check("the sales needed: a buy by its price with 4 sales known is not bought yet, and says so (sales_short)",
      (P.units(short, 7, 1)[:2], P.units(short, 7, 1)[2]["sales_short"]),
      ((0, "fewer than 5 sales of the item known (4)"), True))
check("... the price is checked before the sales: over the bid with 4 sales, the price's reason, not sales_short",
      (P.units(short, 7, 78_000)[:2], P.units(short, 7, 78_000)[2]["sales_short"]),
      ((0, "a unit brings 18,999 at our list price 99,999, under the 20,000 a unit of Scroll needs"), False))
check("... 5 sales are enough, for an NX piece and a star set too; a row that doesn't say its sales is not held back",
      (P.units(dict(scroll, n_sales=5), 7, 1)[0], P.units(dict(piece, n_sales=5), 7, 1)[0], P.units(dict(piece, n_sales=4), 7, 1)[0],
       P.units(dict(piece, group="Bullets", fair=300_000, n_sales=4), 1, 1)[0],
       P.units({"fair": 100_000, "group": "Scroll", "kind": "stackable"}, 7, 1)[0]), (7, 1, 0, 0, 7))
# the cut list price, when the server knows another seller's lower offer of the last 60 minutes (low)
check("the cut list price: 7 scrolls at 74,000 are a buy at the list fair 100,000; with another seller's offer at 96,000 "
      "we would list at 96,000 (the bid 0.97 x 95,999 - 20,000 = 73,119.03): not a buy",
      (P.units(scroll, 7, 74_000)[0], P.units(scroll, 7, 74_000, low=96_000)[0], P.units(scroll, 7, 74_000, low=96_000)[2]["list"],
       r2(P.units(scroll, 7, 74_000, low=96_000)[2]["bid"]), P.units(scroll, 7, 74_000, low=96_000)[2]["step"]),
      (7, 0, 96_000, 73_119.03, "4.0% under fair: at another seller's offer in the 60 minutes"))
check("... an offer at 99,000: listed 2.5% under, 97,500 (the bid 0.97 x 97,499 - 20,000 = 74,574.03): 74,000 still a buy; "
      "an offer at 50,000: 5% under, 95,000 (the bid 72,149.03)",
      (round(P.units(scroll, 7, 74_000, low=99_000)[2]["list"]), r2(P.units(scroll, 7, 74_000, low=99_000)[2]["bid"]),
       P.units(scroll, 7, 74_000, low=99_000)[0], round(P.units(scroll, 7, 74_000, low=50_000)[2]["list"]),
       r2(P.units(scroll, 7, 74_000, low=50_000)[2]["bid"]), P.units(scroll, 7, 74_000, low=50_000)[0]),
      (97_500, 74_574.03, 7, 95_000, 72_149.03, 0))
check("... an offer over the list fair changes nothing", (P.units(scroll, 7, 74_000, low=120_000)[0],
                                                          P.units(scroll, 7, 74_000, low=120_000)[2]["list"]), (7, 100_000))
check("... NX is not cut: an NX piece at 78,000 with another seller's offer at 90,000 is still a buy, its list price 100,000",
      (P.units(piece, 1, 78_000, low=90_000)[0], P.units(piece, 1, 78_000, low=90_000)[2]["list"]), (1, 100_000))
# a new item's cut (the row's first_seen_ms, the item's first sale)
new = dict(scroll, first_seen_ms=NOW)
check("a new item's cut: a scroll at its first sale is bid on 31% of its list price (31,000: the bid 10,069.03): 30,000 "
      "not a buy, 10,069 all 7, a mesos over none",
      (round(P.units(new, 7, 30_000, at_ms=NOW)[2]["new"], 4), r2(P.units(new, 7, 30_000, at_ms=NOW)[2]["bid"]),
       P.units(new, 7, 30_000, at_ms=NOW)[0], P.units(new, 7, 10_069, at_ms=NOW)[0], P.units(new, 7, 10_070, at_ms=NOW)[0]),
      (0.31, 10_069.03, 0, 7, 0))
check("... its list price is not cut (what our store lists at: 100,000), and the reason names the cut",
      (P.units(new, 7, 30_000, at_ms=NOW)[2]["list"], P.units(new, 7, 30_000, at_ms=NOW)[1]),
      (100_000, "a unit brings 69 at our list price 30,999, under the 20,000 a unit of Scroll needs, a new item's list "
                "price cut 69%"))   # (the line that decides is said: the profit's 10,069 is under the cap's 24,800)
check("... 5 days on: no cut (70,000 a buy again); a new NX piece 36% off (the cap's 51,200); a new star set none",
      (P.units(new, 7, 70_000, at_ms=NOW + 120 * H)[0], r2(P.units(dict(piece, first_seen_ms=NOW), 1, 1, at_ms=NOW)[2]["bid"]),
       P.units(dict(piece, group="Throwing Stars", fair=300_000, first_seen_ms=NOW), 1, 1, at_ms=NOW)[2]["new"]),
      (7, 51_200.0, 1.0))
check("a row's chance (the Fair table's, OWNER_DECISIONS 224): the bid and the cap line x it; none: 1",
      (r2(P.units(dict(scroll, chance=0.9), 7, 1)[2]["bid"]), P.units(dict(scroll, chance=0.9), 7, 72_001)[1],
       P.units(dict(scroll, chance=0.9), 7, 72_000)[0], P.units(scroll, 7, 1)[2]["chance"]),
      (72_000.0, "over the bid 72,000: 0.8 x our list price 100,000 x chance 0.90", 7, 1.0))
check("row_price: the same numbers without the decision (kind, list, step, new, bid)",
      (sorted(P.row_price(scroll, 96_000, NOW)), P.row_price(scroll, 96_000, NOW)["list"], r2(P.row_price(scroll, 96_000, NOW)["bid"])),
      (["bid", "chance", "kind", "list", "new", "step"], 96_000, 73_119.03))

# ---------------------------------------------------------------------------------------------------------------------
# AN EQUIPMENT COPY (equip_feed.price / decide, on the table of identical copies): the same rule, its chance
# N x fair / (N x fair + bar), N the sales N + the quotes N / 20 (pricing.chance; pricing.CHANCE_BAR: OWNER_DECISIONS 226)
STATS = {"Weapon Attack": {"value": 7}, "Remaining Enhancements": {"value": 0}}
KEY = EF.key_of({"WATK": 7}, 0)
three = {"s": [[1_000_000, "a", "01"], [1_000_000, "b", "02"], [1_000_000, "c", "03"]], "a": []}   # (no sale times: N = 3)
tab = {"items": {"1": {KEY: three}}}
p = EF.price(three, "x", None)
C3 = 3e6 / (3e6 + P.CHANCE_BAR)
B3 = 0.80 * 1_000_000 * C3
check(f"an equipment copy with 3 identical sales at 1,000,000: list fair 1,000,000, chance 3M / (3M + {P.CHANCE_BAR:,}), bid "
      f"0.80 x 1,000,000 x {C3:.4f} = {B3:,.0f}", (round(p["sell"]), p["sell"] == p["fair"], r2(p["chance"]), r2(p["bid"])),
      (1_000_000, True, r2(C3), r2(B3)))
p2 = EF.decide(tab, 1, STATS, 1, "c", None)[2]   # (OWNER_DECISIONS 308: bought at 3/4 of the whole bid with 2; 2/3 by 302)
B2 = 0.80 * 1_000_000 * (2e6 / (2e6 + P.CHANCE_BAR))
check("... 2 identical sales by others (the third the offering seller's own): 3/4 of the bid on their N of 2 (OWNER_DECISIONS 308)",
      (EF.price(three, "c", None)["n"], r2(p2["bid_full"]), r2(p2["bid_now"]), EF.decide(tab, 1, STATS, math.floor(p2["bid_now"]), "c", None)[:2]),
      (2, r2(B2), r2(B2 * 3 / 4), (True, "the equipment rule buys it")))
check("... a mesos over its 3/4 not, in words",
      EF.decide(tab, 1, STATS, math.floor(p2["bid_now"]) + 1, "c", None)[1].split(" (sales")[0],
      f"over 3/4 of the bid with 2 identical sales: {p2['bid_now']:,.0f} (the whole bid {p2['bid_full']:,.0f} from 3)")
check("... none by others: never", EF.decide({"items": {"1": {KEY: {"s": three["s"][:1], "a": []}}}}, 1, STATS, 1, "a", None)[:2],
      (False, "no identical sale by other sellers"))
check("... at its bid a buy, a mesos over not, in why_not's words with the copy's N",
      (EF.decide(tab, 1, STATS, math.floor(B3), "x", None)[:2], EF.decide(tab, 1, STATS, math.floor(B3) + 1, "x", None)[:2]),
      ((True, "the equipment rule buys it"),
       (False, f"over the bid {B3:,.0f}: 0.8 x our list price 1,000,000 x chance {C3:.2f} (sales + quotes N 3.0, 3 identical sales)")))
B950 = 0.80 * 950_000 * C3
mid = round((B950 + B3) / 2)
d = EF.decide(tab, 1, STATS, mid, "x", None, low=900_000)
check(f"... the cut list price: an identical copy offered at 900,000 in the last 60 minutes: we would list at 950,000, the "
      f"bid 0.80 x 950,000 x {C3:.4f} = {B950:,.0f}: {mid:,} no longer a buy",
      (d[0], round(d[2]["list"]), r2(d[2]["bid_now"]), EF.decide(tab, 1, STATS, mid, "x", None)[0]), (False, 950_000, r2(B950), True))
d = EF.decide(tab, 1, STATS, 300_000, "x", None, now_ms=NOW, first_seen_ms=NOW)
B380 = P.bid("Equipment", 380_000, C3)
check(f"... a new item's copy at its first sale: bid on 38% of its list price, the lower of 0.80 x 380,000 x {C3:.4f} and "
      f"what leaves 80,000 (0.97 x 379,999 - 80,000): {B380:,.2f}",
      (d[0], round(d[2]["new"], 4), r2(d[2]["bid_now"]), EF.decide(tab, 1, STATS, math.floor(B380), "x", None, now_ms=NOW, first_seen_ms=NOW)[0]),
      (False, 0.38, r2(B380), True))
cheap = {"items": {"1": {KEY: {"s": [[110_000, "a", "01"], [110_000, "b", "02"], [110_000, "c", "03"]], "a": []}}}}
check(f"... a cheap copy (list 110,000): what leaves 80,000 decides, 0.97 x 109,999 - 80,000 = 26,699.03, under the cap "
      f"line's {0.80 * 110_000 * C3:,.0f}; 26,699 a buy, 30,000 not",
      (r2(EF.decide(cheap, 1, STATS, 26_699, "x", None)[2]["bid_now"]), EF.decide(cheap, 1, STATS, 26_699, "x", None)[0],
       EF.decide(cheap, 1, STATS, 30_000, "x", None)[1]),
      (26_699.03, True, "a unit brings 76,699 at our list price 109,999, under the 80,000 a unit of Equipment needs "
                        "(sales + quotes N 3.0, 3 identical sales)"))

# its list fair is exact to the mesos (10 ** log10(139,999) is a hair under 139,999: the store would round it a whole
# step down, and a copy offered exactly at the fair would read as over it)
exact = {"s": [[139_999, "a", "01", 0], [139_999, "b", "02", 0], [139_999, "c", "03", 0]], "a": [], "ns": 3.0, "nt": 0}
p = EF.price(exact, "x", None, now_ms=0)
check("... 3 identical sales at 139,999: the list fair 139,999 to the mesos, rounded 139,999 (not a step down, "
      "138,999), the bid what leaves 80,000, 0.97 x 139,999 - 80,000 = 55,799.03 (under 0.80 x 139,999 x the chance "
      "419,997 / 669,997 = 70,208.27; the chance's bar 250,000 since 2026-12-21, OWNER_DECISIONS 308)",
      (p["sell"], P.store_price(p["sell"]), r2(p["bid"])), (139_999, 139_999, 55_799.03))
p = EF.price(dict(exact, q=220_000, nq=30.0, nqt=0, cl=160_000, a=[[139_999, "y", "91"]]), "x", None, now_ms=0)
check("... a copy listed exactly at the fair is not an offer over it: no blend (the credible low 160,000 and the quotes "
      "are over it), the list fair stays 139,999", p["sell"], 139_999)
# the bargain line and the list fair settle in turns: a copy at or under 0.80 x the LIST fair x chance is a bargain, no
# offer to go by. 5 sales at 2,500,000, 50 quotes at 3,300,000 (/ 1.09 = 3,027,523): the formula's fair 2,500,000, the
# blend 2,500,000 ^ (2/3) x 3,027,523 ^ (1/3) = 2,664,746 (w = 5 / (5 + 0.05 x 50)), chance N = 5 + 50 / 20 = 7.5; the
# credible low 3,200,000
turns = {"s": [[2_500_000, k, f"{i:02d}", 0] for i, k in enumerate("abcde")], "ns": 5.0, "nt": 0, "q": 3_300_000, "nq": 50.0,
         "nqt": 0, "cl": 3_200_000}
CT = 7.5 * 2_500_000 / (7.5 * 2_500_000 + P.CHANCE_BAR)   # (on the formula's fair, 2,500,000)
LINE, LINE0 = 0.80 * 2_664_746 * CT, 0.80 * 2_500_000 * CT
UNDER = round((LINE + LINE0) / 2 / 1000) * 1000    # (between the two lines)
OVER = round(LINE / 1000) * 1000 + 100_000         # (over both, under the formula's fair)
p = EF.price(dict(turns, a=[[UNDER, "z", "90"], [3_250_000, "y", "91"]]), "x", None, now_ms=0)
check(f"... a copy at {UNDER:,} is under the line on the list fair (0.80 x 2,664,746 x {CT:.4f} = {LINE:,.0f}), though over "
      f"the line on the formula's fair ({LINE0:,.0f}): a bargain, so the cheapest copy to go by is the 3,250,000 one, over "
      "fair: the list fair the blend; the bid on the formula's fair (OWNER_DECISIONS 220), the line on the list fair as before",
      (round(p["sell"]), abs(p["line"] - LINE) < 2, round(p["line0"]), p["c1"], round(p["bid"])),
      (2_664_746, True, round(LINE0), UNDER, round(LINE0)))
p = EF.price(dict(turns, a=[[OVER, "z", "90"], [3_250_000, "y", "91"]]), "x", None, now_ms=0)
check(f"... a copy at {OVER:,} is over that line and under the formula's fair: an offer to go by, so no blend: the list "
      f"fair 2,500,000, the line and the bid 0.80 x 2,500,000 x {CT:.4f} = {LINE0:,.0f}",
      (round(p["sell"]), round(p["line"]), p["c1"], round(p["bid"])), (2_500_000, round(LINE0), OVER, round(LINE0)))

check("describe(): the rule in one line names each kind's cap and minimum profit, the fee, the buy line and its 60 minutes",
      [w for w in ("NX 0.8", "Stars 0.8", "Equipment 0.8", "NX 10,000", "Scroll 20,000", "Use 20,000", "Etc 20,000",
                   "Stars 80,000", "Equipment 80,000", "3% fee", "0.9 x the lowest other offer of the last 60 minutes")
       if w not in P.describe()], [])

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
