"""Are 'deals' double counted (one real listing seen as two lineages, e.g. by two PCs)? Same item, price, qty, channel,
room within 12 h. Also deals created by fair moving (listing first read above 0.80 fair, later below)."""
from common import *
sc, nx, unt, lab = traded()
dm = pd.read_pickle(W + '/ops_measure/deals_mapped.pkl')
d = dm[(dm.ts >= pd.Timestamp('2026-10-10T06:00Z')) & dm.key.isin(sc | nx) & (dm.n_sales >= 10)].sort_values('t').copy()
print('traded deals >=10 sales from 10-10 06Z:', len(d))
d['grpkey'] = d.key + '|' + d.price_each.astype(str) + '|' + d.qty_items.astype(str) + '|' + d.channel.astype(str) + '|' + d.room.astype(str)
d['prev_t'] = d.groupby('grpkey').t.shift()
dup = (d.t - d.prev_t) * 24 < 12
print('repeat of same item/price/qty/channel/room within 12 h:', int(dup.sum()), f'({dup.mean():.1%})')
x = d[dup]
print(' machine of repeat vs first:'); 
d['prev_m'] = d.groupby('grpkey').machine.shift()
print(pd.crosstab(d[dup].prev_m.fillna('?'), d[dup].machine.fillna('?')))
print(' hours between:', ((x.t - x.prev_t) * 24).describe().round(2).to_dict())
d[['grpkey', 't', 'prev_t', 'machine']].to_pickle('v3_d.pkl')
