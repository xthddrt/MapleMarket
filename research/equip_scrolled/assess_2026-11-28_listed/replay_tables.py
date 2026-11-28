"""The replay's tables: the live rule against the simple one on every equipment offer (replay.py's candidates)."""
import math, pickle, statistics as st, sys
sys.path.insert(0, "/home/bob/MapleMarket")
import equip_feed as EF
d = pickle.load(open(sys.argv[1], "rb")); rows, days = d["rows"], d["days"]
NET = 0.97 * 0.98   # (sold at our list, 2% under, less the 3% fee)
sh = EF.share
def current(x):
    if x["raw"] is None: return None
    dd = 1 - EF.DEMAND_K / math.sqrt(1 + x["n3"])
    fair = x["raw"] * dd
    if fair < EF.MIN_FAIR: return None
    fu = min(fair, x["stood"] * dd) if x["stood"] is not None else fair
    if x["age_h"] > EF.STALE_H: fu = min(fu, x["low3"])
    return sh(fu) * fu
def simple(k, cap=True, m=1.0):
    def f(x):
        c = 1 - k / math.sqrt(1 + x["N"])
        V = x["F"] * c
        if V < EF.MIN_FAIR: return None
        offers = [q for q in x["stood_all"] if q > sh(V) * V] if cap else []   # (one under our own bid: a bargain, no offer)
        base = min([x["F"]] + offers[:1]) * c
        return m * sh(base) * base
    return f
def buys(rule): return [x for x in rows if (b := rule(x)) is not None and x["p"] <= b]
def line(name, B):
    J = [x for x in B if x["R"] is not None]; U = [x for x in B if x["R"] is None]
    g = [NET * x["R"] - x["p"] for x in J]
    paid = sum(x["p"] for x in B)
    lost = [v for v in g if v < 0]
    nh = sorted(x["next_h"] for x in J)
    print(f"{name:34s} {len(B)/days:6.1f} {paid/days/1e6:7.2f}M {sum(g)/days/1e6:+8.2f}M {sum(g)/max(paid,1):6.2f} {len(lost)/max(len(J),1):6.1%} ({-sum(lost)/days/1e6:4.2f}M) "
          f"{len(U)/max(len(B),1):6.1%} ({sum(x['p'] for x in U)/days/1e6:4.2f}M) {nh[len(nh)//2] if nh else 0:6.1f} h")
print(f"{len(rows):,} offers at or under 0.8 of a fair, {days:.1f} days\n")
print(f"{'rule':34s} {'buys/d':>6s} {'paid/d':>8s} {'gain/d':>9s} {'gain/paid':>6s} {'losing buys (lost/d)':>21s} {'no later sale (paid/d)':>22s} {'next sale':>8s}")
cur = buys(current); line("live rule", cur)
for k in (0.14, 0.07):
    line(f"simple, cut {k}", buys(simple(k)))
line("simple, cut 0.14, no offers cap", buys(simple(0.14, cap=False)))
# the simple rule scaled to the live rule's number of buys (one multiplier on its bid)
def match(k):
    lo, hi = 0.3, 2.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if len(buys(simple(k, m=mid))) > len(cur): hi = mid
        else: lo = mid
    return lo
for k in (0.14, 0.07):
    m = match(k); B = buys(simple(k, m=m)); line(f"simple, cut {k}, bid x {m:.2f} (same buys)", B)
    if k == 0.14: SM, SB = m, B
# where they differ (the matched simple rule)
ids = lambda B: {id(x) for x in B}
a, b = ids(cur), ids(SB)
print()
line("bought by both", [x for x in cur if id(x) in b]); line("live rule only", [x for x in cur if id(x) not in b]); line("simple rule only", [x for x in SB if id(x) not in a])
print("\nby how often the group sold in the 3 days before (the matched simple rule against the live one):")
for lab, sel in (("0-2 sales", lambda x: x["n3"] <= 2), ("3+ sales", lambda x: x["n3"] >= 3)):
    line(f"  live, {lab}", [x for x in cur if sel(x)]); line(f"  simple, {lab}", [x for x in SB if sel(x)])
print("\nby price paid:")
for lab, sel in (("under 50k", lambda x: x["p"] < 50e3), ("50k-500k", lambda x: 50e3 <= x["p"] < 500e3), ("500k+", lambda x: x["p"] >= 500e3)):
    line(f"  live, {lab}", [x for x in cur if sel(x)]); line(f"  simple, {lab}", [x for x in SB if sel(x)])
pickle.dump({"cur": [(x["item"], x["t"]) for x in cur], "simple": [(x["item"], x["t"]) for x in SB], "m": SM}, open(sys.argv[1] + ".buys", "wb"))
