"""demand_cut_n.py on every equipment sale to now, from the sales themselves (owner, 2026-12-06: "retest it with all
history of equipment data up to today this moment"). A sale's fair: the weighted median of its group's last 20 identical
sales before it (item, stats and slots left; 3 or more; half-life 5 sales: equip_feed.price's sales part, no asks), 60k+.
K fitted on the first 60% of the days and scored on the last 40%, then fitted on all the days. By mesos.

    <repo>/.venv/bin/python demand_cut_n_all.py <sales.jsonl[.gz]> ...     rows [id, item, price, julian day, seller, serial, stats]
"""
import collections, gzip, json, math, sys
import numpy as np
sys.path.insert(0, __file__.rsplit("/research/", 1)[0])
import equip_feed as EF

CAP, MIN_FAIR, HALF = 20, 60_000, (2, 4, 7)
by, ck, seen = collections.defaultdict(list), {}, set()
for path in sys.argv[1:]:
    for line in (gzip.open(path, "rt") if path.endswith(".gz") else open(path)):
        sid, item, price, jd, seller, serial, stats = json.loads(line)
        if stats not in ck:
            ck[stats] = EF.copy_key(stats)
        if ck[stats] is None or jd is None or (item, serial, seller, price, round(jd)) in seen:
            continue   # (a shop read again: the same copy's sale once)
        seen.add((item, serial, seller, price, round(jd)))
        by[(item, ck[stats])].append((jd, math.log10(price)))
rows = []
for S in by.values():
    S.sort()
    t = np.array([s[0] for s in S]); y = np.array([s[1] for s in S])
    for i in range(EF.IDENT_MIN, len(S)):
        a = max(0, i - CAP); n = i - a
        w = 0.5 ** ((n - 1 - np.arange(n)) / EF.IDENT_HL)
        o = np.argsort(y[a:i]); c = np.cumsum(w[o]); f = float(y[a:i][o][np.searchsorted(c, c[-1] / 2)])
        if 10 ** f < MIN_FAIR:
            continue
        age = t[i] - t[a:i]
        rows.append([t[i], 10 ** y[i], 10 ** f, float((age < 3).sum())] + [float((0.5 ** (age / h)).sum()) for h in HALF])
R = np.array(rows)
t, price, fair = R[:, 0], R[:, 1], R[:, 2]
w = price
M = {"3-day count (live)": R[:, 3], **{f"N, half-life {h} d": R[:, 4 + j] for j, h in enumerate(HALF)}}
fit = t <= t.min() + 0.6 * (t.max() - t.min())
day = lambda jd: str(np.datetime64("2000-01-01T12:00") + np.timedelta64(int((jd - 2451545.0) * 86400), "s") - np.timedelta64(6, "h"))[:16]


def wmed(v, ww):
    o = np.argsort(v); c = np.cumsum(ww[o]); return float(v[o][np.searchsorted(c, c[-1] / 2)])


def score(m, n, k, p):
    e = np.log(price[m] / (fair[m] * (1 - k / (1 + n[m]) ** p)))
    return wmed(np.abs(e), w[m]), wmed(e, w[m])


KS, ALL = np.arange(0, 0.4001, 0.005), np.ones(len(R), bool)
print(f"{len(R):,} equipment sales with a fair, 60k+, {day(t.min())} to {day(t.max())} CST; fitted on {fit.sum():,}, scored on {(~fit).sum():,}")
s0 = score(~fit, R[:, 3], 0.0, 0.5)
print(f"no cut: miss {100 * (np.exp(s0[0]) - 1):.2f}%, middle sale {np.exp(s0[1]):.3f} of fair (last 40%)")
print(f"{'measure':>20} {'shape':>12} {'K 60%':>6} | last 40%: miss  middle sale / cut fair | {'K all':>6}  miss on all")
for name, n in M.items():
    for p in (0.5, 1.0):
        k = float(min(KS, key=lambda kk: score(fit, n, kk, p)[0]))
        a = score(~fit, n, k, p)
        ka = float(min(KS, key=lambda kk: score(ALL, n, kk, p)[0])); b = score(ALL, n, ka, p)
        print(f"{name:>20} {('1/sqrt(1+n)' if p == 0.5 else '1/(1+n)'):>12} {k:6.3f} | {100 * (np.exp(a[0]) - 1):6.2f}%  {np.exp(a[1]):.3f}"
              f"                | {ka:6.3f}  {100 * (np.exp(b[0]) - 1):.2f}%")
for k in (0.08,):
    a, b = score(~fit, R[:, 3], k, 0.5), score(ALL, R[:, 3], k, 0.5)
    print(f"{'live, K 0.08':>20} {'1/sqrt(1+n)':>12} {k:6.3f} | {100 * (np.exp(a[0]) - 1):6.2f}%  {np.exp(a[1]):.3f}                | {'':>6}  {100 * (np.exp(b[0]) - 1):.2f}%")
n7 = R[:, 6]
print("\nN, half-life 7 d: middle sale / fair with no cut, by N (all the data); sales")
for lo, hi in ((0, 1), (1, 2), (2, 4), (4, 8), (8, 14), (14, 21)):
    m = (n7 >= lo) & (n7 < hi)
    print(f"{lo:>3}-{hi:<3} {wmed(price[m] / fair[m], w[m]):.3f}  {m.sum():,}")
n4 = R[:, 5]
print("\nN, half-life 4 d (the buy chance's N): middle sale / fair with no cut, by N; by mesos (first 60% of days, last 40%), each sale the same (all); sales")
one = np.ones(len(R))
for lo, hi in ((0, 1), (1, 2), (2, 3), (3, 5), (5, 8), (8, 12), (12, 16), (16, 21)):
    m = (n4 >= lo) & (n4 < hi)
    r = lambda mm, ww: f"{wmed(price[mm] / fair[mm], ww[mm]):.3f}" if mm.any() else "  -  "
    print(f"{lo:>3}-{hi:<3} {r(m & fit, w)}  {r(m & ~fit, w)}  {r(m, one)}  {m.sum():,}")
w = one   # each sale the same: the thin copies are cheap ones, which mesos weights hide
print("\neach sale the same: K fitted on the first 60%, scored on the last 40% (miss, middle sale / cut fair); K on all")
for name, n in (("3-day count", R[:, 3]), ("N, half-life 4 d", n4), ("N, half-life 7 d", n7)):
    for p in (0.5, 1.0):
        k = float(min(KS, key=lambda kk: score(fit, n, kk, p)[0])); a = score(~fit, n, k, p)
        ka = float(min(KS, key=lambda kk: score(ALL, n, kk, p)[0]))
        print(f"{name:>18} {('1/sqrt(1+n)' if p == 0.5 else '1/(1+n)'):>12} {k:.3f} | {100 * (np.exp(a[0]) - 1):.2f}%  {np.exp(a[1]):.3f} | {ka:.3f}")
a = score(~fit, R[:, 3], 0.0, 0.5); b = score(~fit, R[:, 3], 0.08, 0.5)
print(f"no cut {100 * (np.exp(a[0]) - 1):.2f}%  {np.exp(a[1]):.3f};  live K 0.08 {100 * (np.exp(b[0]) - 1):.2f}%  {np.exp(b[1]):.3f}")
