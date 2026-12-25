"""Rolling cross-validation: how every backtest that picks a setting is scored (owner, 2026-12-25: "split data into 10 sections
score on earlier one and test on second and fit on earlier two then test on third etc until you fit on earlier 9 and test on
last tenth and add that for what default backtest time series logic is"; OWNER_DECISIONS 329).

The history is cut by time into 10 sections of as many sales each. For section 2 to 10 the setting with the least miss over
all the sections before it is picked and scored on that section, which it has not seen. The score is those nine tests
together, beside every fixed setting on the same nine.

    sec = section_of(t)                                  # each sale's section, 0 to 9, by its time
    E, W = by_section(np.abs(lp[:, None] - fair), mesos, sec)   # fair: log10, sales x settings, each as of before the sale
    r = rolling(E, W)                                    # r["miss"], r["picks"], r["fixed"]

The fairs themselves must come from a replay in time order: each sale's from what was known before it.
"""
import numpy as np

SECTIONS = 10


def section_of(t, n=SECTIONS):
    """Each sale's section by its time, 0 to n - 1: as many sales in each (sales of one moment stay together)."""
    t = np.asarray(t, float)
    s = np.sort(t)
    return np.searchsorted([s[len(s) * i // n] for i in range(1, n)], t, "right")


def by_section(err, weight, sec, n=SECTIONS):
    """(E, W): the weighted |log10 miss| summed by section and setting (n x settings), the weights by section (n)."""
    err, weight = np.asarray(err, float), np.asarray(weight, float)
    E = np.stack([np.bincount(sec, err[:, j] * weight, n) for j in range(err.shape[1])], 1)
    return E, np.bincount(sec, weight, n)


def pct(e, w):
    """A weighted sum of |log10 miss| as the miss in %."""
    return 100 * (10 ** (np.asarray(e) / w) - 1)


def rolling(E, W, allowed=None):
    """Picks among the settings (allowed: their columns, default all) on the sections before, scored on the next one:
    miss (% over the nine tests together), picks (a column a test), tests (% a test), fixed (% of every column on the same nine)."""
    E, W = np.asarray(E, float), np.asarray(W, float)
    cols = np.arange(E.shape[1]) if allowed is None else np.asarray(allowed)
    picks = [int(cols[np.argmin(E[:s, cols].sum(0))]) for s in range(1, len(E))]
    got = np.array([E[s, p] for s, p in enumerate(picks, 1)])
    return {"miss": float(pct(got.sum(), W[1:].sum())), "picks": picks, "tests": pct(got, W[1:]), "sum": got,
            "fixed": pct(E[1:].sum(0), W[1:].sum())}
