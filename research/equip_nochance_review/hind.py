import json, bisect, numpy as np, collections
D = "/tmp/claude-1000/s/661459137565/scratchpad/nochance/"
ALL = json.load(open(D + "feat.json")); R = [r for r in ALL if not r["live"]]
keys = {r["key"] for r in R}
grp = {r["key"]: json.loads(r["g"])["s"] for r in json.load(open(D + "grp.json")) if r["key"] in keys}
quotes = {}
for line in open(D + "quote.tsv"):
    k, pts = line.rstrip("\n").split("\t", 1)
    if k in keys: quotes[k] = sorted((t, round(10 ** lp)) for t, _, lp in json.loads(pts))
H = 3600e3
for r in R:
    t, p = r["t"], r["price"]
    s = [(x[0], round(10 ** x[1])) for x in grp[r["key"]]]; q = quotes.get(r["key"], [])
    for name, lo, hi in (("aft7", 0, 168), ("pm7", -168, 168), ("pm3", -72, 72), ("aft30", 0, 720)):
        o = [x[1] for x in q if t + lo * H < x[0] <= t + hi * H and x[0] != t and x[1] != p]
        ss = [x[1] for x in s if t + lo * H < x[0] <= t + hi * H and x[0] != t]
        r["h_low_" + name] = p / min(o + ss) if o + ss else None
        r["h_med_" + name] = p / float(np.median(o + ss)) if o + ss else None
        r["h_n_" + name] = len(o + ss)
        r["h_below_" + name] = sum(1 for x in o + ss if x <= p * 1.1) if o + ss else None   # points around at or under it (+10%)
    r["h_next"] = r["next_sale"] / p if r["next_sale"] else None
y = np.array([r["want"] for r in R]); w = np.array([r["price"] for r in R], float)
def auc(x, y, wt):
    m = ~np.isnan(x); x, yy, wt = x[m], y[m], wt[m]
    pos, neg = wt * yy, wt * (1 - yy); ux, idx = np.unique(x, return_inverse=True)
    negu = np.bincount(idx, neg); posu = np.bincount(idx, pos); below = np.cumsum(negu) - negu
    return float((posu * (below + negu / 2)).sum() / (pos.sum() * neg.sum())), int(m.sum())
for f in ["h_next", "h_low_aft7", "h_low_pm7", "h_low_pm3", "h_low_aft30", "h_med_aft7", "h_med_pm7", "h_med_aft30", "h_below_pm7", "h_below_aft7", "h_below_aft30", "h_n_pm7"]:
    x = np.array([np.nan if r[f] is None else r[f] for r in R], float)
    a, n = auc(x, y, np.ones(len(R))); am, _ = auc(x, y, w)
    print(f"{f:14s} AUC item {max(a, 1 - a):.3f} meso {max(am, 1 - am):.3f} has {n:5d}  want median {np.nanmedian(x[y == 1]):.3g} / not {np.nanmedian(x[y == 0]):.3g}")
for lo, hi in ((0, 0.5), (0.5, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.0), (1.0, 1.2), (1.2, 99)):
    z = [r["want"] for r in R if r["h_low_pm7"] is not None and lo <= r["h_low_pm7"] < hi]; print(f"price / lowest other point within 7 days either side {lo}-{hi}: n {len(z):4d} want {np.mean(z):.2f}")
z = [r["want"] for r in R if r["h_low_pm7"] is None]; print("no other point within 7 days:", len(z), "want", round(float(np.mean(z)), 2))
for b in (0, 1, 2, 3, 5, 10):
    z = [r["want"] for r in R if r["h_below_pm7"] is not None and (r["h_below_pm7"] == b if b < 3 else (3 <= r["h_below_pm7"] < 5 if b == 3 else (5 <= r["h_below_pm7"] < 10 if b == 5 else r["h_below_pm7"] >= 10)))]
    print(f"other points within 7 days at or under price +10%: {b}{'+' if b >= 3 else ''} n {len(z):4d} want {np.mean(z):.2f}")
json.dump(ALL, open(D + "feat2.json", "w"))
