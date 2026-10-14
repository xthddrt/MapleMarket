import json, math, numpy as np
from multiprocessing import Pool
import sim2, grid
P = sim2.load_pool()
def k_of(M, s, h):
    return min(0.5, max(0.15, 0.25 + 0.125 * (s - 1) - 0.08 * math.log2(M / 1e6) + 0.10 * math.log2(h / 6.9)))
def run(st):
    kw = grid.setup_kw(st)
    k = k_of(st['M'], st['scr'], kw['h_nx'])
    rule = sim2.rule_simple(k, 12000, 0)
    r = [sim2.simulate(rule, P, hours=3000, warm=300, seed=s, **kw) for s in (31, 32, 33, 34, 35)]
    return json.dumps(st), k, np.mean([x['profit_h'] for x in r])
if __name__ == '__main__':
    setups = [dict(M=1_000_000, slots=18, speed=sp, scr=s) for sp in ('slow', 'fast') for s in (1, 2)]
    with Pool(4) as p:
        for st, k, pr in p.map(run, setups):
            print(st, f'k={k:.3f} profit {pr/1000:.1f}k/h')
