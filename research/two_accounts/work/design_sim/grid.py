import sys, os, json, itertools, multiprocessing as mp, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scen import *
POOL = load_pool()
SEEDS = range(int(os.environ.get('SEEDS', 6)))
def run(args):
    fam, prm, speed, scr, slots, M, extra = args
    ph = phys_of(speed); phys = Phys(ph['h_piece'], ph['st_rate'], ph['kq'])
    if fam == 'disc': rule = rule_disc(*prm)
    elif fam == 'floor': rule = rule_floor(*prm)
    elif fam == 'cur': rule = rule_current(prm[0], ph['h_piece'], ph['H'])
    outs = [simulate(POOL, phys, rule, M=M, slots=slots, seed=s, **scen(scr), **extra) for s in SEEDS]
    keys = outs[0].keys()
    res = {k: float(np.mean([o[k] for o in outs])) for k in keys}
    res['profit_se'] = float(np.std([o['profit'] for o in outs]) / np.sqrt(len(outs)))
    res['profit_seeds'] = [float(o['profit']) for o in outs]
    return dict(fam=fam, prm=list(prm), speed=speed, scr=scr, slots=slots, M=M, extra=extra, **res)
if __name__ == '__main__':
    tag = sys.argv[1]
    jobs = []
    speeds = os.environ.get('SPEEDS', 'central').split(',')
    scrs = [int(x) for x in os.environ.get('SCRS', '1,2').split(',')]
    slotss = [int(x) for x in os.environ.get('SLOTS', '18').split(',')]
    Ms = [float(x) for x in os.environ.get('MS', '1e6').split(',')]
    extra = json.loads(os.environ.get('EXTRA', '{}'))
    fams = os.environ.get('FAMS', 'disc,floor,cur').split(',')
    cs = [round(x, 3) for x in np.arange(0.40, 0.8001, 0.025)]
    for speed, scr, slots, M in itertools.product(speeds, scrs, slotss, Ms):
        if 'disc' in fams:
            for a, b in itertools.product(cs, cs): jobs.append(('disc', (a, b), speed, scr, slots, M, extra))
        if 'floor' in fams:
            KS = [0, .1, .2, .3, .4, .5, .6, .8, 1.0, 1.3]; ANS = [0, 2000, 4000, 6000, 9000, 13000]; ASS = [0, 500, 1000, 2000, 4000]
            if os.environ.get('FINE'):
                KS = [0, .1, .15, .2, .25, .3, .35, .4, .5]; ANS = [3000, 5000, 7000, 9000, 11000, 13000, 16000, 20000]; ASS = [0, 500, 1000, 1500, 2000, 3000, 4000, 6000]
            if os.environ.get('GRIDJ'):
                KS, ANS, ASS = json.loads(os.environ['GRIDJ'])
            for k, an, asc in itertools.product(KS, ANS, ASS):
                jobs.append(('floor', (k, an, asc), speed, scr, slots, M, extra))
        if 'cur' in fams:
            for m_ in (5e5, 1e6, 2e6): jobs.append(('cur', (m_,), speed, scr, slots, M, extra))
    t0 = time.time()
    with mp.Pool(8) as p: res = p.map(run, jobs, chunksize=4)
    json.dump(res, open(os.path.join(S, f'grid_{tag}.json'), 'w'))
    print(tag, len(res), 'runs', round(time.time() - t0), 's')
