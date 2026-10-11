"""Did we buy the same physical stock twice under two lineages (relist not linked)?"""
import pickle, pandas as pd, numpy as np
pd.set_option('display.width', 250)
OUT = "/Users/sallyliu/MapleMarket/research/backtest/outputs"
prep = pickle.load(open("/Users/sallyliu/MapleMarket/research/backtest/cache/prepared.pkl", "rb"))
ev = prep['ev']
tr = pd.read_csv(f"{OUT}/trades_default.csv", dtype={'key': str})
B = tr[tr.event == 'buy'].copy()
who = ev.drop_duplicates('scan_id').set_index('scan_id').who
B['who'] = who.loc[B.scan_id.astype(int)].values
B['sess'] = B.quote_id.str.split(':').str[0]
g = B.groupby(['key', 'who'])
multi = B[g.lot_id.transform('size') > 1].sort_values(['key', 'who', 't'])
print("buys from a seller we bought the same key from before:", len(multi), "groups", multi.groupby(['key','who']).ngroups)
# same price bundle and same bundle size: candidate double buys
cand = multi[multi.duplicated(['key', 'who', 'price_bundle', 'bundle_size'], keep=False)]
cand = cand.assign(seller_code=cand.groupby('who').ngroup())
print("same key+seller+price+bundle:", len(cand))
print(cand[['key','name','seller_code','lot_id','t','ch','room','quote_id','lineage_id','units','qty_items_listed','price_bundle','lot_pnl']].to_string())
cand.drop(columns=['who']).to_csv("same_seller_rebuys.csv", index=False)
