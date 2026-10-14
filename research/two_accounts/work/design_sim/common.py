import json, math, os, numpy as np, pandas as pd
S = os.path.dirname(os.path.abspath(__file__))
O = '/Users/sallyliu/MapleMarket/research/optimize/mesos_filter_out/'
STACK_BUCKETS = [(1, 1), (2, 2), (3, 4), (5, 9)]
def traded():
    T = json.load(open(os.path.join(S, 'traded.json')))
    return set(map(str, T['scrolls'])), set(map(str, T['nx']))
def jd2ts(t): return pd.to_datetime((np.asarray(t) - 2440587.5) * 86400, unit='s', utc=True)
def _pfit(x, y, h):
    a, b = math.log(max(y.sum(), 0.5) / h.sum()), 0.0
    X = np.column_stack([np.ones_like(x), x])
    for _ in range(50):
        mu = h * np.exp(a + b * x); g = X.T @ (y - mu); Hm = (X * mu[:, None]).T @ X + 1e-9 * np.eye(2)
        st = np.linalg.solve(Hm, g); a, b = a + st[0], b + st[1]
        if np.abs(st).max() < 1e-8: break
    return a, b
def est(rd):
    """copy of mesos_filter.rates' estimator (no bootstrap): piece rate at fair, stack buckets, R(s)=R1 s^gamma"""
    near = rd[(rd.r >= 0.85) & (rd.r <= 1.15)].copy(); near['x'] = np.log(near.r)
    out = {}
    pc = near[~near.stackable]
    a, b = _pfit(pc.x.values, pc.purchase.values.astype(float), pc.hours.values)
    out['piece_rate'], out['piece_slope'] = math.exp(a), b
    st = near[near.stackable]; w = []; s_ = []; u_ = []; rates_ = []
    for lo, hi in STACK_BUCKETS:
        q = st[(st.qty_items >= lo) & (st.qty_items <= hi)]
        a, _ = _pfit(q.x.values, q.purchase.values.astype(float), q.hours.values)
        au, _ = _pfit(q.x.values, q.units_sold.values.astype(float), q.hours.values)
        rates_.append(math.exp(a)); u_.append(24 * math.exp(au)); s_.append(float(np.average(q.qty_items, weights=q.hours)))
        w.append(q.hours.sum()); out[f'n_{lo}'] = len(q)
    g, a = np.polyfit(np.log(s_), np.log(u_), 1, w=np.sqrt(w))
    out['R1'], out['gamma'] = float(np.exp(a)), float(g)
    out['st_rate'] = float(np.average(rates_, weights=[out[f'n_{lo}'] for lo, _ in STACK_BUCKETS]))
    out['n_piece'] = int(len(pc)); out['n_stack'] = int(len(st))
    sc = near[near.stackable]
    a2, b2 = _pfit(sc.x.values, sc.purchase.values.astype(float), sc.hours.values); out['scroll_slope'] = b2
    return out
def physics(o, slow=1.2):
    h_piece = slow / o['piece_rate']
    R = lambda s: o['R1'] * min(float(s), 9.0) ** o['gamma'] / slow
    H = [0.0] + [24.0 * s / R(s) for s in range(1, 101)]
    st_rate = o['st_rate'] / slow
    kq = [0.0, 0.0] + [min(1.0, max(0.0, (R(s) / (24 * st_rate) - 1) / (s - 1))) for s in range(2, 101)]
    return dict(h_piece=h_piece, H=H, st_rate=st_rate, kq=kq, R1=o['R1'] / slow, gamma=o['gamma'])
