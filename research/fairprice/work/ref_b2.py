import sys, json
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice')
import validate as V
from baselines import B2SpecBlend
for f in ('B', 'A'):
    sq, gq, flat, pk, t0 = V.fold_queries(f)
    ev = V.events()[f]
    print(f, 'probe keys', pk, [(int(((ev.sales.key==k)&(ev.sales.t_known>=t0)&(ev.sales.t_known<t0+0.25)).sum())) for k in pk])
    print(f, 'n sales', len(sq), 'grid keys', gq.key.nunique())
    r, Sv = V.score({}, f, model=B2SpecBlend())
    d, lo, hi = V.paired(Sv, V.reference(f))
    r.update(vs_base=d, vs_base_lo=lo, vs_base_hi=hi, name='B2', kw={})
    open(V.LOG, 'a').write(json.dumps(r, default=float) + '\n')
    print('B2', V.fmt(r), flush=True)
    r, Sv = V.score({}, f)
    print('base', V.fmt(r), flush=True)
