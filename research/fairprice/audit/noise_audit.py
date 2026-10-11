import sys, pandas as pd
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice')
import validate as V
Q = pd.read_pickle('/Users/sallyliu/MapleMarket/research/fairprice/harness/cache/queries.pkl'); G0 = Q['grid']
rows = {}
for n in ['hier2_smoothest', 'KS_v2', 'fair_v2_preaudit', 'fair_v2']:
    P = pd.read_pickle(f'/Users/sallyliu/MapleMarket/research/fairprice/harness/outputs/{n}/predictions.pkl')
    rows[n] = V.noise_metrics(G0.merge(P, on=['key', 't'], how='left'))
print(pd.DataFrame(rows).T.round(4))
