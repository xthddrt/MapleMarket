"""Out-of-sample error of fair-price predictors of the next observed sale's log10(price_each).

Reads targets.pkl (features.py). Test set: sales observed in the last 12 h. Blend weights are fit on
pre-test targets only.
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/deepdive/quotes_fairprice')
from data import OUT  # noqa: E402

pd.set_option('display.width', 250)
pd.set_option('display.max_columns', 40)
pd.set_option('display.max_rows', 200)

SALES_P = ['S_mean_raw', 'S_mean_log', 'S_med', 'S_med_qty', 'S_med_last5', 'S_med_last10', 'S_med_last20',
           'S_ewma3h', 'S_ewma6h', 'S_ewma12h', 'S_ewma24h', 'S_med_24h']
QUOTE_P = ['Q_min', 'Q_min2', 'Q_p25', 'Q_med', 'Qx_min', 'Qx_p25', 'Qx_med']


def add_blends(d, w):
    d = d.copy()
    S = d.S_med_last10
    d['B_min_S_Qmin'] = np.minimum(S, d.Q_min)
    d['B_min_S_Qp25'] = np.minimum(S, d.Q_p25)
    d['B_avg_S_Qmin'] = 0.5 * S + 0.5 * d.Q_min
    d['B_avg_S_Qp25'] = 0.5 * S + 0.5 * d.Q_p25
    d['B_avg_S_Qmed'] = 0.5 * S + 0.5 * d.Q_med
    for k, (a, b) in w.items():
        d[k] = a * S + b * d[k.split('__')[1]]
    return d


def fit_weights(train):
    """least-absolute-deviation weight on S_med_last10 vs a quote predictor, intercept-free (w, 1-w),
    grid search on pre-test targets."""
    out = {}
    for q in ('Q_min', 'Q_p25', 'Q_med'):
        m = train[['S_med_last10', q, 'lp']].dropna()
        best = None
        for w in np.linspace(0, 1, 21):
            e = np.median(np.abs(w * m.S_med_last10 + (1 - w) * m[q] - m.lp))
            if best is None or e < best[0]:
                best = (e, w)
        out[f'B_fit__{q}'] = (best[1], 1 - best[1])
    return out


def metrics(d, preds, min_item_n=5):
    rows = []
    for p in preds:
        e = d[p] - d.lp
        ae = e.abs()
        per_item = d.assign(ae=ae).groupby('item_name').ae.agg(['median', 'size'])
        per_item = per_item[per_item['size'] >= min_item_n]['median']
        rows.append({'pred': p, 'n': int(e.notna().sum()),
                     'MdAE_log10': ae.median(), 'MdAE_%': (10 ** ae.median() - 1) * 100,
                     'mean_AE': ae.mean(), 'bias_med': e.median(),
                     'within10%': (ae <= np.log10(1.1)).mean(), 'within25%': (ae <= np.log10(1.25)).mean(),
                     'item_MdAE_med': per_item.median(), 'items': len(per_item)})
    return pd.DataFrame(rows).set_index('pred').sort_values('MdAE_log10')


def main():
    d = pd.read_pickle(f'{OUT}/targets.pkl')
    train = d[(~d.test) & (d.n_prior >= 5) & (d.Q_n >= 1)]
    w = fit_weights(train)
    print('blend weights fit on pre-test (w_sales, w_quote):', w, 'train n =', len(train))
    d = add_blends(d, w)
    blends = ['B_min_S_Qmin', 'B_min_S_Qp25', 'B_avg_S_Qmin', 'B_avg_S_Qp25', 'B_avg_S_Qmed'] + list(w)
    preds = SALES_P + QUOTE_P + blends
    te = d[d.test & (d.n_prior >= 5) & (d.Q_n >= 1) & (d.Qx_n >= 1)]
    print('\n=== TEST (last 12 h), common subset: >=5 prior sales and a non-empty book; n =', len(te))
    m = metrics(te, preds)
    print(m.round(4).to_string())
    m.to_csv(f'{OUT}/metrics_test_all.csv')
    for name, sub in (('sold/partial (quote was visible before)', te[te.kind.isin(['sold', 'partial'])]),
                      ('sold_on_first_sight', te[te.kind.isin(('sold_on_first_sight', 'partial_on_first_sight'))]),
                      ('Equip', te[te.category == 'Equip']),
                      ('non-Equip', te[te.category != 'Equip'])):
        print(f'\n--- {name}: n = {len(sub)}')
        print(metrics(sub, preds).round(4)[['n', 'MdAE_log10', 'MdAE_%', 'bias_med', 'within10%', 'within25%',
                                            'item_MdAE_med', 'items']].to_string())
    # one row per (item, scan): first-sight scans with many identical greyed rows don't dominate
    dd = te.drop_duplicates(['item_name', 't', 'lp'])
    print(f'\n--- de-duplicated (item, scan, price): n = {len(dd)}')
    print(metrics(dd, preds).round(4)[['n', 'MdAE_log10', 'MdAE_%', 'bias_med', 'within25%', 'item_MdAE_med']].to_string())
    # strict pre-sale decision time (sold_after) for sold/partial
    lo = d[d.test & d.kind.isin(['sold', 'partial']) & (d.lo_n_prior >= 5) & (d.lo_Q_n >= 1)]
    print(f'\n--- decision time = sold_after (strictly before the sale could happen), sold/partial, n = {len(lo)}')
    lo = lo.assign(lo_B_min=np.minimum(lo.lo_S_med_last10, lo.lo_Q_min),
                   lo_B_avg_p25=0.5 * lo.lo_S_med_last10 + 0.5 * lo.lo_Q_p25)
    print(metrics(lo, ['lo_S_med', 'lo_S_med_last10', 'lo_Q_min', 'lo_Q_p25', 'lo_Q_med', 'lo_B_min',
                       'lo_B_avg_p25']).round(4).to_string())


if __name__ == '__main__':
    main()
