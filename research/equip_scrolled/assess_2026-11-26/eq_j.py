"""Subpar against good equipment (subpar.py), copies with a fair of 40k+: how they price, sell and replay as buys."""
import pickle, sys, math, collections, bisect
import numpy as np
sys.path.insert(0, "/home/bob/MapleMarket"); sys.path.insert(0, "/home/bob/MapleMarket/research/equip_scrolled/assess_2026-11-26")
import equip_feed as EF
import subpar as SP
D = pickle.load(open(sys.argv[1], "rb")); S, C = D["S"], D["C"]
M = SP.load()
DAY = 86400e3; MIN = math.log10(40000)
pc = lambda x: f"{(10 ** x - 1) * 100:+5.1f}%"
cls = lambda r: SP.classify(M, r[1], r[2], r[11], r[12], r[7], r[9], r[10])
lab = lambda r, sp: ("clean" if r[11] == r[12] else "scrolled") + (" subpar" if sp else " good")
ORDER = ["clean good", "clean subpar", "scrolled good", "scrolled subpar"]
t_mid = np.median([r[3] for r in S])
# 1. share and pricing
print("1. SALES of copies with a fair of 40k+ (3+ identical sales): sales, mesos | middle sold/fair | miss | under 10 sales: n, middle")
by = collections.defaultdict(list)
for r in S:
    if r[7] is None or r[7] < MIN: continue
    sp, _ = cls(r)
    if sp is None: continue
    by[lab(r, sp)].append((math.log10(r[4]) - r[7], r[4], r[8], r[3] > t_mid))
for k in ORDER:
    v = np.array(by[k]); th = v[v[:, 2] < 10]
    print(f"  {k:16s} {len(v):6d} {v[:,1].sum()/1e6:6.0f}M | {10**np.median(v[:,0]):.2f} | {pc(np.average(np.abs(v[:,0]), weights=v[:,1]))[1:]} | {len(th):5d}, {10**np.median(th[:,0]):.2f}")
# 2. sell speed: listed copies seen sold within 3 days, by ask / fair
sold = collections.defaultdict(list)
for r in S:
    if r[6]: sold[(r[1], r[6], r[2])].append(r[3])
t_end = max(r[3] for r in C)
bands = ((0, .8), (.8, 1.1), (1.1, 1.5), (1.5, 1e9))
sp_ = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
for r in C:
    if r[7] is None or r[7] < MIN or r[3] > t_end - 3 * DAY or not r[6]: continue
    s, _ = cls(r)
    if s is None: continue
    x = r[4] / 10 ** r[7]; b = next(i for i, (a, z) in enumerate(bands) if a <= x < z)
    hit = any(r[3] < t <= r[3] + 3 * DAY for t in sold.get((r[1], r[6], r[2]), ()))
    for kk in (b, "all"):
        sp_[lab(r, s)][kk][0] += 1; sp_[lab(r, s)][kk][1] += hit
print("\n2. LISTED COPIES SEEN SOLD WITHIN 3 DAYS, by ask / fair:      under 0.8x      0.8-1.1x      1.1-1.5x      1.5x+       all")
for k in ORDER:
    print(f"  {k:16s}" + "".join(f"{(f'{v[1]/v[0]*100:3.0f}% ({v[0]:5d})' if v[0] >= 30 else ''):>14s}" for v in (sp_[k][i] for i in range(4)))
          + f"   {sp_[k]['all'][1]/max(1, sp_[k]['all'][0])*100:3.0f}%")
# 3. replay of the buy rule (eq_h.py), by class
sales = collections.defaultdict(list)
for r in S: sales[(r[1], r[2])].append((r[3], r[4], r[5], r[6]))
sold_at = collections.defaultdict(list)
for r in S:
    if r[6]: sold_at[(r[1], r[6])].append(r[3])
listed = collections.defaultdict(list)
for r in C: listed[(r[1], r[2])].append((r[3], r[4], r[5], r[6]))
out = collections.defaultdict(list)
for r in C:
    cid, item, c, t, p, seller, serial, fair, ns = r[:9]
    if fair is None or ns < 3 or fair < math.log10(EF.MIN_FAIR) or seller in ("AMWF", "Thrifty", "Thrift", "Brahma") or t > t_end - 2 * DAY: continue
    f = 10 ** fair; L_ = listed[(item, c)]
    stood = [q for tt, q, s, ser in L_[bisect.bisect_left(L_, (t - 3 * DAY,)):bisect.bisect_left(L_, (t,))]
             if s != seller and ser != serial and not any(x < t for x in sold_at.get((item, ser), ()))]
    fu = min([f] + stood)
    if p > EF.share(fu) * fu: continue
    G = sales[(item, c)]
    nxt = [(tt, q) for tt, q, s, ser in G[bisect.bisect_right(G, (t, 1e18)):] if tt <= t + 5 * DAY and s != seller and ser != serial][:5]
    s, ratio = cls(r)
    out[lab(r, s) if s is not None else "unknown"].append((p, f, float(np.median([q for _, q in nxt])) if nxt else np.nan,
                                                          (nxt[0][0] - t) / DAY if nxt else np.nan, D["names"][item], r[11], r[12], ratio))
print("\n3. REPLAYED BUYS (11-15 to 11-23): buys, paid | lost | gain at 0.98 x later price | later sold / fair | days to the next identical sale (middle)")
for k in ORDER + ["unknown"]:
    v = np.array([x[:4] for x in out[k]], float)
    if not len(v): continue
    j = np.isfinite(v[:, 2]); g = 0.98 * v[j, 2] - v[j, 0]
    print(f"  {k:16s} {len(v):3d} {v[:,0].sum()/1e6:5.2f}M | {int((g<0).sum())} of {int(j.sum())} | {g.sum()/1e6:+5.2f}M | {np.median(v[j,2]/v[j,1]) if j.sum() else float('nan'):.2f} | {np.nanmedian(v[:,3]) if j.sum() else float('nan'):.1f} d")
for k in ("clean subpar", "scrolled subpar"):
    for x in out[k]:
        print(f"     {k}: {x[4]:24s} slots {x[5]}/{x[6]} pts/60% {x[7] if x[7] is None else round(x[7], 2)}  paid {x[0]:>9,.0f} fair {x[1]:>10,.0f} later {x[2]:>10,.0f}")
# 4. a lower fair for subpar: the middle sold/fair on the earlier half, scored on the later half
print("\n4. A FAIR CUT FOR SUBPAR, fitted on the earlier half, scored on the later (middle sold/fair, miss):")
for k in ("clean subpar", "scrolled subpar"):
    v = np.array(by[k]); e, l = v[v[:, 3] == 0], v[v[:, 3] == 1]
    cut = np.median(e[:, 0])
    print(f"  {k:16s} cut {10**cut:.2f} x fair | later half {len(l)} sales: now {10**np.median(l[:,0]):.2f}, miss {pc(np.average(np.abs(l[:,0]), weights=l[:,1]))[1:]}"
          f" -> {10**np.median(l[:,0]-cut):.2f}, miss {pc(np.average(np.abs(l[:,0]-cut), weights=l[:,1]))[1:]}")
pickle.dump(out, open(sys.argv[1].replace("eq.pkl", "eq_j.pkl"), "wb"))
