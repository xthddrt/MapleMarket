"""score_level.py's follow-up: the fast fade only where the market moved. When the asks sit outside the champion's hold
(the 10th-percentile ask beyond Sa / 1.5 .. Sa x 1.5: the book left the old level), the fair is taken with the fast S
(each sale halving every 1 / 2 days of age) and the hold anchored on the middle of the last 3 sales; else the champion.

    <repo>/.venv-research/bin/python score_switch.py <outdir with parts.pkl and parts_equip.pkl> <repo> [<item id>]
"""
import pickle, sys
import numpy as np
import score as SC
import score_level as SL

B = SL.B


def fair(P, fast, anchor, w_moved=0.5):
    Sa, A, n = P["Sa"], np.nan_to_num(P["A"]), P["n"]
    moved = (n >= 1) & (np.abs(A - Sa) > B)
    champ = np.where(n >= 1, 0.5 * Sa + 0.5 * np.clip(A, Sa - B, Sa + B), Sa)
    S = P[fast]; R = P[anchor] if anchor != "S" else S
    Ah = np.clip(A, np.minimum(S, R) - B, np.maximum(S, R) + B)
    return np.where(moved, (1 - w_moved) * S + w_moved * Ah, champ)


CANDS = [(f, a, w) for f in ("St1", "St2", "St4") for a in ("L3", "L1", "S") for w in (0.5, 0.75)]

if __name__ == "__main__":
    out, repo = sys.argv[1], sys.argv[2]; item = int(sys.argv[3]) if len(sys.argv) > 3 else 1702048
    parts = pickle.load(open(f"{out}/parts.pkl", "rb"))
    D = SC.items(parts, repo); D["Equipment copies"] = SC.equipment(pickle.load(open(f"{out}/parts_equip.pkl", "rb")), "copy")
    K = SC.KINDS; tot = {k: float(D[k][2].sum()) for k in K}; mid = float(np.median(np.concatenate([D[k][3] for k in K])))
    cols = ("S5", "Sa", "n", "A", "k5", "A5", "ka", "Aa", "St2", "St4", "Sr7", "St1", "L1", "L3")
    last = {k: parts[item]["P"].astype(float)[-1:, i] for i, k in enumerate(cols)}
    base = {k: SC.err(SL.fair(D[k][0], "Sa", "S", "0.5"), D[k][1], D[k][2])[0] for k in K}
    moved = {k: float(((D[k][0]["n"] >= 1) & (np.abs(np.nan_to_num(D[k][0]["A"]) - D[k][0]["Sa"]) > B)).mean()) for k in K}
    print("sales where the book had left the champion's hold: " + ", ".join(f"{k} {100 * moved[k]:.1f}%" for k in K))
    print(f"champion: all {SC.pc(sum(base[k] * tot[k] for k in K) / sum(tot.values())):.2f}% | " + " | ".join(f"{SC.pc(base[k]):.2f}%" for k in K))
    rows = []
    for c in CANDS:
        e = {k: SC.err(fair(D[k][0], *c), D[k][1], D[k][2])[0] for k in K}
        h = [sum(SC.err(fair(D[k][0], *c), D[k][1], D[k][2], (D[k][3] < mid) if j == 0 else (D[k][3] >= mid))[0] * tot[k] for k in K) / sum(tot.values()) for j in (0, 1)]
        rows.append((sum(e[k] * tot[k] for k in K) / sum(tot.values()), c, e, h, float(10 ** fair(last, *c)[0])))
    print("fast S | hold anchor | ask weight when moved | all | " + " | ".join(K) + " | halves | the item's fair  (* better than the champion; ! worse)")
    for a, c, e, h, fi in sorted(rows, key=lambda r: r[0]):
        mk = lambda k: "*" if e[k] < base[k] - 1e-12 else "!" if e[k] > base[k] + 1e-12 else " "
        print(f"  {c[0]} | {c[1]:2s} | {c[2]:.2f} | {SC.pc(a):.2f}% | " + " | ".join(f"{SC.pc(e[k]):.2f}%{mk(k)}" for k in K) + f" | {SC.pc(h[0]):.2f} / {SC.pc(h[1]):.2f} | {fi:,.0f}")
