"""Four first-principles strategy configurations, run on every item over the full 12 h window and its two
halves (buys in the first / last 6 h; the first half is scored only up to its own end, horizon_end, so it never sells
or is marked with the second half's sales: code review 1.11), then per-item / per-category / global selection
with a cross-half check against overfitting.

Objective J = realized after the 3% fee + sum over units left at T_END of min(0, conservative mark - cost)
(the engine's net_mark_le_cost): stuck stock marked below cost counts as a loss, unrealized gains don't count.

    .venv/bin/python research/optimize/four_configs.py
"""
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "backtest"))
import engine  # noqa: E402

T_START, T_END = engine.T_START, engine.T_END
CONFIGS = {
    # A: the current default (owner's volume-depth rule)
    "A_current": dict(buy_rule="volume_depth", a=1.0, b=1.0, vol_frac=0.10),
    # B: same protection, smaller discount: participate in more of the cheap prints
    "B_wider": dict(buy_rule="volume_depth", a=0.5, b=1.0, vol_frac=0.10),
    # C: smaller discount and a lower ask (b=0.5) to get through the market-wide queue faster; looser depth (20%)
    "C_turnover": dict(buy_rule="volume_depth", a=0.5, b=0.5, vol_frac=0.20),
    # D: no depth rule, only deep discounts (1.5 sigma), ask at the market's lowest offer - 1 (never below
    #    cost/0.97), at most 100k mesos of stock per item
    "D_deep_capped": dict(buy_rule="threshold_only", a=1.5, b=0.5, cap=100_000),
}
PERIODS = {"full": (T_START, T_END), "h1": (T_START, T_START + 0.25), "h2": (T_START + 0.25, T_END)}
COLS = ["key", "name", "category", "group", "buys", "units_bought", "units_sold", "cost_bought", "realized",
        "net", "net_mark_le_cost", "leftover_cost", "max_capital"]

_data = None


def _job(args):
    global _data
    cname, pname = args
    if _data is None:
        _data = engine.load_data()
    s, e = PERIODS[pname]
    res = engine.run(_data, dict(CONFIGS[cname], buy_start=s, buy_end=e, horizon_end=e))
    it = res["items"][COLS].rename(columns={"net_mark_le_cost": "J"})
    return cname, pname, it, res["peak_capital"].get("all", 0.0), res["seconds"]


def main():
    t0 = time.time()
    jobs = [(c, p) for c in CONFIGS for p in PERIODS]
    with ProcessPoolExecutor(max_workers=4) as ex:
        out = list(ex.map(_job, jobs))
    rows = []
    for c, p, it, peak, sec in out:
        rows.append(it.assign(config=c, period=p))
        print(f"{c:14s} {p:4s} J={it.J.sum():>12,.0f} realized={it.realized.sum():>12,.0f} buys={it.buys.sum():>5} "
              f"left={it.leftover_cost.sum():>11,.0f} peak={peak:>11,.0f} ({sec:.0f} s)", flush=True)
    df = pd.concat(rows, ignore_index=True)
    df.to_csv(os.path.join(HERE, "four_configs_items.csv"), index=False)
    print(f"done in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
