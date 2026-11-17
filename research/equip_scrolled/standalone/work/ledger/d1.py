# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
"""Finished copies: how much of the gap to the identical median closes with (1) a ladder measured per type and stat from
OTHER items, (2) the item's own ladder level from its copies that are not similar."""
from sim import *
import collections
T, Q = std.load("sales"), std.load("quotes")
V = vectors(T, Q)
g = std.groups(T)
E, st = T.tree_E, T.tree_stat
fin = g["finished"] & np.isfinite(st) & np.isfinite(E) & (E >= 0.5)
fam = np.array([f"{t}|{T.STATS[int(s)]}" if np.isfinite(s) else "" for t, s in zip(T.type, st)], object)
u0, P = 10 ** T.u0_type, T.price
R = 1.5
imp = np.where(fin & (P > u0), (P - u0) / (R ** E - 1), np.nan)        # the ladder level each sale implies
def lad(A, y):
    w = np.ones(len(y))
    for _ in range(30):
        beta = np.linalg.lstsq(A * w[:, None], y * w, rcond=None)[0]
        w = 1 / np.sqrt(np.maximum(np.abs(y - A @ beta), 0.02))
    return beta
M1, M2, M3, M4 = (np.full(T.n, np.nan) for _ in range(4))
info = []
for f in sorted(set(fam[fin])):
    rows = np.where(fin & (fam == f))[0]
    items = collections.Counter(T.item_ix[rows])
    for it in items:
        tr = rows[T.item_ix[rows] != it]; te = rows[T.item_ix[rows] == it]
        if len(tr) >= 8 and len(set(np.round(E[tr]))) >= 2:
            beta = lad(np.c_[np.ones(len(tr)), E[tr]], T.y[tr])
            M1[te] = beta[0] + beta[1] * E[te]
        ok = tr[np.isfinite(imp[tr])]
        if len(ok) >= 5:
            m = np.median(imp[ok])
            M2[te] = np.log10(u0[te] + m * (R ** E[te] - 1))
        own = te[np.isfinite(imp[te])]
        for i in te:
            a = far(V, own, i)
            if len(a) >= 2:
                M3[i] = np.log10(u0[i] + np.median(imp[a]) * (R ** E[i] - 1))
            b = own[np.abs(V[own] - V[i]).sum(1) > 0]            # every other configuration of the item (not identical)
            if len(b) >= 2:
                M4[i] = np.log10(u0[i] + np.median(imp[b]) * (R ** E[i] - 1))
    info.append((f, len(rows), len(items), P[rows].sum()))
tree = T.F_tree
fill = lambda a, b: np.where(np.isfinite(a), a, b)
M2f = fill(M2, tree); M3f = fill(M3, M2f); M4f = fill(M4, M2f); M1f = fill(M1, tree)
idm = fin & np.isfinite(T.ref_ident)
print(f"finished copies with points: {fin.sum()} sales; with identical copies {idm.sum()}")
print(f"{'':66s} {'ALL finished: pw / equal / typical / lean':>44s} | {'the copies with identical ones':>36s}")
for name, p in (("the identical copies' own price (TARGET)", T.ref_ident), ("today's tree", tree),
                ("ladder per type and stat, measured on OTHER items: level x 1.5^E", M2f),
                ("   the same, straight line in log price (own growth per family)", M1f),
                ("+ the item's own level from its NOT-similar finished copies", M3f),
                ("+ the item's own level from every other configuration (not identical)", M4f)):
    a, b = std.score(T, p, fin), std.score(T, p, idm)
    print(f"{name:70s} {a['pw']:5.1f} / {a['eq']:5.1f} / {a['med']:5.1f} / {a['lean']:+5.1f}  (n {a['n']:4d}) | {b['pw']:5.1f} / {b['eq']:5.1f} / {b['med']:5.1f} / {b['lean']:+5.1f}")
print("covered by: other items' ladder", int(np.isfinite(M2[fin]).sum()), "| item's not-similar copies", int(np.isfinite(M3[fin]).sum()), "| item's other configurations", int(np.isfinite(M4[fin]).sum()))
print("\nthe biggest families: each item's implied ladder level (median over its finished sales), against its clean price")
for f, n, k, w in sorted(info, key=lambda x: -x[3])[:7]:
    rows = np.where(fin & (fam == f) & np.isfinite(imp))[0]
    print(f"  {f}: {n} sales, {k} items, {w / P[fin].sum():.0%} of finished mesos")
    by = collections.defaultdict(list)
    for i in rows: by[T.item_ix[i]].append(i)
    for it, idx in sorted(by.items(), key=lambda kv: -P[kv[1]].sum())[:9]:
        idx = np.array(idx)
        print(f"      {T.ITEM['name'][it][:24]:24s} lvl {T.ITEM['level'][it]:3d}  clean {10 ** np.median(T.b[idx]):>10,.0f}  n {len(idx):4d}  level m: median {np.median(imp[idx]):>10,.0f}  (25-75%: {np.percentile(imp[idx], 25):>9,.0f} - {np.percentile(imp[idx], 75):>9,.0f})  tree's m {np.median(T.tree_m[idx]):>10,.0f}  steps {np.min(E[idx]):.0f}-{np.max(E[idx]):.0f}")
