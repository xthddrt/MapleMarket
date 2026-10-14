"""Fresh seeds: proposed rule (formula k, A_NX) vs the current rule at M_rule = 500k (live) and = M (corrected)."""
import json, math, numpy as np
from multiprocessing import Pool
import sim2, grid
P = sim2.load_pool()
def k_of(M, s):
    return min(0.5, max(0.15, 0.25 + 0.125 * (s - 1) - 0.08 * math.log2(M / 1e6)))
def run(job):
    st, rk = job
    kw = grid.setup_kw(st)
    if rk == 'prop':
        rule = sim2.rule_simple(k_of(st['M'], st['scr']), 12000 if st['slots'] == 18 else 0, 0)
    elif rk == 'prop_A12k':
        rule = sim2.rule_simple(k_of(st['M'], st['scr']), 12000, 0)
    else:
        rule = sim2.rule_current(rk, grid.MF)
    r = [sim2.simulate(rule, P, hours=3000, warm=300, seed=s, **kw) for s in (31, 32, 33, 34, 35)]
    return json.dumps(st), str(rk), np.mean([x['profit_h'] for x in r]), np.std([x['profit_h'] for x in r]) / math.sqrt(5), np.mean([x['bought_cost_h'] for x in r]), np.mean([x['broke_share'] for x in r])
if __name__ == '__main__':
    setups = []
    for scr in (1, 2):
        setups += [dict(M=1_000_000, slots=18, speed='base', scr=scr), dict(M=500_000, slots=18, speed='base', scr=scr),
                   dict(M=2_000_000, slots=18, speed='base', scr=scr), dict(M=1_000_000, slots=18, speed='slow', scr=scr),
                   dict(M=1_000_000, slots=18, speed='fast', scr=scr), dict(M=1_000_000, slots=36, speed='base', scr=scr)]
    jobs = []
    for st in setups:
        for rk in ['prop', 500_000, st['M']] + (['prop_A12k'] if st['slots'] == 36 else []):
            jobs.append((st, rk))
    with Pool(4) as p:
        res = p.map(run, jobs)
    for r in res:
        print(f'{r[0]:70s} {r[1]:10s} profit {r[2]/1000:6.1f}k/h (se {r[3]/1000:.2f})  bought {r[4]/1000:5.1f}k/h  broke {r[5]:.2f}')
