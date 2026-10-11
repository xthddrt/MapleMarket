"""Run a list of fair_v3 configurations [{"name":..., "kw":{...}}, ...] through validate_v3 (pre-test folds)
in parallel; prints one line per fold and a fold-averaged summary line."""
import json, os, sys
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def one(c):
    import validate_v3 as V
    try:
        rs = V.run(c['kw'], c['name'], which=c.get('model', 'fair_v3'))
        avg = {k: (rs[0][k] + rs[1][k]) / 2 for k in ('meanAE', 'bias_mean', 'IS80', 'jumps12', 'sig_jumps12', 'step_p99',
               'excessTV', 'moves1h12', 'step6h', 'ramp6h', 'vs_fair_v2', 'mAE_Cash/NX', 'cov1')}
        nxb = rs[0]['nx_blocks']
        return (c['name'] + ' AVG ' + ' '.join(f'{k}={v:.4g}' for k, v in avg.items())
                + f" nxB={nxb} bB={rs[0]['bias_mean']:.3f} bA={rs[1]['bias_mean']:.3f}")
    except Exception:
        import traceback
        return c['name'] + ' ERROR ' + traceback.format_exc()

if __name__ == '__main__':
    cfgs = json.load(open(sys.argv[1])) if sys.argv[1].endswith('.json') else json.loads(sys.argv[1])
    with ProcessPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 8) as ex:
        for out in ex.map(one, cfgs):
            print(out, flush=True)
