import sys, os, json, math, sqlite3
import numpy as np, pandas as pd
REPO = '/Users/sallyliu/MapleMarket'
sys.path.insert(0, REPO)
W = '/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule'
O = REPO + '/research/optimize/mesos_filter_out/'
def db():
    return sqlite3.connect(f'file:{REPO}/central/research.db?mode=ro', uri=True)
def traded():
    import trade_items
    ids = trade_items.buy_ids(db())
    lab = json.load(open(W + '/design_sim/nx_trade.json'))['labels']
    unt = {int(k) for k, v in lab.items() if v.get('untradable')}
    sc = {str(i) for i, k in ids.items() if k == 'stat scroll' and 2040000 <= i <= 2049999}
    nx = {str(i) for i, k in ids.items() if k == 'NX' and i not in unt}
    return sc, nx, {str(u) for u in unt}, lab
def jd2ts(t):
    return pd.to_datetime((np.asarray(t, float) - 2440587.5) * 86400, unit='s', utc=True)
def pfit(x, y, h):
    a, b = math.log(max(y.sum(), 0.5) / h.sum()), 0.0
    X = np.column_stack([np.ones_like(x), x])
    for _ in range(60):
        mu = h * np.exp(a + b * x); g = X.T @ (y - mu); Hm = (X * mu[:, None]).T @ X + 1e-9 * np.eye(2)
        st = np.linalg.solve(Hm, g); a, b = a + st[0], b + st[1]
        if np.abs(st).max() < 1e-9: break
    return a, b
