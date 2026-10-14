# Sale speeds (h_piece, R1, gamma, H[s]) recomputed on the TRADED set only vs the live feed (all NX + all 208 scrolls)
from common import *
import mesos_filter as mf
out={}
for name, rd in [('all_items(old)', readings(False)), ('traded', readings(True))]:
    for win, lo in [('all_days', 0), ('last24h', None)]:
        x=rd
        if lo is None:
            tmax=rd.t.max(); x=rd[rd.t>=tmax-1.0]
        rt=mf.rates(x, n_boot=40)
        h,R_,H,_=mf.store_physics(rt)
        res=dict(h_piece_meas=1/rt['base']['piece_rate'], h_piece_x1_2=1.2/rt['base']['piece_rate'],
                 piece_ci=[1/c for c in rt['ci']['piece_rate'][::-1]], R1=rt['fit']['R1'], gamma=rt['fit']['gamma'],
                 H_x1_2=[round(float(H(s))*1.2,2) for s in range(1,10)], n=rt['n'], piece_slope=rt['base']['piece_slope'])
        out[f'{name}|{win}']=res
        print(name, win, json.dumps(res))
json.dump(out, open(f'{HERE}/s1_rates.json','w'), indent=1)
