import sys
import numpy as np, pandas as pd
sys.path.insert(0,'/Users/sallyliu/MapleMarket/research/fairprice'); sys.path.insert(0,'/Users/sallyliu/MapleMarket/research/fairprice/harness')
import fair_v2
from data import load_events, Events, T_CUTOFF, ONE_SECOND
kw = eval(sys.argv[1]) if len(sys.argv) > 1 else {}
ev = load_events().truncate(T_CUTOFF)
m = fair_v2.FairModel(**kw).fit(ev.truncate(T_CUTOFF - 0.5), T_CUTOFF - 0.5).prepare(ev)
S0 = ev.sales
nx = S0[(S0.segment == 'Cash/NX') & (S0.t_known > T_CUTOFF - 1.2) & ~S0.fat_finger].key.value_counts()
nk = list(nx.index[:15])
rng = np.random.default_rng(5)
res = []
sid = 10**8
for t0 in rng.uniform(T_CUTOFF - 1.2, T_CUTOFF - 0.6, 6):
    for src in nk[:5]:
        sk = S0[S0.key == src]; like = sk.iloc[-1]
        med = np.median(sk[sk.t_known < t0].lp.values[-30:])
        for nm, pts in (('one_scan_10x5x', [(t0, med + np.log10(5))] * 10), ('one_5x', [(t0, med + np.log10(5))]),
                        ('5scans_5x', [(t0 + j / 144, med + np.log10(5)) for j in range(5)])):
            rows = []
            for t, lp in pts:
                sid += 1; r = like.copy(); r['sale_id'], r['t_known'], r['lp'], r['price_each'], r['seen'], r['fat_finger'] = sid, t, lp, 10**lp, 1, False
                rows.append(r)
            S = pd.concat([S0, pd.DataFrame(rows)], ignore_index=True).sort_values(['t_known', 'sale_id']).reset_index(drop=True)
            g = fair_v2.FairModel.__new__(fair_v2.FairModel); g.__dict__.update(m.__dict__)
            g.prepare(Events(S, ev.quotes, ev.keys, t_known_max=ev.t_known_max))
            tt = t0 + ONE_SECOND + np.arange(0, 72) / 144
            d = [np.nanmax(np.abs(g.predict(k, tt)[0] - m.predict(k, tt)[0])) for k in nk if k != src]
            ds = np.nanmax(np.abs(g.predict(src, tt)[0] - m.predict(src, tt)[0]))
            res.append((nm, np.median(d), np.max(d), ds))
R = pd.DataFrame(res, columns=['case', 'other_med', 'other_max', 'self'])
print(R.groupby('case').agg(['median', 'max']).round(4))
