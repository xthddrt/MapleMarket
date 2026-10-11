"""Per-target predictor values, strictly from data known before the target's observation time.

Target = one sale row (price_each, log10). Decision time t = julianday(seen_at) of the scan that observed it.
Known before t: sales with seen_at < t (strict), the order book built from usable scans with scanned_at < t.
Variant 'tlo': decision time = sold_after (the start of the interval the sale happened in) when known:
everything strictly before the sale could have happened.

Output: targets.pkl (one row per sale, every predictor + sd estimator + book diagnostics).
"""
import bisect
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/deepdive/quotes_fairprice')
from data import load, Book, OUT, T_TEST  # noqa: E402

MAX_AGE_H = 3.0   # book: a seller's latest scan counts if at most this old (median room revisit 2.55 h)


class SalesHist:
    def __init__(self, sales):
        self.d = {}
        for item, g in sales.sort_values(['t', 'sale_id']).groupby('item_name'):
            self.d[item] = (g.t.values, g.lp.values, g.pe.values, g.quantity.values.astype(float))

    def prior(self, item, t):
        if item not in self.d:
            return None
        ts, lp, pe, q = self.d[item]
        k = bisect.bisect_left(ts, t)        # sales seen strictly before t
        if k == 0:
            return None
        return ts[:k], lp[:k], pe[:k], q[:k]


def wmedian(x, w):
    o = np.argsort(x)
    x, w = x[o], w[o]
    c = np.cumsum(w)
    return x[np.searchsorted(c, 0.5 * c[-1])]


def sales_feats(h, t):
    f = {'n_prior': 0}
    if h is None:
        return f
    ts, lp, pe, q = h
    n = len(lp)
    f['n_prior'] = n
    f['age_last_sale_h'] = (t - ts[-1]) * 24
    f['S_mean_raw'] = np.log10(pe.mean())
    f['S_mean_log'] = lp.mean()
    f['S_med'] = np.median(lp)
    f['S_med_qty'] = wmedian(lp, q)
    for N in (5, 10, 20):
        f[f'S_med_last{N}'] = np.median(lp[-N:])
    for H in (3, 6, 12, 24):
        w = 0.5 ** ((t - ts) * 24 / H)
        f[f'S_ewma{H}h'] = np.sum(w * lp) / np.sum(w)
    m24 = ts >= t - 1.0
    f['S_med_24h'] = np.median(lp[m24]) if m24.sum() >= 3 else np.median(lp[-10:])
    # spread estimators (log10 unless stated)
    if n >= 2:
        f['sd_log'] = lp.std(ddof=1)
        f['sd_raw'] = pe.std(ddof=1)            # in mesos, around the raw mean
        f['mean_raw'] = pe.mean()
        med = np.median(lp)
        f['mad_log'] = 1.4826 * np.median(np.abs(lp - med))
        f['iqr_log'] = (np.quantile(lp, .75) - np.quantile(lp, .25)) / 1.349
        l10 = lp[-10:]
        if len(l10) >= 2:
            f['sd_log_last10'] = l10.std(ddof=1)
            f['mad_log_last10'] = 1.4826 * np.median(np.abs(l10 - np.median(l10)))
        w = 0.5 ** ((t - ts) * 24 / 12)
        mu = np.sum(w * lp) / np.sum(w)
        f['sd_ewma12h'] = np.sqrt(np.sum(w * (lp - mu) ** 2) / np.sum(w))
    return f


def book_feats(book_rows, prefix='Q'):
    f = {f'{prefix}_n': len(book_rows)}
    if not book_rows:
        return f
    lp = np.sort(np.array([r[0] for r in book_rows]))
    f[f'{prefix}_min'] = lp[0]
    f[f'{prefix}_min2'] = lp[1] if len(lp) > 1 else lp[0]
    f[f'{prefix}_p25'] = np.quantile(lp, .25)
    f[f'{prefix}_med'] = np.median(lp)
    f[f'{prefix}_n_sellers'] = len({r[3] for r in book_rows})
    return f


def main():
    t0 = time.time()
    scans, lst, sales, cat = load()
    book = Book(scans, lst)
    hist = SalesHist(sales)
    max_age = MAX_AGE_H / 24
    rows = []
    for s in sales.itertuples(index=False):
        f = {'sale_id': s.sale_id, 'item_name': s.item_name, 'category': s.category, 'kind': s.kind,
             't': s.t, 't_lo': s.t_lo, 'lp': s.lp, 'quantity': s.quantity, 'has_stats': s.has_stats,
             'who': s.who, 'test': s.t >= T_TEST, 'prev_listing_id': s.prev_listing_id}
        f.update(sales_feats(hist.prior(s.item_name, s.t), s.t))
        br = book.at(s.item_name, s.t, max_age)
        f.update(book_feats(br, 'Q'))
        # same book without the target's own shop (information from OTHER sellers only)
        f.update(book_feats([r for r in br if r[3] != s.who], 'Qx'))
        # was the lifted quote itself in the book, and its rank (0 = cheapest)
        if s.prev_listing_id == s.prev_listing_id and s.prev_listing_id is not None:
            lps = sorted(r[0] for r in br)
            own = [r for r in br if r[2] == s.prev_listing_id]
            f['own_in_book'] = bool(own)
            if own:
                f['own_rank'] = sum(1 for x in lps if x < own[0][0] - 1e-12)
                f['own_rank_frac'] = f['own_rank'] / len(lps)
        # strict pre-sale variant: decision time = sold_after
        if s.t_lo == s.t_lo and s.t_lo is not None:
            hp = hist.prior(s.item_name, s.t_lo)
            sf = sales_feats(hp, s.t_lo)
            f['lo_n_prior'] = sf['n_prior']
            f['lo_S_med_last10'] = sf.get('S_med_last10')
            f['lo_S_med'] = sf.get('S_med')
            br2 = book.at(s.item_name, s.t_lo + 40 / 86400, max_age)   # sold_after = prev scan started_at; its scanned_at is <=35 s later
            bf = book_feats(br2, 'Q')
            f['lo_Q_n'] = bf['Q_n']
            f['lo_Q_min'] = bf.get('Q_min')
            f['lo_Q_med'] = bf.get('Q_med')
            f['lo_Q_p25'] = bf.get('Q_p25')
        rows.append(f)
    df = pd.DataFrame(rows)
    df.to_pickle(f'{OUT}/targets.pkl')
    print(len(df), 'targets', round(time.time() - t0, 1), 's')


if __name__ == '__main__':
    main()
