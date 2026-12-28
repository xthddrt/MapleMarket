"""Run a list of configs on both pre-test folds in parallel; print compact rows. usage: sweep2.py BASE_JSON GRID_JSON [tag]
(the JSON texts themselves, not files: a dict of parameters, a list of such dicts)"""
import json, os, sys, subprocess
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
PY = '/Users/sallyliu/MapleMarket/.venv/bin/python'
KEYS = ['medAE%', 'medAE_seen%', 'meanAE', 'bias', 'cov1', 'cov2', 'IS80', 'nx_bias', 'step_p99', 'jumps12', 'tv12', 'sig_jumps12']

def one(args):
    fold, cfg = args
    code = f"""
import sys, json; sys.path.insert(0, {HERE!r})
import tune
from model import RobustEWMA
r = tune.score(RobustEWMA(**json.loads({json.dumps(json.dumps(cfg))})))
print('RES', json.dumps({{k: float(v) for k, v in r.items()}}))
"""
    env = dict(os.environ, VAL_DAYS=fold)
    out = subprocess.run([PY, '-c', code], capture_output=True, text=True, env=env)
    for line in out.stdout.splitlines():
        if line.startswith('RES'):
            return json.loads(line[4:])
    return {'err': out.stderr[-500:]}

if __name__ == '__main__':
    base = json.loads(sys.argv[1]); grid = json.loads(sys.argv[2]); tag = sys.argv[3] if len(sys.argv) > 3 else ''
    jobs = []
    for g in grid:
        cfg = dict(base); cfg.update(g)
        jobs += [('1', cfg), ('0.5', cfg)]
    with ProcessPoolExecutor(8) as ex:
        res = list(ex.map(one, jobs))
    with open(os.path.join(HERE, 'logs', 'sweep2.jsonl'), 'a') as f:
        for (fold, cfg), r in zip(jobs, res):
            f.write(json.dumps({'tag': tag, 'fold': fold, 'cfg': cfg, 'res': r}) + '\n')
    print('fold A = [Tc-1, Tc-0.5), fold B = [Tc-0.5, Tc)')
    print('  '.join(f'{k:>8s}' for k in KEYS))
    for i, g in enumerate(grid):
        print(json.dumps(g))
        for j, fold in enumerate('AB'):
            r = res[2 * i + j]
            if 'err' in r:
                print('  ERR', r['err']); continue
            print(fold, '  '.join(f'{r[k]:8.4f}' for k in KEYS))
