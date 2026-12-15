"""Work Gloves WDEF 6, CR 2, 5 left (1082000): which fixed depth of the sales median (it halves every H sales; today
H = N / 8 inside 2-10, 2 for this glove) fits best? Every sale and every other seller's offer read since 11-11, the fair
worked out just before each sale and scored against that sale. Local research only."""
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
half_today, keep_today, NOW = F.half_n, F.keep, sales[-1][0]
DAY = 864e5

def run(depth, keep_n=60):
    """-> rows, one a sale: [t, price, lower fair before, blend before, bid before, S before, Q before], and the end state."""
    F.half_n = (lambda n, limits: depth if limits is F.SALES else half_today(n, limits)) if depth else half_today
    F.keep = lambda limits: keep_n if limits is F.SALES else keep_today(limits)
    ev = sorted([(t, 0, i) for i, (t, *_) in enumerate(sales)] + [(t, 1, i) for i, (t, _) in enumerate(quotes)])
    known, q_lps, rows, p = [], [], [], None
    ns = nt = nqt = None
    nq = 0.0
    def price(t):
        q = 10 ** F.wmedian(q_lps[-keep_today(F.QUOTES):], F.half_n(nq, F.QUOTES)) if q_lps else None
        r = EF.price({"s": known[-keep_n:], "a": [], "w": [], "ns": ns, "nt": nt, "q": q, "nq": nq, "nqt": nqt}, None, None, t, (), min_n=1)
        return r and (r["fair_formula"], r["blend"], P.bid(EF.K, r["fair_formula"], r["chance"], fair=r["fair_formula"]), r["s_med"], q)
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
    end = price(NOW)
    F.half_n, F.keep = half_today, keep_today
    return rows, end

def score(rows, since):
    r = [x for x in rows if x[0] >= since]
    m = np.array([abs(math.log10(x[1] / x[2])) for x in r]); mb = np.array([abs(math.log10(x[1] / x[3])) for x in r])
    # time the fair we bid on sat under half the offer median (a broken bid), each value held until the next sale
    ts = [x[0] for x in r] + [NOW]; broken = sum(ts[i + 1] - ts[i] for i, x in enumerate(r) if x[6] and x[2] < 0.5 * x[6]) / (ts[-1] - ts[0])
    jumps = sum(1 for a, b in zip(r, r[1:]) if abs(math.log10(b[2] / a[2])) > math.log10(1.25))
    pct = lambda v: 100 * (10 ** v - 1)
    return f"{pct(np.median(m)):5.1f}% {pct(np.percentile(m, 75)):5.0f}% {pct(np.median(mb)):6.1f}% {broken:7.0%} {jumps:5d}"

res = {}
print(f"{'':16}|{'last 7 days':^36}|{'last 14 days':^36}|{'since 11-20':^36}|")
h = f"{'miss':>6} {'p75':>6} {'blend':>7} {'broken':>7} {'jumps':>5}"
print(f"{'depth':16}| {h} | {h} | {h} | {'S now':>9} {'fair now':>9} {'bid now':>8}")
for name, depth, k in [("today (2)", None, 60)] + [(f"{x}", float(x), 60) for x in (3, 4, 5, 6, 8, 10, 12, 15, 20, 30)] + [("20, keeps 120", 20.0, 120), ("30, keeps 180", 30.0, 180)]:
    rows, end = run(depth, k); res[name] = rows
    print(f"{name:16}| {score(rows, NOW - 7 * DAY)} | {score(rows, NOW - 14 * DAY)} | {score(rows, 0)} | {end[3]:>9,.0f} {end[0]:>9,.0f} {end[2]:>8,.0f}")
json.dump(res, open(f"{S}/series6.json", "w"))
