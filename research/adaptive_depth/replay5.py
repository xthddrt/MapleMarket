"""One-off rule for Work Gloves WDEF 6, CR 2, 5 left (1082000): which fits best? Replayed on every sale and every other
seller's offer read. Rules: today's; a fixed floor (a sale under it doesn't count); a floor at half the offer median;
a fixed depth of 20. Judged on the week's real sales (500k+). Local research only."""
import json, math, sys, datetime as dt
import numpy as np
sys.path.insert(0, "/home/bob/MapleMarket/.claude/worktrees/four-fair")
import equip_feed as EF, fair_formula as F, pricing as P, trade_items
S = sys.argv[1]
d = json.load(open(f"{S}/wg.json"))
ours = set(trade_items.OUR_SELLERS)
tape_s = json.load(open(f"{S}/tape_sales.json")); last = tape_s[-1][0]
sales = sorted([(t, p, s or "x", ser or str(i)) for i, (t, p, s, ser, q) in enumerate(tape_s)] +
               [(r[0], r[2], "ours" if r[4] == "ours" else "x", f"c{i}") for i, r in enumerate(d["chart"]["s"]) if r[0] > last + 1])
tape = json.load(open(f"{S}/tape_listings.json"))
iso = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
quotes = sorted((t, p) for t, p, s in [(r[1] * 1000, r[3], r[2]) for r in tape if not r[5]] +
                [(iso(r[1]) * 1000, r[3], r[2]) for r in d["listings"] if not r[5]] if s not in ours and p)
half_today, WEEK, REAL = F.half_n, 1796688000000 + 864e5, 500_000

def run(floor=0, rel=0.0, depth=None):
    F.half_n = (lambda n, limits: depth if limits is F.SALES else half_today(n, limits)) if depth else half_today
    ev = sorted([(t, 0, i) for i, (t, *_) in enumerate(sales)] + [(t, 1, i) for i, (t, _) in enumerate(quotes)])
    known, q_lps, out, miss, under, ff, bid, q = [], [], [], [], 0, None, None, None
    ns = nt = nqt = None
    nq, left = 0.0, 0
    for t, kind, i in ev:
        if kind == 0:
            _, price, seller, serial = sales[i]
            if t >= WEEK and price >= REAL and ff:
                miss.append(abs(math.log10(price / ff))); under += price <= bid
            if price < floor or (rel and q and price < rel * q):
                left += t >= WEEK
                continue
            known.append([price, seller, serial, t]); ns, nt = F.add_n(ns or 0.0, nt, t)
        else:
            q_lps.append(math.log10(quotes[i][1])); nq, nqt = F.add_n(nq, nqt, t)
            q = 10 ** F.wmedian(q_lps[-F.keep(F.QUOTES):], F.half_n(nq, F.QUOTES))
            if t < WEEK - 864e5 and ff:
                continue
        if not known:
            continue
        p = EF.price({"s": known[-F.keep(F.SALES):], "a": [], "w": [], "ns": ns, "nt": nt, "q": q, "nq": nq, "nqt": nqt}, None, None, t, (), min_n=1)
        if not p:
            continue
        ff = p["fair_formula"]; bid = P.bid(EF.K, ff, p["chance"], fair=ff)
        if t >= WEEK:
            out.append({"t": t, "S": p["s_med"], "Q": q, "ff": ff, "blend": p["blend"], "bid_ff": bid, "ns": ns})
    F.half_n = half_today
    return out, miss, under, left

res = {}
print(f"{'rule':34}{'S now':>10}{'fair now':>10}{'bid now':>9}   {'fair, week':>21}  {'bid, week':>19}  {'miss of real sales':>19}  {'real sales at/under bid':>24}  left out")
for name, kw in (("today", {}), ("floor 300k", {"floor": 300_000}), ("floor 500k", {"floor": 500_000}), ("floor 700k", {"floor": 700_000}),
                 ("floor = half the offer median", {"rel": 0.5}), ("depth 20", {"depth": 20.0}), ("floor 500k + depth 20", {"floor": 500_000, "depth": 20.0})):
    a, miss, under, left = run(**kw); r = a[-1]; res[name] = a
    ffs, bids = sorted(x["ff"] for x in a), sorted(x["bid_ff"] for x in a)
    print(f"{name:34}{r['S']:>10,.0f}{r['ff']:>10,.0f}{r['bid_ff']:>9,.0f}   {ffs[0]:>9,.0f} - {ffs[-1]:>9,.0f}  {bids[0]:>8,.0f} - {bids[-1]:>8,.0f}"
          f"  {100 * (10 ** np.median(miss) - 1):>7.0f}% / {100 * (10 ** np.percentile(miss, 90) - 1):>4.0f}% p90  {under:>12} of {len(miss)}{left:>16}")
json.dump(res, open(f"{S}/series5.json", "w"))
