"""Which cut makes the best buy base once the S-curve is refitted to it: every variant at the same number of buys.
A: today's S-curve shape, its level moved (rank by price / bid). B: the cheapest offers taken at each price level
separately (rank by price / base inside a fair band, as deep in each band as the live rule goes): what a refit does."""
import collections, math, pickle, statistics as st, sys
sys.path.insert(0, "/home/bob/MapleMarket")
import equip_feed as EF
d = pickle.load(open(sys.argv[1], "rb")); rows, days = d["rows"], d["days"]
NET = 0.97 * 0.98; sh = EF.share
rows = [x for x in rows if x["F"] >= EF.MIN_FAIR]
def cap(x): return min(x["F"], x["stood"]) if x["stood"] is not None else x["F"]
root = lambda k: (lambda x: cap(x) * (1 - k / math.sqrt(1 + x["N"])))
frac = lambda a: (lambda x: cap(x) * x["N"] / (x["N"] + a))
def live_base(x):
    dd = 1 - EF.DEMAND_K / math.sqrt(1 + x["n3"]); fair = (x["raw"] or x["F"]) * dd
    fu = min(fair, x["stood"] * dd) if x["stood"] is not None else fair
    return min(fu, x["low3"]) if x["age_h"] > EF.STALE_H else fu
V = [("live rule's chain", live_base)] + [(f"1 - {k}/sqrt(1+N)", root(k)) for k in (0.0, 0.14, 0.25, 0.4, 0.6, 0.8)] + \
    [(f"N/(N+{a})", frac(a)) for a in (0.25, 0.5, 1, 2)]
by_copy = collections.defaultdict(list)
for i, x in enumerate(rows): by_copy[x["copy"]].append(i)
for v in by_copy.values(): v.sort(key=lambda i: rows[i]["t"])
def pick(ratio, K=None, thr=None, sel=None):
    """The copies bought: each at its first listing or price cut whose ratio is at or under the threshold (thr, or the one
    that buys K copies)."""
    best = sorted((min(ratio[i] for i in v), c) for c, v in by_copy.items() if sel is None or sel(rows[v[0]]))
    if thr is None:
        if not best: return []
        thr = best[min(K, len(best)) - 1][0]
    out = []
    for m, c in best:
        if m > thr: break
        out.append(rows[next(i for i in by_copy[c] if ratio[i] <= thr)])
    return out
def stats(B):
    J = [x for x in B if x["R"] is not None]; g = [NET * x["R"] - x["p"] for x in J]
    stuck = sum(x["p"] for x in B if x["R"] is None)
    nh = sorted(x["next_h"] for x in J)
    return (len(B), sum(g) / days / 1e6, sum(v < 0 for v in g) / max(len(J), 1), -sum(v for v in g if v < 0) / days / 1e6, stuck / days / 1e6,
            sum(1 for x in B if x["R"] is None) / max(len(B), 1), nh[len(nh) // 2] if nh else 0)
def cell(s): return f"{s[1]:+5.2f}M {s[2]:4.0%} lose {s[5]:4.0%} unsold ({s[4]:4.2f}M) {s[1] - s[3] * 0 - s[4]:+5.2f}"
ratios = {n: [x["p"] / (sh(b) * b) if (b := f(x)) > 0 else 9e9 for x in rows] for n, f in V}
qs = {n: [x["p"] / b if (b := f(x)) > 0 else 9e9 for x in rows] for n, f in V}
ref = pick(ratios["live rule's chain"], thr=1.0); K0 = len(ref)
print(f"{len(rows):,} listings and price cuts at or under 0.8 of a fair of 60k+, {len(by_copy):,} copies, {days:.1f} days; the live rule's chain buys {K0}")
print("each cell: gain a day, losing buys, never resold (mesos a day stuck), gain less the stuck mesos\n")
print("as it is (today's S-curve, no refit):")
for n, _ in V:
    s = stats(pick(ratios[n], thr=1.0)); print(f"  {n:20s} {s[0]:4d} buys  {cell(s)}  next sale {s[6]:5.1f} h")
print("\nA. today's S-curve shape, level moved to the same number of buys:")
print(f"  {'':20s} " + " | ".join(f"{str(m) + 'x (' + str(K0 * m) + ' buys)':>44s}" for m in (1, 2, 4, 8)))
for n, _ in V:
    print(f"  {n:20s} " + " | ".join(f"{cell(stats(pick(ratios[n], K=K0 * m))):>44s}" for m in (1, 2, 4, 8)))
BANDS = [(60e3, 150e3), (150e3, 500e3), (500e3, 2e6), (2e6, 1e12)]
kb = [sum(1 for x in ref if lo <= x["F"] < hi) for lo, hi in BANDS]
print(f"\nB. refit at each price level (fair 60-150k / 150-500k / 500k-2M / 2M+: the live rule buys {kb} there):")
print(f"  {'':20s} " + " | ".join(f"{str(m) + 'x':>44s}" for m in (1, 2, 4, 8)))
for n, _ in V:
    cells = []
    for m in (1, 2, 4, 8):
        Bm = []
        for (lo, hi), k in zip(BANDS, kb):
            if k: Bm += pick(qs[n], K=k * m, sel=lambda x, lo=lo, hi=hi: lo <= x["F"] < hi)
        cells.append(f"{cell(stats(Bm)):>44s}")
    print(f"  {n:20s} " + " | ".join(cells))
tm = sorted(x["t"] for x in rows)[len(rows) // 2]
print("\nfirst half of the days against the second (A, 4x the live rule's buys in that half): gain less stuck mesos, a day")
for n, _ in V:
    cells = []
    for half in (lambda x: x["t"] < tm, lambda x: x["t"] >= tm):
        kh = sum(1 for x in ref if half(x))
        s = stats(pick(ratios[n], K=kh * 4, sel=half)); cells.append(f"{s[1] - s[4]:+6.2f}M ({s[2]:3.0%} lose, {s[5]:3.0%} unsold)")
    print(f"  {n:20s} " + " | ".join(cells))
