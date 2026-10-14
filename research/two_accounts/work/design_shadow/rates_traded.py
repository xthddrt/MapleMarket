import sys, json, numpy as np, pandas as pd
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/optimize'); sys.path.insert(0, '/Users/sallyliu/MapleMarket/research')
import mesos_filter as MF, traded
s, n, u, o = traded.traded()
rd = pd.read_pickle('/Users/sallyliu/MapleMarket/research/optimize/mesos_filter_out/readings.pkl')
k = rd.key.astype(int)
out = {}
for name, df in [('all', rd), ('traded', rd[k.isin(s | n)])]:
    for lab, t0 in [('alldays', 0), ('last24h', rd.t.max() - 1.0)]:
        d = df[df.t >= t0]
        rt = MF.rates(d, n_boot=40)
        h, R_, H, st = MF.store_physics(rt)
        Hs = [float(H(i)) * 1.2 for i in range(10)]
        out[f'{name}/{lab}'] = dict(h_piece=1.2 * h, R1=rt['fit']['R1'], gamma=rt['fit']['gamma'], H=Hs,
                                    piece_slope=rt['base']['piece_slope'], n=rt['n'], R1_ci=rt['fit']['R1_ci'],
                                    piece_rate_ci=rt['ci']['piece_rate'])
        print(name, lab, 'h_piece(x1.2)=%.2f R1=%.2f gamma=%.3f H1=%.2f H3=%.2f H4=%.2f' % (1.2 * h, rt['fit']['R1'], rt['fit']['gamma'], Hs[1], Hs[3], Hs[4]), rt['n'])
json.dump(out, open(sys.argv[0].replace('.py', '.json'), 'w'), indent=1)
