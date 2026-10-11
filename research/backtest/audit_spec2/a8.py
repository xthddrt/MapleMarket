import sys, numpy as np, pandas as pd
sys.path.insert(0,'/Users/sallyliu/MapleMarket/research/backtest')
import engine
d = engine.load_data(); ev = d['ev']; s = d['sales']
vh = ev.valid_until_hard.fillna(np.inf).values; vq = ev.valid_until.fillna(np.inf).values
diff = (vh - vq)*1440
later = diff > 1e-6
print('hard later than v1:', int(later.sum()), 'max min', np.nanmax(np.where(np.isfinite(diff), diff, np.nan)), 'outcomes', ev.outcome[later].value_counts().to_dict())
print('hard finite, v1 inf:', int((np.isfinite(vh) & ~np.isfinite(vq)).sum()), ev.outcome[np.isfinite(vh) & ~np.isfinite(vq)].value_counts().to_dict())
print('hard inf, v1 finite:', int((~np.isfinite(vh) & np.isfinite(vq)).sum()))
earlier = diff < -1e-6
print('hard earlier:', int(earlier.sum()), 'median h', np.median(-diff[earlier & np.isfinite(diff)])/60, ev.outcome[earlier].value_counts().head(8).to_dict())
# readings with hard < next_t where next is same session and same room (i.e. seller seen elsewhere in between?)
same = (ev.next_same_session==1) & (ev.next_moved==0)
e2 = earlier & same.values
print('earlier while next look is same session same room:', int(e2.sum()))
# K rule: candidate instants where clean count < 10 <= all-sales count
su = s[s.universe.notna()]
tc = {k: np.sort(g.t_seen.values) for k, g in su[~su.fat_finger].groupby('key')}
ta = {k: np.sort(g.t_seen.values) for k, g in su.groupby('key')}
flip = []
for k, kd in d['keys'].items():
    for t, obs in kd.cand:
        nc = np.searchsorted(tc.get(k, np.array([])), t); na = np.searchsorted(ta.get(k, np.array([])), t)
        if nc < 10 <= na: flip.append((k, t))
print('K flips (clean<10<=all):', len(flip), 'keys', len({k for k,_ in flip}))
