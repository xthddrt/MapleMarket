import pandas as pd, numpy as np
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30); pd.set_option('display.max_rows', 300)
df = pd.read_csv('checks.csv')
df['profit'] /= 1000
piv = df.pivot_table(index=['variant', 'M', 's', 'seg', 'seed'], columns='rule', values='profit')
ref = 'CUR_live(M=500k)'
rows = []
for key, g in piv.groupby(level=[0, 1, 2, 3]):
    r = dict(zip(['variant', 'M', 's', 'seg'], key)); r['live'] = g[ref].mean()
    for c in ['CUR_realM', 'P2_sim', 'P2_speed', 'P2_speed[oracle]', 'P2_speed_ownkind', 'P2_speed_S1always', 'P2_speed_S2always']:
        d = g[c] - g[ref]
        r[c] = f"{100 * d.mean() / g[ref].mean():+.0f}±{100 * d.std() / np.sqrt(len(d)) / g[ref].mean():.0f}"
    rows.append(r)
out = pd.DataFrame(rows); out['live'] = out.live.round(0)
print('% profit vs CUR_live (M=500k), mean ± SE over seeds; live = k mesos/day')
print(out.to_string(index=False))
# pooled over segment pairs A+B
print('\nA+B average (k/day):')
ab = df[df.seg.isin(['A', 'B'])].groupby(['variant', 'M', 's', 'rule']).profit.mean().unstack().round(0)
print(ab[[ref, 'CUR_realM', 'P2_sim', 'P2_speed', 'P2_speed_ownkind', 'P2_speed[oracle]']].to_string())
print('\nops, base M=1M:')
print(df[(df.variant == 'base')].groupby(['s', 'seg', 'rule'])[['swaps', 'broke', 'nx', 'sc', 'stock']].mean().round(2).loc[(slice(None), ['B', 'D4'], [ref, 'P2_speed']), :].to_string())
