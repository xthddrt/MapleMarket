"""Price drops asked by hand (price_drops.py, tools/price_drop.py; owner, 2026-12-14: "make it so i can manually request a
price drop at any time for any items by fair price grouping"; OWNER_DECISIONS 210): the groups by kind, fair and cost,
the drop file, and store.plan's prices with them. Made-up stock, feed and buy log.

    python tests/test_price_drops.py      ends with FAILURES: n
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import price_drops  # noqa: E402
import store  # noqa: E402

checks = []
TMP = tempfile.mkdtemp()
store.STORE_LOCATION = os.path.join(TMP, "store_location.json")

# the groups
checks.append(("kind_of: the Equip tab, a star set, the plan's NX, the Use tab, the Etc tab",
               (price_drops.kind_of("equip", 1302000, "equip"), price_drops.kind_of("use", 2070005, "NX"),
                price_drops.kind_of("deco", 1002000, "NX"), price_drops.kind_of("use", 2040001, "scroll"),
                price_drops.kind_of("etc", 4000000, "scroll")), ("equip", "stars", "NX", "use", "etc")))
d = {"kind": "NX", "fair_min": 100_000, "fair_max": 1_000_000}
checks.append(("matches: the kind and the fair, both ends in; another kind, under or over: not",
               (price_drops.matches(d, "NX", 100_000, None), price_drops.matches(d, "NX", 1_000_000, None),
                price_drops.matches(d, "use", 500_000, None), price_drops.matches(d, "NX", 99_999, None),
                price_drops.matches(d, "NX", 1_000_001, None)), (True, True, False, False, False)))
c = {"kind": "any", "cost_max": 250_000}
checks.append(("... by cost: any kind under it; a cost not known: no match when a cost end is set",
               (price_drops.matches(c, "etc", 9e9, 250_000), price_drops.matches(c, "etc", 1, 250_001),
                price_drops.matches(c, "etc", 1, None)), (True, False, False)))
drops = [{"id": 1, "kind": "any", "pct": 5}, {"id": 2, "kind": "use", "fair_max": 50_000, "pct": 20},
         {"id": 3, "kind": "equip", "down": True}]   # (asked 2026-12-14: that price-down went with OWNER_DECISIONS 226)
checks.append(("a one-off: only what was bought at or before it was asked; no buy known: held all along",
               (price_drops.matches({"kind": "any", "before": 100.0}, "etc", 1, None, 99.0),
                price_drops.matches({"kind": "any", "before": 100.0}, "etc", 1, None, 100.0),
                price_drops.matches({"kind": "any", "before": 100.0}, "etc", 1, None, 101.0),
                price_drops.matches({"kind": "any", "before": 100.0}, "etc", 1, None, None)), (True, True, False, True)))
checks.append(("pct: the deepest drop of the groups a listing is in; an old drop with only \"down\": nothing, and it says so",
               (price_drops.pct(drops, "use", 40_000, None)[0], price_drops.pct(drops, "use", 60_000, None)[0],
                price_drops.pct(drops[2:], "equip", 1, None)[1], "is gone" in price_drops.describe(drops[2])),
               (20, 5, None, True)))

# the file: ids, expiry, clear
path = os.path.join(TMP, "store_drops.json")
i1 = price_drops.add({"kind": "NX", "pct": 10, "until": None}, path)
i2 = price_drops.add({"kind": "use", "pct": 5, "until": 1.0}, path)   # (long over)
i3 = price_drops.add({"kind": "etc", "pct": 5, "until": None}, path)
checks.append(("add: the next ids; active: an expired one left out; the next add drops it from the file",
               (i1, i2, i3, [d["id"] for d in price_drops.active(path)], [d["id"] for d in price_drops.read(path)]),
               (1, 2, 3, [1, 3], [1, 3])))
checks.append(("clear: by id, then all", (price_drops.clear([1], path), [d["id"] for d in price_drops.read(path)],
                                         price_drops.clear(None, path), price_drops.read(path)), (1, [3], 1, [])))
with open(os.path.join(TMP, "bad.json"), "w") as f:
    f.write("{not json")
checks.append(("a drop file that can't be read: no drops (a store never held up by it)",
               (price_drops.active(os.path.join(TMP, "bad.json")), price_drops.active(os.path.join(TMP, "none.json"))),
               ([], [])))

# store.plan with them
S1, S2 = 2040001, 2040005
store.traded_names = lambda: {"Cheap Scroll": S1, "Dear Scroll": S2}
inventory = {"use": [{"slot": 0, "name": "Cheap Scroll", "count": 1, "why": "ok"},
                     {"slot": 1, "name": "Dear Scroll", "count": 1, "why": "ok"}],
             "equip": [{"slot": 0, "name": "Red Hat", "count": 1, "item_id": 1002000, "why": "ok",
                        "copy": {"serial": "aaaaaaaaaa000000"}}]}
feed = {S1: {"item_id": S1, "fair": 40_000}, S2: {"item_id": S2, "fair": 400_000}}
buys = [{"outcome": "bought", "item_id": S1, "units": 1, "cost": 10_000},
        {"outcome": "bought", "item_id": S2, "units": 1, "cost": 300_000},
        {"outcome": "bought", "item_id": 1002000, "units": 1, "cost": 600_000, "serial": "aaaaaaaaaa000000"}]
_ef, _ls = store.equip_fair, store.listed_spans
store.equip_fair = lambda iid, copy, ours=(): 500_000
store.listed_spans = lambda: {}
_active = price_drops.active
try:
    price = lambda ds: (setattr(price_drops, "active", lambda *a, **k: ds),
                        {e["name"]: e["price"] for e in store.plan(inventory, feed, buys)[0]})[1]
    base = price([])
    checks.append(("no drops: at fair as before", base,
                   {"Cheap Scroll": 39_999, "Dear Scroll": 399_999, "Red Hat": 499_999}))
    checks.append(("use of fair 50,000 or less 20% lower: the cheap scroll alone",
                   price([{"id": 1, "kind": "use", "fair_max": 50_000, "pct": 20}]),
                   {"Cheap Scroll": 31_999, "Dear Scroll": 399_999, "Red Hat": 499_999}))
    checks.append(("equipment of fair 1M or less 40% lower: the hat at 300,000, under the timed cuts' 70% too (asked by hand); "
                   "an old \"down\" drop: at fair",
                   (price([{"id": 2, "kind": "equip", "fair_max": 1_000_000, "pct": 40}])["Red Hat"],
                    price([{"id": 2, "kind": "equip", "down": True}])["Red Hat"]), (299_999, 499_999)))
    checks.append(("... by its cost (600,000): a group to 500,000 leaves it; to 1M takes it",
                   (price([{"id": 3, "kind": "equip", "cost_max": 500_000, "pct": 40}])["Red Hat"],
                    price([{"id": 3, "kind": "equip", "cost_max": 1_000_000, "pct": 40}])["Red Hat"]), (499_999, 299_999)))
    asked = 1_797_250_000.0   # (the drops' "before": the stock held then)
    late = [dict(b, at="2026-12-14T13:00:00+00:00") if b["item_id"] == S1 else dict(b, at="2026-12-13T12:00:00+00:00")
            for b in buys]   # (12-14 13:00 UTC is after it, 12-13 before)
    _buys = buys
    buys = late
    checks.append(("a one-off on the stock held when asked: the scroll bought after it lists at fair, the one before "
                   "comes down; the hat (bought before) by its own group's 40%",
                   price([{"id": 5, "kind": "any", "pct": 10, "before": asked},
                          {"id": 6, "kind": "equip", "pct": 40, "before": asked}]),
                   {"Cheap Scroll": 39_999, "Dear Scroll": 359_999, "Red Hat": 299_999}))
    buys = _buys
    _, notes = (setattr(price_drops, "active", lambda *a, **k: [{"id": 4, "kind": "any", "pct": 10}]),
                store.plan(inventory, feed, buys))[1]
    checks.append(("any kind 10% lower: every listing; the plan's notes name them",
                   price([{"id": 4, "kind": "any", "pct": 10}]) == {"Cheap Scroll": 35_999, "Dear Scroll": 359_999,
                                                                    "Red Hat": 449_999}
                   and any("price drops asked by hand" in n and "#4" in n for n in notes), True))
finally:
    price_drops.active, store.equip_fair, store.listed_spans = _active, _ef, _ls

# the tool: a drop written in a checkout, listed, cleared; no relist file with --no-relist
import price_drop  # noqa: E402
co = os.path.join(TMP, "co")
os.makedirs(co)
price_drop.main([co, "--kind", "equip", "--fair-max", "250000", "--pct", "15", "--no-relist", "--why", "test"])
got = price_drops.read(os.path.join(co, "store_drops.json"))
checks.append(("the tool: the drop in the checkout's store_drops.json, a one-off (asked now: the stock held now), no relist asked",
               ([(d["kind"], d["fair_max"], d["pct"], d["why"], abs(d["before"] - __import__("time").time()) < 60) for d in got],
                os.path.exists(os.path.join(co, "store_reprice.txt"))), ([("equip", 250_000, 15.0, "test", True)], False)))
price_drop.main([co, "--clear", "all"])
checks.append(("... cleared, and a quick relist asked with it", (price_drops.read(os.path.join(co, "store_drops.json")),
                                                                   os.path.exists(os.path.join(co, "store_reprice.txt"))),
               ([], True)))

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {g!r}, want {want!r})")
print("FAILURES:", bad)
