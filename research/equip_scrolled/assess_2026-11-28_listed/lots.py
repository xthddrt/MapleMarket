"""The S-curve's lots on the new buy base: every identical sale and every equipment copy's first listing, each with the
base known just before it (fair = the age-weighted median of the identical sales by others, half as much every 3 days;
N = those weights' sum; base = min(fair, the cheapest identical copy listed in the 3 days before and not sold) x N / (N + 0.5)).
r = price / base. Offers kept as fit_bid_scurve's: per item, the cheapest quarter of those under the base.
    python lots.py <state.db> <events.pkl> <out.pkl>"""
import bisect, collections, math, pickle, sqlite3, sys, time
import numpy as np
st = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
H_, D_ = 3600e3, 86400e3
HALF = (float(sys.argv[5]) if len(sys.argv) > 5 else 3) * D_   # (a sale's weight halves every this many days)
A = float(sys.argv[4]) if len(sys.argv) > 4 else 0.5   # (the chance: N / (N + A))
sales = collections.defaultdict(list); sold = {}
for item, c, t, p, s, ser in st.execute("SELECT item, cell, t, price, seller, serial FROM e_sale ORDER BY t, sid"):
    sales[(item, c)].append((t, p, s, ser))
    if ser: sold.setdefault((item, ser, s), t)
copies = pickle.load(open(sys.argv[2], "rb"))
def wmed(y, w):
    o = sorted(zip(y, w)); tot = sum(w); acc = 0
    for v, x in o:
        acc += x
        if acc >= tot / 2: return v
out = []; t0 = time.time(); nS = nO = 0
for key, G in sales.items():
    item, c = key
    cl = copies.get(key, [])
    first = np.array([x[2] for x in cl]) if cl else np.zeros(0); last = np.array([x[3] for x in cl]) if cl else np.zeros(0)
    sold_t = np.array([sold.get((item, x[0], x[1]), np.inf) for x in cl]) if cl else np.zeros(0)
    def base_at(t, seller, ser, price_hint):
        k = bisect.bisect_left(G, (t,))
        prior = [(tt, q) for tt, q, s2, ser2 in G[max(0, k - 60):k] if s2 != seller and ser2 != ser]
        if len(prior) < 3: return None
        w = [0.5 ** ((t - tt) / HALF) for tt, _ in prior]
        N = sum(w)
        F = 10 ** wmed([math.log10(q) for _, q in prior], w)
        if price_hint is not None and price_hint >= F: return (F, N, None, None)   # (no lot under it: r >= 1)
        stood = None
        if cl:
            m = np.flatnonzero((first <= t) & (last >= t - 72 * H_) & (sold_t >= t))
            for i in m.tolist():
                o = cl[i]
                if o[0] == ser or o[1] == seller: continue
                q = o[4][0][1]
                for tt, pp in o[4]:
                    if tt > t: break
                    q = pp
                stood = q if stood is None or q < stood else stood
        sv = min(F, stood) if stood is not None else F
        return (F, N, stood, sv * N / (N + A))
    for t, p, s, ser in G:
        b = base_at(t, s, ser, None)
        if b is None or not b[3]: continue
        out.append((item, t, p, True, b[0], b[1], b[3])); nS += 1
    for ser, seller, f1, l1, ev, f0 in cl:
        t, p = ev[0]
        b = base_at(t, seller, ser, p)
        if b is None or b[3] is None or p >= b[3]: continue
        out.append((item, t, p, False, b[0], b[1], b[3])); nO += 1
import pandas as pd
d = pd.DataFrame(out, columns=["key", "t", "p", "sale", "F", "N", "base"])
d["x"], d["r"], d["w"] = np.log10(d.base), d.p / d.base, d.base
d["t"] = d.t / D_
off = d[~d.sale]
keep = off.groupby("key", group_keys=False)[list(d.columns)].apply(lambda g: g.nsmallest(max(1, int(np.ceil(len(g) * 0.25))), "r"))
lots = pd.concat([d[d.sale], keep]).reset_index(drop=True)
lots.to_pickle(sys.argv[3])
print(f"{nS:,} sales and {nO:,} offers under their base; kept {len(lots):,} lots ({int(lots.sale.sum()):,} sales); {time.time() - t0:.0f}s")
