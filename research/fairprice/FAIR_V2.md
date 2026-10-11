# fair_v2: a smooth fair price and sigma for the market-maker backtest

`research/fairprice/fair_v2.py` replaces section 3 of `research/backtest/SPEC.md`. It answers
f(key, t) -> (fair, sigma) in log10 mesos per item, using only what was known strictly before t.

```python
import sys; sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice')
from fair_v2 import FairModel, owner_baseline
m = FairModel.from_db()                       # loads events (read-only), fits on data before T_END - 0.5
fair, sigma = m.predict('5680001', times)     # times: julian days; log10 mesos; sigma = spread of sale prices
lo = m.band('5680001', times, 0.10)           # 10% quantile of where a sale prints (empirical tails)
path = m.path('5680001')                      # DataFrame for plotting: event times + 5-minute grid
mean, sd = owner_baseline(m.events, '5680001', times)   # the owner's literal mean/std in mesos (B0)
```

Harness command (scores it the same way as every candidate):
`$PY harness/evaluate.py --module fair_v2.py --cls FairModel --name fair_v2`.

## 1. Result in one paragraph

fair_v2 is the judges' consensus winner (the pooled hierarchical state-space model, "HIER") re-built as a
clean, lazy, fast module, with the grafts that the pre-test data supported, and two robustness fixes from
the audit (section 10). On the 12-hour test window it is a statistical tie with B2 (the current spec) on
mean absolute error (+0.0005 [-0.0006, 0.0016]); against HIER it is 0.0006 worse [0.0001, 0.0011], a
small but significant cost of the extra smoothing and robustness. Its bands are much better calibrated
than B2's: IS80 0.544 against 0.566, with the paired CI excluding 0. Bias is about 0 and the PIT is close
to flat. And it is about twice as smooth as HIER:
- grid step p99 0.0091 against 0.016
- total variation 0.098 against 0.197 per key per 12 h
- jumps over 5% 0.008 against 0.175 per key per 12 h; only 0.24% of keys (1 of 416) ever jump
- sigma never jumps

It also follows a genuine +26% level shift about as fast as HIER (t50 2.7 h, t90 8.3 h), and faster than
every other smooth candidate at 6 h. The causality audit is 0/100 (and 0/560 in the adversarial audit of
section 10). Fit + prepare take 1-4 s, and predicting all 57,924 queries takes 2-5 s.

## 2. The method in plain language (for the owner)

**What "fair" is.** Every item has one hidden "fair value" that moves slowly. Each sale and each look at
the shops is a noisy reading of it. fair_v2 is a *filter*: it keeps a running best guess of the hidden
value and how sure it is, and it nudges the guess a little toward each new reading. This is the
statistical method built for "a stable true value seen through noisy observations": a robust Kalman
filter (a state-space model). Moving averages, medians of the last N and kernel smoothers are all
cruder versions of the same idea.

**Why it is smooth.** There are five reasons, each one a deliberate brake:
1. **Each reading counts for little.** How much it counts depends on how sure the model already is (the
   Kalman gain). A busy item has a well-known level, so one more sale barely moves it.
2. **Bounded influence.** A sale's surprise is clipped at 1.5 standard deviations, so a 1-meso print or a
   10x typo counts like an ordinary high or low sale (and prints more than 10x off the item's running
   median are dropped as fat fingers once it has 3 sales). The change one sale scan can make is capped at
   0.008 log10 (1.9%); the cap widens while the level is uncertain (new items, equipment buckets, after a
   level break), so on items with at least 10 sales the typical scan moves the filter by 0.002 (0.5%), 99%
   of scans by at most 0.017 (4%), and none by more than 0.030 (7%). A book check is capped at 0.006
   (1.4%) on the same terms (99% at most 0.011).
3. **One shop scan is one reading.** All sales of an item seen in the same scan count as one observation
   (their median), with the noise reduced only partly (rho = 0.5). A shop dumping 20 copies is one vote, not 20.
4. **No hard windows that empty out.** The model has no "last 20 sales" and no "quotes younger than 3 h"
   cut-off. Time passing on its own never moves fair, except through the NX drift (below).
5. **The published value glides.** After each update, the published fair relaxes toward the filter's new
   value with a 45-minute time constant (a closed-form exponential), so changes appear as short ramps,
   never as steps. Sigma does the same with a 2-hour time constant.

**How it still follows real moves.**
- **Cash/NX drift.** Every NX item's mesos price rose about 2x over three days, so all Cash/NX items share
  a *market index* with a level and a drift (a local linear trend). The drift is learned from all NX sales
  together and carried forward between sales, so NX fair does not lag.
- **Regime-break guard.** For other items, a level that has really moved shows up as a run of same-sided
  surprises (sales keep printing above, or below, fair). The guard watches an exponentially weighted
  average of the last ~8 standardised surprises. When it becomes improbable (more than 3 of its own
  standard deviations), the model briefly becomes less sure of the old level, up to a ceiling of
  +-0.1 log10 (26%). The next few sales then pull it to the new level quickly, and the glide (point 5)
  keeps that catch-up smooth. The ceiling stops a single mistyped print that arrives while the average is
  already near the alarm level from opening the gate wide (section 10).
- **NX index votes.** The index counts all sales of an item seen in one scan as one vote, like the item
  filter, so a shop selling many copies at a mistyped price moves the NX market once, not once per copy.

**How quotes enter.** Every 30 minutes, on a fixed clock, the model looks at each item's live book:
- the market-wide book, all channels and rooms together (you said buyers check all of them)
- each shop listing's latest reading
- at most 6 h old
- not yet known to be gone

It takes the 25th percentile of the asks. Asks sit above sales, so that number is compared with
fair + the item's own *ask premium*. The premium is learnt jointly with fair, starting from a segment
prior (for example about +31% for Use items). A book observation therefore says "the cheap end of the
book is consistent or inconsistent with fair". It nudges fair at most 1.4% per look, and a shop
appearing or vanishing barely moves it.

Because fair at t uses only what was known before t, a quote the scraper sees at t is judged against a
fair that does not yet include that quote. This matches your rule that a buyer can act the moment a quote
is seen.

**What sigma is.** Sigma is the typical distance of an actual sale price from fair, in log10. Each item
keeps a running mean of its squared sale errors (large ones capped), shrunk toward its segment's typical
value when it has few sales. The model's own uncertainty about the level is added, so new or thin items
and items just after a break get wider bands. One factor (0.887) is fitted on pre-test sales so that the
+-1.28 sigma band holds 80% of prints. Sale prices have fatter tails than a bell curve, so `band()` gives
quantiles from the pre-test distribution of z = (price - fair)/sigma. On the test window those quantiles
hold almost exactly: 10.2% of sales fell below the 10% line, 90.5% below the 90% line, 2.9% below the
2.5% line and 97.7% below the 97.5% line. **Set the backtest's a and b from these quantiles, not from
normal z-values.**

**Sold-on-first-sight vs seen sales.** A sale the scraper saw happening prints about 0.08-0.13 log10 (20-35%) above one it
only found already sold (sold on first sight, SOFS). Every sale is first moved to a common reference: up
by half the gap if it was SOFS, down by half if seen. Fair then adds a slow, market-wide term for the
current mix of the two kinds: the share of seen sales over roughly the last day (24-hour half-life). So
fair is the middle of the prints you are currently getting. That share depends on how often the scraper
revisits shops, so it is partly a property of the scraper and not of the item. **This is your call** (see
section 6).

**Equipment.** Regular equipment keys are item_id|-, |0 and |+ (main-stat bucket). The buckets of one
item share an item level. Each bucket adds:
- a fitted offset per equipment class. For weapons, '-' is 0.12 log10 (about 25%) below '0' and '+' is 0.06 log10
  (about 15%) above.
- its own small deviation, which can grow only so far.

So a bucket with few or no sales is priced from its siblings, and a well-traded bucket follows its own
sales. Enhancement-adjusted value (later work) fits in as one more offset term next to the stat bucket.

## 3. Exact formulas

Units: log10 mesos per item, time in days (`_h` = hours). The causality rule throughout: the state used
at t is the state after the last event with time < t, evolved in closed form to t.

**Output**

```
fair_k(t)  = I_G(t) + Y_k(t) + (pi(t) - lam) * gap_G
sigma_k(t) = smult * sqrt(Vbar_k(t))
```

Here G is the key's segment (Cash/NX, Etc, Use, Equip, Setup), lam = 0.5 and smult = 0.887.

- **Core.** After event j the core is c_j = A_j + h_b + D_k.
- **Glide (fair).** For t_j <= t < t_{j+1}:
  `Y(t) = c_j + (Y_j - c_j) exp(-(t - t_j)/tau_out)`, with tau_out = 0.75 h. Continuity defines Y_{j+1}.
- **Glide (sigma).** The variance v_j = s2_k + P_A + P_D grows by q_A (t - t_j) between events and glides
  the same way: `Vbar(t) = v_j + q_A (t - t_j) + (Vbar_j - v_j) exp(-(t - t_j)/tau_sig)`, with
  tau_sig = 2 h.
- **Seen share.** `pi(t) = sum_i seen_i w_i / sum_i w_i` over all non-fat-finger sales known before t,
  market-wide, with w_i = 2^(-(t - t_i)/24 h).

**Observations of item j** (one causal pass over the merged events of the item's keys, lazily on first use)

*Sale cluster.* These are the non-fat-finger sales of key k with the same t_known (one scan), n of them.
- Kind adjustment: `y~_i = y_i - (1 - lam) gap_G` if seen, `y~_i + lam gap_G` if SOFS.
- Observation: `y = median(y~)` (mean if n <= 2).
- Noise: `R = s2_k (rho + (1 - rho)/n)`, with rho = 0.5.

*Book tick.* This runs at tau = 2461320.0 + m/48, i.e. every 30 minutes.
- Live book: the latest reading per lineage_id with 0 < tau - t_obs < 6 h, and not superseded by tau.
  "Superseded" means valid_until <= tau or a newer reading of the lineage at or before tau.
- It needs at least 3 readings. Q = their 25th percentile.
- Observation: y = Q - b_k, with noise R = Rq = 0.01.

**Robust Kalman update.** The prediction is f^ = I_G(t) + A + h_b + D_k.
- Time update:
  - P_A += q_A dt
  - P_D = min(P_D + q_D dt, tau_D^2)
  - P_b = min(P_b + q_b dt, tau_b^2)
- Sale:
  - S = P_A + P_D + R
  - gains: K_A = P_A/S, K_D = P_D/S, K_b = C/S
- Book:
  - S = P_A + 2C + P_b + P_D + R
  - gains: K_A = (P_A + C)/S, K_b = (C + P_b)/S, K_D = P_D/S
  - here C = cov(A, b_k), clamped to |C| <= sqrt(P_A P_b)
- Innovation: v = y - f^, clipped to +-hub sqrt(S), hub = 1.5.
- Bounded influence:
  - The core change is limited: |(K_A + K_D) v| <= d * max(1, sqrt((P_A + P_D)/9e-4)).
  - d = 0.008 for sales and 0.006 for book ticks. The limit widens only while the level is uncertain.
- State update: A += K_A v, D += K_D v, b += K_b v, followed by the standard covariance updates.
- Initialisation: the first observation sets A = y - I - h - D, with P_A = 0.04.
- Regime-break guard (sales only), applied before the update:
  - z = clip(v/sqrt(S), +-3)
  - m <- (7/8) m + z/8
  - if |m|/0.258 > 3, then P_A <- max(P_A, min(m^2 S, 0.01))
- sigma state, per sale:
  - r = y - f^ (raw price)
  - W <- min(W + 1, 120)
  - V += (min(r^2, 9 s2) - V)/W
  - s2_k = (20 s0_G + W V)/(20 + W)

**Cash/NX index I_G.** This is one causal pass over the Cash/NX non-fat-finger sales, with ticks every
30 minutes. The sales are first collapsed to sale clusters (all sales of a key with the same t_known; the
median of their kind-adjusted y~, or the mean if n <= 2), exactly as in the item filter.
- Per-key deflated level L_k:
  - It starts as the median of the key's first 5 kind-adjusted, deflated clusters.
  - Then, per cluster: psi = clip(y~ - I(t) - L_k, +-1.5 sqrt(s0_NX)), W_k = max(W_k 2^(-dt/8 h), 4) + 1,
    and L_k += psi/W_k.
  - The psi values of keys with at least 5 clusters are collected for the next tick (n = their number).
- Each tick runs a local-linear-trend Kalman step on (l, v):
  - F = [[1, dt], [0, 1]]
  - Q = q_v [[dt^3/3, dt^2/2], [dt^2/2, dt]] + q_l [[dt, 0], [0, 0]], with q_v = 0.02/day and q_l = 5e-4/day
  - prior drift variance 0.04
  - observation: the mean of the collected psi, with R = s0_NX/n + 0.04^2, Huber-clipped at 1.5 sqrt(S)
  - |v| <= 0.5/day
- Between ticks: I(t) = l + v (t - tau_last). Other segments have I = 0.

**Fitted on pre-test data only** (`fit()`, events truncated at T_END - 0.5):

| constant | how | value |
|---|---|---|
| gap_G (seen - SOFS) | within-key median gap, keys with >= 3 of each kind, shrunk (10 pseudo-keys) | NX 0.091, Etc 0.132, Use 0.084, Equip 0.078 |
| hedonic (beta-, beta+) | median over item_ids of bucket-median differences, shrunk (5 pseudo-items) | weapon (0.122, 0.062), shield (0.116, 0.072), armor (0.101, 0.091), accessory (0.100, 0.081) |
| ask premium prior bq_G | median of (book Q - fair) on a sales-only pass, keys with >= 10 sales, shrunk (50) | NX 0.035, Etc 0.012, Use 0.129, Equip -0.004 |
| s0_G (prior sale sd) | median over keys of the clipped mean squared deviation from the key median | NX 0.115, Etc 0.165, Use 0.153, Equip 0.124 |
| smult | 80% of the last pre-test day's \|z\| within 1.2816 | 0.887 (n = 7,002) |
| zq (band quantiles) | empirical quantiles of z on that day | 1%: -3.14, 2.5%: -2.36, 5%: -1.80, 10%: -1.30, 50%: +0.03, 90%: +1.25, 95%: +1.68, 97.5%: +2.06, 99%: +2.58 |

**Hyperparameters** (chosen on pre-test data; `DEFAULTS` in fair_v2.py):

| group | values |
|---|---|
| item level | q_A = 0.002/day, P0 = 0.04 |
| bucket deviation | q_D = 0.001/day, tau_D = 0.06 |
| robustness | hub = 1.5, rho = 0.5, dmax = 0.008 (sales), dmax_q = 0.006 (book), pa_ref = 9e-4 |
| guard | ad_n = 8, ad_h = 3, ad_k = 1, z clip 3, boost ceiling ad_pmax = 0.01 (audit fix) |
| ask premium | tau_b = 0.06, q_b = 0.001/day |
| book | 30-minute ticks, 6 h window, 25th percentile, at least 3 readings, Rq = 0.01 |
| index (Cash/NX only) | q_v = 0.02/day, q_l = 5e-4/day, prior drift sd 0.2/day, tau_I = 0.04, cap 0.5/day, one vote per sale cluster (idx_vote = 'cluster', audit fix) |
| sigma | 120-print memory, n0 = 20, clip 3 sigma, level variance included |
| glide | tau_out = 0.75 h, tau_sig = 2 h |
| kind mix | lam = 0.5, market seen share with a 24 h half-life |
| calibration | 80% target |

## 4. How it was built: HIER plus the grafts the pre-test data supported

Each graft the judges endorsed was tested *alone* against a faithful re-implementation of HIER (G0),
inside fair_v2 and on pre-test data only:
- **Folds.** Fold B fits on data before T_END - 1.0 and scores [T_END - 1.0, T_END - 0.5). Fold A fits
  before T_END - 1.5 and scores [T_END - 1.5, T_END - 1.0).
- **Scoring.** The harness's own metric code, plus hourly-move / excess-TV noise metrics and a controlled
  +26% step probe.
- **Code.** validate.py, work/batch.py and work/c*.json; every run is in work/validate.jsonl, and the
  summary is in work/pretest_table.csv.
- **Combinations.** Combinations were then tested, and the selection was fixed before the final test
  scoring.

The G0 re-implementation reproduces HIER: pre-test meanAE 0.1025 / 0.1171 against 0.1023 / 0.1166.

| graft (source) | pre-test result (fold A / fold B), paired meanAE vs G0 | decision |
|---|---|---|
| fixed kind convention lam = 0.5 (all 3 judges; KAL) | **+0.0086 [0.0067, 0.0105]** / +0.0010; bias -0.058 on fold A (9% seen share) | **rejected** on accuracy; kept as an owner option (`lam_mode='fixed'`) |
| low-pass the market seen share, 24 h instead of 3 h (judge 3) | +0.0001 / +0.0000; fewer 1 h moves on B (1.04 vs 1.18) | **kept** (the compromise) |
| continuous book: soft age weights, ramp-out, rate cap (KS, CQ) | +0.0007 / +0.0004; less back-and-forth but more jumps on A (0.45 vs 0.37) | not kept (option `book_mode='scan'`) |
| level variance in sigma (KAL) | 0 / 0 on fair; sigma jumps 0.44 -> 0.20 (A); better thin-key bands (section 5) | **kept** |
| output glide tau 0.5-1 h (EWMA) | +0.0007 to +0.0014 alone; jumps -> 0 | **kept with the guard** |
| regime-break guard (judge 3's CUSUM idea) | **-0.0023 / -0.0016** alone, faster step response (6 h: 0.83 vs 0.71 on B), but max step up to 0.17 | **kept with the glide** |
| NX drift damping (judges 2, 3) | +0.0000 / +0.0002 | not kept (the 0.5/day cap stays as a safety net; it never binds) |
| index for Cash/NX only (simplification) | -0.0001 / +0.0003 | **kept** (makes everything lazy) |
| IS80-optimal calibration (80% instead of 68.3%) | IS80 0.5760 vs 0.5787 on B | **kept** |
| sigma glide 2-3 h | IS80 +0.003; sigma jumps -> 0 | **kept** (the owner asked for a smooth sigma) |
| combination: guard + glide 0.75 h + all kept (FINAL) | **-0.0012 [-0.0049, 0.0008] / -0.0002**; jumps 0.12 / 0.014 (G0 0.37 / 0.15); step p99 0.016 / 0.012 | **selected** |

Not grafted:
- CQ's quote-outcome hazard: its own ablation showed it adds nothing.
- KAL's per-segment ML fit: HIER already learns a per-key noise scale.

Accuracy was flat across q_A 0.001-0.004, dmax 0.006-0.012, Rq 0.005-0.02, q_pct 0.2-0.25, the guard
level 2.5-3.5 and a book window of 6-8 h. The choices were made for smoothness and simplicity within
that flat region.

## 5. Final comparison on the test window (23,946 sales, 394 keys; grid 416 keys)

Units are log10 unless marked %. The candidates are the five scored ones. "fair_v2" is the selected
model and the only row the audit was run on among the ablations.

| metric | B0 owner | B1 | B2 spec | EWMA | KAL | HIER | CQ4 | KS2 | **fair_v2** |
|---|---|---|---|---|---|---|---|---|---|
| medAE % all / seen / SOFS | 26.7 / 28.0 / 25.9 | 20.0 / 20.0 / 20.0 | 18.7 / 16.6 / 19.8 | 19.1 / 17.6 / 19.9 | 18.8 / 17.7 / 19.4 | 19.1 / 19.0 / 19.2 | 19.1 / 19.6 / 18.8 | 18.6 / 16.3 / 20.0 | **19.3 / 19.7 / 19.0** |
| meanAE | 0.148 | 0.1091 | 0.1090 | 0.1088 | 0.1093 | 0.1089 | 0.1083 | 0.1093 | **0.1094** |
| paired vs B2 [95% CI] | +0.039 | +0.0001 | - | -0.0002 [-0.0011, 0.0007] | +0.0003 [-0.0005, 0.0011] | -0.0001 [-0.0011, 0.0009] | -0.0007 [-0.0017, 0.0004] | +0.0003 [-0.0003, 0.0010] | **+0.0005 [-0.0006, 0.0016]** |
| paired vs HIER | +0.039 | +0.0002 | +0.0001 | -0.0001 | +0.0004 | - | -0.0006 | +0.0004 | **+0.0006 [+0.0001, +0.0011]** |
| bias (mean e) | -0.027 | -0.005 | -0.026 | -0.018 | -0.023 | -0.005 | +0.002 | -0.032 | **+0.000** |
| cov +-1 / +-2 sigma | 72.0 / 94.3 | 72.4 / 93.8 | 72.9 / 93.5 | 71.3 / 92.8 | 71.8 / 93.5 | 69.8 / 92.7 | 70.7 / 92.8 | 71.5 / 93.0 | **70.5 / 93.1** |
| IS80 | 0.903 | 0.563 | 0.566 | 0.551 | 0.553 | 0.542 | 0.541 | 0.557 | **0.544** |
| IS80 paired vs B2 [CI] | +0.337 | -0.003 | - | -0.016 | -0.013 | -0.024 | -0.025 | -0.009 | **-0.022 [-0.030, -0.015]** |
| PIT max deviation (pp) | 5.7 | 7.1 | 4.0 | 3.1 | 4.1 | 1.7 | 2.7 | 4.9 | **2.1** |
| median sigma | 0.127 | 0.137 | 0.137 | 0.127 | 0.141 | 0.125 | 0.127 | 0.129 | **0.127** |
| grid step p95 / p99 | 0.009 / 0.021 | 0.033 / 0.068 | 0.029 / 0.058 | 0.003 / 0.005 | 0.010 / 0.017 | 0.010 / 0.016 | 0.009 / 0.015 | 0.004 / 0.008 | **0.004 / 0.009** |
| total variation per key per 12 h | 0.104 | 0.234 | 0.384 | 0.076 | 0.169 | 0.197 | 0.153 | 0.090 | **0.098** |
| jumps > 5% per key per 12 h (keys ever jumping) | 0.88 (36%) | 6.45 (77%) | 6.17 (86%) | 0 (0%) | 0.30 (19%) | 0.17 (14%) | 0.18 (14%) | 0.067 (3%) | **0.008 (0.24%)** |
| largest 10-min step | 1.047 | 0.279 | 0.221 | 0.016 | 0.132 | 0.054 | 0.057 | 0.063 | **0.029** |
| sigma jumps per key per 12 h | 0.66 | 1.02 | 1.02 | 0 | 0.009 | 0.15 | 0 | 0.035 | **0** |
| 1 h moves > 5% per key per 12 h | 1.11 | 3.28 | 3.53 | 0.27 | 0.95 | 1.14 | 0.80 | 0.67 | **0.59** |
| back-and-forth (hourly TV - net) | 0.018 | 0.066 | 0.114 | 0.007 | 0.030 | 0.048 | 0.030 | 0.014 | **0.026** |
| step probe +26%: share absorbed at 1 / 2 / 4 / 6 / 10 h | .18/.27/.39/.42/.57 | - | .77/.99/1/1/1 | .09/.24/.47/.60/.77 | .32/.51/.71/.74/.90 | .29/.47/.72/.78/.94 | .23/.37/.60/.65/.86 | .14/.36/.68/.80/.93 | **.15/.40/.70/.81/.95** |
| one 2x sale: peak change (median key) | 0.0019 | - | 0.0050 | 0.0011 | 0.0020 | 0.0038 | 0.0027 | 0.0007 | **0.0024** |
| cheap shop (5 asks at -37%): peak change | 0.0000 | - | 0.0084 | 0.0029 | 0.0005 | 0.0006 | 0.0001 | 0.0034 | **0.0008** |
| Cash/NX mean error by 3 h block | +.075 +.091 +.107 +.080 | +.001 +.012 +.012 -.013 | -.044 -.018 -.009 -.034 | -.039 -.014 -.013 -.055 | -.026 +.004 +.012 -.018 | -.025 +.016 +.009 -.019 | -.011 +.020 +.020 -.011 | -.051 -.025 -.014 -.047 | **-.022 +.019 +.020 -.011** |
| causality audit failures | 0/100 | 0/100 | 0/100 | 0/100 | 0/100 | 0/100 | 0/100 | 0/100 | **0/100** |
| predict all queries (s) | 0.5 | 1.4 | 4.5 | 2.2 | 5.4 | 1.1 | 18.7 | 45.2 | **2-5** |

Notes on the table:
- **Sources.** The harness rows come from harness/outputs/*/summary.csv and work/final_table.txt. The
  noise rows come from work/noise_test.py. The probe rows use the smoothness judge's own probe script,
  unmodified, at test start + 2 h on 12 non-NX keys (work/probe_v2.py, work/probe_table.csv; for the
  audited version audit/probe_audit.py, audit/probe_table_audit.csv); fair_v2's t50 is 2.7 h and its
  t90 8.3 h. The fair_v2 column is the audited version (section 10); its harness output is
  harness/outputs/fair_v2, and the pre-audit one is kept in harness/outputs/fair_v2_preaudit.
- **Per segment**, medAE % for fair_v2 (B2 / HIER in brackets):
  - Etc 24.0 (24.5 / 23.6)
  - Use 24.4 (20.6 / 23.4)
  - Cash/NX 13.6 (13.0 / 13.2)
  - Equip 19.4 (19.6 / 19.2)

**Test-window ablations** (reported only; every choice above was made on pre-test data). Each row
changes one thing in fair_v2; the audit was not run on these. They were run on the pre-audit code
(unbounded guard boost, one index vote per sale), so the first row is the pre-audit fair_v2.

| variant | meanAE | paired vs B2 [CI] | IS80 | bias | jumps12 | max step | step p99 |
|---|---|---|---|---|---|---|---|
| fair_v2 (pre-audit) | 0.1092 | +0.0003 [-0.0008, 0.0013] | 0.544 | +0.000 | 0.054 | 0.052 | 0.009 |
| fair_v2 (audited, section 10) | 0.1094 | +0.0005 [-0.0006, 0.0016] | 0.544 | +0.000 | 0.008 | 0.029 | 0.009 |
| G0 = HIER re-implemented | 0.1088 | -0.0001 [-0.0011, 0.0009] | 0.543 | -0.004 | 0.170 | 0.049 | 0.016 |
| without the guard | 0.1100 | +0.0010 [-0.0003, 0.0023] | 0.546 | +0.001 | 0 | 0.017 | 0.007 |
| without the glide (fair and sigma) | 0.1090 | -0.0000 [-0.0010, 0.0011] | 0.542 | +0.002 | 0.455 | 0.236 | 0.019 |
| fixed kind convention (lam_mode='fixed') | 0.1107 | **+0.0018 [0.0009, 0.0026]** | 0.558 | -0.027 | 0.054 | 0.051 | 0.009 |
| continuous book (book_mode='scan') | 0.1092 | +0.0002 | 0.543 | +0.001 | 0.067 | 0.061 | 0.010 |
| no level variance in sigma | 0.1092 | +0.0003 | 0.544 | +0.000 | 0.054 | 0.052 | 0.009 |
| no quotes | 0.1105 | **+0.0015 [0.0003, 0.0027]** | 0.547 | +0.002 | 0.266 | 0.050 | 0.012 |
| no item pooling (each bucket alone) | 0.1094 | +0.0004 | 0.544 | 0.000 | 0.067 | 0.052 | 0.009 |

What the ablations show:
- **The guard and the glide work as a pair.** The guard buys accuracy and speed (-0.0007 meanAE). Alone
  it makes jumps; the glide turns them into ramps for about 0.0003. The pair keeps HIER's accuracy and
  speed with a third of its jumps.
- **Quotes are worth 0.0015**, and the fixed kind convention costs 0.0018.
- **Thin keys** are not scored by the harness (fewer than 10 known sales; work/thin_v2.py, the judge's
  setup). Pooling and the level variance pay off here:

| known sales | fair_v2 (cov2, IS80) | without level variance | next best |
|---|---|---|---|
| 1-4 | cov2 85.6%, IS80 0.817 (best of all; pre-audit 85.9%, 0.813) | cov2 81.3%, IS80 0.843 | HIER: IS80 0.848 |
| 0 (priced from sibling buckets or the book) | 65% priced, medAE 35%, cov2 76.3%, IS80 1.28 (best of all) | - | HIER: cov2 69%; KAL: 84% priced, IS80 1.59 |

## 6. Decisions for the owner

1. **Kind convention.** You choose whether "fair" follows the current mix of seen and SOFS prints, or
   sits at a fixed 50/50 convention.
   - **Following the mix** is the default. A slow, market-wide 24 h share keeps bias about 0. The share
     comes from how often the scraper revisits shops: it rose from about 14% pre-test to 38% in the test.
     When it moves, every key's fair moves together. In the test window the 24 h share went from 0.15 to
     0.33. That moved every fair by about 0.02 log10 (5%) over the 12 h, and by at most 0.007 (1.6%) in
     any one hour.
   - **Fixed 50/50** (`FairModel(lam_mode='fixed')`) is the stricter "fair is fair" reading. It costs
     +0.0018 meanAE on test and +0.0086 on pre-test fold A, and gives a bias of -0.027 (fair about 6% above
     the typical print) when the mix is SOFS-heavy.
   - All three judges preferred fixed. The pre-test evidence did not support it, so the default follows
     the mix.
2. **Smoothness knob.** q_A (item-level noise per day) and tau_out (the glide) trade calm against speed.
   - Raising tau_out to 1 h cuts the remaining jumps further.
   - q_A = 0.001 cuts the back-and-forth by about a third on pre-test, for about 0.0005 meanAE (within
     noise).
   - Neither was retuned after seeing the test.
3. **Bands for a and b.** Use `band()` (empirical z quantiles) or read the zq table. Do not use normal
   quantiles: the lower tail is fat (2.5% of prints fall 2.36 sigma below fair, not 1.96).

## 7. Weaknesses and caveats

- **Not more accurate than B2.** Every candidate, and fair_v2, ties B2 on meanAE. The gains are smoothness
  and calibration. After the audit fixes fair_v2 is 0.0006 [0.0001, 0.0011] behind HIER on meanAE.
- **Seen and Use sales are weaker.** Seen-sale medAE is 19.7% (B2 16.6%, KS2 16.3%), because B2's raw book
  quantile tracks the very shop that sells. Use is the weakest segment (24.4% vs B2 20.6%). The scroll
  plot shows why: a genuine rise in the test window is absorbed over hours, not minutes. That is the price of
  stability.
- **Smoothness costs lag on real shifts.** After a genuine +26% step, about 15% shows after 1 h and 81%
  after 6 h. Backtest PnL right after a real level change will carry false buy signals for a few hours.
  Report those windows separately.
- **The back-and-forth is in the middle of the field.** It is 0.026: below HIER (0.048) but above KS
  (0.014) and B0 (0.018). The level still wanders a little at the hour scale on busy keys.
- **The kind-mix term is a coverage artefact.** See 6.1.
- **The validation evidence is thin.** The pre-test folds have about 3-4k sales each, with big scraper
  gaps. The test is a single 12 h window. Most hyperparameter differences are within noise.
- **Disclosure: one early draft run touched the test window.** Before the pre-test harness existed, one
  draft configuration (fixed lam, continuous book, no guard; harness/outputs/v2dev_base) was scored once
  on the test window. No parameter was set from it. The graft decisions in section 4 come from the
  pre-test folds, which showed the same kind-convention effect independently.
- **Equipment pooling** helps thin and new buckets (section 5) and is neutral on scored keys. Enhancements
  are not modelled yet.
- **Items with no sales.** They start from the book and the segment premium prior; those prices are rough
  (medAE about 35%), but their bands are wide accordingly.
- **Prints between 1x and 10x off are not dropped.** The fat-finger rule only removes prints more than 10x
  off. A single 5x or 0.2x print on a busy key still moves fair by 0.009 log10 (2%) in the median case,
  0.022 (5%) at the 90th percentile and at most 0.06 (15%) in the audit's 60 injections, and raises sigma
  by about 6% for hours (each print enters the variance clipped at 3 sigma). Three such prints in three
  consecutive scans look like a level break and move fair by about 8% (at most 23%). A single unflagged 5x
  print of one Cash/NX item moves every NX fair by about 0.008 (1.8%) through the shared index.
- **Very thin keys and fat fingers.** The fat-finger rule needs 3 earlier sales of the key. Before that,
  a 1-meso or 100x print is used (Huber-clipped). On keys with 1 earlier sale (priced mostly from the
  book) it moved fair by 0.024-0.034 (6-8%) for a 1-meso print and 0.013-0.018 for a 100x print in the
  audit. A key's very first sale initialises its level when it has no book.

## 8. Example plots

Each plot shows:
- sales as dots: filled = seen happening, open = sold on first sight
- quote readings as grey points
- B2 (orange step line, jumpy)
- fair_v2 (blue) with its +-1 sigma band

The last 30 h are shown, with the test window shaded. Re-make them with `$PY plot_examples.py`.

- `plots/ore_iron_ore.png`: Iron Ore (4010001). Flat market. B2 jumps with every scan; fair_v2 stays in
  the middle of the prints.
- `plots/nx_selective_5slot_coupon.png`: Selective 5-slot Coupon (5680001), Cash/NX. Fair climbs with the
  NX drift through the data gap overnight, with no lag when sales resume.
- `plots/scroll_hat_accuracy_intermediate.png`: Hat Accuracy Scroll: Intermediate (2040001). A genuine
  rise; fair_v2 follows it gradually (the weakness above).
- `plots/equip_work_gloves_bucket0.png`: Work Gloves, stat bucket '0' (1082000|0). A dense, noisy book.
  Fair is flat and the band covers the bulk of prints.

## 9. Files and runtime

| path | what |
|---|---|
| `fair_v2.py` | the model: `FairModel` (from_db / fit / prepare / predict / band / path), `owner_baseline`, fitted-constant helpers |
| `validate.py` | pre-test folds, scoring with the harness metric code, noise metrics, step probe |
| `plot_examples.py`, `plots/*.png` | the four example plots |
| `work/` | batch configs (`c*.json`), logs (`validate.jsonl`, `*.log`), tables (`pretest_table.csv`, `final_table.txt`, `noise_test.csv`, `probe_table.csv`, `thin_v2.csv`) |
| `harness/outputs/fair_v2/` | the harness summary, predictions and sale errors; `harness/outputs/v2abl_*` hold the ablations |

Runtime on this machine (loaded by other jobs):
- fit + prepare 0.9-3.8 s. That includes two passes over the pre-test data: the premium prior and the
  calibration.
- prepare alone only rebinds caches.
- predicting all 57,924 queries takes 1.9-5.3 s (all 1,187 keys on a 10-minute grid over the whole
  snapshot, 461,743 queries, take 1.7-2.7 s); per-item filters are built lazily on first use, about
  0.05 ms per query.
- causality audit 25-81 s.

No seller names appear anywhere. Nothing outside `research/fairprice/` was written, and nothing was
committed.

## 10. Adversarial audit and changelog

An independent audit (scripts and logs in `audit/`) re-ran everything, assuming bugs until shown
otherwise. All selection in it used pre-test data only (`audit/grid.py`: validate.py's two pre-test
folds plus `audit/robust_quick.py`, synthetic prints injected into the pre-test data); the test window
was scored once per fix, for reporting.

**What held up**
- **Causality.** 440 adversarial (key, t) points (`audit/causality.py`): 200 at and around quote removals
  (valid_until - 1 s, exactly at it, +1e-7 d, +1 s, +60 s), 75 right at and after quote additions, 75 at
  and after sale prints, 60 on and just after the 30-minute book/index clock, 30 random. Plus 120 Cash/NX
  and equipment-sibling points. Every one equals the prediction from `events.truncate(t)` exactly (max
  difference 0), before and after the fixes. Batch independence: 0 failures in 200 checks. The harness
  audit is 0/100.
- **Pre-test only.** `fit()` reads only `events.truncate(T_END - 0.5)` (no sale, quote or valid_until at
  or after the cutoff). validate.py's folds end at the cutoff, and rerunning the logged FINAL_defaults
  configuration reproduced its pre-test numbers exactly. The early test-window draft run is disclosed
  in section 7.
- **Reproduction.** Re-running the harness on the pre-audit module reproduced every number of
  harness/outputs/fair_v2 exactly (all metrics, difference 0).
- **Sigma** never collapses or explodes. Over all 1,187 keys on a 10-minute grid over the whole snapshot
  (461,743 queries), sigma lies between 0.056 and 0.35 log10 (p0.1 0.074, median 0.142, p99.9 0.29), and
  it is always finite where fair is. Its floor is structural (the segment prior keeps 20 of at most 140
  pseudo-counts), and with the clipped running mean it cannot exceed the root-mean-square of the key's
  actual sale residuals (plus the level variance, bounded by the guard ceiling).
- **Coverage.** Every key with at least one known sale is priced; keys without sales are priced when
  their item has book readings or priced sibling buckets (65% of their test sales). Equipment buckets at
  the snapshot end: '-' 96%, '+' 96%, '0' 84% priced. Thin keys: section 5.
- **Runtime.** All 1,187 keys on the whole-snapshot grid take 1.7-2.7 s; fit + prepare 0.9-3.8 s.
- **Extreme prints the fat-finger rule catches** (1 meso, 100x, on keys with at least 3 earlier sales):
  fair and sigma do not move (median and p90 change 0 over 60 injections each). The only exceptions are
  keys with fewer than 3 earlier sales, where the rule cannot fire yet (section 7).

**Bugs found and fixed in fair_v2.py**
1. **The regime-break guard had no ceiling.** When the guard's EW mean of standardised surprises crossed
   its alarm level, P_A jumped to m^2 S, which reached 0.07 at p90 and 0.17 at p99 of the 292 firings.
   That is more than a brand-new item's P0 = 0.04. The bounded-influence cap widens with sqrt(P_A), so
   the next sale could move the level by up to 0.11 log10. The EW mean of a busy key often sits near the
   alarm (7% of updates at more than 2 of its sd), and one clipped outlier adds 1.45 sd to it. So a single
   mistyped print could open the gate. On pre-test, one unflagged 5x print moved fair by up to 0.135
   (36%), a 1-meso print by up to 0.098 (25%), and three 5x prints by up to 0.31 (2x). **Fix:** boost
   ceiling `ad_pmax = 0.01`, i.e. at most a +-0.1 log10 (26%) level uncertainty, the size of the step
   probe; `ad_pmax = inf` restores the original. It was chosen on pre-test as the largest of
   {0.04, 0.02, 0.01, 0.005} whose worst single-print change was below 0.08 log10 (worst cases 0.135,
   0.119, 0.073, 0.046). Clipping the guard's z harder (`ad_zc` 2 or 1.5, new option, default 3 kept)
   did not bound the worst case, so it was not adopted.
2. **The Cash/NX index counted every sale as a vote.** The item filter treats one scan of a key as one
   reading (section 2, point 3), but the index did not. One scan with 10 copies of one NX item at a 5x
   price moved every other NX item's fair by 0.017 (4%), at most 0.033 (8%). **Fix:** `idx_vote =
   'cluster'`: one vote per key and scan (median, or mean if n <= 2), as in the item filter. The same scan
   now moves the other NX items by 0.008, the same as a single print. `'sale'` restores the original;
   `'key'` (one vote per key per tick as well) was tested and not kept (no robustness gain, more jumps on
   fold A).
3. **band() silently returned normal quantiles** for any p not in Z_LEVELS, the opposite of what its
   docstring promises (heavy tails). It now interpolates the empirical z quantiles linearly between the
   levels, and raises for p outside [0.01, 0.99].
4. **Documentation.** "No single sale scan can move fair by more than 1.9%" was not true. The cap widens
   while P_A + P_D > 9e-4, which happens for 32% of sale scans and 63% of book ticks on keys with at least
   10 sales; section 2 now gives the measured distribution.

**Effect of the fixes**

| | pre-audit | audited |
|---|---|---|
| pre-test meanAE fold B / A | 0.1168 / 0.1013 | 0.1172 / 0.1023 |
| pre-test IS80 fold B / A | 0.5788 / 0.5120 | 0.5801 / 0.5147 |
| pre-test jumps per key per 12 h, fold B / A | 0.014 / 0.120 | 0.005 / 0.040 |
| pre-test largest 10-min step, fold B / A | 0.030 / 0.052 | 0.021 / 0.027 |
| pre-test: one unflagged 1-meso print, change median / p90 / max | 0.010 / 0.023 / 0.098 | 0.011 / 0.023 / 0.043 |
| pre-test: one unflagged 5x print, max | 0.135 | 0.073 |
| pre-test: three 5x prints in 3 scans, median / max | 0.039 / 0.312 | 0.035 / 0.118 |
| test: same injections (audit/robust.py), one 5x print max; three-print burst max | 0.095; 0.29 | 0.059; 0.10 |
| test: one NX scan with 10 copies at 5x, other NX items, median / max | 0.017 / 0.033 | 0.008 / 0.017 |
| test meanAE (paired vs pre-audit) | 0.1092 | 0.1094 (+0.0002 [0.0000, 0.0005]) |
| test IS80 | 0.5437 | 0.5444 |
| test jumps per key per 12 h (keys ever jumping) | 0.054 (1.7%) | 0.008 (0.24%) |
| test largest 10-min step | 0.052 | 0.029 |
| test step probe: absorbed at 1 / 2 / 4 / 6 / 10 h | .16/.41/.72/.81/.95 | .15/.40/.70/.81/.95 |
| test empirical-z bands: below 10% / 90% / 2.5% / 97.5% line | 10.0 / 90.4 / 2.9 / 97.6 | 10.2 / 90.5 / 2.9 / 97.7 |
| causality: harness / adversarial | 0/100 / 0/440 | 0/100 / 0/560 |

**Changelog**
- 2026-10-10 (audit): `ad_pmax` (guard boost ceiling, default 0.01) and `ad_zc` (guard z clip, default
  3.0, unchanged behaviour) added; `idx_vote` (default 'cluster') added; band() interpolates and checks
  p. Fitted constants changed slightly (smult 0.888 -> 0.887, Use premium prior 0.118 -> 0.129; table in
  section 3 updated). Section 1, 2, 3, 5, 7 and 9 numbers updated. harness/outputs/fair_v2 re-scored
  (the pre-audit run is kept in harness/outputs/fair_v2_preaudit). Plots re-made. The pre-audit module
  is kept as audit/fair_v2_before_audit.py. The section 4 graft table and the test ablations were run on
  the pre-audit code and were not re-run.
