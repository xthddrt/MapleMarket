"""Self-test of the causality audit: a forecaster that peeks 1 hour ahead must fail it, an honest one must pass.

    .venv/bin/python research/fairprice/harness/selftest.py      (~30 s)
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from data import load_events          # noqa: E402
from interface import ExampleTrailingMedian   # noqa: E402
import evaluate                       # noqa: E402


class Leaky(ExampleTrailingMedian):
    name = 'leaky'

    def predict(self, key, times):
        return super().predict(key, np.asarray(times) + 1 / 24)     # uses sales of the next hour


class LeakyValidUntil(ExampleTrailingMedian):
    """Uses quotes' valid_until > t ('this reading will survive') - future information."""
    name = 'leaky_valid_until'

    def predict(self, key, times):
        fair, sigma = super().predict(key, times)
        q = self.events.quotes_arrays(key)
        for i, t in enumerate(times):
            m = (q['t'] < t) & (q['valid_until'] > t)
            if m.sum() >= 3:
                fair[i] = np.quantile(q['lp'][m], 0.2)
        return fair, sigma


if __name__ == '__main__':
    ev = load_events()
    Q = evaluate.build_queries(ev)
    rng = np.random.default_rng(5)
    flat = Q['flat'][Q['flat'].key.isin(rng.choice(Q['sales'].key.unique(), 15, replace=False))]
    sub = {'sales': Q['sales'][Q['sales'].key.isin(flat.key)], 'grid': Q['grid'][Q['grid'].key.isin(flat.key)]}
    for f, must_fail in ((ExampleTrailingMedian(), False), (Leaky(), True), (LeakyValidUntil(), True)):
        f.prepare(ev)
        P, _ = evaluate.run_forecaster(f, ev, flat, verbose=False)
        a = evaluate.causality_audit(f, ev, sub, P, n=20)
        ok = (a['n_fail'] > 0) == must_fail
        print(f"{f.name:20s} audit fails {a['n_fail']:2d}/{a['n_checked']}  -> {'OK' if ok else 'SELFTEST FAILED'}")
