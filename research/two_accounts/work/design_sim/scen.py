import sys, os, json; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import *
R = json.load(open(os.path.join(S, 'rates_traded.json')))
def phys_of(name):
    if name == 'central':   # pooled 10-10..10-13, x1.2 slower (the live convention)
        p = physics(R['pooled'], 1.2)
    elif name == 'slow':    # 10-13 (Tuesday) as measured, no extra slowing
        p = physics(R['per_day']['10-13'], 1.0)
    elif name == 'fast':    # 10-10/11 weekend as measured
        o = dict(R['per_day']['10-10']); o2 = R['per_day']['10-11']
        o = {k: (o[k] + o2[k]) / 2 if isinstance(o[k], float) else o[k] for k in o}
        p = physics(o, 1.0)
    return p
LAM1 = (11.86, 7.69)                    # traded deals/h (scroll, NX), 1 PC scraping (29 h)
LAM2 = (23.23, 10.44)                   # 2 PCs scraping (43 h)
LAM_O = (LAM2[0] - LAM1[0], LAM2[1] - LAM1[1])
def scen(scr):
    return dict(lam_b=LAM1, lam_o=(0.0, 0.0) if scr == 1 else LAM_O)
