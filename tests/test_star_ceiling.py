"""Throwing stars are bought only at 40% off fair or more, for now (owner, 2026-12-08: "for now put a block on buying
stars unless its discount is half what is needed so atleast 40% off from fair"; OWNER_DECISIONS 106): buy_rule.STAR_CEILING
in s_share, so the trigger, the limit and the trader's own check of an order (buyer.order_units) all hold it; every
other kind keeps the 0.80 cap. No game, no network. Prints each case and ends with "FAILURES: n"."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import buy_rule as BR  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


MF = dict(BR.SAVED)
STEELY, TOBI, KUMBI, MOKBI, ICICLE, WOODEN = 2070005, 2070004, 2070003, 2070002, 2070010, 2070009
BULLET, NX_HAT, SCROLL = 2330000, 1002000, 2040804
check("the cap for stars is 0.60 x fair, every other kind's stays 0.80", (BR.STAR_CEILING, BR.S_CEILING), (0.60, 0.80))
check("a star is an id 207xxxx: every star set; not a bullet, an NX piece, a scroll, no id, a bad id",
      ([BR.is_star(i) for i in (STEELY, TOBI, KUMBI, MOKBI, ICICLE, WOODEN, "2070005")],
       [BR.is_star(i) for i in (BULLET, NX_HAT, SCROLL, None, "x")]), ([True] * 7, [False] * 5))
F = 21_753_061   # (Steely's fair when Brahma bought five at 16,999,999: 78% of it)
check("a star's bid is 0.60 x fair at every fair a star is bought at; the same piece without the id 0.79-0.80",
      ([round(BR.s_share(False, f, STEELY), 4) for f in (40_000, 270_000, 830_000, 4_460_000, F)],
       [round(BR.s_share(False, f), 2) for f in (40_000, 270_000, 830_000, 4_460_000, F)]),
      ([0.6] * 5, [0.79, 0.8, 0.8, 0.8, 0.8]))
check("the night's buys are no buys now: Steely at 16,999,999 and 14,499,999 of 21.75M, Tobi at 3,333,333 of 4.46M, "
      "Kumbi at 630,000 of 839,120, Mokbi at 200,000 of 274,732",
      [BR.units_trigger(MF, False, 1, f, p, 4e6, item_id=i) for i, f, p in
       ((STEELY, F, 16_999_999), (STEELY, F, 14_499_999), (TOBI, 4_459_751, 3_333_333), (KUMBI, 839_120, 630_000),
        (MOKBI, 274_732, 200_000))], [0] * 5)
lim = BR.limit_price(MF, False, F, 4e6, item_id=STEELY)
check("its limit is 0.60 x fair; a set at it is a buy, one meso over isn't",
      (round(lim), BR.is_buy(MF, False, F, int(lim), 4e6, item_id=STEELY), BR.is_buy(MF, False, F, int(lim) + 1, 4e6, item_id=STEELY),
       BR.units_trigger(MF, False, 1, F, int(lim), 4e6, item_id=STEELY)), (round(0.6 * F), True, False, 1))
check("a bullet set and an NX piece at 78% of fair are buys as before",
      (BR.units_trigger(MF, False, 1, 1_000_000, 780_000, 4e6, item_id=BULLET), BR.units_trigger(MF, False, 1, 1_000_000, 780_000, 4e6, item_id=NX_HAT)),
      (1, 1))
check("a scroll's and an Etc item's bids are untouched",
      (round(BR.s_share(True, 1_000_000, SCROLL), 2), round(BR.s_share(True, 100_000, 4020008), 2)), (0.8, 0.8))
check("the minimum profit still decides a cheap star: 40,000 fair at 24,000 brings 16,000, a buy; at 31,000 (78%) not",
      (BR.units_trigger(MF, False, 1, 40_000, 24_000, 4e6, item_id=WOODEN), BR.units_trigger(MF, False, 1, 40_000, 31_000, 4e6, item_id=WOODEN)),
      (1, 0))
check("s_describe() says it", "a throwing-star set only at 0.6 x fair or under" in BR.s_describe(), True)

# The trader's own check of an order before its trip (buyer.order_units): a star order a PC on older code sent at 78% of
# fair is declined with the reason, one at 59% goes; the same offer of an NX piece goes as before.
import buyer  # noqa: E402

FEED = {STEELY: {"kind": "NX piece", "group": "Throwing Stars", "fair": F, "sigma_log10": 0.02},
        NX_HAT: {"kind": "NX piece", "group": "NX", "fair": 1_000_000, "sigma_log10": 0.02}}
buyer.feed = lambda: FEED
buyer.rule_params = lambda: dict(BR.SAVED)
buyer.traded = lambda iid: True
buyer.is_equip = lambda iid: False
buyer.sr.ITEM_IS_CASH = {}
buyer.game_name = lambda iid, name: name
order = lambda iid, price: {"id": 1, "item_id": iid, "item_name": "x", "price": price, "bundle_size": 1, "units": 1}
w1, why1 = buyer.order_units(order(STEELY, 16_999_999))
w2, why2 = buyer.order_units(order(STEELY, 12_800_000))
w3, _ = buyer.order_units(order(NX_HAT, 780_000))
check("order_units: Steely at 16,999,999 (78% of fair) declined and says why; at 12,800,000 (59%) bought; an NX piece at 78% bought",
      (w1, "throwing-star set at 78% of fair" in why1 and "60% of fair or under" in why1, w2, why2, w3),
      (0, True, 1, "the rule buys it", 1))

# Selling paused (owner, 2026-12-08: "pause the selling of steelies for now"; OWNER_DECISIONS 107): Steely is on the hold
# list (never listed: store.plan, tests/test_store_plan.py), the other stars aren't; the server's copy has the same ids.
# Take this check out with the line in trade_items.HOLD_IDS when the owner lifts it.
import re  # noqa: E402
import trade_items  # noqa: E402
_src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "central_server.py"), encoding="utf-8").read()
_server = {int(n) for n in re.findall(r"\d+", re.search(r"^HOLD_IDS = \{([^}]*)\}", _src, re.M).group(1))}
check("Steely's selling is paused: on the hold list, the other stars aren't; central_server.HOLD_IDS has the same ids",
      (STEELY in trade_items.HOLD_IDS, [i for i in trade_items.HOLD_IDS if i // 10000 == 207], _server == set(trade_items.HOLD_IDS)),
      (True, [STEELY], True))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n       got  {got!r}\n       want {want!r}"))
print(f"FAILURES: {bad}")
