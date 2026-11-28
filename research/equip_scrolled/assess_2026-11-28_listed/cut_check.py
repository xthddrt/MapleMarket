"""Is 0.14 / sqrt(1 + N) the right cut for the buy base? (1) what the copies went on to sell for against the base, by
how much the group sells: a right cut leaves the base equally safe in thin and busy groups; (2) each variant's ranking of
the offers (price / its bid): the best N buys by each, judged the same way."""
import math, pickle, statistics as st, sys
sys.path.insert(0, "/home/bob/MapleMarket")
import equip_feed as EF
d = pickle.load(open(sys.argv[1], "rb")); rows, days = d["rows"], d["days"]
NET = 0.97 * 0.98; sh = EF.share
def base(x, k, on_cap=True):
    c = 1 - k / math.sqrt(1 + x["N"])
    if x["stood"] is None: return x["F"] * c
    return min(x["F"], x["stood"]) * c if on_cap else min(x["F"] * c, x["stood"])
B = [(0, 1, "under 1"), (1, 2, "1-2"), (2, 4, "2-4"), (4, 8, "4-8"), (8, 1e9, "8+")]
print("(1) the middle of the next 5 identical sales / the buy base, by recent sales N (offers at or under 0.8 of fair)")
print(f"{'N':8s} {'offers':>6s} {'no later sale':>13s} | " + " | ".join(f"{'cut ' + str(k):>22s}" for k in (0, 0.07, 0.14, 0.25)))
print(f"{'':8s} {'':6s} {'':13s} | " + " | ".join(f"{'middle':>8s} {'under base':>13s}" for _ in range(4)))
for lo, hi, lab in B:
    g = [x for x in rows if lo <= x["N"] < hi]
    j = [x for x in g if x["R"] is not None]
    cells = []
    for k in (0, 0.07, 0.14, 0.25):
        r = [x["R"] / base(x, k) for x in j]
        cells.append(f"{st.median(r):8.2f} {sum(v < 1 for v in r)/len(r):13.0%}")
    print(f"{lab:8s} {len(g):6d} {1 - len(j)/len(g):13.0%} | " + " | ".join(cells))
def bid_live(x):
    if x["raw"] is None: return None
    dd = 1 - EF.DEMAND_K / math.sqrt(1 + x["n3"]); fair = x["raw"] * dd
    if fair < EF.MIN_FAIR: return None
    fu = min(fair, x["stood"] * dd) if x["stood"] is not None else fair
    if x["age_h"] > EF.STALE_H: fu = min(fu, x["low3"])
    return sh(fu) * fu
def bid_simple(k, on_cap=True, stale=False):
    def f(x):
        if x["F"] * (1 - k / math.sqrt(1 + x["N"])) < EF.MIN_FAIR: return None
        b = base(x, k, on_cap)
        if stale and x["age_h"] > EF.STALE_H: b = min(b, x["low3"])
        return sh(b) * b
    return f
V = [("live rule", bid_live), ("simple, no cut", bid_simple(0)), ("simple, cut 0.07", bid_simple(0.07)), ("simple, cut 0.14", bid_simple(0.14)),
     ("simple, cut 0.25", bid_simple(0.25)), ("simple, cut 0.40", bid_simple(0.40)), ("cut 0.14 on fair only (not the cap)", bid_simple(0.14, on_cap=False)),
     ("simple, cut 0.14 + stale rule", bid_simple(0.14, stale=True))]
print("\n(2) each rule's best N offers (lowest price / its bid): gain a day, losing buys, mesos stuck with no later sale")
print(f"{'rule':36s} " + " | ".join(f"{'best ' + str(n):>31s}" for n in (40, 80, 160, 320, 640)))
for name, f in V:
    sc = sorted(((x["p"] / b, i) for i, x in enumerate(rows) if (b := f(x)) is not None), key=lambda t: t[0])
    cells = []
    for n in (40, 80, 160, 320, 640):
        Bn = [rows[i] for _, i in sc[:n]]
        J = [x for x in Bn if x["R"] is not None]; g = [NET * x["R"] - x["p"] for x in J]
        cells.append(f"{sum(g)/days/1e6:+6.2f}M {sum(v < 0 for v in g)/max(len(J),1):5.0%} lose {sum(x['p'] for x in Bn if x['R'] is None)/days/1e6:5.2f}M stuck")
    print(f"{name:36s} " + " | ".join(cells))
