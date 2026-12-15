"""The first 30 minutes of a listing at the blend (owner, 2026-12-15: "lets have 30min where you list it at just blended
fair. and then if that doesn't sell you list it at the logic we currently have"; "dont force a store reopen. it just if its
listed for more than 30min, at next list you adjust the price"; OWNER_DECISIONS 224): pricing.first_list,
store_policy.held_since (a stack's clock) and store.plan. Offline: the store's spans, the stock and the table faked.

    python tests/test_first_list.py      ends with FAILURES: n
"""
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyer_report  # noqa: E402
import price_drops  # noqa: E402
import pricing as P  # noqa: E402
import storage  # noqa: E402
import store  # noqa: E402
import store_policy  # noqa: E402

M, T0 = 60, 1_800_000_000
iso = lambda t: datetime.fromtimestamp(t, timezone.utc).isoformat()   # noqa: E731
checks = []

checks.append(("first_list: the blend to the 30th minute, then None (step 3's price); no hours known: None",
               [P.first_list(100_000, 120_000, h) for h in (0, 0.4, 0.5, 0.51, 3, None)], [120_000] * 3 + [None] * 3))
checks.append(("... never lower: a blend at or under the list fair (NX on the blend, or on its floor), or none: None",
               [P.first_list(100_000, b, 0) for b in (100_000, 73_000, None, 0)] + [P.first_list(None, 120_000, 0)], [None] * 5))
checks.append(("could_list_at: a store row at the blend's price can be ours; without the blend it can't; NX on its floor: "
               "only the price at fair",
               (P.could_list_at("Scroll", 100_000, 119_999, 120_000), P.could_list_at("Scroll", 100_000, 119_999),
                P.could_list_at("NX", 100_000, 72_999, 73_000)), (True, False, False)))

# a stack's clock: from the buy of the oldest unit still held
B = lambda iid, units, t, **k: {"outcome": "bought", "item_id": iid, "units": units, "cost": units * 1000, "at": iso(T0 + t * M), **k}   # noqa: E731
lots = [B(9, 10, 0), B(9, 5, 60), dict(B(9, 50, 70), outcome="sold before the click")]
since = lambda n: {k: (v - T0) / M for k, v in store_policy.held_since({9: n}, lots).items()}   # noqa: E731
checks.append(("held_since: bought 10 at 0 min and 5 at 60: all 15 held: 0 (more bought doesn't start it again); 6 held "
               "(the oldest sold first): 0; 5 or fewer: the second buy's 60; 16 held, or none bought: not known",
               [since(n) for n in (15, 6, 5, 1, 16)] + [store_policy.held_since({7: 1}, lots)],
               [{9: 0}, {9: 0}, {9: 60}, {9: 60}, {}, {}]))
checks.append(("lot_costs on the same lots, as before", store_policy.lot_costs(
    {9: 12, 8: 1}, [dict(B(9, 10, 0), cost=10_000), dict(B(9, 5, 60), cost=20_000)]), {9: (5 * 4000 + 7 * 1000) / 12}))

# the plan
SCROLL, NXP, HAT = 2040804, 1002999, 1002000
feed = {SCROLL: {"item_id": SCROLL, "name": "S", "fair": 100_000, "blend": 120_000, "group": "Scroll", "kind": "stackable"},
        NXP: {"item_id": NXP, "name": "N", "fair": 90_000, "blend": 73_000, "group": "NX", "kind": "NX piece"}}
LOWS = {str(SCROLL): {"30": [80_000, 2], "60": [80_000, 2]}, str(NXP): {"30": [50_000, 2], "60": [50_000, 2]}}
stored, copies = [], {}
store.equip_fair = lambda iid, copy, listed_h=0.0, ours=(): 300_000 if listed_h >= store.UNSOLD_H else 500_000
store._equip_price = lambda iid, copy, ours=(): {"blend": 650_000}
store.traded_names, price_drops.active, storage.record_items = (lambda: {}), (lambda *a, **k: []), (lambda: stored)


def plan(stood, buys, inv=None, lows=LOWS, **kw):
    """{item id: (price, the price it goes on to, its hours)} with the item standing in our store T0..T0 + stood min."""
    buyer_report.listed_spans = lambda: ([[i, "x", T0, T0 + stood * M] for i in (SCROLL, NXP, HAT)] if stood else [], 0)
    inv = inv or {"use": [{"slot": 0, "name": "S", "count": 10, "item_id": SCROLL, "why": "ok"}]}
    return {e["item_id"]: (e["price"], (e["rule"] or {}).get("after"), e["listed_h"])
            for e in store.plan(inv, feed, buys, lows=lows, **kw)[0]}


old = [B(SCROLL, 10, 0)]
checks.append(("a stack never listed: at the blend, though another seller offers it at 80,000; then 94,999 (5% under fair)",
               plan(0, old), {SCROLL: (119_999, 94_999, 0.0)}))
checks.append(("30 minutes in our store: still the blend; 31: the cut price, as before",
               (plan(30, old), plan(31, old)), ({SCROLL: (119_999, 94_999, 0.5)}, {SCROLL: (94_999, None, 0.52)})))
checks.append(("no answer from the server: the blend first, then the price at fair",
               (plan(0, old, lows=None), plan(31, old, lows=None)), ({SCROLL: (119_999, 99_999, 0.0)}, {SCROLL: (99_999, None, 0.52)})))
checks.append(("31 minutes, then 4 more of it bought: the clock runs on (6 old ones held); only the new ones held: it "
               "starts again at their buy",
               (plan(31, [B(SCROLL, 10, 0), B(SCROLL, 4, 20)]), plan(31, [B(SCROLL, 10, 0), B(SCROLL, 10, 20)])),
               ({SCROLL: (94_999, None, 0.52)}, {SCROLL: (119_999, 94_999, 0.18)})))
stored[:] = [{"item_id": SCROLL, "units": 5}]
checks.append(("... but older ones in storage: the clock runs on from theirs", plan(31, [B(SCROLL, 10, 0), B(SCROLL, 10, 20)]),
               {SCROLL: (94_999, None, 0.52)}))
stored[:] = []
checks.append(("held from before the buy log: all its hours in our store count", plan(31, []), {SCROLL: (94_999, None, 0.52)}))
nx = {"deco": [{"slot": 0, "name": "N", "count": 1, "item_id": NXP, "why": "ok"}]}
checks.append(("NX on its floor, over its blend: at its fair from the start", plan(0, [], nx), {NXP: (89_999, None, 0.0)}))
feed_old = {SCROLL: {k: v for k, v in feed[SCROLL].items() if k != "blend"}}
checks.append(("a feed without the blend (an older server): the cut price, as before",
               [e["price"] for e in store.plan({"use": [{"slot": 0, "name": "S", "count": 10, "item_id": SCROLL, "why": "ok"}]},
                                               feed_old, old, lows=LOWS)[0]], [94_999]))
hat = {"equip": [{"slot": 0, "name": "Hat", "count": 1, "item_id": HAT, "why": "ok", "copy": {"serial": "aaaaaaaaaa000000"}}]}
hb = [B(HAT, 1, 0, serial="aaaaaaaaaa000000")]
checks.append(("an equipment copy: its blend to the 30th minute, its list fair after, its price-down from 3 hours",
               [plan(m, hb, hat)[HAT][:2] for m in (0, 30, 31, 179, 180)],
               [(649_999, 499_999)] * 2 + [(499_999, None)] * 2 + [(299_999, None)]))
price_drops.active = lambda *a, **k: [{"id": 1, "kind": "equip", "down": True, "cost_max": 250_000}]
checks.append(("a price drop asked by hand: at once, no minutes at the blend", plan(0, hb, hat)[HAT][:2], (299_999, None)))
price_drops.active = lambda *a, **k: [{"id": 2, "kind": "use", "pct": 20}]
checks.append(("a percent drop by hand: the lowest, under the blend too", plan(0, old)[SCROLL][0], 79_999))
price_drops.active = lambda *a, **k: []

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {g!r}, want {want!r})")
print("FAILURES:", bad)
