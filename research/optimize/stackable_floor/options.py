from base import *
import statistics as st
prof = lambda o: o["units"] * (0.97 * list_price(o["F"]) - o["each"])
def visits(rows, thr=0):
    v = collections.defaultdict(list)
    for o in rows: v[o["scan"]].append(o)
    return {k: x for k, x in v.items() if sum(map(prof, x)) >= thr}
OPT = [("live (floor 0.20)", 0.20, 0, 0), ("A: live, fair 10k+ only", 0.20, 10_000, 0), ("B: floor 0.50", 0.50, 0, 0),
       ("C: floor 0.50, visit brings 5k+", 0.50, 0, 5000), ("C2: floor 0.50, visit brings 10k+", 0.50, 0, 10000),
       ("D: live, visit brings 3k+", 0.20, 0, 3000)]
tot = {n: [0, 0, 0.0, 0.0, 0, 0] for n, *_ in OPT}
days = 7
print(f"{'day':>4} " + " | ".join(f"{n[:22]:>22}" for n, *_ in OPT) + "   (visits / profit at list, thousands)")
for d in range(days):
    off = [o for o in offers(LAST - (d + 1) * 24 * H, LAST - d * 24 * H) if o["kind"] == "S"]
    cells = []
    for n, lo, minf, thr in OPT:
        v = visits([o for o in off if stack_buy(o, lo, minf)], thr)
        rows = [o for x in v.values() for o in x]
        t = tot[n]
        t[0] += len(v); t[1] += sum(o["units"] for o in rows); t[2] += sum(o["units"] * o["each"] for o in rows); t[3] += sum(map(prof, rows))
        t[4] += len({o["iid"] for o in rows}); t[5] += len(rows)
        cells.append(f"{len(v):4} / {sum(map(prof, rows))/1000:8,.0f}k")
    print(f"{-d:>4} " + " | ".join(f"{c:>22}" for c in cells))
print(f"\n7-day average per day:\n{'option':34} {'visits':>6} {'offers':>6} {'units':>6} {'spent':>10} {'profit@list':>11} {'per visit':>9} {'items':>5}")
base = tot["live (floor 0.20)"]
for n, *_ in OPT:
    v, u, sp, pr, it, nf = (x / days for x in tot[n])
    print(f"{n:34} {v:6.0f} {nf:6.0f} {u:6.0f} {sp:10,.0f} {pr:11,.0f} {pr/max(v,1e-9):9,.0f} {it:5.0f}"
          + ("" if n.startswith("live") else f"   vs live: {v-base[0]/days:+.0f} visits, {pr-base[3]/days:+,.0f} profit"
             + (f" = {(pr-base[3]/days)/(v-base[0]/days):,.0f} per added visit" if abs(v-base[0]/days) >= 1 else "")))
