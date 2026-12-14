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
# no fair floor since 2026-12-13 (owner: "lets remove minimum fair floors rule"; OWNER_DECISIONS 201; 10,000 from
# 2026-11-26): the minimum profit a unit decides alone
check("a stackable at fair 9,999: a bid (0.66 x) like any, no floor; its units only when one brings MIN_PROFIT (none here)",
      (BR.is_buy(MF, True, 9_999, 1, 4e6), round(BR.limit_price(MF, True, 9_999, 4e6)), BR.units_trigger(MF, True, 50, 9_999, 1, 4e6),
       BR.is_buy(MF, True, 10_000, 3_900, 4e6), round(BR.limit_price(MF, True, 10_000, 4e6))),
      (True, 6_576, 0, True, 6_577))
check("... a non-stackable under it is this rule's as before", BR.is_buy(MF, False, 9_999, 4_000, 4e6), True)

# the expected profit logged with a buy and sent with an order: at our store's real list price (fair since 2026-12-07, rounded
# down to 3 leading digits then 9s), after the 3% fee (owner, 2026-11-28: "Only fix the profit"; it was counted at fair)
check("list_profit: 47,682 fair (lists 47,599) bought at 30,000", round(BR.list_profit(47_682, 30_000), 2),
      round(0.97 * 47_599 - 30_000, 2))
check("... 2 units: twice", round(BR.list_profit(47_682, 30_000, 2), 2), round(2 * (0.97 * 47_599 - 30_000), 2))
check("... under the old count at fair (0.97 x fair - price)", BR.list_profit(47_682, 30_000) < 0.97 * 47_682 - 30_000, True)

# An offer is a buy only when ONE UNIT bought brings its kind's minimum at our list (owner, 2026-12-03: "ok add the 15k
# scroll minimum", then "no i want it for all items"; OWNER_DECISIONS 81, 95, 161, 162; per unit by kind since 2026-12-10
# ~17:00, decision 163: "minimum profit needed per trip (by trip i mean per unit, so for stackable 1 unit is 1) ... 25k
# for NX, 50k for Scrolls and ETC and all others, 100k+ for Equipments and Stars"): by list_profit, so it follows LIST_AT
M = BR.MIN_PROFIT
check("MIN_PROFIT 20,000, MIN_PROFIT_NX 10,000, MIN_PROFIT_TOP 80,000 (equipment, star sets; bullets and scrolls the 20,000; "
      "owner, 2026-12-13, decision 201: \"10k, 20k, 40k nx, scrolls/etc/others, equips\"; 2026-12-14, decision 208: "
      "\"have it raised to 80k min profit\")",
      (M, BR.MIN_PROFIT_NX, BR.MIN_PROFIT_TOP, BR.min_profit(), BR.min_profit(nx=True), BR.min_profit(equip=True),
       BR.min_profit(item_id=2070005), BR.min_profit(item_id=2330000), BR.min_profit(item_id=2040000)),
      (20_000, 10_000, 80_000, 20_000, 10_000, 80_000, 80_000, 20_000, 20_000))
F, P = 100_000, 40_000   # (a scroll at fair 100,000 bought at 40,000: one unit brings ~57k, a buy)
one = BR.list_profit(F, P)
check("one unit bringing MIN_PROFIT+ at our list: a buy, all its units", (one >= M, BR.units_trigger(MF, True, 3, F, P, 4e6)),
      (True, 3))
check("... per unit: 3 units bringing ~18,800 each (~56k together) not a buy (owner, 2026-12-10: \"Per Unit\")",
      (BR.list_profit(40_000, 20_000, 3) > M, BR.lot_pays(True, 40_000, 20_000, 3), BR.units_trigger(MF, True, 3, 40_000, 20_000, 4e6)),
      (True, False, 0))
F2 = 10_000
check("... a stackable at fair 10,000: under its bid but one unit brings under MIN_PROFIT, so never a buy, 1 unit or 1,000",
      (BR.is_buy(MF, True, F2, 3_900, 4e6), BR.units_trigger(MF, True, 1, F2, 3_900, 4e6),
       BR.units_trigger(MF, True, 1_000, F2, 3_900, 4e6)), (True, 0, 0))
check("... lot_pays: no units known counts as one", BR.lot_pays(True, F, P, 0) == BR.lot_pays(True, F, P, 1), True)
_pm = int(BR.list_profit(F, 0) - M)   # (one unit bought at this price brings MIN_PROFIT or a little more)
check("... at MIN_PROFIT: a buy; a mesos under: not", (BR.lot_pays(True, F, _pm, 1), BR.lot_pays(True, F, _pm + 1, 1)),
      (True, False))
check("... an NX piece under the S-curve's bid but bringing under MIN_PROFIT_NX: not a buy; one bringing more (at 13,000): 1",
      (BR.is_buy(MF, False, 40_000, 29_000, 4e6), BR.list_profit(40_000, 29_000) < BR.MIN_PROFIT_NX,
       BR.units_trigger(MF, False, 1, 40_000, 29_000, 4e6, nx=True), BR.units_trigger(MF, False, 1, 40_000, 13_000, 4e6, nx=True)),
      (True, True, 0, 1))
check("... the same piece a star set (Steely's id): 13,000 brings under MIN_PROFIT_TOP, not a buy; at 0 (~38k) still not",
      (BR.units_trigger(MF, False, 1, 40_000, 13_000, 4e6, item_id=2070005), BR.lot_pays(False, 40_000, 0, item_id=2070005)),
      (0, False))
check("... is_nx: an NX piece of group NX or Pet, an NX stackable (Megaphones); not a star set, not another stackable; "
      "a feed without groups: NX",
      (BR.is_nx({"kind": "NX piece", "group": "NX"}), BR.is_nx({"kind": "NX piece", "group": "Use"}),
       BR.is_nx({"kind": "NX piece"}), BR.is_nx({"kind": "stackable", "group": "Scroll"}),
       BR.is_nx({"kind": "NX piece", "group": "Pet"}), BR.is_nx({"kind": "stackable", "group": "NX"}),
       BR.is_nx({"kind": "NX piece", "group": "Throwing Stars"}), BR.is_nx({"kind": "stackable"})),
      (True, False, True, False, True, True, False, False))
import trade_items  # noqa: E402
_etc = 2100010   # (Black Sack: Mano, an Etc-curve item: trade_items.is_etc)
check("... an Etc item of the owner's the same: one unit at MIN_PROFIT a buy, a mesos under not, whatever the lot",
      (BR.lot_pays(True, F, _pm, 5, _etc), BR.lot_pays(True, F, _pm + 1, 500, _etc)), (True, False))
check("... a piece's lot is its one unit, whatever the offer's quantity",
      (BR.lot_pays(False, 40_000, 29_000, 5), BR.lot_pays(False, 40_000, 29_000, 1)), (False, False))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
