"""store.listed_hours (owner, 2026-12-07: the equipment cut by listed time, 6 h): hours each item stood in our store since
its latest buy, from the Buyers tab's spans. Offline: the spans faked.

    python tests/test_equip_listed_cut.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyer_report  # noqa: E402
import store  # noqa: E402

H = 3600
buyer_report.listed_spans = lambda: ([[1, "A", 0, 4 * H], [1, "A", 5 * H, 8 * H],   # 7 h over two openings
                                      [2, "B", 0, 10 * H],                              # bought again at 6 h: 4 h since
                                      [3, "C", 0, None]], 0)                            # (no end: not counted)
got = store.listed_hours({2: 6 * H})
checks = [("two openings add up", round(got.get(1, 0), 3), 7.0),
          ("only since the latest buy", round(got.get(2, 0), 3), 4.0),
          ("a span with no end isn't counted", got.get(3, 0), 0)]
buyer_report.listed_spans = lambda: 1 / 0
checks.append(("logs unreadable: no cut", store.listed_hours({}), {}))

# a copy that cost EQUIP_DOWN_NOW (250,000) or less: priced at the 3 h price-down from the start (owner, 2026-12-14:
# "for all equipments that cost 250k or less, lets relist them at what their price-down 3h unsold price would be";
# OWNER_DECISIONS 209)
buys = [{"outcome": "bought", "item_id": 1, "units": 1, "cost": 75_000, "serial": "ee9d0e74e440a70d"},
        {"outcome": "bought", "item_id": 1, "units": 1, "cost": 800_000, "serial": "0123456789abcdef"},
        {"outcome": "sold before the click", "item_id": 1, "units": 1, "cost": 10, "serial": "fedcba9876543210"},
        {"outcome": "bought", "item_id": 2, "units": 3, "cost": 60_000}]
cc = store.copy_costs(buys)
checks.append(("copy_costs: each bought copy's own cost by its serial key; a try that didn't buy and a row with no "
               "serial left out", (cc.get("ee9d0e74e4"), cc.get("0123456789"), len(cc)), (75_000, 800_000, 2)))
checks.append(("equip_listed_h: 250,000 or less: UNSOLD_H at once; its own hours when more; over it or not known: its own",
               (store.equip_listed_h(0.5, 75_000), store.equip_listed_h(5.0, 250_000), store.equip_listed_h(0.5, 250_001),
                store.equip_listed_h(0.5, None)), (store.UNSOLD_H, 5.0, 0.5, 0.5)))
_ep = store._equip_price
store._equip_price = lambda iid, copy, ours=(): {"sell": 215_999, "fair": 215_999, "c1b": 165_000, "stoodb": 170_000}
checks.append(("equip_fair at those hours: a 75,000 copy fresh in the store at the price-down (165,000); an 800,000 one "
               "at its list fair until UNSOLD_H",
               (store.equip_fair(1, {}, store.equip_listed_h(0.0, 75_000)),
                store.equip_fair(1, {}, store.equip_listed_h(0.0, 800_000))), (165_000, 215_999)))
store._equip_price = _ep
bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {g!r}, want {want!r})")
print("FAILURES:", bad)
