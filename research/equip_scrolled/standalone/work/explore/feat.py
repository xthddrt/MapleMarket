# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
"""Per row: the family its points are in, the share of the item's copies the market scrolled in that family before
(sales and listed copies), and the tree's value of the same copy without its points."""
from common import *
typ, fams = D.d["typ"], D.d["fams"]
first = {}
for r in D.rows: first.setdefault(r["item"], r)

def price_per_point(r):
    pp, fam_of = {}, {}
    for f in fams[r["type"]]:
        tiers = [(p, pts, r["scroll"].get(sid), ch) for name, p, pts, sid, ch in f["tiers"] if r["scroll"].get(sid)]
        if tiers:
            plain = [c / (p * pts) for p, pts, c, ch in tiers if not ch] or [c / (p * pts) for p, pts, c, ch in tiers]
            if min(plain) < pp.get(f["stat"], math.inf):
                pp[f["stat"]], fam_of[f["stat"]] = min(plain), f["fam"]
    return pp, fam_of

def dom(item, final, pp, fam_of):
    w = {s: abs(final.get(s, 0) - typ[item].get(s, 0)) * v for s, v in pp.items()}
    s = max(w, key=w.get) if w and max(w.values()) > 0 else None
    return s

domstat = np.array([None] * D.n, object)
share = np.zeros(D.n); nall = np.zeros(D.n, int); nfam = np.zeros(D.n, int); nscr = np.zeros(D.n, int)
by = collections.defaultdict(list)
for i, r in enumerate(D.rows): by[r["item"]].append(i)
for item, idx in by.items():
    r0 = first[item]
    pp, fam_of = price_per_point(r0)
    N = r0["N"]
    kind = [(dom(item, f, pp, fam_of) if Lc < N else None) for f, Lc in D.finals[item]]     # per cell: the stat it was scrolled in (None: clean or no points)
    ev = []     # (t, stat or None)
    for i in idx:
        if D.real[i]: ev.append((D.t[i], kind[D.rows[i]["cell"]]))
    if item in D.asks:
        T, P, Sn, G, W, C = D.asks[item]
        seen = set()
        for t, s, c in zip(T, Sn, C):
            if (s, c) not in seen:
                seen.add((s, c)); ev.append((t, kind[c]))
    ev.sort(key=lambda e: e[0])
    ts = np.array([e[0] for e in ev])
    cs = np.concatenate([[0], np.cumsum([e[1] is not None for e in ev])])
    for i in idx:
        s = dom(item, D.rows[i]["final"], pp, fam_of)
        domstat[i] = s
        k = np.searchsorted(ts, D.t[i])
        nall[i] = k
        nscr[i] = cs[k]
        nfam[i] = sum(1 for e in ev[:k] if e[1] == s) if s else 0
        share[i] = nfam[i] / k if k else 0
# the tree's value of the same copy without its points (clean price for a clean copy)
rows0 = [dict(q, final=dict(typ[q["item"]])) for q in X.rows]
f0 = fu.Fund(D.d, rows0, "linear", True, "best").solve(fu.R)
V0 = np.where(D.seg == 0, X.b, np.nan)
V0[X.sub] = f0.fair(fu.LAM)
pickle.dump(dict(domstat=domstat, share=share, nall=nall, nfam=nfam, nscr=nscr, V0=V0), open(S + "/feat.pkl", "wb"))
c = (D.seg == 1)
print("clean unusual: V0 == B?", np.nanmax(np.abs(V0[c] - X.b[c])))
for name in ("Work Gloves", "Triangular Zamadar", "Red Avenger", "Gephart", "Emerald Earrings", "Black Napoleon"):
    i = [j for j in by[first and next(k for k, v in first.items() if v["name"] == name)]][-1]
    it = D.rows[i]["item"]
    c = collections.Counter(domstat[j] for j in by[it] if D.seg[j] == 1)
    print(name, "last row: n copies before", nall[i], {s: round(max(share[j] for j in by[it] if domstat[j] == s), 3) for s in c})
