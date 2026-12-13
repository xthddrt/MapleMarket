# Features of every no-chance buy (replay.py's nochance.json), each from what was known before the point.
import json, math, sys, bisect, statistics
sys.path.insert(0, "/home/bob/MapleMarket/.claude/worktrees/four-fair")
import fair_formula as F
D = "/tmp/claude-1000/s/661459137565/scratchpad/nochance/"
B = json.load(open(D + "nochance.json"))["buys"]
wants = set(json.load(open(D + "wants.json")))
by = {}
for b in B:
    by.setdefault(b["key"], []).append(b)
# the page's point ids: build.py's order (variants by their dearest non-live buy, points in time order)
keys = [k for k, v in by.items() if any(not b["live"] for b in v)]
keys.sort(key=lambda k: -max(b["price"] for b in by[k] if not b["live"]))
pid = 0
for k in keys:
    for b in sorted(by[k], key=lambda b: b["t"]):
        if not b["live"]:
            b["pid"] = pid; b["want"] = int(pid in wants); pid += 1
assert pid == 2379, pid
grp = {r["key"]: json.loads(r["g"])["s"] for r in json.load(open(D + "grp.json"))}
quotes = {}
for line in open(D + "quote.tsv"):
    k, pts = line.rstrip("\n").split("\t", 1)
    if k in by: quotes[k] = sorted((t, round(10 ** lp)) for t, _, lp in json.loads(pts))
H = 3600e3
WIN = (("1h", 1), ("24h", 24), ("3d", 72), ("7d", 168), ("30d", 720))
rows = []
for k, pts in by.items():
    s = sorted((r[0], round(10 ** r[1])) for r in grp[k]); st = [x[0] for x in s]
    q = quotes.get(k, []); qt = [x[0] for x in q]
    for b in pts:
        t, p = b["t"], b["price"]
        S = s[:bisect.bisect_left(st, t)]; Q = q[:bisect.bisect_left(qt, t)]
        r = dict(b, d_fair=p / b["fair"], d_bid=p / b["bid_nc"], d_s=p / b["s_med"], d_q=p / b["q_med"] if b["q_med"] else None,
                 d_last=p / S[-1][1], d_smin=p / min(x[1] for x in S), days_last=(t - S[-1][0]) / (24 * H),
                 n_s7=sum(1 for x in S if x[0] > t - 168 * H), nq_all=len(Q))
        for name, h in WIN:
            w = [x[1] for x in Q if x[0] > t - h * H]; o = [x for x in w if x != p]
            r["no_" + name] = len(o); r["low_" + name] = min(o) if o else None
            r["d_low_" + name] = p / min(o) if o else None
        o7 = [x[1] for x in Q if x[0] > t - 168 * H and x[1] != p]
        s7 = [x[1] for x in S if x[0] > t - 168 * H]
        r["d_los7"] = p / min(o7 + s7) if o7 + s7 else None          # lowest other offer or sale of 7 days
        cl = F.credible_low(o7, 0); r["d_cl7"] = p / cl if cl else None
        r["d_med7"] = p / statistics.median(o7) if o7 else None
        r["below7"] = sum(1 for x in o7 if x <= p * 1.05) / len(o7) if o7 else None   # share of the week's offers at or under it
        same = [x[0] for x in Q if x[1] == p and x[0] > t - 168 * H]
        r["same_n"] = len(same); r["same_h"] = (t - min(same)) / H if same else 0.0
        nxt = [x for x in s if x[0] > t]
        r["next_sale"] = nxt[0][1] if nxt else None; r["next_h"] = (nxt[0][0] - t) / H if nxt else None
        rows.append(r)
json.dump(rows, open(D + "feat.json", "w"))
o = [r for r in rows if not r["live"]]
print(len(rows), "points;", len(o), "reviewed;", sum(r["want"] for r in o), "wanted")
