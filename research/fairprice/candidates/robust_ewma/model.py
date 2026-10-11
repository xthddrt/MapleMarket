"""Robust exponential smoothing in continuous time: f(key, t) -> (fair_log10, sigma_log10).

All prices in log10 mesos per item, times in julian days. A query at t reads the state after the last
event with time < t (searchsorted side='left') and relaxes it in closed form to t. Nothing depends on the
other query times. valid_until is used only as a removal EVENT at time valid_until (truncated events mask
the ones not yet known), never as "this reading will survive".

  fair(k, t) = I_g(t) + S_k(t) + mix(t)

1. Group sales pass (segment groups 'nx' = Cash/NX and 'other'; non-fat-finger sales only, in t_known order)
   I_g(t)  common index of the group, piecewise linear: I += b*dt; at each sale I += kI*psi, b += kb*psi
           (|b| <= b_max per day). The NX meso drift is shared by all NX items, so one NX sale updates the
           drift of all of them and the per-key levels can keep a long half-life.
   D_k     per-key deflated sales level, robust EWMA with a time-decayed weight:
             y = lp - I(t) + off_sofs*[sofs]          (D is the seen-sale level)
             r = y - D,  psi = clip(r, -c*s0, c*s0)    (Huber: one print moves D by at most c*s0/W)
             W <- max(W * 2^(-dt/h_level), W_min) + 1;  D <- D + psi / W
           started at the median of the first n_init sales with W = n_init.

2. Per-key quote signal (lazy, one pass over the key's quote events), deflated by I(t):
   quote_mode='flow' (selected): Robbins-Monro EW q_p-quantile of the ask FLOW (a reading counts when its
           lineage is new or re-priced): Q += eta*(p - 1{y < Q}), eta = q_step*s0/Wq, Wq a time-decayed count
           (half-life h_quote, floor Wq_min); started at the empirical quantile of the first nq_init readings.
           One quote moves Q by at most q_step*s0*0.8/Wq. wq = w_q * Wq/(Wq + nq_half).
   quote_mode='book' (variant v1): the as-of book = latest reading of each lineage with scan time < t, not removed
           (removal event at valid_until), age <= book_age_h; Qb = weighted q_p-quantile of the book,
           weights 2^(-age/book_hl_h). Qb is piecewise constant; B(t) is its exponential low-pass
           (tau_book), so a whole-shop scan or a quote leaving moves B only gradually.
           Book confidence nb = summed weights of live readings (also low-passed); wq = w_q * nb/(nb + nq_half).
   core = D + wq * (B + dq - D)

3. Output smoothing: S_k relaxes to core with time constant tau_out (exact solution between events), so a
   step in core arrives as a ramp: <= step*(1-exp(-10min/tau_out)) per 10 minutes.

4. Kind mixture: mix(t) = m0 - (1 - pi(t)) * off_sofs, pi = market-wide EW share of seen sales (h_mix), or
   pi_const.

5. sigma: s_k = EW mean of min(|e|, c_sig*s)*sqrt(pi/2) over the key's sales, e = lp - fair(t_e-) (the
   actual published-fair error), time-decayed weight (h_sigma, floor Ws_min), prior s_seg with weight Ws0;
   sigma = k_sig * s * sqrt(1 + 1/W), low-passed with tau_sig.

fit() (pre-test only): segment sigma priors, then off_sofs, m0, dq (and optionally k_sig) as a fixed point of
this model's own residuals on pre-test sales.
"""
import math
import statistics
import sys

import numpy as np

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')
from interface import Forecaster  # noqa: E402

LN2 = np.log(2.0)
HOUR = 1.0 / 24
SQ = 1.2533141373155003        # sqrt(pi/2): mean |e| -> sd for a normal

DEFAULTS = dict(
    # Selected configuration (robust_ewma_v2_flow), tuned on the two pre-test folds only (tune.py, sweep2.py).
    # sales level: half-life 4 h (other) / 8 h (Cash/NX, which also has the common index), Huber c = 1.5 s0
    h_level=4.0, h_level_nx=8.0, W_min=4.0, c=1.5, n_init=5,
    # group index: NX drift b learned online (kb_nx); no index for the other segments
    kI_nx=0.0, kb_nx=0.005, kI_other=0.0, kb_other=0.0, b_max=0.5, h_bdamp=0.0,
    # quotes: EW 20th percentile of the ask flow, weight 0.4 ('book' = low-passed as-of book quantile)
    quote_mode='flow', q_p=0.20, w_q=0.4, nq_half=0.01, dq=0.0,
    book_age_h=6.0, book_hl_h=3.0, tau_book=2.0,                 # book mode
    h_quote=6.0, Wq_min=5.0, q_step=3.6, nq_init=5,              # flow mode
    # output smoothing (hours)
    tau_out=1.5, tau_sig=3.0,
    # kinds: separate SOFS offset tested and rejected on pre-test (use_kinds=False)
    use_kinds=False, off_sofs=0.09, m0=0.0, mix_mode='ew', h_mix=12.0, pi_const=0.3,
    # sigma
    h_sigma=24.0, Ws_min=8.0, c_sig=3.0, k_sig=1.0, s0=0.13, Ws0=5.0,
    # fit: only the segment sigma priors and k_sig (80 % band holds 80 % of pre-test sales)
    fit_offsets=True, fit_m0=False, fit_ksig=True, ksig_target='q80', fit_dq=False, fit_iters=1,
)


def _group(seg):
    return 'nx' if seg == 'Cash/NX' else 'other'


def _wquantile(x, w, q):
    o = np.argsort(x)
    x, w = x[o], w[o]
    c = np.cumsum(w) - 0.5 * w
    return float(np.interp(q * w.sum(), c, x))


class RobustEWMA(Forecaster):
    name = 'robust_ewma'

    def __init__(self, **kw):
        p = dict(DEFAULTS)
        bad = set(kw) - set(p)
        if bad:
            raise TypeError(f'unknown params {bad}')
        p.update(kw)
        self.p = p
        self.seg_s0 = {}

    # ================================================================== fit
    def fit(self, events, t_cutoff):
        p = self.p
        s = events.sales
        ok = ~s.fat_finger.values
        for seg, g in s[ok].groupby('segment'):
            mads = g.groupby('key').lp.apply(lambda x: 1.4826 * np.median(np.abs(x - np.median(x)))
                                             if len(x) >= 5 else np.nan).dropna()
            self.seg_s0[seg] = float(np.clip(np.median(mads), 0.05, 0.3)) if len(mads) else p['s0']
        if not p['fit_offsets']:
            return self
        for _ in range(p['fit_iters']):
            self.prepare(events)
            E = self._residuals(events)
            if len(E) < 100:
                break
            e_seen, e_sofs = E.e[E.seen == 1], E.e[E.seen == 0]
            if p['use_kinds'] and len(e_seen) > 50 and len(e_sofs) > 50:
                d = float(np.median(e_seen) - np.median(e_sofs))
                p['off_sofs'] = float(np.clip(p['off_sofs'] + d, 0.0, 0.25))
            if p['fit_m0']:
                p['m0'] = float(p['m0'] + np.median(E.e))
            dQ = E.dQ.dropna()
            if p['fit_dq'] and len(dQ) > 50:
                p['dq'] = float(p['dq'] + np.median(dQ))
            if p['fit_ksig']:
                z = np.abs(E.e / E.sig)
                if p['ksig_target'] == 'q80':      # the +-1.2816 sigma band holds 80 % (IS80-optimal width)
                    p['k_sig'] = float(p['k_sig'] * np.quantile(z, 0.8) / 1.2816)
                else:                              # median |z| = 0.6745
                    p['k_sig'] = float(p['k_sig'] * np.median(z) / 0.6745)
        self.prepare(events)
        return self

    def _residuals(self, events):
        import pandas as pd
        rows = []
        s = events.sales
        for k, g in s.groupby('key'):
            t = g.t_known.values - 1.0 / 86400
            n = events.n_known_sales(k, t)
            m = n >= 10
            if not m.any():
                continue
            fair, sig = self.predict(k, t[m])
            st = self._key_state(k)
            j = np.searchsorted(st['t'], t[m], side='left') - 1
            dQ = np.where(j >= 0, st['dQ'][np.maximum(j, 0)], np.nan)
            rows.append(pd.DataFrame({'e': g.lp.values[m] - fair, 'sig': sig, 'seen': g.seen.values[m],
                                      'dQ': dQ}))
        return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=['e', 'sig', 'seen', 'dQ'])

    # ================================================================== prepare
    def prepare(self, events):
        self.events = events
        self._grp_cache = {}
        self._key_cache = {}
        self._mix = self._build_mix(events)
        return self

    def _build_mix(self, events):
        p = self.p
        s = events.sales
        ok = ~s.fat_finger.values
        t = s.t_known.values[ok]
        seen = s.seen.values[ok].astype(float)
        o = np.argsort(t, kind='stable')
        t, seen = t[o], seen[o]
        lam = LN2 / (p['h_mix'] * HOUR)
        num = den = 0.0
        last = None
        out = np.empty(len(t))
        for i in range(len(t)):
            if last is not None:
                d = np.exp(-lam * (t[i] - last))
                num *= d
                den *= d
            num += seen[i]
            den += 1.0
            last = t[i]
            out[i] = num / den
        if len(t):
            keep = np.r_[t[1:] != t[:-1], True]
            t, out = t[keep], out[keep]
        return t, out

    def _mix_at(self, times):
        p = self.p
        times = np.asarray(times, float)
        if not p['use_kinds']:
            return np.full(len(times), p['m0'])
        if p['mix_mode'] == 'const':
            pi = np.full(len(times), p['pi_const'])
        else:
            mt, mv = self._mix
            j = np.searchsorted(mt, times, side='left') - 1
            pi = np.where(j >= 0, mv[np.maximum(j, 0)], p['pi_const'])
        return p['m0'] - (1 - pi) * p['off_sofs']

    # ================================================================== 1. group sales pass
    def _group_pass(self, grp):
        if grp in self._grp_cache:
            return self._grp_cache[grp]
        p = self.p
        ev = self.events
        info = ev.keys
        seg_of = dict(zip(info.key.values, info.segment.values))
        S = ev.sales
        segs = S.segment.values
        m = ((segs == 'Cash/NX') == (grp == 'nx')) & ~S.fat_finger.values
        st, sk, sy, sseen = S.t_known.values[m], S.key.values[m], S.lp.values[m], S.seen.values[m]
        o = np.argsort(st, kind='stable')
        st, sk, sy, sseen = st[o].tolist(), sk[o].tolist(), sy[o].tolist(), sseen[o].tolist()
        nx = grp == 'nx'
        kI = p['kI_nx'] if nx else p['kI_other']
        kb = p['kb_nx'] if nx else p['kb_other']
        lam = LN2 / ((p['h_level_nx'] if nx else p['h_level']) * HOUR)
        c, W_min, n_init = p['c'], p['W_min'], int(p['n_init'])
        off = p['off_sofs'] if p['use_kinds'] else 0.0
        b_max = p['b_max']
        tau_bd = p['h_bdamp'] * HOUR / LN2 if p['h_bdamp'] > 0 else 0.0
        I, b, tI = 0.0, 0.0, None
        hI = []
        K = {}
        for i in range(len(st)):
            t = st[i]
            if tI is not None and t > tI:
                if tau_bd > 0:                      # damped trend: b decays with half-life h_bdamp
                    a = math.exp(-(t - tI) / tau_bd)
                    I += b * tau_bd * (1.0 - a)
                    b *= a
                else:
                    I += b * (t - tI)
            tI = t
            k = sk[i]
            z = K.get(k)
            if z is None:
                z = K[k] = {'init': [], 'D': np.nan, 'W': 0.0, 'tl': 0.0,
                            's0': self.seg_s0.get(seg_of.get(k, ''), p['s0']), 'H': ([], [], [])}
            y = sy[i] - I + (0.0 if sseen[i] else off)
            if z['D'] != z['D']:
                z['init'].append(y)
                D = statistics.median(z['init'])
                if len(z['init']) >= n_init:
                    z['D'], z['W'], z['tl'] = D, float(n_init), t
                W = float(len(z['init']))
            else:
                r = y - z['D']
                cs = c * z['s0']
                psi = min(max(r, -cs), cs)
                W = max(z['W'] * math.exp(-lam * (t - z['tl'])), W_min) + 1.0
                z['D'] += psi / W
                z['W'], z['tl'] = W, t
                D = z['D']
                if kI or kb:
                    I += kI * psi
                    b = min(max(b + kb * psi, -b_max), b_max)
                    hI.append((t, I, b))
            H = z['H']
            H[0].append(t); H[1].append(D); H[2].append(W)
        out = {}
        for k, z in K.items():
            t = np.array(z['H'][0])
            keep = np.r_[t[1:] != t[:-1], True]
            out[k] = (t[keep], np.array(z['H'][1])[keep], np.array(z['H'][2])[keep])
        hI = np.array(hI) if hI else np.zeros((0, 3))
        if len(hI):
            keep = np.r_[hI[1:, 0] != hI[:-1, 0], True]
            hI = hI[keep]
        res = {'D': out, 'I': hI}
        self._grp_cache[grp] = res
        return res

    def _index_at(self, grp, times):
        hI = self._group_pass(grp)['I']
        times = np.asarray(times, float)
        if len(hI) == 0:
            return np.zeros(len(times))
        j = np.searchsorted(hI[:, 0], times, side='left') - 1
        jj = np.maximum(j, 0)
        dt = times - hI[jj, 0]
        if self.p['h_bdamp'] > 0:
            tau = self.p['h_bdamp'] * HOUR / LN2
            v = hI[jj, 1] + hI[jj, 2] * tau * (1.0 - np.exp(-dt / tau))
        else:
            v = hI[jj, 1] + hI[jj, 2] * dt
        return np.where(j >= 0, v, 0.0)

    # ================================================================== 2.-5. per-key pass
    def _book_signal(self, key, T, Ie):
        """Book quantile target Qb(T) (deflated by the index at T) and summed weight nb(T), for the state
        after all events at each time T. Reading i is live at T iff t_i <= T < end_i, where end_i is the
        first of: its removal (valid_until, known at that time), the next reading of the same lineage
        (known at that scan), and t_i + book_age_h."""
        p = self.p
        qa = self.events.quotes_arrays(key)
        qt, qlp = qa['t'], qa['lp']
        vu = qa['valid_until'].astype(float)
        lin = qa['lineage_id']
        n = len(qt)
        Qb = np.full(len(T), np.nan)
        nb = np.zeros(len(T))
        if n == 0:
            return Qb, nb
        age_max = p['book_age_h'] * HOUR
        lam_age = LN2 / (p['book_hl_h'] * HOUR)
        nxt = np.full(n, np.inf)
        o = np.lexsort((qt, lin))
        same = lin[o][1:] == lin[o][:-1]
        nxt[o[:-1][same]] = qt[o][1:][same]
        end = np.minimum(np.minimum(np.where(np.isfinite(vu), vu, np.inf), nxt), qt + age_max)
        lo_i = np.searchsorted(qt, T - age_max, side='left')
        hi_i = np.searchsorted(qt, T, side='right')
        qp = p['q_p']
        # the relative weights 2^(-age/hl) of live readings do not change with time, so the quantile only
        # changes when membership does (a reading added, removed, superseded or aged out)
        cp = np.sort(np.r_[qt, end[np.isfinite(end)]])
        cnt = np.searchsorted(cp, T, side='right')
        raw, wsum, tlast = np.nan, 0.0, None
        for m in range(len(T)):
            t = T[m]
            if m == 0 or cnt[m] != cnt[m - 1]:
                a, b = lo_i[m], hi_i[m]
                raw, wsum = np.nan, 0.0
                if b > a:
                    live = end[a:b] > t
                    if live.any():
                        x = qlp[a:b][live]
                        w = np.exp(-lam_age * (t - qt[a:b][live]))
                        raw = x[0] if len(x) == 1 else _wquantile(x, w, qp)
                        wsum = float(w.sum())
            else:
                wsum *= math.exp(-lam_age * (t - tlast))
            tlast = t
            if raw == raw:
                Qb[m] = raw - Ie[m]
                nb[m] = wsum
        return Qb, nb

    def _key_state(self, key):
        if key in self._key_cache:
            return self._key_cache[key]
        p = self.p
        ev = self.events
        seg = ev.info(key).segment
        grp = _group(seg)
        gp = self._group_pass(grp)
        Dt, Dv, Wv = gp['D'].get(key, (np.array([]), np.array([]), np.array([])))
        sa = ev.sales_arrays(key)
        qa = ev.quotes_arrays(key)
        ok = ~sa['fat_finger']
        s_t, s_lp = sa['t_known'][ok], sa['lp'][ok]
        q_t, q_lp, q_lin = qa['t'], qa['lp'], qa['lineage_id']
        q_vu = qa['valid_until'].astype(float)
        qmode = p['quote_mode']
        # event times: sales, quote readings, removals (known at valid_until)
        Tall = np.r_[s_t, q_t, q_vu[np.isfinite(q_vu)]] if qmode == 'book' else np.r_[s_t, q_t]
        T = np.unique(Tall)
        if len(T) == 0:
            res = {k: np.array([]) for k in ('t', 'core', 'S', 'sc', 'Ss', 'dQ')}
            self._key_cache[key] = res
            return res
        # index and mixture as a query at T reads them (events strictly before T)
        Ie = self._index_at(grp, T)
        mix_e = self._mix_at(T)
        jD = np.searchsorted(Dt, T, side='right') - 1          # sales level after the key's sales at T
        # sales at each T (for sigma): group boundaries
        s_lo = np.searchsorted(s_t, T, side='left')
        s_hi = np.searchsorted(s_t, T, side='right')
        if qmode == 'book':
            Qb, nbv = self._book_signal(key, T, Ie)
        else:
            Qf, Wqf = self._flow_signal(key, T, Ie)

        tau_o, tau_s, tau_b = p['tau_out'] * HOUR, p['tau_sig'] * HOUR, p['tau_book'] * HOUR
        lam_s = LN2 / (p['h_sigma'] * HOUR)
        w_q, nq_half, dq = p['w_q'], p['nq_half'], p['dq']
        c_sig, k_sig, Ws_min = p['c_sig'], p['k_sig'], p['Ws_min']
        s = float(self.seg_s0.get(seg, p['s0']))
        Ws, ts = float(p['Ws0']), None
        B, NB, Qprev, nbprev = math.nan, 0.0, math.nan, 0.0
        core = Sx = sc = Ss = math.nan
        tprev = None
        nT = len(T)
        Hc = np.full(nT, np.nan); HS = np.full(nT, np.nan); Hsc = np.full(nT, np.nan); HSs = np.full(nT, np.nan)
        HdQ = np.full(nT, np.nan)
        Tl, Iel, mixl, jDl = T.tolist(), Ie.tolist(), mix_e.tolist(), jD.tolist()
        s_lpl = s_lp.tolist()
        s_lol, s_hil = s_lo.tolist(), s_hi.tolist()
        Dvl, Wvl = Dv.tolist(), Wv.tolist()
        if qmode == 'book':
            Qbl, nbl = Qb.tolist(), nbv.tolist()
        else:
            Qfl, Wql = Qf.tolist(), Wqf.tolist()
        for m in range(nT):
            t = Tl[m]
            if tprev is not None:
                dt = t - tprev
                if core == core:
                    Sx = core + (Sx - core) * math.exp(-dt / tau_o)
                    Ss = sc + (Ss - sc) * math.exp(-dt / tau_s)
                ab = math.exp(-dt / tau_b)
                if Qprev == Qprev:
                    B = Qprev + (B - Qprev) * ab
                NB = nbprev + (NB - nbprev) * ab
            tprev = t
            # sigma: errors of the fair published just before t, for the key's sales at t
            if Sx == Sx:
                for i in range(s_lol[m], s_hil[m]):
                    err = s_lpl[i] - (Iel[m] + Sx + mixl[m])
                    if ts is not None:
                        Ws = max(Ws * math.exp(-lam_s * (t - ts)), Ws_min)
                    Ws += 1.0
                    s = s + (min(abs(err), c_sig * s) * SQ - s) / Ws
                    ts = t
            if qmode == 'book':
                q = Qbl[m]
                if q == q:
                    if B != B:
                        B = q
                    Qprev = q
                nbprev = nbl[m]
                qsig, wconf = B, NB
            else:
                qsig, wconf = Qfl[m], Wql[m]
            j = jDl[m]
            if j < 0:
                continue
            D, W = Dvl[j], Wvl[j]
            new_core = D
            if qsig == qsig:
                wq = w_q * wconf / (wconf + nq_half)
                new_core = D + wq * (qsig + dq - D)
                HdQ[m] = D - qsig
            new_sc = k_sig * s * math.sqrt(1.0 + 1.0 / max(W, 1.0))
            if core != core:
                Sx, Ss = new_core, new_sc
            core, sc = new_core, new_sc
            Hc[m], HS[m], Hsc[m], HSs[m] = core, Sx, sc, Ss
        keep = np.isfinite(Hc)
        res = {'t': T[keep], 'core': Hc[keep], 'S': HS[keep], 'sc': Hsc[keep], 'Ss': HSs[keep], 'dQ': HdQ[keep]}
        self._key_cache[key] = res
        return res

    def _flow_signal(self, key, T, Ie):
        """Flow mode: Robbins-Monro EW q_p-quantile of new / re-priced readings (deflated), state after each T."""
        p = self.p
        qa = self.events.quotes_arrays(key)
        qt, qlp, lin = qa['t'], qa['lp'], qa['lineage_id']
        Ieq = self._index_at(_group(self.events.info(key).segment), qt)
        s = float(self.seg_s0.get(self.events.info(key).segment, p['s0']))
        lam_q = LN2 / (p['h_quote'] * HOUR)
        qp = p['q_p']
        Q, Wq, tq, init, lastp = math.nan, 0.0, 0.0, [], {}
        Qh, Wh = np.full(len(qt), np.nan), np.zeros(len(qt))
        for i in range(len(qt)):
            t = qt[i]
            if lastp.get(lin[i]) != qlp[i]:
                y = qlp[i] - Ieq[i]
                if Q != Q:
                    init.append(y)
                    if len(init) >= int(p['nq_init']):
                        Q, Wq, tq = float(np.quantile(init, qp)), float(p['nq_init']), t
                else:
                    Wq = max(Wq * math.exp(-lam_q * (t - tq)), p['Wq_min']) + 1.0
                    Q += p['q_step'] * s / Wq * (qp - (1.0 if y < Q else 0.0))
                    tq = t
                lastp[lin[i]] = qlp[i]
            Qh[i], Wh[i] = Q, (Wq * math.exp(-lam_q * (t - tq)) if Q == Q else 0.0)
        j = np.searchsorted(qt, T, side='right') - 1
        ok = j >= 0
        Qo = np.where(ok, Qh[np.maximum(j, 0)], np.nan)
        Wo = np.where(ok, Wh[np.maximum(j, 0)], 0.0)
        return Qo, Wo

    # ================================================================== predict
    def predict(self, key, times):
        times = np.asarray(times, float)
        p = self.p
        st = self._key_state(key)
        fair = np.full(len(times), np.nan)
        sig = np.full(len(times), np.nan)
        if len(st['t']) == 0:
            return fair, sig
        j = np.searchsorted(st['t'], times, side='left') - 1
        ok = j >= 0
        jj = np.maximum(j, 0)
        dt = times - st['t'][jj]
        S = st['core'][jj] + (st['S'][jj] - st['core'][jj]) * np.exp(-dt / (p['tau_out'] * HOUR))
        Ss = st['sc'][jj] + (st['Ss'][jj] - st['sc'][jj]) * np.exp(-dt / (p['tau_sig'] * HOUR))
        grp = _group(self.events.info(key).segment)
        f = S + self._index_at(grp, times) + self._mix_at(times)
        fair[ok] = f[ok]
        sig[ok] = Ss[ok]
        return fair, sig
