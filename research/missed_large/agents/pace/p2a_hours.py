# Stream the month's shop reads once -> hours.json: per clock hour since 12-04: reads, first reads of a shop instance,
# scrapers active (displays with a shop read in each 10 min, averaged over the hour: the measure of
# no_order_trades/per_scraper.py), and reads per machine per day. Small output, reused by the later steps.
import sys, json, collections, os
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
OUT = D + "agents/pace/"; os.makedirs(OUT, exist_ok=True)
T0 = ts("2026-12-04T06:00:00Z")
seen = set(); H = collections.defaultdict(lambda: [0, 0]); slots = collections.defaultdict(set); md = collections.defaultdict(collections.Counter); mf = collections.defaultdict(collections.Counter)
n = 0; last = None
for (i, t, ch, room, seller, sid, shop, machine) in scans():
    n += 1; last = t
    k = hash((ch, sid, shop)) if sid is not None else None
    first = k is not None and k not in seen
    if first: seen.add(k)
    if t < T0: continue
    h = int(t // 3600); H[h][0] += 1; H[h][1] += first; slots[int(t // 600)].add(machine)
    day = cst(t, "%m-%d"); md[day][machine] += 1; mf[day][machine] += first
hours = {}
for h, (r, f) in H.items():
    s = [len(slots.get(h * 6 + j, ())) for j in range(6)]
    hours[h] = {"reads": r, "first": f, "eff": sum(s) / 6, "machines": len(set().union(*[slots.get(h * 6 + j, set()) for j in range(6)]))}
json.dump({"hours": hours, "per_day_machine": {d: dict(c) for d, c in md.items()}, "first_per_day_machine": {d: dict(c) for d, c in mf.items()}, "last": last}, open(OUT + "hours.json", "w"))
print("reads", n, "last read", cst(last), "hours", len(hours))
print("per day (CST): machines with reads / reads / first reads / mean scrapers active per 10 min")
byday = collections.defaultdict(lambda: [0, 0, 0.0, 0])
for h, x in hours.items():
    d = byday[cst(h * 3600, "%m-%d")]; d[0] += x["reads"]; d[1] += x["first"]; d[2] += x["eff"]; d[3] += 1
for d in sorted(byday): print(f"  {d}: {len(md[d]):2d} / {byday[d][0]:6d} / {byday[d][1]:6d} / {byday[d][2]/byday[d][3]:5.1f} ({byday[d][3]} h)")
print("\nper hour (CST) since 12-08: active scrapers / first reads")
out = [f"{cst(h*3600,'%d %Hh')} {hours[h]['eff']:4.1f}/{hours[h]['first']:4d}" for h in sorted(hours) if h * 3600 >= ts("2026-12-08T06:00:00Z")]
for i in range(0, len(out), 8): print("   " + " | ".join(out[i:i + 8]))
print("\nlast two days, reads per machine (machines unnamed, sorted):")
for d in sorted(md)[-2:]: print("  ", d, sorted(md[d].values(), reverse=True))
