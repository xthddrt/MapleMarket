"""A strict improvement, no new rule (owner, 2026-12-01: "this doesn't seem like for sure an improvement given that it adds
complexity and has so many cases it makes it worse. is there no other formulation that is strictly an improvement"). The
4-day fade (St4) with the ask's hold loosened upward only, a number change: A held within S / 1.5 .. S x HI.
Scored per kind (mesos), per half of the period, and item by item (traded items: is each item's meso-weighted |miss|
closer or farther than the fade alone, and than the champion).

    <repo>/.venv-research/bin/python score_hold.py <outdir with parts.pkl and parts_equip.pkl> <repo> [<item id>]
"""
import pickle, sys
import numpy as np
import score as SC

LO = np.log10(1.5)


def fair(P, s="St4", hi=1.5):
    S, A = P[s], np.nan_to_num(P["A"]); top = S + np.log10(hi) if np.isfinite(hi) else np.inf
    return np.where(P["n"] >= 1, 0.5 * S + 0.5 * np.clip(A, S - LO, top), S)


CANDS = {"champion": lambda P: fair(P, "Sa"), "fade alone (x1.5)": lambda P: fair(P)}
for h in (2.0, 2.5, 4.0, np.inf):
    CANDS[f"fade, asks up to x{h:g}"] = (lambda h: lambda P: fair(P, hi=h))(h)


def per_item(parts, repo, traded):
    """{item: (P, log price, mesos)} of every traded item's sales with 3+ before it."""
    out = {}
    for item, d in parts.items():
        if item not in traded: continue
        ts = d["ts"]; i = np.arange(len(ts)) >= 3; j = np.searchsorted(d["tk"], ts, "left") - 1; i &= j >= 0
        if not i.any(): continue
        P = d["P"][j[i]].astype(float)
        out[item] = ({k: P[:, c] for c, k in enumerate(COLS)}, d["lp"][i], d["mesos"][i])
    return out


COLS = ("S5", "Sa", "n", "A", "k5", "A5", "ka", "Aa", "St2", "St4", "Sr7", "St1", "L1", "L3", "Sp05", "Sp1", "Sp2")

if __name__ == "__main__":
    out, repo = sys.argv[1], sys.argv[2]; item = int(sys.argv[3]) if len(sys.argv) > 3 else 1702048
    parts = pickle.load(open(f"{out}/parts.pkl", "rb"))
    D = SC.items(parts, repo); E = SC.equipment(pickle.load(open(f"{out}/parts_equip.pkl", "rb")), "copy"); D["Equipment copies"] = E
    K = SC.KINDS; tot = {k: float(D[k][2].sum()) for k in K}; mid = float(np.median(np.concatenate([D[k][3] for k in K])))
    import sqlite3, trade_items
    traded = set(trade_items.buy_ids(sqlite3.connect(f"file:{repo}/central/central.db?mode=ro", uri=True)))
    I = per_item(parts, repo, traded)
    last = {k: parts[item]["P"].astype(float)[-1:, i] for i, k in enumerate(COLS)}
    res = {}
    for lab, f in CANDS.items():
        e = {k: SC.err(f(D[k][0]), D[k][1], D[k][2])[0] for k in K}
        h = [sum(SC.err(f(D[k][0]), D[k][1], D[k][2], (D[k][3] < mid) if j == 0 else (D[k][3] >= mid))[0] * tot[k] for k in K) / sum(tot.values()) for j in (0, 1)]
        it = {i: SC.err(f(P), y, w)[0] for i, (P, y, w) in I.items()}
        eq = np.abs(f(E[0]) - E[1])
        res[lab] = (e, h, it, eq, float(10 ** f(last)[0]))
    ref = {"champion": res["champion"], "fade alone": res["fade alone (x1.5)"]}
    print(f"{len(I)} traded items with sales scored; equipment copies {len(E[1]):,} sales")
    print("candidate | all | " + " | ".join(K) + " | halves | traded items closer / farther than (champion; fade alone) | equipment sales closer / farther (same) | the item's fair")
    for lab, (e, h, it, eq, fi) in res.items():
        a = sum(e[k] * tot[k] for k in K) / sum(tot.values())
        cmp = []
        for rl, r in ref.items():
            c = sum(it[i] < r[2][i] - 1e-9 for i in it); fa = sum(it[i] > r[2][i] + 1e-9 for i in it)
            ce = int((eq < r[3] - 1e-9).sum()); fe = int((eq > r[3] + 1e-9).sum())
            cmp.append((c, fa, ce, fe))
        mk = lambda k: "*" if e[k] < res["champion"][0][k] - 1e-12 else "!" if e[k] > res["champion"][0][k] + 1e-12 else " "
        print(f"  {lab:24s} | {SC.pc(a):.2f}% | " + " | ".join(f"{SC.pc(e[k]):.2f}%{mk(k)}" for k in K)
              + f" | {SC.pc(h[0]):.2f} / {SC.pc(h[1]):.2f} | {cmp[0][0]}/{cmp[0][1]}; {cmp[1][0]}/{cmp[1][1]} | {cmp[0][2]}/{cmp[0][3]}; {cmp[1][2]}/{cmp[1][3]} | {fi:,.0f}")
