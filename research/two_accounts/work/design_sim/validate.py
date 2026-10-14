import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scen import *
if __name__ == '__main__':
    POOL = load_pool()
    for speed in ('central', 'slow'):
        ph = phys_of(speed); phys = Phys(ph['h_piece'], ph['st_rate'], ph['kq'])
        for scr in (1, 2):
            o = [simulate(POOL, phys, rule_current(5e5, ph['h_piece'], ph['H']), M=1e6, seed=s, **scen(scr)) for s in range(4)]
            m = {k: np.mean([x[k] for x in o]) for k in o[0]}
            print(f"{speed} scr{scr} live rule (M=500k setting), real capital 1M: buys/h {m['buys']/24:.1f}, spend/h when cash {m['spend']/24/(1-m['broke_h']):,.0f}, "
                  f"store sales (value) per open hour {m['sold_value']/24:,.0f}, swaps/day {m['swaps']:.1f}, broke {m['broke_h']:.2f}, profit/day {m['profit']:,.0f}, margin/spend {m['profit']/m['spend']:.2f}")
