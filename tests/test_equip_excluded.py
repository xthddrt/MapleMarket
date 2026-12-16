"""Equipment too little traded (owner, 2026-12-02: "for the filter lets build this at 2M and just one time remove all the
currently filtered equipments out of the tradable list"): equip_feed.decide never buys an item in equip_excluded.json,
the committed list holds equipment under its cutoff, and tools/equip_exclude.py makes it the same way again. Offline.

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
checks.append(("the committed list: every item on it under its cutoff, and only equipment ids (no hair, skin or face styles)",
               (all(v[1] < d["cutoff_mesos"] for v in ex.values()), min(int(k) for k in ex) >= 1_000_000), (True, True)))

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

# the tool: mesos per item over the window, our stores' sales as anyone's (OWNER_DECISIONS 251), an item with none excluded too
NOW = 1_800_000_000
iso = lambda s: __import__("datetime").datetime.fromtimestamp(s).astimezone().isoformat()
rows = [{"item_id": 1, "mesos": 1_500_000, "seller": "x", "seen_at": iso(NOW - 3600)},
        {"item_id": 1, "mesos": 600_000, "seller": "y", "seen_at": iso(NOW - 13 * 86400)},      # 2.1M: kept
        {"item_id": 2, "mesos": 1_900_000, "seller": "x", "seen_at": iso(NOW - 3600)},
        {"item_id": 2, "mesos": 5_000_000, "seller": "Brahma", "seen_at": iso(NOW - 3600)},    # ours: counted, 6.9M
        {"item_id": 3, "mesos": 9_000_000, "seller": "x", "seen_at": iso(NOW - 15 * 86400)},   # before the window
        {"item_id": 4, "mesos": 2_000_000, "seller": "x", "seen_at": iso(NOW - 60)},           # exactly the cutoff
        {"item_id": 5, "mesos": 1_900_000, "seller": "Brahma", "seen_at": iso(NOW - 3600)},
        {"item_id": 99, "mesos": 9, "seller": "x", "seen_at": iso(NOW)}]                       # not equipment
out = EX.build(iter(rows), {1: "a", 2: "b", 3: "c", 4: "d", 5: "e", 6: "f"}, 2_000_000, 14, NOW)
checks.append(("build: 2.1M and 1.9M with our 5M kept; 1.9M, one sale before the window, none at all: excluded; "
               "exactly the cutoff kept",
               (sorted(out["excluded"]), out["excluded"]["5"], out["kept"]), (["3", "5", "6"], ["e", 1_900_000, 1], 3)))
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
