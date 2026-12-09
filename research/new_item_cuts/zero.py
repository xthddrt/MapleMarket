"""The cut closest to the data with no losing buy in the cut's 5 days. Every buy the replay makes with no cut that loses
(resold a day later at that fair less 3% for less than paid) needs the cut at its hour to be at least r = 1 - T / F: F
the fair at the sale, T the least fair at which the buyer would still take it (its least fair, the bid curve, the lot's
10k). A cut can only remove buys, so a line over every such point has no losing buy. NX, scrolls, Use, Etc: the
two-speed family (a fast part + a slow part, 0 from 5 days) nearest the step medians above those points; equipment:
stepped, each step at the higher of its median drop and its losing buys' points."""
import json, math
import numpy as np
import fit2 as F
from all import bid_of, fair_at, DAY, HOUR, END, MIN_PROFIT, FEE

END_H = F.END_H


def least_fair(p, q, bid, minf, stack):
    """T: the least fair at which an offer at p (q units) is still bought."""
    lo, hi = p, p * 10                      # (bid x fair = p: fair between p / 0.80 and well over)
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if bid(mid) * mid >= p else (mid, hi)
    return max(minf, hi, p + MIN_PROFIT / q if stack else 0)


def losing_points(items):
    """(h, r) of every buy that loses with no cut, in the first 5 days."""
    out = []
    for k, v in items.items():
        bid, minf, stack = bid_of(v)
        for i, x in enumerate(v['s']):
            t, p, Fs, q = x[0], x[3], x[8], x[4] or 1
            h = (t - v['first']) / HOUR
            if i < 10 or not Fs or h >= END_H or t + DAY > END:
                continue
            if Fs < minf or p > bid(Fs) * Fs or (stack and q * (Fs - p) < MIN_PROFIT):
                continue                    # (not bought even with no cut)
            units = q if stack else 1
            if units * ((1 - FEE) * fair_at(v['f'], v['ft'], t + DAY) - p) >= 0:
                continue
            out.append((h, 1 - least_fair(p, q, bid, minf, stack) / Fs + 1e-6, k))
    return out


def zero_two(pts, L):
    """The two-speed cut nearest the step medians (weighted by items) with cut(h) >= r at every losing point."""
    S = F.med_steps(pts)
    H = np.array([x[0] for x in S]); Y = np.clip([x[1] for x in S], 0, None); W = np.array([x[2] for x in S], float)
    Lh = np.array([l[0] for l in L]); Lr = np.array([l[1] for l in L])
    best = None
    for h1 in (1, 1.5, 2, 3, 4, 5, 6, 8, 10, 12, 16, 24):
        for h2 in (12, 16, 24, 36, 48, 72, 96, 120, 1e9):
            u, v = 0.5 ** (H / h1), np.where(H < END_H, 0.5 ** (H / h2), 0)
            lu, lv = 0.5 ** (Lh / h1), 0.5 ** (Lh / h2)
            for a in np.arange(0, 0.951, 0.01):
                bmin = float(np.max((Lr - a * lu) / lv)) if len(L) else 0.0
                bmin = max(bmin, 0.0)
                bls = float((W * v) @ (Y - a * u) / ((W * v) @ v)) if (W * v) @ v else 0.0
                b = max(bmin, bls, 0.0)
                if b > 0.95:
                    continue
                e = float((W * (np.where(H < END_H, a * u + b * v, 0) - Y) ** 2).sum())
                if best is None or e < best[0]:
                    best = (e, a, h1, b, h2)
    return best


def stepped(pts, L, zero):
    tab = []
    for i, (lo, hi) in enumerate(F.STEPS):
        m = [p[1] for p in pts if p[3] == i]
        c = max(0.0, -float(np.median(m))) if len(m) >= 3 and hi <= END_H else 0.0
        if zero and hi <= END_H:
            c = max([c] + [r for h, r, _ in L if lo <= h < hi])
        tab.append(c)
    return tab


def step_fn(tab):
    return lambda h: np.asarray([tab[next((i for i, (lo, hi) in enumerate(F.STEPS) if lo <= x < hi), 0)] if x < END_H else 0.0
                                 for x in np.atleast_1d(np.asarray(h, float))]).reshape(np.shape(h))


if __name__ == '__main__':
    fits = json.load(open('fit2.json'))
    out = {}
    for g, items in F.G.items():
        pts = F.item_steps(items)
        L = losing_points(items)
        if g == 'Equipment':
            fit_tab, zero_tab = stepped(pts, L, False), stepped(pts, L, True)
            fit_f, zero_f = step_fn(fit_tab), step_fn(zero_tab)
            shape = {'fit': fit_tab, 'zero': zero_tab}
        else:
            two = fits[g]['two']
            _, a, h1, b, h2 = zero_two(pts, L)
            fit_f = lambda h, t=two: F.cut2(h, *t)
            zero_f = lambda h, a=a, h1=h1, b=b, h2=h2: F.cut2(h, a, h1, b, h2)
            shape = {'fit': two, 'zero': [a, h1, b, h2]}
        rf, rz = F.replay(items, fit_f, hmax=END_H), F.replay(items, zero_f, hmax=END_H)
        ef, ez = F.rmse(pts, fit_f), F.rmse(pts, zero_f)
        out[g] = dict(shape=shape, losing_pts=[(h, r) for h, r, _ in L], fit=rf, zero=rz, err=(ef, ez),
                      items_losing=len({k for *_, k in L}))
        print(f'\n== {g}: {len(L)} losing buys with no cut in the first 5 days (from {out[g]["items_losing"]} items)')
        print('   takes off at 0/6/12/24/48/72/96 h:')
        for nm, f in (('fit', fit_f), ('zero losing', zero_f)):
            print(f'     {nm:12s} ' + ' '.join(f'{float(f(h)) * 100:4.0f}%' for h in (0, 6, 12, 24, 48, 72, 96)))
        if g != 'Equipment':
            a, h1, b, h2 = shape['zero']
            print(f'     zero losing = {a * 100:.0f}% halving every {h1:g} h + {b * 100:.0f}% ' + ('flat' if h2 > 1e8 else f'halving every {h2:g} h'))
        for nm, (n, w, paid, prof, lost), e in (('fit', rf, ef), ('zero losing', rz, ez)):
            print(f'   {nm:12s} miss {e:4.1f} pts  buys {n:5d}  paid {paid / 1e6:6.1f}M  profit {prof / 1e6:+6.1f}M  losing {n - w:3d}  lost {lost / 1e6:5.2f}M')
    json.dump(out, open('zero.json', 'w'), default=float)
