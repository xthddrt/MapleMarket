# The shortlist, one table: the S-curve without the chance + a cap + a "month's cloud" line + a profit floor, against the marks.
import json, sys, itertools, numpy as np
sys.path.insert(0, "/home/bob/MapleMarket/.claude/worktrees/four-fair")
import equip_feed as EF
D = "/tmp/claude-1000/s/661459137565/scratchpad/nochance/"
ALL = json.load(open(D + "feat3.json")); keys = {r["key"] for r in ALL}
grp = {r["key"]: json.loads(r["g"])["s"] for r in json.load(open(D + "grp.json")) if r["key"] in keys}
quotes = {}
for line in open(D + "quote.tsv"):
    k, pts = line.rstrip("\n").split("\t", 1)
    if k in keys: quotes[k] = sorted((t, round(10 ** lp)) for t, _, lp in json.loads(pts))
H = 3600e3; XS = (1.143, 1.25, 1.333); WS = (("7d", 168), ("30d", 720))
for r in ALL:
    t, p = r["t"], r["price"]
    s = [(x[0], round(10 ** x[1])) for x in grp[r["key"]] if x[0] < t]; q = [x for x in quotes.get(r["key"], []) if x[0] < t]
    for wn, h in WS:
        v = [x[1] for x in q if x[0] > t - h * H and x[1] != p] + [x[1] for x in s if x[0] > t - h * H]
        r["N" + wn] = len(v)
        for X in XS: r[f"U{wn}{X}"] = sum(1 for z in v if z <= p * X)
    c = r["chance"]; r["nn"] = 2 * c / (1 - c) if c < 1 else 1e9; r["profit"] = 0.97 * r["fair"] - r["price"]
json.dump(ALL, open(D + "feat4.json", "w"))
R = [r for r in ALL if not r["live"]]; LIVE = [r for r in ALL if r["live"]]; C = EF.CURVE
def bid(r, cap): return min(cap, C["lo"] + (C["hi"] - C["lo"]) / (1 + (C["mid"] / r["fair"]) ** C["g"])) * r["fair"]
def rule(cap, wn, X, q, P): return lambda r: r["price"] <= bid(r, cap) and r["profit"] >= P and (q >= 1 or (r[f"U{wn}{X}"] + 1) / (r["N" + wn] + 1) <= q)
tmid = np.median([r["t"] for r in R])
def score(f):
    b = [r for r in R if f(r)]; w = [r for r in b if r["want"]]; u = [r for r in b if not r["want"]]
    wm, um = sum(r["price"] for r in w), sum(r["price"] for r in u)
    h = [np.mean([r["want"] for r in b if (r["t"] < tmid) == early]) if any((r["t"] < tmid) == early for r in b) else 0 for early in (True, False)]
    lk = [r for r in LIVE if f(r)]; ld = [r for r in LIVE if not f(r)]
    nx = lambda rs: [0.97 * r["next_sale"] - r["price"] for r in rs if r["next_sale"]]
    return dict(w=len(w), u=len(u), p=len(w) / max(1, len(b)), wm=wm / 1e6, um=um / 1e6, pm=wm / max(1, wm + um), h1=h[0], h2=h[1], live=len(lk),
                ld_lose=np.mean([x < 0 for x in nx(ld)]) if nx(ld) else 0, lk_lose=np.mean([x < 0 for x in nx(lk)]) if nx(lk) else 0,
                lose=np.mean([x < 0 for x in nx(b)]) if nx(b) else 0, net=sum(nx(b)) / 1e6)
rows = []
for cap, (wn, _), X, q, P in itertools.product((0.80, 0.75), WS, XS, (1, 0.2, 0.15, 0.1, 0.07, 0.05), (40e3, 60e3)):
    if q == 1 and (wn, X) != ("30d", 1.25): continue
    rows.append((cap, wn, X, q, P, score(rule(cap, wn, X, q, P))))
W, Wm = sum(r["want"] for r in R), sum(r["price"] for r in R if r["want"]) / 1e6
U, Um = len(R) - W, sum(r["price"] for r in R if not r["want"]) / 1e6
print(f"all reviewed: want {W} ({Wm:.0f}M) not {U} ({Um:.0f}M)")
hdr = f"{'cap':>4s} {'win':>3s} {'+X':>5s} {'q':>4s} {'P':>3s} | {'want':>4s} {'not':>4s} {'prec':>4s} {'J':>5s} | {'wantM':>5s} {'notM':>4s} {'prec':>4s} {'Jm':>5s} | {'h1':>4s} {'h2':>4s} | {'live':>4s} {'dropL':>5s} {'keepL':>5s} | {'lose':>4s} {'netM':>4s}"
def show(o):
    cap, wn, X, q, P, s = o
    print(f"{cap:4.2f} {wn:>3s} {X:5.3f} {q:4.2f} {P/1e3:3.0f} | {s['w']:4d} {s['u']:4d} {s['p']:4.2f} {s['w']/W - s['u']/U:5.2f} | {s['wm']:5.0f} {s['um']:4.0f} {s['pm']:4.2f} {s['wm']/Wm - s['um']/Um:5.2f} | {s['h1']:4.2f} {s['h2']:4.2f} | {s['live']:4d} {s['ld_lose']:5.2f} {s['lk_lose']:5.2f} | {s['lose']:4.2f} {s['net']:4.0f}")
print("-- best 12 by count (share of wants bought minus share of not-wants bought)"); print(hdr)
[show(o) for o in sorted(rows, key=lambda o: -(o[5]["w"] / W - o[5]["u"] / U))[:12]]
print("-- best 12 by mesos"); print(hdr)
[show(o) for o in sorted(rows, key=lambda o: -(o[5]["wm"] / Wm - o[5]["um"] / Um))[:12]]
print("-- the steps, one lever at a time"); print(hdr)
for o in rows:
    if (o[0], o[1], o[2], o[4]) in ((0.80, "30d", 1.25, 40e3), (0.75, "30d", 1.25, 40e3), (0.75, "30d", 1.25, 60e3)): show(o)
