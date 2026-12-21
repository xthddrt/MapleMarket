"""The best minimum profit per category from every.py's rows, for any number of buys and for a number of buys a day.
    .venv/bin/python research/simple_bid/minimums.py <every.npz>
Value: the profit on what sold less the cost of what had no identical sale in 7+ days after it. With a limit on buys, one price
of a buy for every category (value - price x buys, the price raised until the last 14 days' buys fit). Out: items we can't resell
(every.py's list 3) and arrows (a set's price recorded as one arrow's)."""
import os, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import pricing as P  # noqa: E402

ARROWS = (2060000, 2061000)
GRID = [0, 500, 1e3, 2e3, 3e3, 5e3, 7.5e3, 1e4, 1.2e4, 1.5e4, 2e4, 2.5e4, 3e4, 3.5e4, 4e4, 4.5e4, 5e4, 6e4, 7e4, 8e4, 9e4, 1e5, 1.25e5, 1.5e5, 1.75e5,
        2e5, 2.25e5, 2.5e5, 3e5, 3.5e5, 4e5, 4.5e5, 5e5, 6e5, 7e5, 8e5, 1e6, 1.5e6, 2e6, 3e6, 5e6]
K = list(P.KINDS)

if __name__ == "__main__":
    A = dict(np.load(sys.argv[1]))
    end, sold, cost = float(A["to"]), A["nx"] > 0, A["each"] * A["units"]
    val = np.where(sold, A["units"] * (0.97 * np.nan_to_num(A["avg"]) - A["each"]), np.where(end - A["t"] < 7, 0, -cost))
    base = (A["list"] != 3) & ~np.isin(A["item"], ARROWS)
    for name, rule in (("simple", base), ("x n/(n+2)", base & (A["each"] <= 0.8 * A["lower"] * A["n"] / (A["n"] + 2)))):
        T = np.zeros((6, len(GRID), 3))
        for k in range(6):
            b = rule & (A["kind"] == k)
            for j, m in enumerate(GRID):
                x = b & (A["was"] < m) & (m <= A["edge"])
                T[k, j] = val[x].sum(), x.sum(), (x & (A["t"] > end - 14)).sum() / 14
        pick = lambda c: [int(np.argmax(T[k, :, 0] - c * T[k, :, 1])) for k in range(6)]   # noqa: E731
        for limit in (None, 1000, 500, 350, 230):
            lo, hi = 0.0, 3e6 if limit else 0.0
            for _ in range(60):
                m = (lo + hi) / 2
                lo, hi = (m, hi) if limit and sum(T[k, j, 2] for k, j in enumerate(pick(m))) > limit else (lo, m)
            J = pick(hi)
            print(f"{name:10} {'any number' if not limit else f'{limit} a day':>11}: " + ", ".join(f"{K[k]} {GRID[j]:,.0f}" for k, j in enumerate(J))
                  + f"; value {sum(T[k, j, 0] for k, j in enumerate(J)) / 1e6:,.0f}M, {sum(T[k, j, 2] for k, j in enumerate(J)):,.0f} buys a day")
