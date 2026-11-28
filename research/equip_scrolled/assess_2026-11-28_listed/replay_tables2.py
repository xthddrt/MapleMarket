"""The replay, second table: the live rule with one piece left out at a time, and the simple rule with its unsold-copy cap
taken as the live rule takes it (every unsold copy, the cheap ones too)."""
import math, pickle, sys
sys.path.insert(0, "/home/bob/MapleMarket")
import equip_feed as EF
d = pickle.load(open(sys.argv[1], "rb")); rows, days = d["rows"], d["days"]
NET = 0.97 * 0.98
sh = EF.share
def live(demand=True, cap=True, stale=True, base="raw"):
    def f(x):
        b = x["raw"] if base == "raw" else x["F"]
        if b is None: return None
        dd = 1 - EF.DEMAND_K / math.sqrt(1 + x["n3"]) if demand else 1.0
        fair = b * dd
        if fair < EF.MIN_FAIR: return None
        fu = min(fair, x["stood"] * dd) if cap and x["stood"] is not None else fair
        if stale and x["age_h"] > EF.STALE_H: fu = min(fu, x["low3"])
        return sh(fu) * fu
    return f
def simple(k=0.14, stale=False, m=1.0, floor_on="V"):
    def f(x):
        c = 1 - k / math.sqrt(1 + x["N"])
        if x["F"] * c < EF.MIN_FAIR: return None
        base = min(x["F"], x["stood"]) * c if x["stood"] is not None else x["F"] * c
        if stale and x["age_h"] > EF.STALE_H: base = min(base, x["low3"])
        return m * sh(base) * base
    return f
def buys(rule): return [x for x in rows if (b := rule(x)) is not None and x["p"] <= b]
def line(name, B):
    J = [x for x in B if x["R"] is not None]; U = [x for x in B if x["R"] is None]
    g = [NET * x["R"] - x["p"] for x in J]; paid = sum(x["p"] for x in B); lost = [v for v in g if v < 0]
    nh = sorted(x["next_h"] for x in J)
    print(f"{name:44s} {len(B):4d} {len(B)/days:5.1f} {paid/days/1e6:6.2f}M {sum(g)/days/1e6:+7.2f}M {sum(g)/max(paid,1):6.2f} {len(lost):3d} ({-sum(lost)/1e6:5.2f}M) {len(U):3d} ({sum(x['p'] for x in U)/1e6:5.2f}M) {nh[len(nh)//2] if nh else 0:6.1f} h")
print(f"{'rule':44s} {'buys':>4s} {'/day':>5s} {'paid/d':>7s} {'gain/d':>8s} {'g/paid':>6s} {'losing (lost)':>14s} {'no later sale (paid)':>20s} {'next sale':>8s}")
cur = buys(live()); line("live rule", cur)
line("  without the stale rule", buys(live(stale=False)))
line("  without the demand cut", buys(live(demand=False)))
line("  without the unsold-copy cap", buys(live(cap=False)))
line("  with the sales-by-age fair instead", buys(live(base="F")))
print()
line("simple (fair by age, N cut, unsold cap)", buys(simple()))
line("simple + the stale rule", buys(simple(stale=True)))
line("simple, cut 0.07", buys(simple(k=0.07)))
def match(mk):
    lo, hi = 0.3, 3.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if len(buys(mk(mid))) > len(cur): hi = mid
        else: lo = mid
    return lo
m1 = match(lambda m: simple(m=m)); S1 = buys(simple(m=m1)); line(f"simple, bid x {m1:.2f} (same number of buys)", S1)
m2 = match(lambda m: simple(stale=True, m=m)); S2 = buys(simple(stale=True, m=m2)); line(f"simple + stale, bid x {m2:.2f} (same buys)", S2)
ids = lambda B: {id(x) for x in B}
for nm, SB in (("simple", S1), ("simple + stale", S2)):
    a, b = ids(cur), ids(SB)
    print(f"\n{nm} (matched) against the live rule:")
    line("  bought by both", [x for x in cur if id(x) in b]); line("  live only", [x for x in cur if id(x) not in b]); line("  simple only", [x for x in SB if id(x) not in a])
