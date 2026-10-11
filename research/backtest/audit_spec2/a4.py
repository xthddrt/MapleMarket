import sys, math, numpy as np, pandas as pd
sys.path.insert(0,'/Users/sallyliu/MapleMarket/research/backtest')
import engine
d = engine.load_data()
ev = d['ev']
tr = pd.read_csv('outputs/trades_default.csv', dtype={'key': str})
b = tr[tr.event=='buy']
for lid in ['4000012#0','1040032|+#0']:
    r = b[b.lot_id==lid].iloc[0]
    print(r[['t','ch','price_each','fair','n_book','scope_min','planned_ask']].to_dict())
    e = ev[(ev.key==r.key)&(ev.liftable==1)&~ev.placeholder&ev.universe.notna()]
    e = e[(e.t < r.t) & ((r.t-e.t)*24 <= 3)]
    e = e.assign(vu_ok=~(e.valid_until_hard <= r.t), dt_min=(r.t-e.t)*1440, vuh_min=(e.valid_until_hard-r.t)*1440, vu_min=(e.valid_until-r.t)*1440)
    print(e[['scan_id','t','dt_min','vu_ok','vuh_min','vu_min','channel','room','price_each','lineage_id','outcome','next_moved']].sort_values('t').to_string())
    kd = d['keys'][r.key]
    idx = engine.book_at(kd, r.t, np.zeros(len(kd.lin_names),bool), 3.0)
    print('engine book n', len(idx), 'prices', sorted(kd.bpe[idx])[:10])
