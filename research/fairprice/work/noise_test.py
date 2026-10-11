import sys, pandas as pd
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice')
import validate as V
Q = pd.read_pickle('harness/cache/queries.pkl'); G0 = Q['grid']
names = ['B0_owner_mean_std','B1_median20','B2_spec_blend','robust_ewma_v2_flow','kalman_smooth_q0.1_qb_kseg','hier2_smoothest','cq_v4_outcomes_book_mix','KS_v2','fair_v2','v2abl_G0_hierlike','v2abl_noguard','v2abl_nosmoother']
rows = {}
for n in names:
    P = pd.read_pickle(f'harness/outputs/{n}/predictions.pkl')
    rows[n] = V.noise_metrics(G0.merge(P, on=['key','t'], how='left'))
D = pd.DataFrame(rows).T; print(D.round(4)); D.to_csv('work/noise_test.csv')
