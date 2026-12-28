"""Robust time-kernel smoother for the fair price f(key, t) -> (fair_log10, sigma_log10).

Family: nonparametric, no hard windows, no recursion. Every observation known before t gets a weight that is a
CONTINUOUS function of t, and fair is a smooth M-estimate (a kernel-smoothed weighted quantile) of those
observations, so fair and sigma are continuous in t: one sale or one quote changes them only gradually.

Weights (ages a = t - t_obs in hours, all > 0; an observation with t_obs >= t has weight exactly 0)
  ramp-in      r(a)  = 1 - exp(-a / tau_in)            a new sale / reading enters over ~tau_in, not at once
  sales kernel K_s(a) = exp(-a / h(t))                  h(t) adapts to activity (below)
  quote kernel K_q(a) = exp(-a / h_q)                   soft age cap instead of B2's hard 3 h cut
  ramp-out     o(t)  = exp(-(t - valid_until)/tau_out)  only once valid_until < t is KNOWN; 1 before
  Adaptive bandwidth: rate(t) = sum_i r(a_i) exp(-a_i/H_rate) / H_rate  (sales per hour, smooth in t),
                      h(t) = clip(N0 / rate(t), h_min, h_max)  ->  about N0 effective sales in the kernel.

Location: M(x, w, p, b) = the m solving sum_i w_i L((m - x_i)/b) = p sum_i w_i, L = logistic CDF.
  This is the weighted p-quantile with each point spread over a logistic bump of scale b (log10): an
  M-estimator with bounded, smooth psi, so it is robust (1-meso prints, 10x typos have bounded pull) and
  continuous in the weights (a hard weighted median steps between order statistics).
  S(t) = M(sales lp, w_s, 0.5, b)             w_s = r * K_s             (fat-finger flagged sales left out)
  Q(t) = M(book lp,  w_q, p_q, b)             w_q = r_q * K_q * o       (as-of book: scan time < t)
  lambda(t) = lam_max * Nq / (Nq + c_q)       Nq = sum w_q: the book's weight fades in/out smoothly
  fair(t)   = S + lambda (Q - S) + offset[segment]

Sigma: residuals of the key's sales around fair(t), weights w_sig = r * exp(-a / (m_sig * h(t))):
  s_k = M(|x - fair|, w_sig, p_sig, b_sig)   (a smooth weighted p_sig-quantile of |residual|)
  sigma = kappa * sqrt((Neff s_k^2 + n0 s0[segment]^2) / (Neff + n0)), floored; Neff = Kish size of w_sig.
  s0[segment] and kappa (the coverage calibration) are fitted on PRE-TEST data in fit().

Optional NX drift (nx_index=True): for Cash/NX keys every observation is moved to time t along a pooled,
  causal drift beta(t) (log10 per day, _NXSlope): x_i + nx_mult * beta(t) * (t - t_i). This is a local-linear
  kernel smoother whose slope is shared by all Cash/NX items, so the kernel's lag (~h) on the NX uptrend goes.
"""
import sys

import numpy as np

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')
from interface import Forecaster  # noqa: E402

HOUR = 1.0 / 24


def _sig(z):
    return 0.5 * (1.0 + np.tanh(0.5 * z))         # logistic CDF, overflow-free


def kde_quantile(x, W, p, b, n_iter=60, tol=1e-11):
    """Rows of W (C x n, >= 0) are weights over x (n,). Returns m (C,) with sum_j W L((m-x)/b) = p sum W.
    Bracketed Newton from the hard weighted quantile; the root is unique (F strictly increasing), so the
    result does not depend on how rows were batched beyond ~tol. Rows with zero total weight -> NaN."""
    C = W.shape[0]
    tot = W.sum(axis=1)
    out = np.full(C, np.nan)
    ok = tot > 0
    if not ok.any() or len(x) == 0:
        return out
    W = W[ok] / tot[ok, None]
    o = np.argsort(x, kind='stable')
    xs = x[o]
    cw = np.cumsum(W[:, o], axis=1)
    j = np.minimum((cw < p).sum(axis=1), len(x) - 1)
    m = xs[j]
    lo = np.full(len(W), x.min() - 30 * b)
    hi = np.full(len(W), x.max() + 30 * b)
    for _ in range(n_iter):
        s = _sig((m[:, None] - x[None, :]) / b)
        F = (W * s).sum(axis=1) - p
        f = (W * (s * (1 - s))).sum(axis=1) / b
        lo = np.where(F < 0, m, lo)
        hi = np.where(F > 0, m, hi)
        mn = m - F / np.maximum(f, 1e-300)
        bad = (mn < lo) | (mn > hi) | (f <= 1e-12)
        mn = np.where(bad, 0.5 * (lo + hi), mn)
        mn = np.where(F == 0, m, mn)
        done = np.abs(mn - m) < tol
        m = mn
        if done.all():
            break
    out[ok] = m
    return out


class KernelSmoother(Forecaster):
    name = 'KS_kernel_smoother'

    def __init__(self, N0=20.0, h_min=1.0, h_max=48.0, H_rate=12.0, tau_in=0.75, b=0.03,
                 p_q=0.20, h_q=3.0, tau_in_q=0.75, tau_out=0.75, qmax_mult=10.0, lam_max=0.4, c_q=3.0,
                 m_sig=2.0, p_sig=0.683, b_sig=0.02, n0_sig=5.0, sig_floor=0.03,
                 kappa=None, fit_offsets=False, nx_index=False, nx_h=24.0, nx_mult=1.0, chunk=48, name=None):
        self.N0, self.h_min, self.h_max, self.H_rate, self.tau_in, self.b = N0, h_min, h_max, H_rate, tau_in, b
        self.p_q, self.h_q, self.tau_in_q, self.tau_out, self.qmax = p_q, h_q, tau_in_q, tau_out, qmax_mult * h_q
        self.lam_max, self.c_q = lam_max, c_q
        self.m_sig, self.p_sig, self.b_sig, self.n0_sig, self.sig_floor = m_sig, p_sig, b_sig, n0_sig, sig_floor
        self.kappa_fixed, self.fit_offsets, self.nx_index, self.nx_h = kappa, fit_offsets, nx_index, nx_h
        self.nx_mult = nx_mult
        self.chunk = chunk
        if name:
            self.name = name
        self.kappa = 1.0 if kappa is None else kappa
        self.s0 = {}
        self.offset = {}

    # ------------------------------------------------------------------ fit (pre-test only)
    def fit(self, events, t_cutoff):
        """Global constants from pre-test data only: the segment sigma prior s0 and, unless fixed, the
        coverage calibration kappa (so that +-1 sigma holds 68.3 % of the last pre-test 12 h's sales)."""
        s = events.sales[~events.sales.fat_finger]
        s0 = {}
        for seg, g in s.groupby('segment'):
            r = g.lp - g.groupby('key').lp.transform('median')
            n = g.groupby('key').lp.transform('size')
            r = r[n >= 5].abs()
            s0[seg] = float(np.quantile(r, self.p_sig)) if len(r) > 50 else 0.12
        self.s0 = s0
        self.offset = {}
        if self.kappa_fixed is None or self.fit_offsets:
            self.kappa = 1.0
            e, sg, segs = self._pretest_residuals(events, t_cutoff)
            if self.fit_offsets:
                for seg in np.unique(segs):
                    m = segs == seg
                    if m.sum() >= 200:
                        self.offset[seg] = float(np.median(e[m]))
                e = e - np.array([self.offset.get(x, 0.0) for x in segs])
            if self.kappa_fixed is None:
                z = np.abs(e) / sg
                self.kappa = float(np.quantile(z, 0.683))
            else:
                self.kappa = self.kappa_fixed
        return self

    def _pretest_residuals(self, events, t_cutoff, win=0.5):
        self.prepare(events)
        s = events.sales
        v = s[(s.t_known >= t_cutoff - win) & (s.t_known < t_cutoff)]
        es, ss, segs = [], [], []
        for k, g in v.groupby('key'):
            t = np.sort(g.t_known.values) - 1.0 / 86400
            n = events.n_known_sales(k, t)
            keep = n >= 10
            if not keep.any():
                continue
            gg = g.sort_values('t_known')[keep]
            f, sg = self.predict(k, t[keep])
            es.append(gg.lp.values - f)
            ss.append(sg)
            segs.append(gg.segment.values)
        return np.concatenate(es), np.concatenate(ss), np.concatenate(segs)

    # ------------------------------------------------------------------ prepare / predict
    def prepare(self, events):
        self.events = events
        self._cache = {}
        self._nx = None                       # built lazily on the first Cash/NX key
        return self

    def _key_data(self, key):
        c = self._cache.get(key)
        if c is not None:
            return c
        ev = self.events
        a = ev.sales_arrays(key)
        keep = ~a['fat_finger']
        q = ev.quotes_arrays(key)
        seg = ev.info(key).segment if key in ev._key_info.index else 'Etc'
        c = {'ts': a['t_known'][keep].astype(float), 'xs': a['lp'][keep].astype(float),
             'tq': q['t'].astype(float), 'vu': q['valid_until'].astype(float), 'xq': q['lp'].astype(float),
             'seg': seg}
        c['nx'] = self.nx_index and seg == 'Cash/NX'
        if c['nx'] and self._nx is None:
            self._nx = _NXSlope(ev, self.nx_h)
        self._cache[key] = c
        return c

    def predict(self, key, times):
        times = np.asarray(times, float)
        fair = np.full(len(times), np.nan)
        sig = np.full(len(times), np.nan)
        c = self._key_data(key)
        for i0 in range(0, len(times), self.chunk):
            sl = slice(i0, i0 + self.chunk)
            fair[sl], sig[sl] = self._predict_chunk(c, times[sl])
        return fair, sig

    def _predict_chunk(self, c, t):
        ts, xs = c['ts'], c['xs']
        n_s = np.searchsorted(ts, t.max(), side='left')
        ts, xs = ts[:n_s], xs[:n_s]
        C = len(t)
        if n_s == 0:
            return np.full(C, np.nan), np.full(C, np.nan)
        It = None
        if c['nx']:
            It = self.nx_mult * self._nx.at(t)              # log10 per day, pooled Cash/NX drift
        A = (t[:, None] - ts[None, :]) / HOUR                     # hours; <= 0 means not known yet
        pos = A > 0
        Ap = np.where(pos, A, 0.0)
        ramp = np.where(pos, -np.expm1(-Ap / self.tau_in), 0.0)
        rate = (ramp * np.exp(-Ap / self.H_rate)).sum(axis=1) / self.H_rate
        h = np.clip(self.N0 / np.maximum(rate, 1e-9), self.h_min, self.h_max)
        ws = ramp * np.exp(-Ap / h[:, None])
        if It is not None:                                        # detrend by the NX index
            Xs = xs[None, :] + It[:, None] * (t[:, None] - ts[None, :])
            S = _kde_rows(Xs, ws, 0.5, self.b)
        else:
            S = kde_quantile(xs, ws, 0.5, self.b)

        # ---- quotes: readings with scan time in [t - qmax, t)
        tq, vu, xq = c['tq'], c['vu'], c['xq']
        lo = np.searchsorted(tq, t.min() - self.qmax * HOUR, side='left')
        hi = np.searchsorted(tq, t.max(), side='left')
        lam = np.zeros(C)
        Q = np.full(C, np.nan)
        if hi > lo:
            tq, vu, xq = tq[lo:hi], vu[lo:hi], xq[lo:hi]
            Aq = (t[:, None] - tq[None, :]) / HOUR
            posq = (Aq > 0) & (Aq < self.qmax)
            Aqp = np.where(posq, Aq, 0.0)
            wq = np.where(posq, -np.expm1(-Aqp / self.tau_in_q) * np.exp(-Aqp / self.h_q), 0.0)
            gone = (t[:, None] - vu[None, :]) / HOUR                # NaN valid_until -> never known gone
            known_gone = np.isfinite(vu)[None, :] & (gone > 0)
            wq = np.where(known_gone, wq * np.exp(-np.where(known_gone, gone, 0.0) / self.tau_out), wq)
            Nq = wq.sum(axis=1)
            if It is not None:
                Xq = xq[None, :] + It[:, None] * (t[:, None] - tq[None, :])
                Q = _kde_rows(Xq, wq, self.p_q, self.b)
            else:
                Q = kde_quantile(xq, wq, self.p_q, self.b)
            lam = np.where(np.isfinite(Q), self.lam_max * Nq / (Nq + self.c_q), 0.0)
        fair = np.where(lam > 0, S + lam * (np.nan_to_num(Q) - S), S) + self.offset.get(c['seg'], 0.0)

        # ---- sigma: kernel-weighted |residual| quantile, shrunk to the segment prior
        wsg = ramp * np.exp(-Ap / (self.m_sig * h[:, None]))
        if It is not None:
            R = np.abs(Xs - fair[:, None])
        else:
            R = np.abs(xs[None, :] - fair[:, None])
        sk = _kde_rows(R, wsg, self.p_sig, self.b_sig)
        sw = wsg.sum(axis=1)
        neff = np.where(sw > 0, sw ** 2 / np.maximum((wsg ** 2).sum(axis=1), 1e-300), 0.0)
        s0 = self.s0.get(c['seg'], 0.12)
        sk = np.where(np.isfinite(sk), sk, s0)
        sigma = self.kappa * np.sqrt((neff * sk ** 2 + self.n0_sig * s0 ** 2) / (neff + self.n0_sig))
        sigma = np.maximum(sigma, self.sig_floor)
        return fair, sigma


def _kde_rows(X, W, p, b, n_iter=60, tol=1e-11):
    """kde_quantile where each row has its own x values (C x n)."""
    C = W.shape[0]
    tot = W.sum(axis=1)
    out = np.full(C, np.nan)
    ok = tot > 0
    if not ok.any():
        return out
    W = W[ok] / tot[ok, None]
    X = X[ok]
    o = np.argsort(X, axis=1, kind='stable')
    Xs = np.take_along_axis(X, o, axis=1)
    cw = np.cumsum(np.take_along_axis(W, o, axis=1), axis=1)
    j = np.minimum((cw < p).sum(axis=1), X.shape[1] - 1)
    m = Xs[np.arange(len(X)), j]
    lo = Xs[:, 0] - 30 * b
    hi = Xs[:, -1] + 30 * b
    for _ in range(n_iter):
        s = _sig((m[:, None] - X) / b)
        F = (W * s).sum(axis=1) - p
        f = (W * (s * (1 - s))).sum(axis=1) / b
        lo = np.where(F < 0, m, lo)
        hi = np.where(F > 0, m, hi)
        mn = m - F / np.maximum(f, 1e-300)
        bad = (mn < lo) | (mn > hi) | (f <= 1e-12)
        mn = np.where(bad, 0.5 * (lo + hi), mn)
        mn = np.where(F == 0, m, mn)
        done = np.abs(mn - m) < tol
        m = mn
        if done.all():
            break
    out[ok] = m
    return out


class _NXSlope:
    """Causal pooled drift of Cash/NX prices, beta(t) in log10 per day, smooth in t.

    At each point g of a fixed 15-min grid (origin: 3 d before the end of the 2026-10-10 12:20 snapshot), a
    within-key weighted least-squares slope of log10 price on time over every Cash/NX sale known strictly before g
    (fat fingers left out), weights exp(-(g - t_i) / H), each sale clipped to +-0.3 around its key's running median (robust):
        beta(g) = sum_k sum_i w_i (t_i - tbar_k)(x_i - xbar_k) / sum_k sum_i w_i (t_i - tbar_k)^2.
    beta(t) = linear interpolation at t - STEP of the grid values, so it uses only grid points <= t, each of
    which uses only sales strictly before itself: causal and continuous in t."""

    STEP = 1.0 / 96

    def __init__(self, events, H_hours):
        s = events.sales
        s = s[(s.segment == 'Cash/NX') & ~s.fat_finger].sort_values('t_known', kind='stable')
        t0 = 2461324.2639930556 - 3.0
        tk, x, keys = s.t_known.values, s.lp.values.copy(), s.key.values
        hist = {}
        for i in range(len(x)):                 # clip to +-0.3 around the key's running median (causal)
            h = hist.setdefault(keys[i], [])
            if len(h) >= 3:
                med = np.median(h)
                x[i] = min(max(x[i], med - 0.3), med + 0.3)
            h.append(s.lp.values[i])
        n = int(np.ceil((tk.max() - t0) / self.STEP)) + 3 if len(tk) else 3
        self.grid = t0 + np.arange(n) * self.STEP
        self.val = np.zeros(n)
        if len(tk) < 10:
            return
        o = np.lexsort((tk, keys))
        tk, x, keys = tk[o], x[o], keys[o]
        starts = np.r_[0, np.flatnonzero(keys[1:] != keys[:-1]) + 1]
        H = H_hours / 24.0
        tr = tk - t0
        for a in range(0, n, 64):
            g = self.grid[a:a + 64]
            age = g[:, None] - tk[None, :]
            w = np.where(age > 0, np.exp(-np.where(age > 0, age, 0.0) / H), 0.0)
            W = np.add.reduceat(w, starts, axis=1)
            St = np.add.reduceat(w * tr, starts, axis=1)
            Sx = np.add.reduceat(w * x, starts, axis=1)
            Stt = np.add.reduceat(w * tr * tr, starts, axis=1)
            Stx = np.add.reduceat(w * tr * x, starts, axis=1)
            Wd = np.where(W > 0, W, 1.0)
            num = (Stx - St * Sx / Wd).sum(axis=1)
            den = (Stt - St * St / Wd).sum(axis=1)
            self.val[a:a + 64] = np.where(den > 1e-9, num / np.maximum(den, 1e-9), 0.0)

    def at(self, t):
        return np.interp(np.asarray(t, float) - self.STEP, self.grid, self.val)


V2_PARAMS = dict(N0=40.0, h_min=3.0, h_max=48.0, H_rate=12.0, tau_in=2.0, b=0.03, p_q=0.25, h_q=12.0, tau_in_q=1.0,
                 tau_out=1.5, qmax_mult=10.0, lam_max=0.5, c_q=1.0, m_sig=2.0, p_sig=0.75, b_sig=0.02, n0_sig=20.0,
                 sig_floor=0.03, nx_index=True, nx_h=24.0, nx_mult=1.0)


class KernelSmootherV2(KernelSmoother):
    """The chosen configuration (picked on pre-test data only; scored as KS_v2)."""
    name = 'KS_v2'

    def __init__(self, **kw):
        super().__init__(**{**V2_PARAMS, **kw})
