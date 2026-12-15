"""Second proposal: the sales median's depth from the spread the refresh already keeps (sales_fair.sigma: half the middle
68% of a group's last 50 misses, a sale against the fair just before it).
  H = max(today's clamp(N/8, 2, 10), min(0.54 x (sigma / E)^2, 20))     E: how close the sales median should be (log10)
(a median of n sales is off by about 1.25 sigma / sqrt(n); a half of H sales is worth 2.9 H of them.)
This glove replayed on every sale and every other seller's offer read, then a made-up tight item whose price steps up.
Local research only."""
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
half_today, SALES_TODAY, keep_today, SIG = F.half_n, F.SALES, F.keep, [None]

def sigma(m):
    if len(m) < 10:
        return None
    lo, hi = np.percentile(m[-50:], [16, 84])
    return max(0.005, float(hi - lo) / 2)

def depth(e):
    def half(n, limits):
        h = half_today(n, SALES_TODAY if limits is F.SALES else limits)
        return max(h, min(0.5445 * (SIG[0] / e) ** 2, 20.0)) if limits is F.SALES and SIG[0] and e else h
    return half

def run(e, keep_n):
    F.half_n, F.SALES = depth(e), (2.0, 20.0)
    F.keep = lambda limits: keep_n if limits is F.SALES else keep_today(limits)
    SIG[0] = None
    ev = sorted([(t, 0, i) for i, (t, *_) in enumerate(sales)] + [(t, 1, i) for i, (t, _) in enumerate(quotes)])
    known, q_lps, out, m, ff = [], [], [], [], None
    ns = nt = nqt = None
    nq = 0.0
    for t, kind, i in ev:
        if kind == 0:
            _, price, seller, serial = sales[i]
            if ff:
                m.append(math.log10(price) - math.log10(ff)); SIG[0] = sigma(m)
            known.append([price, seller, serial, t]); ns, nt = F.add_n(ns or 0.0, nt, t)
        else:
            q_lps.append(math.log10(quotes[i][1])); nq, nqt = F.add_n(nq, nqt, t)
        if not known:
            continue
        if kind == 1 and t < 1796688000000 and ff:   # (before the plot's week only sales re-price: 4x quicker, same medians at each sale)
            continue
        q = 10 ** F.wmedian(q_lps[-keep_today(F.QUOTES):], F.half_n(nq, F.QUOTES)) if q_lps else None
        p = EF.price({"s": known[-keep_n:], "a": [], "w": [], "ns": ns, "nt": nt, "q": q, "nq": nq, "nqt": nqt}, None, None, t, (), min_n=1)
        if not p:
            continue
        ff = p["fair_formula"]
        if t >= 1796688000000:
            out.append({"t": t, "S": p["s_med"], "ff": ff, "blend": p["blend"], "sig": SIG[0], "H": p.get("s_half"),
                        "bid_ff": P.bid(EF.K, ff, p["chance"], fair=ff)})
    F.half_n, F.SALES, F.keep = half_today, SALES_TODAY, keep_today
    return out

print("the glove, this week (lower fair = what we bid on):")
E = lambda pct: math.log10(1 + pct / 100)
res = {}
for name, e, k in (("today", None, 60), ("good to 15%, keep 120", E(15), 120), ("good to 20%, keep 120", E(20), 120), ("good to 30%, keep 120", E(30), 120),
                   ("good to 20%, keep 60", E(20), 60), ("good to 30%, keep 60", E(30), 60)):
    a = run(e, k); r = a[-1]; ffs = sorted(x["ff"] for x in a); sg = [x["sig"] for x in a if x["sig"]]; hs = [x["H"] for x in a if x["H"]]
    res[name] = a
    print(f"  {name:24} now: σ {r['sig']:.2f}  H {r['H']:.1f}  S {r['S']:>9,.0f}  bid {r['bid_ff']:>8,.0f} | week: lower fair {ffs[0]:>9,.0f} - {ffs[-1]:>9,.0f},"
          f" 5th pct {ffs[len(ffs) // 20]:>8,.0f}, σ {min(sg):.2f}-{max(sg):.2f}, H {min(hs):.1f}-{max(hs):.1f}")
json.dump(res, open(f"{S}/series4.json", "w"))

print("a made-up tight item (2% scatter) whose price steps up at once: sales until the sales median is past halfway")
rng = np.random.default_rng(3)
for vol, n_today in (("few sales (today's H 2)", 8.0), ("many sales (today's H 10)", 200.0)):
    for step in (2, 5):
        lp = list(np.log10(100_000) + rng.normal(0, 0.0086, 80)) + list(np.log10(100_000 * step) + rng.normal(0, 0.0086, 60))
        row = []
        for e in (None, E(15), E(20), E(30)):
            m, hit = [], None
            for i in range(20, len(lp)):
                sg = sigma(m)
                h = half_today(n_today, SALES_TODAY)
                if e and sg:
                    h = max(h, min(0.5445 * (sg / e) ** 2, 20.0))
                s_med = F.wmedian(lp[max(0, i - 120):i], h)
                m.append(lp[i] - s_med)
                if hit is None and i > 80 and s_med > math.log10(100_000 * math.sqrt(step)):
                    hit = i - 80
            row.append(hit)
        print(f"  {vol:26} x{step}: today {row[0]}, good to 15% {row[1]}, 20% {row[2]}, 30% {row[3]}")
