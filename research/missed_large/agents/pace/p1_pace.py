# (1) Fleet pace: the gap between a room's visits before and after the fleet grew (about 12-13 03:00 CST), from the two
# days of room visits. Streams the C rows only (one day at a time). Prints tables; writes pace_rooms.json for later steps.
import sys, json, collections, gzip, csv, os, statistics as st
sys.path.insert(0, "/home/bob/MapleMarket/research/missed_large"); from ml import *
OUT = D + "agents/pace/"; os.makedirs(OUT, exist_ok=True)
GROW = ts("2026-12-13T09:00:00Z")          # 03:00 CST
def load(name, lo, hi):
    V = []
    for r in csv.reader(gzip.open(D + name + ".csv.gz", "rt", newline="")):
        if r[0] != "C": continue
        t = ts(r[2])
        if not (lo <= t <= hi): continue
        V.append((t, ts(r[3]) or t, int(r[4]), int(r[5]), int(r[6] or 0), int(r[7] or 0), int(r[8]) if r[8] else -1, int(r[9]) if r[9] else -1, r[10]))
    V.sort(); return V     # t, t_end, channel, room, found, logged, n_server, known, machine
def q(xs, p):
    xs = sorted(xs); return xs[min(int(p * len(xs)), len(xs) - 1)] if xs else float("nan")
def gaps_of(V):
    """(gap since the room's visit before, visit, the visit before) per visit; a room's first visit is left out."""
    last = {}; out = []
    for v in V:
        k = (v[2], v[3]); p = last.get(k); last[k] = v
        if p is not None: out.append((v[0] - p[0], v, p))
    return out
def summary(title, V):
    G = gaps_of(V); g = [x[0] / 60 for x in G]
    hrs = (V[-1][0] - V[0][0]) / 3600
    mach = collections.Counter(v[8] for v in V)
    # machines active per 10 minutes (a display with a room visit in the slot), averaged
    slots = collections.defaultdict(set)
    for v in V: slots[int(v[0] // 600)].add(v[8])
    eff = st.mean(len(s) for s in slots.values())
    w = [(x[0] / 60, x[1][5]) for x in G if x[1][5] > 0]          # gap as a newly read shop meets it (weight = shops read in the visit)
    tw = sum(w_ for _, w_ in w); ws = sorted(w); c = 0; wmed = None
    for a, b in ws:
        c += b
        if c >= tw / 2: wmed = a; break
    wmean = sum(a * b for a, b in w) / tw
    lb = sum(x * x for x in g) / sum(g)                               # gap as a random moment meets it (length-biased mean)
    print(f"\n== {title}: {cst(V[0][0])} .. {cst(V[-1][0])} ({hrs:.1f} h) | scraper PCs seen {len(mach)}, active per 10 min {eff:.1f} | room visits {len(V)} ({len(V)/hrs:.0f}/h, {len(V)/hrs/eff:.0f} per active scraper-hour)")
    print(f"   gap between a room's visits (min): median {q(g,.5):.2f}, mean {st.mean(g):.2f}, 25% {q(g,.25):.2f}, 75% {q(g,.75):.2f}, 90% {q(g,.9):.2f}, 99% {q(g,.99):.2f} | over 6 min {100*sum(x>6 for x in g)/len(g):.1f}%, over 10 min {100*sum(x>10 for x in g)/len(g):.1f}%, under 1 min {100*sum(x<1 for x in g)/len(g):.2f}% (n {len(g)})")
    print(f"   as a newly read shop meets it (weighted by shops read in the visit, {tw} shops): median {wmed:.2f}, mean {wmean:.2f} | as a random moment meets it: {lb:.2f} (mean wait to the next visit {lb/2:.2f})")
    return G
def by(title, G, key, show=None):
    d = collections.defaultdict(list)
    for x in G: d[key(x)].append(x[0] / 60)
    return {k: (len(v), q(v, .5), st.mean(v), q(v, .9)) for k, v in d.items()}
lo, hi = ts("2026-12-12T19:20:00Z"), ts("2026-12-13T19:25:00Z")
V = load("crawls_25h", lo, hi)
# when did the fleet grow: scraper PCs with a visit, per hour
print("12-12/13 day, per hour (CST): scraper PCs with a room visit / room visits / visits per PC")
hh = collections.defaultdict(lambda: [set(), 0])
for v in V: h = hh[int(v[0] // 3600)]; h[0].add(v[8]); h[1] += 1
print("   " + " | ".join(f"{cst(h*3600,'%d %Hh')} {len(x[0]):2d}/{x[1]:5d}/{x[1]/len(x[0]):4.0f}" for h, x in sorted(hh.items())))
first_seen = {}
for v in V: first_seen.setdefault(v[8], v[0])
new = sorted((t, m) for m, t in first_seen.items() if t > V[0][0] + 3600)
print("   scraper PCs whose first visit of the day came later than its first hour:", [(cst(t), "PC") for t, m in new])
before = [v for v in V if v[0] < GROW]; after = [v for v in V if v[0] >= GROW + 1800]     # (30 min to settle)
Gb = summary("BEFORE (17 scrapers)", before); Ga = summary("AFTER (26 scrapers), from 03:30", after)
V9 = load("crawls_1209", ts("2026-12-08T15:00:00Z"), ts("2026-12-09T15:00:00Z"))
G9 = summary("12-08/09 day (15-17 scrapers)", V9)
same = [v for v in V9 if (ts("2026-12-09T09:30:00Z") <= v[0] <= ts("2026-12-09T15:00:00Z")) or v[0] <= ts("2026-12-08T19:25:00Z")]
summary("12-08/09 day, the same clock hours as AFTER (03:30-13:25 CST)", same)
# rooms: all faster, or only some?
rb = by("", Gb, lambda x: (x[1][2], x[1][3])); ra = by("", Ga, lambda x: (x[1][2], x[1][3]))
rooms = sorted(set(rb) & set(ra)); ratio = sorted(ra[k][1] / rb[k][1] for k in rooms if rb[k][0] >= 10 and ra[k][0] >= 10)
print(f"\nper (channel, room), median gap after / before: rooms with 10+ gaps in both {len(ratio)} of {len(set(rb) | set(ra))} seen; ratio 10% {q(ratio,.1):.2f}, 25% {q(ratio,.25):.2f}, median {q(ratio,.5):.2f}, 75% {q(ratio,.75):.2f}, 90% {q(ratio,.9):.2f}; faster (ratio < 0.9): {100*sum(r<0.9 for r in ratio)/len(ratio):.0f}%, slower (> 1.1): {100*sum(r>1.1 for r in ratio)/len(ratio):.0f}%")
# rooms by how often they were visited before (the skip rule's tiers show as the room's median gap)
def tier(m): return "a every pass (median gap < 6 min)" if m < 6 else "b every 2nd-3rd (6-15 min)" if m < 15 else "c rare (15+ min)"
tb = collections.defaultdict(list)
for k in rooms: tb[tier(rb[k][1])].append(k)
shops_b = collections.Counter(); shops_a = collections.Counter()
for x in Gb: shops_b[(x[1][2], x[1][3])] += x[1][5]
for x in Ga: shops_a[(x[1][2], x[1][3])] += x[1][5]
print("rooms by their pace BEFORE: rooms | share of shops read before / after | median of the rooms' median gap before -> after | mean gap before -> after")
for t_, ks in sorted(tb.items()):
    print(f"   {t_:36s} {len(ks):4d} | {100*sum(shops_b[k] for k in ks)/sum(shops_b.values()):4.1f}% / {100*sum(shops_a[k] for k in ks)/sum(shops_a.values()):4.1f}% | {st.median(rb[k][1] for k in ks):5.2f} -> {st.median(ra[k][1] for k in ks):5.2f} | {st.mean(rb[k][2] for k in ks):5.2f} -> {st.mean(ra[k][2] for k in ks):5.2f}")
for nm, key in (("room number", lambda x: x[1][3]), ("channel", lambda x: x[1][2])):
    b_ = by("", Gb, key); a_ = by("", Ga, key)
    print(f"by {nm}: median gap before -> after (min), visits after")
    out = [f"{k:2d}: {b_[k][1]:4.1f}->{a_[k][1]:4.1f} ({a_[k][0]})" for k in sorted(set(b_) & set(a_))]
    for i in range(0, len(out), 6): print("   " + " | ".join(out[i:i + 6]))
# overlap and stalls
def overlap(title, V, G):
    n = len(G); dup60 = sum(1 for x in G if x[0] < 60 and x[1][8] != x[2][8]); dup120 = sum(1 for x in G if x[0] < 120 and x[1][8] != x[2][8])
    same_m = sum(1 for x in G if x[0] < 120 and x[1][8] == x[2][8])
    # a channel pass = one PC's consecutive visits in one channel; two PCs in a channel at once = an overlap
    per = collections.defaultdict(list)
    for v in V: per[v[8]].append(v)
    passes = []; chg = []
    for m, vs in per.items():
        s = vs[0]; prev = vs[0]; k = 1
        for v in vs[1:]:
            if v[2] != prev[2] or v[0] - prev[1] > 120:
                passes.append((s[0], prev[1], s[2], m, k)); chg.append(v[0] - prev[1]); s = v; k = 0
            k += 1; prev = v
        passes.append((s[0], prev[1], s[2], m, k))
    bych = collections.defaultdict(list)
    for p in passes: bych[p[2]].append(p)
    ov = 0
    for ch, ps in bych.items():
        ps.sort()
        for i in range(1, len(ps)):
            j = i - 1
            while j >= 0 and i - j < 6:
                if ps[j][1] > ps[i][0] + 2 and ps[j][3] != ps[i][3]: ov += 1; break
                j -= 1
    dur = [p[1] - p[0] for p in passes]; nroom = [p[4] for p in passes]
    print(f"   {title}: a room visited again within 60 s / 120 s by ANOTHER PC: {100*dup60/n:.2f}% / {100*dup120/n:.2f}% of visits; by the same PC within 120 s: {100*same_m/n:.2f}%")
    print(f"      channel passes {len(passes)}: median {q(dur,.5):.0f} s for {q(nroom,.5)} rooms (mean {st.mean(nroom):.1f} rooms); started while another PC was still in that channel: {100*ov/len(passes):.1f}%")
    print(f"      between a PC's passes (leaving one channel -> first room of the next): median {q(chg,.5):.0f} s, 75% {q(chg,.75):.0f} s, 90% {q(chg,.9):.0f} s, over 60 s {100*sum(c>60 for c in chg)/len(chg):.1f}%, over 5 min {100*sum(c>300 for c in chg)/len(chg):.2f}%")
    hrs = (V[-1][0] - V[0][0]) / 3600
    pm = sorted(len(vs) / hrs for vs in per.values())
    print(f"      room visits per PC per hour of the period: min {pm[0]:.0f}, 25% {q(pm,.25):.0f}, median {q(pm,.5):.0f}, 75% {q(pm,.75):.0f}, max {pm[-1]:.0f} (PCs {len(pm)}); passes per PC-hour {len(passes)/hrs/len(pm):.1f}")
    return passes
print("\noverlap and stalls")
overlap("12-08/09 day", V9, G9); Pb = overlap("BEFORE", before, Gb); Pa = overlap("AFTER", after, Ga)
# how often is each channel passed
for nm, P, V_ in (("BEFORE", Pb, before), ("AFTER", Pa, after)):
    hrs = (V_[-1][0] - V_[0][0]) / 3600; c = collections.Counter(p[2] for p in P if p[4] >= 3)
    x = sorted(hrs * 60 / n for n in c.values())
    print(f"   {nm}: minutes between passes of a channel (passes of 3+ rooms): best channel {x[0]:.2f}, median {q(x,.5):.2f}, worst {x[-1]:.2f}; channels {len(c)}")
json.dump({"before": {f"{k[0]}-{k[1]}": rb[k] for k in rb}, "after": {f"{k[0]}-{k[1]}": ra[k] for k in ra}}, open(OUT + "pace_rooms.json", "w"))
