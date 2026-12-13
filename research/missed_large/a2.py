# Per scraper PC: shop reads against the deals its reads produced (orders, and no-orders), last 3 days. And the fleet's pace.
import sys, json, collections
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
NOW = ts("2026-12-13T19:25:00Z")
deals = json.load(open(D + "deals.json"))
reads = collections.defaultdict(collections.Counter); firsts = collections.defaultdict(collections.Counter); seen = set()
for (i, t, ch, room, seller, sid, shop, machine) in scans(NOW - 5 * 86400):
    day = cst(t, "%m-%d")
    if t >= NOW - 3 * 86400: reads[machine][day] += 1
    k = (ch, sid, shop)
    if k not in seen:
        seen.add(k)
        if t >= NOW - 3 * 86400: firsts[machine][day] += 1
dl = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0, 0.0]))
for d in deals:
    if d["t"] < NOW - 3 * 86400: continue
    m = d.get("machine") or d.get("scan_machine") or "?"; x = dl[m][cst(d["t"], "%m-%d")]
    x[0 if d["src"] == "order" else 1] += 1; x[2] += d["ep"]
days = sorted({dd for m in reads for dd in reads[m]})
print("machine: per day reads / first reads of a shop / orders / no-orders"); tot = collections.defaultdict(lambda: [0, 0, 0, 0])
for m in sorted(reads, key=lambda m: -sum(reads[m].values())):
    row = []
    for dd in days:
        o = dl[m][dd]; row.append(f"{reads[m][dd]:5d}/{firsts[m][dd]:4d}/{o[0]:3d}/{o[1]:3d}")
        for j, v in enumerate((reads[m][dd], firsts[m][dd], o[0], o[1])): tot[dd][j] += v
    print(f"  {m[:18]:18s} " + "  ".join(row))
print("  TOTAL              " + "  ".join(f"{tot[dd][0]:5d}/{tot[dd][1]:4d}/{tot[dd][2]:3d}/{tot[dd][3]:3d}" for dd in days), " days:", days)
print("deals per 1,000 first reads by day:", {dd: round(1000 * (tot[dd][2] + tot[dd][3]) / max(tot[dd][1], 1), 1) for dd in days})
ws = json.load(open(D + "winstats.json"))
for name, w in ws.items():
    print(f"\n{name}: by hour (CST): scraper PCs / room visits / median gap between a room's visits (min) / share of gaps over 6 min")
    out = []
    for h, x in sorted(w["hours"].items(), key=lambda kv: int(kv[0])):
        g = x["gaps30s"]; n = sum(g)
        if n < 200: continue
        c = 0; med = None
        for i, v in enumerate(g):
            c += v
            if c >= n / 2: med = (i + 0.5) / 2; break
        out.append(f"{cst(int(h) * 3600, '%d %Hh')}: {x['machines']:2d} / {x['visits']:5d} / {med:4.1f} / {100 * sum(g[12:]) / n:3.0f}%")
    for i in range(0, len(out), 3): print("   " + "   |   ".join(out[i:i + 3]))
