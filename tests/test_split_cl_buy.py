"""The bid on our list price (owner, 2026-12-14: "the bid is always a direct reflection of what the immediate listing
sell price is"; OWNER_DECISIONS 212, in place of 179's bid on the formula's fair with the credible low a cap of its own):
an item's list price (buy_rule.list_fair: the feed's "list_fair", else its fair, the lower of the formula's and the
credible low) is what the S-curve bids on and the profit is counted at. The 12-08 Steely crash's numbers: formula 20.0M,
credible low 17.0M (the list price): the bid 0.80 x 17.0M = 13.6M, so a 14.5M offer no buy. Equipment: equip_feed.price's
base on its "sell", our list price.
Offline. Prints each check and ends with "FAILURES: n"."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import buy_rule as BR  # noqa: E402
import equip_feed as EF  # noqa: E402

checks = []
STEELY = 2070005
row = {"item_id": STEELY, "kind": "NX piece", "group": "Throwing Stars", "fair": 17_000_000.0,
       "fair_formula": 20_000_000.0, "cl": 17_000_000.0, "s_n": 20.0}
checks.append(("list_fair / trigger_fair: the feed's list_fair (the blend) when given, else its fair",
               (BR.list_fair(row), BR.trigger_fair(row), BR.trigger_fair(dict(row, list_fair=18_000_000.0)),
                BR.trigger_fair({"kind": "stackable", "fair": 50_000.0})),
               (17_000_000.0, 17_000_000.0, 18_000_000.0, 50_000.0)))


def buy(price, r=row):
    return BR.units_trigger(None, False, 1, BR.trigger_fair(r), price, 4e6, item_id=STEELY)


checks.append(("the crash: the bid on the 17.0M list price, 0.80 x 17.0M = 13.6M: 13.5M a buy, 14.5M not; with a "
               "list_fair of 18.5M (the blend) 14.5M a buy (0.80 x 18.5M = 14.8M)",
               (buy(13_500_000), buy(14_500_000), buy(14_500_000, dict(row, list_fair=18_500_000.0))), (1, 0, 1)))
checks.append(("limit_price: the S-curve's bid on the list price",
               round(BR.limit_price(None, False, BR.trigger_fair(row), 4e6, item_id=STEELY)), 13_600_000))
# the profit at the list price too: a scroll listed at 100,000 (its credible low): 79,000 is under the bid (80,000) but
# brings 17,999 at our list, under the 20,000 a unit; 50,000 a buy
sc = {"item_id": 2040001, "kind": "stackable", "fair": 100_000.0, "fair_formula": 150_000.0, "cl": 100_000.0, "s_n": 50.0}
lim = BR.limit_price(None, True, BR.trigger_fair(sc), 4e6, item_id=2040001)
checks.append(("the profit counted at the list price: an offer under the bid that brings too little is no buy",
               (round(lim), BR.units_trigger(None, True, 1, BR.trigger_fair(sc), 79_000, 4e6, item_id=2040001),
                BR.units_trigger(None, True, 1, BR.trigger_fair(sc), 50_000, 4e6, item_id=2040001)), (80_000, 0, 1)))
# equipment: five identical sales at 2.5M, a credible low of 2,005,000: the list price 2,005,000 and the bid on it
cg = {"s": [[2_500_000, k, f"{i:02d}", 0] for i, k in enumerate("abcde")], "a": [[2_005_000, "y", "91"]],
      "w": [[2_005_000, "y", "91"]], "ns": 5.0, "nt": 0}
p1 = EF.price(dict(cg, cl=2_005_000), "x", None, now_ms=0)
checks.append(("equipment: the bid's base our list price x the chance; the credible low lowers both",
               (round(p1["fair"]), round(p1["sell"]), round(p1["base"]) == round(2_005_000 * p1["chance"]),
                round(p1["bid"]) == round(EF.share(p1["base"]) * p1["base"]),
                EF.price(dict(cg, cl=500_000), "x", None, now_ms=0)["bid"] < 500_000),
               (2_005_000, 2_005_000, True, True, True)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
