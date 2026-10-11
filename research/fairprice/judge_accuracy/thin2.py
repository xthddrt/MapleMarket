import numpy as np, pandas as pd
from thin_all import st
t=pd.read_pickle('thin_preds.pkl'); t=t[~t.fat_finger]
def show(d,names,lab):
    ok=np.all([np.isfinite(d['f_'+n]) for n in names],axis=0); c=d[ok]
    print(lab,len(c),'sales',c.key.nunique(),'keys')
    for n in names: print('  ',n,{k:round(v,3) for k,v in st(c,n).items()})
show(t[t.n_known==0],['KAL','HIER'],'n_known=0')
z=t[t.n_known==0]; print('  zero-sale by segment, HIER finite share', z.groupby('segment').f_HIER.apply(lambda x: np.isfinite(x).mean()).round(2).to_dict(), 'KAL', z.groupby('segment').f_KAL.apply(lambda x: np.isfinite(x).mean()).round(2).to_dict())
show(t[t.n_known.between(1,4)],['B2','EWMA','KAL','HIER','KS'],'n_known 1-4 (no CQ)')
show(t[t.n_known.between(1,2)],['B2','EWMA','KAL','HIER','KS'],'n_known 1-2')
e=t[(t.segment=='Equip')&t.n_known.between(0,9)]
show(e,['KAL','HIER'],'Equip thin incl 0')
show(e[e.n_known.between(1,9)],['B2','EWMA','KAL','HIER','KS'],'Equip thin 1-9 no CQ')
