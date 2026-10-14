import sys; sys.path.insert(0, __import__('os').path.dirname(__file__))
from common import *
sc, nx = traded()
rd = pd.read_pickle(O + 'readings.pkl'); rd = rd[rd.key.isin(sc | nx) & (rd.r >= 0.85) & (rd.r <= 1.15)]
d = pd.read_pickle(O + 'deals.pkl'); d = d[d.key.isin(sc | nx) & (d.n_sales >= 10) & (d.t >= 2461323.75)]
for kind, ks in (('nx', nx), ('scroll', sc)):
    x = rd[rd.key.isin(ks) & (rd.qty_items == 1)]
    g = x.groupby('key').agg(p=('purchase', 'sum'), h=('hours', 'sum'), n=('purchase', 'size'))
    pooled = g.p.sum() / g.h.sum()
    dc = d[d.key.isin(ks)].key.value_counts()
    gg = g.join(dc.rename('deals'), how='inner')
    gg = gg[gg.h > 5]
    dw = np.average(gg.p / gg.h, weights=gg.deals)
    # deal-weighted with shrinkage toward pooled (k=10 purchases)
    shr = (gg.p + 3) / (gg.h + 3 / pooled)
    print(kind, 'single-unit listings near fair: pooled rate/h', round(pooled, 4), 'deal-weighted per-item rate', round(dw, 4),
          'shrunk', round(np.average(shr, weights=gg.deals), 4), 'items', len(gg), 'deals covered', int(gg.deals.sum()), 'of', int(dc.sum()))
