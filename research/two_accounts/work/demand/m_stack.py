import math, numpy as np, pandas as pd
from common import OUTD
rd = pd.read_pickle(OUTD + "/rd_joined.pkl")
d = rd[(rd.kind == "scroll") & rd.rl.between(0.7, 1.5) & rd.L.notna()].copy()
lt = d.t - 2440587.5 - 6/24
day = pd.to_datetime(lt*86400, unit="s").dt.strftime("%m-%d")
def pfit(X, y, h):
    X = np.column_stack([np.ones(len(y))] + list(X)); b = np.zeros(X.shape[1]); b[0] = math.log(y.sum()/h.sum())
    for _ in range(100):
        mu = h*np.exp(X@b); st = np.linalg.solve((X*mu[:,None]).T@X + 1e-9*np.eye(X.shape[1]), X.T@(y-mu)); b += st
        if abs(st).max() < 1e-10: break
    mu = h*np.exp(X@b); se = np.sqrt(np.diag(np.linalg.inv((X*mu[:,None]).T@X))); return b, se
y = d.units_sold.values.astype(float); h = d.hours.values
ls = np.log(d.qty_items.values.astype(float))
big = (d.qty_items >= 10).values * 1.0
tue = (day == "10-13").values*1.0; mon = (day=="10-12").values*1.0
b, se = pfit([np.log(d.rl.values), ls, big*ls, mon, tue], y, h)
print("units/h = exp(a + b log rl + g log s + g_big log s [s>=10] + day)")
print(f"n={len(d)} readings; stacks>=10: {int(big.sum())} readings, {d[d.qty_items>=10].lineage_id.nunique()} listings")
for nm, v, s_ in zip(["a","b(log rl)","gamma","extra gamma s>=10","mon","tue"], b, se): print(f"  {nm}: {v:.3f} ± {s_:.3f}")
print("stack sizes of scroll listings near fair (rl 0.9-1.1), share of listing-hours:")
x = d[d.rl.between(0.9,1.1)]
print((x.groupby(pd.cut(x.qty_items,[0,1,2,4,9,19,49,100])).hours.sum()/x.hours.sum()).round(3).to_string())
