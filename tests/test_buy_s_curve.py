"""The live buy rule since 2026-11-19, the S-curve (buy_rule.USE_S_CURVE; owner: "adjust the live buyers logic to this S
curve trigger exactly"; OWNER_DECISIONS 56): a unit is a buy at or under fair x (floor + (ceiling - floor) / (1 +
(half-way / fair)^steepness)), per kind, the Deviation tab's numbers; and its use in buyer.on_page. No game, no network.
Prints each case and ends with "FAILURES: n"."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import buy_rule as BR  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


def share(st, F):   # (the formula written out again, from the Deviation tab's page: review/deviation.html BUILTIN)
    lo, mid, g = (0.20, 12600, 1.50) if st else (0.50, 147000, 2.37)
    return lo + (0.80 - lo) / (1 + (mid / F) ** g)


MF = dict(BR.SAVED)
check("the S-curve is the live rule", BR.USE_S_CURVE, True)
check("its numbers are the 1.5% refit of 2026-11-27 (ceiling 0.80, cutoffs 2,500 / 100,000)",
      (BR.S_CEILING, BR.S_CURVE[True], BR.S_CURVE[False]), (0.80, (0.20, 12_600, 1.50), (0.50, 147_000, 2.37)))
check("s_share = the formula, both kinds, 1k .. 10m",
      all(abs(BR.s_share(st, F) - share(st, F)) < 1e-12 for st in (True, False) for F in (1e3, 1e4, 3e4, 1e5, 1e6, 1e7)), True)
check("bid / fair at 10k, 100k, 1m: stackable, non-stackable",
      ([round(BR.s_share(True, F), 2) for F in (1e4, 1e5, 1e6)], [round(BR.s_share(False, F), 2) for F in (1e4, 1e5, 1e6)]),
      ([0.45, 0.77, 0.80], [0.50, 0.59, 0.80]))
lim = BR.limit_price(MF, True, 166_872, 4e6)
check("limit_price is the S-curve bid (a 166,872-fair scroll: 131,462)", round(lim), 131_462)
check("is_buy: at the bid yes, a mesos over no (stackable)",
      (BR.is_buy(MF, True, 166_872, int(lim), 4e6), BR.is_buy(MF, True, 166_872, int(lim) + 1, 4e6)), (True, False))
nl = BR.limit_price(MF, False, 35_030, 4e6)
check("non-stackable (Tourist T, fair 35,030): bid 17,855; 6,000 a buy, 21,000 not",
      (round(nl), BR.is_buy(MF, False, 35_030, 6_000, 4e6), BR.is_buy(MF, False, 35_030, 21_000, 4e6)), (17_855, True, False))
check("the old triggers are off under it: 0.60 x fair and -10 sd don't buy above the bid (a 1m scroll, bid 0.80)",
      (BR.is_buy(MF, True, 1_000_000, 800_000, 4e6, 0.001), BR.is_buy(MF, True, 1_000_000, 600_000, 4e6)), (False, True))
check("units_trigger: a scroll stack whole, an NX piece 1, over the bid 0",
      (BR.units_trigger(MF, True, 7, 166_872, 500, 4e6), BR.units_trigger(MF, False, 3, 35_030, 6_000, 4e6),
       BR.units_trigger(MF, True, 7, 166_872, 200_000, 4e6)), (7, 1, 0))
check("no fair, no price: never a buy", (BR.is_buy(MF, True, 0, 1, 4e6), BR.is_buy(MF, True, 10_000, 0, 4e6),
                                         BR.limit_price(MF, True, 0, 4e6)), (False, False, 0.0))
# a stackable under 10,000 fair is never a buy (owner, 2026-11-26: "for stackables the minimum is 10k"); a piece's
# minimum is the buyer's own check (buyer.PIECE_MIN_FAIR), not this rule's
check("a stackable at fair 9,999: never a buy, no bid, no units; at 10,000 its bid again (0.45 x)",
      (BR.is_buy(MF, True, 9_999, 1, 4e6), BR.limit_price(MF, True, 9_999, 4e6), BR.units_trigger(MF, True, 50, 9_999, 1, 4e6),
       BR.is_buy(MF, True, 10_000, 3_900, 4e6), round(BR.limit_price(MF, True, 10_000, 4e6)), BR.units_trigger(MF, True, 50, 10_000, 3_900, 4e6)),
      (False, 0.0, 0, True, 4_485, 50))
check("... a non-stackable under it is this rule's as before", BR.is_buy(MF, False, 9_999, 4_000, 4e6), True)
check("describe() says the S-curve", BR.describe(MF, 4e6).startswith("S-curve: "), True)

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
