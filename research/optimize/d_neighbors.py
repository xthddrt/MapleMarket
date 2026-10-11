"""Flatness check around config D (not tuning): as it stands, a = 1.0 with a 100k cap in each half and the full window
(edit `jobs` for the a in {1.25, 1.5, 1.75} x cap in {50k, 100k, 200k} grid it was written for; code review 4.1)."""
import os, sys
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "backtest"))
import engine
T0 = engine.T_START
_d = None
def job(x):
    global _d
    a, cap, (s, e, p) = x
    if _d is None: _d = engine.load_data()
    it = engine.run(_d, dict(buy_rule="threshold_only", a=a, b=0.5, cap=cap, buy_start=s, buy_end=e, horizon_end=e))["items"]
    return a, cap, p, it.net_mark_le_cost.sum(), it.realized.sum(), int(it.buys.sum()), it.leftover_cost.sum()
if __name__ == "__main__":
    per = [(T0, T0 + 0.25, "h1"), (T0 + 0.25, engine.T_END, "h2"), (T0, engine.T_END, "full")]
    jobs = [(a, c, p) for a in (1.0,) for c in (100_000,) for p in per]
    with ProcessPoolExecutor(4) as ex:
        for a, c, p, J, r, b, l in ex.map(job, jobs):
            print(f"a={a} cap={c:>7,} {p:4s} J={J:>9,.0f} realized={r:>9,.0f} buys={b:>4} left={l:>9,.0f}", flush=True)
