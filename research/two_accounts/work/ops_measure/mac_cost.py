import pandas as pd, sys
D=sys.argv[1]
o=pd.read_pickle(f'{D}/mac_orders.pkl')
o['tl']=o.t.dt.tz_convert('America/Denver').dt.tz_localize(None)
for lo,hi,h in [('2026-10-11 22:00','2026-10-12 00:00',2.0),('2026-10-12 00:00','2026-10-13 00:00',10.7),('2026-10-13 00:00','2026-10-14 00:00',14.9),('2026-10-12 16:00','2026-10-14 00:00',19.0)]:
    x=o[(o.tl>=lo)&(o.tl<hi)]
    print(f'{lo}..{hi}: orders {len(x)} ({len(x)/h:.2f}/h), NX {x.nx.sum()}, cost {x.cost.sum():,.0f} ({x.cost.sum()/h:,.0f}/h), exp profit {x.expected_profit.sum():,.0f} ({x.expected_profit.sum()/h:,.0f}/h), mean cost {x.cost.mean():,.0f}, median {x.cost.median():,.0f}')
x=o[o.tl>='2026-10-13']
print(x.groupby(x.tl.dt.floor('h')).size().to_string())
print('item mix 10-13:', x.item_name.value_counts().head(15).to_dict())
