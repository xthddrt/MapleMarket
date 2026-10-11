"""Judge: do buy signals (ask <= fair*10^(-a*sigma)) mean real mispricing?

For every NEW or REPRICED ask reading (same refresh rule as evaluate._event_points) of a grid-eligible key
inside the test window, fair/sigma are read at the last 10-minute grid point strictly before the reading
(causal; the same staleness for every model). z = (lp_ask - fair) / sigma.
Outcomes (future information, used only to grade):
  fut  = median lp of the key's non-fat-finger sales known in (t, t + W]   (>= 3 sales required)
  edge = fut - lp_ask (log10): > 0 means the ask really was cheap relative to where the item then traded
  sold = the reading's lineage disappeared at valid_until together with a seen sale of the key at the same
         price_each known at that instant (somebody else bought it)
"""
import os, sys
H = '/Users/sallyliu/MapleMarket/research/fairprice/harness'
sys.path.insert(0, H)
import numpy as np, pandas as pd
from data import load_events, T_START, T_END, ONE_SECOND
import evaluate as E

J = os.path.dirname(os.path.abspath(__file__))
ev = load_events(); Q = E.build_queries(ev)
grid = Q['grid']
gkeys = set(grid.key)
q = ev.quotes[ev.quotes.key.isin(gkeys)].sort_values(['key', 'lineage_id', 't']).copy()
g = q.groupby(['key', 'lineage_id'], sort=False)
prev_vu, prev_lp = g.valid_until.shift(1), g.lp.shift(1)
refresh = (prev_vu - q.t).abs() < 0.5 * ONE_SECOND
q = q[(~refresh) | (refresh & (q.lp != prev_lp))]
q = q[(q.t > T_START) & (q.t < T_END)].copy()
q['gk'] = np.floor((q.t - T_START) / E.GRID_STEP - 1e-9).astype(int)   # last grid point strictly before t
q = q[q.gk >= 0]

# sold outcome
s = ev.sales[~ev.sales.fat_finger]
seen = s[s.seen == 1]
sold_idx = set(zip(seen.key, np.round(seen.t_known * 86400).astype(np.int64), seen.price_each.round(6)))
vu = q.valid_until.values
q['sold'] = [((k, int(round(v * 86400)), round(p, 6)) in sold_idx) if np.isfinite(v) else False
             for k, v, p in zip(q.key.values, vu, q.price_each.values)]
q['resolved'] = np.isfinite(vu)

# future sale median
def fut_median(W):
    out = np.full(len(q), np.nan)
    for k, idx in q.groupby('key').indices.items():
        sa = ev.sales_arrays(k)
        ok = ~sa['fat_finger']
        tk, lp = sa['t_known'][ok], sa['lp'][ok]
        tt = q.t.values[idx]
        a = np.searchsorted(tk, tt, side='right'); b = np.searchsorted(tk, tt + W, side='right')
        for j, (i0, i1) in enumerate(zip(a, b)):
            if i1 - i0 >= 3:
                out[idx[j]] = np.median(lp[i0:i1])
    return out
q['fut3h'] = fut_median(3 / 24)
q['fut_all'] = fut_median(1.0)          # everything until the snapshot end
seg = ev.keys.set_index('key').segment
q['segment'] = q.key.map(seg)

RUNS = {'B1': 'B1_median20', 'B2': 'B2_spec_blend', 'EWMA': 'robust_ewma_v2_flow', 'KAL': 'kalman_smooth_q0.1_qb_kseg',
        'HIER': 'hier2_smoothest', 'CQ': 'cq_v4_outcomes_book_mix', 'KS': 'KS_v2', 'KSv0': 'KS_v0_noNXdrift',
        'CQabl': 'cq_abl_sales_book_mix'}
rows = []
allz = {}
for short, name in RUNS.items():
    P = pd.read_pickle(os.path.join(H, 'outputs', name, 'predictions.pkl'))
    G = grid.merge(P, on=['key', 't'], how='left')[['key', 'k', 'fair_log10', 'sigma_log10']]
    x = q.merge(G, left_on=['key', 'gk'], right_on=['key', 'k'], how='inner')
    x = x[np.isfinite(x.fair_log10)]
    x['z'] = (x.lp - x.fair_log10) / x.sigma_log10
    allz[short] = x
    base_sold = x.sold[x.resolved].mean()
    for a in (1.0, 1.5, 2.0):
        sg = x[x.z <= -a]
        e3 = (sg.fut3h - sg.lp).dropna(); ea = (sg.fut_all - sg.lp).dropna()
        # what the market maker would capture selling at fair*10^(+0.5 sigma) is not observable; report edge
        rows.append(dict(model=short, a=a, n_sig=len(sg), keys=sg.key.nunique(),
                         top_key_share=(sg.key.value_counts().iloc[0] / len(sg)) if len(sg) else np.nan,
                         first6h_share=(sg.t < T_START + 0.25).mean(),
                         edge3h_med=e3.median(), edge3h_pos=(e3 > 0).mean(), n3h=len(e3),
                         edge_all_med=ea.median(), edge_all_pos=(ea > 0).mean(),
                         false_lt_m0_1=(ea < -0.1).mean(),
                         sold_rate=sg.sold[sg.resolved].mean(), base_sold=base_sold))
    # equal-count comparison: the 300 most negative z
    sg = x.nsmallest(300, 'z'); ea = (sg.fut_all - sg.lp).dropna()
    rows.append(dict(model=short, a='top300', n_sig=300, keys=sg.key.nunique(),
                     top_key_share=sg.key.value_counts().iloc[0] / 300, first6h_share=(sg.t < T_START + 0.25).mean(),
                     edge_all_med=ea.median(), edge_all_pos=(ea > 0).mean(), false_lt_m0_1=(ea < -0.1).mean(),
                     sold_rate=sg.sold[sg.resolved].mean(), base_sold=base_sold))
R = pd.DataFrame(rows)
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)
print(f'asks considered: {len(q):,} new/repriced readings, resolved {q.resolved.mean():.2f}, base sold rate {q.sold[q.resolved].mean():.3f}')
print(R.round(3).to_string(index=False))
R.to_csv(os.path.join(J, 'signals.csv'), index=False)

# rank skill: Spearman of z vs edge_all (higher z should mean lower edge) and AUC of z for 'sold'
from scipy.stats import spearmanr, rankdata
sk = []
for short, x in allz.items():
    y = x.dropna(subset=['fut_all'])
    rho = spearmanr(y.z, y.fut_all - y.lp).correlation
    r = x[x.resolved]
    rk = rankdata(-r.z.values); n1 = r.sold.sum(); n0 = len(r) - n1
    auc = (rk[r.sold.values].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)
    sk.append(dict(model=short, n=len(x), spearman_z_edge=rho, auc_sold=auc,
                   share_z_le_m1=(x.z <= -1).mean(), share_z_le_m2=(x.z <= -2).mean()))
SK = pd.DataFrame(sk); print(SK.round(4).to_string(index=False)); SK.to_csv(os.path.join(J, 'signal_skill.csv'), index=False)
