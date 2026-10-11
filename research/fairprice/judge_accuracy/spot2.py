import sys, numpy as np
H='/Users/sallyliu/MapleMarket/research/fairprice/harness'; sys.path.insert(0,H)
sys.path.insert(0,'/Users/sallyliu/MapleMarket/research/fairprice/candidates/censored_quotes')
from data import load_events,T_START,T_END,T_CUTOFF
import evaluate
from variants import CQ_OutcomesBookMix
ev=load_events(); Q=evaluate.build_queries(ev); f=CQ_OutcomesBookMix(); f.fit(ev.truncate(T_CUTOFF),T_CUTOFF); f.prepare(ev)
elig=Q['sales'].key.unique()
q=ev.quotes[ev.quotes.key.isin(elig)&ev.quotes.valid_until.between(T_START,T_END-1e-4)]
eps=0.05/86400; ch=0; n=0; mags=[]
for _,r in q.sample(300,random_state=1).iterrows():
    a=f.predict(r.key,np.array([r.valid_until-eps,r.valid_until+eps]))
    d=abs(a[0][1]-a[0][0]); n+=1; ch+=d>1e-12; mags.append(d)
print('vu instants where fair changes across vu:',ch,'/',n,'median change',np.median(mags),'max',np.max(mags))
