"""store.listed_spans and store.listed_hours (owner, 2026-12-07: the equipment cut by listed time, 6 h; 3 h since
2026-12-09): the hours an item stood in our store since a buy, from the Buyers tab's spans; a copy's clock runs from its
own buy (owner, 2026-12-14, OWNER_DECISIONS 218; the item's latest buy for every copy until then). Offline: the spans
faked.

    python tests/test_equip_listed_cut.py      ends with FAILURES: n
"""
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyer_report  # noqa: E402
import price_drops  # noqa: E402
import store  # noqa: E402

H = 3600
buyer_report.listed_spans = lambda: ([[1, "A", 0, 4 * H], [1, "A", 5 * H, 8 * H],   # 7 h over two openings
                                      [2, "B", 0, 10 * H],                              # bought again at 6 h: 4 h since
                                      [3, "C", 0, None]], 0)                            # (no end: not counted)
spans = store.listed_spans()
checks = [("the spans by item, each (from, to); one with no end left out", spans, {1: [(0, 4 * H), (5 * H, 8 * H)], 2: [(0, 10 * H)]}),
          ("two openings add up", round(store.listed_hours(spans, 1, None), 3), 7.0),
          ("only since the buy", round(store.listed_hours(spans, 2, 6 * H), 3), 4.0),
          ("a span with no end isn't counted", store.listed_hours(spans, 3, None), 0),
          ("a copy's clock runs from its own buy: two copies of one item, bought at 0 h and at 6 h: 10 h and 4 h; one "
           "bought after the last span: 0",
           [round(store.listed_hours(spans, 2, t), 3) for t in (0, 6 * H, 11 * H)], [10.0, 4.0, 0.0])]
buyer_report.listed_spans = lambda: 1 / 0
checks.append(("logs unreadable: no cut", (store.listed_spans(), store.listed_hours(store.listed_spans(), 1, None)), ({}, 0)))

# store.plan gives each copy its own clock, by its serial's buy (owner, 2026-12-14: a second copy of the item bought later
# doesn't start the first one's clock again): one item listed 0-10 h, its copies bought at 0 h and at 8 h: 10 h (its 3 h
# price-down) and 2 h (its fair); a copy with no buy of its own in the log: the item's latest buy, 2 h
T0, HAT = 1_800_000_000, 1002000
iso = lambda t: datetime.fromtimestamp(t, timezone.utc).isoformat()   # noqa: E731
buyer_report.listed_spans = lambda: ([[HAT, "Hat", T0, T0 + 10 * H]], 0)
A, B, C = "aaaaaaaaaa000000", "bbbbbbbbbb000000", "cccccccccc000000"
inventory = {"equip": [{"slot": k, "name": f"Hat {k}", "count": 1, "item_id": HAT, "why": "ok", "copy": {"serial": s}}
                       for k, s in enumerate((A, B, C))]}
buys = [{"outcome": "bought", "item_id": HAT, "units": 1, "cost": 100_000, "serial": A, "at": iso(T0)},
        {"outcome": "bought", "item_id": HAT, "units": 1, "cost": 100_000, "serial": B, "at": iso(T0 + 8 * H)},
        {"outcome": "bought", "item_id": HAT, "units": 1, "cost": 100_000, "at": iso(T0 + 4 * H)}]
seen = {}


def fake_fair(item_id, copy, listed_h=0.0, ours=()):
    seen[copy["serial"]] = round(listed_h, 3)
    return 300_000 if listed_h >= store.UNSOLD_H else 500_000


_saved = (store.equip_fair, store.traded_names, price_drops.active)
store.equip_fair, store.traded_names, price_drops.active = fake_fair, (lambda: {}), (lambda *a, **k: [])
try:
    got = {e["name"]: e["price"] for e in store.plan(inventory, {}, buys)[0]}
finally:
    store.equip_fair, store.traded_names, price_drops.active = _saved
checks.append(("the plan: each copy's hours since its own buy (10 h, 2 h; no buy of its own: the item's latest, 2 h), so "
               "the first alone at its price-down",
               (seen, got), ({A: 10.0, B: 2.0, C: 2.0}, {"Hat 0": 299_999, "Hat 1": 499_999, "Hat 2": 499_999})))
bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {g!r}, want {want!r})")
print("FAILURES:", bad)
