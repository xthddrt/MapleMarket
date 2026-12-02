"""Lean on the asks when the sales are stale (owner, 2026-12-01: "some sort of formulation where if the sales data is very
stale and you only have asks it is weighted more towards the 10% ask price. would that both fix this item pricing and is a
general improvement?"). On the 4-day fade (St4), a staleness s from 0 (fresh) to 1 (stale) sets both the ask's weight and its
hold, so a stale item's asks count fully and are no longer held near the old sales:
    w = 0.5 + 0.5 s        the ask held within S / 1.5^(1/(1-s)) .. S x 1.5^(1/(1-s))        fair = (1-w) S + w A (logs)
s from:  the days since the newest sale (half at 1 day; at 4 days, the fade's own), the newest sale's age in the item's
usual gaps between sales (half at 2 gaps), or the mean age of the sales behind S by their weight (half at 2 days).
Scored as score_hold.py: by kind (mesos), halves, item by item on the traded items, equipment sale by sale.

    <repo>/.venv-research/bin/python score_stale.py <outdir with parts.pkl> <equipment parts folder> <repo>
"""
import pickle, sys
import numpy as np
import score as SC

B, DAY = np.log10(1.5), 1.0
COLS = ("S5", "Sa", "n", "A", "k5", "A5", "ka", "Aa", "St2", "St4", "Sr7", "St1", "L1", "L3", "Sp05", "Sp1", "Sp2")


def fair(P, stale=None, s_col="St4"):
    S, A = P[s_col], np.nan_to_num(P["A"])
    s = np.zeros(len(S)) if stale is None else np.clip(stale(P), 0, 1)
    w, hold = 0.5 + 0.5 * s, B / np.maximum(1 - s, 1e-9)
    return np.where(P["n"] >= 1, (1 - w) * S + w * np.clip(A, S - hold, S + hold), S)


STALE = {"days since the newest sale, half 1 d": lambda P: 1 - 0.5 ** (P["age"] / 1.0),
         "days since the newest sale, half 4 d": lambda P: 1 - 0.5 ** (P["age"] / 4.0),
         "newest sale in its usual gaps, half 2": lambda P: 1 - 0.5 ** (P["age"] / (2 * np.maximum(P["gap"], 1e-3))),
         "weighted age of the sales, half 2 d": lambda P: 1 - 0.5 ** (P["wage"] / 2.0)}
CANDS = {"champion": lambda P: fair(P, None, "Sa"), "fade alone": lambda P: fair(P)}
CANDS.update({k: (lambda f: lambda P: fair(P, f))(f) for k, f in STALE.items()})


def stale_cols(ts, T):
    """(age, gap, wage) in days at the times T from the sale times ts (sorted, days): the newest sale's age, the mean gap
    between the last 20 sales, the mean age of the sales behind St4 by its weights (items_hook.py's H, window and fade)."""
    k = np.searchsorted(ts, T, "left"); age = np.full(len(T), np.inf); gap = age.copy(); wage = age.copy()
    for u in range(len(T)):
        kk = int(k[u]); t = T[u]
        if kk == 0: continue
        m = min(kk, 20); age[u] = t - ts[kk - 1]; gap[u] = (ts[kk - 1] - ts[kk - m]) / max(m - 1, 1)
        H = max(5.0, 0.1 * int(kk - np.searchsorted(ts, t - DAY, "left"))); na = int(min(kk, max(6 * H, 20)))
        a = t - ts[kk - na:kk]; w = 0.5 ** (np.arange(na)[::-1] / H) * 0.5 ** (a / 4.0); wage[u] = float((w * a).sum() / w.sum())
    return age, gap, wage


def items(parts, repo):
    sys.path[:0] = [repo]
    import trade_items
    out = {}; per = {}
    traded = set(trade_items.buy_ids(__import__("sqlite3").connect(f"file:{repo}/central/central.db?mode=ro", uri=True)))
    for item, d in parts.items():
        g = d["group"]
        if g == "other equipment": continue
        kind = ("Etc (the seven)" if trade_items.is_etc(item) else "Stat scrolls" if g == "stat scroll" else "NX" if g in ("NX", "other NX") else "Other items")
        ts, lp, ms, tk = d["ts"], d["lp"], d["mesos"], d["tk"]; i = np.arange(len(ts)) >= 3
        j = np.searchsorted(tk, ts, "left") - 1; i &= j >= 0
        if not i.any(): continue
        J = j[i]; uj, inv = np.unique(J, return_inverse=True)
        a, g_, wa = stale_cols(ts, tk[uj])
        P = {k: d["P"][J, c].astype(float) for c, k in enumerate(COLS)}; P.update(age=a[inv], gap=g_[inv], wage=wa[inv])
        row = (P, lp[i], ms[i], ts[i]); out.setdefault(kind, []).append(row)
        if item in traded: per[item] = row
    res = {k: ({c: np.concatenate([x[0][c] for x in L]) for c in L[0][0]}, *(np.concatenate([x[n] for x in L]) for n in (1, 2, 3))) for k, L in out.items()}
    return res, per


def equipment(path):
    E = pickle.load(open(f"{path}/parts_equip.pkl", "rb")); R, cols = E["R"], E["cols"]; col = lambda k: R[:, cols.index(k)]   # noqa: E731
    P = {k: col(f"copy_{k}") for k in COLS + ("age", "gap", "wage")}
    return P, col("y"), col("mesos"), col("t")


if __name__ == "__main__":
    out, eqdir, repo = sys.argv[1:4]
    parts = pickle.load(open(f"{out}/parts.pkl", "rb"))
    D, I = items(parts, repo); E = equipment(eqdir); D["Equipment copies"] = E
    K = SC.KINDS; tot = {k: float(D[k][2].sum()) for k in K}; mid = float(np.median(np.concatenate([D[k][3] for k in K])))
    # the scepter: just before its 19M sale (12-01 20:29) and now
    d = parts[1702048]; tk = d["tk"]; jb = int(np.searchsorted(tk, d["ts"][-1], "left") - 1); sel = np.array([jb, len(tk) - 1])
    a, g_, wa = stale_cols(d["ts"], tk[sel]); SP = {k: d["P"][sel, c].astype(float) for c, k in enumerate(COLS)}; SP.update(age=a, gap=g_, wage=wa)
    print(f"{len(I)} traded items with sales; equipment {len(E[1]):,} sales | scepter before its 19M sale: age {a[0]:.2f} d, usual gap {g_[0]:.2f} d, "
          f"weighted age {wa[0]:.2f} d; now: {a[1]:.2f} / {g_[1]:.2f} / {wa[1]:.2f}")
    res = {}
    for lab, f in CANDS.items():
        e = {k: SC.err(f(D[k][0]), D[k][1], D[k][2]) for k in K}
        h = [sum(SC.err(f(D[k][0]), D[k][1], D[k][2], (D[k][3] < mid) if j == 0 else (D[k][3] >= mid))[0] * tot[k] for k in K) / sum(tot.values()) for j in (0, 1)]
        res[lab] = (e, h, {i: SC.err(f(P), y, w)[0] for i, (P, y, w, _) in I.items()}, np.abs(f(E[0]) - E[1]), 10 ** f(SP))
    print("candidate | all (bias) | " + " | ".join(K) + " | halves | traded items closer/farther than the fade | equipment sales closer/farther than the fade | scepter before the sale / now")
    F = res["fade alone"]; C = res["champion"]
    for lab, (e, h, it, eq, sc) in res.items():
        a = sum(e[k][0] * tot[k] for k in K) / sum(tot.values()); b = sum(e[k][1] * tot[k] for k in K) / sum(tot.values())
        mk = lambda k: "*" if e[k][0] < F[0][k][0] - 1e-12 else "!" if e[k][0] > F[0][k][0] + 1e-12 else " "
        ci = sum(it[i] < F[2][i] - 1e-9 for i in it); fi = sum(it[i] > F[2][i] + 1e-9 for i in it)
        print(f"  {lab:38s} | {SC.pc(a):.2f}% ({SC.pc(b):+.1f}%) | " + " | ".join(f"{SC.pc(e[k][0]):.2f}%{mk(k)}" for k in K)
              + f" | {SC.pc(h[0]):.2f} / {SC.pc(h[1]):.2f} | {ci}/{fi} | {int((eq < F[3] - 1e-9).sum())}/{int((eq > F[3] + 1e-9).sum())} | {sc[0] / 1e6:.2f}M / {sc[1] / 1e6:.2f}M")
    print("(* better than the fade alone in that kind, ! worse)")
