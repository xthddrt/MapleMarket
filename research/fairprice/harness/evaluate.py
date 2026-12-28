"""Score a fair-price forecaster on the test window [T_END - 0.5, T_END].

    PY=<repo>/.venv/bin/python
    H=<repo>/research/fairprice/harness
    $PY $H/baselines.py                                         # B0, B1, B2 (run once; others compare to them)
    $PY $H/evaluate.py --module path/to/my_model.py --cls MyForecaster [--kwargs '{"half_life_h": 6}']
    $PY $H/evaluate.py --export-queries /path/queries.pkl       # the (key, t) list for offline predictions
    $PY $H/evaluate.py --predictions /path/preds.pkl --name my_model   # score a saved predictions file
    $PY $H/evaluate.py --compare                                # one table across everything scored

Outputs: harness/outputs/<name>/summary.md, summary.csv (long: section, group, metric, value), and the
per-query predictions (predictions.pkl, sale_errors.pkl). harness/outputs/comparison.{md,csv}. The folder is per
snapshot: outputs_<MM_TAG> for a tagged snapshot, under MM_WORK/harness when MM_WORK is set. The meta rows record
the window (T_START, T_END) and the snapshot; a baseline is paired only when it was scored on the same window and
exactly the same test sales, and --compare leaves out runs from another window (code review 1.8).

What is scored (only keys with >= 10 non-fat-finger sales known strictly before the evaluation time):
  ACCURACY     every test sale, prediction at t = seen_at - 1 s; error e = log10(price_each) - fair_log10.
               median / mean |e| (also as %: 10**|e| - 1), bias (mean and median e), share |e| > log10 2;
               by kind (seen = sold/partial, sofs = sold_on_first_sight) and segment; per-item paired
               bootstrap (items resampled) of mean(|e| - |e_baseline|), and the share of items won.
  CALIBRATION  coverage of fair*10^(+-sigma), +-2 sigma (targets 68.3 / 95.4 %), PIT = Phi(e/sigma) in 10
               bins (max deviation from 10 %, lowest/highest bin), mean 80 % interval score (log10 units;
               Gneiting-Raftery: width + 10*miss distance), median sigma (sharpness).
  SMOOTHNESS   10-minute grid over the window (73 points) for every key eligible at the point: per-step
               |delta fair| median / p95 / p99, total variation per key per 12 h, steps with a jump
               > log10(1.05) per key per 12 h, the largest step; sigma: the same, a sigma "jump" is a
               step > 10 % of the previous sigma.
               EVENT SENSITIVITY: at isolated event instants of a key (no other event of that key within
               1 s), |fair(t_e + 1 s) - fair(t_e - 1 s)|, by type: sale_only (one new sale),
               quote_add_only (one new quote reading of a lineage not in the book), quote_remove_only (a
               reading superseded with no re-observation of its lineage), sale_with_removal (a sold row:
               the sale plus its quote leaving). Sampled up to 2,000 instants per type (seed 0).
  TRACKING     Cash/NX sales: mean and median signed error by 3-hour block of the window.
  CAUSALITY    100 random (key, t) of the sale/grid queries: a shallow copy of the fitted forecaster is
               prepare()d on events.truncate(t) and must give the same fair and sigma (|diff| <= 1e-9).
               For 5 of them (spread over the window, the latest included) the copy is also REFITTED:
               fit(events.truncate(t), T_CUTOFF) then prepare, so constants fitted on data after T_CUTOFF
               show up as a difference too (n_refit / n_refit_fail; code review 1.6).

Saved predictions format (for --predictions): a pickle/CSV with columns key, t, fair_log10, sigma_log10
covering every row of --export-queries (extra rows ignored); optional columns mean_mesos, sd_mesos with
--dist normal_mesos. The causality audit cannot run on a file (reported as not run).
"""
import argparse
import copy
import importlib.util
import json
import os
import sys
import time

import numpy as np
import pandas as pd
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import data  # noqa: E402
from data import load_events, T_START, T_END, T_CUTOFF, ONE_SECOND  # noqa: E402
import mm_paths  # noqa: E402  (data.py put research/ on sys.path)

_SUFFIX = '_' + mm_paths.TAG if mm_paths.TAG else ''
OUT = os.path.join(mm_paths.work_dir(HERE, 'harness'), 'outputs' + _SUFFIX)          # per snapshot (MM_TAG)
QCACHE = os.path.join(mm_paths.work_dir(HERE, 'harness'), 'cache' + _SUFFIX, 'queries.pkl')   # MM_TAG
QVERSION = 'queries v1 / ' + data.EVENTS_VERSION    # what the queries cache is built from (its stamp)
N_REFIT = 5                               # causality audit points that also refit the forecaster
K_MIN = 10
GRID_STEP = 1 / 144                       # 10 minutes
N_GRID = 73
JUMP = np.log10(1.05)
SIGMA_JUMP_REL = 0.10
Z80 = norm.ppf(0.9)
BLOCK = 0.125                             # 3 h
EVENT_SAMPLE = 2000
BASELINE_NAMES = ['B0_owner_mean_std', 'B1_median20', 'B2_spec_blend']
EVENT_TYPES = ['sale_only', 'quote_add_only', 'quote_remove_only', 'sale_with_removal']


# ============================================================== queries
def _event_points(ev, keys):
    tol = 0.5 * ONE_SECOND
    s = ev.sales[(ev.sales.t_known >= T_START - 1) & ev.sales.key.isin(keys)]
    q = ev.quotes[ev.quotes.key.isin(keys)].sort_values(['key', 'lineage_id', 't'])
    g = q.groupby(['key', 'lineage_id'], sort=False)
    prev_vu, prev_lp, next_t = g.valid_until.shift(1), g.lp.shift(1), g.t.shift(-1)
    refresh = (prev_vu - q.t).abs() < tol
    new = ~refresh
    reprice = refresh & (q.lp != prev_lp)
    removal = q.valid_until.notna() & ~((next_t - q.valid_until).abs() < tol)
    pts = pd.concat([
        pd.DataFrame({'key': s.key.values, 't': s.t_known.values, 'n_sale': 1}),
        pd.DataFrame({'key': q.key.values[new.values], 't': q.t.values[new.values], 'n_add': 1}),
        pd.DataFrame({'key': q.key.values[reprice.values], 't': q.t.values[reprice.values], 'n_reprice': 1}),
        pd.DataFrame({'key': q.key.values[removal.values], 't': q.valid_until.values[removal.values], 'n_rem': 1}),
    ]).fillna(0)
    pts['ts'] = np.round(pts.t.values * 86400).astype(np.int64)
    p = pts.groupby(['key', 'ts']).agg(t=('t', 'min'), n_sale=('n_sale', 'sum'), n_add=('n_add', 'sum'),
                                       n_reprice=('n_reprice', 'sum'), n_rem=('n_rem', 'sum')).reset_index()
    p = p.sort_values(['key', 'ts'])
    gap_prev = p.groupby('key').ts.diff()
    gap_next = -p.groupby('key').ts.diff(-1)
    p['isolated'] = ~(gap_prev <= 1) & ~(gap_next <= 1)
    p = p[(p.t >= T_START) & (p.t < T_END) & p.isolated]
    c = p[['n_sale', 'n_add', 'n_reprice', 'n_rem']].values
    sig = [tuple(r) for r in (c > 0).astype(int) * np.minimum(c, 2)]
    tmap = {(1, 0, 0, 0): 'sale_only', (0, 1, 0, 0): 'quote_add_only', (0, 0, 0, 1): 'quote_remove_only',
            (1, 0, 0, 1): 'sale_with_removal'}
    p['etype'] = [tmap.get(x, 'other') for x in sig]
    return p[p.etype != 'other']


def _events_id(ev):
    """What the queries are built from, beyond the snapshot: which events (bucketed or item keys, truncation)."""
    import hashlib
    keys = '\n'.join(sorted(map(str, ev.keys.key)))
    return json.dumps({'sales': len(ev.sales), 'quotes': len(ev.quotes), 't_known_max': ev.t_known_max,
                       'keys': hashlib.sha1(keys.encode()).hexdigest()[:16]}, sort_keys=True)


def build_queries(ev, rebuild=False):
    """The query set (cached in QCACHE, stamped with the snapshot's fingerprint and the events it was built from:
    rebuilt when either differs, e.g. item-keyed events handed a bucketed cache)."""
    Q = data.cached(QCACHE, f'{QVERSION} / {_events_id(ev)}', lambda: _build_queries(ev), rebuild=rebuild)
    if not set(Q['flat'].key) <= set(ev.keys.key):          # (raise, not assert: holds under python -O)
        raise AssertionError(f'{QCACHE}: queries for keys these events do not have')
    return Q


def check_window(ev, Q):
    """The events end by T_END (data.check_window) and the queries lie in [T_START - 1 s, T_END] (raise,
    not assert: holds under python -O). Catches a cache built from another snapshot or window (code review 2.3)."""
    data.check_window(ev.sales, ev.quotes)
    s, g = Q['sales'], Q['grid']
    if len(s) and not (s.t.min() >= T_START - ONE_SECOND - 1e-9 and s.t_known.max() <= T_END + 1e-9):
        raise AssertionError(f'test sales span [{s.t.min():.6f}, {s.t_known.max():.6f}], the window is '
                             f'[{T_START:.6f}, {T_END:.6f}]')
    if len(g) and not (abs(g.t.min() - T_START) < ONE_SECOND and g.t.max() <= T_END + 1e-9):
        raise AssertionError(f'grid spans [{g.t.min():.6f}, {g.t.max():.6f}], the window [{T_START:.6f}, {T_END:.6f}]')
    if Q['flat'].t.max() > T_END + ONE_SECOND + 1e-9:
        raise AssertionError('a query lies after T_END + 1 s')


def _build_queries(ev):
    s = ev.sales[(ev.sales.t_known >= T_START) & (ev.sales.t_known <= T_END)].copy()
    s['t'] = s.t_known - ONE_SECOND
    s['n_known'] = 0
    for k, g in s.groupby('key'):
        s.loc[g.index, 'n_known'] = ev.n_known_sales(k, g.t.values)
    sq = s[s.n_known >= K_MIN].copy()
    sq['block'] = np.clip(((sq.t_known - T_START) / BLOCK).astype(int), 0, 3)
    sq = sq[['sale_id', 'key', 't', 't_known', 'lp', 'price_each', 'kind', 'seen', 'segment', 'fat_finger',
             'block', 'n_known']].reset_index(drop=True)

    grid_t = T_START + np.arange(N_GRID) * GRID_STEP
    rows = []
    for k in ev.all_keys():
        n = ev.n_known_sales(k, grid_t)
        ok = np.flatnonzero(n >= K_MIN)
        for i in ok:
            rows.append((k, int(i), grid_t[i]))
    gq = pd.DataFrame(rows, columns=['key', 'k', 't'])
    gq['segment'] = gq.key.map(ev.keys.set_index('key').segment)

    elig_keys = set(gq.key) | set(sq.key)
    p = _event_points(ev, elig_keys)
    p['n_known'] = 0
    for k, g in p.groupby('key'):
        p.loc[g.index, 'n_known'] = ev.n_known_sales(k, g.t.values - ONE_SECOND)
    p = p[p.n_known >= K_MIN]
    rng = np.random.default_rng(0)
    parts = []
    for et, g in p.groupby('etype'):
        parts.append(g.iloc[np.sort(rng.choice(len(g), min(len(g), EVENT_SAMPLE), replace=False))]
                     .assign(n_population=len(g)))
    eq = pd.concat(parts).reset_index(drop=True)[['key', 't', 'etype', 'n_sale', 'n_add', 'n_rem', 'n_population']]
    eq['event_id'] = np.arange(len(eq))
    eq['t_pre'] = eq.t - ONE_SECOND
    eq['t_post'] = eq.t + ONE_SECOND

    flat = pd.concat([sq[['key', 't']], gq[['key', 't']], eq[['key', 't_pre']].rename(columns={'t_pre': 't'}),
                      eq[['key', 't_post']].rename(columns={'t_post': 't'})]).drop_duplicates()
    flat = flat.sort_values(['key', 't']).reset_index(drop=True)
    return {'sales': sq, 'grid': gq, 'events': eq, 'flat': flat}


# ============================================================== running a forecaster
def run_forecaster(f, ev, flat, verbose=True):
    t0 = time.time()
    out = []
    full = getattr(f, 'dist', 'lognormal') == 'normal_mesos'
    for k, g in flat.groupby('key', sort=False):
        times = g.t.values
        if full:
            fair, sig, mu, sd = f.predict_full(k, times)
            out.append(pd.DataFrame({'key': k, 't': times, 'fair_log10': fair, 'sigma_log10': sig,
                                     'mean_mesos': mu, 'sd_mesos': sd}))
        else:
            fair, sig = f.predict(k, times)
            out.append(pd.DataFrame({'key': k, 't': times, 'fair_log10': np.asarray(fair, float),
                                     'sigma_log10': np.asarray(sig, float)}))
    P = pd.concat(out, ignore_index=True)
    if verbose:
        print(f'  predicted {len(P):,} (key, t) for {flat.key.nunique()} keys in {time.time() - t0:.1f} s')
    return P, time.time() - t0


def _fresh_copy(f):
    """A shallow copy whose parameter / fit-info dicts are its own (a refit must not write into f's)."""
    g = copy.copy(f)
    for a in ('p', 'fit_info'):
        if isinstance(getattr(g, a, None), dict):
            setattr(g, a, dict(getattr(g, a)))
    return g


def causality_audit(f, ev, Q, P, n=100, seed=1, n_refit=N_REFIT):
    rng = np.random.default_rng(seed)
    pool = pd.concat([Q['sales'][['key', 't']], Q['grid'][['key', 't']]]).drop_duplicates().reset_index(drop=True)
    pick = pool.iloc[rng.choice(len(pool), min(n, len(pool)), replace=False)].sort_values('t')
    ref = P.set_index(['key', 't'])
    fails, maxd = [], 0.0
    # refit points: spread over the queries at or after T_CUTOFF (the latest included; a sale query at
    # t_known - 1 s may sit up to 1 s before T_CUTOFF, where a refit would see less than the fit did)
    late = np.flatnonzero(pick.t.values >= T_CUTOFF)
    refit_at = set(late[np.unique(np.linspace(len(late) - 1, 0, min(n_refit, len(late))).round().astype(int))]
                   .tolist()) if len(late) else set()
    n_refit_done, refit_fails, refit_maxd = 0, [], 0.0
    t_fit = (getattr(f, 'fit_info', None) or {}).get('t_cutoff')
    if t_fit is not None and t_fit > pick.t.min() + ONE_SECOND + 1e-9:   # constants fitted after a query time
        raise AssertionError(f'{f.name}: fitted on data before {t_fit:.6f}, queried from {pick.t.min():.6f}')
    t0 = time.time()
    for j, (k, t) in enumerate(zip(pick.key, pick.t)):
        refit = j in refit_at
        g = _fresh_copy(f) if refit else copy.copy(f)
        evt = ev.truncate(t)
        if refit:
            g.fit(evt, T_CUTOFF)
        g.prepare(evt)
        if getattr(f, 'dist', 'lognormal') == 'normal_mesos':
            a, b = g.predict_full(k, np.array([t]))[:2]
        else:
            a, b = g.predict(k, np.array([t]))
        r = ref.loc[(k, t)]
        d = []
        for x, y in ((a[0], r.fair_log10), (b[0], r.sigma_log10)):
            if np.isnan(x) and np.isnan(y):
                d.append(0.0)
            elif np.isnan(x) or np.isnan(y):
                d.append(np.inf)
            else:
                d.append(abs(float(x) - float(y)))
        maxd = max(maxd, max(d))
        if max(d) > 1e-9:
            fails.append((k, t, max(d)))
        if refit:
            n_refit_done += 1
            refit_maxd = max(refit_maxd, max(d))
            if max(d) > 1e-9:
                refit_fails.append((k, t, max(d)))
    f.prepare(ev)
    return {'n_checked': len(pick), 'n_fail': len(fails), 'max_abs_diff': maxd, 'n_refit': n_refit_done,
            'n_refit_fail': len(refit_fails), 'refit_max_abs_diff': refit_maxd,
            'seconds': round(time.time() - t0, 1), 'examples': fails[:5]}


# ============================================================== metrics
def _sale_table(Q, P, dist):
    s = Q['sales'].merge(P, on=['key', 't'], how='left')
    s['missing'] = ~(np.isfinite(s.fair_log10) & np.isfinite(s.sigma_log10) & (s.sigma_log10 > 0))
    s['e'] = s.lp - s.fair_log10
    if dist == 'normal_mesos':
        ok = np.isfinite(s.mean_mesos) & np.isfinite(s.sd_mesos) & (s.sd_mesos > 0)
        s['missing'] = ~ok | ~np.isfinite(s.fair_log10)
        z = (s.price_each - s.mean_mesos) / s.sd_mesos
        lo = np.log10(np.maximum(s.mean_mesos - Z80 * s.sd_mesos, 1e-3))
        hi = np.log10(s.mean_mesos + Z80 * s.sd_mesos)
    else:
        z = s.e / s.sigma_log10
        lo = s.fair_log10 - Z80 * s.sigma_log10
        hi = s.fair_log10 + Z80 * s.sigma_log10
    s['z'] = z
    s['pit'] = norm.cdf(z)
    s['is80'] = (hi - lo) + (2 / 0.2) * np.maximum(lo - s.lp, 0) + (2 / 0.2) * np.maximum(s.lp - hi, 0)
    return s


def _acc_cal(d):
    if len(d) == 0:
        return {}
    ae = d.e.abs()
    pit = np.histogram(d.pit, bins=10, range=(0, 1))[0] / len(d)
    return {'n': len(d), 'medAE': ae.median(), 'medAE_pct': 100 * (10 ** ae.median() - 1),
            'meanAE': ae.mean(), 'meanAE_pct': 100 * (10 ** ae.mean() - 1),
            'bias_mean': d.e.mean(), 'bias_median': d.e.median(), 'share_AE_gt_2x': (ae > np.log10(2)).mean(),
            'cov1': 100 * (d.z.abs() <= 1).mean(), 'cov2': 100 * (d.z.abs() <= 2).mean(),
            'pit_maxdev': 100 * np.abs(pit - 0.1).max(), 'pit_low': 100 * pit[0], 'pit_high': 100 * pit[-1],
            'IS80': d.is80.mean(), 'med_sigma': d.sigma_log10.median()}


def run_window(name):
    """(T_START, T_END) recorded in a scored run's meta rows, or None (a run from before they were written)."""
    f = os.path.join(OUT, name, 'summary.csv')
    if not os.path.exists(f):
        return None
    R = pd.read_csv(f)
    m = R[R.section == 'meta'].set_index('metric').value
    try:
        return float(m['T_START']), float(m['T_END'])
    except (KeyError, TypeError, ValueError):
        return None


def same_window(w):
    """A recorded run window (T_START, T_END) is this snapshot's: both ends within a second."""
    return w is not None and abs(w[0] - T_START) <= ONE_SECOND and abs(w[1] - T_END) <= ONE_SECOND


def _not_comparable(bname, S):
    """Why baseline `bname` cannot be paired with sale table S (None = it can): another window, or not exactly
    the same test sales (a bootstrap over the intersection would compare different samples)."""
    w = run_window(bname)
    if w is None:
        return 'no window recorded'
    if not same_window(w):
        return f'window [{w[0]:.6f}, {w[1]:.6f}], this one [{T_START:.6f}, {T_END:.6f}]'
    b = pd.read_pickle(os.path.join(OUT, bname, 'sale_errors.pkl'))
    if set(b.sale_id) != set(S.sale_id):
        return f'{len(set(b.sale_id) ^ set(S.sale_id))} test sales differ'
    return None


def _bootstrap(a, b, n_boot=2000, seed=0):
    """a, b: sale tables (same sales). mean over sales of |e_a| - |e_b|, items resampled."""
    m = a[['sale_id', 'key', 'e']].merge(b[['sale_id', 'e']], on='sale_id', suffixes=('', '_b'))
    m = m[np.isfinite(m.e) & np.isfinite(m.e_b)]
    m['d'] = m.e.abs() - m.e_b.abs()
    per = m.groupby('key').agg(sd=('d', 'sum'), n=('d', 'size'),
                               medA=('e', lambda x: x.abs().median()), medB=('e_b', lambda x: x.abs().median()))
    rng = np.random.default_rng(seed)
    w = rng.multinomial(len(per), np.full(len(per), 1 / len(per)), size=n_boot)
    stat = (w @ per.sd.values) / (w @ per.n.values)
    return {'n_sales': len(m), 'n_items': len(per), 'mean_diff': m.d.sum() / len(m),
            'ci_lo': np.quantile(stat, 0.025), 'ci_hi': np.quantile(stat, 0.975),
            'items_won_pct': 100 * (per.medA < per.medB).mean(), 'items_tied_pct': 100 * (per.medA == per.medB).mean()}


def _steps(G, col):
    G = G.sort_values(['key', 'k'])
    d = G.groupby('key')[col].diff()
    kd = G.groupby('key').k.diff()
    prev = G.groupby('key')[col].shift(1)
    ok = (kd == 1) & np.isfinite(d)
    return G.assign(d=d.abs(), prev=prev)[ok]


def _smooth(G, col, rel=False):
    st = _steps(G, col)
    if len(st) == 0:
        return {}, st
    jump = (st.d > SIGMA_JUMP_REL * st.prev) if rel else (st.d > JUMP)
    st = st.assign(jump=jump)
    per = st.groupby('key').agg(n=('d', 'size'), tv=('d', 'sum'), j=('jump', 'sum'))
    per['tv12'] = per.tv * 72 / per.n
    per['j12'] = per.j * 72 / per.n
    i = st.d.idxmax()
    r = {'keys': len(per), 'steps': len(st), 'step_med': st.d.median(), 'step_p95': st.d.quantile(.95),
         'step_p99': st.d.quantile(.99), 'step_mean': st.d.mean(), 'tv12_med': per.tv12.median(),
         'tv12_mean': per.tv12.mean(), 'jumps12_mean': per.j12.mean(), 'jumps12_med': per.j12.median(),
         'keys_with_jump_pct': 100 * (per.j > 0).mean(), 'jump_step_pct': 100 * st.jump.mean(),
         'max_step': st.d.max(), 'max_step_key': st.loc[i, 'key'], 'max_step_t': st.loc[i, 'k']}
    return r, st.assign(segment=st.key.map(G.drop_duplicates('key').set_index('key').segment))


def evaluate(name, P, ev, Q, dist='lognormal', audit=None, runtime=None, baselines=None):
    os.makedirs(os.path.join(OUT, name), exist_ok=True)
    rows = []

    def put(section, group, d):
        for m, v in d.items():
            rows.append((section, group, m, v))

    S = _sale_table(Q, P, dist)
    n_missing = int(S.missing.sum())
    Sv = S[~S.missing]
    put('meta', 'all', {'name': name, 'dist': dist, 'n_test_sales_eligible': len(S), 'n_missing': n_missing,
                        'predict_seconds': runtime if runtime is not None else np.nan,
                        'T_START': repr(float(T_START)), 'T_END': repr(float(T_END)),
                        'snapshot': os.path.basename(os.path.realpath(mm_paths.DB)), 'tag': mm_paths.TAG})
    groups = [('all', Sv), ('seen', Sv[Sv.seen == 1]), ('sofs', Sv[Sv.seen == 0])]
    groups += [(seg, Sv[Sv.segment == seg]) for seg in ['Etc', 'Use', 'Cash/NX', 'Equip', 'Setup']]
    groups += [('no_fat_finger', Sv[~Sv.fat_finger])]
    for gname, d in groups:
        put('sales', gname, _acc_cal(d))
    # tracking: Cash/NX by 3 h block (+ the rest for reference)
    for seg_name, d in (('Cash/NX', Sv[Sv.segment == 'Cash/NX']), ('non-NX', Sv[Sv.segment != 'Cash/NX'])):
        for b in range(4):
            x = d[d.block == b]
            put('tracking', f'{seg_name} block{b} (h {3 * b}-{3 * b + 3})',
                {'n': len(x), 'mean_err': x.e.mean(), 'median_err': x.e.median(), 'meanAE': x.e.abs().mean()})
    # baselines
    for bname in baselines or []:
        fpath = os.path.join(OUT, bname, 'sale_errors.pkl')
        if bname == name or not os.path.exists(fpath):
            continue
        why = _not_comparable(bname, S)
        if why:
            print(f'  vs {bname}: skipped ({why}); re-score it on this window', file=sys.stderr)
            put('vs_baseline_skipped', bname, {'reason': why})
            continue
        put('vs_baseline', bname, _bootstrap(Sv, pd.read_pickle(fpath)))
    # smoothness
    G = Q['grid'].merge(P, on=['key', 't'], how='left')
    for col, rel in (('fair_log10', False), ('sigma_log10', True)):
        r, st = _smooth(G, col, rel)
        put('smooth_' + ('fair' if col == 'fair_log10' else 'sigma'), 'all', r)
        if col == 'fair_log10' and len(st):
            for seg, x in st.groupby('segment'):
                per = x.groupby('key').agg(n=('d', 'size'), tv=('d', 'sum'), j=('jump', 'sum'))
                put('smooth_fair', seg, {'keys': len(per), 'step_p95': x.d.quantile(.95),
                                         'tv12_med': (per.tv * 72 / per.n).median(),
                                         'jumps12_mean': (per.j * 72 / per.n).mean()})
    # event sensitivity
    E = Q['events']
    Pi = P.set_index(['key', 't'])
    pre = Pi.reindex(pd.MultiIndex.from_arrays([E.key, E.t_pre]))
    post = Pi.reindex(pd.MultiIndex.from_arrays([E.key, E.t_post]))
    E = E.assign(df=np.abs(post.fair_log10.values - pre.fair_log10.values),
                 ds=np.abs(post.sigma_log10.values - pre.sigma_log10.values))
    for et in EVENT_TYPES:
        x = E[(E.etype == et) & np.isfinite(E.df)]
        npop = E.loc[E.etype == et, 'n_population'].max() if 'n_population' in E else np.nan
        put('event', et, {'n': len(x), 'n_population': npop, 'dfair_med': x.df.median(), 'dfair_p90': x.df.quantile(.9),
                          'dfair_mean': x.df.mean(), 'dfair_gt_5pct': 100 * (x.df > JUMP).mean(),
                          'dfair_zero_pct': 100 * (x.df < 1e-12).mean(), 'dsigma_med': x.ds.median(),
                          'dsigma_p90': x.ds.quantile(.9)})
    if audit is not None:
        put('causality', 'audit', {k: v for k, v in audit.items() if k != 'examples'})
        if audit['examples']:
            put('causality', 'audit', {'examples': json.dumps([(k, round(t, 6), d) for k, t, d in audit['examples']])})
    else:
        put('causality', 'audit', {'n_checked': 0, 'note': 'not run'})

    R = pd.DataFrame(rows, columns=['section', 'group', 'metric', 'value'])
    R.to_csv(os.path.join(OUT, name, 'summary.csv'), index=False)
    S.to_pickle(os.path.join(OUT, name, 'sale_errors.pkl'))
    P.to_pickle(os.path.join(OUT, name, 'predictions.pkl'))
    md = _markdown(name, R)
    with open(os.path.join(OUT, name, 'summary.md'), 'w') as f:
        f.write(md)
    return R, md


# ============================================================== markdown
def _fmt(v):
    if isinstance(v, (float, np.floating)):
        if not np.isfinite(v):
            return '-'
        a = abs(v)
        return f'{v:.0f}' if a >= 1000 else f'{v:.1f}' if a >= 10 else f'{v:.3f}' if a >= 0.01 or a == 0 else f'{v:.2e}'
    return str(v)


def _md_table(df):
    cols = list(df.columns)
    out = ['| ' + ' | '.join(map(str, cols)) + ' |', '|' + '---|' * len(cols)]
    for _, r in df.iterrows():
        out.append('| ' + ' | '.join(_fmt(r[c]) for c in cols) + ' |')
    return '\n'.join(out)


def _wide(R, section, metrics=None):
    x = R[R.section == section]
    if not len(x):
        return None
    w = x.pivot_table(index='group', columns='metric', values='value', aggfunc='first', sort=False)
    w = w[[m for m in (metrics or list(dict.fromkeys(x.metric))) if m in w.columns]]
    return w.reset_index()


def _markdown(name, R):
    meta = R[R.section == 'meta'].set_index('metric').value
    parts = [f'# {name}\n', f"dist: {meta.get('dist')}; eligible test sales: {meta.get('n_test_sales_eligible')}; "
             f"missing predictions: {meta.get('n_missing')}; predict time: {_fmt(meta.get('predict_seconds'))} s\n"]
    spec = [('Accuracy and calibration on test sales (log10 units; *_pct = %)', 'sales',
             ['n', 'medAE', 'medAE_pct', 'meanAE', 'meanAE_pct', 'bias_mean', 'bias_median', 'share_AE_gt_2x',
              'cov1', 'cov2', 'pit_maxdev', 'pit_low', 'pit_high', 'IS80', 'med_sigma']),
            ('Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better', 'vs_baseline',
             ['n_sales', 'n_items', 'mean_diff', 'ci_lo', 'ci_hi', 'items_won_pct', 'items_tied_pct']),
            ('Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)', 'smooth_fair',
             ['keys', 'steps', 'step_med', 'step_p95', 'step_p99', 'tv12_med', 'tv12_mean', 'jumps12_mean',
              'jumps12_med', 'keys_with_jump_pct', 'jump_step_pct', 'max_step', 'max_step_key', 'max_step_t']),
            ('Smoothness of sigma (jump = step > 10 % of sigma)', 'smooth_sigma',
             ['keys', 'steps', 'step_med', 'step_p95', 'step_p99', 'tv12_med', 'tv12_mean', 'jumps12_mean',
              'keys_with_jump_pct', 'jump_step_pct', 'max_step', 'max_step_key']),
            ('Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)', 'event',
             ['n', 'n_population', 'dfair_med', 'dfair_p90', 'dfair_mean', 'dfair_gt_5pct', 'dfair_zero_pct', 'dsigma_med',
              'dsigma_p90']),
            ('Tracking: signed error (price - fair) by 3 h block', 'tracking',
             ['n', 'mean_err', 'median_err', 'meanAE']),
            ('Causality audit', 'causality', None)]
    for title, sec, metrics in spec:
        w = _wide(R, sec, metrics)
        if w is not None:
            parts.append(f'\n## {title}\n\n{_md_table(w)}\n')
    return '\n'.join(parts)


# ============================================================== comparison across forecasters
HEADLINE = [('sales', 'all', 'n'), ('meta', 'all', 'n_missing'), ('sales', 'all', 'medAE_pct'),
            ('sales', 'seen', 'medAE_pct'), ('sales', 'sofs', 'medAE_pct'), ('sales', 'all', 'meanAE'),
            ('sales', 'all', 'bias_mean'), ('sales', 'all', 'cov1'), ('sales', 'all', 'cov2'),
            ('sales', 'all', 'IS80'), ('sales', 'all', 'pit_maxdev'), ('sales', 'all', 'med_sigma'),
            ('smooth_fair', 'all', 'step_p95'), ('smooth_fair', 'all', 'step_p99'),
            ('smooth_fair', 'all', 'tv12_med'), ('smooth_fair', 'all', 'jumps12_mean'),
            ('smooth_fair', 'all', 'max_step'), ('smooth_sigma', 'all', 'step_p95'),
            ('smooth_sigma', 'all', 'jumps12_mean'), ('event', 'sale_only', 'dfair_mean'), ('event', 'sale_only', 'dfair_gt_5pct'),
            ('event', 'quote_add_only', 'dfair_mean'), ('event', 'quote_add_only', 'dfair_gt_5pct'),
            ('event', 'quote_remove_only', 'dfair_mean'), ('event', 'quote_remove_only', 'dfair_gt_5pct'),
            ('event', 'sale_with_removal', 'dfair_mean'),
            ('tracking', 'Cash/NX block0 (h 0-3)', 'mean_err'), ('tracking', 'Cash/NX block1 (h 3-6)', 'mean_err'),
            ('tracking', 'Cash/NX block2 (h 6-9)', 'mean_err'), ('tracking', 'Cash/NX block3 (h 9-12)', 'mean_err'),
            ('vs_baseline', 'B1_median20', 'mean_diff'),
            ('vs_baseline', 'B2_spec_blend', 'mean_diff'), ('vs_baseline', 'B2_spec_blend', 'ci_lo'),
            ('vs_baseline', 'B2_spec_blend', 'ci_hi'), ('vs_baseline', 'B2_spec_blend', 'items_won_pct'), ('causality', 'audit', 'n_fail'),
            ('causality', 'audit', 'n_refit_fail'),
            ('meta', 'all', 'predict_seconds')]


def compare():
    """One table over every run scored on THIS window (runs without a recorded window, or from another, are
    listed and left out)."""
    rows, skipped = [], []
    for name in sorted(os.listdir(OUT)):
        f = os.path.join(OUT, name, 'summary.csv')
        if not os.path.exists(f):
            continue
        w = run_window(name)
        if not same_window(w):
            skipped.append(name)
            continue
        R = pd.read_csv(f)
        idx = {(a, b, c): v for a, b, c, v in R.itertuples(index=False)}
        r = {'forecaster': name}
        for sec, grp, m in HEADLINE:
            v = idx.get((sec, grp, m), np.nan)
            try:
                v = float(v)
            except (TypeError, ValueError):
                pass
            short = {'Cash/NX block0 (h 0-3)': 'NX_b0', 'Cash/NX block1 (h 3-6)': 'NX_b1',
                     'Cash/NX block2 (h 6-9)': 'NX_b2', 'Cash/NX block3 (h 9-12)': 'NX_b3'}.get(grp, grp)
            r[f'{sec}.{short}.{m}'.replace('smooth_', 's_').replace('vs_baseline.', 'vs.')] = v
        rows.append(r)
    if skipped:
        print(f'left out (another window, or none recorded): {", ".join(skipped)}', file=sys.stderr)
    if not rows:
        print('nothing scored on this window', file=sys.stderr)
        return pd.DataFrame()
    C = pd.DataFrame(rows)
    C.to_csv(os.path.join(OUT, 'comparison.csv'), index=False)
    T = C.set_index('forecaster').T.reset_index().rename(columns={'index': 'metric'})
    with open(os.path.join(OUT, 'comparison.md'), 'w') as f:
        f.write('# Fair-price forecasters: headline comparison\n\n'
                f'Window [{T_START:.6f}, {T_END:.6f}] of {os.path.basename(os.path.realpath(mm_paths.DB))}'
                + (f'; left out (another window): {", ".join(skipped)}' if skipped else '') + '\n\n'
                + _md_table(T) + '\n')
    print(_md_table(T))
    return C


# ============================================================== entry points
def run(f, baselines=BASELINE_NAMES, audit_n=100, name=None, verbose=True):
    """Fit, prepare, predict all queries, audit, score. Returns (summary DataFrame, markdown)."""
    name = name or f.name
    ev = load_events()
    Q = build_queries(ev)
    check_window(ev, Q)
    t0 = time.time()
    f.fit(ev.truncate(T_CUTOFF), T_CUTOFF)
    f.prepare(ev)
    if verbose:
        print(f'{name}: fit + prepare {time.time() - t0:.1f} s')
    P, rt = run_forecaster(f, ev, Q['flat'], verbose)
    audit = causality_audit(f, ev, Q, P, n=audit_n) if audit_n else None
    if verbose and audit:
        print(f"  causality audit: {audit['n_fail']} / {audit['n_checked']} differ (max {audit['max_abs_diff']:.2e}),"
              f" refit {audit['n_refit_fail']} / {audit['n_refit']}, {audit['seconds']} s")
    R, md = evaluate(name, P, ev, Q, dist=getattr(f, 'dist', 'lognormal'), audit=audit, runtime=round(rt, 1),
                     baselines=baselines)
    if verbose:
        print(md)
    return R, md


def rescore(name, baselines=BASELINE_NAMES):
    """Re-score saved predictions (e.g. after more baselines exist), keeping the earlier audit result."""
    ev = load_events()
    Q = build_queries(ev)
    check_window(ev, Q)
    w = run_window(name)
    if not same_window(w):            # (both ends: a window-length change must not slip through)
        raise AssertionError(f'{name} was scored on another window ({w}); run it again instead of re-scoring')
    P = pd.read_pickle(os.path.join(OUT, name, 'predictions.pkl'))
    R0 = pd.read_csv(os.path.join(OUT, name, 'summary.csv'))
    meta = R0[R0.section == 'meta'].set_index('metric').value
    a = R0[R0.section == 'causality'].set_index('metric').value
    audit = None
    if float(a.get('n_checked', 0)) > 0:
        audit = {'n_checked': int(float(a['n_checked'])), 'n_fail': int(float(a['n_fail'])),
                 'max_abs_diff': float(a['max_abs_diff']), 'seconds': float(a['seconds']),
                 'examples': json.loads(a['examples']) if 'examples' in a else []}
        for x in ('n_refit', 'n_refit_fail', 'refit_max_abs_diff'):
            if x in a:
                audit[x] = float(a[x])
    return evaluate(name, P, ev, Q, dist=meta['dist'], audit=audit, runtime=float(meta['predict_seconds']),
                    baselines=baselines)


def _load_class(path, cls):
    spec = importlib.util.spec_from_file_location(os.path.splitext(os.path.basename(path))[0], path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, os.path.dirname(os.path.abspath(path)))
    spec.loader.exec_module(mod)
    return getattr(mod, cls)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--module')
    ap.add_argument('--cls')
    ap.add_argument('--kwargs', default='{}')
    ap.add_argument('--name')
    ap.add_argument('--audit-n', type=int, default=100)
    ap.add_argument('--predictions')
    ap.add_argument('--dist', default='lognormal')
    ap.add_argument('--export-queries')
    ap.add_argument('--rebuild-queries', action='store_true')
    ap.add_argument('--compare', action='store_true')
    ap.add_argument('--rescore', help='re-score saved predictions of this name against the baselines')
    a = ap.parse_args()
    if a.rebuild_queries:
        build_queries(load_events(), rebuild=True)
    if a.export_queries:
        Q = build_queries(load_events())
        Q['flat'].to_pickle(a.export_queries) if a.export_queries.endswith('.pkl') else Q['flat'].to_csv(a.export_queries, index=False)
        print(f"{len(Q['flat']):,} (key, t) queries -> {a.export_queries}")
    if a.module:
        f = _load_class(a.module, a.cls)(**json.loads(a.kwargs))
        run(f, audit_n=a.audit_n, name=a.name)
    if a.predictions:
        ev = load_events()
        Q = build_queries(ev)
        check_window(ev, Q)
        P = pd.read_pickle(a.predictions) if a.predictions.endswith('.pkl') else pd.read_csv(a.predictions)
        P = Q['flat'].merge(P, on=['key', 't'], how='left')
        R, md = evaluate(a.name, P, ev, Q, dist=a.dist, baselines=BASELINE_NAMES)
        print(md)
    if a.rescore:
        print(rescore(a.rescore)[1])
    if a.compare:
        compare()
