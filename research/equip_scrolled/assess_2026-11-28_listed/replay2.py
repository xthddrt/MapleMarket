"""The replay on the whole listing history: every equipment copy's first listing AND each later price cut (events.py), with
what was known then: the identical sales before, the cheapest identical copy seen listed in the 3 days before and not
sold (at its latest price), and the middle of the next 5 identical sales by others.
    python replay2.py <state.db> <events.pkl> <out.pkl>"""
import bisect, collections, math, pickle, sqlite3, sys, time
import numpy as np
st = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
OURS = ("AMWF", "Thrifty", "Thrift", "Brahma")
H_, D_ = 3600e3, 86400e3
HALF = (float(sys.argv[4]) if len(sys.argv) > 4 else 3) * D_   # (a sale's weight halves every this many days)
sales = collections.defaultdict(list); sold = {}
for item, c, t, p, s, ser in st.execute("SELECT item, cell, t, price, seller, serial FROM e_sale ORDER BY t, sid"):
    sales[(item, c)].append((t, p, s, ser))
    if ser: sold.setdefault((item, ser, s), t)
copies = pickle.load(open(sys.argv[2], "rb"))
t_end = max(t for g in sales.values() for t, *_ in g)
def wmed(y, w):
    o = sorted(zip(y, w)); tot = sum(w); acc = 0
    for v, x in o:
        acc += x
        if acc >= tot / 2: return v
out = []; n_ev = n_ok = 0; t0 = time.time(); t_first = None
for (item, c), cl in copies.items():
    G = sales.get((item, c))
    if not G or len(G) < 3: continue
    first = np.array([x[2] for x in cl]); last = np.array([x[3] for x in cl])
    sold_t = np.array([sold.get((item, x[0], x[1]), np.inf) for x in cl])
    for ci, (ser, seller, f1, l1, ev, f0) in enumerate(cl):
        if seller in OURS: continue
        for j, (t, p) in enumerate(ev):
            if j and p >= ev[j - 1][1]: continue      # (a later reading counts only as a price cut)
            if t > t_end - 48 * H_: break
            n_ev += 1
            t_first = t if t_first is None else min(t_first, t)
            k = bisect.bisect_left(G, (t,))
            if k < 3: continue
            prior = [(tt, q) for tt, q, s2, ser2 in G[max(0, k - 60):k] if s2 != seller and ser2 != ser]
            if len(prior) < 3: continue
            n_ok += 1
            w = [0.5 ** ((t - tt) / HALF) for tt, _ in prior]
            F = 10 ** wmed([math.log10(q) for _, q in prior], w)
            raw = 10 ** f0 if (j == 0 and f0 is not None) else None
            if p > 0.8 * max(F, raw or 0): continue
            m = np.flatnonzero((first <= t) & (last >= t - 72 * H_) & (sold_t >= t))
            stood = []
            for i in m.tolist():
                o = cl[i]
                if i == ci or o[0] == ser or o[1] == seller or o[1] in OURS: continue
                e2 = o[4]; q = e2[0][1]
                for tt, pp in e2:
                    if tt > t: break
                    q = pp
                stood.append(q)
            p20 = prior[-20:]
            nx = [(tt, q) for tt, q, s2, ser2 in G[k:] if s2 != seller and ser2 != ser][:5]
            out.append({"copy": (item, ser, seller), "j": j, "t": t, "p": p, "raw": raw, "F": F, "N": sum(w), "n": len(p20),
                        "n3": sum(1 for tt, _ in p20 if tt > t - 3 * D_), "stood": min(stood) if stood else None, "n_stood": len(stood),
                        "age_h": (t - p20[-1][0]) / H_, "low3": min(q for _, q in p20[-3:]),
                        "R": sorted(q for _, q in nx)[len(nx) // 2] if nx else None, "next_h": (nx[0][0] - t) / H_ if nx else None})
days = (t_end - 48 * H_ - t_first) / D_
pickle.dump({"rows": out, "days": days}, open(sys.argv[3], "wb"))
print(f"{n_ev:,} listings and price cuts; {n_ok:,} with 3+ identical sales by others before; {len(out):,} at or under 0.8 of a fair "
      f"({sum(1 for x in out if x['j']):,} of them price cuts); {days:.1f} days; {time.time() - t0:.0f}s")
