"""Fair capped by the cheapest ask (owner, 2026-12-02, after Brahma bought a Brown Skullcap at 15k on a 250k fair: its
sales were mesos transfers at 100-300k, its asks 150-450: "should we cap fairs at 10% or 20% of lowest ask for all items.
would that both fix this issue and be a good fair price fit for all items still?"). On today's fair (fair.VERSION 5: the
10th-percentile ask in full within S / 5 .. S x 5): fair at most 1.1 x or 1.2 x the cheapest live ask (c1), or the next
cheapest (c2: what a buyer judging the cheapest offer sees with that offer left out); and the +-50% hold with the cap.
Scored as score_far.py, plus how many sales the cap changes and the Brown Skullcap's fair at its last sale.

    <repo>/.venv-research/bin/python score_cap.py <outdir with parts.pkl and eq/parts_equip.pkl> <repo>
"""

import pickle, sqlite3, sys
import numpy as np
import score as SC
import items_hook as IH

B = np.log10(1.5)
COLS = IH.PARTS[:IH.PARTS.index("B5") + 1]   # (stall4's parts: built before c1, c2, A20)


def blend(S, A, n):
    return np.where(n >= 1, 0.5 * S + 0.5 * np.nan_to_num(A), S)


def today(P):
    return blend(P["Sa"], P["A"], P["n"] * (np.abs(np.nan_to_num(P["A"]) - P["Sa"]) <= np.log10(5)))


def capped(f, c, k):
    return np.where(np.isfinite(c), np.minimum(f, c + np.log10(k)), f)


A10 = lambda P: np.where(P["n"] >= 1, P["A"], np.nan)   # noqa: E731  (the 10th-percentile ask, 1+ ask)
CANDS = {"today (0.2x-5x)": today,
         "today, at most the 10th-pct ask": lambda P: capped(today(P), A10(P), 1.0),
         "+-50% hold, at most the 10th-pct ask": lambda P: capped(blend(P["Sa"], np.clip(P["A"], P["Sa"] - B, P["Sa"] + B), P["n"]), A10(P), 1.0)}

if __name__ == "__main__":
    out, repo = sys.argv[1:3]
    sys.path[:0] = [repo]
    import trade_items
    traded = set(trade_items.buy_ids(sqlite3.connect(f"file:{repo}/central/central.db?mode=ro", uri=True)))
    parts = pickle.load(open(f"{out}/parts.pkl", "rb"))
    D, I = {}, {}
    for item, d in parts.items():
        g = d["group"]
        if g == "other equipment": continue
        kind = ("Etc (the seven)" if trade_items.is_etc(item) else "Stat scrolls" if g == "stat scroll" else "NX" if g in ("NX", "other NX") else "Other items")
        ts = d["ts"]; i = np.arange(len(ts)) >= 3; j = np.searchsorted(d["tk"], ts, "left") - 1; i &= j >= 0
        if not i.any(): continue
        P = {k: d["P"][j[i], c].astype(float) for c, k in enumerate(COLS)}; row = (P, d["lp"][i], d["mesos"][i], ts[i])
        D.setdefault(kind, []).append(row)
        if item in traded: I[item] = row
    D = {k: ({c: np.concatenate([x[0][c] for x in L]) for c in COLS}, *(np.concatenate([x[n] for x in L]) for n in (1, 2, 3))) for k, L in D.items()}
    E = pickle.load(open(f"{out}/eq/parts_equip.pkl", "rb")); R, ec = E["R"], E["cols"]
    D["Equipment copies"] = ({k: R[:, ec.index(f"copy_{k}")] for k in COLS if f"copy_{k}" in ec}, R[:, ec.index("y")], R[:, ec.index("mesos")], R[:, ec.index("t")])
    sk = int(np.flatnonzero(R[:, ec.index("item")] == 1002000)[-1])   # (the Brown Skullcap's last identical sale)
    SK = {k: v[[sk]] for k, v in D["Equipment copies"][0].items()}
    K = SC.KINDS; tot = {k: float(D[k][2].sum()) for k in K}; mid = float(np.median(np.concatenate([D[k][3] for k in K])))
    # the two cases
    gl, sc = parts[2040809], parts[1702048]
    import datetime as dt
    jd = lambda *a: dt.datetime(*a, tzinfo=dt.timezone(dt.timedelta(hours=-6))).timestamp() / 86400 + 2440587.5   # (local CST)
    gm = (gl["tk"] >= jd(2026, 11, 26)) & (gl["tk"] < jd(2026, 12, 1))
    GP = {k: gl["P"][gm, c].astype(float) for c, k in enumerate(COLS)}
    t19 = sc["ts"][np.isclose(10 ** sc["lp"], 19e6, rtol=1e-3)][0]
    jb = int(np.searchsorted(sc["tk"], t19, "left") - 1); sel = [jb, len(sc["tk"]) - 1]
    SP = {k: sc["P"][sel, c].astype(float) for c, k in enumerate(COLS)}
    print(f"gloves scroll ticks scored {int(gm.sum())}, its sales middle ~{10 ** np.median(gl['lp']):,.0f}; scepter before its 19M sale / now")
    res = {}
    for lab, f in CANDS.items():
        e = {k: SC.err(f(D[k][0]), D[k][1], D[k][2]) for k in K}
        h = [sum(SC.err(f(D[k][0]), D[k][1], D[k][2], (D[k][3] < mid) if j == 0 else (D[k][3] >= mid))[0] * tot[k] for k in K) / sum(tot.values()) for j in (0, 1)]
        res[lab] = (e, h, {i: SC.err(f(P), y, w)[0] for i, (P, y, w, _) in I.items()}, {k: np.abs(f(D[k][0]) - D[k][1]) for k in K},
                    10 ** np.median(f(GP)), 10 ** np.max(f(GP)), 10 ** f(SP), float(10 ** f(SK)[0]),
                    sum(int((np.abs(f(D[k][0]) - today(D[k][0])) > 1e-9).sum()) for k in K) / sum(len(D[k][1]) for k in K))
    T = res["today (0.2x-5x)"]
    print("candidate | all (bias) | " + " | ".join(K) + " | halves | traded items closer/farther than today | sales closer/farther than today: scrolls, NX, equipment | gloves Nov 26-30 middle (max) | scepter before / now | Brown Skullcap | sales changed")
    for lab, (e, h, it, ab, gmed, gmax, scf, skf, ch) in res.items():
        a = sum(e[k][0] * tot[k] for k in K) / sum(tot.values()); b = sum(e[k][1] * tot[k] for k in K) / sum(tot.values())
        mk = lambda k: "*" if e[k][0] < T[0][k][0] - 1e-12 else "!" if e[k][0] > T[0][k][0] + 1e-12 else " "
        ci = sum(it[i] < T[2][i] - 1e-9 for i in it); fi = sum(it[i] > T[2][i] + 1e-9 for i in it)
        cs = " ".join(f"{int((ab[k] < T[3][k] - 1e-9).sum())}/{int((ab[k] > T[3][k] + 1e-9).sum())}" for k in ("Stat scrolls", "NX", "Equipment copies"))
        print(f"  {lab:32s} | {SC.pc(a):.2f}% ({SC.pc(b):+.1f}%) | " + " | ".join(f"{SC.pc(e[k][0]):.2f}%{mk(k)}" for k in K)
              + f" | {SC.pc(h[0]):.2f} / {SC.pc(h[1]):.2f} | {ci}/{fi} | {cs} | {gmed / 1e3:,.0f}k ({gmax / 1e3:,.0f}k) | {scf[0] / 1e6:.2f}M / {scf[1] / 1e6:.2f}M | {skf:,.0f} | {100 * ch:.1f}%")
    print("(* better than today in that kind, ! worse)")
