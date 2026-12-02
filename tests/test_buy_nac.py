"""The live buy rule since 2026-12-01, N / (N + A) - C (buy_rule.USE_NAC; owner: "Yes, build it", the agreed approach of
research/equip_scrolled/assess_2026-11-30_scurve/FINAL_APPROACH.md): a lot of u units at p each is a buy when
u x (0.80 x fair x N / (N + A) - p) >= C, A and C per kind, C per setup (one account or two). No game, no network.
Prints each case and ends with "FAILURES: n".

    .venv/bin/python tests/test_buy_nac.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import buy_rule as BR  # noqa: E402
import equip_feed as EF  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


SCROLL, NX, ETC = 2040001, 1112215, 4130000
check("the numbers agreed (FINAL_APPROACH.md): A, C one account and two, cap 0.80, N's half-life 4 days",
      (BR.RULE_A, BR.RULE_C, BR.RULE_CAP, BR.RULE_HALF_D, BR.ACCOUNTS, BR.USE_NAC, BR.USE_S_CURVE),
      ({"scroll": 30, "nx": 4, "etc": 0, "equip": 5},
       {1: {"scroll": 6_000, "nx": 2_000, "etc": 4_000, "equip": 8_000}, 2: {"scroll": 4_000, "nx": 250, "etc": 1_000, "equip": 4_000}},
       0.80, 4.0, 1, True, False))
check("kinds: a stat scroll, an NX piece, the owner's Etc item",
      (BR.rule_kind(True, SCROLL), BR.rule_kind(False, NX), BR.rule_kind(True, ETC)), ("scroll", "nx", "etc"))
# a scroll at fair 100,000 with N 30: 0.80 x 100,000 x 30 / 60 = 40,000 a unit
check("a scroll lot: one unit at 33,000 clears 7,000 >= 6,000: a buy; at 35,000 clears 5,000: no; two at 35,000: 10,000: a buy",
      (BR.lot_buy("scroll", 100_000, 30, 1, 33_000), BR.lot_buy("scroll", 100_000, 30, 1, 35_000),
       BR.lot_buy("scroll", 100_000, 30, 2, 35_000)), (True, False, True))
check("limit_price: the highest price each for the lot (one unit: 40,000 - 6,000; ten: 40,000 - 600)",
      (BR.limit_price(None, True, 100_000, 0, item_id=SCROLL, n=30), BR.limit_price(None, True, 100_000, 0, item_id=SCROLL, n=30, units=10)),
      (34_000.0, 39_400.0))
check("units_trigger: the whole stack when the whole lot is a buy; an NX piece one",
      (BR.units_trigger(None, True, 10, 100_000, 39_000, 0, item_id=SCROLL, n=30),
       BR.units_trigger(None, True, 10, 100_000, 39_500, 0, item_id=SCROLL, n=30),
       BR.units_trigger(None, False, 5, 100_000, 60_000, 0, item_id=NX, n=30)), (10, 0, 1))
check("thin items bid less: N 3 against N 300 (scroll, fair 100,000, one unit)",
      (round(BR.rule_bid("scroll", 100_000, 3)), round(BR.rule_bid("scroll", 100_000, 300))), (1_273, 66_727))
check("the Etc items: A 0, so 0.80 x fair whatever N; C 4,000", (BR.rule_bid("etc", 50_000, 0), BR.rule_bid("etc", 50_000, 999)),
      (36_000.0, 36_000.0))
check("never over 0.80 x fair, and no N (an older feed): no buy",
      (BR.lot_buy("nx", 100_000, 1e9, 1, 80_001), BR.lot_buy("nx", 100_000, None, 1, 1), BR.limit_price(None, False, 100_000, 0, item_id=NX)),
      (False, False, 0.0))
check("two accounts: the lower C set (a scroll unit at 35,000 with N 30 clears 5,000 >= 4,000)",
      BR.lot_buy("scroll", 100_000, 30, 1, 35_000, accounts=2), True)
check("no least fair: a stackable at fair 9,999, 100 units at 1, is a buy (it clears C)",
      BR.units_trigger(None, True, 100, 9_999, 1, 0, item_id=SCROLL, n=300), 100)
check("the sale hours (the store's slot choice): c x N^-b, N under 1 as 1",
      (round(BR.sale_hours("scroll", 0), 2), round(BR.sale_hours("nx", 1), 2), round(BR.sale_hours("equip", 100), 2)),
      (26.33, 4.65, round(17.85 * 100 ** -0.479, 2)))
# equipment: the same rule on the copy's champion fair (equip_feed.price)
D = 86_400_000
g = {"s": [[200_000, "a", "01", 9 * D], [200_000, "b", "02", 9 * D], [200_000, "c", "03", 9 * D]], "a": []}
p = EF.price(g, None, None, now_ms=10 * D)
n = 3 * 0.5 ** (1 / 4)
check("equipment: bid = 0.80 x fair x N / (N + 5) - 8,000, N the identical sales' weights",
      (round(p["fair"]), round(p["N"], 6), round(p["bid"], 2)), (200_000, round(n, 6), round(0.8 * 200_000 * n / (n + 5) - 8_000, 2)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got!r} want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
