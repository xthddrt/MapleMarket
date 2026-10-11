"""Sales as evidence for the market-maker backtest (built by build_evidence.py -> sales_evidence.csv).

    ev = load()
    known_at(ev, t)                  sales usable for f(item, t): observed (seen_at + upload latency) by t
    fill_weight(ev, t0, mode)        per-sale weight that the sale happened after a listing placed at t0
                                     ('certain': t_lo >= t0; 'fractional': uniform over [t_lo, t_hi]; 'optimistic': t_hi > t0)
    robust_fair(prices, ...)         log-median and MAD-based std (fat-finger safe), optionally recency weighted
"""
import numpy as np
import pandas as pd

EV = '/Users/sallyliu/MapleMarket/research/deepdive/sales_evidence/sales_evidence.csv'
LATENCY_D = 2 / 1440          # scraper uploads every 60 s; the server works sales out within seconds
FILL_SRC = {'prev_scan', 'prev_scan_same_room', 'room_absent', 'prev_scan_other_room'}


def load(path=EV):
    ev = pd.read_csv(path)
    ev = ev[ev.dup_misread_seller == 0].copy()            # 2 rows: the same sale under a misread seller name
    ev['t_avail'] = ev.t_known + LATENCY_D                 # NEVER index f by t_lo or the window midpoint
    ev['fill_ok'] = ev.t_lo.notna() & ev.t_lo_src.isin(FILL_SRC)
    # units we can count as demand: exact for sold/partial and for non-stackables seen sold on first sight
    # (Equip, Pet, Cash, Setup rows always hold one bundle); stackables seen sold on first sight: one bundle, a lower bound.
    ev['units_exact'] = (ev.qty_exact == 1) | ev.category.isin(['Equip', 'Pet', 'Cash', 'Setup'])
    return ev


def known_at(ev, t, item_id=None):
    m = ev.t_avail <= t
    if item_id is not None:
        m &= ev.item_id == item_id
    return ev[m]


def fill_weight(ev, t0, mode='fractional'):
    """Probability-like weight that each sale happened after t0 (0 for sales that can't be placed in time)."""
    lo, hi = ev.t_lo.values, ev.t_hi.values
    ok = ev.fill_ok.values
    if mode == 'optimistic':
        return np.where(ok | np.isnan(lo), (hi > t0).astype(float), 0.0)
    cert = ok & (lo >= t0)
    if mode == 'certain':
        return cert.astype(float)
    with np.errstate(invalid='ignore', divide='ignore'):
        frac = np.clip((hi - t0) / (hi - lo), 0, 1)
    return np.where(cert, 1.0, np.where(ok & (hi > t0), frac, 0.0))


def robust_fair(prices, ages_h=None, half_life_h=None, min_n=5):
    """(fair, std) in mesos per item from past sale prices: weighted median in log space, std from the MAD
    (1.4826 * MAD of log prices, converted back as fair * (exp(s) - 1)). None when fewer than min_n sales."""
    p = np.asarray(prices, float)
    if len(p) < min_n:
        return None
    lp = np.log(p)
    w = np.ones_like(lp) if half_life_h is None else 0.5 ** (np.asarray(ages_h, float) / half_life_h)
    o = np.argsort(lp)
    cw = np.cumsum(w[o]) / w.sum()
    med = lp[o][np.searchsorted(cw, 0.5)]
    dev = np.abs(lp - med)
    o2 = np.argsort(dev)
    cw2 = np.cumsum(w[o2]) / w.sum()
    s = 1.4826 * dev[o2][np.searchsorted(cw2, 0.5)]
    return float(np.exp(med)), float(np.exp(med) * (np.exp(s) - 1))


if __name__ == '__main__':
    from q import T_END
    ev = load()
    T0 = T_END - 0.5
    for name in ('Arrows for Bows', 'Work Gloves', 'Iron Ore'):
        hist = known_at(ev, T0)
        hist = hist[hist.item_name == name]
        f = robust_fair(hist.price_each)
        print(f'{name}: {len(hist)} sales known at test start; robust fair, std = {f}; '
              f'mean, std = {hist.price_each.mean():.2f}, {hist.price_each.std():.2f}')
    for mode in ('certain', 'fractional', 'optimistic'):
        w = fill_weight(ev, T0 + 3 / 24, mode)
        print(f'sales after t0 = test start + 3 h, mode {mode}: {w.sum():.0f}')
