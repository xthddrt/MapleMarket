# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
"""Build D and X once (model.run's rules, sales only) and keep them for the analysis."""
import os, pickle, sys, time
import numpy as np
sys.path.insert(0, _e)
import cells, data, fundamental as fu, model
from report import mix
t0 = time.time()
db = os.path.join(os.path.dirname(os.path.dirname(_e)), "central", "central.db")
D = cells.load(data.build(db, []), db)
items = np.unique(D.items)
fold = dict(zip(items, np.random.default_rng(0).permutation(len(items)) % 5))
D.fold = np.array([fold[i] for i in D.items])
(S, ns), (A, na) = D.sales_comp(seller=False, serial=False), D.ask_comp(10, seller=False)
A = np.where(na >= model.MIN_ASKS, A, np.nan)
L = mix(D, [(S, ns), (A, 2.0)])
X = fu.Prep(D, L=L, min_floor=model.MIN_FLOOR_SALES)
F = X.formula(fu.R, fu.LAM)
pickle.dump((D, X, L, F), open(sys.argv[1], "wb"), protocol=4)
print(D.n, "sales", round(time.time() - t0), "s")
