"""The buy and list factors (OWNER_DECISIONS 27): buy_rule.factor / is_buy / limit_price with the feed's factors,
buyer.rule_params carrying them, and store.sell_price listing at r(fair) x the room factor. No game, no network.
Prints each case and ends with "FAILURES: n"."""
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import buy_rule as BR
import buyer
import store

FACT = {"updated": "test", "pi": 0.086, "anchors": {
    "nx": {"fair": [20_000, 200_000, 2_000_000], "r": [0.60, 0.85, 1.10], "b": [0.40, 0.65, 0.90]},
    "scroll": {"fair": [20_000, 100_000, 700_000], "r": [0.50, 0.90, 0.95], "b": [0.20, 0.60, 0.75]}}}
MF = json.load(open(os.path.join(ROOT, "research", "optimize", "mesos_filter_params.json"), encoding="utf-8"))
MF.update(trading_mesos=5_000_000, rule="mesos")
BR.USE_FACTORS = True   # (the factor path itself, kept for when the factors are switched on again; off: checked last)
MFF = {**MF, "factors": FACT}
checks = []


def check(name, got, want):
    checks.append((name, got, want))


# the factor: straight lines on log fair; None below the first anchor; the last value above the last
check("nx b at an anchor", round(BR.factor(FACT, "nx", 200_000, "b"), 6), 0.65)
mid = math.sqrt(20_000 * 200_000)   # halfway on log fair
check("nx b halfway on log fair", round(BR.factor(FACT, "nx", mid, "b"), 6), round((0.40 + 0.65) / 2, 6))
check("below the first anchor: None", BR.factor(FACT, "nx", 19_999, "b"), None)
check("above the last anchor: the last value", BR.factor(FACT, "scroll", 2_000_000, "r"), 0.95)
check("no factors: None", BR.factor(None, "nx", 50_000, "b"), None)

# buying by b(fair): no 0.80 cap, no 0.35 floor
check("nx 2M at 0.89 x fair is a buy (above the old 0.80 cap)", BR.is_buy(MFF, False, 2_000_000, 1_780_000, 5e6), True)
check("nx 2M at 0.91 x fair is not", BR.is_buy(MFF, False, 2_000_000, 1_820_000, 5e6), False)
check("scroll 20k at 0.30 x fair is not a buy (above b 0.20: the old 0.35 floor is gone)",
      BR.is_buy(MFF, True, 20_000, 6_000, 5e6), False)
check("scroll 20k at 0.20 x fair is a buy", BR.is_buy(MFF, True, 20_000, 4_000, 5e6), True)
check("a fair below the range: never a buy (even nearly free)", BR.is_buy(MFF, True, 10_000, 100, 5e6), False)
check("limit_price = b x fair", round(BR.limit_price(MFF, False, 200_000, 5e6)), 130_000)
check("limit_price below the range: 0", BR.limit_price(MFF, True, 10_000, 5e6), 0.0)
check("units_trigger: a scroll offer under b: all of it", BR.units_trigger(MFF, True, 7, 100_000, 59_000, 5e6), 7)
check("without factors: the trigger (no 0.35 floor, owner 2026-10-17): a 20k scroll at 0.345 x fair", BR.is_buy(MF, True, 20_000, 6_900, 5e6),
      BR.limit_price(MF, True, 20_000, 5e6) >= 6_900)

# the buyer's rule parameters carry the feed's factors
buyer._feed["meta"] = {"mesos_filter": MF, "factors": FACT, "snapshot_ms": 0}
check("rule_params is the saved parameters, whatever the feed carries (owner 2026-10-17: no rule from the feed)",
      buyer.rule_params(), BR.SAVED)
buyer._feed["meta"] = {"mesos_filter": MF, "snapshot_ms": 0}
check("...and without factors in the feed: the same", buyer.rule_params(), BR.SAVED)

# listing at r(fair) x the room factor, rounded as before
store._live_factors = lambda: FACT
loc = store.location_factor((6, 1))
check("NX 200k listed at r 0.85 x the room factor", store.sell_price(200_000, where=(6, 1), kind="NX"),
      BR.store_price(200_000, 0.85 * loc))
check("scroll 100k listed at r 0.90 x the room factor", store.sell_price(100_000, where=(6, 1), kind="scroll"),
      BR.store_price(100_000, 0.90 * loc))
check("below the range: the first anchor's r", store.sell_price(10_000, where=(6, 1), kind="scroll"),
      BR.store_price(10_000, 0.50 * loc))
store._live_factors = lambda: None
check("no factors: the old price (LIST_EXTRA)", store.sell_price(100_000, where=(6, 1), kind="scroll"),
      BR.store_price(100_000, loc * (1 - store.LIST_EXTRA["scroll"])))

BR.USE_FACTORS = False   # (production, owner 2026-10-17: the pre-LP rule; the factors are ignored)
check("USE_FACTORS off: the feed's factors don't change the buy limit", BR.limit_price(MFF, False, 200_000, 5e6),
      BR.limit_price(MF, False, 200_000, 5e6))
store._live_factors = lambda: FACT
check("USE_FACTORS off: the factors don't change the list price", store.sell_price(100_000, where=(6, 1), kind="scroll"),
      BR.store_price(100_000, loc * 0.95))
store._live_factors = lambda: None

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + f"{name}: {got!r}" + ("" if ok else f" (want {want!r})"))
print(f"FAILURES: {fails}")
