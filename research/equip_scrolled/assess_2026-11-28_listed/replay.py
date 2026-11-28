"""Every equipment copy other sellers listed (the lean state's e_copy: all equipment, 11-15 to 11-28), decided by the live
buy rule and by the simple one from what was known when it was listed, and judged by the middle of the next 5 identical
sales by others (as eq_scurve_replay.py). Saves each candidate's numbers for the tables (replay_tables.py).
    python replay.py <state.db> <out.pkl>"""
import bisect, collections, math, pickle, sqlite3, sys
sys.path.insert(0, "/home/bob/MapleMarket")
import equip_feed as EF
st = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
OURS = ("AMWF", "Thrifty", "Thrift", "Brahma")
H_, D_ = 3600e3, 86400e3
HALF = 3 * D_
sales = collections.defaultdict(list); sold_at = collections.defaultdict(list); listed = collections.defaultdict(list)
for item, c, t, p, s, ser in st.execute("SELECT item, cell, t, price, seller, serial FROM e_sale ORDER BY t, sid"):
    sales[(item, c)].append((t, p, s, ser))
    if ser: sold_at[(item, ser)].append(t)
C = []
for item, c, t, p, s, ser, fair, ns in st.execute("SELECT item, cell, t, price, seller, serial, fair, ns FROM e_copy ORDER BY t, cid"):
    listed[(item, c)].append((t, p, s, ser))
    if s not in OURS and p and p > 0:
        C.append((item, c, t, p, s, ser, fair))
t_end = max(t for g in sales.values() for t, *_ in g)
t_first = min(r[2] for r in C)
def wmed(y, w):
    o = sorted(zip(y, w)); tot = sum(w); acc = 0
    for v, x in o:
        acc += x
        if acc >= tot / 2: return v
out = []; seen = 0
for item, c, t, p, s, ser, f in C:
    if t > t_end - 48 * H_: continue
    G = sales.get((item, c))
    if not G: continue
    k = bisect.bisect_left(G, (t,))
    if k < 3: continue
    prior = [(tt, q) for tt, q, s2, ser2 in G[max(0, k - 60):k] if s2 != s and ser2 != ser]
    if len(prior) < 3: continue
    seen += 1
    p20 = prior[-20:]
    # the simple rule's fair: the sales by age (half as much every 3 days); N: the weights' sum
    w = [0.5 ** ((t - tt) / HALF) for tt, _ in prior]
    N = sum(w)
    F = 10 ** wmed([math.log10(q) for _, q in prior], w)
    raw = 10 ** f if f is not None else None   # (the lean state's fair at its first listing: the live rule's, asks blended in)
    if p > 0.8 * max(F, raw or 0): continue    # (no rule's bid reaches it: every share is 0.80 or less of a base under these)
    L = listed[(item, c)]
    stood = [q for tt, q, s2, ser2 in L[bisect.bisect_left(L, (t - 72 * H_,)):bisect.bisect_left(L, (t,))]
             if s2 != s and ser2 != ser and not any(x < t for x in sold_at.get((item, ser2), ()))]
    n3 = sum(1 for tt, _ in p20 if tt > t - 3 * D_)
    nx = [(tt, q) for tt, q, s2, ser2 in G[k:] if s2 != s and ser2 != ser][:5]
    R = sorted(q for _, q in nx)[len(nx) // 2] if nx else None
    out.append({"item": item, "t": t, "p": p, "raw": raw, "F": F, "N": N, "n": len(p20), "n3": n3, "stood": min(stood) if stood else None,
                "stood_all": sorted(stood)[:6], "age_h": (t - p20[-1][0]) / H_, "low3": min(q for _, q in p20[-3:]), "R": R,
                "next_h": (nx[0][0] - t) / H_ if nx else None, "n_next": len(nx)})
pickle.dump({"rows": out, "days": (t_end - 48 * H_ - t_first) / D_, "seen": seen}, open(sys.argv[2], "wb"))
print(f"{len(C):,} listed copies; {seen:,} with 3+ identical sales by others before; {len(out):,} priced at or under 0.8 of a fair; "
      f"{(t_end - 48 * H_ - t_first) / D_:.1f} days of offers")
