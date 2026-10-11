"""'Arbitrage-looking' books: on a 30-minute grid over the test window, for each item with >= 5 prior sales, is
the market-wide lowest ask (3 h book) below the recent sales median (last 20)? By how much (in sd_log units and
%)? Then the fate of those cheapest rows at their seller's next visit (sold / unsold / relisted / not revisited).
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/deepdive/quotes_fairprice')
from data import load, Book, next_visit_outcomes, OUT, T_TEST, T_END  # noqa: E402
from features import SalesHist  # noqa: E402

pd.set_option('display.width', 250)
pd.set_option('display.max_columns', 40)


def main():
    scans, lst, sales, cat = load()
    book = Book(scans, lst)
    hist = SalesHist(sales)
    u = next_visit_outcomes(scans, lst, sales).set_index('listing_id')
    catd = dict(zip(cat.item_name, cat.category))
    rows = []
    grid = T_TEST + np.arange(0, 24) / 48
    items = list(book.item_sellers)
    for t in grid:
        for item in items:
            h = hist.prior(item, t)
            if h is None or len(h[1]) < 5:
                continue
            br = book.at(item, t, 3 / 24)
            if not br:
                continue
            lp = h[1]
            med = np.median(lp[-20:])
            sd = np.std(lp, ddof=1)
            j = int(np.argmin([b[0] for b in br]))
            lo = br[j]
            lid = lo[2]
            oc = u.loc[lid] if lid in u.index else None
            rows.append({'t': t, 'item': item, 'category': catd.get(item), 'med': med, 'sd': sd, 'min': lo[0],
                         'x': lo[0] - med, 'z': (lo[0] - med) / sd if sd > 0 else np.nan, 'book_n': len(br),
                         'listing_id': lid, 'age_h': lo[4] * 24,
                         'outcome': None if oc is None else oc.outcome,
                         'has_next': None if oc is None else bool(oc.next_scan == oc.next_scan)})
    g = pd.DataFrame(rows)
    g.to_csv(f'{OUT}/arb_grid.csv', index=False)
    print('grid points x items:', len(g), ' items:', g.item.nunique())
    for thr, lab in ((0, 'below median'), (-np.log10(1 / 0.9), '<= 90% of median'), (-np.log10(1 / 0.75), '<= 75%'),
                     (-np.log10(2), '<= 50%')):
        print(f'  lowest ask {lab}: {(g.x < thr - 1e-12).mean():.3f}')
    for zt in (-1, -2, -3):
        print(f'  lowest ask < median {zt} sd_log: {(g.z < zt).mean():.3f}')
    print('  median x of the lowest ask (log10):', g.x.median().round(4), '=', round((10 ** g.x.median() - 1) * 100, 1), '%')
    print('\nby category: share of lowest asks < median - 1 sd_log, and < 75 % of median')
    print(g.groupby(g.category == 'Equip').apply(lambda s: pd.Series({'n': len(s), 'z<-1': (s.z < -1).mean(),
                                                                       'x<75%': (s.x < -0.1249).mean()})).round(3))
    # fate of distinct cheap rows (a row can be the lowest at several grid points: count it once)
    print('\nfate at the seller\'s next visit of distinct lowest-ask rows, by cheapness:')
    first = g.sort_values('t').drop_duplicates('listing_id')
    first['cheap'] = pd.cut(first.z, [-100, -2, -1, 0, 100], labels=['z<-2', '-2..-1', '-1..0', '>=0'])
    tab = first.groupby('cheap', observed=True).outcome.value_counts().unstack(fill_value=0)
    tab['n'] = tab.sum(axis=1)
    tab['sold_share_of_resolved'] = tab.get('sold', 0) / (tab.get('sold', 0) + tab.get('unsold', 0))
    print(tab.round(3).to_string())
    # how long do cheap rows stay the lowest? number of grid points (30 min each) a row is the lowest
    cnt = g[g.z < -1].groupby('listing_id').size()
    print('\ncheap (z<-1) lowest rows: grid points each stays the lowest (30 min each; CAPPED at 6 by the 3 h book window, not informative):',
          cnt.describe(percentiles=[.25, .5, .75, .9]).round(2).to_dict())


if __name__ == '__main__':
    main()
