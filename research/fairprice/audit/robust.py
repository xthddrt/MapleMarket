"""Extreme-print robustness of fair_v2: inject a synthetic 1-meso print and a 100x print (as a seen sale and
as a SOFS) into busy keys at many times; measure the largest change of fair / sigma over the next 12 h,
with the harness's running fat-finger flag recomputed (realistic) and with the flag forced off
(the model's own robustness). Also: a burst of 3 extreme prints in consecutive scans, an extreme print in
the same scan as a real sale (cluster of 2), and extreme NX prints (index contamination)."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice')
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')
from data import load_events, Events, T_CUTOFF, T_END, ONE_SECOND, _running_fat_finger  # noqa: E402

MOD = sys.argv[1] if len(sys.argv) > 1 else 'fair_v2'
FM = __import__(MOD).FairModel
ev = load_events()
m = FM().fit(ev.truncate(T_CUTOFF), T_CUTOFF).prepare(ev)
S0 = ev.sales


def inject(rows, flag='recompute'):
    S = pd.concat([S0, pd.DataFrame(rows)], ignore_index=True).sort_values(['t_known', 'sale_id']).reset_index(drop=True)
    if flag == 'recompute':
        ks = set(r['key'] for r in rows)
        sel = S.key.isin(ks).values
        ff = S.fat_finger.values.copy()
        ff[sel] = _running_fat_finger(S.key.values[sel].astype(str), S.t_known.values[sel], S.lp.values[sel])
        S['fat_finger'] = ff
    elif flag == 'off':
        S['fat_finger'] = S.fat_finger.values & (S.sale_id.values < 10 ** 8)
    return Events(S, ev.quotes, ev.keys)


def mkrow(key, t, lp, seen, sid, like):
    r = like.copy()
    r['sale_id'], r['key'], r['t_known'], r['lp'] = sid, key, t, lp
    r['price_each'] = 10 ** lp
    r['seen'] = seen
    r['kind'] = 'sold' if seen else 'sold_on_first_sight'
    r['fat_finger'] = False
    return r


rng = np.random.default_rng(3)
busy = S0[(S0.t_known > T_END - 1.5) & ~S0.fat_finger].key.value_counts()
keys = list(busy[busy >= 40].index)
keys = list(rng.choice(keys, min(30, len(keys)), replace=False))
res = []
sid = 10 ** 8
for k in keys:
    sk = S0[S0.key == k]
    for t0 in rng.uniform(T_END - 1.4, T_END - 0.3, 2):
        tt = t0 + ONE_SECOND + np.r_[np.arange(0, 1, 1 / 144), np.arange(1, 12, 0.5)] / 24
        f0, s0 = m.predict(k, tt)
        like = sk.iloc[np.searchsorted(sk.t_known.values, t0) - 1]
        med = np.median(sk[(sk.t_known < t0) & ~sk.fat_finger].lp.values[-30:])
        cases = {'1meso_seen': [(t0, 0.0, 1)], '1meso_sofs': [(t0, 0.0, 0)],
                 '100x_seen': [(t0, med + 2, 1)], '100x_sofs': [(t0, med + 2, 0)],
                 '5x_seen': [(t0, med + np.log10(5), 1)], '0.2x_sofs': [(t0, med - np.log10(5), 0)],
                 'burst3_1meso': [(t0 + j / 144, 0.0, 0) for j in range(3)],
                 'burst3_100x': [(t0 + j / 144, med + 2, 1) for j in range(3)],
                 'burst3_5x': [(t0 + j / 144, med + np.log10(5), 1) for j in range(3)]}
        # same scan as a real sale (cluster of 2: the mean is used)
        nxt = sk[sk.t_known > t0]
        if len(nxt):
            tc = float(nxt.t_known.iloc[0])
            cases['cluster2_1meso'] = [(tc, 0.0, 0)]
        for name, pts in cases.items():
            for flag in ('recompute', 'off'):
                rows = []
                for (t, lp, seen) in pts:
                    sid += 1
                    rows.append(mkrow(k, t, lp, seen, sid, like))
                g = FM.__new__(FM)
                g.__dict__.update(m.__dict__)
                g.prepare(inject(rows, flag))
                tq = tt if not name.startswith('cluster') else tc + ONE_SECOND + (tt - tt[0])
                fa, sa = m.predict(k, tq)
                fb, sb = g.predict(k, tq)
                res.append((k, t0, name, flag, np.nanmax(np.abs(fb - fa)), np.nanmax(np.abs(np.log(sb / sa))),
                            np.nanmax(np.abs(fb - fa)[:7])))
R = pd.DataFrame(res, columns=['key', 't0', 'case', 'flag', 'max_dfair', 'max_dlogsig', 'max_dfair_1h'])
pd.set_option('display.width', 200)
print(R.groupby(['case', 'flag']).agg(n=('max_dfair', 'size'), med=('max_dfair', 'median'),
                                      p90=('max_dfair', lambda x: x.quantile(.9)), max=('max_dfair', 'max'),
                                      sig_med=('max_dlogsig', 'median'), sig_max=('max_dlogsig', 'max')).round(4))
R.to_csv(f'/Users/sallyliu/MapleMarket/research/fairprice/audit/robust_{MOD}.csv', index=False)
print(R.sort_values('max_dfair', ascending=False).head(10).to_string())

# NX index contamination: 5 extreme NX prints on one NX key; effect on other NX keys
nx = S0[(S0.segment == 'Cash/NX') & (S0.t_known > T_END - 1.4) & ~S0.fat_finger].key.value_counts()
nk = list(nx.index[:12])
t0 = T_END - 0.8
src = nk[0]
sk = S0[S0.key == src]
like = sk.iloc[-1]
for lpv, nm in ((0.0, '1meso'), (None, '100x')):
    rows = []
    med = np.median(sk[sk.t_known < t0].lp.values[-30:])
    for j in range(5):
        sid += 1
        rows.append(mkrow(src, t0 + j / 144, lpv if lpv is not None else med + 2, 1, sid, like))
    for flag in ('recompute', 'off'):
        g = FM.__new__(FM)
        g.__dict__.update(m.__dict__)
        g.prepare(inject(rows, flag))
        tt = t0 + np.arange(1, 72) / 144
        d = []
        for k in nk[1:]:
            d.append(np.nanmax(np.abs(g.predict(k, tt)[0] - m.predict(k, tt)[0])))
        print(f'NX index contamination {nm} x5 flag={flag}: other NX keys max dfair median {np.median(d):.4f} max {np.max(d):.4f}')
