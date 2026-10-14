import numpy as np, pandas as pd
from common import OUTD
rd = pd.read_pickle(OUTD + "/rd_joined.pkl")
lt = rd.t - 2440587.5 - 6/24
rd["day"] = pd.to_datetime(lt * 86400, unit="s").dt.strftime("%m-%d")
rd["half"] = rd.day + np.where(pd.to_datetime(lt*86400, unit="s").dt.hour < 12, "am", "pm")
d = rd[rd.rl.between(0.9, 1.1) & (rd.qty_items == 1)]
g = d.groupby(["kind","day","machine"]).agg(n=("purchase","size"), p=("purchase","sum"), h=("hours","sum"))
g["rate"] = g.p/g.h
print(g[g.n>=150].rate.unstack("machine").round(3))
g = d.groupby(["kind","half"]).agg(n=("purchase","size"), p=("purchase","sum"), h=("hours","sum"))
g["rate"] = g.p/g.h
print(g[g.n>=150].round(3).to_string())
