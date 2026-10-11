"""Judge: re-score every candidate's saved predictions with the harness's own evaluate(), into judge/outputs
(so the analysts' harness/outputs are not overwritten). Baselines are re-scored first so paired tests use
the same saved baseline errors."""
import os, sys, shutil
H = '/Users/sallyliu/MapleMarket/research/fairprice/harness'
sys.path.insert(0, H)
import pandas as pd
import evaluate as E
from data import load_events

E.OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'outputs')
SRC = os.path.join(H, 'outputs')
RUNS = ['B0_owner_mean_std', 'B1_median20', 'B2_spec_blend',
        'robust_ewma_v2_flow', 'kalman_smooth_q0.1_qb_kseg', 'hier2_smoothest', 'cq_v4_outcomes_book_mix', 'KS_v2',
        # informative runners-up / ablations
        'KS_v0_noNXdrift', 'KS_v3_smoothest', 'cq_abl_sales_book_mix', 'hier2_main', 'robust_ewma_v3_salesonly',
        'kalman_smooth_q0.1']
ev = load_events(); Q = E.build_queries(ev)
for name in RUNS:
    P = pd.read_pickle(os.path.join(SRC, name, 'predictions.pkl'))
    dist = 'lognormal'
    R0 = pd.read_csv(os.path.join(SRC, name, 'summary.csv'))
    m = R0[R0.section == 'meta'].set_index('metric').value
    dist = m.get('dist', 'lognormal')
    P = Q['flat'].merge(P, on=['key', 't'], how='left')
    E.verbose = False
    E.evaluate(name, P, ev, Q, dist=dist, baselines=E.BASELINE_NAMES)
    print('scored', name, dist, flush=True)
E.compare()
