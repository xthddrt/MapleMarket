import json, sys, numpy as np
sys.path.insert(0, '/Users/sallyliu/MapleMarket'); import buy_rule as BR
live = json.load(open('/Users/sallyliu/MapleMarket/central/mesos_filter_params.json'))
tr = json.load(open('rates_traded.json'))['traded/alldays']
trd = dict(live, h_piece=tr['h_piece'], H=tr['H'])
FAIRS = [2000, 5000, 10000, 20000, 50000, 100000, 250000, 500000, 1000000]
def pmax(mf, F, stack, M):
    lo, hi = 1, int(0.75 * F) + 1
    best = None
    for p in range(hi, 0, -max(1, F // 2000)):
        if BR.units_trigger(mf, stack, 1, F, p, M) >= 1:
            return p / F
    return None
for lab, mf in [('live(all items)', live), ('traded set', trd)]:
    for M in [500_000, 1_000_000]:
        for st, nm in [(True, 'scroll'), (False, 'NX')]:
            row = [pmax(mf, F, st, M) for F in FAIRS]
            print(f'{lab:16s} M={M/1e6:.1f}M {nm:6s}', ' '.join('never' if r is None else f'{r:.3f}' for r in row))
