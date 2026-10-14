import sys, os
sys.dont_write_bytecode = True
import numpy as np, pandas as pd
E = os.path.dirname(os.path.abspath(__file__))
df = pd.read_csv(E + '/results.csv')
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40); pd.set_option('display.max_rows', 500)
ORDER = ['CUR_live(M=500k)', 'CUR_realM', 'CUR_realM_traded', 'P1_shadow', 'P1_noSpeed', 'P2_sim', 'P2_speed',
         'P3_bottleneck', 'P3_fixedH', 'P1_shadow[oracle]', 'P2_speed[oracle]', 'P3_bottleneck[oracle]']


def cell_table(d, ref='CUR_live(M=500k)'):
    """per rule: mean profit/day by segment, average of segments, paired diff vs ref and vs the cell's best (SE over
    seeds, each seed's A and B averaged)"""
    pv = d.pivot_table(index=['seed', 'seg'], columns='rule', values='profit')
    segm = pv.groupby(level='seg').mean()
    per_seed = pv.groupby(level='seed').mean()          # average of the two segments per seed
    best = per_seed.mean().idxmax()
    rows = []
    for r in ORDER:
        if r not in per_seed: continue
        x = per_seed[r]
        dr = x - per_seed[ref]; db = x - per_seed[best]
        n = len(x)
        rows.append(dict(rule=r, **{f'seg_{g}': segm.loc[g, r] for g in segm.index}, avg=x.mean(), sd_seed=x.std(),
                         vs_live=dr.mean(), vs_live_se=dr.std() / np.sqrt(n), pct_live=100 * dr.mean() / per_seed[ref].mean(),
                         vs_best=db.mean(), vs_best_se=db.std() / np.sqrt(n), pct_of_best=100 * x.mean() / per_seed[best].mean()))
    t = pd.DataFrame(rows).set_index('rule')
    ops = d.groupby('rule')[['spend', 'turnover_day', 'slots_used', 'units_held', 'stock_cost', 'swaps', 'broke_frac',
                             'units_nx', 'units_sc', 'lost_down', 'lost_cash_order', 'lost_cash_own']].mean()
    return t.join(ops), best


def fmt(t):
    o = pd.DataFrame(index=t.index)
    for c in [c for c in t.columns if c.startswith('seg_')]:
        o[c[4:]] = (t[c] / 1e3).round(0).astype(int)
    o['avg (sd seeds)'] = [f'{a/1e3:.0f} ({s/1e3:.0f})' for a, s in zip(t.avg, t.sd_seed)]
    o['vs live: k (+-SE) %'] = [f'{d/1e3:+.0f} ({se/1e3:.0f}) {p:+.0f}%' for d, se, p in zip(t.vs_live, t.vs_live_se, t.pct_live)]
    o['% of best (gap SE k)'] = [f'{p:.1f} ({se/1e3:.0f})' for p, se in zip(t.pct_of_best, t.vs_best_se)]
    o['spend/d k'] = (t.spend / 1e3).round(0).astype(int)
    o['turn/d'] = t.turnover_day.round(2)
    o['slots'] = t.slots_used.round(1)
    o['units'] = t.units_held.round(0).astype(int)
    o['stock k'] = (t.stock_cost / 1e3).round(0).astype(int)
    o['swaps/d'] = t.swaps.round(1)
    o['broke'] = t.broke_frac.round(2)
    o['NX/d'] = t.units_nx.round(1)
    o['scr/d'] = t.units_sc.round(0).astype(int)
    return o


if __name__ == '__main__':
    out = []
    for (v, M, s), d in df.groupby(['variant', 'M', 's'], sort=False):
        t, best = cell_table(d)
        print(f'\n=== {v}  M={M/1e6:g}M  {"2 accounts only" if s == 1 else "2 accounts + extra scraper"}  '
              f'(seeds {d.seed.nunique()}, segments {sorted(d.seg.unique())}); profit in k mesos/day; best: {best}')
        print(fmt(t).to_string())
        t = t.reset_index(); t['variant'] = v; t['M'] = M; t['s'] = s; out.append(t)
    pd.concat(out).to_csv(E + '/summary.csv', index=False)
    # share of best per (variant, M, s, seg) cell, then min/mean across cells: robustness
    base = df[df.variant == 'base']
    cm = base.groupby(['M', 's', 'seg', 'rule']).profit.mean().unstack('rule')
    share = cm.div(cm.max(axis=1), axis=0) * 100
    print('\n=== share of the best rule in each base cell (M x s x segment; mean over seeds), %')
    print(share[ORDER].round(1).to_string())
    print('\nworst / mean share across the 12 base cells:')
    print(pd.DataFrame({'worst': share.min(), 'mean': share.mean()}).loc[ORDER].round(1).to_string())
    allc = df.groupby(['variant', 'M', 's', 'seg', 'rule']).profit.mean().unstack('rule')
    sh2 = allc.div(allc.max(axis=1), axis=0) * 100
    print('\nworst / mean share across ALL cells incl. sensitivities (%d cells):' % len(sh2))
    print(pd.DataFrame({'worst': sh2.min(), 'mean': sh2.mean()}).loc[ORDER].round(1).to_string())
