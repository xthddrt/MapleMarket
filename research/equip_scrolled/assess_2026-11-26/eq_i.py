"""A freshness filter: the newest identical sale (by another seller) no older than 48 hours. On every sale (how good is the
fair with / without a fresh sale) and on the buys the rule would have made (eq_h.py's replay)."""
import pickle, sys, math, collections, bisect
import numpy as np
sys.path.insert(0, "/home/bob/MapleMarket")
import equip_feed as EF
D = pickle.load(open(sys.argv[1], "rb")); S, C = D["S"], D["C"]
A = pickle.load(open(sys.argv[1].replace("eq.pkl", "eq_a.pkl"), "rb"))
DAY = 86400e3
pc = lambda x: f"{(10 ** x - 1) * 100:+6.1f}%"
P, Y, F, n, new = A[:, 0], A[:, 1], A[:, 4], A[:, 7], A[:, 9]
big = F >= math.log10(40000); d = Y - F
print("EVERY SALE of a 40k+ copy with 3+ identical sales: sales, mesos | middle sold/fair | miss")
def line(nm, m):
    print(f"  {nm:34s} {int(m.sum()):6d} {P[m].sum()/1e6:6.0f}M | {10**np.median(d[m]):.2f} | {pc(np.average(np.abs(d[m]), weights=P[m]))[1:]}")
for lo, hi in ((3, 9), (10, 19), (20, 20)):
    for a, b, nm in ((0, 2, "newest sale within 48 h"), (2, 99, "newest sale older than 48 h")):
        line(f"{lo}-{hi} sales, {nm}", big & (n >= lo) & (n <= hi) & (new >= a) & (new < b))
for a, b in ((0, .5), (.5, 1), (1, 2), (2, 3), (3, 5), (5, 99)):
    line(f"3-9 sales, newest {a}-{b} d old", big & (n < 10) & (new >= a) & (new < b))
sales = collections.defaultdict(list)
for r in S: sales[(r[1], r[2])].append((r[3], r[4], r[5], r[6]))
sold_at = collections.defaultdict(list)
for r in S:
    if r[6]: sold_at[(r[1], r[6])].append(r[3])
listed = collections.defaultdict(list)
for r in C: listed[(r[1], r[2])].append((r[3], r[4], r[5], r[6]))
t_end = max(r[3] for r in C)
buys = []
for r in C:
    cid, item, c, t, p, seller, serial, fair, ns = r[:9]
    if fair is None or ns < 3 or fair < math.log10(EF.MIN_FAIR) or seller in ("AMWF", "Thrifty", "Thrift", "Brahma") or t > t_end - 2 * DAY: continue
    f = 10 ** fair
    L = listed[(item, c)]
    stood = [q for tt, q, s, ser in L[bisect.bisect_left(L, (t - 3 * DAY,)):bisect.bisect_left(L, (t,))]
             if s != seller and ser != serial and not any(x < t for x in sold_at.get((item, ser), ()))]
    fu = min([f] + stood)
    if p > EF.share(fu) * fu: continue
    G = sales[(item, c)]; k = bisect.bisect_left(G, (t,))
    prior = [tt for tt, q, s, ser in G[:k] if s != seller and ser != serial]
    nxt = [q for tt, q, s, ser in G[bisect.bisect_right(G, (t, 1e18)):] if tt <= t + 5 * DAY and s != seller and ser != serial][:5]
    buys.append((p, f, float(np.median(nxt)) if nxt else np.nan, ns, (t - prior[-1]) / DAY if prior else 99, D["names"][item]))
B = np.array([b[:5] for b in buys], float)
print(f"\nTHE {len(B)} BUYS the rule would have made: buys, paid | judged, lost | gain | later sold / fair (middle)")
def bl(nm, m):
    j = m & np.isfinite(B[:, 2]); g = 0.98 * B[j, 2] - B[j, 0]
    print(f"  {nm:30s} {int(m.sum()):3d} {B[m,0].sum()/1e6:5.2f}M | {int(j.sum()):3d} judged, {int((g<0).sum())} lost | {g.sum()/1e6:+6.2f}M | {np.median(B[j,2]/B[j,1]) if j.sum() else float('nan'):.2f}")
bl("all", np.ones(len(B), bool))
bl("newest sale within 48 h", B[:, 4] <= 2)
bl("newest sale older than 48 h", B[:, 4] > 2)
bl("3-9 sales, within 48 h", (B[:, 3] < 10) & (B[:, 4] <= 2))
bl("3-9 sales, older than 48 h", (B[:, 3] < 10) & (B[:, 4] > 2))
bl("3-4 sales, within 48 h", (B[:, 3] < 5) & (B[:, 4] <= 2))
bl("3-4 sales, older than 48 h", (B[:, 3] < 5) & (B[:, 4] > 2))
print("\nthe buys with the newest sale older than 48 h:")
for b in sorted(buys, key=lambda b: -b[4]):
    if b[4] > 2: print(f"   {b[5]:26s} {int(b[3]):2d} sales, newest {b[4]:4.1f} d old  paid {b[0]:>9,.0f}  fair {b[1]:>10,.0f}  later sold {b[2]:>10,.0f}")
