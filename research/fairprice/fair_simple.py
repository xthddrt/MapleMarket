"""fair_simple: the fair price and sigma of the traded items, stat scrolls and NX (owner, 2026-10-11 evening: "the
most first principle and simple" formulation); every other item is priced by fair_v3 as before.

    import sys; sys.path.insert(0, '<repo>/research/fairprice')
    from fair_simple import FairModel
    m = FairModel.from_db(t_fit=t0)             # group sigmas from the sales of the GROUP_DAYS before t_fit
    fair, sigma = m.predict('2040001', times)    # log10 mesos per item, causal (only what was known before each time)

For a stat scroll or NX item at time t (log10 prices; only sales known and asks read strictly before t):

  S     = the weighted median of the item's sales (owner, 2026-11-19: "10-sale half-life, each sale once direction" and
          "see if the ideal half life should be adjusted for items with different daily volumes"): each sale counted
          once, whatever its quantity, weighing half as much as the sale H sales newer, H = max(5, a tenth of the
          item's sales in the 24 h before t); its last max(6 H, 20) sales (fat fingers included)
  A     = 10th percentile of the live asks, interpolated between the two offers around it (2026-11-22): each
          listing's latest reading, read under 6 h before t and not seen gone by t; each listing once; counted in full
          within S / 5 .. S x 5, ignored outside (ASK_FAR, owner 2026-12-01; was held within S / 1.5 .. S x 1.5 from 11-30)
  raw   = 0.8 S + 0.2 A  when >= 3 asks are live,  else  S + log10(1.05), or S itself for a stat scroll or equipment
          (THIN_GROUP); an equipment item's H is twice the above (HL_SCALE_GROUP); both from the fit by kind of item of
          2026-11-22, below at the constants;  A's weight 0.2 for every item (owner,
          2026-11-19; was 0.5 stat scrolls, 0.8 NX, 0.6 other items: owner, 2026-11-15: "for scrolls and nx you split the formulation up. see what
          percent of S or A is best for each ... lets keep 20 sales", then "NX 80% A, scrolls 50%". On the last 3
          days' sales, weights 0-1 by 0.1, research/fairprice/fair_simple.py as is: NX typical miss mesos-weighted
          7.61% -> 6.76%, each sale equal 6.47% -> 6.37%, the middle sale over fair +3.70% -> +1.44%; scrolls flat,
          2.54% -> 2.50% mesos-weighted (best 2.45% at 0.9), 4.89% -> 4.85% each sale equal (best 4.59% at 0): 0.5
          between the two, and less exposed to one cheap ask in a thin book)
          (was 0.6 for every group, 2026-10-16 to 2026-11-15:)
          (owner, 2026-10-16: A from the 20th to the 10th percentile and 60% on it, was 40%: fair ran high; fit on all
          8.5 days of stat scroll and NX sales over ask weights 0.15-0.80 x percentiles 5/10/15/20,
          research/scrolls/wf_fairvariants.py: median bias against the next sale scrolls -3.3% -> -0.2%, NX -0.9% ->
          0.0%, mean bias scrolls -6.6% -> -2.6%, NX -2.1% -> -0.8%, mean error scrolls 27.97% -> 27.24%, NX 14.59% ->
          14.42%, both halves alike; the 5th percentile put fair 2-4% under the sales)
          (owner, 2026-10-12: 60% on sales, was 40%: fit on stat scrolls and NX only, research/scrolls/wf_askweight.py:
          median bias against every sale scrolls -7.4% -> -4.0%, NX -3.0% -> -0.8%, the error at its lowest (scrolls
          22.6% -> 22.3%, NX 11.7% -> 11.6%); fair had sat above the typical sale, the asks 15% above it)
          (owner, 2026-10-11 night: A from the 25th to the 20th percentile and 60% on it, was 50/50: chosen on the
          latest data over 10-30th percentiles x 40-60%: test error scrolls 20.5% -> 20.4%, NX 16.3% -> 16.0%, NX
          bias -2.3% -> -1.6%; item-equal, scroll fair still ~7% above sales: the cheap scrolls)
          no sales yet: no fair (NaN)
  fair  smoothed with a trend (owner, 2026-10-11 night: "a function of last price as well as trend"), on 15-minute
          ticks (fixed clock), from the first tick after the item's first sale; at tick i (raw from data before it):
              e = raw_i - (L + T);   L <- L + T + ALPHA x e;   T <- T + BETA x ALPHA x e      (first tick: L = raw, T = 0)
          but when |e| > log10(1.5) (raw 50%+ from where the smoother expected it): L = raw, T = 0 (SNAP, 2026-11-24)
          fair at t = L + T x (t - tick) / 15 min, from the last tick strictly before t. ALPHA 0.25 / BETA 0.05
          (owner, 2026-11-19; ALPHA 0.10 until then), no damping (BETA chosen on the latest data, train first 60% / test last 40%, mesos-weighted: test error scrolls
          20.6% -> 20.5%, NX 16.6% -> 16.3%; fair moves ~2.7%/h instead of ~5.6%/h; without the trend smoothing lags
          and biases fair low, scrolls -3.8% / NX -6.1%; a damped trend also biased it low)
  sigma = smoothed on the same 15-minute ticks: s_i = s_{i-1} + 0.10 x (raw_i - s_{i-1}) (owner, 2026-10-11 night;
          sigma moves ~60% less, the line's score within 0.2%), raw from the sales before the tick:
          raw = sigma_item when the item has MIN_ITEM_SALES (10) or more sales, else sigma_group
          sigma_item  = half the gap between the 84th and 16th percentiles of the item's misses (fair just before a
                        sale - the sale) over its last 50 sales: both sides, the item's own (owner, 2026-11-15: "std
                        should be by item only. and it should look at both sides")
          sigma_group = the same over every sale of the group (stat scrolls / NX) in the GROUP_DAYS before the hour,
                        weighted by mesos (price x units): only for an item too new to measure (and such an item is
                        under buy_rule.MIN_SALES, so never a sigma-trigger buy)
          Was (2026-10-11 to 2026-11-15): raw = (n x sigma_item + 100 x sigma_group) / (n + 100), each the 84th
          percentile of the misses alone. One-sided, it measured how far sales fall below fair, not their spread:
          when fair lagged a rising price most sales printed above it and sigma fell to ~0 or below (Pet Equip
          Speed Scroll: Greater at the 0.005 floor, 1.2%, its sales' real spread 17-30%); and the group, mesos-
          weighted so the dear, tightly traded scrolls led it (0.017, ~4%), had 2/3 of the weight on every item
          (stat scrolls under 20k spread ~21%).
So about 1 sale in 6 trades below the item's median miss x 10^-sigma. Why (evidence: the owner's review, 2026-10-11): sales happen
when buyers take the cheaper asks, so the low end of the book says where the next sale can be; the median of the
last sales says what buyers actually pay and can't be moved by one dump or overpay; asks run ~11% above sales and
the sales median lags ~5-10%, and half of each cancels (a free fit chose ~50/50 with no correction). On the last
40% of the 3.8-day snapshot (mesos-weighted) it cut the error vs fair_v3 from 22.4% to 20.5% on stat scrolls (bias
-10.1% -> -0.9%) and from 16.4% to 15.9% on NX (bias +0.9% -> -0.4%); sigma per group alone or mixed with the
item's own (n0 = 100) scored the same, and better than the item's own alone.
"""
import os
import sqlite3
import sys

import numpy as np
import pandas as pd
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(HERE, 'harness'), HERE):
    if p not in sys.path:
        sys.path.insert(0, p)
import fair_v3  # noqa: E402
from data import load_events, T_END, T_CUTOFF, ONE_SECOND  # noqa: E402

N_SALES = 20          # S's fewest sales
# S, owner 2026-11-19 (the 24 h median of units, at least 20, from earlier that day; the last 20 sales until then): each
# sale once, an EW median with a half-life in sales scaled by the item's volume. On the 2026-11-19 07:41 data, the last 3
# days' sales of the traded items (stat scrolls, NX, stars; 71,937 sales of 484 items), the fair just before each sale
# against it, typical miss per sale / mesos-weighted: scrolls 4.8/2.4% -> 4.6/2.3%, NX 6.4/5.4% -> 5.7/5.0%, stars
# 4.4/1.7% -> 4.6/1.4%; new NX items' fair over their sales +6.6% -> +2.2%, Gloves Attack Scroll: Intermediate's crash
# +4.7% -> +1.1%, Yo Yo +6.9% -> +2.3%, Dragonfly Wings +11.0% -> +3.7%; Overall Armor DEF Scroll: Greater after one
# seller's 95 units at 200,000: no spike (1,455). By units instead the 95 took S (peak 29,041 at a 10-sale half-life);
# hours-based half-lives made a thin item's fair its last sale; a fixed half-life: 5 sales best for under 50 sales a day,
# 10-14 for busier items (research: the session's scratch fair_grid.py, not kept)
HALF_LIFE_MIN = 5.0   # H = max(HALF_LIFE_MIN, HALF_LIFE_SHARE x the item's sales in the S_DAY before t), in sales
HALF_LIFE_SHARE = 0.1
S_DAY = 1.0
ASK_Q = 0.10          # the ask quantile in A (0.20 until 2026-10-16)
ASK_W = 0.5           # A's weight in raw (S's: 1 - ASK_W), every item: THE CHAMPION FAIR (owner, 2026-12-01, "lets save this as
                      # the fair pricing current champion"; research/fairprice/unified/README.md: one formula for every item,
                      # equipment copies too: 0.5 / 0.5, 1+ ask, A counted within S / 5 .. S x 5 (ASK_FAR), no +5% thin book, no smoothing;
                      # every sale 11-11 to 12-01 by mesos 11.02% against 11.27%, better in every kind). Was 0.2 (owner, 2026-11-19; 0.5 stat scrolls / 0.8 NX / 0.6
                      # the rest from 2026-11-15, 0.6 from 2026-10-16, 0.4 until then)
ASK_FAR = np.log10(5.0)    # A counted in full within S / 5 .. S x 5, ignored outside (fair = S) (owner, 2026-12-01: "have it replace the 50% filter. lets actually do .2x to 5x for the fully allowed range"; the hold let a scam listing (Gloves Accuracy Scroll: Intermediate, 12x its sales) still lift the fair 22% and capped a real move (Soft Chocolate Fondue Scepter's book at ~2x) at the same 22%. research/fairprice/unified/score_far.py: every sale 11-11 to 12-01 by mesos 10.97% -> 10.95%).
                           # Before, from 2026-11-30, ASK_BAND log10(1.5): A kept within S / 1.5 .. S x 1.5 (owner, 2026-11-30: Gloves
                           # Accuracy Scroll: Intermediate's only live listings were mispriced at 1.3-1.7M, 12x its ~120k sales, and A
                           # took fair to ~190k for days. Every sale since 11-10 against the fair just before it (991k sales, 744
                           # items; scratch askcap.py on the live lean code): miss 10.90% -> 10.88%, never worse by group or half;
                           # an upside-only cap, leaving such asks out of the book, or sales 3x off left out of S scored the same or worse)
ASK_W_GROUP = {}      # A's weight by group, none now (was {'stat scroll': 0.5, 'NX': 0.8}, owner 2026-11-15)
MIN_ASKS = 1          # fewer live asks: fair = S (the champion; was 3, and S x 1.05 under them but for stat scrolls and equipment)
THIN_BOOK = 0.0
# By kind of item, fitted again on 2026-11-22 after the data fixes of that day (owner: "re-assess with our improved data
# what fair formulation is most optimal ... split it by scrolls, nx, stars and clean equipments and all others ... if
# you settle on say 10% ask then just interpolate between the offers ... test what is the best fit for the items
# first"). research/fairprice/refit_groups.py: every sale since 11-17 against the fair just before it, the asks' weight
# 0-0.5, their percentile, the half-life x0.5-2, the thin rule, the smoothing; chosen on the first 70% of the sales,
# checked on the last 30% (miss: mean |fair / sale - 1|):
#   today's weights, percentile and smoothing are within 0.06 points of the best in every group (scrolls 13.56%, NX
#   7.15%, stars 11.74%, others 11.01%, clean equipment 25.60%); no asks at all (w 0) fits as well within 0.05.
#   What did differ, in both periods:
#   - under 3 live asks, S x 1.05 sat over the sales for stat scrolls (median +3.8% / +3.9%; without it -0.1% / -0.4%,
#     miss 26.2 -> 24.9% and 23.5 -> 22.7%, 421 sales) and equipment (+3.1% / +5.4% -> -0.6% / +0.3%, 21.6 -> 21.2% and
#     20.5 -> 19.1%, 1,127 sales); for NX it is right (-1.1% / -2.7% with it, -5.2% / -6.4% without); others mixed: kept
#   - equipment: twice the half-life fits better on each of the 7 days (25.60 -> 25.48%, +-0.03); NX worse on each
#   - the 10th percentile interpolated between the offers: the same or better in every group (at most 0.02)
EQUIPMENT = 'other equipment'    # (export_fair.py's group of an equipment item: its clean normal copy's line)
THIN_GROUP = {}       # what is added to S under MIN_ASKS live asks, by group; others THIN_BOOK (the champion: nothing)
HL_SCALE_GROUP = {}   # the sales' half-life as a multiple of H, by group; others 1 (was x2 for equipment items until 2026-12-01)
AGE_CAP = 6.0 / 24    # an ask reading older than this is not live
N_MISS = 50           # sales in sigma_item
MIN_ITEM_SALES = 10   # fewer: sigma_group (= buy_rule.MIN_SALES: an item under it is never a sigma-trigger buy)
MISS_LO, MISS_HI = 16.0, 84.0   # sigma = half the gap between these percentiles of the misses (+-1 sd of a normal)
GROUP_DAYS = 3.0      # sigma_group from the sales of this many days before t_fit
SIGMA_DEFAULT = 0.1   # sigma_group of a group with no sales in that window
SIGMA_MIN = 0.005     # sigma's floor (owner, 2026-11-15: the Deviation tab marked Pet Equip Speed Scroll: Greater at 999,999
                      # against a fair of 8,184 as a buy): an item whose sales all land above its fair has a negative 84th
                      # percentile miss, and its sigma went below zero (-0.0003), which flips every z-score; the lowest
                      # real sigma then was 0.006
SCROLLS, NX = 'stat scroll', 'NX'
TICK = 15.0 / 1440    # the smoother's clock (days)
ALPHA = 1.0           # level: share of a tick's surprise taken. The champion has no smoothing: 1.0 / 0.0 make the fair the
BETA = 0.0            # last tick's raw (was 0.25 / 0.05 from 2026-11-19 to 12-01, 0.10 before)
SNAP = np.log10(1.5)  # raw this far from the fair the smoother expected: fair = raw, trend 0 (owner, 2026-11-24, Tania Cloak
                      # after maintenance: 50k -> 850k in an hour, the trend carried the fair to 1.19M with no sale or raw over
                      # 1.0M / 887k; this cut its peak to 874k. Every sale 11-17 to 11-24 22:11, fair just before it, mean miss:
                      # NX on 11-24 8.45% -> 8.02% (by mesos 11.64 -> 9.13%), every other group and day within 0.01; a cap
                      # on the trend, or no push past raw, did less. research/fairprice/smooth_fixes.py)
SIG_ALPHA = 0.10      # sigma: share of a tick's raw sigma taken
SG_STEP = 1.0 / 24    # sigma_group's clock (days): at each hour, from the GROUP_DAYS of sales before it (causal; owner,
                      # 2026-10-17: was one value from the GROUP_DAYS before t_fit, refitted every refresh, which moved
                      # every item's whole band each time)


def traded_groups(db_path=None):
    """{item_id key: 'stat scroll' | 'NX'}: the traded items (trade_items.py) of the research database."""
    import mm_paths
    if mm_paths.REPO not in sys.path:
        sys.path.insert(0, mm_paths.REPO)
    import trade_items
    db = sqlite3.connect(mm_paths.ro_uri(), uri=True) if db_path is None else sqlite3.connect(db_path)
    try:
        return {str(i): g for i, g in trade_items.tradeable_ids(db).items()}
    finally:
        db.close()


def item_sigma(miss):
    """Half the gap between the MISS_HI and MISS_LO percentiles of an item's misses: their spread on both sides, so a
    fair that sits off the sales (all above it, say) doesn't shrink it."""
    lo, hi = np.percentile(miss, [MISS_LO, MISS_HI])
    return float(hi - lo) / 2


def _wmed(x, w):
    o = np.argsort(x, kind='stable')
    c = np.cumsum(w[o])
    return float(x[o][np.searchsorted(c, 0.5 * c[-1])])


def _wq(x, w, q):
    """The w-weighted q-th percentile of x."""
    o = np.argsort(x, kind='stable')
    c = np.cumsum(w[o])
    return float(x[o][np.searchsorted(c, q / 100 * c[-1])])


class FairModel:
    """Every key in `groups` by the formulation above (stat scrolls and NX; on the Fair tab every item, owner
    2026-10-17); any other key by fair_v3 (self.base; None when the groups cover every item)."""
    name = 'fair_simple'

    def __init__(self, groups, base):
        self.groups = groups          # key -> group ('stat scroll', 'NX', or another group of the caller's)
        self.base = base              # fair_v3.FairModel for the items not in groups, or None
        self.sigma_group = {}
        self.fit_info = {}
        self.events = None
        self._cache = {}
        self._sg = None               # {group: (hours, sigma_group at each)}: the causal group sigma (_group_table)

    @classmethod
    def from_db(cls, t_fit=T_CUTOFF, equip_stats=None, groups=None, events=None, item_events=None, base=True):
        """events: the harness events to fit on (export_fair.py's own, equipment without stats kept), else the cache.
        item_events: fair_v3.item_events of those, already made by the caller (export_feed.py: not made twice).
        base=False: no fair_v3 for the other items (the groups cover every item: export_fair.py)."""
        ev = item_events if item_events is not None else fair_v3.item_events(
            events if events is not None else load_events(index=False), equip_stats=equip_stats)
        b = None
        if base:
            known = ev if t_fit > T_END else ev.truncate(t_fit)   # (item_events carry no t_known_max)
            b = fair_v3.FairModel()
            b.fit(known, t_fit)
            b.prepare(ev)
        m = cls(traded_groups() if groups is None else groups, b)
        return m.prepare(ev).fit(ev, t_fit)

    def fit(self, events, t_cutoff):
        """Nothing is fitted (owner, 2026-10-17): sigma_group is causal, at each hour from the GROUP_DAYS of the group's
        sales before it (_group_table), so a refresh never moves the past bands. fit_info: sigma_group at t_cutoff
        (each group's value from the sales in [its hour - GROUP_DAYS, its hour), the hour at or before t_cutoff)."""
        if events is not self.events:
            self.prepare(events)
        self.sigma_group = {g: self._group_sigma(g, np.array([t_cutoff]))[0] for g in sorted(set(self.groups.values()))}
        self.fit_info = {'t_cutoff': float(t_cutoff), 'sigma_group': dict(self.sigma_group), 'sigma_group_causal': True}
        return self

    def prepare(self, events):
        self.events = events
        self._cache = {}
        self._sg = None
        return self

    def _group_table(self):
        """{group: (hours, sigma)}: at each hour h, half the gap between the mesos-weighted MISS_HI and MISS_LO
        percentiles of the misses (fair just before a sale - the sale) of the group's sales known in [h - GROUP_DAYS, h); SIGMA_DEFAULT with none. Only sales
        before h: causal, so what's past never changes."""
        if self._sg is not None:
            return self._sg
        per = {}
        for key, g in self.groups.items():
            st = self._core(key)
            if st is None:
                continue
            ok = np.isfinite(st['miss'])
            per.setdefault(g, []).append((st['ts'][ok], st['miss'][ok], st['mesos'][ok]))
        end = (self.events.t_known_max or T_END) + 2 * SG_STEP
        out = {}
        for g, parts in per.items():
            ts, ms, ws = (np.concatenate([p[i] for p in parts]) for i in range(3))
            if not len(ts):
                continue
            o = np.argsort(ts, kind='stable')
            ts, ms, ws = ts[o], ms[o], ws[o]
            hours = np.arange(np.floor(ts[0] / SG_STEP), np.floor(end / SG_STEP) + 1) * SG_STEP
            lo = np.searchsorted(ts, hours - GROUP_DAYS, side='left')
            hi = np.searchsorted(ts, hours, side='left')
            sig = np.array([(_wq(ms[a:b], ws[a:b], MISS_HI) - _wq(ms[a:b], ws[a:b], MISS_LO)) / 2 if b > a else SIGMA_DEFAULT
                            for a, b in zip(lo, hi)])
            out[g] = (hours, sig)
        self._sg = out
        return out

    def _group_sigma(self, g, times):
        """sigma_group of group g at times: its value at the last hour at or before each."""
        tab = self._group_table().get(g)
        if tab is None:
            return np.full(len(times), SIGMA_DEFAULT)
        hours, sig = tab
        j = np.searchsorted(hours, times, side='right') - 1
        return np.where(j >= 0, sig[np.maximum(j, 0)], SIGMA_DEFAULT)

    # ------------------------------------------------------------------ per item
    def _state(self, key):
        """_core with the smoothed sigma at each tick (st['sig'])."""
        key = str(key).split('|')[0]
        st = self._core(key)
        if st is not None and st.get('sig') is None:
            # sigma at each tick (from the sales before it), smoothed: the item's own; sigma_group (as it was at that
            # tick, causal) only for an item with too few sales
            ticks = st['ticks']
            sgs = self._group_sigma(self.groups.get(key), ticks)
            kk = np.searchsorted(st['ts'], ticks, side='left')
            sig = np.empty(len(ticks))
            cur = None
            for i, (n_, sg) in enumerate(zip(kk, sgs)):
                x = st['miss'][max(0, n_ - N_MISS):n_]
                x = x[np.isfinite(x)]
                r = item_sigma(x) if len(x) >= MIN_ITEM_SALES else sg
                cur = r if cur is None else cur + SIG_ALPHA * (r - cur)
                sig[i] = max(cur, SIGMA_MIN)
            st['sig'] = sig
        return st

    def _core(self, key):
        """The item's fair on the 15-minute ticks (L, T) and each sale's miss; no sigma (_state adds it)."""
        key = str(key).split('|')[0]
        if key in self._cache:
            return self._cache[key]
        a, q = self.events.sales_arrays(key), self.events.quotes_arrays(key)
        st = None
        if len(a.get('t_known', ())):
            vu = q['valid_until'].astype(float)
            st = {'ts': a['t_known'].astype(float), 'lp': a['lp'].astype(float), 'u': a['quantity'].astype(float),
                  'mesos': (a['price_each'] * a['quantity']).astype(float),
                  'qt': q['t'].astype(float), 'qlp': q['lp'].astype(float),
                  'qvu': np.where(np.isnan(vu), np.inf, vu), 'qlin': pd.factorize(q['lineage_id'])[0]}
            # the smoother on the fixed 15-minute clock, from the first tick after the first sale to past the data
            end = max(st['ts'][-1], st['qt'][-1] if len(st['qt']) else st['ts'][-1],
                      self.events.t_known_max or T_END) + TICK
            ticks = np.arange(np.floor(st['ts'][0] / TICK) + 1, np.floor(end / TICK) + 2) * TICK
            g = self.groups.get(key)
            raw = self._fair(st, ticks, ASK_W_GROUP.get(g, ASK_W), THIN_GROUP.get(g, THIN_BOOK), HL_SCALE_GROUP.get(g, 1.0))
            L, T = np.empty(len(raw)), np.empty(len(raw))
            lv, tr = raw[0], 0.0
            for i, x in enumerate(raw):
                if i:
                    e = x - (lv + tr)
                    lv, tr = (x, 0.0) if abs(e) > SNAP else (lv + tr + ALPHA * e, tr + BETA * ALPHA * e)
                L[i], T[i] = lv, tr
            st['ticks'], st['L'], st['T'] = ticks, L, T
            st['miss'] = self._smoothed(st, st['ts']) - st['lp']      # fair just before each sale - the sale
            st['sig'] = None
        self._cache[key] = st
        return st

    def _smoothed(self, st, times):
        """The smoothed fair at times (the last tick strictly before each; NaN before the first tick)."""
        ticks = st['ticks']
        j = np.searchsorted(ticks, times, side='left') - 1
        ok = j >= 0
        jj = np.maximum(j, 0)
        return np.where(ok, st['L'][jj] + st['T'][jj] * (times - ticks[jj]) / TICK, np.nan)

    def _fair(self, st, times, w=None, thin=None, hl=1.0):
        """The raw fair (1 - w) S + w A at times (w: A's weight, ASK_W if None), from the data strictly before each; under
        MIN_ASKS live asks S + thin (THIN_BOOK if None); hl: the sales' half-life as a multiple of H."""
        w = ASK_W if w is None else w
        thin = THIN_BOOK if thin is None else thin
        ts, lp, u = st['ts'], st['lp'], st['u']
        qt, qlp, qvu, qlin = st['qt'], st['qlp'], st['qvu'], st['qlin']
        out = np.full(len(times), np.nan)
        for i, t in enumerate(times):
            k = np.searchsorted(ts, t, side='left')                    # sales known strictly before t
            if k == 0:
                continue
            H = hl * max(HALF_LIFE_MIN, HALF_LIFE_SHARE * (k - np.searchsorted(ts, t - S_DAY, side='left')))
            n = int(min(k, max(6 * H, N_SALES)))
            S = _wmed(lp[k - n:k], 0.5 ** (np.arange(n)[::-1] / H))   # (each sale once: u unused here, owner 2026-11-19)
            lo, hi = np.searchsorted(qt, t - AGE_CAP, side='right'), np.searchsorted(qt, t, side='left')
            A = None
            if hi - lo >= MIN_ASKS:
                lin = qlin[lo:hi][::-1]
                _, first = np.unique(lin, return_index=True)          # each listing's latest reading
                idx = lo + (hi - lo - 1 - first)
                x = np.sort(qlp[idx[qvu[idx] > t]])
                if len(x) >= MIN_ASKS:   # (the percentile between the two offers around it: under 10 asks
                    pos = ASK_Q * (len(x) - 1)   #  x[int(ASK_Q n)] was the cheapest ask itself, until 2026-11-22)
                    lo = int(pos)
                    A = x[lo] + (x[min(lo + 1, len(x) - 1)] - x[lo]) * (pos - lo)
                    if abs(A - S) > ASK_FAR:   # (outside S / 5 .. S x 5: ignored)
                        A = None
            out[i] = (1 - w) * S + w * A if A is not None else S + thin
        return out

    def _sigma(self, st, g, times):
        """The smoothed sigma at the last tick strictly before each time (NaN before the first tick)."""
        j = np.searchsorted(st['ticks'], times, side='left') - 1
        return np.where(j >= 0, st['sig'][np.maximum(j, 0)], np.nan)

    # ------------------------------------------------------------------ the forecaster interface
    def predict(self, key, times):
        times = np.atleast_1d(np.asarray(times, float))
        g = self.groups.get(str(key).split('|')[0])
        if g is None:
            if self.base is None:   # (no fair_v3: an item outside the groups has no fair)
                return np.full(len(times), np.nan), np.full(len(times), np.nan)
            return self.base.predict(key, times)
        st = self._state(key)
        if st is None:
            return np.full(len(times), np.nan), np.full(len(times), np.nan)
        f = self._smoothed(st, times)
        return f, np.where(np.isfinite(f), self._sigma(st, g, times), np.nan)

    def slope(self, key, times):
        if self.groups.get(str(key).split('|')[0]) is None:
            return self.base.slope(key, times)
        return np.full(len(np.atleast_1d(times)), np.nan)        # (no trend in this formulation)

    def band(self, key, times, p):
        if self.groups.get(str(key).split('|')[0]) is None:
            return self.base.band(key, times, p)
        f, s = self.predict(key, times)
        return f + norm.ppf(p) * s

    def path(self, key, t0=None, t1=None, step_min=5.0):
        cols = ['t', 'fair_log10', 'sigma_log10', 'slope_d']
        if self.groups.get(str(key).split('|')[0]) is None:
            return self.base.path(key, t0, t1, step_min) if self.base is not None else pd.DataFrame(columns=cols)
        st = self._state(key)
        if st is None:
            return pd.DataFrame(columns=cols)
        t1 = t1 if t1 is not None else (self.events.t_known_max or T_END)
        t0 = t0 if t0 is not None else st['ts'][0]
        te = st['ts'][(st['ts'] >= t0) & (st['ts'] < t1)]
        tt = np.unique(np.r_[np.arange(t0, t1, step_min / 1440.0), te, te + ONE_SECOND])
        f, s = self.predict(key, tt)
        return pd.DataFrame(dict(zip(cols, (tt, f, s, np.full(len(tt), np.nan)))))
