import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scen import *
FAIRS = [2000, 5000, 10000, 20000, 50000, 100000, 250000, 500000, 1000000]
def max_price(rule, kind, F):
    lo, hi = 0, int(F)
    if not rule(kind, F, 1, 1): return None
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if rule(kind, F, mid, 1): lo = mid
        else: hi = mid
    return lo
def table(rule, label):
    out = {}
    for kind in ('scroll', 'nx'):
        row = []
        for F in FAIRS:
            p = max_price(rule, kind, F)
            row.append('never' if p is None else f"{p / F:.3f} ({p:,})")
        out[kind] = row
        print(f"{label} {kind}: " + ' | '.join(row))
    return out
if __name__ == '__main__':
    ph = phys_of('central')
    print('traded-set central h_piece', round(ph['h_piece'], 2), 'H3,H4', round(ph['H'][3], 2), round(ph['H'][4], 2))
    for M in (5e5, 1e6): table(rule_current(M, ph['h_piece'], ph['H']), f'current M={M:,.0f}')
