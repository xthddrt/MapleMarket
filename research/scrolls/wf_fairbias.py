"""Where fair_simple sits vs realized sale prices, stat scrolls (NX for reference): read-only on the harness events
(central/research.db snapshot). Analysis only; changes nothing.

    .venv-research/Scripts/python.exe research/scrolls/wf_fairbias.py

For every sale of a traded item: fair just before it (t_known - 1 s, causal, as the harness scores), the raw blend,
S (units-weighted median of the last 20 sales) and A (20th percentile of the live asks) at that moment, and the fair
without the trend (BETA = 0). e = log10(sale price) - log10(model); reported as % (10^x - 1); negative = model ABOVE
the sale.
"""
import os
import sys

import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(REPO, 'research', 'fairprice'), os.path.join(REPO, 'research', 'fairprice', 'harness'),
                os.path.join(REPO, 'research'), os.path.join(REPO, 'research', 'scrolls'), REPO]
import fair_simple as FS  # noqa: E402
import fair_v3  # noqa: E402
from data import load_events, ONE_SECOND, T_END  # noqa: E402
from scroll_demand import group_of  # noqa: E402

pd.set_option('display.width', 200)
pd.set_option('display.max_columns', 30)


def pct(x):
    return 100 * (10 ** x - 1)


def s_and_a(st, times):
    """S, A (NaN when < MIN_ASKS live) and the number of live asks at times, as FS.FairModel._fair did until 2026-11-19."""
    ts, lp, u = st['ts'], st['lp'], st['u']
    qt, qlp, qvu, qlin = st['qt'], st['qlp'], st['qvu'], st['qlin']
    S, A, N = np.full(len(times), np.nan), np.full(len(times), np.nan), np.zeros(len(times), int)
    for i, t in enumerate(times):
        k = np.searchsorted(ts, t, side='left')
        if k == 0:
            continue
        S[i] = FS._wmed(lp[max(0, k - FS.N_SALES):k], u[max(0, k - FS.N_SALES):k])
        lo, hi = np.searchsorted(qt, t - FS.AGE_CAP, side='right'), np.searchsorted(qt, t, side='left')
        if hi - lo >= 1:
            lin = qlin[lo:hi][::-1]
            _, first = np.unique(lin, return_index=True)
            idx = lo + (hi - lo - 1 - first)
            x = np.sort(qlp[idx[qvu[idx] > t]])
            N[i] = len(x)
            if len(x) >= FS.MIN_ASKS:
                A[i] = x[min(int(FS.ASK_Q * len(x)), len(x) - 1)]
    return S, A, N


def table(ev, groups, beta):
    FS.BETA = beta
    m = FS.FairModel(groups, None).prepare(ev)      # (no fit: sigma_group default; fair doesn't depend on it)
    names = ev.keys.set_index('key').item_name.to_dict()
    out = []
    for key, g in groups.items():
        st = m._state(key)
        if st is None:
            continue
        a = ev.sales_arrays(key)
        t = st['ts'] - ONE_SECOND
        d = pd.DataFrame({'key': key, 'grp': g, 'name': names.get(key), 't': st['ts'], 'lp': st['lp'], 'u': st['u'],
                          'mesos': st['mesos'], 'kind': a['kind'], 'ff': a['fat_finger'], 't_after': a['t_after'].astype(float),
                          'n_before': np.arange(len(t)), 'fair': m._smoothed(st, t), 'raw': m._fair(st, t)})
        if beta == FS.BETA_ORIG:
            S, A, N = s_and_a(st, t)
            d['S'], d['A'], d['n_asks'] = S, A, N
            d['T_per_day'] = np.where(np.isfinite(d.fair), st['T'][np.maximum(np.searchsorted(st['ticks'], t) - 1, 0)]
                                      / FS.TICK, np.nan)
        out.append(d)
    return pd.concat(out, ignore_index=True)


def wmean(x, w):
    ok = np.isfinite(x) & np.isfinite(w)
    return float(np.sum(x[ok] * w[ok]) / np.sum(w[ok])) if ok.any() else np.nan


def bias_row(d, col):
    e = (d.lp - d[col]).values
    ok = np.isfinite(e)
    dd = d[ok].assign(e=e[ok])
    if not len(dd):
        return {}
    per_item = dd.groupby('key').e.median()
    return {'n': len(dd), 'items': dd.key.nunique(),
            'mean%': pct(dd.e.mean()), 'median%': pct(dd.e.median()),
            'units_w%': pct(wmean(dd.e.values, dd.u.values)), 'mesos_w%': pct(wmean(dd.e.values, dd.mesos.values)),
            'value_w%': pct(wmean(dd.e.values, (dd.u * 10 ** dd.fair).values)),   # units x fair: no own-price weight
            'item_eq%': pct(per_item.mean()), 'medAE%': pct(dd.e.abs().median())}


def main():
    ev = fair_v3.item_events(load_events(index=False))
    groups = FS.traded_groups()
    FS.BETA_ORIG = FS.BETA
    base = table(ev, groups, FS.BETA)
    flat = table(ev, groups, 0.0)
    FS.BETA = FS.BETA_ORIG
    assert len(flat) == len(base) and (flat.key.values == base.key.values).all() and (flat.t.values == base.t.values).all()
    d = base.assign(fair_notrend=flat.fair.values)      # (same items, same order)
    d['sgrp'] = [group_of(n) if g == FS.SCROLLS and isinstance(n, str) else g for n, g in zip(d.name, d.grp)]
    t0, t1 = d.t.min(), T_END
    d['day'] = pd.to_datetime((d.t - 2440587.5) * 86400, unit='s').dt.strftime('%m-%d')   # (UTC date)
    d['late40'] = d.t >= t0 + 0.6 * (t1 - t0)
    d['elig'] = d.n_before >= 10

    print(f'span {t1 - t0:.2f} days; sales with a fair: {np.isfinite(d.fair).sum():,} of {len(d):,}')
    for g in (FS.SCROLLS, FS.NX):
        x = d[(d.grp == g)]
        print(f'\n=== {g}: {len(x):,} sales, {x.key.nunique()} items, {x.u.sum():,.0f} units, {x.mesos.sum() / 1e6:,.1f}M mesos')
        print('kinds:', x.kind.value_counts().to_dict(), ' fat fingers:', int(x.ff.sum()))
        rows = []
        for lab, sub in (('all', x), ('elig>=10', x[x.elig]), ('elig, last40%', x[x.elig & x.late40])):
            for col in ('fair', 'fair_notrend', 'raw', 'S', 'A'):
                rows.append({'subset': lab, 'model': col, **bias_row(sub, col)})
        print('bias = sale vs model (negative: model above the sale)')
        print(pd.DataFrame(rows).round(1).to_string(index=False))
        xe = x[x.elig]
        print('\nby kind (elig): fair bias')
        print(pd.DataFrame([{'kind': k, **bias_row(s, 'fair')} for k, s in xe.groupby('kind')]).round(1).to_string(index=False))
        so = xe[xe.kind.isin(('sold_on_first_sight', 'partial_on_first_sight'))]
        gap = (so.t - so.t_after) * 24
        so = so.assign(gap=pd.cut(gap, [0, 1, 3, 12, 1e9], labels=['<1h', '1-3h', '3-12h', '>12h']).astype(str))
        print('SOFS fair bias by hours since the shop was last seen (nan: first visit / unknown)')
        print(pd.DataFrame([{'gap': k, **bias_row(s, 'fair')} for k, s in so.groupby('gap')]).round(1).to_string(index=False))
        print('S bias by kind (elig)')
        print(pd.DataFrame([{'kind': k, **bias_row(s, 'S')} for k, s in xe.groupby('kind')]).round(1).to_string(index=False))
        # ask premium and thin books
        ok = np.isfinite(xe.A) & np.isfinite(xe.S)
        print(f'\nA - S at sale times (elig, both known): median {pct(np.median(xe.A[ok] - xe.S[ok])):.1f}%, '
              f'mesos-w {pct(wmean((xe.A - xe.S)[ok].values, xe.mesos[ok].values)):.1f}%; '
              f'share of sales priced with < 3 live asks (S x 1.05): {100 * (~np.isfinite(xe.A)).mean():.1f}% '
              f'(median live asks {np.median(xe.n_asks):.0f})')
        thin = xe[~np.isfinite(xe.A)]
        if len(thin):
            print('  thin-book sales: raw bias', {k: round(v, 1) for k, v in bias_row(thin, 'raw').items()})
        print(f'trend contribution fair - fair_notrend (elig): mean {pct(np.nanmean(xe.fair - xe.fair_notrend)):.2f}%, '
              f'mesos-w {pct(wmean((xe.fair - xe.fair_notrend).values, xe.mesos.values)):.2f}%; '
              f'trend T at sale times: median {pct(np.nanmedian(xe.T_per_day)):.1f}%/day, '
              f'mesos-w {pct(wmean(xe.T_per_day.values, xe.mesos.values)):.1f}%/day')
        # our store's ask: 0.94 x fair
        r = (xe.lp - xe.fair).values
        okr = np.isfinite(r)
        print(f'share of sales at or above 0.94 x fair: {100 * (r[okr] >= np.log10(0.94)).mean():.1f}% of sales, '
              f'{100 * xe.u[okr][r[okr] >= np.log10(0.94)].sum() / xe.u[okr].sum():.1f}% of units; '
              f'at or above fair: {100 * (r[okr] >= 0).mean():.1f}% of sales')
        # by price tier (fair)
        xe = xe.assign(tier=pd.cut(10 ** xe.fair, [0, 3e3, 1e4, 3e4, 1e5, 1e9],
                                   labels=['<3k', '3-10k', '10-30k', '30-100k', '>100k']))
        print('\nby fair tier (elig): fair bias / S bias / A bias')
        rows = []
        for k, s in xe.groupby('tier', observed=True):
            b, bs, ba = bias_row(s, 'fair'), bias_row(s, 'S'), bias_row(s, 'A')
            rows.append({'tier': k, 'n': b.get('n'), 'items': b.get('items'), 'fair_mean%': b.get('mean%'),
                         'fair_median%': b.get('median%'), 'fair_mesos_w%': b.get('mesos_w%'),
                         'fair_item_eq%': b.get('item_eq%'), 'S_median%': bs.get('median%'), 'A_median%': ba.get('median%')})
        print(pd.DataFrame(rows).round(1).to_string(index=False))
        if g == FS.SCROLLS:
            print('\nby stat group (elig): fair bias')
            rows = [{'stat': k, **bias_row(s, 'fair'), 'S_med%': bias_row(s, 'S').get('median%'),
                     'A_med%': bias_row(s, 'A').get('median%'),
                     'trend_mesos_w%': pct(wmean((s.fair - s.fair_notrend).values, s.mesos.values))}
                    for k, s in xe.groupby('sgrp')]
            print(pd.DataFrame(rows).sort_values('n', ascending=False).round(1).to_string(index=False))
        # price level by day: chain index of each item's daily median sale (sold kind only, seen happening)
        print('\nchain index day over day: median over items with >= 3 sold rows both days of the change in the '
              'daily median sale (sold kind only); by stat group for scrolls')
        sd = x[x.kind == 'sold'].groupby(['key', 'sgrp', 'day']).lp.agg(['median', 'size']).reset_index()
        days = sorted(sd.day.unique())
        for a_, b_ in zip(days[:-1], days[1:]):
            m_ = sd[(sd.day == a_) & (sd['size'] >= 3)].merge(sd[(sd.day == b_) & (sd['size'] >= 3)], on=['key', 'sgrp'])
            if len(m_):
                dd_ = m_.median_y - m_.median_x
                extra = ''
                if g == FS.SCROLLS:
                    extra = '; ' + ', '.join(f'{k} {pct(np.median(v)):+.0f}% (n={len(v)})'
                                             for k, v in dd_.groupby(m_.sgrp) if len(v) >= 2)
                print(f'  {a_} -> {b_}: {len(m_)} items, median {pct(np.median(dd_)):+.1f}%, '
                      f'{100 * (dd_ > 0).mean():.0f}% of items up{extra}')
        print('\nby day (elig): fair bias and the price level (sale vs the item\'s whole-snapshot median)')
        med = x.groupby('key').lp.median()
        xe = xe.assign(rel=xe.lp - xe.key.map(med))
        rows = [{'day': k, **{c: bias_row(s, 'fair')[c] for c in ('n', 'mean%', 'median%', 'mesos_w%')},
                 'level_median%': pct(s.rel.median()), 'level_mesos_w%': pct(wmean(s.rel.values, s.mesos.values))}
                for k, s in xe.groupby('day')]
        print(pd.DataFrame(rows).round(1).to_string(index=False))


if __name__ == '__main__':
    main()
