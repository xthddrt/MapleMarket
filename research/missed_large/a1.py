# Census of the 250k+ deals of the last 7 days: what became of each, by day, by kind; the star-crash night set apart.
import sys, json, collections
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
NOW = ts("2026-12-13T19:25:00Z")
deals = json.load(open(D + "deals.json"))
W = [d for d in deals if d["t"] >= NOW - 7 * 86400]
def group(d):
    o = d["outcome"]; r = (d.get("result") or "").lower()
    if d["src"] == "noorder": return "no order: sold before we read it" if "sold before" in o else "no order: thin history / other"
    if o == "bought": return "bought"
    if o == "skipped": return "order skipped on purpose (over the low line etc.)"
    if "sold_before" in o or "sold before" in r: return "ordered, sold before the buyer got there"
    if "sold_inside" in o: return "ordered, sold while the buyer was inside"
    if "no_shop" in o or "gone" in o or "not seen" in r or "wasn't" in r: return "ordered, shop or offer gone"
    if "full" in o or "full" in r: return "ordered, shop full"
    if "too_old" in o: return "ordered, no buyer took it within the hour"
    return "ordered, other: " + (r[:44] or o)
for d in W: d["g"] = group(d)
crash = lambda d: d["kind"] == "stars" and ts("2026-12-08T18:00:00Z") <= d["t"] <= ts("2026-12-09T18:00:00Z")
big = [d for d in W if d["ep"] >= BIG]
def table(rows, title):
    print(f"\n{title}: {len(rows)} deals, {sum(d['ep'] for d in rows)/1e6:.1f}M")
    c = collections.defaultdict(lambda: [0, 0.0])
    for d in rows: c[d["g"]][0] += 1; c[d["g"]][1] += d["ep"]
    for k, (n, m) in sorted(c.items(), key=lambda x: -x[1][1]): print(f"  {k[:62]:62s} {n:4d} {m/1e6:7.1f}M")
table([d for d in big if crash(d)], "STAR CRASH night (stars, 12-08 12:00 to 12-09 12:00 CST), 250k+")
real = [d for d in big if not crash(d)]
table(real, "250k+ deals of the last 7 days, the crash night's stars left out")
table([d for d in W if not crash(d)], "ALL deals of the last 7 days (any size), the crash night's stars left out")
print("\nper day (CST), 250k+ without the crash stars: deals / M | bought | no order | ordered and missed (not skipped)")
for day in sorted({cst(d["t"], "%m-%d") for d in real}):
    x = [d for d in real if cst(d["t"], "%m-%d") == day]; f = lambda p: (sum(1 for d in x if p(d)), sum(d["ep"] for d in x if p(d)) / 1e6)
    a = f(lambda d: True); b = f(lambda d: d["g"] == "bought"); c = f(lambda d: d["src"] == "noorder"); e = f(lambda d: d["src"] == "order" and d["g"] != "bought" and "skipped" not in d["g"])
    print(f"  {day}: {a[0]:3d} {a[1]:6.1f}M | {b[0]:3d} {b[1]:6.1f}M ({100*b[1]/a[1]:3.0f}%) | {c[0]:3d} {c[1]:6.1f}M | {e[0]:3d} {e[1]:6.1f}M")
print("\nall sizes per day without the crash stars: deals / M | bought share by count, by mesos")
allr = [d for d in W if not crash(d) and "skipped" not in d["g"]]
for day in sorted({cst(d["t"], "%m-%d") for d in allr}):
    x = [d for d in allr if cst(d["t"], "%m-%d") == day]; b = [d for d in x if d["g"] == "bought"]
    print(f"  {day}: {len(x):4d} {sum(d['ep'] for d in x)/1e6:6.1f}M | {100*len(b)/len(x):3.0f}% {100*sum(d['ep'] for d in b)/sum(d['ep'] for d in x):3.0f}%")
miss = [d for d in real if d["g"] != "bought" and "skipped" not in d["g"]]
print(f"\nLARGE MISSES (real): {len(miss)}, {sum(d['ep'] for d in miss)/1e6:.1f}M; by kind:", {k: (n, round(m / 1e6, 1)) for k, (n, m) in
      ((k, (sum(1 for d in miss if d['kind'] == k), sum(d['ep'] for d in miss if d['kind'] == k))) for k in sorted({d['kind'] for d in miss}))})
print("size bands of the large misses:", collections.Counter("250-500k" if d["ep"] < 5e5 else "0.5-1M" if d["ep"] < 1e6 else "1-2M" if d["ep"] < 2e6 else "2M+" for d in miss))
print("top 12 large misses:")
for d in sorted(miss, key=lambda d: -d["ep"])[:12]:
    print(f"   {cst(d['t'])} {d['ep']/1e6:5.2f}M {d['kind'][:9]:9s} {str(d['item'])[:28]:28s} {d['each']:>11,.0f} x{d['units']} fair {d['fair'] or 0:>11,.0f} | {d['g'][:44]}")
print("\n'no buyer within the hour' and 'other' large ones, by day-hour:", collections.Counter(cst(d["t"], "%m-%d %H") for d in real if "no buyer" in d["g"] or "other" in d["g"]).most_common(12))
print("results of those:", collections.Counter((d.get("result") or "")[:60] for d in real if "no buyer" in d["g"] or "other" in d["g"]).most_common(8))
