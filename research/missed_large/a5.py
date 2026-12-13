# Who else is inside the shops with deals when our buyer gets there (order_verdicts.others)? Names stay local: ranks only.
import sys, json, collections
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
NOW = ts("2026-12-13T19:25:00Z")
V = json.load(open(D + "order_verdicts.json")); O = {o["id"]: o for o in orders()}
rows = []
for v in V:
    o = O.get(v["order_id"])
    if not o or o["created"] < NOW - 7 * 86400: continue
    oth = v.get("others")
    if isinstance(oth, str):
        try: oth = json.loads(oth)
        except Exception: oth = [oth] if oth else []
    rows.append((v["verdict"], oth or [], o["ep"], v.get("sold_after_s"), v.get("detail") or "", o))
print("orders with a verdict, 7 days:", len(rows), collections.Counter(r[0] for r in rows).most_common())
print("sample of the field:", [(r[0], r[1][:3], (r[4] or "")[:50]) for r in rows if r[1]][:3])
have = [r for r in rows if r[0] in ("bought", "sold_inside", "not_bought_inside", "sold_before")]
print(f"\nvisits where the buyer got inside or saw the list: {len(have)}; with someone else inside: {sum(1 for r in have if r[1])} ({100*sum(1 for r in have if r[1])/max(len(have),1):.0f}%)")
for vd in ("bought", "sold_before", "sold_inside"):
    r = [x for x in rows if x[0] == vd]
    if r: print(f"  {vd:12s} n {len(r):4d}: someone else inside {100*sum(1 for x in r if x[1])/len(r):3.0f}%, mean others {sum(len(x[1]) for x in r)/len(r):.2f}")
big = [x for x in rows if x[2] >= BIG and x[0] in ("bought", "sold_before", "sold_inside")]
print(f"  250k+ orders: n {len(big)}: someone else inside {100*sum(1 for x in big if x[1])/max(len(big),1):.0f}%")
c = collections.Counter(n for r in rows for n in set(map(str, r[1])))
tot = sum(1 for r in rows if r[1])
print(f"\ndistinct other visitors: {len(c)}; the 15 most frequent appear in this many of our {len(rows)} order visits:", [n for _, n in c.most_common(15)])
top = [n for n, _ in c.most_common(10)]
for i, n in enumerate(top[:6]):
    r = [x for x in rows if n in map(str, x[1])]; chans = {x[5]["channel"] for x in r}; days = {cst(x[5]["created"], "%m-%d") for x in r}
    lost = sum(1 for x in r if x[0] in ("sold_before", "sold_inside"))
    print(f"  visitor #{i+1}: in {len(r)} of our order visits, {len(chans)} channels, {len(days)} days, our order lost in {lost}")
sa = sorted(r[3] for r in rows if r[0] == "sold_inside" and r[3] is not None)
print("\nsold while we were inside: seconds after we came in:", [round(x, 1) for x in sa][:40])
det = collections.Counter((r[4] or "")[:46] for r in rows if r[0] == "sold_before"); print("sold_before details:", det.most_common(6))
