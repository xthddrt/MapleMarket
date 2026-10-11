"""Calibration of std estimators for f(item, t): do +/- k*std bands around the centre contain the next sale?
Test window targets with >= 5 prior sales. Nominal (Gaussian): |z|<1 68.3 %, |z|<2 95.4 %, median |z| 0.674."""
import sys

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/deepdive/quotes_fairprice')
from data import OUT  # noqa: E402

pd.set_option('display.width', 250)
pd.set_option('display.max_columns', 40)


def band_rows(d, label):
    out = []
    pe = 10 ** d.lp
    combos = [
        ('raw mean +/- sd_raw (mesos)', None, None),
        ('log mean +/- sd_log', 'S_mean_log', 'sd_log'),
        ('median +/- sd_log', 'S_med', 'sd_log'),
        ('median +/- 1.4826 MAD', 'S_med', 'mad_log'),
        ('median +/- IQR/1.349', 'S_med', 'iqr_log'),
        ('last10 median +/- sd_log last10', 'S_med_last10', 'sd_log_last10'),
        ('last10 median +/- MAD last10', 'S_med_last10', 'mad_log_last10'),
        ('last20 median +/- 1.4826 MAD (all)', 'S_med_last20', 'mad_log'),
        ('last20 median +/- sd_log (all)', 'S_med_last20', 'sd_log'),
        ('ewma3h +/- sd_ewma12h', 'S_ewma3h', 'sd_ewma12h'),
        ('blend(.5 last10 + .5 Qp25) +/- MAD', 'B', 'mad_log'),
        ('blend(.5 last10 + .5 Qp25) +/- sd_log', 'B', 'sd_log'),
    ]
    for name, c, s in combos:
        if c is None:
            z = (pe - d.mean_raw) / d.sd_raw
            width = (2 * d.sd_raw / d.mean_raw)          # relative full width of +/-1 sd
        else:
            sd = d[s].where(d[s] > 0)
            z = (d.lp - d[c]) / sd
            width = 10 ** sd - 1
        z = z.replace([np.inf, -np.inf], np.nan)
        ok = z.notna()
        az = z[ok].abs()
        # does the sd rank items by their realised error? (Spearman across items, per-item medians)
        g = pd.DataFrame({'item': d.item_name[ok], 'az': (d.lp - (d[c] if c else np.log10(d.mean_raw)))[ok].abs(),
                          'sd': (d[s] if s else np.log10(1 + d.sd_raw / d.mean_raw))[ok]}).groupby('item')
        gi = g.agg(az=('az', 'median'), sd=('sd', 'median'), n=('az', 'size'))
        gi = gi[gi.n >= 5]
        rho = spearmanr(gi.sd, gi.az).statistic if len(gi) > 5 else np.nan
        out.append({'set': label, 'band': name, 'n': int(ok.sum()), 'zero_sd': int((~ok).sum()),
                    '|z|<1': (az < 1).mean(), '|z|<2': (az < 2).mean(), '|z|<3': (az < 3).mean(),
                    'med|z|': az.median(), 'z_med': z[ok].median(), 'k_for_68%': az.quantile(.683),
                    'k_for_95%': az.quantile(.954), 'med_1sd_width_%': width[ok].median() * 100,
                    'item_spearman(sd, err)': rho})
    return out


def main():
    d = pd.read_pickle(f'{OUT}/targets.pkl')
    d['B'] = 0.5 * d.S_med_last10 + 0.5 * d.Q_p25
    te = d[d.test & (d.n_prior >= 5) & d.Q_p25.notna()]
    rows = band_rows(te, 'test n_prior>=5')
    for lo, hi in ((5, 10), (10, 30), (30, 10 ** 9)):
        rows += band_rows(te[(te.n_prior >= lo) & (te.n_prior < hi)], f'n_prior {lo}-{hi if hi < 1e9 else "inf"}')
    r = pd.DataFrame(rows)
    r.to_csv(f'{OUT}/calibration.csv', index=False)
    print(r[r.set == 'test n_prior>=5'].drop(columns='set').round(3).to_string(index=False))
    print()
    print(r[r.band.isin(['median +/- 1.4826 MAD', 'log mean +/- sd_log', 'raw mean +/- sd_raw (mesos)',
                         'blend(.5 last10 + .5 Qp25) +/- MAD'])][
        ['set', 'band', 'n', '|z|<1', '|z|<2', 'med|z|', 'k_for_68%', 'k_for_95%']].round(3).to_string(index=False))
    # how often is the robust spread exactly 0 (all prior sales at one price)?
    print('\nshare of test targets where MAD = 0:', (te.mad_log == 0).mean().round(3),
          ' sd_log = 0:', (te.sd_log == 0).mean().round(3), ' MAD last10 = 0:', (te.mad_log_last10 == 0).mean().round(3))
    # z tails of the median/MAD band: fat tails?
    z = ((te.lp - te.S_med) / te.mad_log.where(te.mad_log > 0)).dropna()
    print('median/MAD z quantiles:', z.quantile([.01, .05, .1, .25, .5, .75, .9, .95, .99]).round(2).to_dict())


if __name__ == '__main__':
    main()
