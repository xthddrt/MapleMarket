# Fair-price evaluation harness

Every candidate for f(key, t) -> (fair, sigma) is scored the same way here. The function replaces
section 3 of `research/backtest/SPEC.md`.

The owner's requirement: fair and sigma must be **smooth and stable**. They must not jump when one sale prints
or one quote appears or disappears. They must still follow real level shifts (NX items about doubled in
mesos over 3 days; most other items are flat). Sigma is the spread of transaction prices around fair: the
backtest buys at `fair*10^(-a*sigma)` and sells at `fair*10^(+b*sigma)`. Bands must be calibrated against
where sales actually print.

Python: `/Users/sallyliu/MapleMarket/.venv/bin/python` (numpy, pandas, scipy). Read-only on
`central/research.db`. Times are julian days. No seller names appear in any file here.

## Files

| file | what |
|---|---|
| `data.py` | `load_events()` returns an `Events` object: sales and quote observations per key, time-ordered (cache `cache/events.pkl`, rebuilt in about 6 s with `python data.py --rebuild`) |
| `interface.py` | the `Forecaster` base class, its rules, and `ExampleTrailingMedian` |
| `evaluate.py` | builds the queries (cached in `cache/queries.pkl`), runs a forecaster, audits causality, scores, writes `outputs/<name>/summary.{md,csv}` and `outputs/comparison.{md,csv}` |
| `baselines.py` | B0, B1, B2 (see below). Run once before scoring candidates, because the paired comparisons read their saved errors |
| `selftest.py` | checks that the causality audit catches two kinds of look-ahead and passes an honest model |

## Plugging in a candidate

```python
# my_model.py
import sys; sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/harness')
import numpy as np
from interface import Forecaster

class MyForecaster(Forecaster):
    name = 'my_model_v1'                      # output folder name
    def __init__(self, half_life_h=6.0):
        self.h = half_life_h
    def fit(self, events, t_cutoff):          # events are ALREADY truncated at T_END - 0.5
        ...                                   # tune global hyperparameters, store them on self
        return self
    def prepare(self, events):                # the full streams; REBIND caches here
        self.events, self._cache = events, {}
        return self
    def predict(self, key, times):            # sorted float array -> (fair_log10, sigma_log10)
        s = self.events.sales_arrays(key)     # t_known, lp, kind, seen, fat_finger, ...
        q = self.events.quotes_arrays(key)    # t, valid_until, lp, qty, quote_id, lineage_id, ...
        ...
```

```
PY=/Users/sallyliu/MapleMarket/.venv/bin/python; H=/Users/sallyliu/MapleMarket/research/fairprice/harness
$PY $H/evaluate.py --module /path/my_model.py --cls MyForecaster --kwargs '{"half_life_h": 6}' --name my_model_h6
$PY $H/evaluate.py --compare            # headline table across everything in outputs/
$PY $H/evaluate.py --audit-n 0 ...      # skip the audit while iterating (never for a reported result)
```

Offline or other-language models: `--export-queries q.pkl` writes the 57,924 (key, t) queries. Fill in
`fair_log10` and `sigma_log10` and score the file with `--predictions preds.pkl --name X`. The file is
matched on exact float t, so use a pickle, or CSV written with full precision. The audit cannot run on a file.

### Rules (the harness enforces the first two)

1. **Causal.** The prediction at t may use only events known strictly before t:
   - a sale from `t_known` (seen_at). Never use `t_after` (sold_after) as a knowledge time.
   - a quote reading from its scan time `t`.
   - a reading's `valid_until` only from valid_until on. At t, a reading is in the book iff
     `t_obs < t and not (valid_until < t)`. `valid_until > t` is future knowledge ("it will survive").

   The audit picks 100 random (key, t), truncates all events at t (`Events.truncate`), runs `prepare()` on a
   shallow copy, and requires identical output. `selftest.py` shows that it catches both a 1-hour peek and
   the `valid_until > t` leak.
2. **No batch dependence.** `predict(key, times)[i]` must not depend on the other entries of `times`. The
   audit compares a single-time call with the batch result, so it catches this too.
3. `fit()` receives pre-test data only. It is for global hyperparameters such as half-lives, noise
   variances, shrinkage weights and the SOFS offset, not for per-key data that predict() later uses.
4. Return finite values for every eligible query. NaN counts as missing: it is reported as `n_missing` and
   left out of the statistics.
5. Keep `prepare()` cheap or lazy, because the audit calls it 100 times. The best pattern is a lazy
   per-key cache filled on the first `predict(key, ...)`. Global objects, such as a market-wide NX index, can
   be built in `prepare()` if that takes no more than about 1 s.
6. Bands default to log-normal (`fair +- z*sigma` in log10). For another shape, set `dist = 'normal_mesos'`
   and implement `predict_full` (see B0), or ask for a new dist type.

### Runtime

`load_events` takes about 1 s from the cache. Predicting all queries takes 0.5 to 12 s for the baselines. The
audit takes 30 to 45 s (100 truncations at about 0.15 s each, plus prepare and predict), and scoring takes
about 10 s. A full run is about 1 minute per forecaster, and `baselines.py` scores all three in about 4 minutes.
Budget: predict at most about 1 ms per (key, t) on average, i.e. under 1 minute for the 57,924 queries.
For a recursive filter (Kalman / local level), run one causal pass over the key's merged events and read
the state at the query times with `searchsorted`. Don't refilter from scratch for each time.

## Data facts candidates must know (details in `data.py` and `research/deepdive/findings.json`)

- **Universe.** 37,394 sales (11,001 known before the test window) and 177,708 quote observations (37,943
  pre-test) over 1,187 keys. Excluded in this snapshot: sales 46676/46677, Pet, rechargeable stars/bullets,
  regular equipment without stats or scrolled, and placeholder quotes (price per bundle >= 10M). What is
  dropped now: the docstring of `data.py` (pets, rechargeables and every ask are kept since 2026-11-18).
- **Equipment keys** are `item_id|-`, `|0` and `|+`. Buckets are thin. `events.keys_of_item(item_id)` and
  `events.info(key)` (segment, bucket, item_type) allow a hedonic or shrinkage link between buckets.
- **Kinds.** `seen = 1` (sold/partial, the sale was seen happening) vs SOFS (`seen = 0`, 62% of test sales).
  SOFS print about 12-26% lower and their timing is unknown, so a SOFS seen at t may have happened hours
  earlier. With B2, seen sales sit +0.03 log10 above fair and SOFS -0.06 below. One fair value has to serve
  both, and the score covers both. The harness reports them separately.
- **Quotes sit above sales.** The median ask is about 1.33x the median sale. A low quantile (about the 20th
  percentile) of a 3 h book is near fair. The market-wide minimum is about 30% below fair, and its level
  depends on how many shops were scraped. Coverage changes a lot: 78% of scans fall inside the test
  window, and half the rooms were first seen up to 6 h into it. Any statistic of the book's count, minimum
  or depth moves with coverage, not with the market.
- **valid_until is NaN for 17.6% of readings** (censored or unreadable next look), so cap the age yourself.
  One scan of a shop adds all its rows at once, and readings expire at your own age cap. These bulk changes
  are not isolated events, but the 10-minute grid metric catches the jumps they cause. A hard 3 h age cut is
  one of B2's sources of jumpiness (grid TV 0.38 vs 0.23 for B1).
- **Extreme prints are real**: 1-meso equipment, "1 for 300" arrow traps and 10x typos. `fat_finger` is a
  causal running flag (58 sales). Flagged sales are still scored (see the `no_fat_finger` row). Work in
  log10 and be robust.
- **NX drift.** About 2x in mesos over 3 days for Cash/NX. Look at the `tracking` section: a positive
  mean_err means fair lags below where sales print.
- **Eligibility.** A key is scored at t only if it has >= 10 non-fat-finger sales known before t:
  `events.n_known_sales(key, t)`. That gives 23,946 test sales over 394 keys, and a grid of 416 keys
  (24,106 ten-minute steps).

## What is measured (all in log10 units unless the column says _pct)

- **Accuracy**, for each test sale at `t = seen_at - 1 s`, with `e = lp - fair`:
  - medAE and meanAE; `*_pct = 10^x - 1`
  - bias: mean and median of e
  - share of |e| > log10 2
  - split by all / seen / sofs / segment (Etc, Use, Cash/NX, Equip) / no_fat_finger
  - `vs_baseline`: mean over sales of `|e| - |e_base|`, with a 95% CI from 2,000 bootstrap draws that
    resample items; negative is better. `items_won_pct` compares per-item median |e|.
- **Calibration**:
  - cov1 and cov2: coverage of +-1 and +-2 sigma (targets 68.3 / 95.4)
  - PIT = Phi(e/sigma) in 10 bins: the largest deviation from 10% (pit_maxdev), and the lowest and highest
    bins (pit_low, pit_high)
  - IS80: the 80% interval score, which is width plus 10 times the distance of a miss
  - med_sigma: sharpness
- **Smoothness**, on a 10-minute grid (73 points) for every key eligible at each point:
  - |delta fair| per step: median, p95, p99
  - `tv12`: total variation per key per 12 h
  - `jumps12`: steps > log10(1.05), per key per 12 h
  - `max_step`, with its key and the grid index k (t = T_START + k*10 min)
  - sigma: the same, where a jump is a step > 10% of sigma
- **Event sensitivity**: |fair(t_e + 1 s) - fair(t_e - 1 s)| at isolated event instants (no other event of
  that key within 1 s). Up to 2,000 instants are sampled per type (n_population gives the total):
  - `sale_only`: one new sale
  - `quote_add_only`: one reading of a lineage that was not in the book
  - `quote_remove_only`: a reading superseded with no re-observation of its lineage
  - `sale_with_removal`: a sold row, i.e. the sale plus its quote leaving

  For median-type estimators the median change is usually 0, so compare `dfair_mean`, `dfair_p90` and
  `dfair_gt_5pct`.
- **Tracking**: mean and median signed error by 3 h block, for Cash/NX and for the rest.
- **Causality**: n_fail must be 0.

## Baselines (test window, 23,946 sales, 394 keys)

- **B0 (owner's literal method)**: arithmetic mean and std in mesos of all earlier sales, with bands
  mean +- k*std in mesos.
- **B1**: median of the last 20 sales; sigma is the trimmed sd (within 3x of the median), floored at 0.03,
  times sqrt(1 + 1/n).
- **B2 (current spec)**: 0.6 * B1's median + 0.4 * the 20th percentile of the <= 3 h book (when it has
  >= 3 quotes); sigma as in B1.

| metric | B0 owner mean/std | B1 median20 | B2 spec blend |
|---|---|---|---|
| median abs error, all / seen / sofs | 26.7 / 28.0 / 25.9 % | 20.0 / 20.0 / 20.0 % | **18.7 / 16.6 / 19.8 %** |
| mean abs error (log10) | 0.148 | 0.109 | 0.109 |
| bias, mean e (log10) | -0.027 | -0.005 | -0.026 |
| coverage +-1 / +-2 sigma | 72.0 / 94.3 | 72.4 / 93.8 | 72.9 / 93.5 |
| interval score 80% | 0.903 | 0.563 | 0.566 |
| PIT max deviation (pp) | 5.7 | 7.1 | 4.0 |
| median sigma | 0.127 | 0.137 | 0.137 |
| grid step p95 / p99 | 0.009 / 0.021 | 0.033 / 0.068 | 0.029 / 0.058 |
| total variation per key per 12 h (median) | 0.104 | 0.234 | 0.384 |
| jumps > 5% per key per 12 h (mean) | 0.88 | 6.45 | 6.17 |
| largest 10-min step | 1.047 (10x) | 0.279 | 0.221 |
| sigma jumps > 10% per key per 12 h | 0.66 | 1.02 | 1.02 |
| one new sale: mean change / share > 5% | 0.002 / 0.9 % | 0.007 / 16.1 % | 0.0045 / 6.2 % |
| one quote added: mean change / share > 5% | 0 / 0 | 0 / 0 | 0.0013 / 0.65 % |
| Cash/NX mean error by 3 h block | +0.075 +0.091 +0.107 +0.080 | +0.001 +0.012 +0.012 -0.013 | -0.044 -0.018 -0.009 -0.034 |
| paired vs B2: mean diff [95% CI] | +0.039 [0.013, 0.076] | +0.0001 [-0.0006, 0.0008] | - |
| causality audit failures | 0/100 | 0/100 | 0/100 |

How to read this:
- **B2 is the "jumpy" reference.** 86% of keys jump at least once.
- **B0 is smooth but wrong.** It lags NX by about 20% (positive error in every block) and has the worst
  error and interval score. A single extreme sale moves it 10x in one step (max_step 1.05).
- **B1 and B2 are tied on mean |e|.** B2 wins on median error (mostly on seen sales) and on PIT.
- **The target is a better point on both axes:** B2-level accuracy and calibration (medAE <= 19%, cov
  about 68/95, IS80 <= 0.56) with B0-level smoothness (jumps12 < 1, step p99 about 0.02), no 10x steps,
  and no NX lag.
