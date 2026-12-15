"""One formulation, two speeds: today's fair, but a group's sales median reads deeper the more its own sales jump about.
  H = max(today's clamp(N/8, 2, 10), min(J / J0, 20)),  J = the 75th percentile of |log10 price step| between one sale and
  the next, over its last 20 sales. A tight group: J small, H today's. A scattered one: H up to the old 20.
This glove, replayed on every sale and every other seller's offer read (no ask cap). Local research only."""
import json, math, sys, datetime as dt
sys.path.insert(0, "/home/bob/MapleMarket/.claude/worktrees/four-fair")
import equip_feed as EF, fair_formula as F, pricing as P, trade_items
S, J0 = sys.argv[1], float(sys.argv[2])
d = json.load(open(f"{S}/wg.json"))
ours = set(trade_items.OUR_SELLERS)
tape_s = json.load(open(f"{S}/tape_sales.json")); last = tape_s[-1][0]
sales = sorted([(t, p, s or "x", ser or str(i)) for i, (t, p, s, ser, q) in enumerate(tape_s)] +
               [(r[0], r[2], "ours" if r[4] == "ours" else "x", f"c{i}") for i, r in enumerate(d["chart"]["s"]) if r[0] > last + 1])
tape = json.load(open(f"{S}/tape_listings.json"))
iso = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
quotes = sorted((t, p) for t, p, s in [(r[1] * 1000, r[3], r[2]) for r in tape if not r[5]] +
                [(iso(r[1]) * 1000, r[3], r[2]) for r in d["listings"] if not r[5]] if s not in ours and p)
half_today, SALES_TODAY, J = F.half_n, F.SALES, [0.0]

def jump(prices, n=20):
    lp = [math.log10(p) for p in prices[-(n + 1):]]
    st = sorted(abs(a - b) for a, b in zip(lp[1:], lp))
    return st[int(0.75 * (len(st) - 1))] if st else 0.0

def half_adaptive(n, limits):
    h = half_today(n, SALES_TODAY if limits is F.SALES else limits)
    return max(h, min(J[0] / J0, 20.0)) if limits is F.SALES else h

def run(adaptive):
    F.half_n, F.SALES = (half_adaptive, (2.0, 20.0)) if adaptive else (half_today, SALES_TODAY)   # (keep: 120 sales when adaptive)
    ev = sorted([(t, 0, i) for i, (t, *_) in enumerate(sales)] + [(t, 1, i) for i, (t, _) in enumerate(quotes)])
    known, q_lps, out = [], [], []
    ns = nt = nqt = None
    nq = 0.0
    for t, kind, i in ev:
        if kind == 0:
            _, price, seller, serial = sales[i]
            known.append([price, seller, serial, t]); ns, nt = F.add_n(ns or 0.0, nt, t)
            J[0] = jump([r[0] for r in known])
        else:
            q_lps.append(math.log10(quotes[i][1])); nq, nqt = F.add_n(nq, nqt, t)
        if not known or t < 1796688000000:
            continue
        q = 10 ** F.wmedian(q_lps[-F.keep(F.QUOTES):], F.half_n(nq, F.QUOTES)) if q_lps else None
        p = EF.price({"s": known[-F.keep(F.SALES):], "a": [], "w": [], "ns": ns, "nt": nt, "q": q, "nq": nq, "nqt": nqt}, None, None, t, (), min_n=1)
        if not p:
            continue
        bl, cn = p["blend"], p["chance_n"]
        out.append({"t": t, "S": p["s_med"], "ff": p["fair_formula"], "blend": bl, "J": J[0], "H": p.get("s_half"),
                    "bid_ff": P.bid(EF.K, p["fair_formula"], p["chance"], fair=p["fair_formula"]),
                    "bid_blend": P.bid(EF.K, bl, cn * bl / (cn * bl + P.CHANCE_BAR))})
    F.half_n, F.SALES = half_today, SALES_TODAY
    return out

a = run(True)
r = a[-1]
js = sorted(x["J"] for x in a); ffs = sorted(x["ff"] for x in a)
print(f"J0 {J0}: now J {r['J']:.2f} (x{10 ** r['J']:.1f} a step)  H {r['H']:.1f}  S {r['S']:,.0f}  lower {r['ff']:,.0f}  blend {r['blend']:,.0f}  "
      f"bid on lower {r['bid_ff']:,.0f}  bid on blend {r['bid_blend']:,.0f}")
print(f"   over the week: J {js[0]:.2f}-{js[-1]:.2f}, lower fair from {ffs[0]:,.0f} to {ffs[-1]:,.0f} (5th pct {ffs[len(ffs) // 20]:,.0f})")
json.dump(a, open(f"{S}/series3_{J0}.json", "w"))
