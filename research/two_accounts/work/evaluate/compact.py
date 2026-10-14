import sys; sys.dont_write_bytecode = True
import numpy as np, pandas as pd
df = pd.read_csv('results.csv')
R = ['CUR_live(M=500k)', 'CUR_realM', 'P1_shadow', 'P1_noSpeed', 'P2_sim', 'P2_speed', 'P3_bottleneck', 'P3_fixedH',
     'P1_shadow[oracle]', 'P2_speed[oracle]', 'P3_bottleneck[oracle]']
# 1) profit/day, base, A+B average: mean (sd over seeds) and min..max over the two segments
b = df[df.variant == 'base']
ps = b.groupby(['M', 's', 'rule', 'seed']).profit.mean().reset_index()
t = ps.groupby(['M', 's', 'rule']).profit.agg(['mean', 'std']).reset_index()
t['cell'] = t.apply(lambda r: f"{r['mean']/1e3:.0f}±{r['std']/1e3:.0f}", axis=1)
print('profit k/day (A,B averaged; ± sd over 12 seeds)')
print(t.pivot_table(index='rule', columns=['M', 's'], values='cell', aggfunc='first').loc[R].to_string())
# 2) % vs CUR_live per segment at M=1M, base + days
c = df[(df.M == 1e6) & df.variant.isin(['base', 'days'])]
m = c.groupby(['s', 'seg', 'rule']).profit.mean().unstack('rule')
pct = (m.div(m['CUR_live(M=500k)'], axis=0) - 1) * 100
print('\n% vs CUR_live, M=1M, by segment'); print(pct[R].round(0).to_string())
print('\nsegments (of 12) where rule beats CUR_live / CUR_realM:')
print(pd.DataFrame({'>live': (pct[R] > 0).sum(), '>realM': (m[R].gt(m['CUR_realM'], axis=0)).sum(),
                    'mean %': pct[R].mean().round(1), 'min %': pct[R].min().round(0), 'max %': pct[R].max().round(0)}).to_string())
# 3) ops at M=1M base (A,B avg)
o = b[b.M == 1e6].groupby(['s', 'rule'])[['profit', 'spend', 'turnover_day', 'slots_used', 'units_held', 'stock_cost', 'swaps',
                                           'broke_frac', 'units_nx', 'units_sc', 'lost_cash_order', 'lost_down']].mean()
o['profit'] /= 1e3; o['spend'] /= 1e3; o['stock_cost'] /= 1e3
print('\nops at M=1M (base, A+B avg)'); print(o.round(2).loc[(slice(None), R), :].to_string())
# seed noise: SE of paired difference P2_speed - CUR_live etc
for s in (1, 2):
    x = ps[(ps.M == 1e6) & (ps.s == s)].pivot(index='seed', columns='rule', values='profit')
    for a_ in ['P2_speed', 'P2_sim', 'P3_bottleneck', 'P1_shadow', 'CUR_realM']:
        d = x[a_] - x['CUR_live(M=500k)']
        print(f's={s} {a_} - CUR_live: {d.mean()/1e3:+.0f}k ± {d.std()/np.sqrt(len(d))/1e3:.0f}k (SE), seed SD {d.std()/1e3:.0f}k')
