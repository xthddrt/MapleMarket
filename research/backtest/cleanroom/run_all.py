"""Run the clean-room simulation on every key with a liftable in-window quote (process pool)."""
import os
import sys
import multiprocessing as mp

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cleanroom as cr  # noqa: E402

D = None


def one(key):
    try:
        res, buys, fills, lots = cr.simulate(D, key)
    except Exception as e:  # keys with no sales etc.
        return dict(key=key, error=repr(e)), [], []
    return res, [dict(key=key, **b) for b in buys], [dict(key=key, **f) for f in fills]


if __name__ == "__main__":
    D = cr.build()
    ev = D["ev"]
    keys = sorted(ev[(ev.t >= cr.T_START) & (ev.liftable == 1) & ev.key.notna()].key.unique())
    print(len(keys), "keys", flush=True)
    with mp.get_context("fork").Pool(6) as p:
        out = p.map(one, keys, chunksize=4)
    suf = cr.SUF
    pd.DataFrame([o[0] for o in out]).to_csv(cr.OUT + f"/all_items{suf}.csv", index=False)
    pd.DataFrame([b for o in out for b in o[1]]).to_csv(cr.OUT + f"/all_buys{suf}.csv", index=False)
    pd.DataFrame([f for o in out for f in o[2]]).to_csv(cr.OUT + f"/all_fills{suf}.csv", index=False)
    print("done")
