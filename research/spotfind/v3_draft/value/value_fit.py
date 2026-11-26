"""Spot value from sales: a few simple models fitted on the first 60% of the days, scored on the rest."""
import sys, json, warnings
import numpy as np, pandas as pd
warnings.simplefilter("ignore")
S = sys.argv[1]
st = pd.read_pickle(S + "/fit3.pkl").sort_values("t").reset_index(drop=True)
if len(sys.argv) > 2:   # "market": only rows priced 0.7-1.4 of the item's usual (no give-aways between a player's own characters)
    st["O"], st["E"] = st.Om, st.Em
    st = st[st.E > 0].copy()
    st["hour"] = (st.t // 3600)
    d = st.groupby("hour").agg(O=("O", "sum"), E=("E", "sum")); st["E"] = st.E * st.hour.map((d.O + 50) / (d.E + 50))   # (each hour's level out)
# the stores in the room when it was read: the look of that visit
lk = pd.DataFrame([(l["ch"], l["room"], int(l["t"]), len(l["shops"])) for l in map(json.loads, open(S + "/looks2.jsonl"))], columns=["ch", "room", "t", "full"]).sort_values("t")
st = pd.merge_asof(st, lk, on="t", by=["ch", "room"], direction="nearest", tolerance=1800)
st = st[st.full.notna()].copy()
chfull = lk.groupby("ch").full.mean()
st["chfull"] = st.ch.map(chfull)
print("stores", len(st), "| lift by the stores in the room when read:")
st["fb"] = pd.cut(st.full, [0, 10, 13, 16, 19, 22, 40])
g = st.groupby("fb", observed=True).agg(O=("O", "sum"), E=("E", "sum"), n=("O", "size")); print("   " + " | ".join(f"{k}: {r.O / r.E:.2f} ({int(r.n)})" for k, r in g.iterrows()))
print("   the same inside each channel group (is a fuller room better or worse in the same channels?):")
for cg, d in st.groupby("chg", observed=True):
    g = d.groupby("fb", observed=True).agg(O=("O", "sum"), E=("E", "sum"), n=("O", "size"))
    print(f"      {cg}: " + " | ".join(f"{k}: {r.O / r.E:.2f}" for k, r in g.iterrows() if r.n >= 500))
cut = st.t.quantile(0.6)
tr, te = st[st.t < cut], st[st.t >= cut].copy()
te["E"] = te.E * te.O.sum() / te.E.sum(); tr = tr.assign(E=tr.E * tr.O.sum() / tr.E.sum())
M = 300.0   # shrinkage: a level with fewer than about this many expected sales stays near 1
def factors(d, keys, rounds=20):
    f = {k: pd.Series(1.0, index=d[k].unique()) for k in keys}
    for _ in range(rounds):
        for k in keys:
            other = np.prod([d[j].astype(object).map(f[j]).astype(float).to_numpy() for j in keys if j != k], axis=0) if len(keys) > 1 else 1.0
            g = pd.DataFrame({"k": d[k].to_numpy(), "O": d.O.to_numpy(), "E": d.E.to_numpy() * other}).groupby("k").sum()
            f[k] = (g.O + M) / (g.E + M)
    return f
def predict(d, f): return np.prod([d[k].astype(object).map(f[k]).astype(float).fillna(1.0).to_numpy() for k in f], axis=0)
def score(name, mu, npar):
    mu = mu * te.O.sum() / (te.E * mu).sum()
    lam, o = (te.E * mu).to_numpy(), te.O.to_numpy()
    dev = 2 * np.sum(np.where(o > 0, o * np.log(o / lam), 0) - (o - lam))
    q = pd.qcut(pd.Series(mu), 5, labels=False, duplicates="drop")
    cal = [(g.mu.mul(g.E).sum() / g.E.sum(), g.O.sum() / g.E.sum()) for _, g in te.assign(q=q.to_numpy(), mu=mu).groupby("q")]
    print(f"   {name:46} {npar:3d} numbers | held-out gain {100 * (1 - dev / DEV0):5.2f}% | predicted spread p10-p90 {np.percentile(mu, 10):.2f}-{np.percentile(mu, 90):.2f} | "
          "fifths, predicted -> seen: " + "  ".join(f"{a:.2f}->{b:.2f}" for a, b in cal))
lam0, o = te.E.to_numpy(), te.O.to_numpy()
DEV0 = 2 * np.sum(np.where(o > 0, o * np.log(o / lam0), 0) - (o - lam0))
print(f"fitted on {len(tr)} stores, scored on {len(te)} later ones:")
score("flat (every spot the same)", np.ones(len(te)), 0)
for keys in (["ch"], ["ch", "room"], ["ch", "room", "up"], ["chg", "rmg", "up"], ["chg", "up"]):
    score(" x ".join(keys), predict(te, factors(tr, keys)), sum(tr[k].nunique() for k in keys))
# crowding: one slope on the channel's usual stores per room, and on the room's own count
import numpy.linalg as la
def slope(cols):
    X = np.c_[np.ones(len(tr)), *[tr[c].to_numpy(float) for c in cols]]
    w = tr.E.to_numpy(); y = (tr.O / tr.E).to_numpy()
    b = la.lstsq(X * np.sqrt(w)[:, None], y * np.sqrt(w), rcond=None)[0]
    return b, np.c_[np.ones(len(te)), *[te[c].to_numpy(float) for c in cols]] @ b
for cols in (["chfull"], ["full"], ["chfull", "full"]):
    b, mu = slope(cols)
    score("a line on " + " + ".join(cols) + " " + str(np.round(b, 4).tolist()), np.clip(mu, 0.5, 1.5), len(cols) + 1)
b, mu = slope(["chfull"])
f = factors(tr.assign(E=tr.E * np.clip(np.c_[np.ones(len(tr)), tr.chfull] @ b, 0.5, 1.5)), ["up"])
score("line on chfull x floor group", np.clip(mu, 0.5, 1.5) * predict(te, f), 5)
print("floor group factors:", f["up"].round(3).to_dict())
allf = factors(st.assign(E=st.E * st.O.sum() / st.E.sum()), ["ch", "room", "up"])
json.dump({k: {str(i): round(float(v), 4) for i, v in s.items()} for k, s in allf.items()}, open(S + "/value_factors.json", "w"), indent=1)
print("all days, channel:", " ".join(f"{k}:{v:.2f}" for k, v in allf["ch"].sort_index().items()))
print("all days, room:", " ".join(f"{k}:{v:.2f}" for k, v in allf["room"].sort_index().items()))
print("all days, floor:", allf["up"].round(3).to_dict())
