"""Quick extreme-print metric on PRE-TEST data only (events truncated at T_CUTOFF): fat-finger flag off
(worst case: the model's own robustness), single prints (1 meso, 5x, 0.2x) and a burst of three 5x prints.
robust_metrics(kw) -> dict."""
import sys
import numpy as np
import pandas as pd
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice')
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')
from data import load_events, Events, T_CUTOFF, ONE_SECOND  # noqa: E402
import fair_v2  # noqa: E402

_C = {}


def _setup():
    if 'ev' in _C:
        return _C
    ev = load_events().truncate(T_CUTOFF)
    S0 = ev.sales
    rng = np.random.default_rng(11)
    busy = S0[(S0.t_known > T_CUTOFF - 1.2) & ~S0.fat_finger].key.value_counts()
    keys = list(rng.choice(sorted(busy[busy >= 25].index), min(50, int((busy >= 25).sum())), replace=False))
    picks = [(k, t0) for k in keys for t0 in rng.uniform(T_CUTOFF - 1.2, T_CUTOFF - 0.55, 2)]
    _C.update(ev=ev, S0=S0, picks=picks)
    return _C


def robust_metrics(kw, cases=('1meso', '5x', '0.2x', 'burst3_5x')):
    C = _setup()
    ev, S0 = C['ev'], C['S0']
    m = fair_v2.FairModel(**kw).fit(ev.truncate(T_CUTOFF - 0.5), T_CUTOFF - 0.5).prepare(ev)
    out = {c: [] for c in cases}
    sig = {c: [] for c in cases}
    sid = 10 ** 8
    for k, t0 in C['picks']:
        sk = S0[S0.key == k]
        tt = t0 + ONE_SECOND + np.r_[np.arange(0, 1, 1 / 144), np.arange(1, 12, 0.25)] / 24
        fa, sa = m.predict(k, tt)
        like = sk.iloc[max(np.searchsorted(sk.t_known.values, t0) - 1, 0)]
        med = np.median(sk[(sk.t_known < t0) & ~sk.fat_finger].lp.values[-30:])
        spec = {'1meso': [(t0, 0.0, 1)], '5x': [(t0, med + np.log10(5), 1)], '0.2x': [(t0, med - np.log10(5), 0)],
                'burst3_5x': [(t0 + j / 144, med + np.log10(5), 1) for j in range(3)]}
        for c in cases:
            rows = []
            for (t, lp, seen) in spec[c]:
                sid += 1
                r = like.copy()
                r['sale_id'], r['t_known'], r['lp'], r['price_each'], r['seen'], r['fat_finger'] = sid, t, lp, 10 ** lp, seen, False
                rows.append(r)
            S = pd.concat([S0, pd.DataFrame(rows)], ignore_index=True).sort_values(['t_known', 'sale_id']).reset_index(drop=True)
            g = fair_v2.FairModel.__new__(fair_v2.FairModel)
            g.__dict__.update(m.__dict__)
            g.prepare(Events(S, ev.quotes, ev.keys, t_known_max=ev.t_known_max))
            fb, sb = g.predict(k, tt)
            out[c].append(np.nanmax(np.abs(fb - fa)))
            sig[c].append(np.nanmax(np.abs(np.log(sb / sa))))
    r = {}
    for c in cases:
        x = np.array(out[c])
        r[f'rb_{c}_med'] = float(np.median(x))
        r[f'rb_{c}_p90'] = float(np.quantile(x, .9))
        r[f'rb_{c}_max'] = float(x.max())
        r[f'rbs_{c}_med'] = float(np.median(sig[c]))
    return r


if __name__ == '__main__':
    kw = eval(sys.argv[1]) if len(sys.argv) > 1 else {}
    for k, v in robust_metrics(kw).items():
        print(f'{k} {v:.4f}')
