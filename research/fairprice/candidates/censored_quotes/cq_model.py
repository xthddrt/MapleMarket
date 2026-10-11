"""Censored-quote (survival) informed fair value: a robust local-level / local-trend state-space filter.

Latent state per key: fair level f (log10 mesos per item, at the sold-on-first-sight price level) and,
for Cash/NX, a slope s (log10 per day). Between events: f <- f + s*dt, P <- F P F' + Q(dt) (random walk on
the level with variance q_level per day; integrated random walk on the slope with q_slope). Evidence
updates the state with bounded (Huber-clipped or Laplace/Newton) Kalman-type steps, so no single event can
move fair far:

  1. SALE PRINTS (known at seen_at = t_known; causal fat-finger flags skipped). Sales of the key seen at the
     same instant (one scan) form one cluster: y = f + d_seen*seen + noise(R_sale), with effective size
     n_eff = n / (1 + (n-1) rho). Each residual is clipped at huber_c * sqrt(P + R_sale).
  2. QUOTE OUTCOMES (known only at the reading's valid_until = the shop's next look). For a reading of ask a
     seen at t_obs and superseded at v:
        sold   (y=1): no reading of its lineage at v and a sale of the key recorded at v at the same price,
                      or the same slot read at v with fewer items (partial sale)
        unsold (y=0): its lineage is read again at v (still listed, relisted or repriced)
        withdrawn / shop gone (no reading, no sale): ambiguous, ignored
     Hazard: P(sold within gap g = v - t_obs) = 1 - exp(-g * exp(alpha(v) + beta * min(f - a, 0))): the
     sell hazard rises with the ask's discount to fair up to fair and is flat below it (that is what the
     pre-test outcomes show). One Newton step of the outcome log-likelihood at the prior mean is applied as a
     pseudo-observation (curvature J = -l'', score l', clipped like a sale residual), weighted by w_out.
     alpha(v): fitted on pre-test (fixed), or (adaptive_alpha) a causal market-wide re-calibration:
     alpha(v) = kappa + log((sum_w y + c0 e^(alpha_f - kappa)) / (sum_w H0 + c0)), sums over all keys'
     outcomes known before v, exponentially weighted (half-life alpha_hl_days), H0 = g*exp(beta*min(r - a, 0))
     with r = (median of the key's last 20 sales known at t_obs) + delta_ref, a cheap causal reference.
     kappa, delta_ref are fitted on pre-test. This keeps demand drift (time of day, coverage) from dragging
     every fair up or down: outcomes then inform how a key's asks sell relative to the market.
  3. ASK PRESENCE (use_asks): each new ask (a lineage's first reading, or a reprice) is a stochastic-
     approximation quantile step: f moves up by (1-tau)*step if a < f + m_ask, down by tau*step otherwise,
     as a pseudo-observation of noise R_sale / w_ask. In equilibrium P(new ask < f + m_ask) = tau. m_ask is
     the pre-test tau-quantile of (a - f). (Pre-test: no gain; kept only as variant V2.)
  4. STANDING BOOK (use_book): at every scan instant tau of the key, Q = book_tau-quantile (0.2) of the
     readings with t_obs in [tau - 3 h, tau] not known superseded by tau (>= 3 readings); pseudo-observation
     Q - m_book of noise R_sale / (w_book * frac), frac = min(1, time since the previous book observation /
     book_dt): the book's information rate is capped (a fully re-read book counts once per book_dt), so a
     coverage burst (many scans) cannot dominate. m_book = pre-test median of (Q - f). Huber-clipped.

Results (test window, see harness/outputs/cq_*): the outcome evidence (2) is close to neutral: paired
mean |e| difference vs the same model without it +0.0002 [-0.0001, +0.0005]; a heavier weight (w_out = 2)
makes fair lower and worse (meanAE 0.111 vs 0.108), consistent with informative censoring (withdrawn /
shop-gone readings, dropped as ambiguous, hide some sales). The gains over B2-level accuracy come from the
robust filter itself, the standing book (4) and the kind-mix centring below.

sigma (dispersion of transaction prices around fair): per-key exponentially weighted mean of clipped
|y - fair_out| over sales (count-based decay N_sig; start D0 = segment prior), sigma = k_sig *
sqrt((1.2533 D)^2 + P). k_sig: pre-test 80% band coverage = 80%.

fair_out = f + c_out + mix_w * d_seen * pi(t). pi(t) = market-wide exponentially weighted share of 'seen'
(sold/partial) sales among all sales known before t (half-life mix_hl_days, prior pi0 with weight 20):
the fair is centred on the kind mix of transaction prices currently printing (seen sales print d_seen above
sold-on-first-sight ones), so a shift of that mix (the test window has far more seen sales than the pre-test
days) moves fair smoothly instead of biasing it. c_out is the pre-test median residual. mix_w = 0 turns it off.

Causality: an event is applied at its knowledge time tau (sale t_known; outcome valid_until; ask scan time t)
and affects only predictions at t > tau (searchsorted side='left'). Outcomes are derived from the harness
Events only; under Events.truncate(t) an outcome with valid_until >= t disappears, exactly as required.
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')
from interface import Forecaster  # noqa: E402

SEC = 86400.0
SEGS = ('Etc', 'Use', 'Cash/NX', 'Equip', 'Setup')


def _sd(d, seg):
    return d.get(seg, d.get('default'))


def _codes(*cols):
    """Factorize string columns jointly-consistent (one code space per column)."""
    return [pd.factorize(c)[0].astype(np.int64) for c in cols]


def outcome_table(ev):
    """All quote outcomes known in `ev` (one row per reading whose next look is known and unambiguous):
    key, t_obs, v (= valid_until, knowledge time), a (ask lp), g (gap, days), y (1 sold / 0 unsold).
      sold   (1): no reading of the lineage at v, and a sale of the key known at v at the same price; or the
                  same slot read again at v with fewer items (partial)
      unsold (0): the lineage is read again at v (still listed, relisted, repriced)
      otherwise (withdrawn, shop gone): dropped as ambiguous. valid_until NaN (unknown yet): dropped."""
    q = ev.quotes
    cols = ['key', 't_obs', 'v', 'a', 'g', 'y']
    if len(q) == 0:
        return pd.DataFrame(columns=cols)
    tq = q.t.values
    vu = q.valid_until.values
    t0 = np.floor(tq.min() * SEC)
    ts = (np.round(tq * SEC) - t0).astype(np.int64)
    fin = np.isfinite(vu)
    vs = np.zeros(len(q), np.int64)
    vs[fin] = (np.round(vu[fin] * SEC) - t0).astype(np.int64)
    lin = pd.factorize(q.lineage_id.values)[0].astype(np.int64)
    qid = q.quote_id.values
    qty = q.qty.values.astype(float)
    SH = np.int64(1) << np.int64(22)                 # > seconds in the snapshot span
    kq = lin * SH + ts                               # reading identity (lineage, scan second)
    order = np.argsort(kq, kind='stable')
    ks = kq[order]
    first = np.r_[True, ks[1:] != ks[:-1]]           # drop_duplicates(keep='first')
    ks, ord1 = ks[first], order[first]
    look = lin[fin] * SH + vs[fin]
    pos = np.searchsorted(ks, look)
    pos_c = np.minimum(pos, len(ks) - 1)
    has_next = (pos < len(ks)) & (ks[pos_c] == look)
    j = ord1[pos_c]
    partial = has_next & (qid[j] == qid[fin]) & (qty[j] < qty[fin])
    # sale at (key, v, price)
    s = ev.sales
    allkeys = pd.Index(pd.unique(np.r_[q.key.values, s.key.values]))
    kc_q = allkeys.get_indexer(q.key.values).astype(np.int64)
    kc_s = allkeys.get_indexer(s.key.values).astype(np.int64)
    s_ts = (np.round(s.t_known.values * SEC) - t0).astype(np.int64)
    s_pr = np.round(s.lp.values.astype(float) * 1e6).astype(np.int64)
    q_pr = np.round(q.lp.values[fin].astype(float) * 1e6).astype(np.int64)
    sale_set = pd.MultiIndex.from_arrays([kc_s * SH + s_ts, s_pr])
    probe = pd.MultiIndex.from_arrays([kc_q[fin] * SH + vs[fin], q_pr])
    sale = probe.isin(sale_set) if len(s) else np.zeros(fin.sum(), bool)
    sold = (~has_next) & sale
    keep = has_next | sold
    out = pd.DataFrame({'key': q.key.values[fin][keep], 't_obs': tq[fin][keep], 'v': vu[fin][keep],
                        'a': q.lp.values[fin][keep].astype(float), 'g': (vu[fin] - tq[fin])[keep],
                        'y': (partial | sold)[keep].astype(np.int8)})
    return out.sort_values(['v', 'key', 't_obs', 'a']).reset_index(drop=True)


def trailing_median(lp, n_last=20, n_min=3):
    """med[m] = median(lp[max(0, m - n_last):m]) for m = 0..len(lp) (NaN when m < n_min)."""
    n = len(lp)
    med = np.full(n + 1, np.nan)
    head = lp[:min(n_last, n)].tolist()
    for m in range(n_min, min(n_last, n + 1)):
        x = sorted(head[:m])
        med[m] = x[m // 2] if m % 2 else 0.5 * (x[m // 2 - 1] + x[m // 2])
    if n >= n_last:
        from numpy.lib.stride_tricks import sliding_window_view
        med[n_last:] = np.median(sliding_window_view(lp, n_last), axis=1)
    return med


def fast_quantile(x, q):
    """numpy's default (linear) quantile for a small 1-D array."""
    x = np.sort(x)
    p = q * (len(x) - 1)
    lo = int(p)
    if lo + 1 >= len(x):
        return float(x[-1])
    return float(x[lo] + (p - lo) * (x[lo + 1] - x[lo]))


class CensoredQuoteFair(Forecaster):
    name = 'cq_filter'

    def __init__(self, q_level=None, q_slope=None, trend_segments=('Cash/NX',), R_sale=0.13 ** 2,
                 rho=0.5, huber_c=2.0, use_outcomes=True, w_out=1.0, adaptive_alpha=True,
                 alpha_hl_days=0.25, alpha_c0=20.0, use_asks=False, w_ask=0.05, ask_tau=0.2,
                 N_sig=40.0, clip_sig=3.0, P_slope0=0.05 ** 2, slope0=None, mix_w=0.0, mix_hl_days=0.25,
                 use_book=False, w_book=0.1, book_tau=0.2, book_age_h=3.0, book_min=3, book_dt_h=1.0,
                 name=None):
        self.q_level = dict(q_level or {'default': 0.003, 'Cash/NX': 0.006})     # log10^2 per day
        self.q_slope = dict(q_slope or {'default': 0.0, 'Cash/NX': 0.002})       # (log10/day)^2 per day
        self.trend_segments = tuple(trend_segments or ())
        self.R_sale, self.rho, self.huber_c = R_sale, rho, huber_c
        self.use_outcomes, self.w_out = use_outcomes, w_out
        self.adaptive_alpha, self.alpha_hl, self.alpha_c0 = adaptive_alpha, alpha_hl_days, alpha_c0
        self.use_asks, self.w_ask, self.ask_tau = use_asks, w_ask, ask_tau
        self.N_sig, self.clip_sig, self.P_slope0 = N_sig, clip_sig, P_slope0
        self.slope0_fixed = slope0
        self.mix_w, self.mix_hl = mix_w, mix_hl_days
        self.use_book, self.w_book, self.book_tau = use_book, w_book, book_tau
        self.book_age, self.book_min = book_age_h / 24.0, book_min
        self.book_dt = book_dt_h / 24.0
        self.m_book = 0.1
        if name:
            self.name = name
        # fitted constants (fit())
        self.d_seen, self.c_out, self.k_sig = 0.08, 0.0, 1.0
        self.sig0 = {'default': 0.12}
        self.slope0 = dict(slope0 or {'default': 0.0})
        self.alpha_f, self.beta = 0.9, 5.0
        self.kappa, self.delta_ref = 0.0, 0.0
        self.m_ask = 0.1

    # ------------------------------------------------------------------ fit (pre-test only)
    def _collect(self, ev, w_out, w_ask, adaptive, w_book=0.0):
        saved = self.w_out, self.w_ask, self.adaptive_alpha, self.w_book
        self.w_out, self.w_ask, self.adaptive_alpha, self.w_book = w_out, w_ask, adaptive, w_book
        self.prepare(ev)
        S, O, A, B = [], [], [], []
        for k in ev.all_keys():
            res = self._run_key(k, collect=True)
            if res is None:
                continue
            sg = self._seg.get(k, 'default')
            S += [(sg, k) + r for r in res['sale_resid']]
            O += [(sg, k) + r for r in res['out_x']]
            A += [(sg, k) + r for r in res['ask_x']]
            B += [(sg, k) + r for r in res['book_x']]
        self.w_out, self.w_ask, self.adaptive_alpha, self.w_book = saved
        self._last_book = pd.DataFrame(B, columns=['seg', 'key', 't', 'x'])
        S = pd.DataFrame(S, columns=['seg', 'key', 't', 'y', 'seen', 'f', 'n', 'D', 'P'])
        O = pd.DataFrame(O, columns=['seg', 'key', 'v', 'x', 'g', 'y', 'xref'])
        A = pd.DataFrame(A, columns=['seg', 'key', 't', 'x'])
        return S, O, A

    def fit(self, events, t_cutoff):
        from scipy.optimize import minimize
        ev = events
        # pass 1: sales-only filter (outcomes and asks collected, not applied); twice to settle d_seen
        for _ in range(2):
            S, O, A = self._collect(ev, 0.0, 0.0, False)
            ok = S.n >= 10
            r = S.y - S.f
            self.d_seen = float(np.median(r[ok & (S.seen == 1)]) - np.median(r[ok & (S.seen == 0)]))
        if self.slope0_fixed is None:
            m = ok & (S.seg == 'Cash/NX')
            num = den = 0.0
            for k, g in S[m].groupby('key'):
                if len(g) < 10:
                    continue
                tc = g.t.values - g.t.values.mean()
                yk = g.y.values - g.seen.values * self.d_seen
                yc = np.clip(yk - np.median(yk), -0.3, 0.3)
                num += (tc * yc).sum()
                den += (tc * tc).sum()
            self.slope0 = {'default': 0.0, 'Cash/NX': float(num / den) if den > 0 else 0.0}
        # hazard on outcomes vs the sales-only latent fair
        if len(O):
            x, g, y = O.x.values, O.g.values, O.y.values

            def nll(p):
                eta = p[0] + p[1] * np.minimum(x, 0)
                H = g * np.exp(np.clip(eta, -30, 10))
                return -np.where(y == 1, np.log(-np.expm1(-H) + 1e-300), -H).sum()
            p = minimize(nll, [0.5, 4.0], method='Nelder-Mead',
                         options={'maxiter': 4000, 'xatol': 1e-6, 'fatol': 1e-6}).x
            self.alpha_f, self.beta = float(p[0]), float(p[1])
            xr = O.xref.values
            okr = np.isfinite(xr)
            self.delta_ref = float(np.median((x - xr)[okr]))
            H0 = g[okr] * np.exp(self.beta * np.minimum(xr[okr] + self.delta_ref, 0))
            # the running index is a ratio (Poisson-type) estimator on the reference; kappa maps it to alpha_f
            self.kappa = float(self.alpha_f - np.log(y[okr].sum() / H0.sum()))
        if len(A):
            self.m_ask = float(np.quantile(A.x.values, self.ask_tau))
        if len(self._last_book):
            self.m_book = float(np.median(self._last_book.x.values))
        # pass 2: the full model -> centre, segment dispersion priors; pass 3 -> sigma scale
        wo = self.w_out if self.use_outcomes else 0.0
        wa = self.w_ask if self.use_asks else 0.0
        wb = self.w_book if self.use_book else 0.0
        S, O2, A2 = self._collect(ev, wo, wa, self.adaptive_alpha, wb)
        ok = (S.n >= 10).values
        self.prepare(ev)
        self.c_out = 0.0
        self.c_out = float(np.median((S.y - S.f - self._center(S.t.values))[ok]))
        e = (S.y - S.f - self._center(S.t.values)).values
        sig0 = {'default': float(1.4826 * np.median(np.abs(e[ok])))}
        for sg in SEGS:
            m = ok & (S.seg == sg).values
            if m.sum() >= 200:
                sig0[sg] = float(1.4826 * np.median(np.abs(e[m])))
        self.sig0 = sig0
        S2, _, _ = self._collect(ev, wo, wa, self.adaptive_alpha, wb)
        ok = (S2.n >= 10).values
        self.prepare(ev)
        e = (S2.y - S2.f - self._center(S2.t.values)).values
        base = np.sqrt((1.2533 * S2.D.values) ** 2 + S2.P.values)
        self.k_sig = float(np.quantile(np.abs(e[ok]) / base[ok], 0.8) / 1.2816)
        self._fit_diag = {'d_seen': self.d_seen, 'c_out': self.c_out, 'k_sig': self.k_sig, 'sig0': sig0,
                          'slope0': self.slope0, 'alpha_f': self.alpha_f, 'beta': self.beta,
                          'kappa': self.kappa, 'delta_ref': self.delta_ref, 'm_ask': self.m_ask, 'm_book': self.m_book,
                          'n_out': len(O), 'n_ask': len(A), 'n_sales_scored': int(ok.sum())}
        return self

    # ------------------------------------------------------------------ prepare
    def prepare(self, events):
        self.events = events
        self._cache = {}
        self._seg = events.keys.set_index('key').segment.to_dict()
        self._out = None
        self._alpha = None
        s = events.sales
        s = s[~s.fat_finger.astype(bool)]
        tk = s.t_known.values
        h = self.mix_hl / np.log(2)
        t0 = tk[0] if len(tk) else 0.0
        w = np.exp((tk - t0) / h)
        self._mix = (tk, np.cumsum(w * s.seen.values), np.cumsum(w), t0, h)
        return self

    def _center(self, t):
        """c_out + mix_w * d_seen * pi(t), pi from sales known strictly before t."""
        t = np.asarray(t, float)
        if self.mix_w == 0:
            return np.full(t.shape, self.c_out)
        tk, cs, cw, t0, h = self._mix
        i = np.searchsorted(tk, t, side='left') - 1
        dec = np.exp(-(t - t0) / h)
        a = np.where(i >= 0, cs[np.maximum(i, 0)], 0.0) * dec
        b = np.where(i >= 0, cw[np.maximum(i, 0)], 0.0) * dec
        pi = (a + 20 * 0.2) / (b + 20)
        return self.c_out + self.mix_w * self.d_seen * pi

    def _outcomes(self):
        """Global outcome table (lazy) with the cheap causal reference and the market-wide alpha index."""
        if self._out is not None:
            return self._out
        ev = self.events
        O = outcome_table(ev)
        xref = np.full(len(O), np.nan)
        for k, idx in O.groupby('key').indices.items():
            sa = ev.sales_arrays(k)
            keep = ~sa['fat_finger'].astype(bool)
            tk, lp = sa['t_known'][keep], sa['lp'][keep].astype(float)
            n = np.searchsorted(tk, O.t_obs.values[idx], side='left')
            xref[idx] = trailing_median(lp)[n]
        O['xref'] = xref - O.a.values           # reference minus ask
        per_key = O.groupby('key').indices
        self._out = (O, per_key)
        if self.adaptive_alpha:
            ok = np.isfinite(O.xref.values)
            v = O.v.values[ok]
            H0 = O.g.values[ok] * np.exp(self.beta * np.minimum(O.xref.values[ok] + self.delta_ref, 0))
            y = O.y.values[ok].astype(float)
            h = self.alpha_hl / np.log(2)
            t0 = v[0] if len(v) else 0.0
            w = np.exp((v - t0) / h)
            self._alpha = (v, np.cumsum(w * y), np.cumsum(w * H0), t0, h)
        return self._out

    def _alpha_at(self, taus):
        """Market-wide alpha for outcomes known at taus, from outcomes with v < tau only."""
        if not self.adaptive_alpha or self._alpha is None or len(self._alpha[0]) == 0:
            return np.full(len(taus), self.alpha_f)
        v, cy, cH, t0, h = self._alpha
        i = np.searchsorted(v, taus, side='left') - 1
        dec = np.exp(-(taus - t0) / h)
        sy = np.where(i >= 0, cy[np.maximum(i, 0)], 0.0) * dec
        sH = np.where(i >= 0, cH[np.maximum(i, 0)], 0.0) * dec
        c0 = self.alpha_c0
        return self.kappa + np.log((sy + c0 * np.exp(self.alpha_f - self.kappa)) / (sH + c0))

    # ------------------------------------------------------------------ per-key filter
    def _key_events(self, key, need_out, need_ask, need_book=False):
        ev = self.events
        a = ev.sales_arrays(key)
        out = []
        keep = ~a['fat_finger'].astype(bool)
        ts, lp, seen = a['t_known'][keep], a['lp'][keep].astype(float), a['seen'][keep].astype(int)
        if len(ts):
            cut = np.flatnonzero(np.diff(ts) != 0) + 1
            for i, j in zip(np.r_[0, cut], np.r_[cut, len(ts)]):
                out.append((float(ts[i]), 0, (lp[i:j], seen[i:j])))
        if need_out:
            O, per_key = self._outcomes()
            idx = per_key.get(key)
            if idx is not None:
                vv = O.v.values[idx]
                al = self._alpha_at(vv)
                for vi, ai, gi, yi, xr, ali in zip(vv, O.a.values[idx], O.g.values[idx], O.y.values[idx],
                                                   O.xref.values[idx], al):
                    out.append((float(vi), 1, (float(ai), float(gi), int(yi), float(xr), float(ali))))
        if need_ask:
            q = ev.quotes_arrays(key)
            last = {}
            for ti, li, ai in zip(q['t'], q['lineage_id'], q['lp']):
                p = last.get(li)
                if p is None or p != ai:
                    out.append((float(ti), 2, float(ai)))
                last[li] = ai
        if need_book:
            q = ev.quotes_arrays(key)
            tq, vu, ql = q['t'], q['valid_until'], q['lp'].astype(float)
            if len(tq):
                inst = np.unique(tq)
                lo = np.searchsorted(tq, inst - self.book_age, side='left')
                hi = np.searchsorted(tq, inst, side='right')
                for tau, a0, b0 in zip(inst, lo, hi):
                    if b0 - a0 < self.book_min:
                        continue
                    v = vu[a0:b0]
                    x = ql[a0:b0][~(v <= tau)]          # superseded at or before tau: gone
                    if len(x) >= self.book_min:
                        out.append((float(tau), 3, fast_quantile(x, self.book_tau)))
        out.sort(key=lambda e: (e[0], e[1]))
        return out

    def _run_key(self, key, collect=False):
        seg = self._seg.get(key, 'default')
        need_out = collect or (self.use_outcomes and self.w_out > 0)
        need_ask = collect or (self.use_asks and self.w_ask > 0)
        need_book = collect or (self.use_book and self.w_book > 0)
        evs = self._key_events(key, need_out, need_ask, need_book)
        w_book = self.w_book if self.use_book else 0.0
        m_book = self.m_book
        book_x = []
        t_book = None
        if not evs:
            return None
        qL = _sd(self.q_level, seg)
        trend = seg in self.trend_segments
        qS = _sd(self.q_slope, seg) if trend else 0.0
        s0 = _sd(self.slope0, seg) if trend else 0.0
        R = self.R_sale
        sqR = np.sqrt(R)
        D0 = _sd(self.sig0, seg) / 1.2533
        c, d_seen = self.huber_c, self.d_seen
        st = np.array([e[0] for e in evs if e[1] == 0])
        cen_v = self._center(st) if len(st) else np.array([])
        ci = 0
        w_out = self.w_out if self.use_outcomes else 0.0
        w_ask = self.w_ask if self.use_asks else 0.0
        beta, m_ask, tau_a = self.beta, self.m_ask, self.ask_tau
        lam1 = 1.0 / self.N_sig
        clipD = self.clip_sig * 1.2533
        init = False
        f = s = 0.0
        P11 = P12 = P22 = 0.0
        tl = None
        D = D0
        nsales = 0
        first = []
        T, F, S_, PP, DD = [], [], [], [], []
        sale_resid, out_x, ask_x = [], [], []
        for tau, typ, pay in evs:
            if init and tau > tl:
                dt = tau - tl
                f += s * dt
                P11 += 2 * dt * P12 + dt * dt * P22 + qL * dt + qS * dt ** 3 / 3
                P12 += dt * P22 + qS * dt * dt / 2
                P22 += qS * dt
                tl = tau
            if typ == 0:
                ys, kinds = pay
                cen_here = cen_v[ci]
                ci += 1
                yk = ys - d_seen * kinds
                n = len(ys)
                if not init:
                    first.extend(yk.tolist())
                    nsales += n
                    if len(first) < 3:
                        continue
                    f = float(np.median(first))
                    s = s0
                    P11, P12, P22 = R / len(first), 0.0, (self.P_slope0 if trend else 0.0)
                    tl = tau
                    init = True
                else:
                    if collect:
                        for y1, k1 in zip(ys, kinds):
                            sale_resid.append((tau, float(y1), int(k1), f, nsales, D, P11))
                    lim = c * np.sqrt(P11 + R)
                    v = np.clip(yk - f, -lim, lim)
                    vbar = float(v.mean())
                    neff = n / (1 + (n - 1) * self.rho)
                    Sc = P11 + R / neff
                    K1, K2 = P11 / Sc, P12 / Sc
                    fo = f + cen_here
                    f += K1 * vbar
                    s += K2 * vbar
                    P11, P12, P22 = P11 - K1 * P11, P12 - K1 * P12, P22 - K2 * P12
                    rr = np.minimum(np.abs(ys - fo), clipD * D)
                    lam = 1 - (1 - lam1) ** neff
                    D = (1 - lam) * D + lam * float(rr.mean())
                    nsales += n
            elif typ == 1:
                if not init:
                    continue
                aq, g, yv, xr, al = pay
                x = f - aq
                if collect:
                    out_x.append((tau, x, g, yv, xr))
                if w_out <= 0 or x >= 0:
                    continue          # hazard is flat for asks below fair: no information about f
                H = g * np.exp(min(al + beta * x, 5.0))
                if yv == 0:
                    g1 = -beta * H
                    J = beta * beta * H
                else:
                    E = np.expm1(H)
                    if E <= 1e-12:
                        continue
                    g1 = beta * H / E
                    J = beta * beta * H * (H * (E + 1) - E) / (E * E)
                if J <= 1e-12:
                    continue
                Reff = 1.0 / (w_out * J)
                veff = g1 / J
                lim = c * np.sqrt(P11 + Reff)
                veff = min(max(veff, -lim), lim)
                Sc = P11 + Reff
                K1, K2 = P11 / Sc, P12 / Sc
                f += K1 * veff
                s += K2 * veff
                P11, P12, P22 = P11 - K1 * P11, P12 - K1 * P12, P22 - K2 * P12
            elif typ == 3:
                if not init:
                    continue
                if collect:
                    book_x.append((tau, pay - f))
                if w_book <= 0:
                    continue
                # information rate capped: a book re-read within book_dt carries only part of a full look
                frac = 1.0 if t_book is None else min(1.0, (tau - t_book) / self.book_dt)
                t_book = tau
                if frac <= 0:
                    continue
                Rb = R / (w_book * frac)
                lim = c * np.sqrt(P11 + Rb)
                v = min(max(pay - m_book - f, -lim), lim)
                Sc = P11 + Rb
                K1, K2 = P11 / Sc, P12 / Sc
                f += K1 * v
                s += K2 * v
                P11, P12, P22 = P11 - K1 * P11, P12 - K1 * P12, P22 - K2 * P12
            else:
                if not init:
                    continue
                aq = pay
                if collect:
                    ask_x.append((tau, aq - f))
                if w_ask <= 0:
                    continue
                score = tau_a - (1.0 if aq < f + m_ask else 0.0)
                veff = -score * sqR
                Sc = P11 + R / w_ask
                K1, K2 = P11 / Sc, P12 / Sc
                f += K1 * veff
                s += K2 * veff
                P11, P12, P22 = P11 - K1 * P11, P12 - K1 * P12, P22 - K2 * P12
            T.append(tau); F.append(f); S_.append(s); PP.append((P11, P12, P22)); DD.append(D)
        if not T:
            return None
        res = {'T': np.array(T), 'F': np.array(F), 'S': np.array(S_), 'P': np.array(PP), 'D': np.array(DD),
               'qL': qL, 'qS': qS}
        if collect:
            res.update(sale_resid=sale_resid, out_x=out_x, ask_x=ask_x, book_x=book_x)
        return res

    def predict(self, key, times):
        times = np.asarray(times, float)
        if key not in self._cache:
            self._cache[key] = self._run_key(key)
        r = self._cache[key]
        fair = np.full(len(times), np.nan)
        sig = np.full(len(times), np.nan)
        if r is None:
            return fair, sig
        i = np.searchsorted(r['T'], times, side='left') - 1
        ok = i >= 0
        j = i[ok]
        dt = times[ok] - r['T'][j]
        P = r['P'][j]
        P11 = P[:, 0] + 2 * dt * P[:, 1] + dt * dt * P[:, 2] + r['qL'] * dt + r['qS'] * dt ** 3 / 3
        fair[ok] = r['F'][j] + r['S'][j] * dt + self._center(times[ok])
        sig[ok] = self.k_sig * np.sqrt((1.2533 * r['D'][j]) ** 2 + P11)
        return fair, sig
