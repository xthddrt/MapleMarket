"""A better new-item cut per group, on the confirmed launches (status.json): the fair a day later against the fair at
each sale, in finer hour steps out to 5 days (and 7 to see it end), fitted with a two-speed cut that ends at 5 days:
    cut(h) = a x 0.5^(h / h1) + b x 0.5^(h / h2)  for h < 120, 0 after
(a fast part for the launch rush, a slow part for the days-long slide), a and b found by least squares for each (h1, h2)
pair, each item's median in each step counting once. Against it: the cut now (50%, 12 h) and the one-speed fit."""
import json, math, statistics as st
import numpy as np
import all as A
from all import bid_of, fair_at, DAY, HOUR, END, MIN_PROFIT, FEE

ok = json.load(open('status.json'))
G = {g: {k: v for k, v in A.G[g].items() if ok.get(k) == 'new'} for g in ('NX (crate pieces)', 'Equipment', 'Scroll', 'Use', 'Etc')}
STEPS = [(0, 2), (2, 4), (4, 8), (8, 12), (12, 18), (18, 24), (24, 36), (36, 48), (48, 72), (72, 96), (96, 120), (120, 168)]
END_H = 120


def item_steps(items):
    """[(h median, drift median, item)] for each item and step: the fair a day later / the fair at the sale - 1."""
    out = []
    for k, v in items.items():
        per = {}
        for x in v['s'][1:]:
            t, F = x[0], x[8]
            if not F or F <= 0 or t + DAY > END:
                continue
            h = (t - v['first']) / HOUR
            i = next((i for i, (a, b) in enumerate(STEPS) if a <= h < b), None)
            if i is None:
                continue
            per.setdefault(i, []).append((h, fair_at(v['f'], v['ft'], t + DAY) / F - 1))
        for i, xs in per.items():
            out.append((st.median(h for h, _ in xs), st.median(y for _, y in xs), k, i))
    return out


def cut2(h, a, h1, b, h2):
    h = np.asarray(h, float)
    return np.where(h < END_H, a * 0.5 ** (h / h1) + b * 0.5 ** (h / h2), 0.0)


def fit2(pts):
    H = np.array([p[0] for p in pts if p[0] < 168]); Y = -np.array([p[1] for p in pts if p[0] < 168])   # (the drop, > 0)
    best = None
    for h1 in (1, 1.5, 2, 3, 4, 5, 6, 8, 10, 12):
        for h2 in (12, 16, 24, 36, 48, 72, 96, 120, 1e9):
            u = np.where(H < END_H, 0.5 ** (H / h1), 0); v = np.where(H < END_H, 0.5 ** (H / h2), 0)
            M = np.stack([u, v], 1)
            ab, *_ = np.linalg.lstsq(M, Y, rcond=None)
            ab = np.clip(ab, 0, 0.9)
            if ab[1] == 0 or ab[0] == 0:   # (one part only: refit that part alone)
                for j in (0, 1):
                    m = M[:, j]; c = max(0.0, float(m @ Y / (m @ m))) if m @ m else 0.0
                    cand = np.array([c, 0.0]) if j == 0 else np.array([0.0, c])
                    e = float(((M @ cand - Y) ** 2).sum())
                    if best is None or e < best[0]:
                        best = (e, cand[0], h1, cand[1], h2)
            e = float(((M @ ab - Y) ** 2).sum())
            if best is None or e < best[0]:
                best = (e, ab[0], h1, ab[1], h2)
    return best


def med_steps(pts):
    """(hours, drop, items) of each step's median item: the chart's blue dots."""
    out = []
    for i in range(len(STEPS)):
        xs = [(p[0], p[1]) for p in pts if p[3] == i]
        if len(xs) >= 3:
            out.append((st.median(h for h, _ in xs), -st.median(y for _, y in xs), len(xs)))
    return out


def fit_med(pts):
    """The two-speed cut nearest the step medians, each step weighted by its items (a, b >= 0)."""
    S = med_steps(pts)
    H = np.array([x[0] for x in S]); Y = np.clip(np.array([x[1] for x in S]), 0, None); W = np.sqrt([x[2] for x in S])
    best = None
    for h1 in (1, 1.5, 2, 3, 4, 5, 6, 8, 10, 12, 16):
        for h2 in (12, 16, 24, 36, 48, 72, 96, 120, 1e9):
            u = np.where(H < END_H, 0.5 ** (H / h1), 0); v = np.where(H < END_H, 0.5 ** (H / h2), 0)
            M = np.stack([u, v], 1) * W[:, None]
            for cand in [np.linalg.lstsq(M, Y * W, rcond=None)[0]] + \
                        [np.array([max(0., M[:, 0] @ (Y * W) / (M[:, 0] @ M[:, 0])), 0.]),
                         np.array([0., max(0., M[:, 1] @ (Y * W) / (M[:, 1] @ M[:, 1]))])]:
                if (cand < 0).any() or (cand > 0.9).any():
                    continue
                e = float(((M @ cand - Y * W) ** 2).sum())
                if best is None or e < best[0]:
                    best = (e, cand[0], h1, cand[1], h2)
    return best


def rmse(pts, f):
    """The miss against the step medians (the blue dots), weighted by items, in % points."""
    S = med_steps(pts)
    H = np.array([x[0] for x in S]); Y = np.clip(np.array([x[1] for x in S]), 0, None); W = np.array([x[2] for x in S])
    return float(np.sqrt((W * (f(H) - Y) ** 2).sum() / W.sum())) * 100


def replay(items, cutf, hmax=168):
    n = win = 0; paid = prof = lost = 0.0
    for k, v in items.items():
        bid, minf, stack = bid_of(v)
        for i, x in enumerate(v['s']):
            t, p, F, q = x[0], x[3], x[8], x[4] or 1
            h = (t - v['first']) / HOUR
            if i < 10 or not F or h >= hmax or t + DAY > END:
                continue
            Ft = F * (1 - float(cutf(h)))
            if Ft < minf or p > bid(Ft) * Ft:
                continue
            units = q if stack else 1
            if stack and units * (Ft - p) < MIN_PROFIT:
                continue
            g = units * ((1 - FEE) * fair_at(v['f'], v['ft'], t + DAY) - p)
            n += 1; paid += units * p; prof += g; win += g > 0; lost += min(g, 0)
    return n, win, paid, prof, lost


if __name__ == '__main__':
    out = {}
    for g, items in G.items():
        pts = item_steps(items)
        old = A.fit([(p[2], p[0], math.log10(1 + p[1]), None) for p in pts if p[0] < 96])   # (the one-speed fit, as before)
        e, a, h1, b, h2 = fit_med(pts)
        now = lambda h: 0.5 * 0.5 ** (np.asarray(h, float) / 12)
        one = lambda h, c=old[0], hh=old[1]: c * 0.5 ** (np.asarray(h, float) / hh)
        two = lambda h, a=a, h1=h1, b=b, h2=h2: cut2(h, a, h1, b, h2)
        steps = []
        for i, (lo, hi) in enumerate(STEPS):
            ys = [p[1] for p in pts if p[3] == i]
            steps.append((lo, hi, st.median(ys) if len(ys) >= 3 else None,
                          *(st.quantiles(ys, n=4)[::2] if len(ys) >= 3 else (None, None)), len(ys)))
        reps = {name: replay(items, f) for name, f in (('no cut', lambda h: 0.0), ('the cut now', now),
                                                         ('one-speed fit', one), ('two-speed fit', two))}
        out[g] = dict(items=len(items), steps=steps, two=(a, h1, b, h2), one=old,
                      err={'the cut now': rmse(pts, now), 'one-speed fit': rmse(pts, one), 'two-speed fit': rmse(pts, two)},
                      reps=reps)
        print(f'\n== {g}: {len(items)} items')
        print('   drop a day later: ' + '  '.join(f'{lo}-{hi}h {m * 100:+.0f}%' for lo, hi, m, *_ in steps if m is not None))
        h2s = 'never' if h2 > 1e8 else f'{h2:g} h'
        print(f'   two-speed fit: {a * 100:.0f}% halving every {h1:g} h + {b * 100:.0f}% halving every {h2s}, ended at 5 days')
        print('   it takes off: ' + ', '.join(f'{h}h {float(two(h)) * 100:.0f}%' for h in (0, 6, 12, 24, 48, 72, 96, 119)))
        print('   miss (rms, % points): ' + ', '.join(f'{k} {v:.1f}' for k, v in out[g]['err'].items()))
        for name, (n, w, paid, prof, lost) in reps.items():
            print(f'   {name:14s} buys {n:5d}  paid {paid / 1e6:7.1f}M  profit {prof / 1e6:+7.1f}M  ({(prof / paid * 100 if paid else 0):+4.0f}%)'
                  f'  losing {n - w:4d}  lost {lost / 1e6:5.2f}M')
    json.dump(out, open('fit2.json', 'w'), default=float)
