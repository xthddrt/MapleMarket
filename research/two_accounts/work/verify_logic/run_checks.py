"""Skeptic checks of P2 + speed term in the evaluator's replay (copied as sim2 with swap failures and market drift)."""
import sys, os, itertools, math, copy
sys.dont_write_bytecode = True
E = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, E); sys.path.insert(1, os.path.join(os.path.dirname(E), 'evaluate'))
import numpy as np, pandas as pd
from multiprocessing import Pool
from sim2 import prep, arrivals, simulate
import rules as R
NL = 5
NSEED = int(sys.argv[1]) if len(sys.argv) > 1 else 16


def scaled(rule, f):          # the rule sees NX/scroll hours multiplied by f (lag and oracle)
    def r(kind, F, p, q, ctx):
        c = dict(ctx); c['h_nx_lag'] *= f; c['h_sc_lag'] *= f; c['h_nx'] *= 1; return rule(kind, F, p, q, c)
    return r


def p2_kind(kind_speed=True):
    """P2 + speed, but each kind scaled by its own speed (scroll: h_sc_lag / 5.83)."""
    def r(kind, F, p, q, ctx):
        S = 1.0 if ctx['s'] == 1 else 1.72
        Mc = min(max(ctx['M'], 250000.0), 3e6)
        k = 0.175 * (S * 1e6 / Mc) ** 0.6
        k *= ((ctx['h_nx_lag'] / 6.93) if kind == 'nx' else (ctx['h_sc_lag'] / 5.83)) ** 0.6
        A = 9000.0 if kind == 'nx' else 2000.0
        return R._floor(kind, F, p, q, A, k)
    return r


def p2_wrongS(force_s):
    base = R.p2('lag')
    def r(kind, F, p, q, ctx):
        c = dict(ctx); c['s'] = force_s; return base(kind, F, p, q, c)
    return r


def rules_for(phys_pooled):
    rs = R.all_rules(phys_pooled)
    out = {k: rs[k] for k in ('CUR_live(M=500k)', 'CUR_realM', 'P2_sim', 'P2_speed', 'P2_speed[oracle]')}
    out['P2_speed_ownkind'] = p2_kind()
    out['P2_speed_S1always'] = p2_wrongS(1)
    out['P2_speed_S2always'] = p2_wrongS(2)
    return out


def slow(phys, f):
    p = copy.deepcopy(phys); p['h_piece'] /= f; p['st_rate'] *= f; p['h_sc1'] /= f; return p


def job(a):
    variant, M, s, seg, seed, o = a
    P = prep(); rs = rules_for(P['phys']['pooled'])
    phys = P['phys'][o.get('phys_seg', seg)]
    if 'slow' in o: phys = slow(phys, o['slow'])
    arr = arrivals(seg, s, seed, NL)
    res = []
    for name, rule in rs.items():
        if o.get('rule_sees_slow'):
            rule = scaled(rule, 1.0 / o['slow'])
        oo = simulate(rule, M, s, seg, phys, seed=seed, n_loops=NL, arr=arr, down=o.get('down', 0.15),
                      fail_p=o.get('fail_p', 0.0), fail_down=o.get('fail_down', 1.0), drift=o.get('drift', 0.0))
        res.append(dict(variant=variant, rule=name, M=M, s=s, seg=seg, seed=seed, profit=oo['profit'], swaps=oo['swaps'],
                        broke=oo['broke_frac'], stock=oo['stock_cost'], nx=oo['units_nx'], sc=oo['units_sc'],
                        spend=oo['spend']))
    return res


def main():
    J = []
    S = range(NSEED)
    for M, s, seg, sd in itertools.product([1e6], [1, 2], ['A', 'B', 'D1', 'D2', 'D3', 'D4'], S):
        J.append(('base', M, s, seg, sd, {}))
    for M, s, seg, sd in itertools.product([5e5, 2e6], [1, 2], ['A', 'B', 'D3', 'D4'], S):
        J.append(('M', M, s, seg, sd, {}))
    for s, seg, sd in itertools.product([1, 2], ['A', 'B', 'D4'], S):
        J.append(('slow0.7_seen', 1e6, s, seg, sd, {'slow': 0.7, 'rule_sees_slow': True}))
        J.append(('slow0.7_unseen', 1e6, s, seg, sd, {'slow': 0.7}))
        J.append(('swapfail25%_1h', 1e6, s, seg, sd, {'fail_p': 0.25, 'fail_down': 1.0}))
        J.append(('swapfail25%_3h', 1e6, s, seg, sd, {'fail_p': 0.25, 'fail_down': 3.0}))
        J.append(('down0.5', 1e6, s, seg, sd, {'down': 0.5}))
        J.append(('drift-5%/d', 1e6, s, seg, sd, {'drift': -0.05}))
        J.append(('drift-15%/d', 1e6, s, seg, sd, {'drift': -0.15}))
    for s, sd in itertools.product([1, 2], S):     # speed decoupled from deal flow: A's deals at B's speed and vice versa
        J.append(('cross_Adeals_Bspeed', 1e6, s, 'A', sd, {'phys_seg': 'B'}))
        J.append(('cross_Bdeals_Aspeed', 1e6, s, 'B', sd, {'phys_seg': 'A'}))
    with Pool(7) as pool:
        res = pool.map(job, J, chunksize=4)
    df = pd.DataFrame([r for rr in res for r in rr]); df.to_csv(E + '/checks.csv', index=False); print('rows', len(df))


if __name__ == '__main__':
    main()
