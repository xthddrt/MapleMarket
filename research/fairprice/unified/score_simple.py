"""A simpler fair (owner, 2026-12-01: "the fair price logic is good but i feel like its slightly over fitted ... what more
simple overall formulation ... where we might have even less parameters or logic but reach same results"). The middle of
three prices, no hold, no blend weights, no confirmation rule:
    fair = the middle of (S, A, R)   with 1+ ask, else S
    S: Sa (the champion's sales middle) or S5 (the last 20 sales, half weight every 5 back); A: the 10th-percentile ask;
    R: the newest sale (L1) or the middle of the last 3 (L3)
A fat-finger burst (R high) against a book at the old price (A low) and S still low: the middle is low. A new level (R and A
together, S stale): the middle is one of them. Against the champion and the proposal of score_confirm.py.

    <repo>/.venv-research/bin/python score_simple.py <outdir with parts.pkl and parts_equip.pkl> <repo> [<item id>]
"""
import pickle, sys
import numpy as np
import score as SC
import score_level as SL
import score_confirm as CF


def fair(P, s, r):
    S, A, n = P[s], np.nan_to_num(P["A"]), P["n"]
    return np.where(n >= 1, np.median(np.stack([S, A, P[r]]), axis=0), S)


CANDS = {"champion": lambda P: SL.fair(P, "Sa", "S", "0.5"), "proposal (fade 4 d, confirmed level)": lambda P: CF.fair(P, 0.05, "St4")}
for s in ("Sa", "S5", "St4"):
    for r in ("L1", "L3"):
        CANDS[f"middle of ({s}, A, {r})"] = (lambda s, r: lambda P: fair(P, s, r))(s, r)


def blend(P, s):
    S, A = P[s], np.nan_to_num(P["A"]); return np.where(P["n"] >= 1, 0.5 * S + 0.5 * np.clip(A, S - SL.B, S + SL.B), S)


for s in ("Sa", "St4"):   # (the champion's blend, then the middle of it, the ask and the newest sale: the confirmation rule as one median)
    CANDS[f"middle of (blend {s}, A, L1)"] = (lambda s: lambda P: np.where(P["n"] >= 1, np.median(np.stack([blend(P, s), np.nan_to_num(P["A"]), P["L1"]]), axis=0), P[s]))(s)
    CANDS[f"middle of ({s}, A held, L1)"] = (lambda s: lambda P: np.where(P["n"] >= 1, np.median(np.stack([P[s], np.clip(np.nan_to_num(P["A"]), P[s] - SL.B, P[s] + SL.B), P["L1"]]), axis=0), P[s]))(s)
    CANDS[f"blend {s} alone"] = (lambda s: lambda P: blend(P, s))(s)
for s in ("Sp05", "Sp1", "Sp2"):   # (S by time alone: one half-life, no count weights, no window)
    CANDS[f"blend {s} alone"] = (lambda s: lambda P: blend(P, s))(s)
    CANDS[f"blend {s}, confirmed level"] = (lambda s: lambda P: CF.fair(P, 0.05, s))(s)
    CANDS[f"middle of (blend {s}, A, L1)"] = (lambda s: lambda P: np.where(P["n"] >= 1, np.median(np.stack([blend(P, s), np.nan_to_num(P["A"]), P["L1"]]), axis=0), P[s]))(s)

if __name__ == "__main__":
    out, repo = sys.argv[1], sys.argv[2]; item = int(sys.argv[3]) if len(sys.argv) > 3 else 1702048
    parts = pickle.load(open(f"{out}/parts.pkl", "rb"))
    D = SC.items(parts, repo); D["Equipment copies"] = SC.equipment(pickle.load(open(f"{out}/parts_equip.pkl", "rb")), "copy")
    K = SC.KINDS; tot = {k: float(D[k][2].sum()) for k in K}; mid = float(np.median(np.concatenate([D[k][3] for k in K])))
    cols = ("S5", "Sa", "n", "A", "k5", "A5", "ka", "Aa", "St2", "St4", "Sr7", "St1", "L1", "L3", "Sp05", "Sp1", "Sp2")
    last = {k: parts[item]["P"].astype(float)[-1:, i] for i, k in enumerate(cols)}
    base = {k: SC.err(CANDS["champion"](D[k][0]), D[k][1], D[k][2])[0] for k in K}
    print("formula | all | " + " | ".join(K) + " | halves | bias all | the item's fair  (* better than the champion; ! worse)")
    for lab, f in CANDS.items():
        e = {k: SC.err(f(D[k][0]), D[k][1], D[k][2]) for k in K}
        h = [sum(SC.err(f(D[k][0]), D[k][1], D[k][2], (D[k][3] < mid) if j == 0 else (D[k][3] >= mid))[0] * tot[k] for k in K) / sum(tot.values()) for j in (0, 1)]
        mk = lambda k: "*" if e[k][0] < base[k] - 1e-12 else "!" if e[k][0] > base[k] + 1e-12 else " "
        print(f"  {lab:38s} | {SC.pc(sum(e[k][0] * tot[k] for k in K) / sum(tot.values())):.2f}% | " + " | ".join(f"{SC.pc(e[k][0]):.2f}%{mk(k)}" for k in K)
              + f" | {SC.pc(h[0]):.2f} / {SC.pc(h[1]):.2f} | {SC.pc(sum(e[k][1] * tot[k] for k in K) / sum(tot.values())):+.1f}% | {10 ** f(last)[0]:,.0f}")
