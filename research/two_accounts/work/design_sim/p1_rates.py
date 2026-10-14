import sys; sys.path.insert(0, __import__('os').path.dirname(__file__))
from common import *
sc, nx = traded()
rd = pd.read_pickle(O + 'readings.pkl')
tr = rd[rd.key.isin(sc | nx)]
res = {}
for name, x in [('ALL items (old)', rd), ('TRADED set (new)', tr)]:
    o = est(x); p = physics(o); res[name] = o
    print(f"{name}: readings {len(x):,}, near-fair pieces {o['n_piece']:,}, stack {o['n_stack']:,} buckets {[o[f'n_{lo}'] for lo,_ in STACK_BUCKETS]}")
    print(f"   piece rate {o['piece_rate']:.4f}/h -> h_piece(x1.2) {p['h_piece']:.2f} h; slope {o['piece_slope']:.2f}; R1 {o['R1']:.2f}/d gamma {o['gamma']:.3f}; H1,3,4,9 x1.2 = {[round(p['H'][s],2) for s in (1,3,4,9)]}; scroll slope {o['scroll_slope']:.2f}")
# per day (Denver days) on traded set
tr = tr.copy(); tr['day'] = jd2ts(tr.t.values).tz_convert('America/Denver').strftime('%m-%d')
per = {}
for d, g in tr.groupby('day'):
    if len(g) < 3000: continue
    try:
        o = est(g); p = physics(o, slow=1.0)
        per[d] = o
        print(f"day {d}: n {len(g):,}: h_piece(raw) {p['h_piece']:.2f} h, R1 {o['R1']:.2f} gamma {o['gamma']:.2f}, H1(raw) {p['H'][1]:.2f}, H3 {p['H'][3]:.2f}")
    except Exception as e: print(d, e)
json.dump({'pooled': res['TRADED set (new)'], 'old': res['ALL items (old)'], 'per_day': per}, open(S + '/rates_traded.json', 'w'), indent=1)
