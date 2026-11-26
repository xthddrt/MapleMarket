"""Traffic: the other people inside a store when our scraper opened it (a snapshot = visits an hour x seconds a visit),
by channel, room and place; simple models fitted on the first 60% of the days, scored on the rest."""
import json, sys, collections, warnings
import numpy as np, pandas as pd
warnings.simplefilter("ignore")
S = sys.argv[1]
ours = set(json.load(open(S + "/ours.json")))
A = (1, 2, 3, 4, 5, 6, 13, 14, 15, 16)
NAME = {975: "top", 1185: "middle", 1425: "rock", 1515: "bottom", -445: "top step", -416: "third", -206: "second", -146: "tree step", -86: "step", -26: "ledge", 34: "ground"}
rows = []
for l in open(S + "/visits.jsonl"):
    v = json.loads(l)
    rows.append((int(v[2]), v[3], v[4], v[5], v[6], v[9], v[10], v[11], sum(1 for b in v[12] if b[0] not in ours)))
d = pd.DataFrame(rows, columns=["t", "ch", "room", "x", "y", "cap", "rows", "soldout", "O"]).sort_values("t")
lk = pd.DataFrame([(l["ch"], l["room"], int(l["t"]), len(l["shops"])) for l in map(json.loads, open(S + "/looks2.jsonl"))], columns=["ch", "room", "t", "full"]).sort_values("t")
d = pd.merge_asof(d, lk, on="t", by=["ch", "room"], direction="nearest", tolerance=1800)
d["chfull"] = d.ch.map(lk.groupby("ch").full.mean())
d["floor"] = d.y.map(NAME)
d["lay"] = np.where(d.room.isin(A), "A", "B")
d["dx"] = (d.x - np.where(d.lay == "A", 793, 50)).abs()
d["up"] = np.where(d.floor.isin(["ground", "ledge", "step", "tree step", "rock", "bottom"]), "door's floor or beside it", np.where(d.floor.isin(["second", "middle"]), "one floor up", np.where(d.floor.isna(), "?", "top floor")))
d["chg"] = pd.cut(d.ch, [0, 5, 10, 20, 30, 40], labels=["ch 1-5", "ch 6-10", "ch 11-20", "ch 21-30", "ch 31-40"]).astype(str)
d["rmg"] = pd.cut(d.room, [0, 1, 3, 6, 12, 16, 20], labels=["room 1", "2-3", "4-6", "7-12", "13-16", "17-20"]).astype(str)
d["near"] = pd.cut(d.dx, [-1, 200, 500, 2000], labels=["0-200 px from the door", "200-500", "500+"]).astype(str)
d["fb"] = pd.cut(d.full, [0, 13, 16, 19, 22, 40]).astype(str)
d["rb"] = pd.cut(d.rows, [-1, 4, 8, 12, 18, 24]).astype(str)
d["hr"] = (d.t - 6 * 3600) % 86400 // 3600
m, cut = d.O.mean(), d.t.quantile(0.6)
print(f"visits {len(d)}; people inside per visit {m:.4f}. Below: against that average (1.00), all days | first 60% | later 40%")
def tab(key, minn=1500):
    g = d.groupby(key).agg(O=("O", "sum"), n=("O", "size"))
    a = d[d.t < cut].groupby(key).O.mean() / d[d.t < cut].O.mean(); b = d[d.t >= cut].groupby(key).O.mean() / d[d.t >= cut].O.mean()
    g = g[g.n >= minn]
    return "   " + " | ".join(f"{k}: {r.O / r.n / m:.2f} ({a.get(k, np.nan):.2f}, {b.get(k, np.nan):.2f})" for k, r in g.iterrows())
for key in ("chg", "rmg", "up", "near", "fb", "rb", "cap"):
    print(key); print(tab(key))
print("hour of day (local):"); print("   " + " ".join(f"{int(k)}:{v / m:.1f}" for k, v in d.groupby("hr").O.mean().items()))
c = d.groupby("ch").O.mean() / m; r = d.groupby("room").O.mean() / m
print("by channel: " + " ".join(f"{k}:{v:.2f}" for k, v in c.items()))
print("by room: " + " ".join(f"{k}:{v:.2f}" for k, v in r.items()))
# models, fitted on the earlier days
hrf = d[d.t < cut].groupby("hr").O.mean() / d[d.t < cut].O.mean()
d["E"] = d.hr.map(hrf).fillna(1.0) * m      # (the hour of the day taken out: scrapers aren't in every channel at every hour)
tr, te = d[d.t < cut], d[d.t >= cut].copy()
M = 30.0
def factors(dd, keys, rounds=15):
    f = {k: pd.Series(1.0, index=dd[k].unique()) for k in keys}
    for _ in range(rounds):
        for k in keys:
            other = np.prod([dd[j].map(f[j]).astype(float).to_numpy() for j in keys if j != k], axis=0) if len(keys) > 1 else 1.0
            g = pd.DataFrame({"k": dd[k].to_numpy(), "O": dd.O.to_numpy(), "E": dd.E.to_numpy() * other}).groupby("k").sum()
            f[k] = (g.O + M) / (g.E + M)
    return f
def predict(dd, f): return np.prod([dd[k].map(f[k]).astype(float).fillna(1.0).to_numpy() for k in f], axis=0)
def score(name, mu, npar):
    lam = (te.E * mu).to_numpy(); lam = lam * te.O.sum() / lam.sum(); o = te.O.to_numpy()
    dev = 2 * np.sum(np.where(o > 0, o * np.log(np.maximum(o, 1e-9) / lam), 0) - (o - lam))
    q = pd.qcut(pd.Series(mu).rank(method="first"), 5, labels=False)
    tt = te.assign(q=q.to_numpy(), lam=lam)
    cal = [(g.lam.sum() / g.E.sum() * te.E.sum() / te.O.sum(), g.O.sum() / g.E.sum() * te.E.sum() / te.O.sum()) for _, g in tt.groupby("q")]
    print(f"   {name:34} {npar:3d} numbers | held-out gain {100 * (1 - dev / DEV0):5.2f}% | fifths, predicted -> seen: " + "  ".join(f"{a:.2f}->{b:.2f}" for a, b in cal))
lam0 = te.E.to_numpy() * te.O.sum() / te.E.sum(); o = te.O.to_numpy()
DEV0 = 2 * np.sum(np.where(o > 0, o * np.log(np.maximum(o, 1e-9) / lam0), 0) - (o - lam0))
print(f"fitted on {len(tr)} visits ({int(tr.O.sum())} people seen), scored on {len(te)} later ones ({int(te.O.sum())}):")
for keys in (["ch"], ["room"], ["ch", "room"], ["ch", "room", "up"], ["chg", "rmg"], ["chg", "rmg", "up"], ["rb"], ["ch", "room", "rb"]):
    score(" x ".join(keys), predict(te, factors(tr, keys)), sum(tr[k].nunique() for k in keys))
f = factors(d, ["ch", "room", "up", "rb"])
print("all days, channel: " + " ".join(f"{k}:{v:.2f}" for k, v in f["ch"].sort_index().items()))
print("all days, room: " + " ".join(f"{k}:{v:.2f}" for k, v in f["room"].sort_index().items()))
print("all days, floor:", f["up"].round(2).to_dict()); print("all days, rows in the store:", f["rb"].round(2).to_dict())
json.dump({k: {str(i): round(float(v), 4) for i, v in s.items()} for k, s in f.items()}, open(S + "/traffic_factors.json", "w"), indent=1)
