# Final table: bid = fair x min(S-curve capped 0.75, exp(-k x volatility)), profit 60k. Cut-off points get a later-offers proxy, flagged.
import json, math, numpy as np
D = "/tmp/claude-1000/s/661459137565/scratchpad/nochance/"
ALL = json.load(open(D + "feat5.json")); DAY = 864e5
quotes = {}; keys = {r["key"] for r in ALL}
for line in open(D + "quote.tsv"):
    k, pts = line.rstrip("\n").split("\t", 1)
    if k in keys: quotes[k] = sorted((t, lp * math.log(10)) for t, _, lp in json.loads(pts))
for r in ALL:
    r["disc"] = math.log(r["fair"] / r["price"])
    aft = [x[1] for x in quotes.get(r["key"], []) if x[0] >= r["t"]][:50]          # the first 50 offers after the point
    r["q_aft"] = float(np.std(aft)) if len(aft) >= 5 else None
R = [r for r in ALL if not r["live"]]; LIVE = [r for r in ALL if r["live"]]
both = [r for r in R if not r["q_cut"] and r["q_sd"] is not None and r["q_aft"] is not None]
a, b = np.array([r["q_sd"] for r in both]), np.array([r["q_aft"] for r in both])
print(f"is quote volatility steady? before vs after the point on {len(both)} points: correlation {np.corrcoef(a, b)[0,1]:.2f}, median before {np.median(a):.2f} after {np.median(b):.2f}")
for r in ALL:
    q = r["q_sd"] if not r["q_cut"] else r["q_aft"]
    r["vol"] = max(q if q is not None else 0, r["s_sd"])
base = lambda r: r["d_fair"] <= 0.75 and r["profit"] >= 60e3
def line(name, f, S, liv=True):
    W, U = sum(r["want"] for r in S), sum(1 - r["want"] for r in S); Wm = sum(r["price"] for r in S if r["want"]) / 1e6; Um = sum(r["price"] for r in S if not r["want"]) / 1e6
    b = [r for r in S if f(r)]; w = sum(r["want"] for r in b); u = len(b) - w; wm = sum(r["price"] for r in b if r["want"]) / 1e6; um = sum(r["price"] for r in b if not r["want"]) / 1e6
    nx = [0.97 * r["next_sale"] - r["price"] for r in b if r["next_sale"]]
    print(f"{name:40s} want {w:4d} ({w/W:4.0%}) not {u:4d} ({u/U:4.0%}) J {w/W-u/U:.2f} | {wm:4.0f}M ({wm/Wm:4.0%}) vs {um:4.0f}M ({um/Um:4.0%}) Jm {wm/Wm-um/Um:.2f} | lose {np.mean([x < 0 for x in nx]) if nx else 0:.2f} | live kept {sum(1 for r in LIVE if f(r)) if liv else ''}")
for nm, S in (("ALL 2,379 (503 on the later-offers proxy)", R), ("the 1,876 with offers known before", [r for r in R if not r["q_cut"]]), ("the 503 cut-off ones (proxy)", [r for r in R if r["q_cut"]])):
    print("==", nm)
    line("no chance only", lambda r: True, S)
    line("1+2", base, S)
    for k in (1.0, 1.25, 1.5, 2.0): line(f"1+2 + discount >= {k} x volatility", lambda r, k=k: base(r) and r["disc"] >= k * r["vol"], S)
    line("  k 1.25 x (1 + 1/n sales)", lambda r: base(r) and r["disc"] >= 1.25 * r["vol"] * (1 + 1 / r["n"]), S)
    line("  k 1.0, no cap, profit 40k", lambda r: r["disc"] >= 1.0 * r["vol"], S)
    line("old 3: 30-day line 15%", lambda r: base(r) and (r["U30d1.25"] + 1) / (r["N30d"] + 1) <= 0.15, S)
# what the rule looks like as a share of fair
v = np.array([r["vol"] for r in R]); print("volatility fifths of the reviewed points:", [round(float(x), 2) for x in np.quantile(v, [.1, .3, .5, .7, .9])], "-> max share of fair at k 1.25:", [round(min(0.75, math.exp(-1.25 * float(x))), 2) for x in np.quantile(v, [.1, .3, .5, .7, .9])])
# want rate grid: discount band x volatility band (after 1+2, offers known)
K = [r for r in R if not r["q_cut"] and base(r)]
print("want rate (points), price/fair down, volatility across (0-.2, .2-.35, .35-.5, .5+):")
for lo, hi in ((0, .4), (.4, .55), (.55, .65), (.65, .75)):
    print(f"  {lo:.2f}-{hi:.2f}:", "  ".join((lambda x: f"{np.mean([r['want'] for r in x]):.2f} ({len(x):3d})" if x else "   -     ")([r for r in K if lo <= r["d_fair"] < hi and a0 <= r["vol"] < a1]) for a0, a1 in ((0, .2), (.2, .35), (.35, .5), (.5, 9))))
