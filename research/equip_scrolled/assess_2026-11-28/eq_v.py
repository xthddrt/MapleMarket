"""The demand discount at k = 0.14, sales counted as the live table can (its last 20): second-half sales by bucket;
then our own buys replayed with it (still bought? listed at?)."""
import bisect, collections, json, sqlite3, sys
import numpy as np
sys.path.insert(0, "/home/bob/MapleMarket")
import equip_feed as EF
st = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
D = 86400.0
by = collections.defaultdict(list)
for item, cell, t, price, f, ns in st.execute("SELECT item, cell, t, price, fair, ns FROM e_sale ORDER BY t"):
    by[(item, cell)].append((t / 1e3, price, f, ns))
rows = []
for g, S_ in by.items():
    ts = [s[0] for s in S_]
    for i, (t, price, f, ns) in enumerate(S_):
        if f is None or ns is None or ns < 3 or 10 ** f < 40_000:
            continue
        rows.append((t, price, 10 ** f, min(20, i - bisect.bisect_left(ts, t - 3 * D))))
R = np.array(rows); X = R[R[:, 0] > np.median(R[:, 0])]
K = float(sys.argv[3])
F = X[:, 2] * (1 - K / np.sqrt(1 + X[:, 3]))
miss = lambda p, f: 100 * (10 ** float(np.median(np.abs(np.log10(p / f)))) - 1)
print(f"k = {K}: second half, {len(X):,} sales")
print("   sales in 3 days   sales | fair as it is: middle sale, miss, under 0.8 | with the discount: middle sale, miss, under 0.8 | discount")
for name, a, b in (("none", 0, 1), ("1", 1, 2), ("2", 2, 3), ("3-5", 3, 6), ("6-11", 6, 12), ("12-19", 12, 20), ("20+ (the table's cap)", 20, 99), ("all", 0, 99)):
    m = (X[:, 3] >= a) & (X[:, 3] < b)
    p, f0, f1 = X[m, 1], X[m, 2], F[m]
    print(f"   {name:22s} {m.sum():6,d} | {np.median(p / f0):.2f}  {miss(p, f0):4.1f}%  {100 * (p / f0 < .8).mean():4.1f}% | "
          f"{np.median(p / f1):.2f}  {miss(p, f1):4.1f}%  {100 * (p / f1 < .8).mean():4.1f}% | -{100 * (1 - np.median(f1 / f0)):.0f}%")
ours = json.load(open(sys.argv[2]))
print("\nOUR BUYS REPLAYED (fair at the buy x the discount; bought if 40k+ and paid <= its S-curve bid)")
print("bought       item                     paid | fair -> with the discount | still bought? | what happened")
kept = dropped = 0
for r in ours:
    if "n3" not in r:
        continue
    f1 = r["fair"] * (1 - K / (1 + min(20, r["n3"])) ** 0.5)
    ok0 = r["fair"] >= EF.MIN_FAIR and r["paid"] <= EF.share(r["fair"]) * r["fair"]
    ok1 = f1 >= EF.MIN_FAIR and r["paid"] <= EF.share(f1) * f1
    kept += ok1; dropped += not ok1
    fate = f"{r['fate']} {r['hours']:.1f} h" + (f" at {r['got']:,}" if r["got"] else "")
    flag = "yes" if ok1 else ("NO (fair under 40k)" if f1 < EF.MIN_FAIR else "NO (over the bid)") + ("" if ok0 else " [nor by today's curve]")
    print(f"{r['at']} {r['name'][:22]:22s} {r['paid']:>8,.0f} | {r['fair']:>9,.0f} -> {f1:>9,.0f} (-{100 * (1 - f1 / r['fair']):.0f}%, {r['n3']} sales) | {flag:22s} | {fate}")
print(f"still bought {kept}, not bought {dropped}")
