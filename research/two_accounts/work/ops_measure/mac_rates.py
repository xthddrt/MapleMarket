import pandas as pd, numpy as np, sys
D=sys.argv[1]
e=pd.read_pickle(f'{D}/mac_log_events.pkl').sort_values('t').reset_index(drop=True)
act=e[e.k.isin(['shop','room','done'])].t.sort_values().values
# active segments: gaps < 10 min
gaps=np.diff(act).astype('timedelta64[s]').astype(float)
seg_start=[act[0]]; seg_end=[]
for i,g in enumerate(gaps):
    if g>600: seg_end.append(act[i]); seg_start.append(act[i+1])
seg_end.append(act[-1])
segs=pd.DataFrame({'a':seg_start,'b':seg_end}); segs['h']=(segs.b-segs.a).dt.total_seconds()/3600
# stale minutes: each stale alert/stale2 event marks the surrounding 5 minutes... better: mark minutes with stale events
st=e[e.k.isin(['stale','stale2'])].t
stale_min=set(st.dt.floor('min'))
# active minutes
am=set()
for a,b in zip(segs.a,segs.b):
    for m in pd.date_range(pd.Timestamp(a).floor('min'), pd.Timestamp(b).floor('min'), freq='min'): am.add(m)
# stale: a minute is stale if within a run of stale events (gap<=6 min between consecutive stale events)
stv=st.sort_values().values
stale_set=set()
for i in range(len(stv)):
    stale_set.add(pd.Timestamp(stv[i]).floor('min'))
    if i+1<len(stv) and (stv[i+1]-stv[i]).astype('timedelta64[s]').astype(float)<=900:
        for m in pd.date_range(pd.Timestamp(stv[i]).floor('min'), pd.Timestamp(stv[i+1]).floor('min'), freq='min'): stale_set.add(m)
o=e[e.k=='order']
def summarize(lo,hi,label):
    A=[m for m in am if lo<=m<hi]; S=[m for m in A if m in stale_set]
    n=((o.t>=lo)&(o.t<hi)).sum()
    fresh_h=(len(A)-len(S))/60
    print(f'{label}: active {len(A)/60:.1f} h, stale-feed {len(S)/60:.1f} h, fresh {fresh_h:.1f} h, orders {n}, per fresh h {n/max(fresh_h,1e-9):.2f}')
    return len(A)/60, fresh_h, n
summarize(pd.Timestamp('2026-10-11 22:00'), pd.Timestamp('2026-10-15'), 'since orders began (Oct11 22:00 MT)')
for d0,d1 in [('2026-10-11 22:00','2026-10-12 00:00'),('2026-10-12 00:00','2026-10-13 00:00'),('2026-10-13 00:00','2026-10-14 00:00')]:
    summarize(pd.Timestamp(d0),pd.Timestamp(d1),d0[:10])
summarize(pd.Timestamp('2026-10-12 16:00'), pd.Timestamp('2026-10-15'), 'since Oct12 16:00 (STACK_HELD era approx)')
print(segs[segs.h>0.2].assign(a=lambda x:x.a.dt.strftime('%m-%d %H:%M'),b=lambda x:x.b.dt.strftime('%m-%d %H:%M')).to_string())
# room visits per active hour
rooms=e[e.k=='room']
print('room visits', len(rooms), 'active h', len(am)/60, 'rooms/h', len(rooms)/(len(am)/60))
