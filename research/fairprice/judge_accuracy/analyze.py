"""Judge (accuracy + calibration): extra breakdowns on the re-scored sale_errors of each candidate."""
import os
import sys
import numpy as np
import pandas as pd
from scipy.stats import norm

H = '/Users/sallyliu/MapleMarket/research/fairprice/harness'
OUT = os.path.join(H, 'outputs')
NAMES = ['B0_owner_mean_std', 'B1_median20', 'B2_spec_blend', 'robust_ewma_v2_flow',
         'kalman_smooth_q0.1_qb_kseg', 'hier2_smoothest', 'cq_v4_outcomes_book_mix', 'KS_v2']
SHORT = ['B0', 'B1', 'B2', 'EWMA', 'KAL', 'HIER', 'CQ', 'KS']
Z80 = norm.ppf(0.9)


def load(n):
    d = pd.read_pickle(os.path.join(OUT, 'judge_' + n, 'sale_errors.pkl'))
    return d[~d.missing].copy()


def crps_norm(e, s):
    z = e / s
    return s * (z * (2 * norm.cdf(z) - 1) + 2 * norm.pdf(z) - 1 / np.sqrt(np.pi))


def stats(d):
    ae = d.e.abs()
    return {'n': len(d), 'medAE%': 100 * (10 ** ae.median() - 1), 'meanAE': ae.mean(), 'bias': d.e.mean(),
            'cov1': 100 * (d.z.abs() <= 1).mean(), 'cov2': 100 * (d.z.abs() <= 2).mean(),
            'cov80': 100 * (d.z.abs() <= Z80).mean(), 'IS80': d.is80.mean(),
            'CRPS': crps_norm(d.e.values, d.sigma_log10.values).mean(),
            'below-1s': 100 * (d.z < -1).mean(), 'above+1s': 100 * (d.z > 1).mean()}


def item_level(d):
    """Equal weight per key: per-key medAE, per-key IS80, per-key coverage error."""
    g = d.groupby('key')
    per = pd.DataFrame({'medae': g.e.apply(lambda x: x.abs().median()), 'is80': g.is80.mean(),
                        'cov1': g.z.apply(lambda x: (x.abs() <= 1).mean()), 'n': g.size(),
                        'zsd': g.z.apply(lambda x: np.sqrt(np.mean(np.clip(x, -6, 6) ** 2)))})
    per = per[per.n >= 10]
    return {'keys': len(per), 'item_medAE%': 100 * (10 ** per.medae.median() - 1),
            'item_IS80': per.is80.mean(), 'item_cov1_absdev': 100 * (per.cov1 - 0.683).abs().mean(),
            'keys_cov1_<50%': 100 * (per.cov1 < 0.5).mean(), 'keys_cov1_>90%': 100 * (per.cov1 > 0.9).mean(),
            'median_rms_z': per.zsd.median()}


def main():
    D = {s: load(n) for s, n in zip(SHORT, NAMES)}
    base = D['B2']
    # thin/equipment breakdowns
    cuts = [10, 20, 50, 200, 10 ** 9]
    rows = []
    for s, d in D.items():
        r = {'model': s}
        r.update({f'all.{k}': v for k, v in stats(d).items()})
        r.update({f'item.{k}': v for k, v in item_level(d).items()})
        for kind, x in (('seen', d[d.seen == 1]), ('sofs', d[d.seen == 0])):
            st = stats(x)
            r[f'{kind}.medAE%'] = st['medAE%']; r[f'{kind}.bias'] = st['bias']; r[f'{kind}.cov1'] = st['cov1']
            r[f'{kind}.IS80'] = st['IS80']
        for seg in ['Etc', 'Use', 'Cash/NX', 'Equip']:
            st = stats(d[d.segment == seg])
            for k in ('medAE%', 'meanAE', 'bias', 'cov1', 'cov2', 'IS80'):
                r[f'{seg}.{k}'] = st[k]
        nk = pd.cut(d.n_known, cuts, right=False, labels=['10-19', '20-49', '50-199', '200+'])
        for lab in ['10-19', '20-49', '50-199', '200+']:
            st = stats(d[nk == lab])
            for k in ('n', 'medAE%', 'meanAE', 'bias', 'cov1', 'cov2', 'IS80'):
                r[f'nk{lab}.{k}'] = st[k]
        eq = d[d.segment == 'Equip']
        for b in ['-', '0', '+']:
            x = eq[eq.key.str.endswith('|' + b)]
            st = stats(x)
            for k in ('n', 'medAE%', 'bias', 'cov1', 'IS80'):
                r[f'eq{b}.{k}'] = st[k]
        x = eq[~eq.key.str.contains(r'\|')]
        st = stats(x)
        for k in ('n', 'medAE%', 'bias', 'cov1', 'IS80'):
            r[f'eqnostat.{k}'] = st[k]
        # time halves (coverage growth)
        for h, x in (('h1', d[d.block <= 1]), ('h2', d[d.block >= 2])):
            st = stats(x)
            for k in ('medAE%', 'bias', 'cov1', 'IS80'):
                r[f'{h}.{k}'] = st[k]
        # paired IS80 and CRPS vs B2, items resampled
        m = d[['sale_id', 'key', 'is80', 'e', 'sigma_log10']].merge(
            base[['sale_id', 'is80', 'e', 'sigma_log10']], on='sale_id', suffixes=('', '_b'))
        m['dis'] = m.is80 - m.is80_b
        m['dcr'] = crps_norm(m.e.values, m.sigma_log10.values) - crps_norm(m.e_b.values, m.sigma_log10_b.values)
        per = m.groupby('key').agg(a=('dis', 'sum'), c=('dcr', 'sum'), n=('dis', 'size'))
        rng = np.random.default_rng(0)
        w = rng.multinomial(len(per), np.full(len(per), 1 / len(per)), size=2000)
        for lab, col in (('dIS80', 'a'), ('dCRPS', 'c')):
            st = (w @ per[col].values) / (w @ per.n.values)
            r[f'vsB2.{lab}'] = per[col].sum() / per.n.sum()
            r[f'vsB2.{lab}_lo'] = np.quantile(st, .025)
            r[f'vsB2.{lab}_hi'] = np.quantile(st, .975)
        rows.append(r)
    R = pd.DataFrame(rows).set_index('model').T
    pd.set_option('display.width', 250, 'display.max_rows', 500)
    print(R.to_string(float_format=lambda v: f'{v:.4g}'))
    R.to_csv(os.path.join(os.path.dirname(__file__), 'breakdown.csv'))

    # pairwise meanAE / IS80 among the 5 candidates
    cand = ['EWMA', 'KAL', 'HIER', 'CQ', 'KS']
    print('\npairwise mean(|e_row|-|e_col|) [CI], items resampled; and IS80 diff')
    for a in cand:
        line = []
        for b in cand:
            if a == b:
                line.append('      -       '); continue
            m = D[a][['sale_id', 'key', 'e', 'is80']].merge(D[b][['sale_id', 'e', 'is80']], on='sale_id')
            m['d'] = m.e_x.abs() - m.e_y.abs(); m['di'] = m.is80_x - m.is80_y
            per = m.groupby('key').agg(d=('d', 'sum'), di=('di', 'sum'), n=('d', 'size'))
            rng = np.random.default_rng(1)
            w = rng.multinomial(len(per), np.full(len(per), 1 / len(per)), size=2000)
            st = (w @ per.d.values) / (w @ per.n.values)
            sti = (w @ per.di.values) / (w @ per.n.values)
            line.append(f'{per.d.sum()/per.n.sum():+.4f}[{np.quantile(st,.025):+.4f},{np.quantile(st,.975):+.4f}] '
                        f'IS{per.di.sum()/per.n.sum():+.4f}[{np.quantile(sti,.025):+.4f},{np.quantile(sti,.975):+.4f}]')
        print(a, ' | '.join(line))

    # ensemble check: average of the candidates' fairs (diagnostic of complementarity)
    m = D['HIER'][['sale_id', 'lp', 'fair_log10', 'sigma_log10']]
    for s in ['CQ', 'KS', 'KAL', 'EWMA']:
        m = m.merge(D[s][['sale_id', 'fair_log10', 'sigma_log10']], on='sale_id', suffixes=('', '_' + s))
    for combo in (['', '_CQ'], ['', '_KS'], ['_CQ', '_KS'], ['', '_CQ', '_KS'], ['', '_CQ', '_KS', '_KAL', '_EWMA']):
        f = np.mean([m['fair_log10' + c] for c in combo], axis=0)
        sg = np.mean([m['sigma_log10' + c] for c in combo], axis=0)
        e = m.lp - f
        print('ensemble', combo, f'medAE% {100*(10**np.median(np.abs(e))-1):.2f} meanAE {np.mean(np.abs(e)):.4f} '
              f'bias {e.mean():+.4f} cov1 {100*np.mean(np.abs(e/sg)<=1):.1f} cov2 {100*np.mean(np.abs(e/sg)<=2):.1f}')

    # trading bands: probability a sale prints below fair*10^(-a sigma) / above fair*10^(+b sigma)
    print('\nempirical tail probs P(z<-a), P(z>+a) vs normal')
    for s, d in D.items():
        print(s, ' '.join(f'a={a}: {100*(d.z<-a).mean():.1f}/{100*(d.z>a).mean():.1f} (n{100*norm.cdf(-a):.1f})'
                          for a in (0.5, 1, 1.5, 2, 3)))


if __name__ == '__main__':
    main()
