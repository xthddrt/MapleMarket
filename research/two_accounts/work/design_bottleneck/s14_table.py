from common import *
import buy_rule
FAIRS=[2000,5000,10000,20000,50000,100000,250000,500000,1000000]
def maxp(F,kind,MU,k,hNX=8.14,h1=6.69,e=0.30,L=3,q=1):
    sp=buy_rule.store_price(F,0.94); sh=(hNX+L/2) if kind=='NX' else (h1*q**e+L/2)
    A=MU*sh/q
    lim=(0.97*sp-A)/(1+k)
    lim=min(lim,0.75*F)
    return lim if lim>0 else None
def row(label,kind,MU,k,**kw):
    cells=[]
    for F in FAIRS:
        v=maxp(F,kind,MU,k,**kw)
        cells.append('never' if v is None else (f'{v/F:.2f}c' if abs(v-0.75*F)<1e-6 else f'{v/F:.2f}'))
    return f'| {label} | '+' | '.join(cells)+' |'
hdr='| case | '+' | '.join(f'{F//1000}k' if F<1e6 else '1M' for F in FAIRS)+' |\n|'+'---|'*(len(FAIRS)+1)
print(hdr)
for setup,MU,k in [('2 accounts',700,0.10),('2 accounts + extra scraper',700,0.20)]:
    print(row(f'NX, {setup}','NX',MU,k)); print(row(f'Scroll x1, {setup}','scroll',MU,k)); print(row(f'Scroll offer of 3, {setup}','scroll',MU,k,q=3))
for setup,MU,k in [('36 slots, 2 accounts',300,0.20),('36 slots, + extra scraper',300,0.25)]:
    print(row(f'NX, {setup}','NX',MU,k)); print(row(f'Scroll x1, {setup}','scroll',MU,k))
# mesos version for one-store
print()
for setup,MU,k in [('2 accounts',700,0.10),('+ extra scraper',700,0.20)]:
    for kind in ['NX','scroll']:
        print(kind,setup,[ (F, None if maxp(F,kind,MU,k) is None else int(maxp(F,kind,MU,k))) for F in FAIRS])
# current rule, same fairs, live feed params, M=1M and 500k
mf=feed_params()
def cur(F,kind,M):
    lo,hi=1,F
    if buy_rule.units_trigger(mf,kind=='scroll',1,F,lo,M)==0: return None
    for _ in range(60):
        mid=(lo+hi)/2
        if buy_rule.units_trigger(mf,kind=='scroll',1,F,mid,M)>0: lo=mid
        else: hi=mid
    return lo
for M in [5e5,1e6]:
    for kind in ['NX','scroll']:
        print('current',kind,M,['never' if cur(F,kind,M) is None else round(cur(F,kind,M)/F,3) for F in FAIRS])
