"""A cut for every kind of new item: items first sold in a Tuesday patch's first 38 h (11-18, 11-25, 12-02), by group.
For each group: the fair a day later against the fair at each sale (and the next sale against the fair) by hours since
the item's first sale; the cut (c off at the first sale, halving every `half` h) that fits that drift; and a replay of
the buy rule under each cut (sales as offers; bought at the kind's bid x fair x share, 10 known sales first, the kind's
least fair; sold a day later at that fair less 3%)."""
import json, math, statistics as st
from load import *

PATCHES = [dt.datetime(*a, tzinfo=CST).timestamp() * 1000 for a in ((2026, 11, 18, 12, 55), (2026, 11, 25, 2, 5),
                                                                (2026, 12, 2, 2, 0))]   # (each launch's first crate listing, less a few min)
WIN = 38 * HOUR
BUCKETS = [(0, 3), (3, 6), (6, 12), (12, 24), (24, 48), (48, 96)]
FEE, MIN_PROFIT = 0.03, 10_000
d = load()
END = max(x[0] for v in d.values() for x in v['s'])


def group(v):
    if v['launch']:
        return 'NX (crate pieces)'
    if not any(p <= v['first'] < p + WIN for p in PATCHES):
        return None
    if v['nx']:
        return 'NX (crate pieces)' if v['box'] else None
    g = v['group']
    return {'NX': None}.get(g, g)


def bid_of(v):
    """(bid / fair at fair F, least fair, stackable)"""
    if v['kind'] == 'stackable':
        lo, mid, g, top = 0.4656, 14_423, 1.1202, 0.9472
        return (lambda F: min(0.80, lo + (top - lo) / (1 + (mid / F) ** g))), 10_000, True
    lo, mid, g, top = 0.7869, 337_403, 8.0, 1.2
    return (lambda F: min(0.80, lo + (top - lo) / (1 + (mid / F) ** g))), (60_000 if v['group'] == 'Equipment' else 40_000), False


def share(h, c, half):
    return 1 - c * 0.5 ** (h / half)


G = defaultdict(dict)
for k, v in d.items():
    g = group(v)
    if g:
        G[g][k] = v
ORDER = ['NX (crate pieces)', 'Equipment', 'Scroll', 'Use', 'Etc', 'Setup']


def points(items, lag=DAY):
    """(item, h, drift log10, next-sale miss log10)"""
    out = []
    for k, v in items.items():
        for x in v['s'][1:]:
            t, p, F = x[0], x[3], x[8]
            if not F or not p or p <= 0 or F <= 0:
                continue
            f24 = fair_at(v['f'], v['ft'], t + lag) if t + lag <= END else None
            out.append((k, (t - v['first']) / HOUR, math.log10(f24 / F) if f24 else None, math.log10(p / F)))
    return out


def bucketed(pts, idx):
    res = []
    for a, b in BUCKETS:
        per = defaultdict(list)
        for r in pts:
            if a <= r[1] < b and r[idx] is not None:
                per[r[0]].append(r[idx])
        m = [st.median(x) for x in per.values()]
        res.append((st.median(m), *(st.quantiles(m, n=4)[::2] if len(m) >= 2 else (m[0], m[0])), len(m)) if m else None)
    return res


def fit(pts):
    per = defaultdict(list)
    for r in pts:
        if r[1] < 96 and r[2] is not None:
            b = next(i for i, (a, z) in enumerate(BUCKETS) if a <= r[1] < z)
            per[(r[0], b)].append((r[1], r[2]))
    xs = [(st.median(h for h, _ in v), st.median(y for _, y in v)) for v in per.values()]
    best = min(((sum((math.log10(share(h, c, half)) - y) ** 2 for h, y in xs), c, half)
                for c in [i / 100 for i in range(0, 71, 1)] for half in (3, 4, 6, 8, 10, 12, 16, 24, 36, 48)))
    return best[1], best[2]


def replay(items, c, half, hmax=96):
    n = win = 0; paid = prof = lost = 0.0
    for k, v in items.items():
        bid, minf, stack = bid_of(v)
        for i, x in enumerate(v['s']):
            t, p, F, q = x[0], x[3], x[8], x[4] or 1
            h = (t - v['first']) / HOUR
            if i < 10 or not F or h >= hmax or t + DAY > END:
                continue
            Ft = F * share(h, c, half)
            if Ft < minf or p > bid(Ft) * Ft:
                continue
            units = q if stack else 1
            if stack and units * (Ft - p) < MIN_PROFIT:
                continue
            f24 = fair_at(v['f'], v['ft'], t + DAY)
            g = units * ((1 - FEE) * f24 - p)
            n += 1; paid += units * p; prof += g; win += g > 0; lost += min(g, 0)
    return n, win, paid, prof, lost


if __name__ == '__main__':
    out = {}
    pct = lambda z: (10 ** z - 1) * 100
    for g in ORDER:
        items = G[g]
        pts = points(items)
        dr, ns = bucketed(pts, 2), bucketed(pts, 3)
        c, half = fit(pts)
        grid = {}
        for cc in [i / 20 for i in range(0, 13)]:
            for hh in (6, 12, 24, 48):
                grid[(cc, hh)] = replay(items, cc, hh)
        best = max(grid, key=lambda z: grid[z][3])
        cands = [('no cut', 0, 12), ('the NX cut now', 0.5, 12), (f'drift fit', c, half), ('best replay', *best), ('35%, 10 h', 0.35, 10)]
        reps = [(name, cc, hh, replay(items, cc, hh)) for name, cc, hh in cands]
        out[g] = dict(items=len(items), sales=sum(len(v['s']) for v in items.values()), drift=dr, next=ns, fit=(c, half),
                      best=best, reps=reps)
        print(f'\n== {g}: {len(items)} items, {out[g]["sales"]} sales')
        print('   hours            ' + ''.join(f'{f"{a}-{b}":>14s}' for a, b in BUCKETS))
        print('   next sale/fair   ' + ''.join(f'{(f"{pct(x[0]):+.0f}% ({x[3]})" if x else ""):>14s}' for x in ns))
        print('   fair day later   ' + ''.join(f'{(f"{pct(x[0]):+.0f}% ({x[3]})" if x else ""):>14s}' for x in dr))
        print(f'   drift fit: {c:.2f} off, halving every {half} h; best replay: {best[0]:.2f} off, halving every {best[1]} h')
        for name, cc, hh, (n, w, paid, prof, lost) in reps:
            print(f'   {name:16s} ({cc:.2f}, {hh:>2} h)  buys {n:5d}  paid {paid / 1e6:7.1f}M  profit {prof / 1e6:+7.1f}M  '
                  f'({(prof / paid * 100 if paid else 0):+4.0f}%)  losing {n - w:4d}  lost {lost / 1e6:5.2f}M')
    json.dump(out, open('all.json', 'w'))
