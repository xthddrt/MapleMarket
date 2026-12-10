"""The live buy rule since 2026-11-19, the S-curve (owner: "adjust the live buyers logic to this S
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
    lo, top, mid, g = (0.4656, 0.9472, 14423, 1.1202) if st else (0.7869, 1.2, 337403, 8.0)
    return min(0.80, lo + (top - lo) / (1 + (mid / F) ** g))


MF = dict(BR.SAVED)
check("s_share = the formula, both kinds, 1k .. 10m",
      all(abs(BR.s_share(st, F) - share(st, F)) < 1e-12 for st in (True, False) for F in (1e3, 1e4, 3e4, 1e5, 1e6, 1e7)), True)
check("bid / fair at 10k, 100k, 1m: stackable, non-stackable",
      ([round(BR.s_share(True, F), 2) for F in (1e4, 1e5, 1e6)], [round(BR.s_share(False, F), 2) for F in (1e4, 1e5, 1e6)]),
      ([0.66, 0.8, 0.8], [0.79, 0.79, 0.8]))
lim = BR.limit_price(MF, True, 166_872, 4e6)
check("limit_price is the S-curve bid (a 166,872-fair scroll: the cap, 133,498)", round(lim), 133_498)
check("is_buy: at the bid yes, a mesos over no (stackable)",
      (BR.is_buy(MF, True, 166_872, int(lim), 4e6), BR.is_buy(MF, True, 166_872, int(lim) + 1, 4e6)), (True, False))
nl = BR.limit_price(MF, False, 35_030, 4e6)
check("non-stackable (Tourist T, fair 35,030): bid 27,565; 6,000 a buy, 28,000 not",
      (round(nl), BR.is_buy(MF, False, 35_030, 6_000, 4e6), BR.is_buy(MF, False, 35_030, 28_000, 4e6)), (27_565, True, False))
check("the old triggers are off under it: 0.60 x fair and -10 sd don't buy above the bid (a 1m scroll, bid the cap, 800,000)",
      (BR.is_buy(MF, True, 1_000_000, 800_100, 4e6, 0.001), BR.is_buy(MF, True, 1_000_000, 600_000, 4e6)), (False, True))
check("units_trigger: a scroll stack whole, an NX piece 1, over the bid 0",
      (BR.units_trigger(MF, True, 7, 166_872, 500, 4e6), BR.units_trigger(MF, False, 3, 35_030, 6_000, 4e6, nx=True),
       BR.units_trigger(MF, True, 7, 166_872, 200_000, 4e6)), (7, 1, 0))
check("no fair, no price: never a buy", (BR.is_buy(MF, True, 0, 1, 4e6), BR.is_buy(MF, True, 10_000, 0, 4e6),
                                         BR.limit_price(MF, True, 0, 4e6)), (False, False, 0.0))
# a stackable under 10,000 fair is never a buy (owner, 2026-11-26: "for stackables the minimum is 10k"); a piece's
# minimum is the buyer's own check (buyer.PIECE_MIN_FAIR), not this rule's
check("a stackable at fair 9,999: never a buy, no bid, no units; at 10,000 its bid again (0.66 x)",
      (BR.is_buy(MF, True, 9_999, 1, 4e6), BR.limit_price(MF, True, 9_999, 4e6), BR.units_trigger(MF, True, 50, 9_999, 1, 4e6),
       BR.is_buy(MF, True, 10_000, 3_900, 4e6), round(BR.limit_price(MF, True, 10_000, 4e6)), BR.units_trigger(MF, True, 50, 10_000, 3_900, 4e6)),
      (False, 0.0, 0, True, 6_577, 50))
check("... a non-stackable under it is this rule's as before", BR.is_buy(MF, False, 9_999, 4_000, 4e6), True)

# the expected profit logged with a buy and sent with an order: at our store's real list price (fair since 2026-12-07, rounded
# down to 3 leading digits then 9s), after the 3% fee (owner, 2026-11-28: "Only fix the profit"; it was counted at fair)
check("list_profit: 47,682 fair (lists 47,599) bought at 30,000", round(BR.list_profit(47_682, 30_000), 2),
      round(0.97 * 47_599 - 30_000, 2))
check("... 2 units: twice", round(BR.list_profit(47_682, 30_000, 2), 2), round(2 * (0.97 * 47_599 - 30_000), 2))
check("... under the old count at fair (0.97 x fair - price)", BR.list_profit(47_682, 30_000) < 0.97 * 47_682 - 30_000, True)

# An offer is a buy only when the units bought bring MIN_PROFIT or more at our list, every kind (owner, 2026-12-03: "ok
# add the 15k scroll minimum", then "no i want it for all items"; OWNER_DECISIONS 81; 10,000 since 2026-12-07, "lets
# implement rule C ... 10k min-profit", decision 95; 15,000 since 2026-12-10, decision 161; for now 50,000 for every kind
# but NX, an NX piece 15,000, decision 162): by list_profit, so it follows LIST_AT
M = BR.MIN_PROFIT
check("MIN_PROFIT 50,000, MIN_PROFIT_NX 15,000 for now (owner, 2026-12-10: \"a temporary thing min 50k profit to go on buy "
      "trip\", \"only exception to this is nx. nx is still min 15k\")",
      (M, BR.MIN_PROFIT_NX, BR.min_profit(), BR.min_profit(nx=True)), (50_000, 15_000, 50_000, 15_000))
F, P = 100_000, 40_000   # (a scroll at fair 100,000 bought at 40,000: one unit brings ~57k, a buy)
one = BR.list_profit(F, P)
check("lot minimum: one unit bringing MIN_PROFIT+ at our list: a buy, all its units", (one >= M, BR.units_trigger(MF, True, 3, F, P, 4e6)),
      (True, 3))
F2 = 10_000
_k = int(M // (F2 * BR.LIST_AT * 0.97)) + 1   # (k units of a fair-10,000 stackable can't bring MIN_PROFIT even free; k + 1 can)
p_hi = int(F2 * BR.LIST_AT * 0.97 - M / _k) + 50   # (k units bring a little under MIN_PROFIT; k + 1 bring more)
check(f"... a stackable at fair 10,000: {_k} units bringing under MIN_PROFIT not a buy, {_k + 1} units of the same price are",
      (BR.is_buy(MF, True, F2, p_hi, 4e6), BR.list_profit(F2, p_hi, _k) < M <= BR.list_profit(F2, p_hi, _k + 1),
       BR.units_trigger(MF, True, _k, F2, p_hi, 4e6), BR.units_trigger(MF, True, _k + 1, F2, p_hi, 4e6)), (True, True, 0, _k + 1))
check("... lot_pays: no units known counts as one",
      BR.lot_pays(True, F2, p_hi, 0) == BR.lot_pays(True, F2, p_hi, 1), True)
_pm = int(BR.list_profit(F, 0) - M)   # (one unit bought at this price brings MIN_PROFIT or a little more)
check("... at MIN_PROFIT: a buy; a mesos under: not", (BR.lot_pays(True, F, _pm, 1), BR.lot_pays(True, F, _pm + 1, 1)),
      (True, False))
check("... an NX piece under the S-curve's bid but bringing under MIN_PROFIT_NX: not a buy; one bringing more (at 23,000): 1",
      (BR.is_buy(MF, False, 40_000, 29_000, 4e6), BR.list_profit(40_000, 29_000) < BR.MIN_PROFIT_NX,
       BR.units_trigger(MF, False, 1, 40_000, 29_000, 4e6, nx=True), BR.units_trigger(MF, False, 1, 40_000, 23_000, 4e6, nx=True)),
      (True, True, 0, 1))
check("... the same piece not NX (a star set): 23,000 brings under MIN_PROFIT, not a buy; at 0 (~38k) still not",
      (BR.units_trigger(MF, False, 1, 40_000, 23_000, 4e6), BR.lot_pays(False, 40_000, 0)), (0, False))
check("... is_nx: an NX piece of group NX only (stars and bullets are NX pieces of another group); a feed without groups: NX",
      (BR.is_nx({"kind": "NX piece", "group": "NX"}), BR.is_nx({"kind": "NX piece", "group": "Use"}),
       BR.is_nx({"kind": "NX piece"}), BR.is_nx({"kind": "stackable", "group": "Scroll"})), (True, False, True, False))
import trade_items  # noqa: E402
_etc = 2100010   # (Black Sack: Mano, an Etc-curve item: trade_items.is_etc)
check("... an Etc item of the owner's the same: its lot under MIN_PROFIT not a buy, one unit more is",
      (BR.lot_pays(True, F2, p_hi, _k, _etc), BR.lot_pays(True, F2, p_hi, _k + 1, _etc)), (False, True))
check("... a piece's lot is its one unit, whatever the offer's quantity",
      (BR.lot_pays(False, 40_000, 29_000, 5), BR.lot_pays(False, 40_000, 29_000, 1)), (False, False))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
