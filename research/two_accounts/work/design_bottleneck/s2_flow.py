# Deal flow of the TRADED set (n_sales>=10) per scraper-hour, Oct 11-13 MT, by kind and price/fair band; and by #scrapers
from common import *
import buy_rule
d=deals(True); cr=crawls()
d['day']=d.ts.dt.tz_convert('America/Denver').dt.strftime('%m-%d')
cr['day']=cr.a.dt.tz_convert('America/Denver').dt.strftime('%m-%d')
DAYS=['10-11','10-12','10-13']
def active_hours(g):
    t=np.sort(np.concatenate([g.a.values, g.b.dropna().values]))
    dd=np.diff(t).astype('timedelta64[s]').astype(float); return dd[dd<=600].sum()/3600
crd=cr[cr.day.isin(DAYS)]
SH=crd.groupby('machine')[['a','b']].apply(active_hours)
H=SH.sum(); print('scraper-hours by machine', SH.round(1).to_dict(), 'total', round(H,1))
x=d[d.day.isin(DAYS)&(d.n_sales>=10)].copy()
x['cost']=x.price_each*x.qty_items
x['m_unit']=[ (0.97*buy_rule.store_price(f,0.94)-p) for f,p in zip(x.fair,x.price_each)]
x['roi']=x.m_unit/x.price_each
x['band']=pd.cut(x.r,[0,0.5,0.6,0.65,0.7,0.75,0.8])
t=x.groupby(['grp','band'],observed=True).agg(n=('t','size'),units=('qty_items','sum'),cost=('cost','sum'),
    margin=('m_unit', lambda s:(s*x.loc[s.index,'qty_items']).sum()), med_fair=('fair','median'))
for c in ['n','units','cost','margin']: t[c+'_per_sh']=t[c]/H
print(t.round(2).to_string())
x.to_pickle(f'{HERE}/flow_traded.pkl')
json.dump({'scraper_hours':H,'by_machine':SH.to_dict()}, open(f'{HERE}/s2_hours.json','w'))
# old (all NX / buy scrolls as phase 1) for comparison
o=deals(False); o['day']=o.ts.dt.tz_convert('America/Denver').dt.strftime('%m-%d')
o=o[o.day.isin(DAYS)&o.elig]
print('phase1 eligible set: per scraper-hour scrolls %.2f NX %.2f' % ((o.grp=='stat scroll').sum()/H, (o.grp=='NX').sum()/H))
print('traded set: per scraper-hour scrolls %.2f NX %.2f' % ((x.grp=='stat scroll').sum()/H, (x.grp=='NX').sum()/H))
# qty distribution of scroll deals
sc=x[x.grp=='stat scroll']; print('scroll qty dist', sc.qty_items.describe().round(2).to_dict(), 'share qty1', (sc.qty_items==1).mean())
