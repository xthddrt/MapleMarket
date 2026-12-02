"""The confirmed new level (owner, 2026-12-01: the Fondue Scepter's fair "probably somewhere close to 18 to 20mil where the
lowest ask is roughly"): the champion, except when the newest sale (L1) and the 10th-percentile ask (A) agree with each
other (within TOL) while both sit outside the champion's hold around S (the market left the old level, and a buyer paid
the book's price): then fair = the middle of the two, 0.5 L1 + 0.5 A (logs). A burst of fat-finger sales against a book
at the old price does not agree with it, so it changes nothing.

    <repo>/.venv-research/bin/python score_confirm.py <outdir with parts.pkl and parts_equip.pkl> <repo> [<item id>]
"""
import pickle, sys
import numpy as np
import score as SC
import score_level as SL

B = SL.B


def fair(P, tol, s="Sa"):
    S, A, n, L1 = P[s], np.nan_to_num(P["A"]), P["n"], P["L1"]
    champ = np.where(n >= 1, 0.5 * S + 0.5 * np.clip(A, S - B, S + B), S)
    moved = (n >= 1) & (np.abs(A - S) > B) & (np.abs(L1 - S) > B) & (np.abs(L1 - A) <= np.log10(1 + tol))
    return np.where(moved, 0.5 * L1 + 0.5 * A, champ)


CANDS = [(t, s) for s in ("Sa", "St4", "St2") for t in (0.05, 0.10, 0.20, 0.30)]

if __name__ == "__main__":
    out, repo = sys.argv[1], sys.argv[2]; item = int(sys.argv[3]) if len(sys.argv) > 3 else 1702048
    parts = pickle.load(open(f"{out}/parts.pkl", "rb"))
    D = SC.items(parts, repo); D["Equipment copies"] = SC.equipment(pickle.load(open(f"{out}/parts_equip.pkl", "rb")), "copy")
    K = SC.KINDS; tot = {k: float(D[k][2].sum()) for k in K}; mid = float(np.median(np.concatenate([D[k][3] for k in K])))
    cols = ("S5", "Sa", "n", "A", "k5", "A5", "ka", "Aa", "St2", "St4", "Sr7", "St1", "L1", "L3")
    last = {k: parts[item]["P"].astype(float)[-1:, i] for i, k in enumerate(cols)}
    base = {k: SC.err(SL.fair(D[k][0], "Sa", "S", "0.5"), D[k][1], D[k][2])[0] for k in K}
    print(f"champion: all {SC.pc(sum(base[k] * tot[k] for k in K) / sum(tot.values())):.2f}% | " + " | ".join(f"{SC.pc(base[k]):.2f}%" for k in K))
    print("tolerance | S | all | " + " | ".join(K) + " | halves | sales switched | the item's fair  (* better; ! worse)")
    for t, s in CANDS:
        e = {k: SC.err(fair(D[k][0], t, s), D[k][1], D[k][2])[0] for k in K}
        h = [sum(SC.err(fair(D[k][0], t, s), D[k][1], D[k][2], (D[k][3] < mid) if j == 0 else (D[k][3] >= mid))[0] * tot[k] for k in K) / sum(tot.values()) for j in (0, 1)]
        sw = sum(int(((D[k][0]["n"] >= 1) & (np.abs(fair(D[k][0], t, s) - SL.fair(D[k][0], s, "S", "0.5")) > 1e-12)).sum()) for k in K)
        mk = lambda k: "*" if e[k] < base[k] - 1e-12 else "!" if e[k] > base[k] + 1e-12 else " "
        print(f"  {t:.2f} | {s:3s} | {SC.pc(sum(e[k] * tot[k] for k in K) / sum(tot.values())):.2f}% | " + " | ".join(f"{SC.pc(e[k]):.2f}%{mk(k)}" for k in K)
              + f" | {SC.pc(h[0]):.2f} / {SC.pc(h[1]):.2f} | {sw:,} | {10 ** fair(last, t, s)[0]:,.0f}")
