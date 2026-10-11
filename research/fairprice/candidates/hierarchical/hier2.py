"""Hierarchical dynamic fair price (log10), version 2: the reported family. Shared pieces (fit of the
seen/SOFS gap, hedonic betas, ask premium, sigma calibration, quote ticks) live in hier.py (v1).

f(key, t) = I_g(t) + A_j(t) + h_b + D_k(t) + (share_seen(t) - lam) * gap_g          (log10 mesos)

  I_g    group index (g = Cash/NX, Etc, Use, Equip, Setup), a LOCAL LINEAR TREND (level l_g, drift v_g),
         updated on a fixed 30-min clock with the mean of the group's Huber-clipped sale innovations since
         the previous tick, obs variance R_I = s_g^2 / n + tau_I^2. Between ticks I_g(t) = l_g + v_g (t - tau).
         Cash/NX: drift noise q_v = 0.02 /day on the drift, level noise q_l = 5e-4 /day, prior drift
         sd 0.2 /day. Other groups: no drift, level noise 2e-4 /day. This carries the market-wide mesos-per-NX
         inflation forward without lag and without steps.
  A_j    item level (item_id, shared by the stat buckets of one equipment item): random walk q_A = 0.002 /day,
         initial variance P0 = 0.04.
  h_b    hedonic stat term: -beta_minus[class] ('-'), 0 ('0'), +beta_plus[class] ('+'); classes weapon /
         shield / armor / accessory; betas = per-item median differences between buckets on pre-test sales,
         shrunk to the pooled value with 5 pseudo-items.
  D_k    bucket deviation (regular equipment), RW q_D = 0.001 /day, variance capped at tau_D^2 = 0.06^2.
  b_k    key ask premium (state, not in fair): the 25th percentile of the key's live book (readings < 6 h old,
         t_obs < tau, not known superseded at tau, latest per lineage, >= 3 asks) observes A + b_k (+ I, h, D)
         every 30 min with variance Rq = 0.01; sales observe A alone. (A_j, b_k) carry a joint 2x2 covariance
         so the filter learns each key's own premium (prior: group premium bq_g fit on pre-test, sd 0.06,
         RW 0.001 /day). Quotes never move the index.
  kinds  one fair for both kinds: observations are adjusted by off_seen = (1-lam) gap_g, off_sofs = -lam gap_g
         (gap_g = seen-minus-SOFS within-key median gap per group, pre-test, lam = 0.5); the output adds
         (share_seen(t) - lam) gap_g, share_seen = market-wide EW (3 h half-life) share of seen sales among
         sales known before t: fair sits at the median of the current mix of prints.

Robust, bounded-influence updates: sales of one key known at the same instant (one shop scan) are one
observation (median, variance R (rho + (1-rho)/n), rho = 0.5, R = current sigma_k^2). Innovations are
Huber-clipped at hub*sqrt(S) (hub = 1.5) and the resulting change of fair per observation is capped at dmax
(sales) / dmax_q (quote ticks), widened by sqrt(P/pa_ref) while the level is still uncertain (burn-in).
Time alone moves fair only through the index drift.

sigma_k(t) = smult * sqrt((n0 s_g^2 + W_k V_k) / (n0 + W_k)): V_k = running mean (memory 120 prints) of squared
residuals (price - fair_pred) capped at (3 sigma)^2, W_k = min(count, 120), n0 = 20 pseudo-prints of the
group's running residual variance s_g^2; smult = 68.3 % quantile of |e| / sigma_raw on the last pre-test day.

Causality: one time-ordered pass over all events in prepare(); predict() reads the state after the last event
with time < t (searchsorted side='left'). Sales enter at t_known; a quote reading counts in a tick's book only
if t_obs < tau and not (valid_until < tau); the tick clock is anchored at a fixed julian day.
Options kept for the record, off by default: n_bq (EW per-key premium), q_shrink (quote nudges without variance
reduction), use_index=False, lam_causal=False, premium_state=False.
"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from hier import HierForecaster, GROUPS, ANCHOR  # noqa: E402


class Hier2Forecaster(HierForecaster):
    name = 'hier2'

    def __init__(self, idx_tick_h=0.5, q_v_nx=0.02, q_l_nx=0.0005, q_v_other=0.0, q_l_other=0.0002,
                 pv0_nx=0.04, pv0_other=0.0, tau_I=0.02, idx_min_n=5, rho=0.5, dmax=0.012,
                 dmax_q=0.01, use_index=True, lam_causal=True, lam_hl_h=3.0, n_bq=0, n0_bq=12, q_shrink=1.0,
                 premium_state=True, tau_b=0.06, q_b=0.001, pa_ref=0.0009, **kw):
        # defaults of the shared (v1) parameters, as tuned on pre-test data (tune.py)
        for a, v in (('Rq', 0.01), ('hub', 1.5), ('n_sig', 120), ('n0_sig', 20)):
            kw.setdefault(a, v)
        super().__init__(**kw)
        self.p.update(idx_tick_h=idx_tick_h, q_v_nx=q_v_nx, q_l_nx=q_l_nx, q_v_other=q_v_other,
                      q_l_other=q_l_other, pv0_nx=pv0_nx, pv0_other=pv0_other, tau_I=tau_I,
                      idx_min_n=idx_min_n, rho=rho, dmax=dmax, dmax_q=dmax_q, use_index=use_index,
                      lam_causal=lam_causal, lam_hl_h=lam_hl_h, n_bq=n_bq, n0_bq=n0_bq, q_shrink=q_shrink,
                      premium_state=premium_state, tau_b=tau_b, q_b=q_b,
                      pa_ref=pa_ref)

    def _run(self, events, collect_ticks=False, quotes_on=True):
        p = self.p
        kj, kg, kh, isd = self._static(events)
        nk, nj = len(kj), int(kj.max()) + 1
        ng = len(GROUPS)
        s = events.sales
        s = s[~s.fat_finger.values]
        # ---- sale observations: one per (key, t_known)
        sk = self._kidx_of(s.key.values)
        st = s.t_known.values
        o = np.lexsort((np.arange(len(st)), st, sk))
        sk, st, sy, sseen = sk[o], st[o], s.lp.values[o], s.seen.values[o].astype(np.int64)
        brk = np.r_[True, (sk[1:] != sk[:-1]) | (st[1:] != st[:-1])]
        g0 = np.flatnonzero(brk)
        g1 = np.r_[g0[1:], len(sk)]
        ev_t = [st[g0]]
        ev_ty = [np.zeros(len(g0), np.int64)]
        ev_k = [sk[g0]]
        ev_a = [g0.astype(float)]
        ev_b = [g1.astype(float)]
        if quotes_on or collect_ticks:
            qt = self._quote_ticks(events)
            if qt is not None:
                ev_t.append(qt[0]); ev_ty.append(np.ones(len(qt[0]), np.int64)); ev_k.append(qt[1])
                ev_a.append(qt[2]); ev_b.append(qt[3].astype(float))
        tall = np.concatenate(ev_t)
        if p['use_index'] and len(tall):
            dti = p['idx_tick_h'] / 24
            m0 = int(np.floor((tall.min() - ANCHOR) / dti)) + 1
            tmax = max(tall.max(), events.t_known_max or 0.0)
            m1 = int(np.floor((tmax - ANCHOR) / dti)) + 1
            it = ANCHOR + np.arange(m0, m1 + 1) * dti
            ev_t.append(it); ev_ty.append(np.full(len(it), 2, np.int64)); ev_k.append(np.full(len(it), -1))
            ev_a.append(np.zeros(len(it))); ev_b.append(np.zeros(len(it)))
        T = np.concatenate(ev_t); TY = np.concatenate(ev_ty); K = np.concatenate(ev_k)
        EA = np.concatenate(ev_a); EB = np.concatenate(ev_b)
        o = np.lexsort((np.arange(len(T)), TY, T))
        T, TY, K, EA, EB = T[o].tolist(), TY[o].tolist(), K[o].tolist(), EA[o].tolist(), EB[o].tolist()
        syl, sseenl = sy.tolist(), sseen.tolist()

        lam = p['lam']
        dg = [self.dgap[g] if self.dgap else 0.0 for g in GROUPS]
        off_seen = [(1 - lam) * d for d in dg]
        off_sofs = [-lam * d for d in dg]
        bq = [self.bq[g] if self.bq else 0.12 for g in GROUPS]
        nx = [g == 'Cash/NX' for g in GROUPS]
        qv = [p['q_v_nx'] if x else p['q_v_other'] for x in nx]
        ql = [p['q_l_nx'] if x else p['q_l_other'] for x in nx]
        qA, qD, tauD2, P0, hub, rmult = p['q_A'], p['q_D'], p['tau_D'] ** 2, p['P0'], p['hub'], p['rmult']
        Rq, rho, dmax, dmaxq = p['Rq'], p['rho'], p['dmax'], p['dmax_q']
        tauI2, idx_min_n = p['tau_I'] ** 2, p['idx_min_n']
        nsig = float(p['n_sig'])
        a_gsig = 1.0 / p['n_gsig']
        n0, clip2 = p['n0_sig'], p['sig_clip'] ** 2
        kjl, kgl, khl, isdl = kj.tolist(), kg.tolist(), kh.tolist(), isd.tolist()

        # index state (local linear trend), per group
        L, Vd = [0.0] * ng, [0.0] * ng
        P00, P01, P11 = [0.0] * ng, [0.0] * ng, [p['pv0_nx'] if x else p['pv0_other'] for x in nx]
        tL = [None] * ng
        acc = [[] for _ in range(ng)]
        A, PA, tA, initA = [0.0] * nj, [0.0] * nj, [0.0] * nj, [False] * nj
        D, PD, tD = [0.0] * nk, [tauD2 if x else 0.0 for x in isdl], [None] * nk
        V, W = [0.0] * nk, [0.0] * nk
        GV, GW = [p['s0'] ** 2] * ng, [0.0] * ng
        hk, hj = {}, {}
        hg = {g: ([], [], []) for g in range(ng)}
        tick_resid = {g: [] for g in GROUPS}
        nsales = [0] * nk
        DB, CB = [0.0] * nk, [0.0] * nk
        n_bq, n0_bq = float(p['n_bq']), float(p['n0_bq'])
        q_shrink = p['q_shrink']
        prem = p['premium_state']
        pa_ref = p['pa_ref']
        qB, tauB2 = p['q_b'], p['tau_b'] ** 2
        Bk = [bq[g] for g in kgl]          # key ask premium, prior = group premium
        PB = [tauB2] * nk
        CAB = [0.0] * nk                   # cov(item level A_j, premium b_k)
        tB = [None] * nk
        lam_c = p['lam_causal']
        hl = p['lam_hl_h'] / 24
        sh_num, sh_den, sh_t = 0.0, 0.0, None
        hs_t, hs_v = [], []
        for t, ty, k, ea, eb in zip(T, TY, K, EA, EB):
            if ty == 2:                                    # ---- index tick (all groups)
                for g in range(ng):
                    if tL[g] is None:
                        tL[g] = t
                        continue
                    dt = t - tL[g]
                    # predict: F = [[1, dt], [0, 1]], Q = q_v [[dt^3/3, dt^2/2], [dt^2/2, dt]] + q_l [[dt, 0], [0, 0]]
                    L[g] += Vd[g] * dt
                    a00 = P00[g] + 2 * dt * P01[g] + dt * dt * P11[g] + qv[g] * dt ** 3 / 3 + ql[g] * dt
                    a01 = P01[g] + dt * P11[g] + qv[g] * dt * dt / 2
                    a11 = P11[g] + qv[g] * dt
                    tL[g] = t
                    x = acc[g]
                    if x:
                        n = len(x)
                        # mean of the clipped item-level innovations since the last tick: the same
                        # (Huber) location the item levels use, so index and item levels share one fixed point
                        inn = sum(x) / n
                        R = GV[g] / n + tauI2
                        S = a00 + R
                        c = hub * S ** 0.5
                        inn = c if inn > c else -c if inn < -c else inn
                        k0, k1 = a00 / S, a01 / S
                        L[g] += k0 * inn
                        Vd[g] += k1 * inn
                        a00, a01, a11 = a00 - k0 * a00, a01 - k0 * a01, a11 - k1 * a01
                        acc[g] = []
                    P00[g], P01[g], P11[g] = a00, a01, a11
                    hg[g][0].append(t); hg[g][1].append(L[g]); hg[g][2].append(Vd[g])
                continue
            j, g, h = kjl[k], kgl[k], khl[k]
            Ig = L[g] + Vd[g] * (t - tL[g]) if tL[g] is not None else 0.0
            if isdl[k]:
                PD[k] = min(PD[k] + qD * (t - (tD[k] if tD[k] is not None else t)), tauD2)
            tD[k] = t
            if ty == 0:
                a, b = int(ea), int(eb)
                n = b - a
                ys = syl[a:b]
                yadj = [ys[i] - (off_seen[g] if sseenl[a + i] == 1 else off_sofs[g]) for i in range(n)]
                yo = float(np.median(yadj)) if n > 2 else sum(yadj) / n
            else:
                if collect_ticks and initA[j] and nsales[k] >= 10:
                    tick_resid[GROUPS[g]].append(ea - (Ig + A[j] + h + D[k]))
                if not quotes_on:
                    continue
                yo = ea - bq[g]
                if prem:
                    yo = ea - Bk[k]
                    if tB[k] is not None:
                        PB[k] = min(PB[k] + qB * (t - tB[k]), tauB2)
                    tB[k] = t
                elif n_bq > 0:
                    # key-specific ask premium, shrunk to the group's: learnt slowly from the gap between the
                    # book quantile and the current fair while the key has sales history
                    cb = CB[k]
                    yo -= DB[k] * cb / (cb + n0_bq)
                    if initA[j] and nsales[k] >= 3:
                        rr = yo + DB[k] * cb / (cb + n0_bq) - (Ig + A[j] + h + D[k])
                        rr = 0.3 if rr > 0.3 else -0.3 if rr < -0.3 else rr
                        DB[k] += (rr - DB[k]) / min(cb + 1.0, n_bq)
                        CB[k] = cb + 1.0
            w = W[k]
            sig2 = (n0 * GV[g] + w * V[k]) / (n0 + w)
            if not initA[j]:
                A[j] = yo - Ig - h - D[k]
                PA[j] = P0
                tA[j] = t
                initA[j] = True
            else:
                PA[j] += qA * (t - tA[j]); tA[j] = t
                fp = Ig + A[j] + h + D[k]
                if ty == 0:
                    for i in range(n):
                        r = ys[i] - fp
                        rc = min(r * r, clip2 * sig2)
                        V[k] = V[k] + (rc - V[k]) / min(W[k] + 1.0, nsig)
                        W[k] = min(W[k] + 1.0, nsig)
                        if nsales[k] >= 5:
                            GV[g] = GV[g] + (rc - GV[g]) * max(a_gsig, 1.0 / (GW[g] + 1.0))
                            GW[g] += 1.0
                    R = rmult * sig2 * (rho + (1 - rho) / n)
                    cap = dmax
                else:
                    R = Rq
                    cap = dmaxq
                pa, pd = PA[j], PD[k]
                if prem:
                    # joint (A_j, b_k) update: a sale observes A, a book quantile observes A + b_k
                    cc, pb = CAB[k], PB[k]
                    if ty == 0:
                        S = pa + pd + R
                        kA, kB = pa / S, cc / S
                    else:
                        S = pa + 2 * cc + pb + pd + R
                        kA, kB = (pa + cc) / S, (cc + pb) / S
                else:
                    S = pa + pd + R
                    kA, kB = pa / S, 0.0
                inn = yo - fp
                c = hub * S ** 0.5
                inn = c if inn > c else -c if inn < -c else inn
                if ty == 0 and nsales[k] >= idx_min_n:
                    acc[g].append(inn)
                kD = pd / S
                # bounded influence: an established key (posterior variance <= pa_ref) moves at most cap per
                # observation; while the level is still uncertain (burn-in, or after a long silence) the cap
                # widens with the posterior sd so the filter can converge
                cap *= max(1.0, ((pa + pd) / pa_ref) ** 0.5)
                tot = (kA + kD) * inn
                if tot > cap or tot < -cap:
                    inn *= cap / abs(tot)
                A[j] += kA * inn
                if pd > 0:
                    D[k] += kD * inn
                if prem:
                    Bk[k] += kB * inn
                    if ty == 0:
                        PA[j] = pa - pa * pa / S
                        CAB[k] = cc - pa * cc / S
                        PB[k] = pb - cc * cc / S
                    else:
                        PA[j] = pa - (pa + cc) ** 2 / S
                        CAB[k] = cc - (pa + cc) * (cc + pb) / S
                        PB[k] = pb - (cc + pb) ** 2 / S
                    lim = (PA[j] * PB[k]) ** 0.5
                    CAB[k] = lim if CAB[k] > lim else -lim if CAB[k] < -lim else CAB[k]
                    if pd > 0:
                        PD[k] = pd - pd * pd / S
                else:
                    fs = 1.0 if ty == 0 else q_shrink
                    PA[j] = pa - fs * pa * pa / S
                    if pd > 0:
                        PD[k] = pd - fs * pd * pd / S
            if ty == 0:
                nsales[k] += n
                if lam_c:
                    dec = 0.5 ** ((t - sh_t) / hl) if sh_t is not None else 0.0
                    sh_num = sh_num * dec + sum(sseenl[a:b])
                    sh_den = sh_den * dec + n
                    sh_t = t
                    hs_t.append(t); hs_v.append(sh_num / sh_den)
            sig2n = (n0 * GV[g] + W[k] * V[k]) / (n0 + W[k])
            hkk = hk.get(k)
            if hkk is None:
                hkk = hk[k] = ([], [], [])
            hkk[0].append(t); hkk[1].append(D[k]); hkk[2].append(sig2n)
            hjj = hj.get(j)
            if hjj is None:
                hjj = hj[j] = ([], [])
            hjj[0].append(t); hjj[1].append(A[j])
        conv = lambda d: {k: tuple(np.asarray(v) for v in vals) for k, vals in d.items()}
        return {'hk': conv(hk), 'hj': conv(hj), 'hg': conv(hg), 'kj': kj, 'kg': kg, 'kh': kh,
                'tick_resid': tick_resid, 'hs': (np.asarray(hs_t), np.asarray(hs_v))}

    def predict(self, key, times):
        times = np.asarray(times, float)
        st = self._st
        k = self._kmap.get(key)
        nan = np.full(len(times), np.nan)
        if k is None:
            return nan, nan.copy()
        j, g, h = st['kj'][k], st['kg'][k], st['kh'][k]
        if j not in st['hj'] or k not in st['hk']:
            return nan, nan.copy()
        tj, Aj = st['hj'][j]
        ia = np.searchsorted(tj, times, side='left') - 1
        fair = np.where(ia >= 0, Aj[np.maximum(ia, 0)], np.nan)
        tg, Lg, Vg = st['hg'][g]
        if len(tg):
            ig = np.searchsorted(tg, times, side='left') - 1
            ii = np.maximum(ig, 0)
            fair = fair + np.where(ig >= 0, Lg[ii] + Vg[ii] * (times - tg[ii]), 0.0)
        tk, Dk, S2 = st['hk'][k]
        ik = np.searchsorted(tk, times, side='left') - 1
        fair = fair + h + np.where(ik >= 0, Dk[np.maximum(ik, 0)], 0.0)
        if self.p['lam_causal'] and len(st['hs'][0]):
            # fair = SOFS level + share_seen(t) * gap: the median of the current mix of prints
            ts, vs = st['hs']
            i_s = np.searchsorted(ts, times, side='left') - 1
            share = np.where(i_s >= 0, vs[np.maximum(i_s, 0)], self.p['lam'])
            fair = fair + (share - self.p['lam']) * self.dgap[GROUPS[g]]
        sig = np.where(ik >= 0, np.sqrt(S2[np.maximum(ik, 0)]), np.nan) * (self.smult or 1.0)
        return fair, sig


class Hier2Smooth(Hier2Forecaster):
    """The recommended setting (owner's priority: smooth): tighter per-observation caps and a calmer index."""
    name = 'hier2_smoothest'

    def __init__(self, dmax=0.008, dmax_q=0.006, tau_I=0.04, **kw):
        super().__init__(dmax=dmax, dmax_q=dmax_q, tau_I=tau_I, **kw)
