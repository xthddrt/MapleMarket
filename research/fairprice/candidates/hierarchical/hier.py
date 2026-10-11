"""Pooled / hierarchical dynamic fair-price model (log10), one causal pass over all events.

Model (state-space, robust, approximately a Kalman filter with a diagonal covariance):

    observation of key k (item j, group g, stat bucket b) at time t:
        y = I_g(t) + A_j(t) + h_b + D_k(t) + off_kind + eps,      eps ~ heavy-tailed, scale sqrt(R)
    fair_k(t) = I_g(t) + A_j(t) + h_b + D_k(t)

    I_g  group index (segment: Cash/NX, Etc, Use, Equip, Setup): random walk, variance q_I[g] per day.
         Shared by every key of the group, so the NX-wide meso drift is learnt from all NX prints.
    A_j  item level (item_id): random walk, variance q_A per day.
    h_b  hedonic stat term of regular equipment buckets: +beta_plus[class] ('+'), -beta_minus[class] ('-'),
         0 ('0'); pooled per equipment class (weapon / shield / armor / accessory), fit on pre-test data.
    D_k  bucket-specific deviation (regular equipment only), random walk with variance q_D per day, its
         variance capped at tau_D^2 (shrinks the bucket toward item level + hedonic term).
    off_kind  seen sales (sold/partial) print +(1-lam)*Dgap_g above fair, sold-on-first-sight -lam*Dgap_g
         below; Dgap_g is the within-key seen-vs-SOFS gap per group (fit on pre-test), lam = 0.5 puts fair
         midway between the two populations.

    Each innovation v = y - off_kind - fair_pred is Huber-clipped at hub*sqrt(S), S = P_I + P_A + P_D + R,
    and split across the components with gains P_x / S (posterior variances shrink by P_x^2 / S).
    A single print therefore moves fair by at most P_A/S * hub*sqrt(S): small for liquid keys and bounded
    for thin ones; time alone never moves fair (no age caps).

    Quotes (optional, use_quotes): on a fixed clock (every tick_h hours) each key's live book (readings
    t_obs in [tau - age_h, tau), not known superseded at tau, latest reading per lineage) gives the
    q_pct-quantile Q of its asks; Q - b_g (ask premium per group, fit on pre-test) is a pseudo-observation
    with noise variance Rq. A gentle, regular nudge toward the book instead of a weight on a jumpy statistic.

    sigma_k(t): dispersion of transaction prices around fair. EW mean (memory n_sig prints) of Huber-capped
    squared residuals r = y - fair_pred, shrunk toward the group's running dispersion with prior weight
    n0_sig, times a calibration factor smult (fit on pre-test so +-1 sigma covers 68.3 %).

Causality: the pass processes events in time order; predict() reads the state after the last event with
time < t (searchsorted side='left'). Sales enter at t_known; a quote reading counts in a tick's book only
if t_obs < tau and not (valid_until < tau).
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')
from interface import Forecaster  # noqa: E402

GROUPS = ['Cash/NX', 'Etc', 'Use', 'Equip', 'Setup']
ANCHOR = 2461320.0                 # fixed clock anchor for quote ticks (julian day)
WEAPON_TYPES = {'Dagger', 'One-handed Blunt Weapon', 'One-handed Sword', 'Claw', 'Wand', 'One-handed Axe',
                'Spear', 'Bow', 'Two-handed Sword', 'Two-handed Axe', 'Staff', 'Two-handed Blunt Weapon',
                'Polearm', 'Crossbow', 'Knuckle', 'Gun'}
ARMOR_TYPES = {'Hat', 'Top', 'Bottom', 'Outfit', 'Shoes'}
CLASSES = ['weapon', 'shield', 'armor', 'accessory']


def equip_class(item_type):
    if item_type in WEAPON_TYPES:
        return 'weapon'
    if item_type == 'Shield':
        return 'shield'
    if item_type in ARMOR_TYPES:
        return 'armor'
    return 'accessory'


class HierForecaster(Forecaster):
    name = 'hier'

    def __init__(self, q_A=0.002, q_I_nx=0.02, q_I_other=0.0005, q_D=0.001, tau_D=0.06, P0=0.04,
                 hub=2.0, rmult=1.0, lam=0.5, use_quotes=True, tick_h=0.5, age_h=6.0, q_pct=0.25,
                 min_q=3, Rq=0.05, quotes_move_index=False, n_sig=60, n0_sig=10, n_gsig=2000,
                 sig_clip=3.0, s0=0.13, hedonic=True, pool_items=True, smult=None, bq=None, dgap=None,
                 beta=None, name=None):
        self.p = dict(q_A=q_A, q_I_nx=q_I_nx, q_I_other=q_I_other, q_D=q_D, tau_D=tau_D, P0=P0, hub=hub,
                      rmult=rmult, lam=lam, use_quotes=use_quotes, tick_h=tick_h, age_h=age_h, q_pct=q_pct,
                      min_q=min_q, Rq=Rq, quotes_move_index=quotes_move_index, n_sig=n_sig, n0_sig=n0_sig,
                      n_gsig=n_gsig, sig_clip=sig_clip, s0=s0, hedonic=hedonic, pool_items=pool_items)
        # fitted (or given) global quantities
        self.smult = smult
        self.bq = bq            # ask premium per group (log10)
        self.dgap = dgap        # seen - SOFS gap per group (log10)
        self.beta = beta        # {class: (beta_minus, beta_plus)}
        if name:
            self.name = name

    # ------------------------------------------------------------------ fit (pre-test only)
    def fit(self, events, t_cutoff):
        s = events.sales[~events.sales.fat_finger]
        info = events.keys.set_index('key')
        if self.dgap is None:
            self.dgap = self._fit_dgap(s)
        if self.beta is None:
            self.beta = self._fit_beta(s, info)
        if self.p['use_quotes'] and self.bq is None:
            self.bq = {g: 0.12 for g in GROUPS}
            st = self._run(events, collect_ticks=True, quotes_on=False)
            self.bq = self._fit_bq(st)
        if self.smult is None:
            self.smult = 1.0
            self._fit_smult(events, t_cutoff)
        return self

    @staticmethod
    def _fit_dgap(s):
        out = {}
        g = s.groupby(['key', 'seen']).lp.agg(['median', 'size']).unstack()
        ok = (g[('size', 0)] >= 3) & (g[('size', 1)] >= 3)
        d = (g[('median', 1)] - g[('median', 0)])[ok]
        seg = s.drop_duplicates('key').set_index('key').segment
        allmed = float(np.median(d)) if len(d) else 0.08
        for grp in GROUPS:
            x = d[seg.reindex(d.index).values == grp]
            # shrink toward the all-group gap with 10 pseudo-keys
            out[grp] = float((np.median(x) * len(x) + 10 * allmed) / (len(x) + 10)) if len(x) else allmed
        return out

    @staticmethod
    def _fit_beta(s, info):
        e = s[s.segment == 'Equip'].copy()
        e['bucket'] = [k.split('|')[1] if '|' in k else '' for k in e.key]
        e['cls'] = [equip_class(t) for t in info.item_type.reindex(e.key).values]
        med = e.groupby(['item_id', 'bucket']).lp.agg(['median', 'size'])
        out = {}
        diffs = {c: ([], []) for c in CLASSES}
        cls_of = e.drop_duplicates('item_id').set_index('item_id').cls
        for iid, g in med.groupby(level=0):
            g = g.droplevel(0)
            g = g[g['size'] >= 3]
            c = cls_of[iid]
            if '0' in g.index:
                if '-' in g.index:
                    diffs[c][0].append(g.loc['0', 'median'] - g.loc['-', 'median'])
                if '+' in g.index:
                    diffs[c][1].append(g.loc['+', 'median'] - g.loc['0', 'median'])
        allm = [np.median(sum((diffs[c][0] for c in CLASSES), [])) if any(diffs[c][0] for c in CLASSES) else 0.05,
                np.median(sum((diffs[c][1] for c in CLASSES), [])) if any(diffs[c][1] for c in CLASSES) else 0.05]
        for c in CLASSES:
            b = []
            for i in (0, 1):
                x = diffs[c][i]
                b.append(float((np.sum(x) + 5 * allm[i]) / (len(x) + 5)))   # shrink: 5 pseudo-items
            out[c] = tuple(b)
        return out

    def _fit_bq(self, st):
        """Ask premium per group: median of (Q - fair_pred) over pre-test ticks of keys with >= 10 sales."""
        r = st['tick_resid']
        out = {}
        allv = np.concatenate([np.asarray(v) for v in r.values()]) if r else np.array([0.12])
        allmed = float(np.median(allv)) if len(allv) else 0.12
        for g in GROUPS:
            v = np.asarray(r.get(g, []))
            out[g] = float((np.median(v) * len(v) + 50 * allmed) / (len(v) + 50)) if len(v) else allmed
        return out

    def _fit_smult(self, events, t_cutoff, val_days=1.0):
        """sigma calibration on the last val_days of pre-test: the 68.3 % quantile of |e| / sigma_raw."""
        self.prepare(events)
        s = events.sales
        v = s[(s.t_known >= t_cutoff - val_days) & (s.t_known < t_cutoff)]
        z = []
        for k, g in v.groupby('key'):
            t = g.t_known.values - 1 / 86400
            n = events.n_known_sales(k, t)
            ok = n >= 10
            if not ok.any():
                continue
            f, sg = self.predict(k, t[ok])
            z.append(np.abs(g.lp.values[ok] - f) / sg)
        z = np.concatenate(z)
        z = z[np.isfinite(z)]
        self.smult = float(np.quantile(z, 0.683)) if len(z) > 100 else 1.0
        self.fit_info = {'n_val': int(len(z)), 'smult': self.smult}

    # ------------------------------------------------------------------ prepare: one causal pass
    def prepare(self, events):
        self.events = events
        self._cache = {}
        self._st = self._run(events, quotes_on=self.p['use_quotes'])
        return self

    def _quote_ticks(self, events):
        q = events.quotes
        if len(q) == 0:
            return None
        p = self.p
        dt, age = p['tick_h'] / 24, p['age_h'] / 24
        t = q.t.values
        vu = q.valid_until.values
        m0 = np.floor((t - ANCHOR) / dt).astype(np.int64) + 1                     # first tick tau > t
        m1 = np.floor((t + age - ANCHOR) / dt).astype(np.int64)                   # tau <= t + age
        mv = np.where(np.isnan(vu), m1, np.floor((np.nan_to_num(vu, nan=ANCHOR) - ANCHOR) / dt).astype(np.int64))
        m1 = np.minimum(m1, mv)                                                   # tau <= valid_until
        cnt = np.maximum(m1 - m0 + 1, 0)
        if cnt.sum() == 0:
            return None
        rid = np.repeat(np.arange(len(t)), cnt)
        off = np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt)
        tick = m0[rid] + off
        nr = len(t)
        lin = pd.factorize(q.lineage_id.values)[0][rid]
        # latest reading per (tick, lineage): unique int64 sort key (tick, lineage, row); rows are in time
        # order, so the last row of each (tick, lineage) run is the latest reading
        tmin = tick.min()
        nl = int(lin.max()) + 1
        o = np.argsort(((tick - tmin) * nl + lin) * nr + rid)
        tick, lin, rid = tick[o], lin[o], rid[o]
        last = np.r_[(tick[1:] != tick[:-1]) | (lin[1:] != lin[:-1]), True]
        tick, rid = tick[last], rid[last]
        kc = self._kidx_of(q.key.values)[rid]
        lp_all = q.lp.values
        rank = np.empty(nr, np.int64)
        rank[np.argsort(lp_all * 1.0 + 0.0, kind='stable')] = np.arange(nr)
        o = np.argsort((kc * (int(tick.max() - tmin) + 1) + (tick - tmin)) * nr + rank[rid])
        tick, kc, lp = tick[o], kc[o], lp_all[rid[o]]
        brk = np.r_[True, (tick[1:] != tick[:-1]) | (kc[1:] != kc[:-1])]
        starts = np.flatnonzero(brk)
        ends = np.r_[starts[1:], len(tick)]
        n = ends - starts
        okg = n >= p['min_q']
        starts, ends, n = starts[okg], ends[okg], n[okg]
        pos = p['q_pct'] * (n - 1)
        lo = np.floor(pos).astype(np.int64)
        fr = pos - lo
        hi = np.minimum(lo + 1, n - 1)
        Q = lp[starts + lo] * (1 - fr) + lp[starts + hi] * fr
        return ANCHOR + tick[starts] * dt, kc[starts], Q, n

    def _kidx_of(self, keys):
        return np.array([self._kmap[k] for k in keys], dtype=np.int64)

    def _static(self, events):
        """Static per-key tables (keys, item, group, hedonic term); depends only on the key list."""
        keys = events.keys
        self._kmap = {k: i for i, k in enumerate(keys.key)}
        items = sorted(set(keys.item_id))
        imap = {it: i for i, it in enumerate(items)}
        if self.p['pool_items']:
            kj = np.array([imap[i] for i in keys.item_id])
        else:
            kj = np.arange(len(keys))          # every key its own level (no pooling across buckets)
        kg = np.array([GROUPS.index(s) if s in GROUPS else 1 for s in keys.segment])
        kh = np.zeros(len(keys))
        isd = np.zeros(len(keys), dtype=bool)
        for i, (b, it, seg) in enumerate(zip(keys.bucket, keys.item_type, keys.segment)):
            if seg == 'Equip' and b in ('-', '0', '+'):
                isd[i] = True
                if self.p['hedonic'] and self.p['pool_items'] and self.beta is not None:
                    bm, bp = self.beta[equip_class(it)]
                    kh[i] = -bm if b == '-' else bp if b == '+' else 0.0
        return kj, kg, kh, isd

    def _run(self, events, collect_ticks=False, quotes_on=True):
        p = self.p
        kj, kg, kh, isd = self._static(events)
        nk, nj = len(kj), int(kj.max()) + 1
        s = events.sales
        s = s[~s.fat_finger.values]
        st_t = s.t_known.values
        st_k = self._kidx_of(s.key.values)
        st_y = s.lp.values
        st_seen = s.seen.values.astype(np.int64)
        ev_t, ev_typ, ev_k, ev_y, ev_x = [st_t], [np.zeros(len(st_t), np.int64)], [st_k], [st_y], [st_seen.astype(float)]
        if quotes_on or collect_ticks:
            qt = self._quote_ticks(events)
            if qt is not None:
                ev_t.append(qt[0]); ev_typ.append(np.ones(len(qt[0]), np.int64)); ev_k.append(qt[1])
                ev_y.append(qt[2]); ev_x.append(qt[3].astype(float))
        T = np.concatenate(ev_t); TY = np.concatenate(ev_typ); K = np.concatenate(ev_k)
        Y = np.concatenate(ev_y); X = np.concatenate(ev_x)
        o = np.lexsort((np.arange(len(T)), TY, T))
        T, TY, K, Y, X = T[o].tolist(), TY[o].tolist(), K[o].tolist(), Y[o].tolist(), X[o].tolist()

        lam = p['lam']
        dg = [self.dgap[g] if self.dgap else 0.0 for g in GROUPS]
        off_seen = [(1 - lam) * d for d in dg]
        off_sofs = [-lam * d for d in dg]
        bq = [self.bq[g] if self.bq else 0.12 for g in GROUPS]
        qI = [p['q_I_nx'] if g == 'Cash/NX' else p['q_I_other'] for g in GROUPS]
        qA, qD, tauD2, P0, hub, rmult = p['q_A'], p['q_D'], p['tau_D'] ** 2, p['P0'], p['hub'], p['rmult']
        Rq, qmi = p['Rq'], p['quotes_move_index']
        nsig = float(p['n_sig'])
        a_gsig = 1.0 / p['n_gsig']
        n0, clip2 = p['n0_sig'], p['sig_clip'] ** 2
        kjl, kgl, khl, isdl = kj.tolist(), kg.tolist(), kh.tolist(), isd.tolist()

        ng = len(GROUPS)
        I, PI, tI = [0.0] * ng, [0.0] * ng, [None] * ng
        A, PA, tA, initA = [0.0] * nj, [0.0] * nj, [0.0] * nj, [False] * nj
        D, PD, tD = [0.0] * nk, [tauD2 if x else 0.0 for x in isdl], [None] * nk
        V, W = [0.0] * nk, [0.0] * nk
        GV, GW = [p['s0'] ** 2] * ng, [0.0] * ng
        hk = {}          # key -> lists t, D, sig2
        hj = {}          # item -> lists t, A
        hg = {g: ([], []) for g in range(ng)}
        tick_resid = {g: [] for g in GROUPS}
        nsales = [0] * nk
        for t, ty, k, y, x in zip(T, TY, K, Y, X):
            j, g, h = kjl[k], kgl[k], khl[k]
            # predictive variances (lazy random-walk propagation)
            if tI[g] is None:
                tI[g] = t
            PI[g] += qI[g] * (t - tI[g]); tI[g] = t
            if tD[k] is None:
                tD[k] = t
            if isdl[k]:
                PD[k] = min(PD[k] + qD * (t - tD[k]), tauD2)
            tD[k] = t
            if ty == 0:
                yo = y - (off_seen[g] if x == 1.0 else off_sofs[g])
            else:
                if collect_ticks and initA[j] and nsales[k] >= 10:
                    tick_resid[GROUPS[g]].append(y - (I[g] + A[j] + h + D[k]))
                if not quotes_on:
                    continue
                yo = y - bq[g]
            # dispersion state
            w = W[k]
            sig2 = (n0 * GV[g] + w * V[k]) / (n0 + w)
            if not initA[j]:
                A[j] = yo - I[g] - h - D[k]
                PA[j] = P0
                tA[j] = t
                initA[j] = True
            else:
                PA[j] += qA * (t - tA[j]); tA[j] = t
                fp = I[g] + A[j] + h + D[k]
                if ty == 0:
                    r = y - fp
                    rc = min(r * r, clip2 * sig2)
                    V[k] = V[k] + (rc - V[k]) / min(w + 1.0, nsig)
                    W[k] = min(w + 1.0, nsig)
                    if nsales[k] >= 5:
                        GV[g] = GV[g] + (rc - GV[g]) * max(a_gsig, 1.0 / (GW[g] + 1.0))
                        GW[g] += 1.0
                    R = rmult * sig2
                    pi = PI[g]
                else:
                    R = Rq
                    pi = PI[g] if qmi else 0.0
                pa, pd = PA[j], PD[k]
                S = pi + pa + pd + R
                v = yo - fp
                c = hub * S ** 0.5
                if v > c:
                    v = c
                elif v < -c:
                    v = -c
                if pi > 0:
                    I[g] += pi / S * v; PI[g] = pi - pi * pi / S
                A[j] += pa / S * v; PA[j] = pa - pa * pa / S
                if pd > 0:
                    D[k] += pd / S * v; PD[k] = pd - pd * pd / S
            if ty == 0:
                nsales[k] += 1
            sig2n = (n0 * GV[g] + W[k] * V[k]) / (n0 + W[k])
            a = hk.get(k)
            if a is None:
                a = hk[k] = ([], [], [])
            a[0].append(t); a[1].append(D[k]); a[2].append(sig2n)
            b = hj.get(j)
            if b is None:
                b = hj[j] = ([], [])
            b[0].append(t); b[1].append(A[j])
            hg[g][0].append(t); hg[g][1].append(I[g])
        conv = lambda d: {k: tuple(np.asarray(v) for v in vals) for k, vals in d.items()}
        return {'hk': conv(hk), 'hj': conv(hj), 'hg': conv(hg), 'kj': kj, 'kg': kg, 'kh': kh,
                'tick_resid': tick_resid}

    # ------------------------------------------------------------------ predict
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
        tg, Ig = st['hg'][g]
        if len(tg):
            ig = np.searchsorted(tg, times, side='left') - 1
            fair = fair + np.where(ig >= 0, Ig[np.maximum(ig, 0)], 0.0)
        tk, Dk, S2 = st['hk'][k]
        ik = np.searchsorted(tk, times, side='left') - 1
        fair = fair + h + np.where(ik >= 0, Dk[np.maximum(ik, 0)], 0.0)
        sig = np.where(ik >= 0, np.sqrt(S2[np.maximum(ik, 0)]), np.nan) * (self.smult or 1.0)
        return fair, sig
