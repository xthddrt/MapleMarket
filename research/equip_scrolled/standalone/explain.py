"""One copy's price, piece by piece: the ledger (cand_ledger.py) and the item's own numbers (anchor.py), for checking an
implementation against. FORMULA.md's worked examples are this script's output.

    python research/equip_scrolled/standalone/explain.py            # the examples
"""
from anchor import *

Q.kind_name = "quotes"


def find(X, name, diff, slots=None, last=True):
    """The row of X (sales T or listed copies Q) of that item with that roll / stats text ('+10 WATK') and slots left."""
    idx = [i for i in np.where((X.name == name) & X.ok)[0] if std.diff(X, i) == diff and (slots is None or X.L[i] == slots)]
    return idx[-1 if last else 0] if idx else None


def layer1(X, i):
    """Print the ledger's pieces for row i of X; return its log10 price."""
    nb_, ns_, main_, val_ = c3.usage(X)
    B, N, L = 10 ** X.b[i], int(X.N[i]), int(X.L[i])
    seg = int(X.seg[i])
    print(f"{X.name[i]}  {std.diff(X, i)}  {L}/{N} slots  ({std.SEGS[seg]})   {'sold' if X.kind == 'sales' else 'listed at'} {X.price[i]:,.0f}")
    print(f"   clean price B {B:,.0f};  copies of the item seen before {int(nb_[i])}, truly scrolled {int(ns_[i])} -> share {ns_[i] / (nb_[i] + 10):.3f}")
    pred = c3.predict(X, par)
    if seg in (2, 4) or (seg == 1 and main_[i] >= 0):
        st = np.where(X.seg != 1, X.tree_stat, np.nan) if seg != 1 else np.where((X.seg == 1) & (main_ >= 0), main_, np.nan)
        key = "scrolled" if seg != 1 else "clean"
        s_ = c3.ladder(X, key, st, par)
        unit, c, p, a = c3.fam(X, key, st)
        print(f"   stat {X.STATS[int(st[i])]}; growth g {s_['g'][i]}; plain value {s_['u0'][i]:,.0f}; points in steps E {s_['E'][i]:.3f}")
        for k in range(4):
            if np.isfinite(c[i, k]):
                G = (1 - p[i, k]) + p[i, k] * s_["g"][i] ** a[i, k]
                print(f"      scroll {int(round(p[i, k] * 100)):3d}%: price {c[i, k]:>11,.0f}, steps {a[i, k]:g}, G {G:.4f}, G^N {G ** N:10.2f}, "
                      f"(B - plain + N c) / (G^N - 1) = {(B - s_['u0'][i] + N * c[i, k]) / (G ** N - 1):>11,.0f}")
        print(f"   height m = {par['h']} x the lowest = {s_['m'][i]:,.0f};   m x G^N = {s_['M'][i]:,.0f}")
        if seg == 2:
            print(f"   finished: plain + m (g^E - 1) = {s_['u0'][i]:,.0f} + {s_['m'][i]:,.0f} x {s_['g'][i] ** s_['E'][i] - 1:.3f} = {s_['W'][i]:,.0f}"
                  + ("   [10 slots: today's tree is used instead]" if N >= 10 else ""))
    if seg == 1:
        roll_ = par["table"][bool(X.weapon[i])]
        wl = float((X.x[i] * roll_).sum())
        share = ns_[i] / (nb_[i] + 10)
        w = float(np.clip((share - par["s_lo"]) / (par["s_hi"] - par["s_lo"]), 0, 1))
        print(f"   wearer's bid: B x " + " x ".join(f"{10 ** roll_[j]:.3f}^{X.x[i, j]:g}" for j in range(16) if X.x[i, j]) + f" = {B * 10 ** wl:,.0f}")
        if main_[i] >= 0:
            x_ = s_["E"][i]
            cap = par["cap"] * val_[i] if np.isfinite(val_[i]) else np.inf
            M = min(s_["M"][i], cap)
            sc = B + par["theta"] * (s_["g"][i] ** x_ - 1) * M if x_ >= 0 else B * par["g_dn"] ** x_
            print(f"   roll in {X.STATS[int(main_[i])]} steps x {x_:.3f}; the item's typical scrolled copy's value {val_[i]:,.0f} (cap {cap:,.0f});  scroller's bid {sc:,.0f}")
        print(f"   w {w:.2f} (share {share:.3f}, from {par['s_lo']} to {par['s_hi']})")
    print(f"   LEDGER PRICE {10 ** pred[i]:,.0f}" + (f"   (today's tree {10 ** X.F_tree[i]:,.0f})" if np.isfinite(X.F_tree[i]) else ""))
    return pred[i]


def layer2(i, n0=3.0):
    """Print the item's own number for sale i (earlier sales of other copies, never the identical ones)."""
    k = kind[i]
    if not k:
        return
    rows = np.where(group == group[i])[0]
    allow = (T.ref_cell[rows] != T.ref_cell[i]) & (T.t[rows] < T.t[i]) & np.isfinite(v[rows])
    n = int(allow.sum())
    what = {"F": "ladder height against the formula's", "U": "share of the scroller's value of the roll paid", "D": "log10 discount per step below normal",
            "N": "sold / formula (log10)", "S": "sold / today's tree (log10)", "Z": "sold / formula (log10)"}[k]
    if not n:
        print(f"   ITEM'S NUMBER: no earlier other copy of this kind: the price stays")
        return
    med = float(np.median(v[rows][allow]))
    out = anchored(n0, True)[0][i]
    shown = 10 ** med if k == "F" else med
    print(f"   ITEM'S NUMBER ({what}): {n} earlier other copies, median {shown:.3f}; moved {n}/({n}+{n0:g}) of the way -> PRICE {10 ** out:,.0f}")


if __name__ == "__main__":
    print("fitted on every sale:", {k_: v_ for k_, v_ in par.items() if k_ != "table"})
    for name, diff, slots in (("Work Gloves", "+10 WATK", 0), ("Work Gloves", "+6 WATK", 0), ("Work Gloves", "+1 CR", 5), ("Steel Slain", "+2 WATK", 7),
                              ("Steel Slain", "-2 WATK", 7), ("Red Avenger", "+1 STR", 10), ("Steel Avarice", "+7 WATK", 0)):
        i = find(T, name, diff, slots)
        if i is None:
            print(f"\n{name} {diff}: no such sale")
            continue
        print()
        layer1(T, i)
        layer2(i)
    i = find(Q, "Triangular Zamadar", "+4 WATK", 7)
    if i is not None:
        print()
        layer1(Q, i)
