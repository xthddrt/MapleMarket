import sys, os, time; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scen import *
import multiprocessing as mp
POOL = load_pool()
def run(a):
    name, rp, scr, extra, speed = a
    ph = phys_of(speed); phys = Phys(ph['h_piece'], ph['st_rate'], ph['kq'])
    rule = rule_current(1e6, ph['h_piece'], ph['H']) if rp == 'cur' else rule_floor(*rp)
    o = [simulate(POOL, phys, rule, seed=s, **scen(scr), **extra) for s in range(6)]
    return name, rp, scr, speed, {k: np.mean([x[k] for x in o]) for k in ('profit', 'spend', 'broke_h', 'slot_util', 'swaps', 'over_cost', 'buys_sc', 'buys_nx', 'lost_cash', 'cash_b')}
if __name__ == '__main__':
    jobs = []
    for speed in ('central',):
      for scr in (1, 2):
        for rp in ('cur', (0.2, 6000, 2000), (0.3, 9000, 2000)):
            for name, ex in [('live', {}), ('rank=profit', {'list_rank': 'profit'}), ('rank=profit/h', {'list_rank': 'pph'}), ('refill', {'refill': True}),
                             ('refill+pph', {'refill': True, 'list_rank': 'pph'}), ('cool0.5', {'cooldown': 0.5}), ('swap@100k', {'swap_cash': 100000}),
                             ('down0.5h', {'down': 0.5}), ('slots36', {'slots': 36}), ('findtrigger', {'unaff_find_trigger': True})]:
                jobs.append((name, rp, scr, ex, speed))
    t0 = time.time()
    with mp.Pool(8) as p: res = p.map(run, jobs)
    for name, rp, scr, speed, o in res:
        print(f"{speed} scr{scr} {str(rp):18s} {name:14s} profit {o['profit']:>9,.0f} spend {o['spend']:>9,.0f} broke {o['broke_h']:.2f} slots {o['slot_util']:.2f} swaps {o['swaps']:.1f} unlisted+held {o['over_cost']:>8,.0f} buyer cash {o['cash_b']:>8,.0f} buys {o['buys_sc']:.0f}/{o['buys_nx']:.0f} lostcash {o['lost_cash']:.0f}")
    print(time.time() - t0)
