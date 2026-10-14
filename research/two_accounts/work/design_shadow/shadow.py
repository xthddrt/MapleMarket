"""Literal shadow prices: profit change per extra slot, per extra 100k mesos, per extra scraper, at the best simple rule."""
import numpy as np, sim2, grid
P = sim2.load_pool()
def prof(rule, **kw):
    r = [sim2.simulate(rule, P, hours=3000, warm=300, seed=s, **kw) for s in (11, 12, 13, 14)]
    return np.mean([x['profit_h'] for x in r])
for scr, rk in [(1, (0.25, 15000, 0)), (2, (0.25, 15000, 1500))]:
    base = grid.setup_kw(dict(M=1_000_000, slots=18, speed='base', scr=scr))
    rule = sim2.rule_simple(*rk)
    p0 = prof(rule, **base)
    p_slot = prof(rule, **dict(base, slots=20))
    p_M = prof(rule, **dict(base, M=1_200_000))
    p_cd = prof(rule, **dict(base, cooldown=0.5))
    print(f'scr={scr} rule={rk}: profit {p0:,.0f}/h; +2 slots -> {p_slot:,.0f} (MU ~ {(p_slot-p0)/2:,.0f} per slot-hour); '
          f'+200k mesos -> {p_M:,.0f} (NU ~ {(p_M-p0)/200000:.4f} per mesos-hour); cooldown 0.5h -> {p_cd:,.0f}')
