"""Best FIXED k (A 9,000 NX / 2,000 scroll, M = 1M) per segment, to see whether slow segments want a stricter k than
P2 gives, and whether the speed term's help is about speed or about deal flow."""
import sys, os, itertools
sys.dont_write_bytecode = True
E = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, E); sys.path.insert(1, os.path.join(os.path.dirname(E), 'evaluate'))
import numpy as np, pandas as pd
from multiprocessing import Pool
from sim2 import prep, arrivals, simulate
import rules as R
KS = [0.10, 0.15, 0.175, 0.20, 0.25, 0.30, 0.35, 0.40, 0.50]

def fixed(k):
    return lambda kind, F, p, q, ctx: R._floor(kind, F, p, q, 9000.0 if kind == 'nx' else 2000.0, k)

def job(a):
    s, seg, sd, physseg = a
    P = prep(); arr = arrivals(seg, s, sd, 5); phys = P['phys'][physseg]
    out = []
    rs = {f'k{k}': fixed(k) for k in KS}
    rs['live'] = R.all_rules(P['phys']['pooled'])['CUR_live(M=500k)']; rs['P2_speed'] = R.p2('lag')
    for n, r in rs.items():
        o = simulate(r, 1e6, s, seg, phys, seed=sd, n_loops=5, arr=arr)
        out.append(dict(s=s, seg=seg, phys=physseg, seed=sd, rule=n, profit=o['profit'] / 1e3))
    return out

if __name__ == '__main__':
    J = [(s, seg, sd, seg) for s, seg, sd in itertools.product([1, 2], ['A', 'B', 'D1', 'D2', 'D3', 'D4'], range(12))]
    J += [(s, 'A', sd, 'B') for s, sd in itertools.product([1, 2], range(12))]
    J += [(s, 'B', sd, 'A') for s, sd in itertools.product([1, 2], range(12))]
    with Pool(7) as p: res = p.map(job, J, chunksize=4)
    df = pd.DataFrame([r for rr in res for r in rr]); df.to_csv(E + '/kgrid.csv', index=False)
    t = df.groupby(['s', 'seg', 'phys', 'rule']).profit.mean().unstack().round(0)
    pd.set_option('display.width', 250)
    print(t[[f'k{k}' for k in KS] + ['P2_speed', 'live']].to_string())
    # P2's k at M=1M: s=1 0.175, s=2 0.242
    ks = t[[f'k{k}' for k in KS]]
    print('\nbest fixed k per row:'); print(ks.idxmax(axis=1).to_string())
