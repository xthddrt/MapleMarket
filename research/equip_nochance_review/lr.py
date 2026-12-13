import json, numpy as np, collections, time
ALL = json.load(open("feat3.json")); R = [r for r in ALL if not r["live"]]
y = np.array([r["want"] for r in R], float); w = np.array([r["price"] for r in R], float)
ln = lambda v: np.log(max(v, 1e-9))
def row(r):
    f = {"ln p/fair": ln(r["d_fair"]), "ln p/sales med": ln(r["d_s"]), "ln p/last sale": ln(r["d_last"]), "ln p/min sale": ln(r["d_smin"]),
         "ln price": ln(r["price"]), "ln n sales": ln(r["n"]), "ln offers 7d": ln(1 + r["cn_7d"]), "ln offers 30d": ln(1 + r["cn_30d"]),
         "ln 1+under+25% 1d": ln(1 + r["c_1d_25"]), "ln 1+under+25% 7d": ln(1 + r["c_7d_25"]), "ln 1+under+25% 30d": ln(1 + r["c_30d_25"]),
         "ln 1+under+10% 7d": ln(1 + r["c_7d_10"]), "has quote med": float(r["d_q"] is not None), "ln p/quote med": ln(r["d_q"]) if r["d_q"] else 0.0,
         "has low 7d": float(r["d_low_7d"] is not None), "ln p/low 7d": ln(r["d_low_7d"]) if r["d_low_7d"] else 0.0,
         "has low 24h": float(r["d_low_24h"] is not None), "ln p/low 24h": ln(r["d_low_24h"]) if r["d_low_24h"] else 0.0,
         "same price before": float(r["same_n"] > 0), "ln 1+days since sale": ln(1 + r["days_last"]), "is sale": float(r["kind"] == "sale"),
         "time": (r["t"] - 1.7947e12) / 2.4e9}
    return f
F = [row(r) for r in R]; names = list(F[0]); X = np.array([[f[n] for n in names] for f in F])
mu, sd = X.mean(0), X.std(0) + 1e-9; Z = np.c_[(X - mu) / sd, np.ones(len(X))]
def fit(Z, y, wt, l2=1.0, it=60):
    b = np.zeros(Z.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-Z @ b)); g = Z.T @ (wt * (p - y)) + l2 * b; Hs = (Z * (wt * p * (1 - p))[:, None]).T @ Z + l2 * np.eye(Z.shape[1])
        b -= np.linalg.solve(Hs, g)
    return b
def auc(x, y, wt):
    pos, neg = wt * y, wt * (1 - y); ux, idx = np.unique(x, return_inverse=True)
    negu = np.bincount(idx, neg); posu = np.bincount(idx, pos); below = np.cumsum(negu) - negu
    return float((posu * (below + negu / 2)).sum() / (pos.sum() * neg.sum()))
ks = sorted({r["key"] for r in R}); rng = np.random.default_rng(0); fold = {k: int(rng.integers(5)) for k in ks}; fo = np.array([fold[r["key"]] for r in R])
one = np.ones(len(R)); s = np.zeros(len(R))
for f in range(5):
    b = fit(Z[fo != f], y[fo != f], one[fo != f]); s[fo == f] = Z[fo == f] @ b
print("causal features, 5-fold by variant: AUC item", round(auc(s, y, one), 3), "meso", round(auc(s, y, w), 3))
b = fit(Z, y, one)
for n, c in sorted(zip(names, b[:-1]), key=lambda x: -abs(x[1])): print(f"  {n:22s} {c:+.2f}")
# precision by score decile (out of fold)
o = np.argsort(-s)
for q in (0.2, 0.4, 0.6, 0.8, 1.0):
    top = o[:int(q * len(o))]; print(f"top {int(q*100)}% by score: want {int(y[top].sum())} not {int((1-y[top]).sum())} precision {y[top].mean():.2f}; mesos want {w[top][y[top]==1].sum()/1e6:.0f}M not {w[top][y[top]==0].sum()/1e6:.0f}M")
# by item and by week
by = collections.defaultdict(list)
for r in R: by[r["item"]].append(r["want"])
print("items with 25+ points, want rate:", sorted(((round(float(np.mean(v)), 2), len(v), k) for k, v in by.items() if len(v) >= 25))[:8], "...", sorted(((round(float(np.mean(v)), 2), len(v), k) for k, v in by.items() if len(v) >= 25))[-6:])
bw = collections.defaultdict(list)
for r in R: bw[time.strftime("%m-%d", time.gmtime((r["t"] // (4 * 864e5)) * 4 * 86400))].append(r["want"])
print("want rate by 4 days:", {k: (len(v), round(float(np.mean(v)), 2)) for k, v in sorted(bw.items())})
