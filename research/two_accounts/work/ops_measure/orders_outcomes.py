import sqlite3, pandas as pd, numpy as np, sys
D=sys.argv[1]
c=sqlite3.connect('file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro',uri=True)
b=pd.read_sql('select * from buy_orders',c)
b['created']=pd.to_datetime(b.created_at,utc=True)
b['seen']=pd.to_datetime(b.seen_at.str.slice(0,19)+b.seen_at.str.slice(-6),utc=True,errors='coerce')
b['claimed']=pd.to_datetime(b.claimed_at,utc=True)
b['done']=pd.to_datetime(b.done_at,utc=True)
b['wait_min']=(b.claimed-b.seen).dt.total_seconds()/60
b['trip_s']=(b.done-b.claimed).dt.total_seconds()
r=b.result.fillna('')
b['cat']=np.select([r.str.startswith('bought'), r.str.startswith('not seen'), r.str.contains("row isn't the offer"), r.str.contains("can't afford"),
  r.str.startswith('skipped'), r.str.startswith('failed'), r.str.startswith('cancelled')],
  ['bought','not_seen','row_changed','cant_afford','skipped_stale','failed_entry','cancelled'],'other')
b['cost']=b.price*b.units
b['nx']=b.item_id<2000000
print(b.cat.value_counts())
print(b[b.cat=='other'][['id','result']].to_string())
x=b[b.cat.isin(['bought','not_seen','row_changed'])]
print('\narrived & looked:', len(x), x.cat.value_counts().to_dict())
print(x.groupby('cat').wait_min.describe())
print(x.groupby('cat').trip_s.describe())
print(b[b.cat=='skipped_stale'].wait_min.describe())
for _,z in b[b.cat.isin(['not_seen','row_changed','failed_entry','other'])].iterrows():
    print(z.id, z.machine, z.claimed_by, z.seen_at, f'{z.wait_min:.1f}min', z.item_name, z.price, '|', z.result[:150])
b.to_pickle(f'{D}/buy_orders.pkl')
# bought results: units bought vs ordered
bb=b[b.cat=='bought']
bb_units=bb.result.str.extract(r'bought (\d+) at (\d+)').astype(float)
print('bought: units ordered', bb.units.sum(), 'units bought', bb_units[0].sum(), 'price mismatches', (bb_units[1]!=bb.price).sum())
print('bought by machine/claimer', bb.groupby(['machine','claimed_by']).size().to_dict())
print('bought wait min quantiles', bb.wait_min.quantile([.1,.25,.5,.75,.9]).round(2).to_dict())
