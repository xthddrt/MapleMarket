"""The replay at looser bids (each rule's bid x 1.5, 2, 3): the two bases compared over many more buys."""
import math, pickle, sys
sys.path.insert(0, "/home/bob/MapleMarket")
import equip_feed as EF
d = pickle.load(open(sys.argv[1], "rb")); rows, days = d["rows"], d["days"]
NET = 0.97 * 0.98; sh = EF.share
def live(m=1.0, stale=True, demand=True):
    def f(x):
        if x["raw"] is None: return None
        dd = 1 - EF.DEMAND_K / math.sqrt(1 + x["n3"]) if demand else 1.0
        fair = x["raw"] * dd
        if fair < EF.MIN_FAIR: return None
        fu = min(fair, x["stood"] * dd) if x["stood"] is not None else fair
        if stale and x["age_h"] > EF.STALE_H: fu = min(fu, x["low3"])
        return min(m * sh(fu), 0.95) * fu
    return f
def simple(m=1.0, k=0.14):
    def f(x):
        c = 1 - k / math.sqrt(1 + x["N"])
        if x["F"] * c < EF.MIN_FAIR: return None
        base = min(x["F"], x["stood"]) * c if x["stood"] is not None else x["F"] * c
        return min(m * sh(base), 0.95) * base
    return f
def buys(rule): return [x for x in rows if (b := rule(x)) is not None and x["p"] <= b]
def line(name, B):
    J = [x for x in B if x["R"] is not None]; U = [x for x in B if x["R"] is None]
    g = [NET * x["R"] - x["p"] for x in J]; paid = sum(x["p"] for x in B); lost = [v for v in g if v < 0]
    nh = sorted(x["next_h"] for x in J)
    print(f"{name:40s} {len(B):5d} {paid/days/1e6:6.2f}M {sum(g)/days/1e6:+7.2f}M {sum(g)/max(paid,1):6.2f} {len(lost)/max(len(J),1):6.1%} ({-sum(lost)/days/1e6:5.2f}M/d) {len(U)/max(len(B),1):6.1%} ({sum(x['p'] for x in U)/days/1e6:5.2f}M/d) {nh[len(nh)//2] if nh else 0:6.1f} h")
print(f"{'rule':40s} {'buys':>5s} {'paid/d':>7s} {'gain/d':>8s} {'g/paid':>6s} {'losing (lost)':>20s} {'no later sale (paid)':>22s} {'next sale':>8s}")
for m in (1.0, 1.5, 2.0, 3.0):
    a, b, c, e = buys(live(m)), buys(simple(m)), buys(live(m, stale=False)), buys(live(m, demand=False))
    line(f"bid x {m}: live rule", a); line(f"bid x {m}: simple rule", b); line(f"bid x {m}: live, no stale rule", c); line(f"bid x {m}: live, no demand cut", e)
    ia, ib = {id(x) for x in a}, {id(x) for x in b}
    print(f"   same buys: {len(ia & ib)}; live only {len(ia - ib)}, simple only {len(ib - ia)}")
    line("   live only", [x for x in a if id(x) not in ib]); line("   simple only", [x for x in b if id(x) not in ia])
