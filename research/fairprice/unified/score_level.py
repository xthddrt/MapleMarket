"""Let the market's new level in (owner, 2026-12-01, the Fondue Scepter at 12.37M: "fair is probably somewhere close to 18 to
20mil where the lowest ask is roughly. so see what you can do to get it there"). Candidates against the champion on every
sale (meso-weighted mean |miss| by kind), the scepter's fair now beside them:
    S: Sa (the champion), St4 / St2 / St1 (each sale also halving every 4 / 2 / 1 days of age)
    the ask's hold: S / 1.5 .. S x 1.5 (the champion's) or ANCHORED: within min(S, R) / 1.5 .. max(S, R) x 1.5, R the
    newest sale (L1) or the middle of the last 3 (L3): when the latest sales left the old range the asks may follow them
    the ask's weight: 0.5, or 0.75 when the newest sale (L1) is nearer the ask than S (the book and the last sale agree)

    <repo>/.venv-research/bin/python score_level.py <outdir with parts.pkl and parts_equip.pkl> <repo> [<item id>]
"""
import pickle, sys
import numpy as np
import score as SC

B = np.log10(1.5)


def fair(P, s, hold, wmode):
    S, A, n = P[s], P["A"], P["n"]
    if hold == "S":
        lo, hi = S - B, S + B
    else:
        R = P[hold]; lo, hi = np.minimum(S, R) - B, np.maximum(S, R) + B
    Ah = np.clip(np.nan_to_num(A), lo, hi)
    w = np.full(len(S), 0.5)
    if wmode == "agree":
        w = np.where(np.abs(P["L1"] - Ah) < np.abs(P["L1"] - S), 0.75, 0.5)
    return np.where(n >= 1, (1 - w) * S + w * Ah, S)


CANDS = [(s, h, wm) for s in ("Sa", "St4", "St2", "St1") for h in ("S", "L1", "L3") for wm in ("0.5", "agree")]

if __name__ == "__main__":
    out, repo = sys.argv[1], sys.argv[2]; item = int(sys.argv[3]) if len(sys.argv) > 3 else 1702048
    parts = pickle.load(open(f"{out}/parts.pkl", "rb"))
    D = SC.items(parts, repo); D["Equipment copies"] = SC.equipment(pickle.load(open(f"{out}/parts_equip.pkl", "rb")), "copy")
    K = SC.KINDS; tot = {k: float(D[k][2].sum()) for k in K}; mid = float(np.median(np.concatenate([D[k][3] for k in K])))
    d = parts[item]; p = d["P"].astype(float)[-1:]
    cols = ("S5", "Sa", "n", "A", "k5", "A5", "ka", "Aa", "St2", "St4", "Sr7", "St1", "L1", "L3")
    last = {k: p[:, i] for i, k in enumerate(cols)}
    rows = []
    for c in CANDS:
        e = {k: SC.err(fair(D[k][0], *c), D[k][1], D[k][2]) for k in K}
        h = [sum(SC.err(fair(D[k][0], *c), D[k][1], D[k][2], (D[k][3] < mid) if j == 0 else (D[k][3] >= mid))[0] * tot[k] for k in K) / sum(tot.values()) for j in (0, 1)]
        rows.append((sum(e[k][0] * tot[k] for k in K) / sum(tot.values()), c, e, h, float(10 ** fair(last, *c)[0])))
    base = next(r for r in rows if r[1] == ("Sa", "S", "0.5"))
    print(f"item {item} now: newest sale {10 ** last['L1'][0]:,.0f}, last 3 middle {10 ** last['L3'][0]:,.0f}, 10th-pct ask {10 ** last['A'][0]:,.0f} ({int(last['n'][0])} asks)")
    print("S | hold | ask weight | all | " + " | ".join(K) + " | halves | the item's fair  (* better than the champion in that kind; ! worse)")
    for a, c, e, h, fi in sorted(rows, key=lambda r: r[0]):
        mark = lambda k: "*" if e[k][0] < base[2][k][0] - 1e-12 else "!" if e[k][0] > base[2][k][0] + 1e-12 else " "
        print(f"  {c[0]:4s} | {c[1]:2s} | {c[2]:5s} | {SC.pc(a):.2f}% | " + " | ".join(f"{SC.pc(e[k][0]):.2f}%{mark(k)}" for k in K)
              + f" | {SC.pc(h[0]):.2f} / {SC.pc(h[1]):.2f} | {fi:,.0f}")
