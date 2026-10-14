"""Run every rule on every scenario (common random numbers: the same arrivals and seeds for all rules).
Writes results.csv. Usage: python -B run_all.py [n_seeds]"""
import sys, os, itertools, json
sys.dont_write_bytecode = True
import numpy as np, pandas as pd
from multiprocessing import Pool
E = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, E)
from sim import prep, arrivals, simulate
import rules as R

N_LOOPS = 5
NSEED = int(sys.argv[1]) if len(sys.argv) > 1 else 10


def job(args):
    variant, M, s, seg, seed, opts = args
    P = prep()
    rs = R.all_rules(P['phys']['pooled'])
    phys = P['phys']['pooled' if opts.get('pooled') else seg]
    arr = arrivals(seg, s, seed, N_LOOPS, opts.get('cov'))
    out = []
    for name, rule in rs.items():
        o = simulate(rule, M, s, seg, phys, seed=seed, n_loops=N_LOOPS, arr=arr, slots=opts.get('slots', 18),
                     down=opts.get('down', 0.15), haircut=opts.get('haircut'))
        o.pop('profit_by_pass', None); o.pop('stock_at_pass_end', None)
        out.append(dict(variant=variant, rule=name, M=M, s=s, seg=seg, seed=seed, **o))
    return out


def main():
    jobs = []
    for M, s, seg, seed in itertools.product([5e5, 1e6, 2e6], [1, 2], ['A', 'B'], range(NSEED)):
        jobs.append(('base', M, s, seg, seed, {}))
    sens = {'pooled_speed': {'pooled': True}, 'cov2_1.5': {'cov': {2: 1.5}}, 'cov2_2.0': {'cov': {2: 2.0}},
            'down_0.4h': {'down': 0.4}, 'haircut': {'haircut': {'nx': 0.937, 'scroll': 0.968}},
            'slots36': {'slots': 36}}
    for v, o in sens.items():
        for s, seg, seed in itertools.product([1, 2], ['A', 'B'], range(NSEED)):
            if v.startswith('cov') and s == 1: continue
            jobs.append((v, 1e6, s, seg, seed, o))
    for s, seg, seed in itertools.product([1, 2], ['A', 'B'], range(NSEED)):
        jobs.append(('slots36', 2e6, s, seg, seed, {'slots': 36}))
    for s, seg, seed in itertools.product([1, 2], ['D1', 'D2', 'D3', 'D4'], range(NSEED)):
        jobs.append(('days', 1e6, s, seg, seed, {}))
    with Pool(max(1, os.cpu_count() - 1)) as pool:
        res = pool.map(job, jobs, chunksize=2)
    df = pd.DataFrame([r for rr in res for r in rr])
    df.to_csv(E + '/results.csv', index=False)
    print('rows', len(df))


if __name__ == '__main__':
    main()
