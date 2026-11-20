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
    lo, mid, g = (0.25, 20000, 0.93) if st else (0.50, 78800, 0.67)
    return lo + (0.75 - lo) / (1 + (mid / F) ** g)


MF = dict(BR.SAVED)
check("the S-curve is the live rule", BR.USE_S_CURVE, True)
check("its numbers are the Deviation tab's fit of 2026-11-19",
      (BR.S_CEILING, BR.S_CURVE[True], BR.S_CURVE[False]), (0.75, (0.25, 20_000, 0.93), (0.50, 78_800, 0.67)))
check("s_share = the formula, both kinds, 1k .. 10m",
      all(abs(BR.s_share(st, F) - share(st, F)) < 1e-12 for st in (True, False) for F in (1e3, 1e4, 3e4, 1e5, 1e6, 1e7)), True)
check("bid / fair at 10k, 100k, 1m: stackable, non-stackable",
      ([round(BR.s_share(True, F), 2) for F in (1e4, 1e5, 1e6)], [round(BR.s_share(False, F), 2) for F in (1e4, 1e5, 1e6)]),
      ([0.42, 0.66, 0.74], [0.55, 0.63, 0.71]))
lim = BR.limit_price(MF, True, 166_872, 4e6)
check("limit_price is the S-curve bid (a 166,872-fair scroll: 114,969, the page's)", round(lim), 114_969)
check("is_buy: at the bid yes, a mesos over no (stackable)",
      (BR.is_buy(MF, True, 166_872, int(lim), 4e6), BR.is_buy(MF, True, 166_872, int(lim) + 1, 4e6)), (True, False))
nl = BR.limit_price(MF, False, 35_030, 4e6)
check("non-stackable (Tourist T, fair 35,030): bid 20,733; 6,000 a buy, 21,000 not",
      (round(nl), BR.is_buy(MF, False, 35_030, 6_000, 4e6), BR.is_buy(MF, False, 35_030, 21_000, 4e6)), (20_733, True, False))
check("the old triggers are off under it: 0.60 x fair and -10 sd don't buy above the bid (a 1m scroll, bid 0.74)",
      (BR.is_buy(MF, True, 1_000_000, 745_000, 4e6, 0.001), BR.is_buy(MF, True, 1_000_000, 600_000, 4e6)), (False, True))
check("units_trigger: a scroll stack whole, an NX piece 1, over the bid 0",
      (BR.units_trigger(MF, True, 7, 166_872, 500, 4e6), BR.units_trigger(MF, False, 3, 35_030, 6_000, 4e6),
       BR.units_trigger(MF, True, 7, 166_872, 200_000, 4e6)), (7, 1, 0))
check("no fair, no price: never a buy", (BR.is_buy(MF, True, 0, 1, 4e6), BR.is_buy(MF, True, 10_000, 0, 4e6),
                                         BR.limit_price(MF, True, 0, 4e6)), (False, False, 0.0))
check("describe() says the S-curve", BR.describe(MF, 4e6).startswith("S-curve: "), True)

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
