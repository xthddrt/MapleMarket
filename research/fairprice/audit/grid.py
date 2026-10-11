import sys, json
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice')
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/audit')

def one(kw):
    import validate as V
    import robust_quick as RQ
    out = {'kw': kw}
    for r in V.run(kw, json.dumps(kw), log=False):
        f = r['fold']
        for k in ('meanAE', 'IS80', 'bias_mean', 'jumps12', 'max_step', 'step_p99', 'excessTV', 'moves1h12', 'step1h', 'step2h', 'step4h', 'step6h', 'vs_base', 'vs_base_lo', 'vs_base_hi', 'sig_jumps12'):
            if k in r:
                out[f'{f}_{k}'] = r[k]
    out.update(RQ.robust_metrics(kw))
    return out

if __name__ == '__main__':
    cfgs = json.load(open(sys.argv[1]))
    with ProcessPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 4) as ex:
        res = list(ex.map(one, cfgs))
    with open(sys.argv[2], 'w') as fh:
        for r in res:
            fh.write(json.dumps(r, default=float) + '\n')
    import pandas as pd
    D = pd.DataFrame(res)
    D['kw'] = D.kw.apply(json.dumps)
    cols = ['kw', 'B_meanAE', 'A_meanAE', 'B_vs_base', 'A_vs_base', 'B_IS80', 'A_IS80', 'B_jumps12', 'A_jumps12', 'B_max_step', 'A_max_step', 'B_step2h', 'B_step6h', 'A_step6h', 'rb_1meso_med', 'rb_1meso_p90', 'rb_1meso_max', 'rb_5x_p90', 'rb_5x_max', 'rb_burst3_5x_p90', 'rb_burst3_5x_med', 'rb_burst3_5x_max', 'rbs_1meso_med', 'rbs_burst3_5x_med']
    pd.set_option('display.width', 300); pd.set_option('display.max_colwidth', 60)
    print(D[cols].round(4).to_string())
