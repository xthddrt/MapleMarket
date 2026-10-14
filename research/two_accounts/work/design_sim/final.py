"""Fresh-seed validation of the proposed rule vs the current rule and the per-scenario grid best."""
import sys, os, json, itertools, multiprocessing as mp, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scen import *
POOL = load_pool()
H_REF = 6.93; K_REF = 0.175; ALPHA = 0.6; A_NX = 9000; A_SC = 2000; S2 = 1.72
def k_formula(scr, h, slots, M, use_h=True, use_slots=True):
    x = (S2 if scr == 2 else 1.0) * ((h / H_REF) if use_h else 1.0) * ((18 / slots) if use_slots else 1.0) / (M / 1e6)
    return K_REF * x ** ALPHA
SEEDS = range(100, 110)
def run(a):
    name, rp, speed, scr, slots, M = a
    ph = phys_of(speed); phys = Phys(ph['h_piece'], ph['st_rate'], ph['kq'])
    if rp == 'cur500': rule = rule_current(5e5, ph['h_piece'], ph['H'])
    elif rp == 'curM': rule = rule_current(M, ph['h_piece'], ph['H'])
    else: rule = rule_floor(*rp)
    o = [simulate(POOL, phys, rule, M=M, slots=slots, seed=s, **scen(scr)) for s in SEEDS]
    return dict(name=name, rp=str(rp), speed=speed, scr=int(scr), slots=int(slots), M=float(M), profit=float(np.mean([x['profit'] for x in o])),
                se=float(np.std([x['profit'] for x in o]) / np.sqrt(len(o))), spend=float(np.mean([x['spend'] for x in o])),
                broke=float(np.mean([x['broke_h'] for x in o])), buys_sc=float(np.mean([x['buys_sc'] for x in o])),
                buys_nx=float(np.mean([x['buys_nx'] for x in o])), swaps=float(np.mean([x['swaps'] for x in o])),
                slot_util=float(np.mean([x['slot_util'] for x in o])), seeds=[float(x['profit']) for x in o])
if __name__ == '__main__':
    grids = {}
    for f in ('fine', 'M', 's36'):
        r = pd.DataFrame(json.load(open(os.path.join(S, f'grid_{f}.json')))); r = r[r.fam == 'floor']
        for (sp, scr, sl, M), g in r.groupby(['speed', 'scr', 'slots', 'M']):
            grids[(sp, scr, sl, M)] = tuple(g.sort_values('profit').iloc[-1].prm)
    jobs = []
    for (sp, scr, sl, M), best in grids.items():
        h = phys_of(sp)['h_piece']
        kf = round(k_formula(scr, h, sl, M), 3)
        kfix = round(k_formula(scr, h, sl, M, use_h=False, use_slots=False), 3)
        k1 = round(K_REF * (S2 if scr == 2 else 1.0) ** ALPHA, 3)
        for name, rp in [('proposed (full formula)', (kf, A_NX, A_SC)), ('proposed (M, scrapers only)', (kfix, A_NX, A_SC)),
                         ('fixed k at M=1M', (k1, A_NX, A_SC)), ('current live (M=500k)', 'cur500'), ('current with real M', 'curM'),
                         ('grid best (in-sample)', best)]:
            jobs.append((name, rp, sp, scr, sl, M))
    t0 = time.time()
    with mp.Pool(8) as p: res = p.map(run, jobs)
    json.dump(res, open(os.path.join(S, 'final.json'), 'w'), default=float)
    df = pd.DataFrame(res)
    for (sp, scr, sl, M), g in df.groupby(['speed', 'scr', 'slots', 'M']):
        b = g[g.name == 'grid best (in-sample)'].profit.iloc[0]
        print(f"\n{sp} speed, {scr} scraper(s), {sl} slots, M {M/1e6:.1f}M")
        for x in g.itertuples():
            print(f"  {x.name:28s} {x.rp:24s} {x.profit:>10,.0f}/day ±{x.se:,.0f}  {x.profit / b:6.1%}  spend {x.spend:>9,.0f} broke {x.broke:.2f} buys sc/nx {x.buys_sc:.0f}/{x.buys_nx:.0f} swaps {x.swaps:.1f} slots {x.slot_util:.2f}")
    print(time.time() - t0)
