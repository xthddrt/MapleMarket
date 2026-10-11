"""fair_v3: a robust damped-trend exponential smoother (continuous-time Holt) per item, keyed by item_id.

    import sys; sys.path.insert(0, '<repo>/research/fairprice')
    from fair_v3 import FairModel
    m = FairModel.from_db()                      # item-keyed events, constants fitted on data < T_END - 0.5
    m = FairModel.from_db(t_fit=t0)              # a backtest buying from t0: every constant from data < t0
    fair, sigma = m.predict('5680001', times)    # log10 mesos per item; sigma = spread of sale prices
    lo = m.band('5680001', times, 0.10)          # empirical 10% quantile of where a sale prints
    path = m.path('5680001')                     # DataFrame for plotting
    slope = m.slope('5680001', times)            # the item's trend, log10 per day

The whole model (log10 mesos per item, t in days; FAIR_V3.md has the evidence):

  forecast   f(t) = L + s0*dt + (s - s0)*g(dt),  g(dt) = (1 - phi^dt)/(-ln phi),  dt = t - t_last
             (state after the last observation strictly before t; s0 = 0, or the pooled NX slope for Cash/NX)
  sale scan  y = median log10 price of the item's sales seen in that scan; e = clip(y - f, +-c*sigma)
             L <- f + a*e,  s <- s0 + phi^dt*(s - s0) + beta*a*e,
             a = max(min(alpha, max(a_lo, 1 - exp(-dt_scan/tau))), 1/(m+1)), m = scans so far
             per sale: sigma2 <- sigma2 + w*(min(r^2, 4*sigma2) - sigma2), r = price - f, w = max(kappa, 1/(n0+n))
  book tick  every 30 min: Q = 25th pct of the live market-wide book (latest reading per listing, <= 6 h old);
             e = clip(Q - p - f, +-c*sigma);  L <- f + alpha_q*e,  s <- ... + beta*alpha_q*e,  p <- p + kappa_p*e
  output     fair = f(t) + d*exp(-dt/20 min) (glide: d = the last update's step, so changes appear as short
             ramps);  sigma = k*sqrt(sigma2*(1 + 1/n)), n = sales seen so far, k = one calibration factor
  NX pool    s0(t) = median slope of the Cash/NX items with >= 20 sales (one shared number, 30-min clock)
  cold start the first observation sets L; s = s0; sigma2 and p start at their category priors
  priors     sigma2 prior per category: squared residuals of each sale against the median of the item's
             previous 20 sales (>= 10 known strictly before it), so it does not grow with the price trend
             or with the snapshot's length (s0_ref='median': the earlier all-history median reference)

Fitting (fit(events, t_cutoff)): every constant (sigma2 / premium priors, k, the band quantiles) is fitted
only on events known strictly before t_cutoff (events reaching past it are truncated first) and
fit_info['t_cutoff'] records it: a backtest that buys from t0 must fit with t_cutoff <= t0
(from_db(t_fit=t0)). refit_copy(events) refits a copy on other (e.g. truncated) events with the same cutoff,
for causality checks that cover the fitted constants too.

Every sale enters at its recorded price (no seen/SOFS adjustment); fat-finger sales (> 10x off the running
median of the item) are skipped; clipping only limits a surprise's influence. Keys are item_ids: the stat
buckets of an equipment item are one item. Causal: the state at t is the state after the last
observation strictly before t, carried forward in closed form.
"""
import copy
import math
import os
import sys

import numpy as np
import pandas as pd
from scipy.stats import norm

HARNESS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'harness')
if HARNESS not in sys.path:
    sys.path.insert(0, HARNESS)
from interface import Forecaster  # noqa: E402
from data import Events, load_events, T_END, T_CUTOFF, ONE_SECOND, _running_fat_finger  # noqa: E402

GROUPS = ('Cash/NX', 'Etc', 'Use', 'Equip', 'Setup')
ANCHOR = 2461320.0                # fixed origin of the 30-minute book clock (julian day)
HOUR = 1.0 / 24
Z_LEVELS = (0.01, 0.025, 0.05, 0.10, 0.159, 0.20, 0.25, 0.50, 0.75, 0.80, 0.841, 0.90, 0.95, 0.975, 0.99)

# Global hyperparameters (log10, days). A value may be a dict {category: value}. Chosen on the pre-test
# folds only (work_v3/validate_v3.py); FAIR_V3.md lists the evidence.
DEFAULTS = dict(
    alpha=0.08,       # level weight of one sale scan (after the cold start 1/(m+1))
    alpha_q=0.03,     # level weight of one 30-minute book tick
    beta=1.0,         # slope gain (per day): the slope moves by beta * (level move)
    phi=0.9,          # share of an item's own slope kept per day (damping; half-life 6.6 days)
    c=1.25,           # clip of a surprise, in sigma
    kappa=0.01,       # weight of one sale in the sigma2 average
    clip_v=4.0,       # clip of a squared sale error in that average, in sigma2
    n0=30,            # prior pseudo-sales of sigma2 (cold start)
    kappa_p=0.03,     # weight of one book tick in the ask premium
    tau_out_h=0.33,   # output glide: the published fair relaxes to the new forecast in ~20 min (0 = off)
    tau_h=0.5,        # a sale scan dt after the previous one gets min(alpha, max(a_lo, 1 - exp(-dt/tau))):
    a_lo=0.03,        #   scans that follow quickly count less, so fair does not depend on the scrape rate (0 = off)
    nx_pool=True,     # Cash/NX: an item's slope reverts to the pooled NX slope instead of 0
    pool_min_n=20,    # items in the pool need this many sales
    use_quotes=True, q_pct=0.25, age_cap_h=6.0, min_q=3,
    cal_target=0.80, cal_days=1.0,
    s0_ref='prev20',  # sigma2 prior: residuals vs the previous-20-sale median ('median': vs all-history median)
)
S0_PRIOR_MIN = 10     # prev20 reference: a sale's residual counts when >= 10 sales of the item are known before it
S0_MIN_RES = 5        #   and an item contributes when it has >= 5 such residuals
S0_WINDOW = 20


def _bucketed(events):
    """True when the events are keyed by stat bucket (harness load_events: '1472005|0') instead of item_id."""
    return bool(events.keys.key.astype(str).str.contains('|', regex=False).any())


EQUIP_STATS = True   # owner, 2026-10-11: regular equipment's sales and asks enter as their typical copy's price


def _equip_adjust(s, q):
    """Regular equipment (owner, 2026-10-11; equip_value.py): every sale and ask of an unscrolled copy with verified
    stats enters at its TYPICAL copy's price, log10 price - (copy score - the item's typical score), so the item's
    fair is its typical copy's from sales AND quotes; scrolled copies and copies whose stats aren't known are left
    out (owner). The typical score is causal: the median score of the item's such copies SOLD strictly before the
    row's time (at least equip_value.MIN_TYPICAL_SALES); until then the row enters at its own price. Other items:
    unchanged. Keeps the raw price as lp_raw / price_raw. Returns (sales, quotes)."""
    import json
    import sqlite3
    import mm_paths
    if mm_paths.REPO not in sys.path:
        sys.path.insert(0, mm_paths.REPO)
    import equip_value as EV
    db = sqlite3.connect(mm_paths.ro_uri(), uri=True)
    slots = EV.load_slots(db)

    def scores(sql):
        out = {}
        for i, iid, st in db.execute(sql):
            if iid in slots:
                x = json.loads(st)
                if EV.scrolled(x, slots[iid]) is False:
                    sc = EV.score(x)
                    if sc is not None:
                        out[int(i)] = sc
        return out
    s_sc = scores("SELECT id, item_id, stats FROM sales WHERE stats_checked = 1 AND stats IS NOT NULL AND item_id IS NOT NULL")
    l_sc = scores("SELECT id, item_id, stats FROM listings WHERE stats_checked = 1 AND stats IS NOT NULL AND item_id IS NOT NULL")
    db.close()
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'deepdive', 'quotes'))
    import quote_book
    qe = pd.read_pickle(quote_book.quote_events_path())[['quote_id', 'listing_id']]
    q2l = dict(zip(qe.quote_id.values, qe.listing_id.values))
    s = s.copy()
    q = q.copy()
    s['lp_raw'], s['price_raw'] = s.lp, s.price_each
    q['lp_raw'], q['price_raw'] = q.lp, q.price_each
    eq_s = s.item_id.isin(slots).values
    eq_q = q.item_id.isin(slots).values
    ssc = np.array([s_sc.get(int(i), np.nan) for i in s.sale_id.values])
    qsc = np.array([l_sc.get(int(q2l[x]), np.nan) if x in q2l else np.nan for x in q.quote_id.values])
    # each item's typical score at a time: the median of its scored sales' scores seen strictly before it
    typ_s, typ_q = np.full(len(s), np.nan), np.full(len(q), np.nan)
    known = eq_s & ~np.isnan(ssc)
    for iid in np.unique(s.item_id.values[known]):
        m = known & (s.item_id.values == iid)
        o = np.argsort(s.t_known.values[m], kind='mergesort')
        tt, vv = s.t_known.values[m][o], ssc[m][o]
        med = np.full(len(tt) + 1, np.nan)               # median of the first n scores, n = 0..len
        for n in range(EV.MIN_TYPICAL_SALES, len(tt) + 1):
            med[n] = np.median(vv[:n])
        for typ, t, sel in ((typ_s, s.t_known.values, s.item_id.values == iid), (typ_q, q.t.values, q.item_id.values == iid)):
            idx = np.flatnonzero(sel)
            typ[idx] = med[np.searchsorted(tt, t[idx], side='left')]
    for d, eq, sc, typ in ((s, eq_s, ssc, typ_s), (q, eq_q, qsc, typ_q)):
        adj = eq & ~np.isnan(sc) & ~np.isnan(typ)
        lp = d.lp.values.astype(float).copy()
        lp[adj] -= sc[adj] - typ[adj]
        d['lp'] = lp
        d['price_each'] = np.where(adj, 10 ** lp, d.price_each.values)
        d['eq_adj'] = adj                                 # (entered as its typical copy's price)
    s = s[~(eq_s & np.isnan(ssc))]                       # scrolled / stats unknown: left out (owner)
    q = q[~(eq_q & np.isnan(qsc))]
    return s, q


def item_events(ev, equip_stats=None):
    """The harness events re-keyed by item_id (stat buckets merged; fat-finger flag recomputed per item).
    equip_stats (default EQUIP_STATS): regular equipment's sales and asks as their typical copy's (_equip_adjust)."""
    s = ev.sales.copy()
    q = ev.quotes.copy()
    if EQUIP_STATS if equip_stats is None else equip_stats:
        s, q = _equip_adjust(s, q)
    s['key'] = s.item_id.map({i: str(i) for i in s.item_id.unique()})   # = astype(str), one string per item
    q['key'] = q.item_id.map({i: str(i) for i in q.item_id.unique()})
    s['fat_finger'] = _running_fat_finger(s.key.values.astype(str), s.t_known.values, s.lp.values)
    k = ev.keys.drop_duplicates('item_id').copy()
    k['key'] = k.item_id.astype(str)
    k['bucket'] = ''
    k = k.sort_values('key').reset_index(drop=True)
    return Events(s.reset_index(drop=True), q.reset_index(drop=True), k,
                  t_known_max=getattr(ev, 't_known_max', None))


def _g(phi, dt):
    """Damped-trend horizon: integral of phi^u over [0, dt] = (1 - phi^dt) / (-ln phi)."""
    lp = math.log(phi)
    return -np.expm1(lp * np.asarray(dt, float)) / -lp


class FairModel(Forecaster):
    """fair_v3 (harness-compatible: fit / prepare / predict; standalone: from_db / predict / band / path)."""
    name = 'fair_v3'

    def __init__(self, name=None, **kw):
        bad = set(kw) - set(DEFAULTS)
        if bad:
            raise TypeError(f'unknown parameters {sorted(bad)}')
        self.p = {**DEFAULTS, **kw}
        for nm, v in self.p.items():                 # a {category: value} parameter must cover every group
            if isinstance(v, dict):
                extra = set(v) - set(GROUPS) - {'default'}
                miss = [g for g in GROUPS if g not in v] if 'default' not in v else []
                if extra or miss:
                    raise ValueError(f'{nm}: unknown groups {sorted(extra)}, no value for {miss} (add "default")')
        for g in GROUPS:
            ph = self.par('phi', g)
            if not 0.0 < ph < 1.0:                   # phi = 1 divides by log(phi) = 0; the damping needs (0, 1)
                raise ValueError(f'phi must be in (0, 1), got {ph} for {g}')
        if self.p['s0_ref'] not in ('prev20', 'median'):
            raise ValueError(f"s0_ref must be 'prev20' or 'median', got {self.p['s0_ref']!r}")
        if name:
            self.name = name
        self.s0 = None        # sigma2 prior per category
        self.p0 = None        # ask-premium prior per category
        self.k = 1.0          # sigma calibration factor
        self.zq = None
        self.fit_info = {}

    def par(self, name, g):
        v = self.p[name]
        return v.get(g, v.get('default')) if isinstance(v, dict) else v

    @classmethod
    def from_db(cls, t_fit=T_CUTOFF, equip_stats=None, **kw):
        """Item-keyed events (read-only, via the harness cache of research.db); every constant fitted on data
        known strictly before t_fit (default: the harness's T_CUTOFF = T_END - 0.5). A backtest that decides
        from t0 passes t_fit <= t0 (fit_info['t_cutoff'] records it)."""
        ev = item_events(load_events(index=False), equip_stats=equip_stats)
        m = cls(**kw)
        m.fit(ev.truncate(t_fit), t_fit)
        m.prepare(ev)
        return m

    def refit_copy(self, events):
        """A copy fitted on `events` with this model's cutoff and prepared on them (a causality check that
        covers the fitted constants: on events truncated at t >= t_cutoff it must predict exactly as self)."""
        g = copy.copy(self)
        g.p = dict(self.p)
        g.fit(events, self.fit_info['t_cutoff'])
        g.prepare(events)
        return g

    # ------------------------------------------------------------------ fit (pre-test data only)
    def fit(self, events, t_cutoff):
        if _bucketed(events):                    # harness load_events(): stat buckets -> items (review 1.9)
            events = item_events(events)
        if events.t_known_max is None or events.t_known_max > t_cutoff:   # only what is known before t_cutoff
            events = events.truncate(t_cutoff)
        self.zq = None                           # a refit starts clean (k, zq, priors)
        self.k = 1.0
        s = events.sales[~events.sales.fat_finger]
        self.s0 = _fit_s0(s, self.p['s0_ref'])
        self.p0 = {g: 0.12 for g in GROUPS}
        if self.p['use_quotes']:                 # premium prior: median (Q - f) of a sales-only pass
            self.prepare(events)
            self._collect = []
            for key in events.all_keys():
                self._run(key, collect=True)
            r = pd.DataFrame(self._collect, columns=['g', 'x'])
            self._collect = None
            allm = float(r.x.median()) if len(r) else 0.12
            for g in GROUPS:
                v = r.x[r.g == g]
                self.p0[g] = float((v.median() * len(v) + 50 * allm) / (len(v) + 50)) if len(v) else allm
        # calibration: k such that cal_target of the last pre-test day's sales fall within +-z sigma
        self.k = 1.0
        self.prepare(events)
        v = s[(s.t_known >= t_cutoff - self.p['cal_days']) & (s.t_known < t_cutoff)]
        z = []
        for key, gk in v.groupby('key'):
            t = gk.t_known.values - ONE_SECOND
            ok = events.n_known_sales(key, t) >= 10
            if ok.any():
                f, sg = self.predict(key, t[ok])
                z.append((gk.lp.values[ok] - f) / sg)
        z = np.concatenate(z) if z else np.array([])
        z = z[np.isfinite(z)]
        if len(z) > 100:
            self.k = float(np.quantile(np.abs(z), self.p['cal_target']) / norm.ppf(0.5 + self.p['cal_target'] / 2))
            self.zq = {q: float(np.quantile(z / self.k, q)) for q in Z_LEVELS}
        self.fit_info = dict(s0=self.s0, p0=self.p0, k=self.k, n_cal=int(len(z)), t_cutoff=float(t_cutoff),
                             t_data_max=float(s.t_known.max()) if len(s) else None)
        if self.fit_info['t_data_max'] is not None and not self.fit_info['t_data_max'] < t_cutoff:
            raise AssertionError('fit saw a sale at or after its cutoff')     # (raise: holds under python -O)
        self.prepare(events)
        return self

    # ------------------------------------------------------------------ prepare / predict
    def prepare(self, events):
        if _bucketed(events):                    # bucketed harness events: predict by item (review 1.9)
            events = item_events(events)
        self.events = events
        self._cache = {}
        self._kinfo = events.keys.set_index('key')
        return self

    def _key(self, key):
        return str(key).split('|')[0]                 # a bucketed key maps to its item

    def _state(self, key):
        key = self._key(key)
        if key not in self._kinfo.index:
            return None
        st = self._cache.get(key)
        if st is None:
            st = self._cache[key] = self._run(key)
        return st or None

    def _at(self, key, times):
        st = self._state(key)
        times = np.asarray(times, float)
        if st is None:
            return None, None, None, None
        i = np.searchsorted(st['t'], times, side='left') - 1      # last observation strictly before t
        ok = i >= 0
        ii = np.maximum(i, 0)
        dt = np.where(ok, times - st['t'][ii], 0.0)
        return st, ii, ok, dt

    def predict(self, key, times):
        st, ii, ok, dt = self._at(key, times)
        if st is None:
            n = len(np.atleast_1d(times))
            return np.full(n, np.nan), np.full(n, np.nan)
        sp = st['sp'][ii]
        fair = st['L'][ii] + sp * dt + (st['s'][ii] - sp) * _g(st['phi'], dt)
        if self.p['tau_out_h'] > 0:
            fair = fair + st['dev'][ii] * np.exp(-dt / (self.p['tau_out_h'] * HOUR))
        sig = self.k * np.sqrt(st['v'][ii])
        return np.where(ok, fair, np.nan), np.where(ok, sig, np.nan)

    def slope(self, key, times):
        """The item's trend at t, log10 per day (10**s - 1 = growth per day)."""
        st, ii, ok, dt = self._at(key, times)
        if st is None:
            return np.full(len(np.atleast_1d(times)), np.nan)
        sp = st['sp'][ii]
        return np.where(ok, sp + (st['s'][ii] - sp) * st['phi'] ** dt, np.nan)

    def band(self, key, times, p):
        """The p-quantile of where a sale prints at t: fair + zq(p) * sigma (pre-test empirical z quantiles)."""
        fair, sig = self.predict(key, times)
        return fair + (self.zq or {}).get(p, norm.ppf(p)) * sig

    def path(self, key, t0=None, t1=None, step_min=5.0):
        st = self._state(key)
        cols = ['t', 'fair_log10', 'sigma_log10', 'slope_d']
        if st is None:
            return pd.DataFrame(columns=cols)
        t1 = t1 if t1 is not None else (self.events.t_known_max or T_END)
        t0 = t0 if t0 is not None else st['t'][0]
        te = st['t'][(st['t'] >= t0) & (st['t'] < t1)]
        tt = np.unique(np.r_[np.arange(t0, t1, step_min / 1440.0), te, te + ONE_SECOND])
        f, s = self.predict(key, tt)
        return pd.DataFrame(dict(zip(cols, (tt, f, s, self.slope(key, tt)))))

    # ------------------------------------------------------------------ observations
    def _book(self, key):
        """30-minute ticks: the q_pct quantile of the live book (latest reading per lineage, scanned strictly
        before the tick, not known superseded, younger than age_cap_h), when >= min_q readings are live."""
        p = self.p
        q = self.events.quotes_arrays(key)
        t = q['t'].astype(float)
        if len(t) < p['min_q']:
            return np.array([]), np.array([])
        lp = q['lp'].astype(float)
        vu = q['valid_until'].astype(float)
        lin = pd.factorize(q['lineage_id'])[0]
        o = np.lexsort((t, lin))
        nxt = np.full(len(t), np.inf)
        same = lin[o][1:] == lin[o][:-1]
        nxt[o[:-1][same]] = t[o[1:]][same]                    # next reading of the same listing
        end = np.fmin(np.where(np.isnan(vu), np.inf, vu), nxt)
        cap = p['age_cap_h'] * HOUR
        dti = 0.5 * HOUR
        taus = ANCHOR + np.arange(int(np.floor((t.min() - ANCHOR) / dti)) + 1,
                                  int(np.floor((t.max() + cap - ANCHOR) / dti)) + 1) * dti
        Q = np.full(len(taus), np.nan)
        for a in range(0, len(taus), 256):
            tau = taus[a:a + 256]
            lo, hi = np.searchsorted(t, tau[0] - cap), np.searchsorted(t, tau[-1], side='right')
            if hi <= lo:
                continue
            tw, ew, xw = t[lo:hi], end[lo:hi], lp[lo:hi]
            age = tau[:, None] - tw[None, :]
            live = (age > 0) & (age < cap) & (ew[None, :] > tau[:, None])
            ox = np.argsort(xw, kind='stable')
            cw = np.cumsum(live[:, ox], axis=1)
            nl = cw[:, -1]
            j = np.minimum((cw < p['q_pct'] * nl[:, None]).sum(axis=1), len(xw) - 1)
            Q[a:a + 256] = np.where(nl >= p['min_q'], xw[ox][j], np.nan)
        ok = np.isfinite(Q)
        return taus[ok], Q[ok]

    # ------------------------------------------------------------------ the filter (one causal pass)
    def _run(self, key, collect=False):
        g = self._kinfo.at[key, 'segment']
        g = g if g in GROUPS else 'Etc'
        a = self.events.sales_arrays(key)
        keep = ~a['fat_finger']
        ts, ys = a['t_known'][keep], a['lp'][keep]
        E = []
        if len(ts):
            cut = np.r_[0, np.flatnonzero(np.diff(ts) != 0) + 1, len(ts)]
            E += [(float(ts[u]), 0, ys[u:w].tolist()) for u, w in zip(cut[:-1], cut[1:])]
        if self.p['use_quotes']:
            tb, qb = self._book(key)
            E += [(float(x), 1, float(y)) for x, y in zip(tb, qb)]
        if not E:
            return {}
        E.sort(key=lambda e: (e[0], e[1]))
        alpha, alpha_q, beta, phi, c = (self.par(x, g) for x in ('alpha', 'alpha_q', 'beta', 'phi', 'c'))
        kappa, n0, kappa_p = self.par('kappa', g), self.par('n0', g), self.par('kappa_p', g)
        clip_v = self.par('clip_v', g)
        tau_s, a_lo = self.par('tau_h', g) * HOUR, self.par('a_lo', g)
        tsl = None                       # time of the previous sale scan
        lphi = math.log(phi)
        pool = self._pool_fn() if (self.p['nx_pool'] and g == 'Cash/NX' and not collect) else None
        sp = 0.0                         # the slope's resting value (the pooled NX slope, else 0)
        L = s = 0.0
        v = self.s0[g]                   # sigma2
        prem = self.p0[g] if self.p0 else 0.12
        n = m = 0                        # sales and sale scans seen
        tl = None
        rt, rL, rs, rv, rp = [], [], [], [], []
        for t, ty, y in E:
            if tl is None:               # cold start: the first observation sets the level
                if pool is not None:
                    sp = s = pool(t)
                if ty == 0:
                    L = float(np.median(y))
                    n, m, tsl = len(y), 1, t
                else:
                    if collect:
                        continue
                    L = y - prem
            else:
                dt = t - tl
                dec = math.exp(lphi * dt)
                f = L + sp * dt + (s - sp) * (1.0 - dec) / -lphi      # forecast at t
                s = sp + (s - sp) * dec
                if pool is not None:
                    sp2 = pool(t)
                    s, sp = s + sp2 - sp, sp2
                cl = c * math.sqrt(v)
                if ty == 0:
                    ym = float(np.median(y)) if len(y) > 2 else sum(y) / len(y)
                    e = ym - f
                    e = cl if e > cl else -cl if e < -cl else e
                    w = alpha
                    if tau_s > 0 and tsl is not None:
                        w = min(alpha, max(a_lo, -math.expm1(-(t - tsl) / tau_s)))
                    w = max(w, 1.0 / (m + 1))
                    L = f + w * e
                    s += beta * w * e
                    for yy in y:                         # sigma2: every sale's raw error
                        n += 1
                        wk = max(kappa, 1.0 / (n0 + n))
                        v += wk * (min((yy - f) ** 2, clip_v * v) - v)
                    m += 1
                    tsl = t
                else:
                    if collect:
                        if n >= 10:
                            self._collect.append((g, y - f))
                        L = f
                        tl = t
                        continue
                    e = y - prem - f
                    e = cl if e > cl else -cl if e < -cl else e
                    L = f + alpha_q * e
                    s += beta * alpha_q * e
                    prem += kappa_p * e
            tl = t
            rt.append(t); rL.append(L); rs.append(s); rv.append(v * (1.0 + 1.0 / max(n, 1))); rp.append(sp)
        if not rt:
            return {}
        te = np.asarray(rt)
        last = np.r_[te[1:] != te[:-1], True]
        st = {'t': te[last], 'L': np.asarray(rL)[last], 's': np.asarray(rs)[last], 'v': np.asarray(rv)[last],
              'sp': np.asarray(rp)[last], 'phi': phi, 'g': g}
        st['dev'] = self._glide(st) if self.p['tau_out_h'] > 0 else None
        return st

    def _glide(self, st):
        """Optional output glide: after each update the published fair relaxes to the new forecast with time
        constant tau_out (dev = published - forecast just after the update; continuity defines it)."""
        te, L, s, sp, phi = st['t'], st['L'], st['s'], st['sp'], st['phi']
        dt = np.diff(te)
        end = L[:-1] + sp[:-1] * dt + (s[:-1] - sp[:-1]) * _g(phi, dt)     # forecast reached at the next update
        dec = np.exp(-dt / (self.p['tau_out_h'] * HOUR))
        dev = [0.0]
        for j in range(len(dt)):
            dev.append(end[j] + dev[-1] * dec[j] - L[j + 1])
        return np.asarray(dev)

    def _pool_fn(self):
        """Pooled NX slope at t: the median slope of the Cash/NX items with >= pool_min_n sales, read at the last
        30-minute tick before t (each item's own filter, slopes reverting to 0; causal)."""
        if '_pool' not in self._cache:
            keys = self.events.keys
            keys = keys.key[keys.segment == 'Cash/NX'].tolist()
            sub = copy.copy(self)
            sub.p = {**self.p, 'nx_pool': False}
            sub._cache = {}
            tmax = self.events.t_known_max or T_END
            dti = 0.5 * HOUR
            ticks = ANCHOR + np.arange(-4 * 48, int(np.ceil((tmax - ANCHOR) / dti)) + 1) * dti
            S = []
            for k in keys:
                st = sub._state(k)
                if st is None:
                    continue
                i = np.searchsorted(st['t'], ticks, side='left') - 1
                ok = (i >= 0) & (self.events.n_known_sales(k, ticks) >= self.p['pool_min_n'])
                ii = np.maximum(i, 0)
                S.append(np.where(ok, st['s'][ii] * st['phi'] ** (ticks - st['t'][ii]), np.nan))
            S = np.array(S)
            ok = np.isfinite(S).sum(0) >= 3
            med = np.zeros(len(ticks))
            med[ok] = np.nanmedian(S[:, ok], axis=0)
            self._cache['_pool'] = (ticks, med)
        ticks, med = self._cache['_pool']

        def f(t):
            j = np.searchsorted(ticks, t, side='left') - 1
            return float(med[j]) if j >= 0 else 0.0
        return f


def _fit_s0(s, ref='prev20'):
    """sigma2 prior per category: median over keys (>= 10 sales) of the mean squared residual (each clipped
    at 3 x 1.4826 MAD), shrunk to the all-category value (10 pseudo-keys). The residual of a sale is taken
    against the median of the key's previous S0_WINDOW sales known strictly before it (ref='prev20'; when >=
    S0_PRIOR_MIN are known, and the key needs S0_MIN_RES such sales), or against the key's all-history median
    (ref='median', fair_v3 before code review 3.2: that one grows with the trend and the snapshot's length)."""
    per, allv = {}, []
    for k, gk in s.groupby('key'):
        if len(gk) < 10:
            continue
        y = gk.lp.values
        if ref == 'median':
            r = y - np.median(y)
        else:
            if not (np.diff(gk.t_known.values) >= 0).all():        # (Events keeps sales sorted by t_known)
                gk = gk.sort_values('t_known', kind='stable')
                y = gk.lp.values
            t = gk.t_known.values
            c = np.searchsorted(t, t, side='left')                 # sales known strictly before each one
            idx = np.flatnonzero(c >= S0_PRIOR_MIN)
            if len(idx) < S0_MIN_RES:
                continue
            r = np.array([y[i] - np.median(y[c[i] - min(c[i], S0_WINDOW):c[i]]) for i in idx])
        sd = max(1.4826 * np.median(np.abs(r)), 0.03)
        x = float(np.mean(np.minimum(r * r, 9 * sd * sd)))
        per.setdefault(gk.segment.iloc[0], []).append(x)
        allv.append(x)
    am = float(np.median(allv)) if allv else 0.13 ** 2
    return {g: float((np.median(per[g]) * len(per[g]) + 10 * am) / (len(per[g]) + 10)) if per.get(g) else am
            for g in GROUPS}


class FairV3(FairModel):
    name = 'fair_v3'
