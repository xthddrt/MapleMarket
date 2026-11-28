"""The cut's shape and size, second pass: 1 - k / sqrt(1 + N) at larger k against N / (N + a), the 60k floor on the fair
itself. As it is (the S-curve unchanged) and each rule's best N offers."""
import math, pickle, sys
sys.path.insert(0, "/home/bob/MapleMarket")
import equip_feed as EF
d = pickle.load(open(sys.argv[1], "rb")); rows, days = d["rows"], d["days"]
NET = 0.97 * 0.98; sh = EF.share
def bid_live(x):
    if x["raw"] is None: return None
    dd = 1 - EF.DEMAND_K / math.sqrt(1 + x["n3"]); fair = x["raw"] * dd
    if fair < EF.MIN_FAIR: return None
    fu = min(fair, x["stood"] * dd) if x["stood"] is not None else fair
    if x["age_h"] > EF.STALE_H: fu = min(fu, x["low3"])
    return sh(fu) * fu
def rule(cut):
    def f(x):
        if x["F"] < EF.MIN_FAIR: return None
        b = (min(x["F"], x["stood"]) if x["stood"] is not None else x["F"]) * cut(x["N"])
        return sh(b) * b
    return f
root = lambda k: (lambda N: 1 - k / math.sqrt(1 + N))
frac = lambda a: (lambda N: N / (N + a))
V = [("live rule", bid_live)] + [(f"1 - {k} / sqrt(1 + N)", rule(root(k))) for k in (0.14, 0.4, 0.6, 0.8)] + [(f"N / (N + {a})", rule(frac(a))) for a in (0.5, 1, 2)]
def stats(Bn):
    J = [x for x in Bn if x["R"] is not None]; g = [NET * x["R"] - x["p"] for x in J]
    return f"{sum(g)/days/1e6:+6.2f}M {sum(v < 0 for v in g)/max(len(J),1):4.0%} lose {sum(x['p'] for x in Bn if x['R'] is None)/days/1e6:5.2f}M stuck"
print(f"{'cut':24s} {'as it is: buys':>14s} {'':29s} | " + " | ".join(f"{'best ' + str(n):>30s}" for n in (40, 80, 160, 320)))
for name, f in V:
    sc = sorted(((x["p"] / b, i) for i, x in enumerate(rows) if (b := f(x)) is not None), key=lambda t: t[0])
    nat = [rows[i] for r, i in sc if r <= 1]
    print(f"{name:24s} {len(nat):14d} {stats(nat):29s} | " + " | ".join(stats([rows[i] for _, i in sc[:n]]) for n in (40, 80, 160, 320)))
print("\nthe cut by recent sales N:      " + "  ".join(f"N={n:<4}" for n in (0.3, 1, 2, 4, 8, 20)))
for name, c in [("1 - 0.14 / sqrt(1 + N)", root(0.14)), ("1 - 0.4 / sqrt(1 + N)", root(0.4)), ("1 - 0.6 / sqrt(1 + N)", root(0.6)), ("N / (N + 1)", frac(1)), ("N / (N + 2)", frac(2))]:
    print(f"{name:30s}  " + "  ".join(f"{c(n):6.2f}" for n in (0.3, 1, 2, 4, 8, 20)))
