from common import *
import buy_rule
FAIRS=[2000,5000,10000,20000,50000,100000,250000,500000,1000000]
def maxp(F,kind,MU,k,hNX=8.14,hS=6.69,L=3):
    A=MU*(hNX+L/2) if kind=='NX' else MU*hS
    lim=min((0.97*buy_rule.store_price(F,0.94)-A)/(1+k),0.75*F)
    return lim if lim>0 else None
def cell(F,kind,MU,k,**kw):
    v=maxp(F,kind,MU,k,**kw)
    if v is None: return 'never'
    c='c' if abs(v-0.75*F)<1e-6 else ''
    return f'{v/F:.2f}{c} ({int(v):,})'
print('| case | '+' | '.join(f'{F//1000}k' if F<1e6 else '1M' for F in FAIRS)+' |'); print('|'+'---|'*10)
for lab,MU,k in [('one store, 2 accounts (MU 600, k 0.15)',600,0.15),('one store, 2 accounts + extra scraper (MU 500, k 0.25)',500,0.25),
                 ('both stores open, 36 slots, 2 accounts (MU 300, k 0.20)',300,0.20),('both stores open, 36 slots, + extra scraper (MU 500, k 0.25)',500,0.25)]:
    for kind in ['scroll','NX']:
        print(f'| {kind}, {lab} | '+' | '.join(cell(F,kind,MU,k) for F in FAIRS)+' |')
print('weekend speeds (hNX 2.02, hS 3.60):')
for lab,MU,k in [('2 accounts',600,0.15),('+ extra',500,0.25)]:
    for kind in ['scroll','NX']:
        print(f'| {kind}, {lab}, weekend | '+' | '.join(cell(F,kind,MU,k,hNX=2.02,hS=3.60) for F in FAIRS)+' |')
