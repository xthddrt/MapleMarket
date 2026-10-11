"""Run cr2.sim on every key with a liftable in-window universe quote (fork pool); writes items/buys/fills{suf}.csv."""
import os, sys, multiprocessing as mp
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cr2  # noqa: E402
D = None
def one(key):
    try:
        r, b, f, e = cr2.sim(D, key)
    except Exception as ex:
        return dict(key=key, error=repr(ex)), [], [], []
    return r, [dict(key=key, **x) for x in b], [dict(key=key, **x) for x in f], [dict(key=key, **x) for x in e]
if __name__ == "__main__":
    D = cr2.load()
    ev = D["ev"]
    keys = sorted(ev[(ev.t >= cr2.T_START) & (ev.liftable == 1) & ev.key.notna()].key.unique())
    if os.environ.get("CR2_KEYS"):     # restrict to the keys with a default-run buy (fill variants only)
        keys = sorted(set(pd.read_csv(os.environ["CR2_KEYS"], dtype={"key": str}).key))
    with mp.get_context("fork").Pool(6) as p:
        out = p.map(one, keys, chunksize=4)
    suf = os.environ.get("CR2_SUF", "_all")
    H = cr2.HERE
    pd.DataFrame([o[0] for o in out]).to_csv(f"{H}/items{suf}.csv", index=False)
    pd.DataFrame([x for o in out for x in o[1]]).to_csv(f"{H}/buys{suf}.csv", index=False)
    pd.DataFrame([x for o in out for x in o[2]]).to_csv(f"{H}/fills{suf}.csv", index=False)
    pd.DataFrame([x for o in out for x in o[3]]).to_csv(f"{H}/epochs{suf}.csv", index=False)
    print(len(keys), "keys", cr2.OPT)
