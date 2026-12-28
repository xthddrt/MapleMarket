# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
from common import *
import time
t0 = time.time()
out = {}
for r in (1.05, 2.0, 2.5, 3.0, 4.0):
    out[(r, "linear")] = X.formula(r, 1.0, "linear")
    print(r, round(time.time() - t0), flush=True)
pickle.dump(out, open(S + "/rgrid2.pkl", "wb"))
