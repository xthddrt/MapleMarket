import pickle, numpy as np, pandas as pd
OUT = "/Users/sallyliu/MapleMarket/research/backtest/outputs"
prep = pickle.load(open("/Users/sallyliu/MapleMarket/research/backtest/cache/prepared.pkl", "rb"))
bk = prep['ev']; bk = bk[bk.universe.notna() & (bk.liftable == 1) & ~bk.placeholder].copy()
bk['vu'] = bk.valid_until_hard.fillna(np.inf)
BK = {k: g for k, g in bk.groupby('key')}
tr = pd.read_csv(f"{OUT}/trades_default.csv", dtype={'key': str}); ep = pd.read_csv(f"{OUT}/epochs_default.csv", dtype={'key': str})
B = tr[tr.event == 'buy'].set_index('lot_id'); F = tr[tr.event == 'fill'].copy()
F['t_buy'] = B.loc[F.lot_id, 't'].values
F['tl'] = F.t_buy + 30/1440
# 1. window opened before listing (or before buy)
pre_list = F.sale_sold_after < F.tl; pre_buy = F.sale_sold_after < F.t_buy
for u in ('fungible', 'equip'):
    m = F.universe == u
    print(u, f"realized {F.pnl[m].sum():,.0f}; from sales with sold_after < t_list: {F.pnl[m & pre_list].sum():,.0f} ({F.pnl[m & pre_list].sum()/F.pnl[m].sum():.0%}); sold_after < t_buy: {F.pnl[m & pre_buy].sum():,.0f} ({F.pnl[m&pre_buy].sum()/F.pnl[m].sum():.0%})")
# 2. cheaper other-seller stock in the channel at the sale midpoint (dynamic queue not modelled)
rows = []
for r in F.itertuples():
    g = BK[r.key]
    lifted = set(B[(B.key == r.key) & (B.t < r.sale_mid)].lineage_id)
    b = g[(g.t < r.sale_mid) & (g.vu > r.sale_mid) & ((r.sale_mid - g.t) * 24 <= 3) & ~g.lineage_id.isin(lifted) & (g.channel == r.sale_ch)]
    cheaper = b.loc[b.price_each < r.ask - 1e-9, 'qty_items'].sum()
    # cheaper quotes that were NOT in the book at the epoch start
    rows.append(dict(cheaper=cheaper))
c = pd.DataFrame(rows, index=F.index); F['cheaper_at_mid'] = c.cheaper
for u in ('fungible', 'equip'):
    m = F.universe == u
    x = F[m]
    print(u, f"fills with cheaper other-seller stock in channel at the sale midpoint: {(x.cheaper_at_mid>0).sum()} of {len(x)}; their pnl {x.pnl[x.cheaper_at_mid>0].sum():,.0f} of {x.pnl.sum():,.0f}; "
          f"with cheaper stock >= sale quantity: pnl {x.pnl[x.cheaper_at_mid>=x.units].sum():,.0f}")
F[['lot_id','sale_id','universe','units','ask','pnl','cheaper_at_mid']].to_csv("fills_cheaper_at_mid.csv", index=False)
