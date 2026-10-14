import sys, json, pandas as pd, numpy as np
r = pd.DataFrame(json.load(open(sys.argv[1])))
r['prm'] = r.prm.apply(tuple)
r['sc'] = r.speed + '/s' + r.scr.astype(str) + '/sl' + r.slots.astype(str) + '/M' + (r.M / 1e3).astype(int).astype(str)
fl = r[r.fam == 'floor'].copy()
best = fl.groupby('sc').profit.max()
fl['share'] = fl.profit / fl.sc.map(best)
for sc, g in fl.groupby('sc'):
    g = g.sort_values('profit', ascending=False)
    print(f"\n== {sc}: best {g.iloc[0].prm} {g.iloc[0].profit:,.0f}/day (se {g.iloc[0].profit_se:,.0f}); within 2%: {(g.share>=.98).sum()}, 5%: {(g.share>=.95).sum()} of {len(g)}")
    print(g.head(6)[['prm', 'profit', 'spend', 'buys_sc', 'buys_nx', 'broke_h', 'slot_util', 'swaps']].to_string(index=False))
    cu = r[(r.fam == 'cur') & (r.sc == sc)]
    for x in cu.itertuples(): print(f"   current rule M={x.prm[0]:,.0f}: {x.profit:,.0f} = {x.profit / best[sc]:.1%}")
    # ranges within 2%
    w = g[g.share >= 0.98]
    print('   within 2%: k', sorted(set(w.prm.str[0])), 'A_nx', sorted(set(w.prm.str[1])), 'A_sc', sorted(set(w.prm.str[2])))
# robust: by scraper count, worst share across speeds
for scr in sorted(fl.scr.unique()):
    h = fl[fl.scr == scr].pivot_table(index='prm', columns='sc', values='share')
    h['min'] = h.min(axis=1); h['mean'] = h.drop(columns='min').mean(axis=1)
    print(f"\n### scrapers {scr}: robust (max of worst share over speed regimes)")
    print(h.sort_values('min', ascending=False).head(10).round(3).to_string())
h = fl.pivot_table(index='prm', columns='sc', values='share'); h['min'] = h.min(axis=1)
print('\n### all scenarios: robust'); print(h.sort_values('min', ascending=False).head(10).round(3).to_string())
