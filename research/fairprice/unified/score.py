"""Score every candidate of one fair formula on every sale of every item, meso-weighted, against live's fairs.

A candidate:  fair = (1 - w) x S + w x A   when m or more asks,   else S          (log10 prices)
    S: S5 (last 20 sales, half weight every 5 sales back) or Sa (the Fair tab's: H = max(5, a tenth of the 24 h's sales))
    A: the asks' 10th percentile; the asks as read (none), those at most 10 x S (drop10), or A held within S / 1.5 .. S x 1.5 (clamp50)
Scored on each sale with 3+ sales before it: miss = log10(fair just before / the sale's price), the mean |miss| weighted
by the sale's mesos, shown as % (10^miss - 1). Items: fair at the last 15-minute tick before the sale (how the Fair tab
runs); equipment copies: at the sale (how the equipment table runs). Live's: the Fair tab's smoothed fair (items), and
equip_feed.price's fair with its demand discount (equipment: S5, 0.5 / 0.5, 3+ asks, drop10, the seller left out).

    <repo>/.venv-research/bin/python score.py <outdir with parts.pkl and parts_equip.pkl> <repo>
"""
import itertools
import pickle
import sys

import numpy as np

SS, WS, MS, FS = ("S5", "Sa"), (0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7), (1, 2, 3, 5), ("none", "drop10", "clamp50")
BAND = np.log10(1.5)
KINDS = ("Stat scrolls", "NX", "Etc (the seven)", "Other items", "Equipment copies")
pc = lambda x: 100 * (10 ** x - 1)   # noqa: E731


def fair(P, s, w, m, f):
    """A candidate's fair from the parts (a dict of arrays: S5, Sa, n, A, k5, A5, ka, Aa)."""
    S = P[s]
    if f == "drop10":
        n, A = (P["k5"], P["A5"]) if s == "S5" else (P["ka"], P["Aa"])
    else:
        n, A = P["n"], P["A"]
        if f == "clamp50": A = np.clip(A, S - BAND, S + BAND)
    return np.where((n >= m) & (w > 0), (1 - w) * S + w * np.nan_to_num(A), S)


def items(parts, repo):
    """{kind: (parts dict, log price, mesos, t, live fair)} of every item sale with 3+ before it."""
    sys.path[:0] = [repo, "/home/bob/MapleMarket/research/lean"]
    import trade_items, fairmodel as M   # (research/lean/fairmodel.py: commit bc4414e)
    out, groups = {}, {}
    for item, d in parts.items():
        g = d["group"]; groups[g] = groups.get(g, 0) + 1
        if g == "other equipment": continue
        kind = ("Etc (the seven)" if trade_items.is_etc(item) else "Stat scrolls" if g == "stat scroll" else "NX" if g in ("NX", "other NX") else "Other items")
        ts, lp, ms = d["ts"], d["lp"], d["mesos"]; i = np.arange(len(ts)) >= 3
        j = np.searchsorted(d["tk"], ts, "left") - 1; i &= j >= 0
        if not i.any(): continue
        P = d["P"][j[i]].astype(float); live = M.smoothed_at(d["tk"], d["L"].astype(float), d["T"].astype(float), ts[i])
        out.setdefault(kind, []).append((P, lp[i], ms[i], ts[i], live))
    print("the Fair tab's groups:", dict(sorted(groups.items(), key=lambda x: -x[1])))
    res = {}
    for kind, L in out.items():
        P = np.concatenate([x[0] for x in L]); keys = ("S5", "Sa", "n", "A", "k5", "A5", "ka", "Aa", "St2", "St4", "Sr7", "St1", "L1", "L3", "Sp05", "Sp1", "Sp2")
        res[kind] = ({k: P[:, c] for c, k in enumerate(keys)}, *(np.concatenate([x[c] for x in L]) for c in range(1, 5)))
    return res


def equipment(E, excl):
    """(parts, log price, mesos, t, live fair) of the equipment sales; excl 'own' (the seller left out) or 'copy'."""
    R, cols = E["R"], E["cols"]; col = lambda k: R[:, cols.index(k)]   # noqa: E731
    P = {k: col(f"{excl}_{k}") for k in ("S5", "Sa", "n", "A", "k5", "A5", "ka", "Aa") + tuple(x for x in ("St2", "St4", "Sr7", "St1", "L1", "L3", "Sp05", "Sp1", "Sp2") if f"{excl}_{x}" in cols)}
    o = {k: col(f"own_{k}") for k in ("S5", "n", "k5", "A5")}
    live = np.where(o["k5"] >= 3, 0.5 * o["S5"] + 0.5 * np.nan_to_num(o["A5"]), o["S5"]) + np.log10(1 - 0.14 / np.sqrt(1 + col("n3")))
    return P, col("y"), col("mesos"), col("t"), live


def err(f, y, w, m=None):
    m = np.ones(len(y), bool) if m is None else m
    e = f[m] - y[m]; return float((w[m] * np.abs(e)).sum() / w[m].sum()), float((w[m] * e).sum() / w[m].sum())


if __name__ == "__main__":
    out, repo = sys.argv[1], sys.argv[2]
    D = items(pickle.load(open(f"{out}/parts.pkl", "rb")), repo); E = pickle.load(open(f"{out}/parts_equip.pkl", "rb"))
    cands = [(s, 0, 1, "none") for s in SS] + list(itertools.product(SS, WS[1:], MS, FS))
    for excl in ("own", "copy"):
        D["Equipment copies"] = equipment(E, excl)
        mid = float(np.median(np.concatenate([D[k][3] for k in KINDS])))
        tot = {k: float(D[k][2].sum()) for k in KINDS}
        print(f"\n===== equipment's sales and asks leaving out {'the seller' if excl == 'own' else 'only the copy itself'}; sales scored: "
              + ", ".join(f"{k} {len(D[k][1]):,} ({tot[k] / 1e9:.1f}B)" for k in KINDS))
        live = {k: err(D[k][4], D[k][1], D[k][2]) for k in KINDS}
        live_all = sum(live[k][0] * tot[k] for k in KINDS) / sum(tot.values())
        print("  LIVE: " + "; ".join(f"{k} {pc(live[k][0]):.2f}% (bias {pc(live[k][1]):+.2f}%)" for k in KINDS) + f"; all {pc(live_all):.2f}%")
        rows = []
        for c in cands:
            e = {k: err(fair(D[k][0], *c), D[k][1], D[k][2]) for k in KINDS}
            rows.append((sum(e[k][0] * tot[k] for k in KINDS) / sum(tot.values()), c, e))
        rows.sort(key=lambda r: r[0])
        print("  S | w | asks needed | ask filter: all (meso-weighted), then each kind (its bias); * = better than live in that kind")
        for a, c, e in rows[:15] + [r for r in rows if r[1] in ((("S5", 0, 1, "none"), ("Sa", 0, 1, "none")))]:
            print(f"   {c[0]} | {c[1]:.1f} | {c[2]} | {c[3]:7s}: {pc(a):.2f}% | " + "; ".join(f"{pc(e[k][0]):.2f}%{'*' if e[k][0] < live[k][0] else ' '} ({pc(e[k][1]):+.1f}%)" for k in KINDS))
        best = rows[0][1]
        for lab, msk in (("first half", lambda k: D[k][3] < mid), ("second half", lambda k: D[k][3] >= mid)):
            print(f"  {lab}: the best " + "; ".join(f"{k} {pc(err(fair(D[k][0], *best), D[k][1], D[k][2], msk(k))[0]):.2f}% (live {pc(err(D[k][4], D[k][1], D[k][2], msk(k))[0]):.2f}%)" for k in KINDS))
