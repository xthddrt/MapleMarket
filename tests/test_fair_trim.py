"""The Fair tab's item cut to its range (fair_item.trim / since_for; owner, 2026-12-02: "by default 7 days so less
history is loaded each time"): rows from the cut kept, the fair line from its last point before it, offers by their
last sight, the equipment columns aligned with their rows; nothing older. Made-up item. Prints each check and ends
with "FAILURES: n"."""
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fair_item  # noqa: E402

D = fair_item.DAY_MS
T = 100 * D   # the export's time
d = {"generated_ms": T, "key": "1", "name": "Hat",
     "q": [[T - 10 * D, 100, 1], [T - 3 * D, 110, 1], [T - D, 120, 1]],
     "fair": [[T - 12 * D, 1.0, 0.9, 1.1], [T - 9 * D, 2.0, 1.8, 2.2], [T - 2 * D, 3.0, 2.7, 3.3]],
     "sales": [[T - 8 * D, None, "f", 90, 1], [T - 2 * D, None, "f", 95, 1]],
     "quotes": [[T - 20 * D, T - 9 * D, 80, 1], [T - 9 * D, T - 4 * D, 85, 1], [T - D, None, 99, 1]],
     "timed": [[T - 9 * D, "offer", 1], [T - D, "offer", 2]],
     "eq": {"typical": "x", "qf": [1.0, 1.1, 1.2], "qd": ["a", "b", "c"], "qp": [10, 11, 12],
            "sf": [0.9, 1.3], "sd": ["s1", "s2"], "sp": [5, 6], "of": [0.5, 0.6, 0.7], "od": ["o1", "o2", "o3"]}}
checks = []
since = fair_item.since_for(d, 7)
checks.append(("since: 7 days and an hour back from the export", since, T - 7 * D - 3_600_000))
t = fair_item.trim(copy.deepcopy(d), since)
checks.append(("quote points and sales from the cut on", ([r[1] for r in t["q"]], [r[3] for r in t["sales"]]), ([110, 120], [95])))
checks.append(("the fair line from its last point before the cut", [p[1] for p in t["fair"]], [2.0, 3.0]))
checks.append(("offers still seen at or after the cut (one still up)", [r[2] for r in t["quotes"]], [85, 99]))
checks.append(("time-limited rows from the cut", [r[2] for r in t["timed"]], [2]))
checks.append(("the equipment columns with their rows",
               (t["eq"]["qd"], t["eq"]["qp"], t["eq"]["sd"], t["eq"]["sp"], t["eq"]["od"], t["eq"]["typical"]),
               (["b", "c"], [11, 12], ["s2"], [6], ["o2", "o3"], "x")))
checks.append(("the cut is said (the tables' 'since')", t["since_ms"], since))
u = fair_item.trim(copy.deepcopy(d), T - 1000 * D)
checks.append(("a cut before all the data: everything kept",
               (len(u["q"]), len(u["sales"]), len(u["quotes"]), len(u["fair"])), (3, 2, 3, 3)))
v = fair_item.trim(copy.deepcopy({k: x for k, x in d.items() if k != "eq"}), since)
checks.append(("an item without equipment columns", ("eq" in v, len(v["q"])), (False, 2)))

# a run's points for sales uploaded late never draw the fair line back in time (2430045, 2026-12-06)
import json  # noqa: E402
import tempfile  # noqa: E402
with tempfile.TemporaryDirectory() as out:
    os.makedirs(os.path.join(out, "item")); os.makedirs(os.path.join(out, "hist"))
    runs = [{"r": 1, "f": [[100, 10, 9, 11], [200, 12, 11, 13]], "s": []},
            {"r": 2, "f": [[150, 15, 14, 16], [300, 16, 15, 17]], "s": []}]   # (150: a sale uploaded late)
    with open(os.path.join(out, "hist", "7.jsonl"), "w") as fh:
        fh.write("".join(json.dumps(r) + "\n" for r in runs))
    with open(os.path.join(out, "item", "7.json"), "w") as fh:
        json.dump({"r": 2, "generated_ms": 1, "key": "7", "name": "x"}, fh)
    a = fair_item.assemble(out, "7", asks=False)
    checks.append(("late points drawn at the newest time before them: assemble, line_since, trim",
                   ([p[0] for p in a["fair"]], [p[1] for p in a["fair"]], [p[0] for p in fair_item.line_since(out, "7", 0)],
                    [p[0] for p in fair_item.trim(a, 250)["fair"]]),
                   ([100, 200, 200, 300], [10, 12, 15, 16], [100, 200, 200, 300], [200, 300])))

fails = 0
for what, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
