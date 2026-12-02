"""The stalled fair (owner, 2026-12-01, Soft Chocolate Fondue Scepter: fair 12.37M while it sold at 19M and its 16 asks start
at 17.5M: "i think its fair is stalling as no recent sales has happened ... the fix ... that generalizes to the formula for
all items that improves or stays same for all items"). The champion against a shortlist, on every sale of every item
(items_hook.py's and equip_points.py's parts, the champion's own Fair tab as live), meso-weighted mean |miss| by kind:
    S: Sa (the champion's: half weight every H sales back), St2 / St4 (the same, each sale also halving every 2 / 4 days
       of age), Sr7 (only the window's sales of the last 7 days, when 3+; else Sa)
    the ask's hold: S / 1.5 .. S x 1.5 (the champion's), S / 2 .. S x 2, S / 1.5 .. S x 2.5
fair = 0.5 S + 0.5 A held (1+ ask), else S.

    <repo>/.venv-research/bin/python score_stall.py <outdir with parts.pkl and parts_equip.pkl> <repo>
"""
import pickle, sys
import numpy as np
import score as SC

BANDS = {"x1.5": (np.log10(1.5), np.log10(1.5)), "x2": (np.log10(2), np.log10(2)), "1.5 / 2.5": (np.log10(1.5), np.log10(2.5))}


def fair(P, s, band):
    lo, hi = BANDS[band]; S = P[s]; A = np.clip(P["A"], S - lo, S + hi)
    return np.where(P["n"] >= 1, 0.5 * S + 0.5 * np.nan_to_num(A), S)


if __name__ == "__main__":
    out, repo = sys.argv[1], sys.argv[2]
    D = SC.items(pickle.load(open(f"{out}/parts.pkl", "rb")), repo); D["Equipment copies"] = SC.equipment(pickle.load(open(f"{out}/parts_equip.pkl", "rb")), "copy")
    K = SC.KINDS; tot = {k: float(D[k][2].sum()) for k in K}; mid = float(np.median(np.concatenate([D[k][3] for k in K])))
    rows = []
    for s in ("Sa", "St2", "St4", "Sr7"):
        for b in BANDS:
            e = {k: SC.err(fair(D[k][0], s, b), D[k][1], D[k][2]) for k in K}
            h = [{k: SC.err(fair(D[k][0], s, b), D[k][1], D[k][2], (D[k][3] < mid) if j == 0 else (D[k][3] >= mid))[0] for k in K} for j in (0, 1)]
            rows.append((sum(e[k][0] * tot[k] for k in K) / sum(tot.values()), s, b, e, h))
    base = next(r for r in rows if r[1] == "Sa" and r[2] == "x1.5")
    print("mean |miss| by mesos (bias); * better than the champion (Sa, x1.5) in that kind; then the two halves of the period, all kinds by mesos")
    print("S | ask hold | all | " + " | ".join(K))
    for a, s, b, e, h in sorted(rows, key=lambda r: r[0]):
        hh = [sum(x[k] * tot[k] for k in K) / sum(tot.values()) for x in h]
        print(f"  {s:4s} | {b:9s} | {SC.pc(a):.2f}% | " + " | ".join(f"{SC.pc(e[k][0]):.2f}%{'*' if e[k][0] < base[3][k][0] - 1e-12 else ' '} ({SC.pc(e[k][1]):+.1f}%)" for k in K)
              + f" | halves {SC.pc(hh[0]):.2f}% / {SC.pc(hh[1]):.2f}%")
