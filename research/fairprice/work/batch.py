"""Run a list of fair_v2 configurations through validate.py (pre-test folds) in parallel."""
import sys, json, os
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice')

def one(c):
    import validate as V
    try:
        rs = V.run(c['kw'], c['name'])
        return '\n'.join(c['name'] + ' ' + V.fmt(r) for r in rs)
    except Exception as e:
        import traceback
        return c['name'] + ' ERROR ' + traceback.format_exc()

if __name__ == '__main__':
    cfgs = json.load(open(sys.argv[1]))
    nw = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    with ProcessPoolExecutor(nw) as ex:
        for out in ex.map(one, cfgs):
            print(out, flush=True)
