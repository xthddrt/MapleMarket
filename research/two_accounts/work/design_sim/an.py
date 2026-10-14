import sys, json, pandas as pd, numpy as np
r = pd.DataFrame(json.load(open(sys.argv[1])))
r['prm'] = r.prm.apply(tuple)
for (sp, scr, sl, M), g in r.groupby(['speed', 'scr', 'slots', 'M']):
    print(f'\n=== speed {sp}, scrapers {scr}, slots {sl}, M {M:,.0f}')
    best = g.profit.max()
    for fam, h in g.groupby('fam'):
        h = h.sort_values('profit', ascending=False)
        b = h.iloc[0]
        within2 = h[h.profit >= 0.98 * best]; within5 = h[h.profit >= 0.95 * best]
        print(f" {fam}: best {b.prm} profit/day {b.profit:,.0f} (se {b.profit_se:,.0f}) spend {b.spend:,.0f} buys sc/nx {b.buys_sc:.0f}/{b.buys_nx:.0f} broke {b.broke_h:.2f} slot_util {b.slot_util:.2f} swaps {b.swaps:.1f}; within 2%: {len(within2)}, 5%: {len(within5)}")
        if fam == 'cur':
            for x in h.itertuples(): print(f"     cur M={x.prm[0]:,.0f}: {x.profit:,.0f} ({x.profit/best:.1%} of best) buys sc/nx {x.buys_sc:.0f}/{x.buys_nx:.0f} broke {x.broke_h:.2f}")
        if fam == 'disc':
            pv = h.assign(a=h.prm.str[0], b=h.prm.str[1]).pivot(index='a', columns='b', values='profit') / best
            print('   rows c_scroll, cols c_nx (share of best)'); print((pv * 100).round(0).astype(int).loc[0.45:0.8, 0.45:0.8].to_string())
        if fam == 'floor':
            print(h.head(8)[['prm', 'profit', 'buys_sc', 'buys_nx', 'broke_h']].to_string())
