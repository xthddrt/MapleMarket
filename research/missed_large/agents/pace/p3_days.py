# (3) What moves the daily share bought (12-06 .. 12-13): deals per 1,000 first reads, the 12-09 patch, hour of day, kinds,
# depth of the mispricing, a few giant deals, the buyer's own losses, competition. Crash stars / skipped / thin left out.
import sys, json, math, collections, statistics as st
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large/agents/pace"); from pc import *
X = [d for d in load() if d["t"] >= ts("2026-12-06T06:00:00Z")]
hj = json.load(open(OUT + "hours.json")); hours = {int(h): v for h, v in hj["hours"].items()}
def seg(d):
    if d["day"] == "12-09": return "12-09 pre-patch" if d["t"] < PATCH0 else "12-09 post-patch"
    if d["day"] == "12-13": return "12-13 a (to 03:30)" if d["t"] < RAMP1 else "12-13 b (25 scr.)"
    return d["day"]
def seg_h(h):
    t = h * 3600 + 1800; dd = cst(t, "%m-%d")
    if dd == "12-09": return "12-09 pre-patch" if t < PATCH0 else "12-09 post-patch"
    if dd == "12-13": return "12-13 a (to 03:30)" if t < RAMP1 else "12-13 b (25 scr.)"
    return dd
for d in X: d["seg"] = seg(d); d["depth"] = d["each"] / d["fair"] if d.get("fair") else None
segs = sorted({d["seg"] for d in X})
fr = collections.Counter(); eff = collections.defaultdict(list)
for h, v in hours.items():
    if h * 3600 >= ts("2026-12-06T06:00:00Z"): fr[seg_h(h)] += v["first"]; eff[seg_h(h)].append(v["eff"])
def sh(q, flag, mes=False):
    if not q: return float("nan")
    return 100 * (sum(d["ep"] for d in q if d[flag]) / sum(d["ep"] for d in q) if mes else sum(d[flag] for d in q) / len(q))
print("A. PER DAY (CST). scr = scrapers active; /1000 = deals per 1,000 first reads of a shop; un = read unsold, bt = bought (% by count / by mesos)")
print("   day                 scr  first reads | ALL n  /1000   un c/m    bt c/m | LARGE n     M  /1000   un c/m    bt c/m | top3 share of large M | bt M without top 3 | bought given ordered (large, c/m)")
rows = {}
for s in segs:
    q = [d for d in X if d["seg"] == s]; b = sorted([d for d in q if d["big"]], key=lambda d: -d["ep"]); M = sum(d["ep"] for d in b); rest = b[3:]
    o = [d for d in b if d["unsold"]]
    rows[s] = (len(q), sh(q, "unsold"), sh(b, "got", True), len(b), M)
    print(f"   {s:19s} {st.mean(eff[s]):4.1f} {fr[s]:6d} | {len(q):4d} {1000*len(q)/fr[s]:5.1f}  {sh(q,'unsold'):3.0f}/{sh(q,'unsold',1):3.0f}  {sh(q,'got'):3.0f}/{sh(q,'got',1):3.0f} | {len(b):3d} {M/1e6:6.1f} {1000*len(b)/fr[s]:5.2f}  {sh(b,'unsold'):3.0f}/{sh(b,'unsold',1):3.0f}  {sh(b,'got'):3.0f}/{sh(b,'got',1):3.0f} | {100*sum(d['ep'] for d in b[:3])/M:3.0f}% | {sh(rest,'got',1):3.0f}% | {sh(o,'got'):3.0f}/{sh(o,'got',1):3.0f} (n {len(o)})")
print("\n   the three largest deals of each day (M, kind, item, price / fair, what happened):")
for s in segs:
    b = sorted([d for d in X if d["seg"] == s and d["big"]], key=lambda d: -d["ep"])[:3]
    print(f"   {s:19s} " + " ; ".join(f"{d['ep']/1e6:.1f}M {d['kind'][:5]} {str(d['item'])[:22]} x{d['units']} at {d['depth']:.2f} -> {'bought' if d['got'] else ('ordered, lost' if d['unsold'] else 'sold before read')}" for d in b))
# B. where the ordered ones were lost
def lossgroup(d):
    o = d["outcome"]; r = (d.get("result") or "").lower()
    if o == "bought": return "bought"
    if "sold_before" in o or "sold before" in r: return "sold before the buyer got in"
    if "sold_inside" in o: return "sold while the buyer was inside"
    if "no_shop" in o or "gone" in o or "relisted" in o or "not seen" in r: return "shop / offer gone or relisted"
    if "too_old" in o: return "no buyer took it within the hour"
    if "no_packets" in o or "not_tried" in o: return "no_packets / not_tried"
    if "full" in o: return "shop full"
    return "other (mesos, account, switch)"
print("\nB. ORDERED DEALS: what became of them, per day (all sizes count | large count, M)")
G = ["bought", "sold before the buyer got in", "sold while the buyer was inside", "shop / offer gone or relisted", "shop full", "no buyer took it within the hour", "no_packets / not_tried", "other (mesos, account, switch)"]
print("   " + " " * 19 + " | ".join(g[:20].ljust(20) for g in G))
for s in segs:
    q = [d for d in X if d["seg"] == s and d["unsold"]]; c = collections.Counter(lossgroup(d) for d in q); cb = collections.Counter(lossgroup(d) for d in q if d["big"])
    mb = collections.Counter();
    for d in q:
        if d["big"]: mb[lossgroup(d)] += d["ep"]
    print(f"   {s:19s}" + " | ".join(f"{c[g]:4d} | {cb[g]:2d} {mb[g]/1e6:5.1f}M".ljust(20) for g in G))
np_ = [d for d in X if d["unsold"] and lossgroup(d) in ("no_packets / not_tried", "no buyer took it within the hour", "other (mesos, account, switch)")]
print("   results of the no_packets / too_old / other ones:", collections.Counter((d.get("result") or "")[:44] for d in np_).most_common(10))
print("   by day-hour (top 10):", collections.Counter(cst(d["t"], "%m-%d %Hh") for d in np_).most_common(10))
# C. kinds
print("\nC. BY KIND, 12-06 .. 12-13 pooled: n | read unsold | bought | large n, M | large unsold (count) | large bought (mesos)")
for k in sorted({d["kind"] for d in X}):
    q = [d for d in X if d["kind"] == k]; b = [d for d in q if d["big"]]
    print(f"   {k:12s} {len(q):4d} | {pct(wilson(sum(d['unsold'] for d in q), len(q)))} | {sh(q,'got'):3.0f}% | {len(b):3d} {sum(d['ep'] for d in b)/1e6:6.1f}M | {pct(wilson(sum(d['unsold'] for d in b), len(b))) if b else '-'} | {sh(b,'got',1):3.0f}%")
print("   share of each day's deals by kind (count %), then of the large mesos (%):"); kinds = sorted({d["kind"] for d in X})
for s in segs:
    q = [d for d in X if d["seg"] == s]; b = [d for d in q if d["big"]]; M = sum(d["ep"] for d in b)
    print(f"   {s:19s} " + " ".join(f"{k[:6]} {100*sum(1 for d in q if d['kind']==k)/len(q):3.0f}" for k in kinds) + "  ||  " + " ".join(f"{k[:6]} {100*sum(d['ep'] for d in b if d['kind']==k)/M:3.0f}" for k in kinds))
# D. depth of the mispricing (price / fair)
def band(x): return "?" if x is None else "a under 0.25" if x < .25 else "b 0.25-0.5" if x < .5 else "c 0.5-0.7" if x < .7 else "d 0.7+"
print("\nD. BY DEPTH (price / our fair), pooled: n | read unsold | large n | large read unsold")
for bnd in sorted({band(d["depth"]) for d in X}):
    q = [d for d in X if band(d["depth"]) == bnd]; b = [d for d in q if d["big"]]
    print(f"   {bnd:14s} {len(q):4d} | {pct(wilson(sum(d['unsold'] for d in q), len(q)))} | {len(b):3d} | {pct(wilson(sum(d['unsold'] for d in b), len(b))) if b else '-'}")
print("   per day: share of the deals that are deep (under 0.5 of fair) | read unsold among deep | among shallow (0.5+) | deep deals per 1,000 first reads | shallow per 1,000")
for s in segs:
    q = [d for d in X if d["seg"] == s and d["depth"] is not None]; dp = [d for d in q if d["depth"] < .5]; sl = [d for d in q if d["depth"] >= .5]
    print(f"   {s:19s} {100*len(dp)/len(q):3.0f}% | {pct(wilson(sum(d['unsold'] for d in dp), len(dp)))} n {len(dp):3d} | {pct(wilson(sum(d['unsold'] for d in sl), len(sl)))} n {len(sl):3d} | {1000*len(dp)/fr[s]:4.2f} | {1000*len(sl)/fr[s]:5.2f}")
# E. the same item flagged again and again in a day (a lagging fair rather than a slip of the seller)
print("\nE. REPEAT ITEMS: deals of items flagged 5+ times that day (a fair that lags the market shows up as many sellers 'underpricing' one item)")
for s in segs:
    q = [d for d in X if d["seg"] == s]; c = collections.Counter(d["item"] for d in q); rp = [d for d in q if c[d["item"]] >= 5]; on = [d for d in q if c[d["item"]] < 5]
    top = ", ".join(f"{str(i)[:20]} {n}" for i, n in c.most_common(3))
    print(f"   {s:19s} {100*len(rp)/len(q):3.0f}% of deals ({len(rp):3d}), read unsold {sh(rp,'unsold'):3.0f}% vs {sh(on,'unsold'):3.0f}% for the rest (n {len(on)}) | top: {top}")
# F. hour of day
print("\nF. BY CLOCK HOUR (CST), 12-06 .. 12-13 00:30 pooled (15-17 scrapers): deals | per 1,000 first reads | read unsold | large n | large read unsold")
Xb = [d for d in X if d["t"] < RAMP0]; frh = collections.Counter()
for h, v in hours.items():
    if ts("2026-12-06T06:00:00Z") <= h * 3600 < RAMP0: frh[int(cst(h * 3600, "%H")) // 3] += v["first"]
for blk in range(8):
    q = [d for d in Xb if d["hour"] // 3 == blk]; b = [d for d in q if d["big"]]
    print(f"   {3*blk:02d}-{3*blk+3:02d}h {len(q):4d} | {1000*len(q)/frh[blk]:5.2f} | {pct(wilson(sum(d['unsold'] for d in q), len(q)))} | {len(b):3d} | {pct(wilson(sum(d['unsold'] for d in b), len(b)))}")
# G. standardised daily shares: what is left of the swings once the mix is held fixed
print("\nG. DAILY SHARE OF LARGE MESOS BOUGHT, raw and with pieces taken out")
def std_share(q, key, ref):
    tot = 0.0; w = 0.0
    for k, wk in ref.items():
        r = [d for d in q if key(d) == k]
        if r: tot += wk * sum(d["got"] for d in r) / len(r); w += wk
    return 100 * tot / w if w else float("nan")
allb = [d for d in X if d["big"]]
refk = {k: v / len(allb) for k, v in collections.Counter(d["kind"] for d in allb).items()}
refd = {k: v / len(allb) for k, v in collections.Counter(band(d["depth"]) for d in allb).items()}
out = collections.defaultdict(list)
for s in segs:
    b = sorted([d for d in X if d["seg"] == s and d["big"]], key=lambda d: -d["ep"])
    if len(b) < 15: continue
    cap = [dict(d, ep=min(d["ep"], 1e6)) for d in b]
    v = (sh(b, "got", 1), sh(b[3:], "got", 1), sh(cap, "got", 1), sh(b, "got"), std_share(b, lambda d: d["kind"], refk), std_share(b, lambda d: band(d["depth"]), refd), sh(b, "unsold"), sh([d for d in b if d["unsold"]], "got"))
    for i, x in enumerate(v): out[i].append(x)
    print(f"   {s:19s} n {len(b):3d}: by mesos {v[0]:3.0f}% | without the top 3 {v[1]:3.0f}% | each deal capped at 1M {v[2]:3.0f}% | by count {v[3]:3.0f}% | count, kinds held at the average mix {v[4]:3.0f}% | count, depth bands held {v[5]:3.0f}% | read unsold {v[6]:3.0f}% | bought of those ordered {v[7]:3.0f}%")
names = ["by mesos", "without the top 3", "capped at 1M", "by count", "kinds held", "depth held", "read unsold (count)", "bought of ordered"]
print("   spread across the days (SD, points): " + " | ".join(f"{names[i]} {st.pstdev(v):.1f}" for i, v in out.items()))
# expected spread from luck alone (binomial by count; by mesos via the deals' sizes)
for s in segs:
    b = [d for d in X if d["seg"] == s and d["big"]]
    if len(b) < 15: continue
    p = 0.55; M = sum(d["ep"] for d in b); neff = M * M / sum(d["ep"] ** 2 for d in b)
    print(f"   {s:19s} luck alone would move the day's share by about +-{100*math.sqrt(p*(1-p)/len(b)):.0f} pts by count (n {len(b)}), +-{100*math.sqrt(p*(1-p)/neff):.0f} pts by mesos (the mesos sit in the equal of {neff:.0f} same-size deals)")
