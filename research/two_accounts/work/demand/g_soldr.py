import numpy as np, pandas as pd
from common import OUTD
rd = pd.read_pickle(OUTD + "/rd_joined.pkl")
lt = rd.t - 2440587.5 - 6/24
rd["half"] = pd.to_datetime(lt * 86400, unit="s").dt.strftime("%m-%d") + np.where(pd.to_datetime(lt*86400, unit="s").dt.hour < 12, "am", "pm")
s = rd[rd.purchase]
g = s.groupby(["kind","half"]).agg(n=("r","size"), med_r=("r","median"), q25=("r", lambda x: x.quantile(.25)), q75=("r", lambda x: x.quantile(.75)), med_rl=("rl","median"))
print(g[g.n>=100].round(3).to_string())
# all listings (supply) median r by half
g2 = rd.groupby(["kind","half"]).agg(n=("r","size"), med_ask_r=("r","median"), share_le_fair=("r", lambda x: (x<=1).mean()))
print(g2[g2.n>=500].round(3).to_string())
