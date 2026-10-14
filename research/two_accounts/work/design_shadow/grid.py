"""Grid search of the simple rule  m >= A_kind + k p  in the two-account simulator, per setup; plus the current rule."""
import itertools
import json
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

import sim2

P = sim2.load_pool()
MF = json.load(open('/Users/sallyliu/MapleMarket/central/mesos_filter_params.json'))
LAM1 = 16.33
SPEEDS = {'base': dict(h_nx=6.93, H1=5.72, gamma=0.759), 'slow': dict(h_nx=10.0, H1=8.0, gamma=0.701),
          'fast': dict(h_nx=3.5, H1=4.3, gamma=0.759)}
SEEDS = [21, 22, 23, 24]
HOURS = 2000.0


def setup_kw(s):
    kw = dict(M=s['M'], slots=s['slots'], swap_rule=s.get('swap_rule', 'current'), list_by=s.get('list_by', 'mesos_back'), **SPEEDS[s['speed']])
    if s['scr'] == 1:
        kw.update(lam=LAM1, mac_share=0.0)
    else:
        extra = LAM1 * 0.85 * 0.89
        kw.update(lam=LAM1 + extra, mac_share=extra / (LAM1 + extra))
    kw['lam'] *= s.get('lam_mult', 1.0)
    return kw


def run_one(args):
    s, rk = args
    kw = setup_kw(s)
    if rk[0] == 'cur':
        rule = sim2.rule_current(rk[1], MF)
    else:
        rule = sim2.rule_simple(*rk[1:])
    res = [sim2.simulate(rule, P, hours=HOURS, warm=300.0, seed=sd, **kw) for sd in SEEDS]
    out = {k: float(np.mean([r[k] for r in res])) for k in res[0]}
    out['profit_se'] = float(np.std([r['profit_h'] for r in res]) / np.sqrt(len(res)))
    return dict(setup=json.dumps(s, sort_keys=True), rule=str(rk), **out)


def rules_grid(ks=(0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.6), anx=(0, 4000, 8000, 15000, 25000), asc=(0, 1500, 4000)):
    return [('simple', round(float(k), 3), a, b) for k, a, b in itertools.product(ks, anx, asc)]


if __name__ == '__main__':
    setups = json.loads(sys.argv[1])
    outp = sys.argv[2]
    rules = [('cur', 500_000), ('cur', 1_000_000)] + (rules_grid() if len(sys.argv) < 4 else rules_grid(ks=(0.2, 0.25, 0.275, 0.3, 0.325, 0.35, 0.375, 0.4, 0.45), anx=(0, 8000, 12000, 15000, 20000), asc=(0,)) if sys.argv[3] == 'refine' else rules_grid(ks=(0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45), anx=(0, 4000, 8000, 15000), asc=(0, 1500, 3000)))
    jobs = [(s, r) for s in setups for r in rules]
    with Pool(4) as pool:
        rows = pool.map(run_one, jobs, chunksize=4)
    df = pd.DataFrame(rows)
    df.to_csv(outp, index=False)
    for st, g in df.groupby('setup'):
        g = g.sort_values('profit_h', ascending=False)
        print('==', st)
        print(g.head(8)[['rule', 'profit_h', 'profit_se', 'bought_cost_h', 'units_h', 'nx_h', 'swaps_per_day', 'broke_share', 'listed_slots_avg', 'unlisted_cost_avg', 'stock_lines_avg', 'shop_cash_avg', 'buyer_cash_avg']].round(2).to_string(index=False))
        print(g[g.rule.str.contains('cur')][['rule', 'profit_h', 'bought_cost_h', 'units_h', 'nx_h', 'swaps_per_day', 'broke_share', 'listed_slots_avg', 'unlisted_cost_avg']].round(2).to_string(index=False))
