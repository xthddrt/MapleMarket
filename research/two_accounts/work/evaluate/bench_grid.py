"""Headroom benchmark: the family m >= A_kind + k p (cap 0.75) on a grid, M = 1M; picked on seeds 100-105 per cell,
scored on the main seeds 0-11 (no in-sample pick). Writes bench_grid.csv."""
import sys, os, itertools
sys.dont_write_bytecode = True
import numpy as np, pandas as pd
from multiprocessing import Pool
E = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, E)
from sim import prep, arrivals, simulate
from rules import _floor
KS = [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5]; ANX = [0, 4000, 9000, 15000, 25000]; ASC = [0, 1000, 2000, 4000]
def mk(k, an, asc):
    return lambda kind, F, p, q, ctx: _floor(kind, F, p, q, an if kind == 'nx' else asc, k)
def job(a):
    s, seg, seed = a
    P = prep(); arr = arrivals(seg, s, seed, 5)
    out = []
    for k, an, asc in itertools.product(KS, ANX, ASC):
        o = simulate(mk(k, an, asc), 1e6, s, seg, P['phys'][seg], seed=seed, n_loops=5, arr=arr)
        out.append(dict(s=s, seg=seg, seed=seed, k=k, A_nx=an, A_sc=asc, profit=o['profit']))
    return out
if __name__ == '__main__':
    jobs = list(itertools.product([1, 2], ['A', 'B'], list(range(12)) + list(range(100, 106))))
    with Pool(max(1, os.cpu_count() - 1)) as pool:
        res = pool.map(job, jobs)
    df = pd.DataFrame([r for rr in res for r in rr]); df.to_csv(E + '/bench_grid.csv', index=False)
    df['sel'] = df.seed >= 100
    g = df.groupby(['s', 'seg', 'sel', 'k', 'A_nx', 'A_sc']).profit.mean().reset_index()
    for (s, seg), d in g.groupby(['s', 'seg']):
        sel = d[d.sel].sort_values('profit', ascending=False).iloc[0]
        sc = d[(~d.sel) & (d.k == sel.k) & (d.A_nx == sel.A_nx) & (d.A_sc == sel.A_sc)].profit.iloc[0]
        top = d[~d.sel].profit.max()
        print(f's={s} seg {seg}: picked k {sel.k}, A_nx {sel.A_nx:.0f}, A_sc {sel.A_sc:.0f} -> {sc/1e3:.0f}k/day on main seeds '
              f'(in-sample top of grid on main seeds {top/1e3:.0f}k)')
    # one rule per s for both segments, and one for everything
    for s in (1, 2, None):
        d = g if s is None else g[g.s == s]
        a = d.groupby(['sel', 'k', 'A_nx', 'A_sc']).profit.mean().reset_index()
        sel = a[a.sel].sort_values('profit', ascending=False).iloc[0]
        print(f'one fixed rule for s={s or "both"} (both segments): k {sel.k}, A_nx {sel.A_nx:.0f}, A_sc {sel.A_sc:.0f}; '
              f'main-seed profit per cell:', d[(~d.sel) & (d.k == sel.k) & (d.A_nx == sel.A_nx) & (d.A_sc == sel.A_sc)]
              .set_index(['s', 'seg']).profit.div(1e3).round(0).to_dict())
