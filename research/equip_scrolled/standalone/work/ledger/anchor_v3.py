# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
"""The ledger with each item's own two numbers taken from its OTHER copies (never the identical ones):
   finished:      the item's ladder level against the fair bet's, from its other finished copies in the same stat
   clean, roll up:   what share of the scroller's value of the roll the item's other rolled-up clean copies were paid
   clean, roll down: the discount per step its other rolled-down clean copies sold at
   the rest (clean copies whose roll is not in the scrolled stat, slots left, nothing gained): the item's other copies
   of the same kind against the formula
Each moved toward the item's number by n / (n + n0), n = how many other copies. causal: only copies sold EARLIER."""
import collections
import sys

from sim import *
import cand_ledger3 as c3

T, Q = std.load("sales"), std.load("quotes")
V = vectors(T, Q)
gp = std.groups(T)
import os
par = c3.fit(T, ~T.late if os.environ.get('ANCHOR_FIT') == 'early' else np.ones(T.n, bool))     # (the check: fitted on the earlier half)
pred0 = c3.predict(T, par)
nb, ns, mainstat, val = c3.usage(T)
s = c3.ladder(T, "scrolled", np.where(T.seg != 1, T.tree_stat, np.nan), par)
c1 = c3.ladder(T, "clean", np.where((T.seg == 1) & (mainstat >= 0), mainstat, np.nan), par)
B, P, y, b = 10 ** T.b, T.price, T.y, T.b
roll = np.where(T.weapon[:, None], par["table"][True][None, :], par["table"][False][None, :])
x = np.where(np.isfinite(c1["E"]), c1["E"], 0.0)
tree = np.where(np.isfinite(T.F_tree), T.F_tree, T.b)
ok = T.ok & np.isfinite(y)

# each sale's kind, the group it shares its item's number with, and the number that sale implies
kind = np.full(T.n, "", object)
kind[ok & (T.seg == 2)] = "F"
kind[ok & (T.seg == 3)] = "S"
kind[ok & (T.seg == 4)] = "Z"
kind[ok & (T.seg == 1)] = "N"
kind[ok & (T.seg == 1) & (mainstat >= 0) & (x >= 0.1) & np.isfinite(c1["M"])] = "U"
kind[ok & (T.seg == 1) & (mainstat >= 0) & (x <= -0.1)] = "D"
fam = np.where(np.isfinite(T.tree_stat), T.tree_stat, -1).astype(int)
with np.errstate(all="ignore"):
    lad = s["m"] * (s["g"] ** s["E"] - 1)
    v = np.full(T.n, np.nan)
    f = (kind == "F") & (s["E"] >= 0.5) & (P > s["u0"]) & np.isfinite(lad)
    v[f] = np.log10((P - s["u0"])[f] / lad[f])
    head = (c1["g"] ** x - 1) * c1["M"]
    u = kind == "U"
    v[u] = ((P - B) / head)[u]
    d = kind == "D"
    v[d] = ((y - b) / x)[d]
    for k_, base in (("N", pred0), ("S", tree), ("Z", pred0)):
        v[kind == k_] = (y - base)[kind == k_]
group = np.array([f"{k}|{it}|{fm if k in 'FS' else ''}" for k, it, fm in zip(kind, T.item_ix, fam)], object)


def anchored(n0=1.0, causal=False, exclude="identical"):
    """(log10 prices, how many other copies each used)."""
    out, cnt = pred0.copy(), np.zeros(T.n, int)
    out[kind == "S"] = tree[kind == "S"]
    by = collections.defaultdict(list)
    for i in np.where(kind != "")[0]:
        by[group[i]].append(i)
    for g, rows in by.items():
        rows = np.array(rows)
        if len(rows) < 2:
            continue
        k = g[0]
        if exclude == "identical":
            allow = T.ref_cell[rows][:, None] != T.ref_cell[rows][None, :]
        else:
            allow = np.abs(V[rows][:, None, :] - V[rows][None, :, :]).sum(2) > REACH
        if causal:
            allow &= T.t[rows][None, :] < T.t[rows][:, None]
        allow &= np.isfinite(v[rows])[None, :]
        n = allow.sum(1)
        with np.errstate(all="ignore"):
            med = np.nanmedian(np.where(allow, v[rows][None, :], np.nan), 1)
        w = n / (n + n0)
        has = n > 0
        cnt[rows] = n
        with np.errstate(all="ignore"):
            if k == "F":
                new = np.log10(s["u0"][rows] + 10 ** (w * med) * lad[rows])
                has &= (s["E"][rows] >= 0.5) & np.isfinite(lad[rows])
            elif k == "U":
                new = w * np.log10(np.maximum(B[rows] + med * head[rows], 0.2 * B[rows])) + (1 - w) * pred0[rows]
            elif k == "D":
                new = w * (b[rows] + x[rows] * med) + (1 - w) * pred0[rows]
            else:
                new = (tree if k == "S" else pred0)[rows] + w * med
        out[rows] = np.where(has & np.isfinite(new), new, out[rows])
    return out, cnt


def nudged(F, n0=1.0, causal=False):
    """Today's website rule for a copy without identical ones: the formula moved to the item's nearby sales (reach 0.5,
    never the identical ones), by n / (n + n0)."""
    out = F.copy()
    for it, rows in by_item(T, ok & np.isfinite(F)).items():
        if len(rows) < 2:
            continue
        dist = np.abs(V[rows][:, None, :] - V[rows][None, :, :]).sum(2)
        allow = (dist <= REACH) & (T.ref_cell[rows][:, None] != T.ref_cell[rows][None, :])
        if causal:
            allow &= T.t[rows][None, :] < T.t[rows][:, None]
        n = allow.sum(1)
        with np.errstate(all="ignore"):
            med = np.nanmedian(np.where(allow, (y - F)[rows][None, :], np.nan), 1)
        out[rows] = np.where(n > 0, F[rows] + n / (n + n0) * med, F[rows])
    return out


def table(title, cols, masks):
    print(f"\n{title}   (price-weighted / each equal / typical)")
    print(f"  {'':16s}" + "".join(f"{nm[:24]:>26s}" for nm, _ in cols))
    for k, m in masks:
        print(f"  {k:16s}" + "".join("{:>26s}".format("{pw:5.1f} / {eq:5.1f} / {med:5.1f}".format(**std.score(T, p, m))) for _, p in cols) + f"   n {int(m.sum())}")


if __name__ == "__main__":
    idm = np.isfinite(T.ref_ident)
    A = {(n0, c): anchored(n0, c) for n0 in (0.0, 1.0, 3.0) for c in (False, True)}
    cols = [("TARGET identical", T.ref_ident), ("today's tree alone", tree), ("today: tree + nearby", nudged(tree)), ("ledger alone", pred0),
            ("ledger + nearby", nudged(pred0)), ("ledger + item, n0 0", A[(0.0, False)][0]), ("ledger + item, n0 1", A[(1.0, False)][0]),
            ("ledger + item, n0 3", A[(3.0, False)][0])]
    kinds = [("all", gp["NC"]), ("clean unusual", gp["clean unusual"]), ("finished", gp["finished"]), ("slots left", gp["slots left"]), ("nothing gained", gp["no points"])]
    table("EVERY OTHER COPY of the item may be used, never the identical ones. Copies WITH identical ones:", cols, [(k, m & idm) for k, m in kinds])
    table("the same, copies WITHOUT identical ones (what the website prices by formula today):", cols[1:], [(k, m & ~idm) for k, m in kinds])
    colc = [("TARGET identical", T.ref_ident), ("today's tree alone", tree), ("today: tree + nearby", nudged(tree, causal=True)), ("ledger alone", pred0),
            ("ledger + nearby", nudged(pred0, causal=True)), ("ledger + item, n0 0", A[(0.0, True)][0]), ("ledger + item, n0 1", A[(1.0, True)][0]),
            ("ledger + item, n0 3", A[(3.0, True)][0])]
    table("ONLY EARLIER SALES of the item (as the website would run). Copies WITH identical ones:", colc, [(k, m & idm) for k, m in kinds])
    table("only earlier sales, copies WITHOUT identical ones:", colc[1:], [(k, m & ~idm) for k, m in kinds])
    cnt = A[(1.0, True)][1]
    print("\nearlier other copies of the same kind available (causal): none for", f"{(cnt[gp['NC']] == 0).mean():.0%} of the copies, 1-2 for {((cnt[gp['NC']] > 0) & (cnt[gp['NC']] < 3)).mean():.0%}, 3+ for {(cnt[gp['NC']] >= 3).mean():.0%}")
    np.save("anchor_pred.npy", np.vstack([A[(1.0, False)][0], A[(1.0, True)][0], nudged(tree), nudged(tree, causal=True)]))
