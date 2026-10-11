"""Pre-test folds shared by fairprice/validate.py (fair_v2, reproduces FAIR_V2.md) and work_v3/validate_v3.py
(fair_v3): one implementation of the folds, their queries, the scoring, the noise metrics, the step / ramp probes
and the paired bootstrap (code review 4.3). Never touches the test window.

Fold B: fit on events known before Tc - 0.5, score [Tc - 0.5, Tc);  Fold A: fit before Tc - 1.0, score
[Tc - 1.0, Tc - 0.5)  (Tc = T_CUTOFF = T_END - 0.5, the test start). The model is prepared on the events truncated
at the fold end and scored with evaluate.py's own metric functions: sales at t_known - 1 s (>= 10 non-fat-finger
sales of the key known), a 10-minute grid, NX 3 h blocks, hourly-move / excess-TV noise metrics, and probes on 12
busy non-NX keys from fold start + 4 h:
  step: all sales and quotes +0.1 log10 (+26 %) from t0;  ramp: +log10(1.3) * min((t - t0)/0.5 d, 1) (a linear
  +30 % over 12 h). Reported: the absorbed share (fair change / true change) at +1/2/4/6/8 h.

    folds = Folds(load_events)                     # load(): the full Events (bucketed or item-keyed)
    r, Sv = score(lambda: Model(**kw), folds, 'B', probes=('step', 'ramp'))
    d, lo, hi = paired(Sv, Sv_reference)
"""
import copy
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import evaluate as E  # noqa: E402
from data import Events, T_CUTOFF, ONE_SECOND  # noqa: E402

FOLDS = {'B': (T_CUTOFF - 0.5, T_CUTOFF), 'A': (T_CUTOFF - 1.0, T_CUTOFF - 0.5)}
HRS = np.array([1, 2, 4, 6, 8])
STEP = 0.1
RAMP = np.log10(1.3)
K_MIN = 10


class Folds:
    """The fold events (truncated at each fold's end) and fold queries, built once per process."""

    def __init__(self, load):
        self._load = load
        self._ev = {}

    def events(self, f=None):
        if 'ev' not in self._ev:
            self._ev['ev'] = self._load()
        if f is None:
            return self._ev['ev']
        if f not in self._ev:
            self._ev[f] = self._ev['ev'].truncate(FOLDS[f][1])
        return self._ev[f]

    def queries(self, f):
        """(sales queries, grid queries, flat (key, t), probe keys, probe t0) of fold f."""
        key = 'Q' + f
        if key not in self._ev:
            self._ev[key] = fold_queries(self.events(f), *FOLDS[f])
        return self._ev[key]


def fold_queries(ev, a, b):
    s = ev.sales[(ev.sales.t_known >= a) & (ev.sales.t_known < b)].copy()
    s['t'] = s.t_known - ONE_SECOND
    s['n_known'] = 0
    for k, g in s.groupby('key'):
        s.loc[g.index, 'n_known'] = ev.n_known_sales(k, g.t.values)
    sq = s[s.n_known >= K_MIN].copy()
    sq['block'] = np.clip(((sq.t_known - a) / 0.125).astype(int), 0, 3)
    grid_t = a + np.arange(int(round((b - a) * 144))) / 144
    rows = []
    for k in ev.all_keys():
        n = ev.n_known_sales(k, grid_t)
        rows += [(k, int(i), grid_t[i]) for i in np.flatnonzero(n >= K_MIN)]
    gq = pd.DataFrame(rows, columns=['key', 'k', 't'])
    gq['segment'] = gq.key.map(ev.keys.set_index('key').segment)
    flat = pd.concat([sq[['key', 't']], gq[['key', 't']]]).drop_duplicates().sort_values(['key', 't'])
    # probe keys: busy non-NX keys with sales before and after t0 (t0 = fold start + 4 h)
    t0 = a + 4 / 24
    ss = ev.sales[~ev.sales.fat_finger & (ev.sales.segment != 'Cash/NX')]
    pre = ss[(ss.t_known < t0) & (ss.t_known >= t0 - 0.5)].key.value_counts()
    post = ss[(ss.t_known >= t0) & (ss.t_known < t0 + 0.25)].key.value_counts()
    tot = ss[ss.t_known < t0].key.value_counts()
    c = pd.DataFrame({'pre': pre, 'post': post, 'tot': tot}).fillna(0)
    c = c[(c.tot >= 20) & (c.pre >= 5) & (c.post >= 5)].sort_values('post', ascending=False)
    return sq, gq, flat.reset_index(drop=True), list(c.index[:12]), t0


def predict_all(m, flat):
    out = []
    for k, g in flat.groupby('key', sort=False):
        fa, sg = m.predict(k, g.t.values)
        out.append(pd.DataFrame({'key': k, 't': g.t.values, 'fair_log10': fa, 'sigma_log10': sg}))
    return pd.concat(out, ignore_index=True)


def noise_metrics(G):
    m1, ex = [], []
    for k, g in G.groupby('key'):
        g = g.sort_values('k')
        if len(g) < 12 or not (np.diff(g.k.values) == 1).all():
            continue
        hourly = g.fair_log10.values[::6]
        d1 = np.abs(np.diff(hourly))
        w = len(g) / 72.0
        m1.append((d1 > np.log10(1.05)).sum() / w)
        ex.append((d1.sum() - abs(hourly[-1] - hourly[0])) / w)
    return {'moves1h12': float(np.mean(m1)), 'excessTV': float(np.median(ex))}


def shift_fn(kind, t0):
    if kind == 'step':
        return lambda t: np.where(t >= t0, STEP, 0.0)
    if kind == 'ramp':
        return lambda t: RAMP * np.clip((t - t0) / 0.5, 0, 1)
    raise ValueError(kind)


def probe(m, ev, keys, t0, kind):
    """Absorbed share of a genuine shift of all sales and quotes of `keys` (median over keys). Both copies are
    prepared on events with the same t_known_max (the fold end)."""
    sh = shift_fn(kind, t0)
    S, Qd = ev.sales.copy(), ev.quotes.copy()
    ms = S.key.isin(keys)
    S.loc[ms, 'lp'] += sh(S.loc[ms, 't_known'].values)
    mq = Qd.key.isin(keys)
    Qd.loc[mq, 'lp'] += sh(Qd.loc[mq, 't'].values)
    ev2 = Events(S, Qd, ev.keys, t_known_max=ev.t_known_max)
    times = t0 + HRS / 24
    g0, g1 = copy.copy(m), copy.copy(m)
    g0.prepare(ev)
    g1.prepare(ev2)
    fr = [(g1.predict(k, times)[0] - g0.predict(k, times)[0]) / sh(times) for k in keys]
    fr = np.nanmedian(np.array(fr), axis=0)
    return {f'{kind}{h}h': float(x) for h, x in zip(HRS, fr)}


def score(make, folds, f='B', probes=('step', 'ramp')):
    """Fit make() on the events known before fold f's start, prepare it on the fold, score. -> (row, Sv)."""
    a, b = FOLDS[f]
    sq, gq, flat, pkeys, t0 = folds.queries(f)
    ev = folds.events(f)
    t1 = time.time()
    m = make()
    m.fit(ev.truncate(a), a)
    m.prepare(ev)
    P = predict_all(m, flat)
    sec = time.time() - t1
    S = E._sale_table({'sales': sq}, P, 'lognormal')
    Sv = S[~S.missing]
    r = {'fold': f, 'n': len(S), 'n_missing': int(S.missing.sum())}
    acc = E._acc_cal(Sv)
    for x in ('medAE_pct', 'meanAE', 'bias_mean', 'cov1', 'cov2', 'IS80', 'pit_maxdev', 'med_sigma'):
        r[x] = acc[x]
    for nm, d in (('seen', Sv[Sv.seen == 1]), ('sofs', Sv[Sv.seen == 0])):
        r['medAE_' + nm] = E._acc_cal(d)['medAE_pct']
    for seg in ('Etc', 'Use', 'Cash/NX', 'Equip'):
        d = Sv[Sv.segment == seg]
        r['mAE_' + seg] = float(d.e.abs().mean())
        r['bias_' + seg] = float(d.e.mean())
    nx = Sv[Sv.segment == 'Cash/NX']
    r['nx_blocks'] = [round(float(x), 3) for x in nx.groupby('block').e.mean()]
    r['nx_bias'] = float(nx.e.mean())
    G = gq.merge(P, on=['key', 't'], how='left')
    sf, _ = E._smooth(G, 'fair_log10')
    ss, _ = E._smooth(G, 'sigma_log10', rel=True)
    r.update(step_p99=sf['step_p99'], tv12=sf['tv12_med'], jumps12=sf['jumps12_mean'], max_step=sf['max_step'],
             sig_jumps12=ss['jumps12_mean'], sig_step_p99=ss['step_p99'])
    r.update(noise_metrics(G))
    if pkeys:
        for kind in probes or ():
            r.update(probe(m, ev, pkeys, t0, kind))
    r['sec'] = round(sec, 1)
    if getattr(m, 'smult', None) is not None:
        r['smult'] = m.smult
    return r, Sv


def paired(Sa, Sb, n_boot=1000, seed=0):
    """mean over the sales scored by both of |e_a| - |e_b| and its 95% CI, items resampled. Both tables must come
    from the same fold of the same snapshot (cached references are stamped: validate_v3.reference)."""
    m = Sa[['sale_id', 'key', 'e']].merge(Sb[['sale_id', 'e']], on='sale_id', suffixes=('', '_b'))
    m['d'] = m.e.abs() - m.e_b.abs()
    per = m.groupby('key').agg(sd=('d', 'sum'), n=('d', 'size'))
    rng = np.random.default_rng(seed)
    w = rng.multinomial(len(per), np.full(len(per), 1 / len(per)), size=n_boot)
    st = (w @ per.sd.values) / (w @ per.n.values)
    return float(m.d.mean()), float(np.quantile(st, 0.025)), float(np.quantile(st, 0.975))
