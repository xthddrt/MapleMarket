"""How many deals back the NX side of P2; NX label coverage; scroll offers over 9 units; deals by period."""
from common import *
sc, nx, unt, lab = traded()
d = pd.read_pickle('v4_deals.pkl')
d['seg'] = np.where(d.ts < pd.Timestamp('2026-10-12T04:00Z'), 'A', 'B')
print(pd.crosstab([d.kind, d.seg], d.p2, margins=True).to_string())
print('P2 (k .242):', d.groupby('kind').p2mac.sum().to_dict())
n = d[d.kind == 'nx']
n['labelled'] = n.key.isin(lab.keys())
print('NX deals whose item has a tradable label (read):', int(n.labelled.sum()), 'of', len(n), '; P2 NX deals labelled:', int(n[n.p2].labelled.sum()), 'of', int(n.p2.sum()))
lab_items = {k for k in lab}
dm = pd.read_pickle(W + '/ops_measure/deals_mapped.pkl'); dm = dm[(dm.ts >= pd.Timestamp('2026-10-10T06:00Z')) & (dm.n_sales >= 10) & (dm.grp == 'NX')]
lab_dealt = dm[dm.key.isin(lab_items)]
print('NX deals (buy list, incl. untradable) of labelled items:', len(lab_dealt), '; of those untradable:', int(lab_dealt.key.isin(unt).sum()),
      f"({lab_dealt.key.isin(unt).mean():.1%}); labelled items with deals: {lab_dealt.key.nunique()}, untradable among them: {lab_dealt[lab_dealt.key.isin(unt)].key.nunique()}")
s = d[d.kind == 'scroll']
print('scroll offers by units:', s.qty_items.value_counts().sort_index().to_dict())
print('P2 scroll offers > 9 units:', int(((s.qty_items > 9) & s.p2).sum()), 'units', int(s[(s.qty_items > 9) & s.p2].qty_items.sum()), 'of', int(s[s.p2].qty_items.sum()))
print('P2 deals: median r', d[d.p2].groupby('kind').r.median().round(3).to_dict(), 'cost', d[d.p2].assign(c=lambda x: x.price_each * x.qty_items).groupby('kind').c.sum().round(-3).to_dict())
