"""The Fair price tab's model (research/fairprice/fair_simple.py), on plain arrays and resumable from a tick.

Owner, 2026-11-24: "froze every fair from when we last did it and only update with new data ... literally minimize all
calculations and memory usage". fair_simple works an item's whole line out at every refresh; every point of it reads
only what was known before it, so a line worked out to tick K (L, T and the smoothed sigma there, kept) goes on from K
with the same numbers. The formulas and constants are fair_simple's (its docstring says why each is what it is;
tests/test_lean_model.py holds the two to the same numbers).
"""
import numpy as np

N_SALES = 20
HALF_LIFE_MIN = 5.0
HALF_LIFE_SHARE = 0.1
S_DAY = 1.0
ASK_Q = 0.10
ASK_W = 0.5  # (the champion fair, owner 2026-12-01: research/fairprice/unified/README.md)
ASK_FAR = np.log10(5.0)   # (A counted in full within S / 5 .. S x 5, ignored outside: fair_simple.ASK_FAR)
MIN_ASKS = 1
THIN_BOOK = 0.0
EQUIPMENT = "other equipment"
THIN_GROUP = {}
HL_SCALE_GROUP = {}
AGE_CAP = 6.0 / 24
N_MISS = 50
MIN_ITEM_SALES = 10
MISS_LO, MISS_HI = 16.0, 84.0
GROUP_DAYS = 3.0
SIGMA_DEFAULT = 0.1
SIGMA_MIN = 0.005
TICK = 15.0 / 1440
ALPHA = 1.0   # (no smoothing: the fair is the last tick's raw)
BETA = 0.0
SNAP = np.log10(1.5)
SIG_ALPHA = 0.10
SG_STEP = 1.0 / 24
ONE_SECOND = 1.0 / 86400


def item_sigma(miss):
    lo, hi = np.percentile(miss, [MISS_LO, MISS_HI])
    return float(hi - lo) / 2


def _wmed(x, w):
    o = np.argsort(x, kind="stable")
    c = np.cumsum(w[o])
    return float(x[o][np.searchsorted(c, 0.5 * c[-1])])


def _wq(x, w, q):
    o = np.argsort(x, kind="stable")
    c = np.cumsum(w[o])
    return float(x[o][np.searchsorted(c, q / 100 * c[-1])])


def tick_range(first_sale_t, t_end):
    """(k0, k1): the item's ticks are k * TICK for k0 <= k <= k1 (fair_simple._core's np.arange)."""
    return int(np.floor(first_sale_t / TICK)) + 1, int(np.floor((t_end + TICK) / TICK)) + 1


def raw_fair(ts, lp, qt, qlp, qvu, qid, ticks, group):
    """fair_simple._fair: the raw fair (1 - w) S + w A at each tick, from the sales (ts, lp: every one of the item, in
    time order) and the readings (qt, qlp, qvu, qid: those that can still be up at the first of `ticks`, in time order)
    strictly before it. qid: the reading's offer; each offer's latest reading counts."""
    w, thin, hl = ASK_W, THIN_GROUP.get(group, THIN_BOOK), HL_SCALE_GROUP.get(group, 1.0)
    out = np.full(len(ticks), np.nan)
    was, S = None, None
    for i, t in enumerate(ticks):
        k = int(np.searchsorted(ts, t, side="left"))
        if k == 0:
            continue
        H = hl * max(HALF_LIFE_MIN, HALF_LIFE_SHARE * (k - int(np.searchsorted(ts, t - S_DAY, side="left"))))
        n = int(min(k, max(6 * H, N_SALES)))
        if (k, n, H) != was:   # (the same sales and weights as at the last tick: the same S)
            S = _wmed(lp[k - n:k], 0.5 ** (np.arange(n)[::-1] / H))
            was = (k, n, H)
        lo, hi = np.searchsorted(qt, t - AGE_CAP, side="right"), np.searchsorted(qt, t, side="left")
        A = None
        if hi - lo >= MIN_ASKS:
            lin = qid[lo:hi][::-1]
            _, first = np.unique(lin, return_index=True)
            idx = lo + (hi - lo - 1 - first)
            x = np.sort(qlp[idx[qvu[idx] > t]])
            if len(x) >= MIN_ASKS:
                pos = ASK_Q * (len(x) - 1)
                a = int(pos)
                A = x[a] + (x[min(a + 1, len(x) - 1)] - x[a]) * (pos - a)
                if abs(A - S) > ASK_FAR:   # (outside S / 5 .. S x 5: ignored, fair = S)
                    A = None
        out[i] = (1 - w) * S + w * A if A is not None else S + thin
    return out


def smooth(raw, lv=None, tr=0.0):
    """fair_simple._core's level and trend at each tick of raw, going on from (lv, tr) at the tick before (lv None: raw's
    first is the item's first tick)."""
    L, T = np.empty(len(raw)), np.empty(len(raw))
    for i, x in enumerate(raw):
        if lv is None:
            lv, tr = x, 0.0
        else:
            e = x - (lv + tr)
            lv, tr = (x, 0.0) if abs(e) > SNAP else (lv + tr + ALPHA * e, tr + BETA * ALPHA * e)
        L[i], T[i] = lv, tr
    return L, T


def smoothed_at(ticks, L, T, times):
    """fair_simple._smoothed: the fair at times from the last tick strictly before each (NaN before the first of ticks)."""
    j = np.searchsorted(ticks, times, side="left") - 1
    jj = np.maximum(j, 0)
    return np.where(j >= 0, L[jj] + T[jj] * (times - ticks[jj]) / TICK, np.nan)


def sigma_ticks(ts, miss, ticks, group_sig, cur=None):
    """fair_simple._state's smoothed sigma at each tick: (floored at SIGMA_MIN, the unfloored value the next tick goes on
    from). cur: that value at the tick before (None: the item's first tick). group_sig: sigma_group at each tick."""
    kk = np.searchsorted(ts, ticks, side="left")
    sig, curs = np.empty(len(ticks)), np.empty(len(ticks))
    was, r = None, None
    for i, (n_, sg) in enumerate(zip(kk.tolist(), group_sig.tolist())):
        if n_ != was:   # (the same sales as at the last tick: the same sigma of the item's own)
            x = miss[max(0, n_ - N_MISS):n_]
            x = x[np.isfinite(x)]
            r = item_sigma(x) if len(x) >= MIN_ITEM_SALES else None
            was = n_
        v = sg if r is None else r
        cur = v if cur is None else cur + SIG_ALPHA * (v - cur)
        sig[i], curs[i] = max(cur, SIGMA_MIN), cur
    return sig, curs


def group_table(ts, miss, mesos, h0, t_end):
    """fair_simple._group_table for one group, from hour index h0 on: (hours, sigma_group at each). ts, miss, mesos: the
    group's sales with a miss known from GROUP_DAYS before hour h0 on, in time order."""
    hours = np.arange(h0, np.floor((t_end + 2 * SG_STEP) / SG_STEP) + 1) * SG_STEP
    lo = np.searchsorted(ts, hours - GROUP_DAYS, side="left")
    hi = np.searchsorted(ts, hours, side="left")
    sig = np.array([(_wq(miss[a:b], mesos[a:b], MISS_HI) - _wq(miss[a:b], mesos[a:b], MISS_LO)) / 2 if b > a else SIGMA_DEFAULT
                    for a, b in zip(lo, hi)])
    return hours, sig


def group_sigma(tab, times):
    """fair_simple._group_sigma: the group's sigma at the last hour at or before each time (tab: group_table's, from an
    hour at or before the first of times; None: a group with no sales, SIGMA_DEFAULT). An hour before the group's first
    sale has no sales in its window: SIGMA_DEFAULT there too, as fair_simple's table that starts at that sale."""
    if tab is None:
        return np.full(len(times), SIGMA_DEFAULT)
    hours, sig = tab
    j = np.searchsorted(hours, times, side="right") - 1
    return np.where(j >= 0, sig[np.maximum(j, 0)], SIGMA_DEFAULT)
