import json, math, numpy as np
D = "/tmp/claude-1000/s/661459137565/scratchpad/nochance/"
ALL = json.load(open(D + "feat5.json")); DAY = 864e5
first = {}; cnt = {}
for line in open(D + "quote.tsv"):
    k, pts = line.rstrip("\n").split("\t", 1)
    if any(1 for _ in ()) : pass
    p = json.loads(pts); first[k] = min(x[0] for x in p); cnt[k] = len(p)
for r in ALL:
    k = r["key"]; r["part"] = (not r["q_cut"]) and cnt.get(k, 0) >= 300 and r["t"] < first[k] + 12 * DAY
json.dump(ALL, open(D + "feat5.json", "w"))
R = [r for r in ALL if not r["live"]]
print("reviewed:", len(R), "| offers cut off before the point:", sum(r["q_cut"] for r in R), "| partly (kept offers start < 12 days before):", sum(r["part"] for r in R), "| full history:", sum(not r["q_cut"] and not r["part"] for r in R))
for name, g in (("cut", lambda r: r["q_cut"]), ("partly", lambda r: r["part"]), ("full", lambda r: not r["q_cut"] and not r["part"])):
    x = [r for r in R if g(r)]; print(f"  {name:7s} want rate {np.mean([r['want'] for r in x]):.2f}  mesos {sum(r['price'] for r in x)/1e6:.0f}M")
B = [r for r in R if not r["q_cut"] and r["d_fair"] <= 0.75 and r["profit"] >= 60e3]      # after 1 + 2, offers known
print("after 1+2 with offers known:", len(B), "want", sum(r["want"] for r in B), "| no quote spread (under 2 offers in 30 d):", sum(r["q_sd"] is None for r in B))
y = np.array([r["want"] for r in B], float); w = np.array([r["price"] for r in B], float); one = np.ones(len(B))
def auc(x, yy, wt):
    pos, neg = wt * yy, wt * (1 - yy); ux, idx = np.unique(x, return_inverse=True)
    negu = np.bincount(idx, neg); posu = np.bincount(idx, pos); below = np.cumsum(negu) - negu
    return float((posu * (below + negu / 2)).sum() / (pos.sum() * neg.sum()))
disc = lambda r: math.log(r["fair"] / r["price"])
qs = lambda r: r["q_sd"] if r["q_sd"] is not None else r["s_sd"]
cands = {
 "discount ln(fair/price)": disc, "quote vol": lambda r: -qs(r), "sales vol": lambda r: -r["s_sd"], "quote N": lambda r: r["qN"], "sales n": lambda r: r["n"], "fair": lambda r: r["fair"],
 "z = disc / quote vol": lambda r: disc(r) / max(qs(r), 0.05), "z = disc / sales vol": lambda r: disc(r) / max(r["s_sd"], 0.05),
 "z = disc / max(q,s) vol": lambda r: disc(r) / max(qs(r), r["s_sd"], 0.05), "z = disc / mean(q,s) vol": lambda r: disc(r) / max((qs(r) + r["s_sd"]) / 2, 0.05),
 "disc - 1.0 x quote vol": lambda r: disc(r) - qs(r), "disc - 0.5 x quote vol": lambda r: disc(r) - 0.5 * qs(r), "disc - 1.5 x quote vol": lambda r: disc(r) - 1.5 * qs(r),
 "disc - 1.0 x (q + s)/2": lambda r: disc(r) - (qs(r) + r["s_sd"]) / 2, "disc - q vol - 0.5 s vol": lambda r: disc(r) - qs(r) - 0.5 * r["s_sd"],
 "disc - 1.0 x max(q, s)": lambda r: disc(r) - max(qs(r), r["s_sd"]),
 "z_q x qN/(qN+10)": lambda r: disc(r) / max(qs(r), 0.05) * r["qN"] / (r["qN"] + 10),
 "disc - q vol + 0.1 ln(1+qN)": lambda r: disc(r) - qs(r) + 0.1 * math.log(1 + r["qN"]),
}
for k, f in cands.items():
    x = np.array([f(r) for r in B]); print(f"{k:30s} AUC item {auc(x, y, one):.3f} meso {auc(x, y, w):.3f}")
# all six together (logistic, 5-fold by variant)
X = np.array([[disc(r), math.log(r["fair"]), math.log(r["n"]), math.log(1 + r["qN"]), r["s_sd"], qs(r)] for r in B]); names = ["discount", "ln fair", "ln sales n", "ln 1+quote N", "sales vol", "quote vol"]
mu, sd = X.mean(0), X.std(0); Z = np.c_[(X - mu) / sd, one]
def fit(Z, y, l2=1.0):
    b = np.zeros(Z.shape[1])
    for _ in range(50):
        p = 1 / (1 + np.exp(-Z @ b)); b -= np.linalg.solve((Z * (p * (1 - p))[:, None]).T @ Z + l2 * np.eye(Z.shape[1]), Z.T @ (p - y) + l2 * b)
    return b
rng = np.random.default_rng(0); fold = {k: int(rng.integers(5)) for k in sorted({r["key"] for r in B})}; fo = np.array([fold[r["key"]] for r in B]); s = np.zeros(len(B))
for f in range(5): s[fo == f] = Z[fo == f] @ fit(Z[fo != f], y[fo != f])
b = fit(Z, y)
print("six together, out of fold: AUC item", round(auc(s, y, one), 3), "meso", round(auc(s, y, w), 3))
print("weights per 1 sd:", {n: round(float(c), 2) for n, c in zip(names, b[:-1])}, "| raw per unit:", {n: round(float(c / d), 2) for n, c, d in zip(names, b[:-1], sd)})
