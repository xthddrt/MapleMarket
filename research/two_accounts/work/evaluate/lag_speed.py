"""What a live PC could know about sale speed: at each clock hour H, the mesos_filter estimator on traded readings
whose next look was before H and that were taken in the 24 h before H (x1.2). Writes lag_speed.pkl {hour: (h_nx, h_sc1)}."""
import sys, os; sys.dont_write_bytecode = True
import numpy as np, pandas as pd
from prep import est, physics, jd2ts, O, T0
E = os.path.dirname(os.path.abspath(__file__))
P = pd.read_pickle(E + '/prep.pkl')
sc, nx = set(P['traded']['sc']), set(P['traded']['nx'])
rd = pd.read_pickle(O + 'readings.pkl'); rd = rd[rd.key.isin(sc | nx)].copy()
gap = np.where(rd.outcome == 'sold', 2 * rd.hours, rd.hours)
rd['ts'] = jd2ts(rd.t.values); rd['tn'] = rd.ts + pd.to_timedelta(gap, unit='h')
hrs = P['hours'].index
out = {}
for H in hrs:
    he = H + pd.Timedelta('1h')    # decisions during hour H use data up to its end (close enough)
    # (too few readings at the very start of 10-10: the pooled value, i.e. no speed information, until 500 near-fair
    #  NX readings and every stack bucket exist in the last 24 h)
    w = rd[(rd.ts > he - pd.Timedelta('24h')) & (rd.tn <= he)]
    p = None
    try:
        with np.errstate(all='ignore'):
            o = est(w)
        if o['n_piece'] >= 500 and min(o['n_stack_buckets']) >= 5:
            p = physics(o)
    except Exception:
        pass
    if p is None:
        p = P['phys']['pooled']; ok = 0
    else:
        ok = 1
    out[H] = (p['h_piece'], p['h_sc1'], len(w), ok)
s = pd.DataFrame(out, index=['h_nx', 'h_sc1', 'n', 'measured']).T
print(s.iloc[::6].round(2).to_string())
print('segment A mean', s.loc[s.index < '2026-10-12T04:00Z', ['h_nx', 'h_sc1']].mean().round(2).to_dict(),
      'B mean', s.loc[s.index >= '2026-10-12T04:00Z', ['h_nx', 'h_sc1']].mean().round(2).to_dict())
pd.to_pickle(s, E + '/lag_speed.pkl')
