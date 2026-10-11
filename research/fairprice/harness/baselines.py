"""Baseline forecasters, scored with evaluate.py.

  B0  owner's literal method: arithmetic mean and std (mesos) of ALL earlier sale prices of the key
      (every kind, no outlier filter). fair_log10 = log10(mean); bands are mean +- k*std in mesos
      (dist = 'normal_mesos'); sigma_log10 reported for smoothness/sharpness = log10(1 + std/mean).
  B1  current spec without quotes: S = median of the last 20 non-fat-finger sales;
      sigma = std of all earlier non-fat-finger sales within 3x of their median, floor 0.03, * sqrt(1+1/n).
  B2  current spec (SPEC.md section 3): 0.6*S + 0.4*Q, Q = 20th percentile of the as-of book (readings
      with scan time < t, not known superseded (valid_until < t), at most 3 h old; >= 3 quotes, else S);
      sigma as B1.

    .venv/bin/python research/fairprice/harness/baselines.py      # scores all three (~1-2 min)
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from interface import Forecaster  # noqa: E402

TRIM = np.log10(3)


def _trimmed_sd(lp, floor=0.03):
    n = len(lp)
    if n == 0:
        return np.nan
    med = np.median(lp)
    k = lp[np.abs(lp - med) <= TRIM]
    sd = k.std(ddof=1) if len(k) >= 2 else floor
    return max(sd, floor) * np.sqrt(1 + 1 / n)


class B0OwnerMeanStd(Forecaster):
    name = 'B0_owner_mean_std'
    dist = 'normal_mesos'

    def predict_full(self, key, times):
        a = self.events.sales_arrays(key)
        pe = a['price_each'].astype(float)
        n = np.searchsorted(a['t_known'], times, side='left')
        mean = np.full(len(times), np.nan)
        sd = np.full(len(times), np.nan)
        done = {}
        for i, m in enumerate(n):
            if m < 2:
                continue
            if m not in done:
                x = pe[:m]
                done[m] = (x.mean(), x.std(ddof=1))
            mean[i], sd[i] = done[m]
        fair = np.log10(mean)
        return fair, np.log10(1 + sd / mean), mean, sd

    def predict(self, key, times):
        f, s, _, _ = self.predict_full(key, times)
        return f, s


class B1Median20(Forecaster):
    name = 'B1_median20'

    def _sales_part(self, key, times):
        a = self.events.sales_arrays(key)
        keep = ~a['fat_finger']
        tk, lp = a['t_known'][keep], a['lp'][keep]
        n = np.searchsorted(tk, times, side='left')
        S = np.full(len(times), np.nan)
        sd = np.full(len(times), np.nan)
        done = {}
        for i, m in enumerate(n):
            if m == 0:
                continue
            if m not in done:
                done[m] = (np.median(lp[max(0, m - 20):m]), _trimmed_sd(lp[:m]))
            S[i], sd[i] = done[m]
        return S, sd

    def predict(self, key, times):
        return self._sales_part(key, times)


class B2SpecBlend(B1Median20):
    name = 'B2_spec_blend'

    def __init__(self, w_sales=0.6, q_pct=0.20, max_age_h=3.0, min_quotes=3):
        self.w, self.qp, self.age, self.min_q = w_sales, q_pct, max_age_h / 24, min_quotes

    def book_quantile(self, key, times):
        q = self.events.quotes_arrays(key)
        tq, vu, lp = q['t'], q['valid_until'], q['lp']
        out = np.full(len(times), np.nan)
        if len(tq) == 0:
            return out
        for i, t in enumerate(times):
            lo = np.searchsorted(tq, t - self.age, side='left')
            hi = np.searchsorted(tq, t, side='left')            # scan time strictly before t
            if hi - lo < self.min_q:
                continue
            v = vu[lo:hi]
            live = ~(v < t)                                    # not known to be superseded at t
            x = lp[lo:hi][live]
            if len(x) >= self.min_q:
                out[i] = np.quantile(x, self.qp)
        return out

    def predict(self, key, times):
        S, sd = self._sales_part(key, times)
        Q = self.book_quantile(key, times)
        fair = np.where(np.isnan(Q), S, self.w * S + (1 - self.w) * Q)
        return fair, sd


BASELINES = [B0OwnerMeanStd, B1Median20, B2SpecBlend]

if __name__ == '__main__':
    import evaluate
    evaluate.build_queries(evaluate.load_events(), rebuild='--rebuild-queries' in sys.argv)
    for cls in BASELINES:
        evaluate.run(cls(), baselines=[], verbose=False)
    for cls in BASELINES:                     # now every baseline exists: paired comparisons
        evaluate.rescore(cls.name)
        print(open(os.path.join(evaluate.OUT, cls.name, 'summary.md')).read())
    evaluate.compare()
