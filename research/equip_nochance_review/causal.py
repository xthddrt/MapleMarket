import json, bisect, numpy as np
D = "/tmp/claude-1000/s/661459137565/scratchpad/nochance/"
ALL = json.load(open(D + "feat2.json"))
keys = {r["key"] for r in ALL}
grp = {r["key"]: json.loads(r["g"])["s"] for r in json.load(open(D + "grp.json")) if r["key"] in keys}
quotes = {}
for line in open(D + "quote.tsv"):
    k, pts = line.rstrip("\n").split("\t", 1)
    if k in keys: quotes[k] = sorted((t, round(10 ** lp)) for t, _, lp in json.loads(pts))
H = 3600e3
for r in ALL:
    t, p = r["t"], r["price"]
    s = [(x[0], round(10 ** x[1])) for x in grp[r["key"]] if x[0] < t]; q = [x for x in quotes.get(r["key"], []) if x[0] < t]
    for wn, h in (("1d", 24), ("3d", 72), ("7d", 168), ("14d", 336), ("30d", 720)):
        o = [x[1] for x in q if x[0] > t - h * H and x[1] != p]; ss = [x[1] for x in s if x[0] > t - h * H]
        for xn, X in (("0", 1.0), ("10", 1.1), ("25", 1.25)):
            r[f"c_{wn}_{xn}"] = sum(1 for v in o + ss if v <= p * X)      # other offers and sales of the window at or under price x X
            r[f"co_{wn}_{xn}"] = sum(1 for v in o if v <= p * X)           # offers alone
        r[f"cn_{wn}"] = len(o + ss)
json.dump(ALL, open(D + "feat3.json", "w"))
R = [r for r in ALL if not r["live"]]
y = np.array([r["want"] for r in R]); w = np.array([r["price"] for r in R], float)
def auc(x, y, wt):
    pos, neg = wt * y, wt * (1 - y); ux, idx = np.unique(x, return_inverse=True)
    negu = np.bincount(idx, neg); posu = np.bincount(idx, pos); below = np.cumsum(negu) - negu
    return float((posu * (below + negu / 2)).sum() / (pos.sum() * neg.sum()))
for f in [f"{c}_{wn}_{xn}" for c in ("c", "co") for wn in ("1d", "3d", "7d", "14d", "30d") for xn in ("0", "10", "25")]:
    x = np.array([r[f] for r in R], float); a, am = auc(x, y, np.ones(len(R))), auc(x, y, w)
    print(f"{f:10s} AUC item {1 - a:.3f} meso {1 - am:.3f}  want median {np.median(x[y == 1]):.0f} / not {np.median(x[y == 0]):.0f}   want rate at 0: {y[x == 0].mean():.2f} (n {int((x == 0).sum())}), 1-2: {y[(x > 0) & (x < 3)].mean():.2f}, 3+: {y[x >= 3].mean():.2f} (n {int((x >= 3).sum())})")
