"""Would a minimum of 5 identical sales keep bad buys out? Every listed copy the buy rule would have taken (fair 40k+, 3+
identical sales, ask at or under the S-curve bid on the lower of fair and the cheapest identical copy another seller listed
in the 3 days before and not seen sold), by its number of identical sales, against what identical copies sold for AFTER it
(the middle of the next 5 sales by others within 5 days)."""
import pickle, sys, math, collections, bisect
import numpy as np
sys.path.insert(0, "/home/bob/MapleMarket")
import equip_feed as EF
D = pickle.load(open(sys.argv[1], "rb")); S, C = D["S"], D["C"]
DAY = 86400e3
sales = collections.defaultdict(list)      # group -> [(t, price, seller, serial)]
for r in S: sales[(r[1], r[2])].append((r[3], r[4], r[5], r[6]))
sold_at = collections.defaultdict(list)
for r in S:
    if r[6]: sold_at[(r[1], r[6])].append(r[3])
listed = collections.defaultdict(list)     # group -> [(t, price, seller, serial)] copies at first listing
for r in C: listed[(r[1], r[2])].append((r[3], r[4], r[5], r[6]))
t_end = max(r[3] for r in C)
out = collections.defaultdict(list)
for r in C:
    cid, item, c, t, p, seller, serial, fair, ns = r[:9]
    if fair is None or ns < 3 or fair < math.log10(EF.MIN_FAIR) or seller in ("AMWF", "Thrifty", "Thrift", "Brahma") or t > t_end - 2 * DAY: continue
    f = 10 ** fair
    L = listed[(item, c)]
    stood = [q for tt, q, s, ser in L[bisect.bisect_left(L, (t - 3 * DAY,)):bisect.bisect_left(L, (t,))]
             if s != seller and ser != serial and not any(x < t for x in sold_at.get((item, ser), ()))]
    fu = min([f] + stood)
    if p > EF.share(fu) * fu: continue
    G = sales[(item, c)]
    nxt = [q for tt, q, s, ser in G[bisect.bisect_right(G, (t, 1e18)):] if tt <= t + 5 * DAY and s != seller and ser != serial][:5]
    out["3-4" if ns < 5 else "5-9" if ns < 10 else "10-19" if ns < 20 else "20"].append(
        (p, f, fu, float(np.median(nxt)) if nxt else np.nan, len(stood), D["names"][item], c))
print("identical sales | buys | paid | no later sale to judge | of the judged: lost money | gain at 0.98 x later price | later price / fair (middle) | buys over 3x gain")
tot = []
for k in ("3-4", "5-9", "10-19", "20"):
    v = np.array([x[:5] for x in out[k]], float)
    if not len(v): continue
    j = np.isfinite(v[:, 3]); g = 0.98 * v[j, 3] - v[j, 0]
    print(f"  {k:6s} {len(v):4d} buys  paid {v[:,0].sum()/1e6:6.2f}M   not judged {int((~j).sum()):3d} ({v[~j,0].sum()/1e6:5.2f}M)   lost {int((g < 0).sum()):2d} of {int(j.sum()):3d} ({-g[g<0].sum()/1e6:5.2f}M)"
          f"   gain {g.sum()/1e6:+7.2f}M   later/fair {np.median(v[j,3]/v[j,1]):.2f}   later/price {np.median(v[j,3]/v[j,0]):.1f}x")
for k in ("3-4", "5-9"):
    print(f"\nthe {k} buys that lost, and the 5 biggest wins:")
    rows = [(0.98 * x[3] - x[0], x) for x in out[k] if np.isfinite(x[3])]
    for g, x in sorted(rows)[:8]:
        if g < 0: print(f"   LOST {g:>11,.0f}  {x[5]:28s} paid {x[0]:>10,.0f}  fair {x[1]:>11,.0f}  later sold {x[3]:>11,.0f}")
    for g, x in sorted(rows)[-5:]:
        print(f"   won  {g:>11,.0f}  {x[5]:28s} paid {x[0]:>10,.0f}  fair {x[1]:>11,.0f}  later sold {x[3]:>11,.0f}")
