"""Equipment too little traded (owner, 2026-12-02: "for the filter lets build this at 2M and just one time remove all the
currently filtered equipments out of the tradable list"): equip_feed.decide never buys an item in equip_excluded.json,
the committed list is the 2M cut made once, and tools/equip_exclude.py makes it the same way again. Offline.

    python tests/test_equip_excluded.py      ends with FAILURES: n
"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import equip_feed as EF  # noqa: E402
import equip_exclude as EX  # noqa: E402

checks = []
d = json.load(open(EF.EXCLUDED_FILE, encoding="utf-8"))
ex = d["excluded"]
names = {v[0] for v in ex.values()}
checks.append(("the committed list: the 2M cut over 14 days, made 2026-12-02",
               (d["cutoff_mesos"], d["days"], d["made"][:10]), (2_000_000, 14, "2026-12-02")))
checks.append(("...every item on it under the cutoff, and only equipment ids (no hair, skin or face styles)",
               (all(v[1] < d["cutoff_mesos"] for v in ex.values()), min(int(k) for k in ex) >= 1_000_000), (True, True)))
checks.append(("...Brown Skullcap on it (1.2M; bought on a bad fair, a loss)", "Brown Skullcap" in names, True))
# (the equipment we bought and sold at a profit, 2026-11-25 to 12-02: the cut keeps every one; the lowest, Brown Pilfer,
#  had 10.8M at its buy)
flips = ["Brown Pilfer", "Red Starry Bandana", "Umber Shouldermail Pants", "Bone Helm", "Aqua Brace", "Blade of Harmony",
         "Dark Avenger", "Golden Mole", "Crescent Polearm", "Dark Crusader Chainmail", "Black Green-Lined Shoes",
         "Blood Avarice", "Cat's Eye", "Vaulter 2000", "Dark Shadow", "Steel Pow", "Rower", "Korean Fan", "Meba",
         "Green Napoleon", "Steel Avarice", "Pink-Flowered Earrings", "Shinkita", "Dark Cleave", "Steel Slain", "Work Gloves"]
checks.append(("...none of our profitable equipment flips on it", sorted(set(flips) & names), []))

# the rule: a copy it would buy, of an item not on the list; the same copy of an excluded item: never, no price dict
g = {"s": [[750_000, "a", "01"], [750_000, "b", "02"], [650_000, "c", "03"]], "a": [],
     "w": [[199_999, "d", "04"], [150_000, "e", "05"]]}
key = EF.key_of({"WATK": 7}, 0)
stats = {"Weapon Attack": {"value": 7}, "Remaining Enhancements": {"value": 0}}
kept_id = next(i for i in range(1_302_000, 1_500_000) if i not in EF.excluded())
bad_id = 1002000
table = {"items": {str(kept_id): {key: g}, str(bad_id): {key: g}}}
ok, why, p = EF.decide(table, kept_id, stats, 1, "x", None)
checks.append(("decide: an item not on the list, a copy at 1 meso: bought", (ok, p is not None), (True, True)))
ok, why, p = EF.decide(table, bad_id, stats, 1, "x", None)
checks.append(("...the same copy of an excluded item: not bought, no price dict (the buyer's NPC check still sees it)",
               (ok, p, why.startswith("too little traded (under 2,000,000 mesos")), (False, None, True)))
saved = (EF.EXCLUDED_FILE, list(EF._excluded))
EF.EXCLUDED_FILE, EF._excluded[:] = os.path.join(tempfile.mkdtemp(), "none.json"), [None, ""]
checks.append(("...no list file: nothing excluded", (EF.excluded(), EF.decide(table, bad_id, stats, 1, "x", None)[0]),
               ({}, True)))
EF.EXCLUDED_FILE, EF._excluded[:] = saved[0], saved[1]

# the tool: mesos per item over the window, our stores' sales left out, an item with none excluded too
NOW = 1_800_000_000
iso = lambda s: __import__("datetime").datetime.fromtimestamp(s).astimezone().isoformat()
rows = [{"item_id": 1, "mesos": 1_500_000, "seller": "x", "seen_at": iso(NOW - 3600)},
        {"item_id": 1, "mesos": 600_000, "seller": "y", "seen_at": iso(NOW - 13 * 86400)},      # 2.1M: kept
        {"item_id": 2, "mesos": 1_900_000, "seller": "x", "seen_at": iso(NOW - 3600)},
        {"item_id": 2, "mesos": 5_000_000, "seller": "Brahma", "seen_at": iso(NOW - 3600)},    # ours: not counted
        {"item_id": 3, "mesos": 9_000_000, "seller": "x", "seen_at": iso(NOW - 15 * 86400)},   # before the window
        {"item_id": 4, "mesos": 2_000_000, "seller": "x", "seen_at": iso(NOW - 60)},           # exactly the cutoff
        {"item_id": 99, "mesos": 9, "seller": "x", "seen_at": iso(NOW)}]                       # not equipment
out = EX.build(iter(rows), {1: "a", 2: "b", 3: "c", 4: "d", 5: "e"}, 2_000_000, 14, NOW)
checks.append(("build: 2.1M kept; 1.9M (our 5M left out), one sale before the window, none at all: excluded; "
               "exactly the cutoff kept",
               (sorted(out["excluded"]), out["excluded"]["2"], out["kept"]), (["2", "3", "5"], ["b", 1_900_000, 1], 2)))
# the reader: an /api/sales file read row by row across its 4 MB chunks, whitespace as the server writes it
tmp = os.path.join(tempfile.mkdtemp(), "sales.json")
cols = ["id", "item_id", "mesos", "seller", "seen_at", "stats"]
with open(tmp, "w") as f:
    f.write('{"cols": ' + json.dumps(cols) + ', "rows": [')
    f.write(", ".join(json.dumps([k, 1000 + k % 7, k, "s", "2026-12-02T00:00:00-06:00", "x" * 60]) for k in range(80_000)))
    f.write("]}")
got = list(EX.sales_rows(tmp, ("item_id", "mesos")))
checks.append(("sales_rows: every row of a 7 MB file, in order", (len(got), got[0], got[-1]["mesos"]),
               (80_000, {"item_id": 1000, "mesos": 0}, 79_999)))
w = os.path.join(tempfile.mkdtemp(), "out.json")
EX.write(out, w)
checks.append(("write: valid JSON, one item a line", (json.load(open(w))["excluded"] == out["excluded"],
                                                       sum(1 for line in open(w) if line.startswith('  "'))), (True, 3)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
