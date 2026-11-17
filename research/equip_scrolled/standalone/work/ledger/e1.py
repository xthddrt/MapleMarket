# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
"""Finished copies: SHAPE apart from LEVEL. Each item's ladder level taken from its own other configurations (not the
identical ones), so what is left is the shape's miss. Then the LEVEL: the fair bet's against the measured one."""
from sim import *
import collections, os, pickle
T, Q = std.load("sales"), std.load("quotes")
V = vectors(T, Q)
g = std.groups(T)
st = T.tree_stat
fin = g["finished"] & np.isfinite(st)
P, b = T.price, T.b
unit = np.ones(T.n)
for i in np.where(np.isfinite(st))[0]:
    unit[i] = next(f["unit"] for f in T.FAMS[T.type[i]] if f["stat"] == T.STATS[int(st[i])])
si = np.where(np.isfinite(st), st, 0).astype(int)
own = T.x[np.arange(T.n), si] / unit
up = T.ppp[np.arange(T.n), si] * unit                       # the family's mesos per Lesser step
ratio = np.where(np.isfinite(T.ppp), T.ppp, 0) / up[:, None]
ratio[np.arange(T.n), si] = 0
def points(gr, cross=True):
    return own + ((T.x * np.log1p((gr - 1) * ratio) / np.log(gr)).sum(1) if cross else 0)
key = np.array([f"{it}|{int(s)}" if np.isfinite(s) else "" for it, s in zip(T.item_ix, st)], object)
groups_ = collections.defaultdict(list)
for i in np.where(fin)[0]: groups_[key[i]].append(i)
groups_ = {k: np.array(v) for k, v in groups_.items() if len(v) >= 3}
def oracle(E, u0, gr, exclude="identical", linear_top=False):
    """log10 price with the item's own level from its other configurations; nan where it has under 2 of them."""
    out = np.full(T.n, np.nan)
    lad = gr ** E - 1
    imp = np.where((P > u0) & (E >= 0.5), (P - u0) / np.maximum(lad, 1e-9), np.nan)
    for rows in groups_.values():
        okr = rows[np.isfinite(imp[rows])]
        for i in rows:
            d = np.abs(V[okr] - V[i]).sum(1)
            o = okr[d > (0 if exclude == "identical" else REACH)]
            if len(o) >= 2 and E[i] >= 0.5:
                out[i] = np.log10(u0[i] + np.median(imp[o]) * lad[i])
    return out
E15 = points(1.5)
base = oracle(E15, 10 ** T.u0_type, 1.5)
cov = fin & np.isfinite(base) & np.isfinite(T.ref_ident)
print(f"finished copies whose item has 2+ other configurations sold, and identical copies too: {cov.sum()} sales, {P[cov].sum() / P[fin & np.isfinite(T.ref_ident)].sum():.0%} of the finished-with-identical mesos")
def line(name, p, m=cov):
    s = std.score(T, p, m)
    print(f"  {name:74s} pw {s['pw']:5.1f}  equal {s['eq']:5.1f}  typical {s['med']:5.1f}  lean {s['lean']:+5.1f}")
line("TARGET: the identical copies' own price", T.ref_ident)
line("today's tree (level from the fair bet, best scroll each step)", T.F_tree)
line("item's own level, shape: plain value + m (1.5^E - 1)   [what is left = shape]", base)
for gr in (1.3, 1.4, 1.6, 1.7):
    line(f"   growth {gr}", oracle(points(gr), 10 ** T.u0_type, gr))
line("   growth 1.5, other stats' points not counted", oracle(points(1.5, False), 10 ** T.u0_type, 1.5))
for k in (0.0, 0.3, 0.5, 1.0):
    line(f"   growth 1.5, plain value = {k} x clean price", oracle(E15, k * 10 ** b, 1.5))
line("item's own level from NOT-similar copies only, growth 1.5", oracle(E15, 10 ** T.u0_type, 1.5, "similar"), cov & np.isfinite(oracle(E15, 10 ** T.u0_type, 1.5, "similar")))
# growth per family, picked to make the item-level ladder fit best (shape only)
print("\nbest growth per stat with the item's own level (shape only): price-weighted miss at each growth")
names = [T.STATS[int(s)] for s in st[cov]]
res = {gr: oracle(points(gr), 10 ** T.u0_type, gr) for gr in (1.3, 1.4, 1.5, 1.6, 1.7, 1.8)}
for s in sorted(set(names), key=lambda s: -P[cov][np.array(names) == s].sum()):
    m = cov & (st == T.STATS.index(s))
    if m.sum() < 15: continue
    print(f"   {s:5s} n {m.sum():4d} mesos {P[m].sum() / P[cov].sum():5.1%}  " + "  ".join(f"{gr}: {std.score(T, res[gr], m)['pw']:5.1f}" for gr in res) + f"   | target {std.score(T, T.ref_ident, m)['pw']:5.1f}  tree {std.score(T, T.F_tree, m)['pw']:5.1f}")
pickle.dump(dict(E15=E15, own=own, unit=unit), open("e1.pkl", "wb"))
