"""fair_v2: a smooth, pooled, robust state-space fair price f(key, t) -> (fair_log10, sigma_log10).

    import sys; sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice')
    from fair_v2 import FairModel, owner_baseline
    m = FairModel.from_db()                      # loads events, fits global constants on data < T_END - 0.5
    fair, sigma = m.predict('4000021', times)    # log10 mesos per item; sigma = spread of sale prices
    lo, hi = m.band('4000021', times, 0.10), m.band('4000021', times, 0.90)   # empirical-z quantiles
    path = m.path('4000021')                     # DataFrame for plotting (event times + 5-minute grid)

Everything is log10 mesos per item; times are julian days. FAIR_V2.md (next to this file) explains the
method for the owner, the formulas, the hyperparameters and the evidence. In short:

  fair_k(t)  = I_g(t) + Y_k(t) + (share_seen(t) - lam) * gap_g
  core_k     = A_j + h_b + D_k            Y_k = closed-form exponential relaxation of the core (tau_out)
  sigma_k(t) = smult * sqrt(s2_k + P_A + P_D)          (also relaxed, tau_sig)

  I_g   Cash/NX index: local linear trend (level + drift) of all Cash/NX sale clusters (one vote per key
        and scan), updated on a fixed 30-minute clock; carries the mesos-per-NX drift forward without lag.
        Other groups: none (I = 0).
  A_j   item level (shared by the stat buckets of one equipment item): robust Kalman random walk, with a
        regime-break guard (a one-sided run of standardised sale innovations raises its variance, at most
        to ad_pmax).
  h_b   hedonic stat-bucket offset of regular equipment ('-', '0', '+'), per equipment class, pre-test fit.
  D_k   bucket deviation (equipment), random walk with capped variance (shrinks a bucket to its item).
  b_k   the key's own ask premium (book quantile minus fair), a state learnt jointly with A_j.
  obs   sale clusters (all sales of a key in one scan, kind-adjusted: seen - (1-lam) gap, SOFS + lam gap)
        and, every 30 minutes, the 25th percentile of the key's live book (latest reading per lineage,
        <= 6 h old, not known superseded), each a Huber-clipped Kalman update whose effect on the core is
        capped (bounded influence).
  share_seen  market-wide share of seen sales, exponentially weighted with a 24 h half-life: a slow,
        common term that keeps fair at the median of the current mix of prints.
  s2_k  per-key running mean of clipped squared residuals of sales around fair, shrunk to a segment prior;
        P_A + P_D (level uncertainty) widens the band for new and thin keys and after a level break.

Causality: every quantity at t uses only events known strictly before t (a sale from t_known, a quote
reading from its scan time, a reading's valid_until only from valid_until on); predict() reads the state
after the last event with time < t (searchsorted side='left') and evolves it in closed form to t, so the
result never depends on the other times of the batch. All per-item work is lazy (computed on the first
predict of a key of that item), and prepare() only rebinds caches.
"""
import os
import sys

import numpy as np
import pandas as pd
from scipy.stats import norm

HARNESS = '/Users/sallyliu/MapleMarket/research/fairprice/harness'
if HARNESS not in sys.path:
    sys.path.insert(0, HARNESS)
from interface import Forecaster  # noqa: E402
from data import Events, load_events, T_END, T_CUTOFF, ONE_SECOND  # noqa: E402

DEFAULT_DB = 'file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro'
GROUPS = ('Cash/NX', 'Etc', 'Use', 'Equip', 'Setup')
ANCHOR = 2461320.0              # fixed origin of the index clock (julian day)
HOUR = 1.0 / 24
WEAPON = {'Dagger', 'One-handed Blunt Weapon', 'One-handed Sword', 'Claw', 'Wand', 'One-handed Axe', 'Spear',
          'Bow', 'Two-handed Sword', 'Two-handed Axe', 'Staff', 'Two-handed Blunt Weapon', 'Polearm', 'Crossbow',
          'Knuckle', 'Gun'}
ARMOR = {'Hat', 'Top', 'Bottom', 'Outfit', 'Shoes'}
CLASSES = ('weapon', 'shield', 'armor', 'accessory')
Z_LEVELS = (0.01, 0.025, 0.05, 0.10, 0.159, 0.20, 0.25, 0.50, 0.75, 0.80, 0.841, 0.90, 0.95, 0.975, 0.99)


def equip_class(item_type):
    if item_type in WEAPON:
        return 'weapon'
    if item_type == 'Shield':
        return 'shield'
    if item_type in ARMOR:
        return 'armor'
    return 'accessory'


# Hyperparameters (units: log10, days unless the name ends in _h = hours). Chosen on pre-test data only
# (research/fairprice/validate.py); FAIR_V2.md lists the evidence.
DEFAULTS = dict(
    lam=0.5,             # kind convention: observations are centred at SOFS level + lam * (seen - SOFS gap)
    lam_mode='market',   # 'market': fair adds (share_seen(t) - lam) * gap, share_seen = market-wide EW share of
                         # seen sales (a slow common term); 'fixed': fair stays at the lam convention
    lam_hl_h=24.0,       # half-life of that share (24 h: a slow low-pass; HIER used 3 h)
    # item level / bucket deviation
    q_A=0.002,           # random-walk variance of the item level per day
    P0=0.04,             # initial variance of a new item level
    q_D=0.001, tau_D=0.06,   # bucket deviation: random-walk variance per day, variance cap
    hub=1.5,             # Huber clip of innovations, in predictive sd
    rho=0.5,             # within-scan correlation of sales: R_cluster = s2 * (rho + (1 - rho) / n)
    dmax=0.008,          # largest change of the core per sale cluster of an established key
    dmax_q=0.006,        # ... per full-weight book observation
    pa_ref=0.0009,       # the caps widen by sqrt((P_A + P_D) / pa_ref) while the level is uncertain
    # adaptive level noise (regime-break guard; 0 = off)
    ad_n=8.0, ad_h=3.0, ad_k=1.0,   # EW memory (sales), alarm level (in sd of the EW mean), boost scale
    ad_zc=3.0,           # clip of the standardised innovation entering the guard's EW mean
    ad_pmax=0.01,        # ceiling of the boosted level variance P_A (audit fix: was unbounded, up to 0.17,
                         # so one mistyped print arriving while the EW mean sat near the alarm level could move
                         # fair by 25-36 %; 0.01 = a +-0.1 log10 (26 %) level uncertainty; inf = original)
    # ask premium state
    tau_b=0.06, q_b=0.001,
    # standing book
    use_quotes=True, q_pct=0.25, h_q=6.0, age_cap_h=6.0, min_q=3, min_w=1.0, Rq=0.01, rate_h=0.0,
    book_mode='tick',    # 'tick': every 30 min on a fixed clock, the live book of the last age_cap_h hours,
                         # equal weights; 'scan' (tested, not kept): an observation at every scan and known end
                         # time, weights exp(-age / h_q), information rate capped by rate_h
    # index
    idx_groups=('Cash/NX',), idx_tick_h=0.5, q_v_nx=0.02, q_l_nx=5e-4, q_l_other=2e-4, pv0_nx=0.04,
    tau_I=0.04, idx_min_n=5, idx_n_init=5, idx_hl_h=8.0, idx_wmin=4.0, idx_c=1.5, v_max=0.5, v_damp_d=0.0,
    idx_vote='cluster',  # votes in the Cash/NX index. 'cluster' (audit fix): one per key and scan, as in the item
                         # filter; 'sale' (original): every sale, so one scan with many copies at a typo price moved
                         # every NX fair; 'key': one per key and scan, and one per key per tick (tested, not kept)
    # sigma
    n_sig=120, n0_sig=20, sig_clip=3.0, state_var=True,
    # output smoother (closed-form exponential relaxation; 0 = off)
    tau_out_h=0.75, tau_sig_h=2.0,
    # calibration
    cal_target=0.80, cal_days=1.0,
    hedonic=True, pool_items=True,
)


class FairModel(Forecaster):
    """fair_v2. Harness-compatible (fit / prepare / predict) and usable on its own (from_db / predict /
    band / path)."""
    name = 'fair_v2'

    def __init__(self, name=None, **kw):
        bad = set(kw) - set(DEFAULTS)
        if bad:
            raise TypeError(f'unknown parameters {sorted(bad)}')
        self.p = {**DEFAULTS, **kw}
        if isinstance(self.p['idx_groups'], list):
            self.p['idx_groups'] = tuple(self.p['idx_groups'])
        if name:
            self.name = name
        self.gap = None          # seen - SOFS gap per group
        self.beta = None         # hedonic (beta_minus, beta_plus) per equipment class
        self.bq = None           # ask-premium prior per group
        self.s0 = None           # transaction-scale prior (variance) per group
        self.smult = 1.0         # band calibration
        self.zq = None           # empirical quantiles of z = (price - fair) / sigma on pre-test
        self.fit_info = {}

    # ================================================================== construction
    @classmethod
    def from_db(cls, db_uri=None, t_fit=T_CUTOFF, **kw):
        """Load the events (read-only) and fit global constants on data known before t_fit."""
        ev = _events_from_db(db_uri)
        m = cls(**kw)
        m.fit(ev.truncate(t_fit), t_fit)
        m.prepare(ev)
        return m

    # ================================================================== fit (pre-test only)
    def fit(self, events, t_cutoff):
        s = events.sales[~events.sales.fat_finger]
        info = events.keys.set_index('key')
        self.gap = _fit_gap(s)
        self.beta = _fit_beta(s, info)
        self.s0 = _fit_s0(s)
        self.smult = 1.0
        if self.p['use_quotes']:
            self.bq = {g: 0.12 for g in GROUPS}
            self.prepare(events)
            self._collect = []
            saved = self.p['use_quotes']
            self.p['use_quotes'] = 'collect'           # filter on sales only, record (Q - fair) at book obs
            for k in events.all_keys():
                self._key_out(k)
            self.p['use_quotes'] = saved
            r = pd.DataFrame(self._collect, columns=['g', 'x'])
            self._collect = None
            allm = float(r.x.median()) if len(r) else 0.12
            self.bq = {}
            for g in GROUPS:
                v = r.x[r.g == g]
                self.bq[g] = float((v.median() * len(v) + 50 * allm) / (len(v) + 50)) if len(v) else allm
        self._calibrate(events, t_cutoff)
        self.fit_info.update(gap=self.gap, beta=self.beta, bq=self.bq, s0=self.s0, smult=self.smult)
        return self

    def _calibrate(self, events, t_cutoff):
        """smult: the cal_target quantile of |e| / sigma_raw over the last cal_days of pre-test sales equals
        the matching normal quantile; zq: empirical quantiles of the calibrated z (for band())."""
        self.smult = 1.0
        self.prepare(events)
        s = events.sales
        v = s[(s.t_known >= t_cutoff - self.p['cal_days']) & (s.t_known < t_cutoff)]
        z = []
        for k, g in v.groupby('key'):
            t = g.t_known.values - ONE_SECOND
            ok = events.n_known_sales(k, t) >= 10
            if not ok.any():
                continue
            f, sg = self.predict(k, t[ok])
            z.append((g.lp.values[ok] - f) / sg)
        z = np.concatenate(z) if z else np.array([])
        z = z[np.isfinite(z)]
        if len(z) > 100:
            zt = norm.ppf(0.5 + self.p['cal_target'] / 2)
            self.smult = float(np.quantile(np.abs(z), self.p['cal_target']) / zt)
            z = z / self.smult
            self.zq = {p: float(np.quantile(z, p)) for p in Z_LEVELS}
        self.fit_info.update(n_cal=int(len(z)))
        self.prepare(events)

    # ================================================================== prepare / predict
    def prepare(self, events):
        self.events = events
        self._cache = {}          # item_id -> per-key output arrays
        self._index = {}          # group -> index ticks
        self._kinfo = events.keys.set_index('key')
        return self

    def predict(self, key, times):
        times = np.asarray(times, float)
        fair, sig, _ = self._eval(key, times)
        return fair, sig

    def band(self, key, times, p):
        """The p-quantile of where a sale prints at t (log10): fair + zq(p) * sigma, with the empirical
        pre-test z quantiles (heavier tails than the normal). p in [0.01, 0.99]; between the levels of
        Z_LEVELS the z quantile is interpolated linearly (audit fix: other p silently got the normal quantile)."""
        if not Z_LEVELS[0] <= p <= Z_LEVELS[-1]:
            raise ValueError(f'band: p must be in [{Z_LEVELS[0]}, {Z_LEVELS[-1]}], got {p}')
        fair, sig = self.predict(key, times)
        if self.zq:
            zp = float(np.interp(p, Z_LEVELS, [self.zq[x] for x in Z_LEVELS]))
        else:
            zp = float(norm.ppf(p))
        return fair + zp * sig

    def path(self, key, t0=None, t1=None, step_min=5.0):
        """The fair/sigma path of a key for plotting: all event times of its item (and 1 s after each) plus a
        regular grid, as a DataFrame (t, fair_log10, sigma_log10, core_log10 = fair before the output
        smoother)."""
        st = self._key_out(key)
        t1 = t1 if t1 is not None else (self.events.t_known_max or T_END)
        if st is None:
            return pd.DataFrame(columns=['t', 'fair_log10', 'sigma_log10', 'core_log10'])
        t0 = t0 if t0 is not None else st['t'][0]
        grid = np.arange(t0, t1, step_min / 1440.0)
        te = st['t'][(st['t'] >= t0) & (st['t'] < t1)]
        tt = np.unique(np.r_[grid, te + ONE_SECOND, te])
        fair, sig, core = self._eval(key, tt)
        return pd.DataFrame({'t': tt, 'fair_log10': fair, 'sigma_log10': sig, 'core_log10': core})

    def _eval(self, key, times):
        n = len(times)
        nan = np.full(n, np.nan)
        st = self._key_out(key)
        if st is None:
            return nan, nan.copy(), nan.copy()
        p = self.p
        te = st['t']
        i = np.searchsorted(te, times, side='left') - 1          # last event strictly before t
        ok = i >= 0
        ii = np.maximum(i, 0)
        dt = np.where(ok, times - te[ii], 0.0)
        c, y0 = st['c'][ii], st['y0'][ii]
        if p['tau_out_h'] > 0:
            core = c + (y0 - c) * np.exp(-dt / (p['tau_out_h'] * HOUR))
        else:
            core = c
        I = self._index_at(st['g'], times)
        if p['lam_mode'] == 'market':
            I = I + (self._share_at(times) - p['lam']) * self.gap[st['g']]
        fair = np.where(ok, core + I, np.nan)
        v = st['v'][ii] + st['qa'][ii] * dt                       # level variance grows with time
        if p['tau_sig_h'] > 0:
            v0 = st['v0'][ii]
            v = v + (v0 - st['v'][ii]) * np.exp(-dt / (p['tau_sig_h'] * HOUR))
        sig = np.where(ok, self.smult * np.sqrt(np.maximum(v, 1e-8)), np.nan)
        return fair, sig, np.where(ok, c + I, np.nan)

    def _share_at(self, times):
        """Market-wide EW share of seen sales among the non-fat-finger sales known before t (ablation)."""
        sh = self._index.get('_share')
        if sh is None:
            s = self.events.sales
            s = s[~s.fat_finger.values]
            t = s.t_known.values
            u, inv = np.unique(t, return_inverse=True)
            ns = np.bincount(inv, weights=s.seen.values.astype(float))
            nn = np.bincount(inv).astype(float)
            hl = self.p['lam_hl_h'] / 24
            num, den, tl, vals = 0.0, 0.0, None, []
            for tt, a, b in zip(u.tolist(), ns.tolist(), nn.tolist()):
                dec = 0.5 ** ((tt - tl) / hl) if tl is not None else 0.0
                num, den, tl = num * dec + a, den * dec + b, tt
                vals.append(num / den)
            sh = self._index['_share'] = (u, np.asarray(vals))
        u, vals = sh
        j = np.searchsorted(u, times, side='left') - 1
        return np.where(j >= 0, vals[np.maximum(j, 0)], self.p['lam'])

    # ================================================================== the Cash/NX index
    def _index_at(self, g, times):
        if g not in self.p['idx_groups']:
            return np.zeros(len(times))
        ix = self._index.get(g)
        if ix is None:
            ix = self._index[g] = self._build_index(g)
        tk, L, V = ix
        if len(tk) == 0:
            return np.zeros(len(times))
        j = np.searchsorted(tk, times, side='left') - 1
        jj = np.maximum(j, 0)
        return np.where(j >= 0, L[jj] + V[jj] * (times - tk[jj]), 0.0)

    def _build_index(self, g):
        """Local linear trend (level l, drift v per day) of the group's prints, deflated per key. One causal
        pass over the group's non-fat-finger sales (collapsed to one vote per key and scan unless
        idx_vote='sale'); updated every idx_tick_h hours on a fixed clock with the mean of the Huber-clipped
        per-key innovations known before the tick."""
        p = self.p
        ev = self.events
        s = ev.sales
        s = s[(s.segment.values == g) & ~s.fat_finger.values]
        if len(s) == 0:
            return np.array([]), np.array([]), np.array([])
        gap = self.gap[g]
        y = s.lp.values - np.where(s.seen.values == 1, (1 - p['lam']) * gap, -p['lam'] * gap)
        ts = s.t_known.values
        keys = pd.factorize(s.key.values)[0]
        vote = p['idx_vote']
        if vote != 'sale':
            # one vote per sale cluster (all sales of a key in one scan): median, or mean if n <= 2, as in the
            # item filter, so a shop selling many copies at one (possibly mistyped) price counts once
            d = pd.DataFrame({'k': keys, 't': ts, 'y': y})
            gq = d.groupby(['t', 'k'], sort=True).y
            agg = pd.DataFrame({'n': gq.size(), 'med': gq.median(), 'mean': gq.mean()}).reset_index()
            y = np.where(agg.n.values > 2, agg.med.values, agg['mean'].values)
            ts, keys = agg.t.values, agg.k.values
        dti = p['idx_tick_h'] / 24
        tmax = max(ts.max(), ev.t_known_max or ts.max())
        m0 = int(np.floor((ts.min() - ANCHOR) / dti)) + 1
        m1 = int(np.floor((tmax - ANCHOR) / dti)) + 1
        ticks = ANCHOR + np.arange(m0, m1 + 1) * dti
        nx = g == 'Cash/NX'
        qv, ql = (p['q_v_nx'], p['q_l_nx']) if nx else (0.0, p['q_l_other'])
        s0 = self.s0[g] ** 0.5
        c = p['idx_c'] * s0
        hl = p['idx_hl_h'] / 24
        tauI2, vmax, damp = p['tau_I'] ** 2, p['v_max'], p['v_damp_d']
        nk = int(keys.max()) + 1
        Lk, Wk, tk_, nk_, buf = [0.0] * nk, [0.0] * nk, [0.0] * nk, [0] * nk, [[] for _ in range(nk)]
        l, v = 0.0, 0.0
        P00, P01, P11 = 0.0, 0.0, p['pv0_nx'] if nx else 0.0
        out_l, out_v = np.zeros(len(ticks)), np.zeros(len(ticks))
        acc = []
        tl = ticks[0] - dti
        i, n = 0, len(ts)
        ys, tsl, kl = y.tolist(), ts.tolist(), keys.tolist()
        for m, tau in enumerate(ticks):
            while i < n and tsl[i] < tau:                       # sales known before this tick
                k, t, yy = kl[i], tsl[i], ys[i]
                yd = yy - (l + v * (t - tl))                     # deflated by the current index
                if nk_[k] < p['idx_n_init']:
                    buf[k].append(yd)
                    nk_[k] += 1
                    if nk_[k] == p['idx_n_init']:
                        Lk[k] = float(np.median(buf[k]))
                        Wk[k] = float(p['idx_n_init'])
                        tk_[k] = t
                else:
                    r = yd - Lk[k]
                    psi = c if r > c else -c if r < -c else r
                    if nk_[k] >= p['idx_min_n']:
                        acc.append((k, psi))
                    Wk[k] = max(Wk[k] * 0.5 ** ((t - tk_[k]) / hl), p['idx_wmin']) + 1.0
                    tk_[k] = t
                    Lk[k] += psi / Wk[k]
                    nk_[k] += 1
                i += 1
            dt = tau - tl
            l += v * dt
            if damp > 0:
                v *= np.exp(-dt / damp)
            a00 = P00 + 2 * dt * P01 + dt * dt * P11 + qv * dt ** 3 / 3 + ql * dt
            a01 = P01 + dt * P11 + qv * dt * dt / 2
            a11 = P11 + qv * dt
            if acc:
                if vote == 'key':                               # one vote per key per tick
                    pk = {}
                    for k, x in acc:
                        pk.setdefault(k, []).append(x)
                    votes = [sum(x) / len(x) for x in pk.values()]
                else:
                    votes = [x for _, x in acc]
                inn = sum(votes) / len(votes)
                R = self.s0[g] / len(votes) + tauI2
                S = a00 + R
                cl = p['hub'] * S ** 0.5
                inn = cl if inn > cl else -cl if inn < -cl else inn
                k0, k1 = a00 / S, a01 / S
                l += k0 * inn
                v += k1 * inn
                a00, a01, a11 = a00 - k0 * a00, a01 - k0 * a01, a11 - k1 * a01
                acc = []
            v = vmax if v > vmax else -vmax if v < -vmax else v
            P00, P01, P11 = a00, a01, a11
            tl = tau
            out_l[m], out_v[m] = l, v
        return ticks, out_l, out_v

    # ================================================================== per-item filter (lazy)
    def _key_out(self, key):
        if key not in self._kinfo.index:
            return None
        iid = int(self._kinfo.at[key, 'item_id'])
        st = self._cache.get(iid)
        if st is None:
            st = self._cache[iid] = self._run_item(iid)
        return st.get(key)

    def _book_obs(self, key):
        """Standing-book observations of one key: at every scan time and every known end time of a reading,
        the q_pct weighted quantile of the live book (latest reading per lineage, scan time <= tau, not known
        superseded at tau, age < age_cap_h), weights exp(-age / h_q). Returns (tau, Q, n_live)."""
        p = self.p
        q = self.events.quotes_arrays(key)
        t = q['t'].astype(float)
        if len(t) < p['min_q']:
            return np.array([]), np.array([]), np.array([])
        lp = q['lp'].astype(float)
        vu = q['valid_until'].astype(float)
        lin = pd.factorize(q['lineage_id'])[0]
        o = np.lexsort((t, lin))
        nxt = np.full(len(t), np.inf)
        same = lin[o][1:] == lin[o][:-1]
        nxt[o[:-1][same]] = t[o[1:]][same]                    # next reading of the same lineage
        end = np.fmin(np.where(np.isnan(vu), np.inf, vu), nxt)   # known from `end` on: no longer live
        cap = p['age_cap_h'] * HOUR
        hq = p['h_q'] * HOUR
        if p['book_mode'] == 'tick':
            dti = 0.5 * HOUR
            m0 = int(np.floor((t.min() - ANCHOR) / dti)) + 1
            m1 = int(np.floor((t.max() + cap - ANCHOR) / dti))
            taus = ANCHOR + np.arange(m0, m1 + 1) * dti
            hq = np.inf
        else:
            taus = np.unique(np.r_[t, end[np.isfinite(end)]])
        Qs, Ns = np.full(len(taus), np.nan), np.zeros(len(taus))
        CH = 256
        for a in range(0, len(taus), CH):
            tau = taus[a:a + CH]
            lo = np.searchsorted(t, tau[0] - cap, side='left')
            hi = np.searchsorted(t, tau[-1], side='right')
            if hi <= lo:
                continue
            tw, ew, xw = t[lo:hi], end[lo:hi], lp[lo:hi]
            age = tau[:, None] - tw[None, :]
            live = (age >= 0) & (age < cap) & (ew[None, :] > tau[:, None])
            if p['book_mode'] == 'tick':
                live &= age > 0                               # HIER: scan time strictly before the tick
            w = np.where(live, np.exp(-np.where(live, age, 0.0) / hq), 0.0)
            ox = np.argsort(xw, kind='stable')
            ws = w[:, ox]
            cw = np.cumsum(ws, axis=1)
            tot = cw[:, -1]
            nl = live.sum(axis=1)
            j = np.minimum((cw < p['q_pct'] * tot[:, None]).sum(axis=1), len(xw) - 1)
            good = (nl >= p['min_q']) & (tot >= p['min_w'])
            Qs[a:a + CH] = np.where(good, xw[ox][j], np.nan)
            Ns[a:a + CH] = nl
        ok = np.isfinite(Qs)
        return taus[ok], Qs[ok], Ns[ok]

    def _run_item(self, iid):
        p = self.p
        ev = self.events
        keys = ev.keys_of_item(iid)
        if not p['pool_items'] and len(keys) > 1:
            out = {}
            for k in keys:                               # every key its own level (ablation)
                out.update(self._run_keys([k]))
            return out
        return self._run_keys(keys)

    def _run_keys(self, keys):
        p = self.p
        ev = self.events
        info = self._kinfo
        nk = len(keys)
        seg = [info.at[k, 'segment'] for k in keys]
        g = [s if s in GROUPS else 'Etc' for s in seg]
        isd = [s == 'Equip' and info.at[k, 'bucket'] in ('-', '0', '+') for k, s in zip(keys, seg)]
        h = [0.0] * nk
        if p['hedonic'] and p['pool_items'] and self.beta is not None:
            for i, k in enumerate(keys):
                if isd[i]:
                    bm, bp = self.beta[equip_class(info.at[k, 'item_type'])]
                    b = info.at[k, 'bucket']
                    h[i] = -bm if b == '-' else bp if b == '+' else 0.0
        # ---- events: sale clusters (type 0) and book observations (type 1)
        E = []
        for i, k in enumerate(keys):
            a = ev.sales_arrays(k)
            keep = ~a['fat_finger']
            ts, ys, seen = a['t_known'][keep], a['lp'][keep], a['seen'][keep]
            if len(ts):
                cut = np.r_[0, np.flatnonzero(np.diff(ts) != 0) + 1, len(ts)]
                for u, w in zip(cut[:-1], cut[1:]):
                    E.append((float(ts[u]), 0, i, ys[u:w].tolist(), seen[u:w].tolist()))
            if p['use_quotes']:
                tb, qb, nb = self._book_obs(k)
                for u in range(len(tb)):
                    E.append((float(tb[u]), 1, i, float(qb[u]), None))
        if not E:
            return {}
        E.sort(key=lambda e: (e[0], e[1], e[2]))
        collect = p['use_quotes'] == 'collect'
        lam = p['lam']
        gap = [self.gap[x] for x in g]
        off_seen = [(1 - lam) * d for d in gap]
        off_sofs = [-lam * d for d in gap]
        bq = [self.bq[x] if self.bq else 0.12 for x in g]
        s0 = [self.s0[x] for x in g]
        idx = [x in p['idx_groups'] for x in g]
        qA, P0, qD, tauD2 = p['q_A'], p['P0'], p['q_D'], p['tau_D'] ** 2
        hub, rho, dmax, dmaxq, pa_ref = p['hub'], p['rho'], p['dmax'], p['dmax_q'], p['pa_ref']
        qB, tauB2, Rq, rate = p['q_b'], p['tau_b'] ** 2, p['Rq'], p['rate_h'] * HOUR
        nsig, n0, clip2 = float(p['n_sig']), float(p['n0_sig']), p['sig_clip'] ** 2
        ad_h, ad_k, ad_a = p['ad_h'], p['ad_k'], 1.0 - 1.0 / p['ad_n']
        ad_zc, ad_pmax = p['ad_zc'], p['ad_pmax']
        ad_sd = (1.0 / (2.0 * p['ad_n'] - 1.0)) ** 0.5
        state_var = p['state_var']
        # ---- state
        A, PA, tA, init = 0.0, 0.0, 0.0, False
        D, PD, tD = [0.0] * nk, [tauD2 if x else 0.0 for x in isd], [None] * nk
        B, PB, CAB, tB = list(bq), [tauB2] * nk, [0.0] * nk, [None] * nk
        V, W = [0.0] * nk, [0.0] * nk
        tq_last = [None] * nk
        mcus = 0.0
        # index values at event times (one vectorised lookup per group)
        Ival = np.zeros(len(E))
        T = np.array([e[0] for e in E])
        for gg in set(x for x, f in zip(g, idx) if f):
            sel = np.array([g[e[2]] == gg for e in E])
            Ival[sel] = self._index_at(gg, T[sel])
        Ival = Ival.tolist()
        rec = [([], [], [], []) for _ in range(nk)]       # per key: t, core, var, qa
        for e_i, (t, ty, i, y, seen) in enumerate(E):
            Ig = Ival[e_i]
            if isd[i]:
                PD[i] = min(PD[i] + qD * (t - (tD[i] if tD[i] is not None else t)), tauD2)
            tD[i] = t
            s2 = (n0 * s0[i] + W[i] * V[i]) / (n0 + W[i])
            if ty == 0:
                n = len(y)
                yadj = [y[u] - (off_seen[i] if seen[u] == 1 else off_sofs[i]) for u in range(n)]
                yo = float(np.median(yadj)) if n > 2 else sum(yadj) / n
                R = s2 * (rho + (1 - rho) / n)
                cap = dmax
            else:
                if collect:
                    if init and W[i] >= 10:
                        self._collect.append((g[i], y - (Ig + A + h[i] + D[i])))
                    continue
                if tB[i] is not None:
                    PB[i] = min(PB[i] + qB * (t - tB[i]), tauB2)
                tB[i] = t
                frac = 1.0 if (tq_last[i] is None or rate <= 0) else min(1.0, (t - tq_last[i]) / rate)
                tq_last[i] = t
                yo = y - B[i]
                R = Rq / max(frac, 1e-6)
                cap = dmaxq * frac
            if not init:
                A = yo - Ig - h[i] - D[i]
                PA, tA, init = P0, t, True
            else:
                PA += qA * (t - tA)
                tA = t
                fp = Ig + A + h[i] + D[i]
                if ty == 0:
                    for u in range(n):
                        r = y[u] - fp
                        rc = min(r * r, clip2 * s2)
                        W[i] = min(W[i] + 1.0, nsig)
                        V[i] += (rc - V[i]) / W[i]
                pa, pd, cc, pb = PA, PD[i], CAB[i], PB[i]
                if ty == 0:
                    S = pa + pd + R
                    kA, kB = pa / S, cc / S
                else:
                    S = pa + 2 * cc + pb + pd + R
                    kA, kB = (pa + cc) / S, (cc + pb) / S
                kD = pd / S
                inn = yo - fp                                  # yo is premium-adjusted for the book
                if ty == 0 and ad_h > 0:
                    z = inn / S ** 0.5
                    z = ad_zc if z > ad_zc else -ad_zc if z < -ad_zc else z
                    mcus = ad_a * mcus + (1 - ad_a) * z
                    if abs(mcus) / ad_sd > ad_h:              # sustained one-sided surprises: a level break
                        boost = min(ad_k * mcus * mcus * S, ad_pmax)
                        if boost > pa:
                            pa = PA = boost
                            S = pa + pd + R
                            kA, kB, kD = pa / S, cc / S, pd / S
                cl = hub * S ** 0.5
                inn = cl if inn > cl else -cl if inn < -cl else inn
                cap *= max(1.0, ((pa + pd) / pa_ref) ** 0.5)
                tot = (kA + kD) * inn
                if tot > cap or tot < -cap:
                    inn *= cap / abs(tot)
                A += kA * inn
                if pd > 0:
                    D[i] += kD * inn
                B[i] += kB * inn
                if ty == 0:
                    PA = pa - pa * pa / S
                    CAB[i] = cc - pa * cc / S
                    PB[i] = pb - cc * cc / S
                else:
                    PA = pa - (pa + cc) ** 2 / S
                    CAB[i] = cc - (pa + cc) * (cc + pb) / S
                    PB[i] = pb - (cc + pb) ** 2 / S
                lim = (max(PA, 0.0) * max(PB[i], 0.0)) ** 0.5
                CAB[i] = lim if CAB[i] > lim else -lim if CAB[i] < -lim else CAB[i]
                if pd > 0:
                    PD[i] = pd - pd * pd / S
            # record the new state for every key of the item (the item level is shared)
            for u in range(nk):
                s2u = (n0 * s0[u] + W[u] * V[u]) / (n0 + W[u])
                var = s2u + ((PA + PD[u]) if state_var else 0.0)
                r = rec[u]
                r[0].append(t); r[1].append(A + h[u] + D[u]); r[2].append(var)
                r[3].append(qA if state_var else 0.0)
        out = {}
        tau_o = p['tau_out_h'] * HOUR
        tau_s = p['tau_sig_h'] * HOUR
        for u, k in enumerate(keys):
            r = rec[u]
            if not r[0]:
                continue
            te = np.asarray(r[0])
            c = np.asarray(r[1])
            v = np.asarray(r[2])
            qa = np.asarray(r[3])
            # collapse same-time events (keep the last state at each instant)
            last = np.r_[te[1:] != te[:-1], True]
            te, c, v, qa = te[last], c[last], v[last], qa[last]
            y0 = _relax_starts(te, c, tau_o)
            v0 = _relax_starts(te, v + 0.0, tau_s, growth=qa)
            out[k] = {'t': te, 'c': c, 'y0': y0, 'v': v, 'v0': v0, 'qa': qa, 'g': g[u]}
        return out


def _relax_starts(te, c, tau, growth=None):
    """Start values y0_j of an exponential relaxation toward the piecewise-constant target c_j: on
    [te_j, te_{j+1}) the output is c_j + (y0_j - c_j) exp(-(t - te_j)/tau); continuity gives y0_{j+1}.
    (growth: the target itself grows linearly at rate growth_j between events, e.g. a level variance.)"""
    y0 = c.copy()
    if tau <= 0 or len(c) < 2:
        return y0
    dts = np.diff(te)
    dec = np.exp(-dts / tau)
    gr = np.zeros(len(c)) if growth is None else growth
    y = c[0]
    cl, dl, gl, tl = c.tolist(), dec.tolist(), gr.tolist(), dts.tolist()
    out = [y]
    for j in range(1, len(cl)):
        y = cl[j - 1] + gl[j - 1] * tl[j - 1] + (y - cl[j - 1]) * dl[j - 1]
        out.append(y)
    return np.asarray(out)


# ====================================================================== fitted global constants
def _fit_gap(s):
    """seen - SOFS within-key median gap per group (keys with >= 3 sales of each kind), shrunk to the
    all-group value with 10 pseudo-keys."""
    g = s.groupby(['key', 'seen']).lp.agg(['median', 'size']).unstack()
    out = {}
    if ('size', 0) not in g or ('size', 1) not in g:
        return {x: 0.08 for x in GROUPS}
    ok = (g[('size', 0)] >= 3) & (g[('size', 1)] >= 3)
    d = (g[('median', 1)] - g[('median', 0)])[ok]
    seg = s.drop_duplicates('key').set_index('key').segment
    allmed = float(np.median(d)) if len(d) else 0.08
    for grp in GROUPS:
        x = d[seg.reindex(d.index).values == grp]
        out[grp] = float((np.median(x) * len(x) + 10 * allmed) / (len(x) + 10)) if len(x) else allmed
    return out


def _fit_beta(s, info):
    """Hedonic stat-bucket offsets per equipment class: median over item_ids of the bucket-median
    differences ('0' - '-', '+' - '0'; buckets with >= 3 sales), shrunk to the pooled value (5 pseudo-items)."""
    e = s[s.segment == 'Equip'].copy()
    e['bucket'] = [k.split('|')[1] if '|' in k else '' for k in e.key]
    e['cls'] = [equip_class(t) for t in info.item_type.reindex(e.key).values]
    med = e.groupby(['item_id', 'bucket']).lp.agg(['median', 'size'])
    cls_of = e.drop_duplicates('item_id').set_index('item_id').cls
    diffs = {c: ([], []) for c in CLASSES}
    for iid, gq in med.groupby(level=0):
        gq = gq.droplevel(0)
        gq = gq[gq['size'] >= 3]
        c = cls_of[iid]
        if '0' in gq.index:
            if '-' in gq.index:
                diffs[c][0].append(gq.loc['0', 'median'] - gq.loc['-', 'median'])
            if '+' in gq.index:
                diffs[c][1].append(gq.loc['+', 'median'] - gq.loc['0', 'median'])
    allm = []
    for i in (0, 1):
        x = sum((diffs[c][i] for c in CLASSES), [])
        allm.append(float(np.median(x)) if x else 0.05)
    return {c: tuple(float((np.sum(diffs[c][i]) + 5 * allm[i]) / (len(diffs[c][i]) + 5)) for i in (0, 1))
            for c in CLASSES}


def _fit_s0(s):
    """Prior transaction variance per group: median over keys (>= 10 sales) of the mean squared deviation
    from the key's median, each deviation clipped at 3 x 1.4826 MAD."""
    out = {}
    allv = []
    per = {}
    for k, gk in s.groupby('key'):
        if len(gk) < 10:
            continue
        x = gk.lp.values
        r = x - np.median(x)
        sd = max(1.4826 * np.median(np.abs(r)), 0.03)
        v = float(np.mean(np.minimum(r * r, 9 * sd * sd)))
        per.setdefault(gk.segment.iloc[0], []).append(v)
        allv.append(v)
    am = float(np.median(allv)) if allv else 0.13 ** 2
    for g in GROUPS:
        v = per.get(g, [])
        out[g] = float((np.median(v) * len(v) + 10 * am) / (len(v) + 10)) if v else am
    return out


# ====================================================================== data loading
def _events_from_db(db_uri=None):
    """Events (harness format) read-only from research.db. The default database is read through the
    harness's cache (built from that database by harness/data.py); another database is built directly."""
    if db_uri in (None, DEFAULT_DB):
        return load_events()
    import sqlite3
    import data as hdata
    sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/deepdive/quotes')
    import item_key
    import quote_book
    db = sqlite3.connect(db_uri, uri=True)
    s, q = item_key.keyed(db)
    qe = quote_book.quote_events(db)
    orig_read, orig_keyed = pd.read_pickle, item_key.keyed
    try:                     # reuse the harness build with this database's tables
        hdata.pd.read_pickle = lambda path, *a, **k: qe if path == hdata.QUOTE_EVENTS else orig_read(path, *a, **k)
        item_key.keyed = lambda db_=None: (s, q)
        orig_connect = sqlite3.connect
        sqlite3.connect = lambda *a, **k: orig_connect(db_uri, uri=True)
        sales, quotes, keys = hdata._build()
    finally:
        hdata.pd.read_pickle = orig_read
        item_key.keyed = orig_keyed
        sqlite3.connect = orig_connect
    db.close()
    return Events(sales, quotes, keys)


# ====================================================================== the owner's literal baseline
def owner_baseline(events, key, times):
    """The owner's literal method (harness B0): arithmetic mean and standard deviation, in mesos per item,
    of ALL sales of the key known strictly before each time (every kind, no outlier filter).
    Returns (mean_mesos, sd_mesos); NaN where fewer than 2 sales are known. Bands: mean +- k * sd."""
    a = events.sales_arrays(key)
    pe = a['price_each'].astype(float)
    n = np.searchsorted(a['t_known'], np.asarray(times, float), side='left')
    cs, cs2 = np.r_[0.0, np.cumsum(pe)], np.r_[0.0, np.cumsum(pe * pe)]
    nn = np.maximum(n, 1)
    mean = cs[n] / nn
    var = np.maximum((cs2[n] - nn * mean ** 2) / np.maximum(nn - 1, 1), 0.0)
    ok = n >= 2
    return np.where(ok, mean, np.nan), np.where(ok, np.sqrt(var), np.nan)


class FairV2(FairModel):
    """Alias used by the harness command line."""
    name = 'fair_v2'
