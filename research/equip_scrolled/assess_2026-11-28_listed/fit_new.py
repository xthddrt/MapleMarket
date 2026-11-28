"""The 2% S-curve refitted on the new buy base (lots.py): the mesos-weighted cheapest 2% of price / base at each base
(the dots, fit_bid_scurve.points) and the curve fitted under the 0.80 cap (scurve_cap_fit's C), in sample and fitted on
the first 60% of the days and checked on the last 40%; the chart; then the replay (replay2.pkl) of the old rule and the
new one on every listing and price cut.
    python fit_new.py <lots.pkl> <replay2.pkl> <chart.png> <fit.json>"""
import json, math, pickle, sys
import numpy as np, pandas as pd
sys.path[:0] = ["/home/bob/MapleMarket/research/optimize", "/home/bob/MapleMarket"]
import fit_bid_scurve as FB, scurve_cap_fit as CF
import equip_feed as EF
q, CAP = 0.02, CF.CAP
A = float(sys.argv[5]) if len(sys.argv) > 5 else 0.5   # (the chance: N / (N + A))
d = pd.read_pickle(sys.argv[1])
d = d[d.F >= EF.MIN_FAIR].reset_index(drop=True)   # (only lots the rule can buy: fair 60k+; the cheap ones bend the fit)
x, r, w, t = d.x.values, d.r.values, d.w.values, d.t.values
live = {"floor": EF.CURVE["lo"], "ceiling": EF.CURVE["hi"], "half_way": EF.CURVE["mid"], "steepness": EF.CURVE["g"], "cap": CAP}
st0 = CF.STARTS + [(live["floor"], live["ceiling"], math.log10(live["half_way"]), live["steepness"])]
lo, hi, lm, g = CF.fit_capped(x, r, w, q, st0)
new = {"floor": lo, "ceiling": hi, "half_way": 10 ** lm, "steepness": g, "cap": CAP}
cut = t.min() + 0.6 * (t.max() - t.min()); tr, te = t <= cut, t > cut
h = CF.fit_capped(x[tr], r[tr], w[tr], q, st0)
held = {"floor": h[0], "ceiling": h[1], "half_way": 10 ** h[2], "steepness": h[3], "cap": CAP}
def bought(c, m=None):
    m = np.ones(len(x), bool) if m is None else m
    b = CF.bid(x[m], c); return 100 * w[m][b >= r[m]].sum() / w[m].sum()
print(f"lots: {len(d):,} ({int(d.sale.sum()):,} sales, {int((~d.sale).sum()):,} cheap offers), {t.max() - t.min():.1f} days")
print(f"{'curve':22s} {'floor':>6s} {'ceil':>5s} {'half-way':>10s} {'steep':>5s} | bid / base at 10k 40k 100k 300k 1m 3m 10m | mesos bought (target 2%) in sample / last 40% fit on first 60%")
for n, c, c_out in (("live (on the old base)", live, live), ("NEW: 2% under the cap", new, held)):
    print(f"{n:22s} {c['floor']:6.3f} {c['ceiling']:5.2f} {c['half_way']:>10,.0f} {c['steepness']:5.2f} | " +
          " ".join(f"{float(CF.bid(np.log10(v), c)):.2f}" for v in (1e4, 4e4, 1e5, 3e5, 1e6, 3e6, 1e7)) +
          f" | {bought(c):5.2f}% / {bought(c_out, te):5.2f}%")
FB.SHARE = q
P = FB.points(d, np.random.default_rng(7), boot=0)
print("the dots (base, the cheapest 2%): " + ", ".join(f"{10 ** a / 1e3:,.0f}k {b:.2f}" for a, b in list(zip(P[0], P[1]))[::2]))
i = np.random.default_rng(7).choice(len(x), min(len(x), 12000), replace=False, p=w / w.sum())
CF.chart(sys.argv[3], [{"kind": "equipment, new buy base", "curves": {"live": live, "C fit under cap": new}, "points": (P[0], P[1]),
                        "sample": (x[i], r[i]), "buy_from": 10 ** float(np.quantile(x, 0.01))}])
json.dump({"new": new, "held_out": held, "live": live, "dots": [[float(a), float(b)] for a, b in zip(P[0], P[1])]}, open(sys.argv[4], "w"), indent=1)
# the replay on every listing and price cut (replay2.pkl): the live rule against the new one
R = pickle.load(open(sys.argv[2], "rb")); rows, days = [x_ for x_ in R["rows"]], R["days"]
NET = 0.97 * 0.98
def live_bid(x_):
    b = x_["raw"] or x_["F"]
    dd = 1 - EF.DEMAND_K / math.sqrt(1 + x_["n3"]); fair = b * dd
    if fair < EF.MIN_FAIR: return None
    fu = min(fair, x_["stood"] * dd) if x_["stood"] is not None else fair
    if x_["age_h"] > EF.STALE_H: fu = min(fu, x_["low3"])
    return EF.share(fu) * fu
def new_bid(c):
    def f(x_):
        if x_["F"] < EF.MIN_FAIR: return None
        base = (min(x_["F"], x_["stood"]) if x_["stood"] is not None else x_["F"]) * x_["N"] / (x_["N"] + A)
        return float(CF.bid(math.log10(base), c)) * base
    return f
def report(name, f):
    seen, B = set(), []
    for x_ in sorted(rows, key=lambda z: z["t"]):
        if x_["copy"] in seen: continue
        b = f(x_)
        if b is not None and x_["p"] <= b:
            seen.add(x_["copy"]); B.append(x_)
    J = [z for z in B if z["R"] is not None]; gg = [NET * z["R"] - z["p"] for z in J]
    paid = sum(z["p"] for z in B); stuck = sum(z["p"] for z in B if z["R"] is None)
    nh = sorted(z["next_h"] for z in J)
    print(f"  {name:34s} {len(B):4d} buys ({len(B)/days:4.1f}/day)  paid {paid/days/1e6:5.2f}M/day  gain {sum(gg)/days/1e6:+5.2f}M/day  "
          f"{sum(v < 0 for v in gg):3d} losing ({-sum(v for v in gg if v < 0)/1e6:4.2f}M)  {len(B) - len(J):3d} never resold ({stuck/1e6:4.2f}M)  next sale {nh[len(nh)//2] if nh else 0:4.1f} h")
    return B
print(f"\nreplay: every listing and price cut, {days:.1f} days, each copy bought at most once")
a = report("live rule", live_bid)
b = report("new base, today's curve", new_bid(live))
c = report("new base, NEW 2% curve", new_bid(new))
ia, ic = {z["copy"] for z in a}, {z["copy"] for z in c}
print(f"  same copies: {len(ia & ic)}; live only {len(ia - ic)}; new only {len(ic - ia)}")
report("   live only", lambda z, s=ia - ic: live_bid(z) if z["copy"] in s else None)
report("   new only", lambda z, s=ic - ia: new_bid(new)(z) if z["copy"] in s else None)
