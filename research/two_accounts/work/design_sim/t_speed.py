import sys, time, json; sys.path.insert(0, __import__('os').path.dirname(__file__))
from sim import *
t0 = time.time(); pool = load_pool(); print('pool', {k: len(v['F']) for k, v in pool.items()}, round(time.time() - t0, 1), 's')
R = json.load(open(S + '/rates_traded.json'))
ph = physics(R['pooled']); phys = Phys(ph['h_piece'], ph['st_rate'], ph['kq'])
for name, rule in [('cur500k', rule_current(5e5, ph['h_piece'], ph['H'])), ('cur1M', rule_current(1e6, ph['h_piece'], ph['H'])), ('disc .65/.65', rule_disc(.65, .65)), ('disc .75/.75', rule_disc(.75, .75))]:
    t0 = time.time(); o = simulate(pool, phys, rule, seed=0)
    print(name, round(time.time() - t0, 2), 's', {k: round(v, 3) if abs(v) < 10 else round(v) for k, v in o.items()})
