# Yield per room visit vs hours since the room was last visited (traded set, r<=0.75, n_sales>=10): how much a 2nd scraper adds
from common import *
x=pd.read_pickle(f'{HERE}/flow_traded.pkl'); cr=crawls()
cr['day']=cr.a.dt.tz_convert('America/Denver').dt.strftime('%m-%d')
crd=cr[cr.day.isin(['10-11','10-12','10-13'])].copy()
crd['gb']=pd.cut(crd.gap_h,[0,0.5,1,1.5,2,3,4,6,48])
q=x[(x.r<=0.75)]
c=q.groupby('crawl_id').size()
crd['yield']=crd.id.map(c).fillna(0)
crd['cost']=crd.id.map(q.assign(c=q.price_each*q.qty_items).groupby('crawl_id').c.sum()).fillna(0)
g=crd.groupby('gb',observed=True).agg(visits=('id','size'),deals=('yield','sum'),cost=('cost','sum'))
g['per_visit']=g.deals/g.visits; g['cost_per_visit']=g.cost/g.visits
print(g.round(3))
print('all visits mean yield %.3f, cost %.0f; visits/scraper-h ~ %.1f' % (crd['yield'].mean(), crd.cost.mean(), len(crd)/94.9))
print('gap distribution (h):', crd.gap_h.describe().round(2).to_dict())
# fit: yield(gap) = Y*(1-exp(-gap/tau)) on visits with gap known
from scipy.optimize import curve_fit
z=crd[crd.gap_h.notna()&(crd.gap_h<24)]
f=lambda gp,Y,tau: Y*(1-np.exp(-gp/tau))
(Y,tau),_=curve_fit(f,z.gap_h.values,z['yield'].values,p0=[0.2,1.5])
print('fit Y=%.3f per visit at saturation, tau=%.2f h' % (Y,tau))
rooms=198; vph=len(crd)/94.9
for n in (1,2,3):
    gap=rooms/(vph*n)
    print(n,'scrapers: gap %.2f h, deals/h total %.2f, relative to 1 scraper %.2f' % (gap, n*vph*f(gap,Y,tau), n*f(gap,Y,tau)/f(rooms/vph,Y,tau)))
json.dump({'Y':Y,'tau':tau,'vph':vph,'mean_yield':crd['yield'].mean()}, open(f'{HERE}/s5_cover.json','w'))
