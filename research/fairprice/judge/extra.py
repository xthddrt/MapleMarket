"""Judge's extra smoothness / lag metrics on the harness's 10-min grid (uses saved predictions)."""
import sys, numpy as np, pandas as pd
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')
from data import load_events
ev = load_events()
Q = pd.read_pickle('/Users/sallyliu/MapleMarket/research/fairprice/harness/cache/queries.pkl')
G = Q['grid']
names = ['B0_owner_mean_std','B1_median20','B2_spec_blend','robust_ewma_v2_flow','robust_ewma_v4_stable','kalman_smooth_q0.1_qb_kseg','hier2_smoothest','cq_v4_outcomes_book_mix','KS_v2','KS_v3_smoothest']
short = ['B0','B1','B2','EWMA2','EWMA4','KAL','HIER','CQ4','KS2','KS3']
S = ev.sales[~ev.sales.fat_finger][['key','t_known','lp']]
Sg = {k: g.sort_values('t_known') for k, g in S.groupby('key')}
H = 1/24
# two-sided oracle level: median of sales within +-3h of t (>= 8 sales)
orc = {}
for k, g in G.groupby('key'):
    s = Sg.get(k)
    if s is None: continue
    tt = s.t_known.values; lp = s.lp.values
    lo = np.searchsorted(tt, g.t.values - 3*H); hi = np.searchsorted(tt, g.t.values + 3*H)
    o = np.array([np.median(lp[a:b]) if b - a >= 8 else np.nan for a, b in zip(lo, hi)])
    orc[k] = pd.Series(o, index=g.k.values)
LAGS = list(range(0, 37, 3))  # in 10-min steps (0..6h)
out = {}
for n, sn in zip(names, short):
    P = pd.read_pickle(f'/Users/sallyliu/MapleMarket/research/fairprice/judge/preds/{n}.pkl')
    M = G.merge(P, on=['key','t'], how='left')
    r = {}
    m1, m3, excess, sig3, ntot = [], [], [], [], []
    lagerr = {seg: {L: [] for L in LAGS} for seg in ['nx','other']}
    for k, g in M.groupby('key'):
        g = g.sort_values('k'); f = pd.Series(g.fair_log10.values, index=g.k.values); s = pd.Series(g.sigma_log10.values, index=g.k.values)
        if len(f) < 12: continue
        hourly = f.iloc[::6].values
        d1 = np.abs(np.diff(hourly)); w = len(f) / 72.0
        m1.append((d1 > np.log10(1.05)).sum() / w)
        h3 = f.iloc[::18].values; m3.append((np.abs(np.diff(h3)) > np.log10(1.10)).sum() / w)
        excess.append((d1.sum() - abs(hourly[-1] - hourly[0])) / w)
        sh = s.iloc[::18].values; sig3.append((np.abs(np.diff(sh)) / sh[:-1] > 0.2).sum() / w)
        seg = 'nx' if g.segment.iloc[0] == 'Cash/NX' else 'other'
        o = orc.get(k)
        if o is not None:
            for L in LAGS:
                ff = f.reindex(o.index + L).values
                e = ff - o.values
                ok = np.isfinite(e)
                if ok.any():
                    e = e[ok]; e = e - np.median(e)   # remove per-key offset (kind mix), keep dynamics
                    lagerr[seg][L].append(np.abs(e))
    r['moves1h>5%/12h'] = np.mean(m1); r['moves3h>10%/12h'] = np.mean(m3)
    r['excessTV_hourly_med'] = np.median(excess); r['sigma3h>20%/12h'] = np.mean(sig3)
    for seg in ['nx','other']:
        v = {L: np.mean(np.concatenate(lagerr[seg][L])) for L in LAGS if lagerr[seg][L]}
        best = min(v, key=v.get)
        r[f'oracle_dev_L0_{seg}'] = v[0]; r[f'best_lag_h_{seg}'] = best/6; r[f'oracle_dev_best_{seg}'] = v[best]
    out[sn] = r
D = pd.DataFrame(out)
pd.set_option('display.width', 300)
print(D.round(4).to_string())
D.to_csv('/Users/sallyliu/MapleMarket/research/fairprice/judge/extra_metrics.csv')
