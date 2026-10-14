import numpy as np, pandas as pd
from common import MF
fg = pd.read_pickle(MF + "/fair_grid.pkl")
grid = fg["grid"]
loc = pd.to_datetime((grid - 2440587.5 - 6/24) * 86400, unit="s")
for g, ix in fg["index_grp"].items():
    s = pd.Series(10 ** (ix - ix[-1]), index=loc)
    print(g, len([k for k in fg["grp_of"] if fg["grp_of"][k]==g]), "items")
    print(s.resample("6h").last().round(3).to_string())
