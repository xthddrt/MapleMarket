# The owner's six: discount vs fair, fair, sales N, quote N, volatility of sales, volatility of quotes; each as known before the point.
import json, math, sys, bisect, numpy as np
sys.path.insert(0, "/home/bob/MapleMarket/.claude/worktrees/four-fair")
import fair_formula as F
D = "/tmp/claude-1000/s/661459137565/scratchpad/nochance/"
ALL = json.load(open(D + "feat4.json")); keys = {r["key"] for r in ALL}
grp = {r["key"]: json.loads(r["g"])["s"] for r in json.load(open(D + "grp.json")) if r["key"] in keys}
quotes = {}
for line in open(D + "quote.tsv"):
    k, pts = line.rstrip("\n").split("\t", 1)
    if k in keys: quotes[k] = sorted((t, lp * math.log(10)) for t, _, lp in json.loads(pts))
HALF = F.HALF_MS; DAY = 864e5
def mad(v):   # a robust spread: 1.48 x the median distance from the median
    m = np.median(v); return 1.4826 * float(np.median(np.abs(np.array(v) - m)))
for r in ALL:
    t = r["t"]; s = [(x[0], x[1] * math.log(10)) for x in grp[r["key"]] if x[0] < t]; q = [x for x in quotes.get(r["key"], []) if x[0] < t]
    lf = math.log(r["fair"])
    sl = [x[1] for x in s][-20:]                       # the sales the median reads (20 at least)
    r["sN"] = sum(0.5 ** ((t - x[0]) / HALF) for x in s)             # sales N faded to now
    r["s_sd"] = float(np.std(sl)); r["s_mad"] = mad(sl)
    r["s_rms"] = float(np.sqrt(np.mean([(x - lf) ** 2 for x in sl])))   # spread of the sales around the fair
    r["s_low"] = float(np.mean([x < math.log(r["price"] * 1.25) for x in sl]))
    qw = [x[1] for x in q if x[0] > t - 30 * DAY][-50:]
    r["qn"] = len(q); r["qn30"] = sum(1 for x in q if x[0] > t - 30 * DAY)
    r["qN"] = sum(0.5 ** ((t - x[0]) / HALF) for x in q)             # quote N faded to now
    r["q_sd"] = float(np.std(qw)) if len(qw) >= 2 else None; r["q_mad"] = mad(qw) if len(qw) >= 3 else None
    r["q_cut"] = len(quotes.get(r["key"], [])) >= 300 and (not q or len(q) < 5)   # the kept 300 offers start after this point
json.dump(ALL, open(D + "feat5.json", "w"))
R = [r for r in ALL if not r["live"]]; y = np.array([r["want"] for r in R], float); w = np.array([r["price"] for r in R], float); one = np.ones(len(R))
print("reviewed", len(R), "points whose offers history is cut off before them:", sum(r["q_cut"] for r in R), "; no offers before:", sum(r["qn"] == 0 for r in R))
def auc(x, yy, wt):
    pos, neg = wt * yy, wt * (1 - yy); ux, idx = np.unique(x, return_inverse=True)
    negu = np.bincount(idx, neg); posu = np.bincount(idx, pos); below = np.cumsum(negu) - negu
    return float((posu * (below + negu / 2)).sum() / (pos.sum() * neg.sum()))
def band(name, f, edges, fmt="g", sub=None):
    rs = [r for r in R if f(r) is not None and (sub is None or sub(r))]; v = np.array([f(r) for r in rs], float); yy = np.array([r["want"] for r in rs], float); ww = np.array([r["price"] for r in rs], float)
    a, am = auc(v, yy, np.ones(len(rs))), auc(v, yy, ww)
    print(f"{name:34s} AUC {max(a,1-a):.2f}{'+' if a>.5 else '-'} meso {max(am,1-am):.2f}{'+' if am>.5 else '-'} |", "  ".join(f"{format(lo, fmt)}-{format(hi, fmt)}: {yy[(v>=lo)&(v<hi)].mean():.2f} ({int(((v>=lo)&(v<hi)).sum())})" for lo, hi in zip(edges, edges[1:]) if ((v>=lo)&(v<hi)).sum()))
qs = lambda f, sub=None: [float(x) for x in np.quantile([f(r) for r in R if f(r) is not None and (sub is None or sub(r))], [0, .2, .4, .6, .8, 1])[:-1]] + [1e18]
for sub_name, sub in (("ALL REVIEWED", None), ("AFTER 1+2 (cap 0.75, profit 60k)", lambda r: r["d_fair"] <= 0.75 and r["profit"] >= 60e3)):
    print("\n==", sub_name, "want rate (points) by fifths ==")
    band("discount: price / fair", lambda r: r["d_fair"], [0, .3, .4, .5, .6, .7, .75, .81], ".2f", sub)
    band("fair (k)", lambda r: r["fair"] / 1e3, [0, 100, 200, 400, 800, 1500, 3000, 1e9], ".0f", sub)
    band("sales count n", lambda r: r["n"], [2, 3, 4, 6, 10, 20, 40, 1e9], ".0f", sub)
    band("sales N (faded, 4-day half-life)", lambda r: r["sN"], qs(lambda r: r["sN"], sub), ".2f", sub)
    band("quote count before", lambda r: r["qn"], [0, 1, 5, 15, 40, 100, 1e9], ".0f", sub)
    band("quote N (faded)", lambda r: r["qN"], qs(lambda r: r["qN"], sub), ".2f", sub)
    band("sales volatility (sd of ln)", lambda r: r["s_sd"], qs(lambda r: r["s_sd"], sub), ".2f", sub)
    band("sales spread around fair (rms)", lambda r: r["s_rms"], qs(lambda r: r["s_rms"], sub), ".2f", sub)
    band("quote volatility (sd of ln)", lambda r: r["q_sd"], qs(lambda r: r["q_sd"], sub), ".2f", sub)
    band("quote volatility (robust)", lambda r: r["q_mad"], qs(lambda r: r["q_mad"], sub), ".2f", sub)
    band("share of sales <= price+25%", lambda r: r["s_low"], [0, 1e-9, .1, .2, .35, .5, 1.01], ".2f", sub)
