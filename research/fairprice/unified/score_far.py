"""Leave far asks out instead of holding them (owner, 2026-12-01: "it was the gloves for accuracy scroll ... that item's asks
was a bimodal thing where people were trying to scam for gloves for attack 60%. but this chocolate fondue scepter asks were
just all strictly higher. so i feel like there is a better formulation to capture the filter. assess"). The gloves scroll's
book: real asks 100-190k and scam asks 1.2-2.0M (10-15 x), at times only the scam ones up; the scepter's: one block moving
9M -> 19M, at most ~2 x its sales middle. Today an ask counts held within S / 1.5 .. S x 1.5, so a scam ask still pulls the fair
up to S x 1.22 and a real move is capped there too. Candidates (today's S = Sa, 0.5 / 0.5, 1+ ask; no ask left: fair = S):
    today's hold; no filter; asks over 3 x S left out (the rest as read); asks outside S / 3 .. 3 x S left out;
    outside S / 5 .. 5 x S left out; over 3 x S left out and the cheap side still held at S / 1.5.
Scored as score_hold.py, plus each case's fair: the gloves scroll on 11-26 .. 11-30, the scepter before its 19M sale and now.

    <repo>/.venv-research/bin/python score_far.py <outdir with parts.pkl and eq/parts_equip.pkl> <repo>
"""
import pickle, sqlite3, sys
import numpy as np
import score as SC
import items_hook as IH

B = np.log10(1.5)
COLS = IH.PARTS[:-1]


def blend(S, A, n):
    return np.where(n >= 1, 0.5 * S + 0.5 * np.nan_to_num(A), S)


CANDS = {"today (held within x1.5)": lambda P: blend(P["Sa"], np.clip(P["A"], P["Sa"] - B, P["Sa"] + B), P["n"]),
         "no filter": lambda P: blend(P["Sa"], P["A"], P["n"]),
         "over 3 x S left out": lambda P: blend(P["Sa"], P["U3"], P["U3n"]),
         "outside x3 either way left out": lambda P: blend(P["Sa"], P["B3"], P["B3n"]),
         "outside x5 either way left out": lambda P: blend(P["Sa"], P["B5"], P["B5n"]),
         "over 3 x S out, cheap side held": lambda P: blend(P["Sa"], np.maximum(P["U3"], P["Sa"] - B), P["U3n"])}
# The same idea on the ask's part as a whole (no asks dropped, so the 10th percentile itself never shifts): today's A, counted
# in full when within S / K .. S x K, ignored (fair = S) when outside; touches only the sales today's hold touches.
for K_ in (2.5, 3.0, 5.0, 10.0):
    CANDS[f"10th-pct ask ignored outside x{K_:g}"] = (lambda L: lambda P: blend(P["Sa"], P["A"], P["n"] * (np.abs(np.nan_to_num(P["A"]) - P["Sa"]) <= L)))(np.log10(K_))
for K_ in (3.0, 5.0):   # (today's hold, and a scam-far ask ignored instead of held: only the far cases change)
    CANDS[f"held x1.5, ignored outside x{K_:g}"] = (lambda L: lambda P: blend(P["Sa"], np.clip(P["A"], P["Sa"] - B, P["Sa"] + B), P["n"] * (np.abs(np.nan_to_num(P["A"]) - P["Sa"]) <= L)))(np.log10(K_))
CANDS["ignored over x5 only, cheap side in full"] = lambda P: blend(P["Sa"], P["A"], P["n"] * (np.nan_to_num(P["A"]) - P["Sa"] <= np.log10(5)))
CANDS["ignored over x3, cheap side held"] = lambda P: blend(P["Sa"], np.maximum(P["A"], P["Sa"] - B), P["n"] * (np.nan_to_num(P["A"]) - P["Sa"] <= np.log10(3)))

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
                    10 ** np.median(f(GP)), 10 ** np.max(f(GP)), 10 ** f(SP))
    T = res["today (held within x1.5)"]
    print("candidate | all (bias) | " + " | ".join(K) + " | halves | traded items closer/farther than today | sales closer/farther than today: scrolls, NX, equipment | gloves Nov 26-30 middle (max) | scepter before / now")
    for lab, (e, h, it, ab, gmed, gmax, scf) in res.items():
        a = sum(e[k][0] * tot[k] for k in K) / sum(tot.values()); b = sum(e[k][1] * tot[k] for k in K) / sum(tot.values())
        mk = lambda k: "*" if e[k][0] < T[0][k][0] - 1e-12 else "!" if e[k][0] > T[0][k][0] + 1e-12 else " "
        ci = sum(it[i] < T[2][i] - 1e-9 for i in it); fi = sum(it[i] > T[2][i] + 1e-9 for i in it)
        cs = " ".join(f"{int((ab[k] < T[3][k] - 1e-9).sum())}/{int((ab[k] > T[3][k] + 1e-9).sum())}" for k in ("Stat scrolls", "NX", "Equipment copies"))
        print(f"  {lab:32s} | {SC.pc(a):.2f}% ({SC.pc(b):+.1f}%) | " + " | ".join(f"{SC.pc(e[k][0]):.2f}%{mk(k)}" for k in K)
              + f" | {SC.pc(h[0]):.2f} / {SC.pc(h[1]):.2f} | {ci}/{fi} | {cs} | {gmed / 1e3:,.0f}k ({gmax / 1e3:,.0f}k) | {scf[0] / 1e6:.2f}M / {scf[1] / 1e6:.2f}M")
    print("(* better than today in that kind, ! worse)")
