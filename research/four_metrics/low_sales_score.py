"""Score low_sales.py's buys by identical sales (1, 2, 3+) and list fair floor; then the floors with the most profit for
the fewest trades.   python low_sales_score.py <low_sales.json>"""
import itertools
import json
import sys

buys = json.load(open(sys.argv[1]))
M = lambda v: f"{v / 1e6:,.1f}M"   # noqa: E731
cls = lambda b: min(b["n"], 3)     # noqa: E731
EDGES = [60e3, 100e3, 250e3, 500e3, 1e6, 2e6, 5e6]
lab = lambda v: f"{v / 1e3:,.0f}k" if v < 1e6 else f"{v / 1e6:g}M"   # noqa: E731


def stats(bs):
    sold = [b for b in bs if b["profit"] is not None]
    uns = [b for b in bs if b["profit"] is None]
    lose = [b for b in sold if b["profit"] < 0]
    return {"buys": len(bs), "paid": sum(b["price"] for b in bs), "profit": sum(b["profit"] for b in sold), "losers": len(lose),
            "lost": sum(b["profit"] for b in lose), "unsold": len(uns), "unsold_paid": sum(b["price"] for b in uns),
            "net": sum(b["profit"] for b in sold) - sum(b["price"] for b in uns)}


def line(name, bs):
    s = stats(bs)
    per = s["net"] / s["buys"] if s["buys"] else 0
    return (f"{name:22}{s['buys']:>6}{M(s['paid']):>9}{M(s['profit']):>9}{s['losers']:>7}{s['lost']:>10,.0f}{s['unsold']:>7}{M(s['unsold_paid']):>8}"
            f"{M(s['net']):>9}{per:>10,.0f}")


HEAD = f"{'':22}{'buys':>6}{'paid':>9}{'profit':>9}{'losers':>7}{'lost':>10}{'unsold':>7}{'cost':>8}{'net':>9}{'net/buy':>10}"
print(f"{len(buys)} buys in all (net = profit less the price of the never resold)\n" + HEAD)
for c, name in ((3, "3+ identical sales"), (2, "2 identical sales"), (1, "1 identical sale")):
    bs = [b for b in buys if cls(b) == c]
    print(line(name, bs))
for c, name in ((1, "1 identical sale"), (2, "2 identical sales"), (3, "3+ identical sales")):
    bs = [b for b in buys if cls(b) == c]
    print(f"\n{name}: by list fair\n" + HEAD)
    for lo, hi in zip(EDGES, EDGES[1:] + [1e18]):
        print(line(f"  {lab(lo)} - {lab(hi) if hi < 1e17 else ''}", [b for b in bs if lo <= b["sell"] < hi]))
    print("  fair at least:")
    for lo in EDGES:
        print(line(f"  {lab(lo)}+", [b for b in bs if b["sell"] >= lo]))
    x2 = [b for b in bs if b["sell"] >= 2 * b["s_med"]]
    print(line("  fair 2x+ its sales", x2))

# the floors by class with the most net for the fewest trades (None: the class not traded)
FLOORS = EDGES + [None]
by = {c: {f: stats([b for b in buys if cls(b) == c and f is not None and b["sell"] >= f]) for f in FLOORS} for c in (1, 2, 3)}
combos = []
for f3, f2, f1 in itertools.product(FLOORS, FLOORS, FLOORS):
    if f3 is None or (f2 is not None and f2 < f3) or (f1 is not None and (f2 is None or f1 < f2)):
        continue   # (a lower count never at a lower floor than a higher one; 3+ always traded)
    parts = (by[3][f3], by[2][f2], by[1][f1])
    combos.append({"f": (f3, f2, f1), **{k: sum(p[k] for p in parts) for k in ("buys", "profit", "losers", "unsold", "unsold_paid", "net")}})
front = [c for c in combos if not any(o["net"] >= c["net"] and o["buys"] <= c["buys"] and (o["net"] > c["net"] or o["buys"] < c["buys"]) for o in combos)]
front.sort(key=lambda c: -c["buys"])
print("\nthe floors with the most net for their number of trades (3+ / 2 / 1 identical sales; -: not traded)")
print(f"{'floors':26}{'buys':>6}{'profit':>9}{'losers':>7}{'unsold':>7}{'cost':>8}{'net':>9}{'net/buy':>10}")
show = lambda c: (f"{' / '.join('-' if f is None else lab(f) for f in c['f']):26}{c['buys']:>6}{M(c['profit']):>9}{c['losers']:>7}{c['unsold']:>7}"   # noqa: E731
                  f"{M(c['unsold_paid']):>8}{M(c['net']):>9}{c['net'] / max(c['buys'], 1):>10,.0f}")
for c in front:
    print(show(c))
print("named:")
for f in ((60e3, None, None), (60e3, 60e3, None), (60e3, 60e3, 60e3), (60e3, 250e3, 1e6), (60e3, 250e3, None), (60e3, 500e3, 1e6), (60e3, 1e6, 1e6),
          (60e3, 100e3, 250e3), (60e3, 250e3, 250e3), (60e3, 250e3, 500e3)):
    print(show(next(c for c in combos if c["f"] == f)))
