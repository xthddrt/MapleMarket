import pandas as pd, numpy as np, sys
D=sys.argv[1]
d=pd.read_pickle(f'{D}/deals_mapped.pkl'); cr=pd.read_pickle(f'{D}/crawls.pkl')
d['day']=d.ts.dt.tz_convert('America/Denver').dt.strftime('%m-%d')
cr['day']=cr.a.dt.tz_convert('America/Denver').dt.strftime('%m-%d')
# active scraper-hours per day (sum over machines)
def active_hours(g):
    t=np.sort(np.concatenate([g.a.values, g.b.dropna().values]))
    dd=np.diff(t).astype('timedelta64[s]').astype(float); return dd[dd<=600].sum()/3600
ah=cr.groupby(['day','machine'])[['a','b']].apply(active_hours).unstack(fill_value=0)
ah['total']=ah.sum(1)
vis=cr.groupby('day').size()
# wall-clock hours with at least one scraper active
def wall(g):
    t=g.a.sort_values().values; dd=np.diff(t).astype('timedelta64[s]').astype(float); return dd[dd<=600].sum()/3600
wh=cr.groupby('day')[['a']].apply(lambda g: wall(g))
agg=d.groupby('day').agg(all_deals=('t','size'), elig=('elig','sum'), q500=('q500','sum'), q1000=('q1000','sum'),
    q500_sc=('q500', lambda s: (s & (d.loc[s.index,'grp']=='stat scroll')).sum()), q500_nx=('q500', lambda s: (s & (d.loc[s.index,'grp']=='NX')).sum()),
    cost500=('cost500','sum'), cost1000=('cost1000','sum'))
agg=agg.join(vis.rename('room_visits')).join(ah['total'].rename('scraper_h')).join(wh.rename('wall_h'))
agg['q500_per_visit']=agg.q500/agg.room_visits
agg['q500_per_scraper_h']=agg.q500/agg.scraper_h
agg['cost500_per_scraper_h']=agg.cost500/agg.scraper_h
print(agg.round(3).to_string())
dense=d.day.isin(['10-11','10-12','10-13'])
A=agg.loc[['10-11','10-12','10-13']]
print('\nOct 11-13 totals:', A[['all_deals','elig','q500','q1000','q500_sc','q500_nx','cost500','cost1000','room_visits','scraper_h','wall_h']].sum().round(1).to_dict())
S=A.sum()
print('per room visit: q500 %.4f  q1000 %.4f ; per scraper-hour q500 %.2f q1000 %.2f ; cost500/scraper-h %.0f cost1000/scraper-h %.0f' % (S.q500/S.room_visits, S.q1000/S.room_visits, S.q500/S.scraper_h, S.q1000/S.scraper_h, S.cost500/S.scraper_h, S.cost1000/S.scraper_h))
print('per wall-clock hour (all scrapers together): q500 %.2f, cost500 %.0f, q1000 %.2f, cost1000 %.0f, all deals %.1f, eligible %.1f' % (S.q500/S.wall_h, S.cost500/S.wall_h, S.q1000/S.wall_h, S.cost1000/S.wall_h, S.all_deals/S.wall_h, S.elig/S.wall_h))
# by machine
x=d[dense]
crd=cr[cr.day.isin(['10-11','10-12','10-13'])]
mv=crd.groupby('machine').size()
mh=crd.groupby('machine')[['a','b']].apply(active_hours)
mq=x.groupby('machine').agg(q500=('q500','sum'),q1000=('q1000','sum'),cost500=('cost500','sum'),cost1000=('cost1000','sum'),elig=('elig','sum'))
mq=mq.join(mv.rename('visits')).join(mh.rename('hours'))
mq['q500_per_h']=mq.q500/mq.hours; mq['cost500_per_h']=mq.cost500/mq.hours; mq['q1000_per_h']=mq.q1000/mq.hours; mq['cost1000_per_h']=mq.cost1000/mq.hours
print(mq.round(2))
# group/tier breakdown per scraper hour
H=S.scraper_h
t=x.groupby(['grp','tier'],observed=True).agg(q500=('q500','sum'),cost500=('cost500','sum'),q1000=('q1000','sum'),cost1000=('cost1000','sum'),elig=('elig','sum'),all=('t','size'))
t['q500_per_scraper_h']=t.q500/H; t['cost500_per_scraper_h']=t.cost500/H; t['q1000_per_scraper_h']=t.q1000/H; t['cost1000_per_scraper_h']=t.cost1000/H
print(t.round(2))
# yield per visit vs gap since previous visit
x2=x.copy()
crd=crd.copy(); crd['gb']=pd.cut(crd.gap_h,[0,0.5,1,2,3,4,6,12,48])
x2=x2.merge(crd[['id','gb']],left_on='crawl_id',right_on='id',how='left')
g=crd.groupby('gb',observed=True).size().rename('visits').to_frame()
g['elig']=x2.groupby('gb',observed=True).elig.sum(); g['q1000']=x2.groupby('gb',observed=True).q1000.sum(); g['all']=x2.groupby('gb',observed=True).size()
g['all_per_visit']=g['all']/g.visits; g['elig_per_visit']=g.elig/g.visits; g['q1000_per_visit']=g.q1000/g.visits
print(g.round(3))
