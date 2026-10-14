import datetime, numpy as np, pandas as pd
from scipy.optimize import brentq
from common import OUTD
for d in range(8,14): print(d, datetime.date(2026,10,d).strftime('%A'))
rd = pd.read_pickle(OUTD + "/rd_joined.pkl")
rd["gap"] = np.where(rd.outcome == "sold", rd.hours * 2, rd.hours)
rd["day"] = pd.to_datetime((rd.t - 2440587.5 - 6 / 24) * 86400, unit="s").dt.strftime("%m-%d")
d = rd[rd.rl.between(0.9, 1.1) & (rd.qty_items == 1)]
def mle(g, s):
    f = lambda lam: np.sum(np.where(s, g*np.exp(-lam*g)/np.maximum(1-np.exp(-lam*g),1e-12), -g))
    return brentq(f, 1e-4, 20)
rows=[]
for (k, day), x in d.groupby(["kind", "day"]):
    if len(x) < 100: continue
    s = x.purchase.values; g = x.gap.values
    rows.append(dict(kind=k, day=day, n=len(x), med_gap_h=np.median(g), mean_gap_h=g.mean(), share_sold=s.mean(),
                     approx=s.sum()/x.hours.sum(), interval_mle=mle(g, s),
                     machines=",".join(f"{m}:{c}" for m,c in x.machine.value_counts().items())))
print(pd.DataFrame(rows).round(3).to_string())
# rate by gap bucket (does the rate depend on gap length = estimator bias?)
d = d.assign(gb=pd.cut(d.gap, [0, 0.5, 1, 2, 4, 8, 12]))
g = d.groupby(["kind", "gb"], observed=True).agg(n=("purchase", "size"), sold=("purchase", "mean"), purch=("purchase","sum"), hours=("hours","sum"))
g["approx_rate"] = g.purch / g.hours
print(g.round(3).to_string())
# by machine
g = d.groupby(["kind", "machine"]).agg(n=("purchase", "size"), purch=("purchase","sum"), hours=("hours","sum"), med_gap=("gap","median"))
g["rate"] = g.purch/g.hours
print(g.round(3).to_string())
