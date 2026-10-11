import sys, json
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice')
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/candidates/hierarchical')
import validate as V
from hier2 import Hier2Smooth
from baselines import B2SpecBlend
for nm, mk in (('HIER_smoothest', Hier2Smooth), ('B2', B2SpecBlend)):
    for f in ('B', 'A'):
        r, Sv = V.score({}, f, model=mk())
        d, lo, hi = V.paired(Sv, V.reference(f))
        r.update(vs_base=d, vs_base_lo=lo, vs_base_hi=hi, name=nm, kw={})
        open(V.LOG, 'a').write(json.dumps(r, default=float) + '\n')
        print(nm, V.fmt(r), flush=True)
