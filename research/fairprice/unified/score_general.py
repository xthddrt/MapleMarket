"""The new-level rule, general (owner, 2026-12-01: "can you see if the additional logic can be generalizable ... in a simple
and intuitive way to improve all items. like the within 5% of 10% ask and new sale i feel like is such a tight band its
really a one off rule"). On the champion's blend with the 4-day fade (St4), the rule in a few general forms:
    confirm TOL: the newest sale and the ask within TOL of each other, both outside the hold around S (the proposal: 5%)
    agree TOL: the newest sale and the ask within TOL of each other, wherever S is (no outside-the-hold condition)
    same way: the newest sale and the ask both outside the hold around S on the same side (no tolerance at all)
    same way, 2 sales: the newest two sales and the ask all outside the hold on the same side
each then fair = 0.5 newest sale + 0.5 A (logs); else the blend.

    <repo>/.venv-research/bin/python score_general.py <outdir with parts.pkl and parts_equip.pkl> <repo> [<item id>]
"""
import pickle, sys
import numpy as np
import score as SC
import score_level as SL

B = SL.B


def base(P, s="St4"):
    S, A = P[s], np.nan_to_num(P["A"]); return np.where(P["n"] >= 1, 0.5 * S + 0.5 * np.clip(A, S - B, S + B), S)


def rule(P, kind, tol=None, s="St4"):
    S, A, L1, n = P[s], np.nan_to_num(P["A"]), P["L1"], P["n"]
    up, dn = lambda x: x > S + B, lambda x: x < S - B
    if kind == "confirm":
        m = (np.abs(A - S) > B) & (np.abs(L1 - S) > B) & (np.abs(L1 - A) <= np.log10(1 + tol))
    elif kind == "agree":
        m = np.abs(L1 - A) <= np.log10(1 + tol)
    elif kind == "same way":
        m = (up(A) & up(L1)) | (dn(A) & dn(L1))
    else:   # same way, 2 sales: the newest two (L3's middle of the last 3 stands in for the second newest: both at or past it)
        m = (up(A) & up(L1) & up(P["L3"])) | (dn(A) & dn(L1) & dn(P["L3"]))
    return np.where((n >= 1) & m, 0.5 * L1 + 0.5 * A, base(P, s))


CANDS = {"blend with the 4-day fade, no rule": lambda P: base(P)}
for t in (0.05, 0.10, 0.20, 0.50):
    CANDS[f"confirm {int(100 * t)}%"] = (lambda t: lambda P: rule(P, "confirm", t))(t)
for t in (0.05, 0.10, 0.20):
    CANDS[f"agree {int(100 * t)}% (anywhere)"] = (lambda t: lambda P: rule(P, "agree", t))(t)
CANDS["same way (no tolerance)"] = lambda P: rule(P, "same way")
CANDS["same way, last 3 too"] = lambda P: rule(P, "same way 2")

if __name__ == "__main__":
    out, repo = sys.argv[1], sys.argv[2]; item = int(sys.argv[3]) if len(sys.argv) > 3 else 1702048
    parts = pickle.load(open(f"{out}/parts.pkl", "rb"))
    D = SC.items(parts, repo); D["Equipment copies"] = SC.equipment(pickle.load(open(f"{out}/parts_equip.pkl", "rb")), "copy")
    K = SC.KINDS; tot = {k: float(D[k][2].sum()) for k in K}; mid = float(np.median(np.concatenate([D[k][3] for k in K])))
    cols = ("S5", "Sa", "n", "A", "k5", "A5", "ka", "Aa", "St2", "St4", "Sr7", "St1", "L1", "L3", "Sp05", "Sp1", "Sp2")
    last = {k: parts[item]["P"].astype(float)[-1:, i] for i, k in enumerate(cols)}
    champ = {k: SC.err(SL.fair(D[k][0], "Sa", "S", "0.5"), D[k][1], D[k][2])[0] for k in K}
    print(f"champion (today's fair): all {SC.pc(sum(champ[k] * tot[k] for k in K) / sum(tot.values())):.2f}% | " + " | ".join(f"{SC.pc(champ[k]):.2f}%" for k in K))
    print("rule | all | " + " | ".join(K) + " | halves | sales switched | the item's fair  (* better than today's; ! worse)")
    for lab, f in CANDS.items():
        e = {k: SC.err(f(D[k][0]), D[k][1], D[k][2])[0] for k in K}
        h = [sum(SC.err(f(D[k][0]), D[k][1], D[k][2], (D[k][3] < mid) if j == 0 else (D[k][3] >= mid))[0] * tot[k] for k in K) / sum(tot.values()) for j in (0, 1)]
        sw = sum(int((np.abs(f(D[k][0]) - base(D[k][0])) > 1e-12).sum()) for k in K)
        mk = lambda k: "*" if e[k] < champ[k] - 1e-12 else "!" if e[k] > champ[k] + 1e-12 else " "
        print(f"  {lab:36s} | {SC.pc(sum(e[k] * tot[k] for k in K) / sum(tot.values())):.2f}% | " + " | ".join(f"{SC.pc(e[k]):.2f}%{mk(k)}" for k in K)
              + f" | {SC.pc(h[0]):.2f} / {SC.pc(h[1]):.2f} | {sw:,} | {10 ** f(last)[0]:,.0f}")
