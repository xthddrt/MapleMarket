"""Survival / hazard view of quotes: which asks get lifted before the seller's next visit, as a function of
price relative to the sales-based fair price known at the time; the price with ~50 % chance to sell before the
next visit; and the 'arbitrage-looking' cheap quotes (lowest ask below the recent sales median): do they sell?

Observations: every unsold listing row in a usable scan whose seller's next usable scan is known:
  sold   = a sale row (sold/partial) has prev_listing_id = this row
  unsold = next scan continues the same session, no sale for the row
  (censored = relisted / moved / no next scan: dropped from rates, counted separately)
ref = median of the item's last 20 sales seen strictly before the scan (n_prior >= 5).
"""
import bisect
import sys

import numpy as np
import pandas as pd
from scipy.optimize import minimize

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/deepdive/quotes_fairprice')
from data import load, next_visit_outcomes, Book, OUT, T_TEST, T_END  # noqa: E402

pd.set_option('display.width', 250)
pd.set_option('display.max_columns', 40)
pd.set_option('display.max_rows', 200)


def logit_fit(X, y):
    X = np.column_stack([np.ones(len(X)), X])

    def nll(b):
        z = X @ b
        return np.sum(np.logaddexp(0, z) - y * z)

    def grad(b):
        p = 1 / (1 + np.exp(-(X @ b)))
        return X.T @ (p - y)
    r = minimize(nll, np.zeros(X.shape[1]), jac=grad, method='BFGS')
    return r.x


def main():
    scans, lst, sales, cat = load()
    u = next_visit_outcomes(scans, lst, sales)
    print('unsold listing rows:', len(u), u.outcome.value_counts().to_dict())
    # censoring by whether a next scan exists
    print('censored with a next scan (relisted/moved):', int(((u.outcome == 'censored') & u.next_scan.notna()).sum()),
          ' no next scan yet:', int(u.next_scan.isna().sum()))
    # prior sales reference at the scan time
    hist = {}
    for item, g in sales.sort_values(['t', 'sale_id']).groupby('item_name'):
        hist[item] = (g.t.values, g.lp.values)
    ref, nprior, sdl = [], [], []
    for item, t in zip(u.item_name.values, u.t.values):
        h = hist.get(item)
        if h is None:
            ref.append(np.nan); nprior.append(0); sdl.append(np.nan); continue
        k = bisect.bisect_left(h[0], t)
        nprior.append(k)
        if k >= 5:
            ref.append(np.median(h[1][max(0, k - 20):k])); sdl.append(np.std(h[1][:k], ddof=1))
        else:
            ref.append(np.nan); sdl.append(np.nan)
    u['ref'] = ref; u['n_prior'] = nprior; u['sd_log'] = sdl
    u['x'] = u.lp - u.ref
    u['z'] = u.x / u.sd_log
    # market rank of the row among the book at its own scan time (book strictly before + its own scan's rows)
    book = Book(scans, lst)
    lowest, rankf = [], []
    for r in u[['item_name', 't', 'lp', 'who']].itertuples(index=False):
        br = book.at(r.item_name, r.t, 3 / 24, exclude_who=r.who)
        others = np.array([b[0] for b in br])
        lowest.append(bool(len(others) == 0 or r.lp <= others.min() + 1e-12))
        rankf.append((others < r.lp - 1e-12).mean() if len(others) else 0.0)
    u['is_lowest'] = lowest
    u['rank_frac'] = rankf
    u.to_pickle(f'{OUT}/hazard_obs.pkl')

    k = u[u.outcome.isin(['sold', 'unsold']) & u.ref.notna()].copy()
    k['y'] = (k.outcome == 'sold').astype(float)
    k['lgap'] = np.log(k.gap_h.clip(lower=0.1))
    print('\nobservations with outcome and >=5 prior sales:', len(k), ' sold share:', k.y.mean().round(4))
    # empirical sell-before-next-visit rate by relative price
    bins = [-10, -0.5, -0.3, -0.2, -0.1, -0.05, -0.02, 0.02, 0.05, 0.1, 0.2, 0.3, 0.5, 10]
    k['xbin'] = pd.cut(k.x, bins)
    tab = k.groupby('xbin', observed=True).agg(n=('y', 'size'), sold_rate=('y', 'mean'), med_gap_h=('gap_h', 'median'))
    tab['per_hour'] = -np.log(1 - tab.sold_rate) / tab.med_gap_h
    print('\nP(sold before next visit) by log10(ask / sales median of last 20):')
    print(tab.round(4).to_string())
    zb = [-50, -3, -2, -1, -0.5, 0, 0.5, 1, 2, 3, 50]
    print('\nby z = log-distance / sd_log:')
    print(k.groupby(pd.cut(k.z, zb), observed=True).agg(n=('y', 'size'), sold_rate=('y', 'mean')).round(4).to_string())
    print('\nby market rank fraction among other sellers\' asks (3 h book):')
    print(k.groupby(pd.cut(k.rank_frac, [-.01, 0, .1, .25, .5, .75, 1]), observed=True)
          .agg(n=('y', 'size'), sold_rate=('y', 'mean')).round(4).to_string())
    print('\nis the market-wide lowest ask:', k.groupby('is_lowest').y.agg(['size', 'mean']).round(4).to_dict())

    # logistic hazard: fit on outcomes known before the test window; check on test
    tr = k[k.next_t < T_TEST]
    te = k[k.t >= T_TEST]
    feats = lambda f: np.column_stack([f.x.clip(-1, 1), f.x.clip(-1, 1) ** 2, f.lgap, f.rank_frac])
    b = logit_fit(feats(tr), tr.y.values)
    print('\nlogit fit on pre-test (n=%d): intercept, x, x^2, log(gap h), rank_frac =' % len(tr), b.round(3))
    b_all = logit_fit(feats(k), k.y.values)
    print('logit fit on all (n=%d):' % len(k), b_all.round(3))
    p_te = 1 / (1 + np.exp(-(np.column_stack([np.ones(len(te)), feats(te)]) @ b)))
    for lo, hi in ((0, .05), (.05, .1), (.1, .2), (.2, .3), (.3, 1)):
        m = (p_te >= lo) & (p_te < hi)
        print(f'  test calibration: predicted [{lo},{hi}) n={m.sum()} predicted {p_te[m].mean() if m.any() else 0:.3f} '
              f'observed {te.y.values[m].mean() if m.any() else 0:.3f}')
    # price with 50 % chance of selling before a 2.6 h next visit (median gap of sold rows), rank_frac 0
    for bb, tag in ((b, 'pre-test fit'), (b_all, 'all-data fit')):
        xs = np.linspace(-1, 1, 2001)
        for rf in (0.0, 0.2):
            p = 1 / (1 + np.exp(-(bb[0] + bb[1] * xs + bb[2] * xs ** 2 + bb[3] * np.log(2.6) + bb[4] * rf)))
            j50 = np.where(p >= 0.5)[0]
            j25 = np.where(p >= 0.25)[0]
            print(f'  {tag}, rank_frac {rf}: P(sell in 2.6 h) at x=0: {p[1000]:.3f};  x where P=50%: '
                  f'{xs[j50.max()] if len(j50) else "never"};  x where P=25%: {xs[j25.max()] if len(j25) else "never"}')
    pd.to_pickle({'b_pretest': b, 'b_all': b_all}, f'{OUT}/hazard_coef.pkl')

    # arbitrage-looking: market-wide lowest asks below the sales median, by margin; do they sell before next visit?
    print('\n=== lowest ask below the recent sales median (test-window observations, rows that are the market-wide lowest)')
    lo = k[k.is_lowest & (k.t >= T_TEST)]
    for thr in (0, -0.05, -0.1, -0.2, -0.3):
        m = lo.x < thr
        print(f'  lowest ask < median * {10**thr:.2f}: {m.mean():.3f} of lowest-ask rows (n={m.sum()}); sold before next visit '
              f'{lo.y[m].mean():.3f} vs not-cheap lowest asks {lo.y[~m].mean():.3f}')
    allt = u[(u.t >= T_TEST) & u.ref.notna()]
    print('\n  all test-window unsold rows incl. censored, by x: outcome shares')
    print(allt.groupby(pd.cut(allt.x, [-10, -0.3, -0.1, 0, 0.1, 10]), observed=True).outcome.value_counts(normalize=True)
          .unstack().round(3).to_string())


if __name__ == '__main__':
    main()
