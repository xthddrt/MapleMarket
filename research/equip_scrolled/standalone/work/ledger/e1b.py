# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
"""Finished copies, shape only (item's own level from its other configurations): weapons against armor, two shapes."""
exec(open("e1.py").read().split("E15 = points(1.5)")[0])
E15 = points(1.5)
u0t = 10 ** T.u0_type
def oracle2(E, gr, exclude="identical"):
    """pure exponential: price = A x gr^E, the item's own A from its other configurations."""
    out = np.full(T.n, np.nan)
    imp = T.y - E * np.log10(gr)
    for rows in groups_.values():
        for i in rows:
            d = np.abs(V[rows] - V[i]).sum(1)
            o = rows[d > (0 if exclude == "identical" else REACH)]
            if len(o) >= 2:
                out[i] = np.median(imp[o]) + E[i] * np.log10(gr)
    return out
base = oracle(E15, u0t, 1.5)
cov = fin & np.isfinite(base) & np.isfinite(T.ref_ident)
wpn = T.weapon
A = {gr: oracle(points(gr), u0t, gr) for gr in (1.4, 1.5, 1.6)}
A5 = {gr: oracle(points(gr), 0.5 * 10 ** b, gr) for gr in (1.4, 1.5, 1.6)}
B_ = {gr: oracle2(points(1.5), gr) for gr in (1.2, 1.3, 1.4, 1.5, 1.6)}
for name, m in (("WEAPONS", cov & wpn), ("ARMOR and accessories", cov & ~wpn)):
    print(f"{name}: {m.sum()} sales, {P[m].sum() / P[cov].sum():.0%} of the mesos | target pw {std.score(T, T.ref_ident, m)['pw']} typical {std.score(T, T.ref_ident, m)['med']} | tree {std.score(T, T.F_tree, m)['pw']} / {std.score(T, T.F_tree, m)['med']}")
    print("   plain value + m (g^E - 1), plain 0.74 (type share): " + "  ".join(f"g {gr}: {std.score(T, A[gr], m)['pw']:5.1f}/{std.score(T, A[gr], m)['med']:5.1f}" for gr in A))
    print("   plain value 0.5 x clean:                            " + "  ".join(f"g {gr}: {std.score(T, A5[gr], m)['pw']:5.1f}/{std.score(T, A5[gr], m)['med']:5.1f}" for gr in A5))
    print("   A x g^E (no plain value):                           " + "  ".join(f"g {gr}: {std.score(T, B_[gr], m)['pw']:5.1f}/{std.score(T, B_[gr], m)['med']:5.1f}" for gr in B_))
# where the shape still misses: the biggest item ladders, sold / shape by steps
imp15 = np.where((P > u0t) & (E15 >= 0.5), (P - u0t) / (1.5 ** E15 - 1), np.nan)
print("\nimplied ladder level by steps, the biggest item ladders (median level; flat = the shape is right) [sales]")
big = sorted(groups_.items(), key=lambda kv: -P[kv[1]].sum())[:12]
for k, rows in big:
    it, s = k.split("|")
    line_ = f"  {T.ITEM['name'][int(it)][:20]:20s} {T.STATS[int(s)]:5s} clean {10 ** np.median(b[rows]):>10,.0f} |"
    for lo, hi in ((0.5, 3.5), (3.5, 5.5), (5.5, 7.5), (7.5, 9.5), (9.5, 11.5), (11.5, 14.5), (14.5, 99)):
        m = rows[(E15[rows] >= lo) & (E15[rows] < hi) & np.isfinite(imp15[rows])]
        line_ += f" {lo + .5:.0f}-{min(hi - .5, 99):.0f}: {np.median(imp15[m]) / 1000:7.1f}k [{len(m):3d}]" if len(m) else " " * 24
    print(line_)
