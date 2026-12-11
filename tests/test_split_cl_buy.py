"""The buy price the lowest of three apart, none on another (owner, 2026-12-10, OWNER_DECISIONS 179: "split them out so
its lower of those scenarios not combined"): the S-curve's bid on the formula's fair (buy_rule.bid_fair), the credible
low itself (units_trigger's cap) and the server's 12.5% line; the profit still counted at the list fair (the lower of
the formula's and the credible low). The 12-08 Steely crash's numbers: formula 20.0M, credible low 17.0M (the list
fair), a 14.5M offer under 0.80 x 20.0M = 16.0M a buy (on the old rule, 0.80 x 17.0M = 13.6M: not), a 17.0M one not.
Equipment: equip_feed.price's bid on the formula's fair, the credible low a cap.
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
checks.append(("bid_fair: the formula's fair; trigger_fair (the list fair) the lower one; a row without the formula's: "
               "trigger_fair's", (BR.bid_fair(row), BR.trigger_fair(row), BR.bid_fair(dict(row, fair_formula=None)),
                                  BR.bid_fair({"kind": "stackable", "fair": 50_000.0})),
               (20_000_000.0, 17_000_000.0, 17_000_000.0, 50_000.0)))


def buy(price, r=row, mf=None):
    return BR.units_trigger(mf, False, 1, BR.trigger_fair(r), price, 4e6, item_id=STEELY, bid_on=BR.bid_fair(r),
                            cap=r.get("cl"))


checks.append(("the crash: 14.5M bought (0.80 x 20.0M = 16.0M), 17.0M not; on the old rule (no bid_on) 14.5M not "
               "(0.80 x 17.0M = 13.6M)", (buy(14_500_000), buy(17_000_000),
                                         BR.units_trigger(None, False, 1, BR.trigger_fair(row), 14_500_000, 4e6, item_id=STEELY)),
               (1, 0, 0)))
checks.append(("the credible low a cap of its own: under it a buy, over it not, whatever the bid",
               (buy(14_500_000, dict(row, cl=14_600_000.0)), buy(14_500_000, dict(row, cl=14_400_000.0))), (1, 0)))
checks.append(("limit_price: the bid on the formula's fair, never over the cap",
               (round(BR.limit_price(None, False, BR.bid_fair(row), 4e6, item_id=STEELY, cap=row["cl"])),
                round(BR.limit_price(None, False, BR.bid_fair(row), 4e6, item_id=STEELY, cap=15_000_000.0)),
                round(BR.limit_price(None, False, 20_000_000.0, 4e6, item_id=STEELY))), (16_000_000, 15_000_000, 16_000_000)))
# the profit at the list fair, not the formula's: a scroll listed at 100,000 (its credible low) with a formula of 150,000:
# 99,000 is under the bid on the formula's (0.80 x 150,000) but brings nothing at our list
sc = {"item_id": 2040001, "kind": "stackable", "fair": 100_000.0, "fair_formula": 150_000.0, "cl": 100_000.0, "s_n": 50.0}
lim = BR.limit_price(None, True, BR.bid_fair(sc), 4e6, item_id=2040001, cap=sc["cl"])
checks.append(("the profit counted at the list fair: an offer under the bid that brings too little at our list is no buy",
               (99_000 <= lim, BR.units_trigger(None, True, 1, BR.trigger_fair(sc), 99_000, 4e6, item_id=2040001,
                                                 bid_on=BR.bid_fair(sc), cap=sc["cl"]),
                BR.units_trigger(None, True, 1, BR.trigger_fair(sc), 50_000, 4e6, item_id=2040001,
                                 bid_on=BR.bid_fair(sc), cap=sc["cl"])), (True, 0, 1)))
# equipment: five identical sales at 2.5M, a credible low of 2,005,000: the list fair 2,005,000, the bid on 2.5M
cg = {"s": [[2_500_000, k, f"{i:02d}", 0] for i, k in enumerate("abcde")], "a": [[2_005_000, "y", "91"]],
      "w": [[2_005_000, "y", "91"]], "ns": 5.0, "nt": 0}
p0, p1 = EF.price(cg, "x", None, now_ms=0), EF.price(dict(cg, cl=2_005_000), "x", None, now_ms=0)
checks.append(("equipment: the credible low lowers the list fair, not the bid; under the bid it caps it",
               (round(p1["fair"]), round(p1["sell"]), p1["bid"] == p0["bid"], round(p0["base"]) == round(2_500_000 * p0["chance"]),
                EF.price(dict(cg, cl=500_000), "x", None, now_ms=0)["bid"]), (2_005_000, 2_005_000, True, True, 500_000)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
