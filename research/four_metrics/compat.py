"""Old and new equip_feed.price on the old-shape (live) and new-shape equipment tables: no crash either way, old code
blind to the new keys.   python compat.py <old equip_feed.py> <new checkout> <live table> <new table>"""
import importlib.util, json, statistics, sys
old_py, new_dir, live_path, new_path = sys.argv[1:5]
sys.path.insert(0, new_dir)
import equip_feed as NEW
spec = importlib.util.spec_from_file_location("equip_feed_old", old_py)
OLD = importlib.util.module_from_spec(spec); spec.loader.exec_module(OLD)
NEWKEYS = ("s0", "ns", "nt", "q", "nq", "nqt")

def each(t):
    for item, groups in t["items"].items():
        for key, g in groups.items():
            yield item, key, g

live, new = json.load(open(live_path)), json.load(open(new_path))
print("live table keys of a group:", sorted({k for _, _, g in each(live) for k in g}), "| new:", sorted({k for _, _, g in each(new) for k in g}))
# 1. new code on the live (old-shape) table
now, n, both, ratios, errs = live["meta"]["snapshot_ms"], 0, 0, [], 0
for item, key, g in each(live):
    n += 1
    try:
        po, pn = OLD.price(g, "someone", "ffff", now_ms=now), NEW.price(g, "someone", "ffff", now_ms=now)
    except Exception as e:
        errs += 1
        if errs < 4: print("  ERROR", item, key[:40], type(e).__name__, e)
        continue
    assert (po is None) == (pn is None) or len(g["s"]) < 3, (item, key)
    if po and pn:
        both += 1; ratios.append(pn["sell"] / po["sell"])
ratios.sort()
q = lambda p: ratios[int(p * (len(ratios) - 1))]
print(f"1. new code on the live table: {n:,} groups, {errs} errors, {both:,} priced by both; new/old list fair: 1% {q(.01):.2f}, 10% {q(.1):.2f}, "
      f"median {q(.5):.2f}, 90% {q(.9):.2f}, 99% {q(.99):.2f}; within 10%: {sum(0.9 <= r <= 1.1 for r in ratios) / len(ratios):.0%}")
# 2. old code on the new-shape table: the same answer as on the group without the new keys
now, n, same, errs, few = new["meta"]["snapshot_ms"], 0, 0, 0, 0
for item, key, g in each(new):
    n += 1
    few += len(g["s"]) < 3
    try:
        a = OLD.price(g, "someone", "ffff", now_ms=now)
        b = OLD.price({k: v for k, v in g.items() if k not in NEWKEYS}, "someone", "ffff", now_ms=now)
    except Exception as e:
        errs += 1
        if errs < 4: print("  ERROR", item, key[:40], type(e).__name__, e)
        continue
    same += a == b
    assert not (len(g["s"]) < 3 and a is not None)
print(f"2. old code on the new table: {n:,} groups, {errs} errors, {same:,} the same as without the new keys; {few:,} groups under 3 sales, none priced by old code")
