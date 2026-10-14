import sqlite3, pandas as pd, numpy as np, sys
D=sys.argv[1]
c=sqlite3.connect('file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro',uri=True)
cr=pd.read_sql("select c.*, o.machine from crawls c left join origin o on o.tbl='crawls' and o.central_id=c.id",c)
print('crawls', len(cr), cr.machine.value_counts(dropna=False).to_dict())
def ts(s): return pd.to_datetime(s, utc=True, format='mixed')
cr['a']=ts(cr.started_at); cr['b']=ts(cr.finished_at)
cr['dur_s']=(cr.b-cr.a).dt.total_seconds()
print(cr.dur_s.describe())
cr=cr.sort_values('a').reset_index(drop=True)
cr['key']=cr.channel.astype(str)+'-'+cr.room.astype(str)
cr['prev_a']=cr.groupby('key').a.shift(1)
cr['gap_h']=(cr.a-cr.prev_a).dt.total_seconds()/3600
cr['day']=cr.a.dt.tz_convert('America/Denver').dt.strftime('%m-%d')
print(cr.groupby(['day','machine']).size().unstack(fill_value=0))
# active hours per machine per day: minutes with a crawl in progress or within 10 min gap
def active_hours(g):
    t=np.sort(np.concatenate([g.a.values, g.b.dropna().values]))
    if len(t)<2: return 0.0
    d=np.diff(t).astype('timedelta64[s]').astype(float)
    return d[d<=600].sum()/3600
ah=cr.groupby(['day','machine']).apply(active_hours).unstack(fill_value=0)
print('active hours'); print(ah.round(1))
vis=cr.groupby(['day','machine']).size().unstack(fill_value=0)
print('rooms per active hour'); print((vis/ah).round(1))
print('distinct rooms', cr.key.nunique())
# revisit gaps since Oct 11 by number of machines active
cr['hour']=cr.a.dt.floor('h')
nm=cr.groupby('hour').machine.nunique()
cr['n_machines']=cr.hour.map(nm)
print('median revisit gap (h) by #machines active that hour'); print(cr[cr.a>='2026-10-10T12:00Z'].groupby('n_machines').gap_h.describe()[['count','25%','50%','75%']])
cr.to_pickle(f'{D}/crawls.pkl')
