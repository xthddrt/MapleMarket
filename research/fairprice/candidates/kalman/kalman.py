"""Robust state-space (Kalman) fair price: f(key, t) -> (fair_log10, sigma_log10).

Model, per item key, in log10 mesos per item, time in hours:

  state      x_t  latent fair (log10), d_t its drift per hour (local linear trend; for segments without a
             drift the slope prior is 0 with a tiny variance, i.e. a plain random walk)
             x_{t+h} = x_t + h d_t + eta_x,  eta_x ~ N(0, qx h)
             d_{t+h} = d_t + eta_d,          eta_d ~ N(0, qd h)
             d starts at the segment prior d0 with variance pd0 (hierarchical shrinkage of the key's slope
             to its segment's drift).
  sales      y = x + c_kind + e,  e ~ Student-t(nu_s, scale sqrt(r2_key * m_kind))
             c_seen = (1 - p) * delta, c_sofs = -p * delta, so a sale of unknown kind (share p seen)
             is centred on x: x is the fair of "a transaction", not of one kind.
             m_seen = 1, m_sofs = m_sofs^2 (SOFS spread differs).
             r2_key is the key's own sale-noise variance, learned online by the t-EM step (posterior
             expected squared noise, t-weighted, exponentially forgotten per sale with factor lam) and
             shrunk to the segment prior r0^2 with n0 pseudo-observations.
  quotes     each NEW ask (first reading of a lineage, or a reprice), collapsed to one observation per
             (shop session, scan time) as the median of that shop's new asks of the key:
             y = x + bq + e,  e ~ Student-t(nu_q, scale rq)
             Refreshes of unchanged readings carry no new information and are not re-counted, so a
             shop scan that re-reads its book does not move fair, and book coverage does not either.
  ties       m observations of the same type at the same instant (one scan) are treated as
             equicorrelated (rho): each gets noise variance R * (1 + rho (m - 1)).
  robust     Student-t observations by one IRLS step: weight w = (nu+1)/(nu + v^2/S), the update uses
             R / w. An extreme print gets a weight ~ nu S / v^2, so its influence K w v -> 0 (redescends).
             Fat-finger flagged sales (causal flag from the harness) are skipped.
  sigma      predictive sd of a transaction price at t: kappa * sqrt(P_xx(t) + r2_key * (p + (1-p) m_sofs^2)
             + p (1-p) delta^2). kappa is fitted on pre-test sales (minimises the 80% interval score).

Hyperparameters per segment by maximum likelihood (the sum of one-step-ahead predictive log densities
of all sale and quote observations) on pre-test events, optimised segment by segment (each key belongs to
one segment, so the likelihood separates). See fit().

Reported configuration (best balance of accuracy, calibration and smoothness), scored with the harness:
    PY=/Users/sallyliu/MapleMarket/.venv/bin/python; H=/Users/sallyliu/MapleMarket/research/fairprice/harness
    $PY $H/evaluate.py --module kalman.py --cls KalmanFair --name kalman_smooth_q0.1_qb_kseg --kwargs \
      '{"q_scale":0.1,"fix_p":0.5,"pd0_drift":1.6e-5,"qd_min":1e-7,"quote_bias_state":true,"kappa_per_segment":true}'
  q_scale 0.1: the level process noise is 0.1 x its ML value (ML alone gives ~4 jumps > 5% per key per 12 h;
  0.1 was picked on the pre-test validation split in validate.py / sweep.py, never on the test window).
  fix_p 0.5: fair is the centre of a 50/50 seen/SOFS mix (validation preferred 0.5-0.7 over the pre-test share).
  NX: local linear trend, slope prior d0 by ML (~0.006 / h on full pre-test), key-slope prior var 1.6e-5,
  slope noise floor 1e-7 / h (validated). quote_bias_state: each key learns its own ask premium b.
  kappa per segment (relative to the global kappa), all by the pre-test 80 % interval score.

Causality: the filter is one pass over the key's events in time order; the state used at t is the state
after the last event with time < t, propagated to t. Events: sales from t_known, quote readings from their
scan time. valid_until is never used.
"""
import math
import os
import sys
import time

import numpy as np

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')
from interface import Forecaster  # noqa: E402

SEGS = ('Etc', 'Use', 'Cash/NX', 'Equip', 'Setup')
HOURS = 24.0

# starting values (log10 units, per hour); fit() replaces them
SEG_DEFAULT = dict(qx=2e-5, qd=1e-9, d0=0.0, pd0=1e-10, r0=0.15, delta=0.09, m_sofs=1.1, rq=0.17, bq=0.12,
                   pb0=0.0, qb=0.0)
GLOBAL_DEFAULT = dict(nu_s=4.0, nu_q=3.0, n0=20.0, lam=0.98, rho=0.5, p_seen=0.35, kappa=1.0, p0mult=4.0)


def _tlogpdf(v, s2, nu):
    # log density of a Student-t with nu dof and scale^2 s2 at v
    return (math.lgamma((nu + 1) / 2) - math.lgamma(nu / 2) - 0.5 * math.log(nu * math.pi * s2)
            - (nu + 1) / 2 * math.log1p(v * v / (nu * s2)))


def build_stream(events, key):
    """Merged, time-ordered observation stream of one key: (t_days, y, typ, m).
    typ 0 = seen sale, 1 = SOFS sale, 2 = new ask (collapsed per shop scan)."""
    a = events.sales_arrays(key)
    keep = ~a['fat_finger'].astype(bool)
    ts, ys, seen = a['t_known'][keep], a['lp'][keep], a['seen'][keep]
    typ_s = np.where(seen == 1, 0, 1)
    q = events.quotes_arrays(key)
    if len(q['t']):
        tq, lq, lin, ss = q['t'], q['lp'], q['lineage_id'], q['shop_session']
        o = np.lexsort((tq, lin))                       # by lineage, then time
        lin_o, lq_o = lin[o], lq[o]
        same = np.r_[False, lin_o[1:] == lin_o[:-1]]
        prev = np.r_[np.nan, lq_o[:-1]]
        new_o = ~same | (np.abs(lq_o - prev) > 1e-12)
        new = np.zeros(len(tq), bool)
        new[o] = new_o
        tq, lq, ss = tq[new], lq[new], ss[new]
        # one observation per (scan time, shop session): median of that shop's new asks
        if len(tq):
            o2 = np.lexsort((lq, ss, tq))
            tq, lq, ss = tq[o2], lq[o2], ss[o2]
            brk = np.r_[True, (tq[1:] != tq[:-1]) | (ss[1:] != ss[:-1])]
            starts = np.flatnonzero(brk)
            ends = np.r_[starts[1:], len(tq)]
            tq2 = tq[starts]
            lq2 = np.array([np.median(lq[s:e]) for s, e in zip(starts, ends)])
        else:
            tq2, lq2 = np.array([]), np.array([])
    else:
        tq2, lq2 = np.array([]), np.array([])
    t = np.r_[ts, tq2]
    y = np.r_[ys, lq2]
    typ = np.r_[typ_s, np.full(len(tq2), 2)]
    o = np.lexsort((typ, t))
    t, y, typ = t[o], y[o], typ[o]
    # tie multiplicity per (t, sale-or-quote)
    grp = (typ == 2).astype(int)
    m = np.ones(len(t))
    if len(t):
        brk = np.r_[True, (t[1:] != t[:-1]) | (grp[1:] != grp[:-1])]
        starts = np.flatnonzero(brk)
        ends = np.r_[starts[1:], len(t)]
        for s, e in zip(starts, ends):
            m[s:e] = e - s
    return t, y, typ, m


def run_filter(stream, sp, gp, want_ll=False, ll_from=None, drift=None):
    """One causal pass of the 3-state filter [x, d, b] (b = the key's own ask premium over fair; with
    pb0 = qb = 0 it is the fixed segment premium bq). sp: segment params, gp: global params.
    Returns per-event post-update arrays (x, d, Pxx, Pxd, Pdd, r2, b) and, if want_ll, the summed
    predictive log-likelihood of sale and quote observations (observations at t >= ll_from only, if given)."""
    t, y, typ, m = stream
    n = len(t)
    # exogenous pooled drift: cumulative integral I(t) of the segment's drift index (log10), causal
    Icum = drift.integral(t).tolist() if drift is not None else None
    X = np.empty(n); D = np.empty(n); A11 = np.empty(n); A12 = np.empty(n); A22 = np.empty(n)
    R2 = np.empty(n); B = np.empty(n)
    qx, qd, d0, pd0 = sp['qx'], sp['qd'], sp['d0'], sp['pd0']
    pb0, qb = sp.get('pb0', 0.0), sp.get('qb', 0.0)
    r0sq = sp['r0'] ** 2
    delta, msofs2, rq2, bq = sp['delta'], sp['m_sofs'] ** 2, sp['rq'] ** 2, sp['bq']
    p = gp['p_seen']
    c_seen, c_sofs = (1 - p) * delta, -p * delta
    nu_s, nu_q, n0, lam, rho = gp['nu_s'], gp['nu_q'], gp['n0'], gp['lam'], gp['rho']
    ll_s = ll_q = 0.0
    n_s = n_q = 0
    init = False
    x = d = bk = 0.0
    xx = xd = xb = dd = db = bb = 0.0
    Aacc = Nacc = 0.0
    r2 = r0sq
    last = 0.0
    tl = t.tolist(); yl = y.tolist(); tyl = typ.tolist(); ml = m.tolist()
    for i in range(n):
        ti, yi, ty, mi = tl[i], yl[i], tyl[i], ml[i]
        if ty == 2:
            R = rq2; nu = nu_q
        else:
            if ty == 0:
                c = c_seen; R = r2
            else:
                c = c_sofs; R = r2 * msofs2
            nu = nu_s
        gfac = 1.0 + rho * (mi - 1.0)
        R *= gfac
        if not init:
            bk = bq
            x = yi - (bk if ty == 2 else c)
            d = d0
            xx = r0sq * gp['p0mult']
            xd = xb = db = 0.0
            dd = pd0
            bb = pb0
            init = True
            last = ti
            Ilast = Icum[i] if Icum is not None else 0.0
        else:
            h = (ti - last) * HOURS
            if h > 0:
                x += h * d
                if Icum is not None:
                    x += Icum[i] - Ilast
                xx += 2 * h * xd + h * h * dd + qx * h + qd * h ** 3 / 3
                xd += h * dd + qd * h * h / 2
                xb += h * db
                dd += qd * h
                bb += qb * h
                last = ti
                if Icum is not None:
                    Ilast = Icum[i]
            if ty == 2:
                v = yi - x - bk
                u1, u2, u3 = xx + xb, xd + db, xb + bb
            else:
                v = yi - x - c
                u1, u2, u3 = xx, xd, xb
            S = u1 + (u3 if ty == 2 else 0.0) + R
            if want_ll and (ll_from is None or ti >= ll_from):
                lv = _tlogpdf(v, S, nu)
                if ty == 2:
                    ll_q += lv; n_q += 1
                else:
                    ll_s += lv; n_s += 1
            w = (nu + 1) / (nu + v * v / S)
            Reff = R / w
            Se = S - R + Reff
            k1, k2, k3 = u1 / Se, u2 / Se, u3 / Se
            x += k1 * v
            d += k2 * v
            bk += k3 * v
            xx -= k1 * u1; xd -= k1 * u2; xb -= k1 * u3
            dd -= k2 * u2; db -= k2 * u3; bb -= k3 * u3
            if ty != 2:
                # t-EM step for the key's sale-noise variance (base units: divide out kind and tie factors)
                u = w * ((R / S) * v) ** 2 + R * (S - R) / S
                u /= gfac * (msofs2 if ty == 1 else 1.0)
                Aacc = lam * Aacc + u
                Nacc = lam * Nacc + 1.0
                r2 = (n0 * r0sq + Aacc) / (n0 + Nacc)
        X[i] = x; D[i] = d; A11[i] = xx; A12[i] = xd; A22[i] = dd; R2[i] = r2; B[i] = bk
    out = (X, D, A11, A12, A22, R2, B)
    if want_ll:
        return out, ll_s, ll_q, n_s, n_q
    return out


DRIFT_ORIGIN = 2461318.0          # fixed grid origin (julian day); grid points never depend on the data
DRIFT_STEP = 1.0 / 48              # 30 min


class PooledDrift:
    """Causal market drift of a segment (log10 per hour), pooled over its keys.

    At grid point g_k = ORIGIN + k * STEP: within-(key, kind) least-squares slope of log10 price on time over
    the segment's non-fat-finger sales with t_known in [g_k - W, g_k) (deviations clipped at +-0.3, so
    extreme prints barely count), shrunk to `prior` with tau pseudo-weight (hours^2):
        d_k = (Sxy + tau * prior) / (Sxx + tau).
    The drift used on [g_k, g_k+1) is d_k, so the value at t uses only sales known before t. integral(t)
    is the cumulative drift (log10) from ORIGIN, piecewise linear, used for the state transition."""

    def __init__(self, events, seg, window_h=24.0, prior=0.0, tau=2e4):
        s = events.sales
        s = s[(s.segment == seg) & ~s.fat_finger]
        t = s.t_known.values
        tmax = t.max() if len(t) else DRIFT_ORIGIN
        K = int(np.ceil((max(tmax, DRIFT_ORIGIN) - DRIFT_ORIGIN) / DRIFT_STEP)) + 2
        self.g = DRIFT_ORIGIN + np.arange(K) * DRIFT_STEP
        o = np.argsort(t, kind='stable')
        t, y = t[o], s.lp.values[o]
        grp = pd_codes(s.key.values[o], s.seen.values[o])
        W = window_h / HOURS
        lo = np.searchsorted(t, self.g - W, side='left')
        hi = np.searchsorted(t, self.g, side='left')
        d = np.full(K, prior, float)
        for k in range(K):
            a, b = lo[k], hi[k]
            if b - a < 5:
                continue
            tt = (t[a:b] - self.g[k]) * HOURS
            yy = y[a:b]
            gg = grp[a:b]
            u, inv = np.unique(gg, return_inverse=True)
            cnt = np.bincount(inv)
            tm = np.bincount(inv, tt) / cnt
            ym = np.bincount(inv, yy) / cnt
            dt = tt - tm[inv]
            dy = np.clip(yy - ym[inv], -0.3, 0.3)
            Sxy, Sxx = float(dt @ dy), float(dt @ dt)
            d[k] = (Sxy + tau * prior) / (Sxx + tau)
        self.d = d
        self.C = np.r_[0.0, np.cumsum(d[:-1] * DRIFT_STEP * HOURS)]

    def integral(self, t):
        t = np.asarray(t, float)
        k = np.clip(np.floor((t - DRIFT_ORIGIN) / DRIFT_STEP).astype(int), 0, len(self.g) - 1)
        return self.C[k] + (t - self.g[k]) * HOURS * self.d[k]


def pd_codes(keys, seen):
    import pandas as pd
    return pd.factorize(pd.Series(keys).astype(str) + '|' + pd.Series(seen).astype(str))[0]


def _fit_segment(job):
    """ML of one segment's parameters: Nelder-Mead on the mean negative predictive log-likelihood of the
    segment's sale and quote observations (pre-test streams). Module level so it can run in a process."""
    from scipy.optimize import minimize
    seg, streams, names, sp0, gp, llwq, maxiter, nsale, dr = job
    logp = {'qx', 'r0', 'm_sofs', 'rq', 'qd', 'pb0', 'qb'}
    x0 = np.array([math.log(sp0[nm]) if nm in logp else sp0[nm] for nm in names])

    def unpack(z):
        sp = dict(sp0)
        for nm, v in zip(names, z):
            sp[nm] = math.exp(v) if nm in logp else v
        return sp

    def nll(z):
        sp = unpack(z)
        if sp['qx'] > 0.05 or sp['r0'] > 1 or sp['rq'] > 1 or sp.get('qd', 0) > 1e-3 \
                or sp.get('pb0', 0) > 1 or sp.get('qb', 0) > 0.01:
            return 1e12
        tot_s = tot_q = 0.0
        n_s = n_q = 0
        for st in streams:
            _, a, b, c, d = run_filter(st, sp, gp, want_ll=True, drift=dr)
            tot_s += a; tot_q += b; n_s += c; n_q += d
        return -(tot_s + llwq * tot_q) / max(n_s + n_q, 1)

    tt = time.time()
    res = minimize(nll, x0, method='Nelder-Mead', options={'maxiter': maxiter, 'xatol': 1e-3, 'fatol': 1e-6})
    info = f'{len(streams)} keys, {nsale} sales, nll {res.fun:.4f}, {res.nfev} evals, {time.time() - tt:.0f} s'
    return seg, unpack(res.x), info


class KalmanFair(Forecaster):
    name = 'kalman_v1'

    def __init__(self, name=None, drift_segments=('Cash/NX',), q_scale=1.0, fit_params=True, seg_params=None,
                 global_params=None, fit_kappa=True, maxiter=400, quotes=True, verbose=True,
                 ll_weight_quotes=1.0, quote_bias_state=False, fix_p=None, fit_level=False,
                 drift_mode='llt', drift_window_h=24.0, drift_tau=2e4, pd0_drift=4e-6, qd_min=0.0,
                 kappa_per_segment=False, load_params=None, save_params=None):
        if name:
            self.name = name
        self.drift_segments = tuple(drift_segments)
        self.q_scale = q_scale
        self.fit_params = fit_params
        self.fit_kappa = fit_kappa
        self.maxiter = maxiter
        self.quotes = quotes
        self.verbose = verbose
        self.llwq = ll_weight_quotes
        self.quote_bias_state = quote_bias_state
        self.fix_p = fix_p
        self.fit_level = fit_level
        self.drift_mode = drift_mode
        self.drift_window_h = drift_window_h
        self.drift_tau = drift_tau
        self.pd0_drift = pd0_drift
        self.qd_min = qd_min
        self.kappa_per_segment = kappa_per_segment
        self.load_params = load_params
        self.save_params = save_params
        self.gp = dict(GLOBAL_DEFAULT, **(global_params or {}))
        self.sp = {s: dict(SEG_DEFAULT) for s in SEGS}
        for s, d in (seg_params or {}).items():
            self.sp[s].update(d)

    # ------------------------------------------------------------------ helpers
    def _seg(self, events, key):
        try:
            return events.info(key).segment
        except KeyError:
            return 'Etc'

    def _stream(self, events, key):
        st = build_stream(events, key)
        if not self.quotes:
            k = st[2] != 2
            st = tuple(a[k] for a in st)
            # recompute tie multiplicities (only sales remain; unchanged)
        return st

    def _sp_eff(self, seg):
        sp = dict(self.sp[seg])
        sp['qx'] *= self.q_scale
        sp['qd'] *= getattr(self, 'qd_scale', 1.0)
        sp['rq'] *= getattr(self, 'rq_scale', 1.0)
        sp['c_out'] = getattr(self, 'c_out', {}).get(seg, 0.0)
        sp['kappa_rel'] = getattr(self, 'kappa_seg', {}).get(seg, 1.0)
        return sp

    # ------------------------------------------------------------------ fit (pre-test only)
    def fit(self, events, t_cutoff):
        t0 = time.time()
        keys = events.all_keys()
        seg_of = events.keys.set_index('key').segment.to_dict()
        streams = {}
        for k in keys:
            st = self._stream(events, k)
            if len(st[0]) >= 2:
                streams[k] = st
        # p_seen: share of seen sales among the last 24 h of pre-test sales (the kind mix fair refers to)
        s = events.sales
        rec = s[(s.t_known >= t_cutoff - 1.0) & ~s.fat_finger]
        if self.fix_p is not None:
            self.gp['p_seen'] = float(self.fix_p)
        elif len(rec):
            self.gp['p_seen'] = float(rec.seen.mean())
        if self.fit_params and self.load_params and os.path.exists(self.load_params) and \
                abs(__import__('json').load(open(self.load_params))['t_cutoff'] - t_cutoff) < 1e-9:
            # ML parameters fitted earlier by this same fit() on the same pre-test events (q_scale and the
            # kind-mix convention do not enter the ML fit), loaded to save the 4-minute optimisation
            import json
            self.sp = json.load(open(self.load_params))['sp']
        elif self.fit_params:
            # worker processes pickle functions by module name; the harness loads this file by path without
            # registering it, so use the importable copy of the module for everything sent to the workers
            import importlib
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            _k = importlib.import_module('kalman')
            jobs = []
            for seg in SEGS:
                ks = [k for k in streams if seg_of.get(k) == seg]
                nsale = sum(int((streams[k][2] != 2).sum()) for k in ks)
                if nsale < 200:
                    continue
                drift = seg in self.drift_segments and self.drift_mode == 'llt'
                dr = _k.PooledDrift(events, seg, self.drift_window_h, self.sp[seg].get('dprior', 0.0), self.drift_tau) \
                    if (seg in self.drift_segments and self.drift_mode == 'pooled') else None
                names = ['qx', 'r0', 'delta', 'm_sofs'] + (['rq', 'bq'] if self.quotes else []) + \
                        (['d0', 'qd'] if drift else []) + \
                        (['pb0', 'qb'] if (self.quote_bias_state and self.quotes) else [])
                sp0 = dict(self.sp[seg])
                if drift:
                    sp0['d0'] = 0.003
                    sp0['qd'] = 1e-7
                    sp0['pd0'] = self.pd0_drift  # prior var of a key's slope around d0 (fixed, not ML)
                if self.quote_bias_state and self.quotes:
                    sp0['pb0'] = max(sp0.get('pb0', 0), 0.01)
                    sp0['qb'] = max(sp0.get('qb', 0), 1e-5)
                jobs.append((seg, [streams[k] for k in ks], names, sp0, dict(self.gp), self.llwq, self.maxiter,
                             nsale, dr))
            import multiprocessing as mp
            with mp.get_context('spawn').Pool(min(len(jobs), 4)) as pool:
                results = pool.map(_k._fit_segment, jobs)
            for seg, sp, info in results:
                if seg in self.drift_segments and self.drift_mode == 'llt':
                    sp['qd'] = max(sp['qd'], self.qd_min)    # tracking floor (validated on pre-test)
                self.sp[seg] = sp
                if self.verbose:
                    print(f'  fit {seg}: {info}: ' + ', '.join(f'{k}={v:.3g}' for k, v in sp.items()), flush=True)
            # Setup (one key) and any thin segment: borrow Use's parameters
            for seg in SEGS:
                if seg == 'Setup':
                    self.sp[seg] = dict(self.sp['Use'])
            if self.save_params:
                import json
                json.dump({'sp': self.sp, 't_cutoff': t_cutoff}, open(self.save_params, 'w'), indent=1)
        if self.fit_kappa:
            self.gp['kappa'] = 1.0
            self.c_out = {}
            self.kappa_seg = {}
            self._fit_kappa(events, t_cutoff, streams)
        if self.verbose:
            print(f'  fit done in {time.time() - t0:.0f} s; global: ' +
                  ', '.join(f'{k}={v:.3g}' for k, v in self.gp.items()), flush=True)
        return self

    def _fit_kappa(self, events, t_cutoff, streams):
        """kappa minimising the 80% interval score of pre-test eligible sales (>= 10 known), scored as the
        harness does (state just before seen_at, i.e. at t_known - 1 s)."""
        from scipy.stats import norm
        self.prepare(events)
        es, ss, segs, seens = [], [], [], []
        s = events.sales
        s = s[s.t_known < t_cutoff]
        for k, g in s.groupby('key'):
            tq = g.t_known.values - 1.0 / 86400
            ok = events.n_known_sales(k, tq) >= 10
            if not ok.any():
                continue
            f, sg = self.predict(k, tq[ok])
            es.append(g.lp.values[ok] - f)
            ss.append(sg)
            segs.append(g.segment.values[ok])
            seens.append(g.seen.values[ok])
        e = np.concatenate(es); sg = np.concatenate(ss); segs = np.concatenate(segs); seens = np.concatenate(seens)
        good = np.isfinite(e) & np.isfinite(sg)
        e, sg, segs, seens = e[good], sg[good], segs[good], seens[good]
        if getattr(self, 'fit_level', False):
            # output level per segment: weighted median of pre-test residuals, kinds reweighted to the
            # convention share p_seen (so the level refers to the same kind mix as the offsets)
            p = self.gp['p_seen']
            self.c_out = {}
            for seg in SEGS:
                k = segs == seg
                if k.sum() < 200:
                    continue
                po = seens[k].mean()
                wt = np.where(seens[k] == 1, p / max(po, 1e-3), (1 - p) / max(1 - po, 1e-3))
                o = np.argsort(e[k])
                cw = np.cumsum(wt[o])
                self.c_out[seg] = float(e[k][o][np.searchsorted(cw, cw[-1] / 2)])
                e[k] -= self.c_out[seg]
            if self.verbose:
                print('  c_out: ' + ', '.join(f'{k}={v:+.3f}' for k, v in self.c_out.items()))
        z80 = norm.ppf(0.9)

        def best_kappa(e_, sg_):
            best = None
            for kap in np.arange(0.6, 2.01, 0.02):
                w = z80 * kap * sg_
                is80 = np.mean(2 * w + 10 * np.maximum(np.abs(e_) - w, 0))
                if best is None or is80 < best[0]:
                    best = (is80, float(kap))
            return best

        is_all, kap_all = best_kappa(e, sg)
        self.gp['kappa'] = kap_all
        self.kappa_seg = {}
        if getattr(self, 'kappa_per_segment', False):
            for seg in SEGS:
                k = segs == seg
                if k.sum() >= 300:
                    self.kappa_seg[seg] = best_kappa(e[k], sg[k])[1] / kap_all   # relative to the global
        cov1 = np.mean(np.abs(e) <= kap_all * sg)
        if self.verbose:
            print(f'  kappa={kap_all:.2f} (pre-test IS80 {is_all:.3f}, cov1 {100 * cov1:.1f}%, n={len(e)})'
                  + (' per segment x ' + ', '.join(f'{k}={v:.2f}' for k, v in self.kappa_seg.items())
                     if self.kappa_seg else ''))
        self._cache = {}

    # ------------------------------------------------------------------ predict
    def prepare(self, events):
        self.events = events
        self._cache = {}
        self._drift = {}
        if self.drift_mode == 'pooled':
            for seg in self.drift_segments:
                self._drift[seg] = PooledDrift(events, seg, window_h=self.drift_window_h,
                                               prior=self.sp[seg].get('dprior', 0.0), tau=self.drift_tau)
        return self

    def _state(self, key):
        c = self._cache.get(key)
        if c is None:
            seg = self._seg(self.events, key)
            st = self._stream(self.events, key)
            sp = self._sp_eff(seg)
            dr = self._drift.get(seg) if getattr(self, '_drift', None) else None
            out = run_filter(st, sp, self.gp, drift=dr)
            c = (st[0], out, sp, dr)
            self._cache[key] = c
        return c

    def predict(self, key, times):
        times = np.asarray(times, float)
        tev, (X, D, A11, A12, A22, R2, _B), sp, dr = self._state(key)
        fair = np.full(len(times), np.nan)
        sig = np.full(len(times), np.nan)
        if len(tev) == 0:
            return fair, sig
        idx = np.searchsorted(tev, times, side='left') - 1
        ok = idx >= 0
        i = idx[ok]
        h = (times[ok] - tev[i]) * HOURS
        x = X[i] + h * D[i]
        if dr is not None:
            x = x + dr.integral(times[ok]) - dr.integral(tev[i])
        P = A11[i] + 2 * h * A12[i] + h * h * A22[i] + sp['qx'] * h + sp['qd'] * h ** 3 / 3
        p = self.gp['p_seen']
        msofs2 = sp['m_sofs'] ** 2
        var = P + R2[i] * (p + (1 - p) * msofs2) + p * (1 - p) * sp['delta'] ** 2
        fair[ok] = x + sp['c_out']
        sig[ok] = self.gp['kappa'] * sp['kappa_rel'] * np.sqrt(var)
        return fair, sig
