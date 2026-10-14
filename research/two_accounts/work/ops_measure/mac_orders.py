import json, pandas as pd, numpy as np, sqlite3
R='/Users/sallyliu/MapleMarket'
o=[json.loads(l) for l in open(f'{R}/logs/orders.jsonl')]
rows=[]
for x in o:
    s=x['sent']; s['ids']=x.get('ids'); s['logged_at']=x['logged_at']; rows.append(s)
o=pd.DataFrame(rows)
o['t']=pd.to_datetime(o.seen_at.str.slice(0,19)+'-06:00', utc=True)
print('orders sent by mac:', len(o), o.t.min(), o.t.max())
print('dupes (seller,slot,item,price):', o.duplicated(['seller','slot','item_id','price']).sum())
o['cost']=o.price*o.units
o['nx']=o.item_id<2000000
print(o.groupby('nx').agg(n=('cost','size'),cost=('cost','sum'),profit=('expected_profit','sum'),units=('units','sum')))
o['day']=o.t.dt.tz_convert('America/Denver').dt.strftime('%m-%d %H')
print(o.groupby(o.t.dt.tz_convert('America/Denver').dt.strftime('%m-%d')).agg(n=('cost','size'),cost=('cost','sum'),profit=('expected_profit','sum')))
o.to_pickle('%s/mac_orders.pkl'%__import__('sys').argv[1])
w=[json.loads(l) for l in open(f'{R}/logs/would_buy.jsonl')]
w=pd.DataFrame(w)
w['t']=pd.to_datetime(w['at'],utc=True)
print('would_buy', len(w), 'rule col counts', w['rule'].value_counts(dropna=False).to_dict())
print(w.groupby([w.t.dt.tz_convert('America/Denver').dt.strftime('%m-%d'), w['rule'].fillna('none')]).size())
print('kinds in rule=mesos', w[w.rule=='mesos'].kind.value_counts().to_dict())
print('skipped values', w.skipped.value_counts(dropna=False).head(10).to_dict())
print('rule_M values', w.rule_M.value_counts().to_dict())
w.to_pickle('%s/would_buy.pkl'%__import__('sys').argv[1])
