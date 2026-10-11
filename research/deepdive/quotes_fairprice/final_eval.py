"""Recommended f(item, t) vs the owner's simplest version, on the test window, with an item-level paired
bootstrap of the error difference, and band calibration for the candidate std definitions (incl. a trimmed
log-std that ignores sales more than 3x away from the median)."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/deepdive/quotes_fairprice')
from data import load, OUT  # noqa: E402
from features import SalesHist  # noqa: E402
from sweep_quotes import qfeats  # noqa: E402

pd.set_option('display.width', 250)
pd.set_option('display.max_columns', 40)


def trimmed_sd(lp, width=np.log10(3)):
    med = np.median(lp)
    k = lp[np.abs(lp - med) <= width]
    return k.std(ddof=1) if len(k) >= 2 else np.nan


def main():
    scans, lst, sales, cat = load()
    hist = SalesHist(sales)
    d = pd.read_pickle(f'{OUT}/targets.pkl')
    B = pd.read_pickle(f'{OUT}/books.pkl')
    te = d[d.test & (d.n_prior >= 5)].copy()
    F = pd.DataFrame([qfeats(B[i], 3.0) for i in te.sale_id], index=te.index)
    te['q20'] = F.q20
    te['sd_trim'] = [trimmed_sd(hist.prior(r.item_name, r.t)[1]) for r in te.itertuples()]
    te['f_simple'] = te.S_mean_raw                      # owner's simplest: mean of all previous sales (mesos)
    te['f_med20'] = te.S_med_last20
    te['f_rec'] = np.where(te.q20.notna(), 0.6 * te.S_med_last20 + 0.4 * te.q20, te.S_med_last20)
    sp = te.kind.isin(['sold', 'partial'])
    print('test targets with >= 5 prior sales:', len(te), ' with a 3 h book:', te.q20.notna().mean().round(4))
    rows = []
    for p in ('f_simple', 'f_med20', 'f_rec'):
        e = te[p] - te.lp
        rows.append({'f': p, 'MdAE_log10': e.abs().median(), 'MdAE_%': (10 ** e.abs().median() - 1) * 100,
                     'bias': e.median(), 'within10%': (e.abs() <= np.log10(1.1)).mean(),
                     'within25%': (e.abs() <= np.log10(1.25)).mean(),
                     'MdAE_sold/partial': e[sp].abs().median(), 'MdAE_first_sight': e[~sp].abs().median()})
    print(pd.DataFrame(rows).round(4).to_string(index=False))
    # item-level paired bootstrap: per-item median abs error, f_rec vs f_med20 and vs f_simple
    te['ae_rec'] = (te.f_rec - te.lp).abs()
    te['ae_med'] = (te.f_med20 - te.lp).abs()
    te['ae_simple'] = (te.f_simple - te.lp).abs()
    gi = te.groupby('item_name')[['ae_rec', 'ae_med', 'ae_simple']].median()
    gi = gi[te.groupby('item_name').size() >= 5]
    rng = np.random.default_rng(0)
    for other in ('ae_med', 'ae_simple'):
        diff = (gi.ae_rec - gi[other]).values
        bs = [np.median(rng.choice(diff, len(diff))) for _ in range(2000)]
        print(f'per-item median AE, f_rec minus {other}: median diff {np.median(diff):.4f}, 95% CI '
              f'[{np.quantile(bs, .025):.4f}, {np.quantile(bs, .975):.4f}], f_rec better on {(diff < 0).mean():.2f} of '
              f'{len(diff)} items (ties {(diff == 0).mean():.2f})')
    # band calibration for the recommended centre
    print('\ncoverage of f_rec +/- k * std (nominal Gaussian 68.3 / 95.4 %):')
    for s in ('sd_log', 'sd_trim', 'mad_log', 'sd_log_last10'):
        z = ((te.lp - te.f_rec) / te[s].where(te[s] > 0)).abs().dropna()
        print(f'  {s:14s} n={len(z)} |z|<1 {(z < 1).mean():.3f} |z|<2 {(z < 2).mean():.3f} |z|<3 {(z < 3).mean():.3f} '
              f'k68 {z.quantile(.683):.2f} k95 {z.quantile(.954):.2f}  median std {te[s].median():.3f} log10 '
              f'(= x{10 ** te[s].median():.2f})')
    sdr = te.sd_raw / 10 ** te.f_simple
    print(f'\nowner simplest, raw mean - a*sd_raw <= 0 (never buys): a=1 {(sdr >= 1).mean():.3f}, a=2 {(sdr >= .5).mean():.3f}')
    te[['sale_id', 'item_name', 'kind', 't', 'lp', 'n_prior', 'S_med_last20', 'q20', 'f_rec', 'f_simple', 'sd_log',
        'sd_trim', 'mad_log']].to_csv(f'{OUT}/test_predictions.csv', index=False)


if __name__ == '__main__':
    main()
