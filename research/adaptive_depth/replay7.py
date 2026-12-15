"""The built rule on the glove's history: equip_feed.price itself, the group with and without its fair_formula.half_fixed
("sh" 20: the sales median halves every 20 sales), every sale and offer read since 11-11. Local research only."""
import json, math, sys, datetime as dt
import numpy as np
sys.path.insert(0, "/home/bob/MapleMarket/.claude/worktrees/four-fair")
import equip_feed as EF, fair_formula as F, pricing as P, trade_items
S = sys.argv[1]
KEY = next(iter(F.SALES_HALF_FIXED))
d = json.load(open(f"{S}/wg.json"))
ours = set(trade_items.OUR_SELLERS)
tape_s = json.load(open(f"{S}/tape_sales.json")); last = tape_s[-1][0]
sales = sorted([(t, p, s or "x", ser or str(i)) for i, (t, p, s, ser, q) in enumerate(tape_s)] +
               [(r[0], r[2], "ours" if r[4] == "ours" else "x", f"c{i}") for i, r in enumerate(d["chart"]["s"]) if r[0] > last + 1])
tape = json.load(open(f"{S}/tape_listings.json"))
iso = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
quotes = sorted((t, p) for t, p, s in [(r[1] * 1000, r[3], r[2]) for r in tape if not r[5]] +
                [(iso(r[1]) * 1000, r[3], r[2]) for r in d["listings"] if not r[5]] if s not in ours and p)
NOW, DAY = sales[-1][0], 864e5

def run(extra):
    ev = sorted([(t, 0, i) for i, (t, *_) in enumerate(sales)] + [(t, 1, i) for i, (t, _) in enumerate(quotes)])
    known, q_lps, rows = [], [], []
    ns = nt = nqt = None
    nq = 0.0
    def price(t):
        q = 10 ** F.wmedian(q_lps[-F.keep(F.QUOTES):], F.half_n(nq, F.QUOTES)) if q_lps else None
        r = EF.price({"s": known[-F.keep(F.SALES):], "a": [], "w": [], "ns": ns, "nt": nt, "q": q, "nq": nq, "nqt": nqt, **extra}, None, None, t, (), min_n=1)
        return r and (r["fair_formula"], r["blend"], P.bid(EF.K, r["fair_formula"], r["chance"], fair=r["fair_formula"]), r["s_med"], q, r["s_half"])
    for t, kind, i in ev:
        if kind == 1:
            q_lps.append(math.log10(quotes[i][1])); nq, nqt = F.add_n(nq, nqt, t)
            continue
        if len(known) >= 30:
            b = price(t)
            if b:
                rows.append([t, sales[i][1], *b])
        _, pr, seller, serial = sales[i]
        known.append([pr, seller, serial, t]); ns, nt = F.add_n(ns or 0.0, nt, t)
    return rows, price(NOW)

pct = lambda v: 100 * (10 ** v - 1)
out = {}
for name, extra in (("today", {}), ("the rule (20)", F.half_fixed(KEY))):
    rows, end = run(extra); out[name] = {"rows": rows, "end": end}
    line = f"{name:16} now: half {end[5]:.0f} sales, S {end[3]:,.0f}, fair {end[0]:,.0f}, bid {end[2]:,.0f}"
    for label, since in (("7 d", NOW - 7 * DAY), ("14 d", NOW - 14 * DAY), ("since 11-20", 0)):
        r = [x for x in rows if x[0] >= since]
        m = np.median([abs(math.log10(x[1] / x[2])) for x in r])
        ts = [x[0] for x in r] + [NOW]; broken = sum(ts[i + 1] - ts[i] for i, x in enumerate(r) if x[6] and x[2] < 0.5 * x[6]) / (ts[-1] - ts[0])
        line += f" | {label}: miss {pct(m):.1f}%, under half the offers {broken:.0%}, fair {min(x[2] for x in r):,.0f}-{max(x[2] for x in r):,.0f}, half {min(x[7] for x in r):.0f}-{max(x[7] for x in r):.0f}"
    print(line)
json.dump(out, open(f"{S}/series7.json", "w"))
