"""The forecaster interface every fair-price candidate implements.

A forecaster answers f(key, t) -> (fair_log10, sigma_log10):
    fair_log10   the latent fair value of one item of `key`, log10 mesos
    sigma_log10  the dispersion of TRANSACTION prices around fair (not the standard error of fair),
                 log10 units. The backtest buys at fair - a*sigma and sells at fair + b*sigma (log10).
Both must depend only on events known STRICTLY before t (data.Events docstring: sales from t_known,
quote readings from their scan time t, a reading's valid_until only from valid_until on).

Life cycle, driven by evaluate.py:
    f = MyForecaster()
    f.fit(events.truncate(T_CUTOFF), T_CUTOFF)    # tune global hyperparameters (pre-test data only)
    f.prepare(events)                             # the full event streams predict() reads
    fair, sigma = f.predict(key, times)           # times: sorted 1-D float array (julian days)

Rules
  * predict(key, times)[i] may depend only on events known before times[i]; it must NOT depend on the
    other entries of `times` (no smoothing across the query batch) nor on events at or after times[i].
    The causality audit re-runs prepare() on events truncated at t and demands identical output.
  * fit() receives events already truncated at the cutoff, so it cannot see the test window. It must still
    use only events known strictly before t_cutoff when handed more (the causality audit refits a copy on
    events.truncate(t), t >= T_CUTOFF, with the same t_cutoff and demands identical output; a backtest may
    pass longer events too). Record the cutoff in self.fit_info['t_cutoff'] (the audit and the engine check it
    against the query times). Store hyperparameters on self. Don't keep per-key state from fit() that
    predict() then uses as data. A refit must not reuse anything from an earlier fit.
  * prepare() must REBIND any caches (self._cache = {}), never mutate shared objects in place: the audit
    shallow-copies the fitted forecaster and calls prepare() on the copy with truncated events.
  * Return finite numbers for every eligible query (keys with >= 10 non-fat-finger sales known); NaN is
    scored as a missing prediction (reported, and dropped from the error statistics).
  * Global information is allowed (e.g. a market-wide NX index, the same item_id's other stat buckets via
    events.keys_of_item), as long as it is also causal.
  * Bands: by default a log-normal: the harness uses fair +- z*sigma in log10 for coverage, intervals and
    PIT. A forecaster with another band shape sets dist = 'normal_mesos' and implements
    predict_full(key, times) -> (fair_log10, sigma_log10, mean_mesos, sd_mesos) (see baselines.B0).

Speed: evaluate calls predict once per key with all that key's query times (a few hundred). Use
np.searchsorted on the time-ordered arrays (events.sales_arrays / quotes_arrays) and vectorise over times;
a recursive filter is easiest as one causal pass over the key's events with lookups at the query times.
"""
import numpy as np


class Forecaster:
    name = 'base'
    dist = 'lognormal'          # or 'normal_mesos' (then implement predict_full)

    def fit(self, events, t_cutoff):
        """Tune global hyperparameters using `events` (already truncated at t_cutoff). Default: nothing."""
        return self

    def prepare(self, events):
        """Attach the event streams predict() reads. Rebind caches here."""
        self.events = events
        self._cache = {}
        return self

    def predict(self, key, times):
        """-> (fair_log10, sigma_log10), two float arrays of len(times)."""
        raise NotImplementedError


class ExampleTrailingMedian(Forecaster):
    """Tiny example: fair = median log10 price of the last N sales known before t (fat fingers skipped),
    sigma = 1.4826 * MAD of those sales, floored. Causal by construction: searchsorted(side='left') counts
    only sales with t_known < t."""
    name = 'example_median20'

    def __init__(self, n_last=20, sigma_floor=0.03):
        self.n_last, self.sigma_floor = n_last, sigma_floor

    def predict(self, key, times):
        a = self.events.sales_arrays(key)
        keep = ~a['fat_finger']
        t_known, lp = a['t_known'][keep], a['lp'][keep]
        n = np.searchsorted(t_known, times, side='left')     # sales known strictly before each time
        fair = np.full(len(times), np.nan)
        sigma = np.full(len(times), np.nan)
        for i, m in enumerate(n):
            if m == 0:
                continue
            w = lp[max(0, m - self.n_last):m]
            fair[i] = np.median(w)
            sigma[i] = max(1.4826 * np.median(np.abs(w - fair[i])), self.sigma_floor)
        return fair, sigma


if __name__ == '__main__':
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from data import load_events, T_START, T_CUTOFF
    ev = load_events()
    f = ExampleTrailingMedian().fit(ev.truncate(T_CUTOFF), T_CUTOFF).prepare(ev)
    key = '4000021'
    times = T_START + np.arange(0, 0.5, 1 / 24)
    fair, sigma = f.predict(key, times)
    print(key, ev.info(key).item_name)
    for t, a, b in zip(times, fair, sigma):
        print(f'  t={t:.4f}  fair={10 ** a:10.1f}  sigma_log10={b:.3f}')
