# fair_v3: a robust damped-trend smoother per item

`research/fairprice/fair_v3.py` is a simpler replacement for fair_v2. It is keyed by **item_id**:
equipment stats are merged, so every stat roll counts as the same item. Every sale enters at its
**recorded price**: there is no seen/SOFS adjustment and no seen-share term.

## 1. The formula

Units: log10 mesos per item; t in days. The state is (L level, s slope per day, sigma2, p ask premium),
taken after the last observation strictly before t.

```
forecast   f(t) = L + s0*dt + (s - s0)*g(dt),   g(dt) = (1 - phi^dt)/(-ln phi),   dt = t - t_last
sale scan  y = median price of the item's sales in that scan;  e = clip(y - f, +-c*sigma)
           L <- f + a*e;   s <- s0 + phi^dt*(s - s0) + beta*a*e
           a = max( min(alpha, max(a_lo, 1 - exp(-dt_scan/tau))), 1/(m+1) )      (m = scans so far)
           each sale: sigma2 <- sigma2 + w*(min(r^2, 4*sigma2) - sigma2),  r = price - f,  w = max(kappa, 1/(n0+n))
book tick  every 30 min: Q = 25th pct of the live book (all rooms; latest reading per listing; <= 6 h old)
           e = clip(Q - p - f, +-c*sigma);   L <- f + alpha_q*e;   s <- ... + beta*alpha_q*e;   p <- p + kappa_p*e
output     fair(t) = f(t) + d*exp(-dt/20 min)          (d = what is left of the last update's step: a short glide)
           sigma(t) = k*sqrt(sigma2*(1 + 1/n))          (n = sales seen; k = one calibration factor)
NX pool    s0 = 0, or for Cash/NX the median slope of the Cash/NX items with >= 20 sales (one shared number)
cold start the first observation sets L; s = s0; sigma2 and p start at their category priors
priors     sigma2 prior per category: squared residuals of each sale against the median of the item's previous
           20 sales (>= 10 known strictly before it); fitted, with p0, k and the band quantiles, only on data
           known before the fit cutoff
```

In words:
- Fair is an exponentially weighted level with a slowly moving, damped trend.
- Each scan's surprise is clipped at 1.25 sigma, so no single print can pull fair far.
- Scans that follow each other quickly count less, so fair does not depend on how often the scraper looks.
- The book nudges the level a little, and it teaches the item's ask premium.
- For Cash/NX items, the trend rests at the market-wide NX trend instead of at 0. Each NX item can still run
  faster or slower than the market.

```python
import sys; sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice')
from fair_v3 import FairModel
m = FairModel.from_db()                    # item-keyed events (read-only), fitted on data before T_END - 0.5
m = FairModel.from_db(t_fit=t0)            # a backtest that buys from t0: every constant from data before t0
m.fit_info['t_cutoff']                     # the cutoff the constants were fitted on (check it <= the first decision)
fair, sigma = m.predict('5680001', times)  # times: julian days; a bucketed key '1082000|0' maps to '1082000'
lo = m.band('5680001', times, 0.10)        # 10 % quantile of where a sale prints (empirical tails)
s = m.slope('5680001', times)              # trend, log10/day (10**s - 1 = growth per day)
path = m.path('5680001')                   # DataFrame for plotting
```

Harness, item-keyed (queries, outputs and caches live in `work_v3/`):
`$PY work_v3/common.py fair_v3`. Pre-test folds: `$PY work_v3/validate_v3.py '{...}'`. The harness on its own
stat-bucket keys works too (`harness/evaluate.py --module fair_v3.py --cls FairModel`): a bucketed key is
predicted by its item. Tests: `$PY harness/test_fairprice.py`.

**Complexity.**
- fair_v2: 778 lines, about 45 parameters, two coupled filters (item Kalman filter and NX index) plus
  hedonic buckets and a regime guard.
- fair_v3: 487 lines, including the loader, book, calibration and the parameter checks. It has 12 tuned numbers (alpha,
  alpha_q, beta, phi, c, kappa, clip, n0, kappa_p, glide, tau, a_lo) plus the book constants kept from v2
  (25th pct, 6 h, >= 3 readings).
- Removed from fair_v2: the Kalman covariances, the NX index filter, the regime guard, the kind
  adjustment, the seen-share term, the hedonic buckets and the bounded-influence caps.

## 2. Result in one paragraph

Re-scored on 2026-10-10 after the code review fixes (section 10), on the current snapshot (research.db, test
window [T_END - 0.5, T_END], T_END = 2461324.480729). All models were scored on the same item-keyed universe:
- 22,498 test sales over 416 items, and a 10-minute grid over 427 items (59,539 queries)
- equipment included, merged by item_id
- the same exclusions as the harness (Pet, rechargeables 207/233, equipment without readable stats or
  scrolled; the double-counted sales found by content)

Against B2 and fair_v2:
- **Accuracy.** fair_v3 ties B2 and beats fair_v2 and B1: meanAE 0.1116, against 0.1116 for B2 (paired
  +0.0000 [-0.0006, +0.0006]), 0.1128 for fair_v2 (-0.0011 [-0.0018, -0.0006]) and 0.1128 for B1 (-0.0012
  [-0.0018, -0.0005]). (On the earlier 12:20 snapshot it was -0.0009 [-0.0017, -0.0001] vs B2.)
- **Calibration.** It is the best calibrated with fair_v2: IS80 0.569 (B2 0.591, paired -0.021; fair_v2 0.569)
  and PIT max deviation 1.7 pp (B2 4.7, fair_v2 3.0). Bias is -0.003.
- **Smoothness.** It is **less smooth than fair_v2, though still far smoother than B2**:
  - jumps over 5%: 0.014 per item per 12 h (fair_v2 0.002, B2 5.0)
  - total variation: 0.14 (fair_v2 0.07, B2 0.33)
  - grid step p99: 0.011 (fair_v2 0.007, B2 0.052)
  - sigma jumps: 0.014 (fair_v2 0)
- **Speed on real moves** (probes, not re-run on this snapshot): it followed a genuine +26% shift about 3x
  faster than fair_v2 (t50 1.2 h vs 2.5 h; t90 2.8 h vs 8.7 h) and a +30%/12 h ramp with a 0.013 log10 lag vs
  0.039.

Other checks:
- Causality audit 0/100, and 0/5 when the audited copy is also refitted on the truncated events (section 6).
- Fit + prepare 2-3 s; predicting all 59,539 queries 1.6 s.

## 3. Hyperparameters and fitted constants

Chosen on the pre-test folds only, in `work_v3/validate_v3.py`:
- Fold B fits before Tc - 0.5 and scores [Tc - 0.5, Tc). Fold A fits before Tc - 1 and scores
  [Tc - 1, Tc - 0.5). Tc = test start.
- Scoring uses the harness metric code plus step and ramp probes on 12 busy non-NX items.
- 234 fold runs are logged in `work_v3/validate_v3.jsonl`, with grids `g1`-`g7` (`.json` configs,
  `.out` results).

| parameter | value | what the pre-test folds showed |
|---|---|---|
| alpha (sale-scan weight) | 0.08 | accuracy improves up to about 0.12, but jumps grow fast; 0.08 with c = 1.25 is the knee |
| tau, a_lo (time weight) | 0.5 h, 0.03 | free on accuracy (0.1115 vs 0.1114); jumps 0.048 -> 0.019; see the disclosure in 8 |
| alpha_q (book weight) | 0.03 | 0 is worse by 0.0015; 0.01-0.06 are flat |
| kappa_p (premium rate) | 0.03 | 0.01-0.1 are flat |
| beta (slope gain, /day) | 1.0 | beta = 0 is worse by 0.011 [0.008, 0.014] (B) and 0.003 [0.001, 0.005] (A); 1.5-3 adds NX speed but also noise |
| phi (slope kept per day) | 0.9 | 0.5 is worse by 0.0015 [0.0009, 0.0021] on B and neutral on A |
| c (clip, sigma) | 1.25 | 1.0: smoother, +0.0005; 1.5: +0.0005 better but twice the jumps |
| glide | 20 min | without it: -0.001 meanAE but 10-40x the jumps (0.39-0.86 per item per 12 h) |
| kappa, clip, n0 (sigma2) | 0.01, 4 sigma2, 30 | with 0.03 / 9 / 10: same accuracy, sigma jumps 0.5-0.8 instead of 0 |
| NX pool | on | without it: worse by 0.0030 [0.0022, 0.0040] (B) and +0.0004 (A); NX lag doubles |
| per-category alpha / beta | not used | at most 0.0004, within noise: dropped (the code accepts {category: value}) |
| a gap-dependent catch-up weight | not used | at most 0.0008 better, but noisier (1 h moves 1.3-2.3 vs 1.0): dropped |

Fitted on pre-test data in `fit()`:

| constant (fitted on data before T_END - 0.5, current snapshot) | value |
|---|---|
| sigma2 prior per category, as sd (previous-20-sale median reference) | NX 0.114, Etc 0.172, Use 0.157, Equip 0.140, Setup 0.137 (all-history median reference, before 3.2: NX 0.133, Use 0.167, Setup 0.143) |
| ask-premium prior p0 | NX 0.089, Etc 0.060, Use 0.133, Equip 0.007, Setup 0.065 |
| calibration k (80% of last pre-test day's sales within +-1.28 sigma) | 0.982 (n = 18,713; 0.958 with the old prior) |
| band quantiles zq (z = (price - fair)/sigma) | 1%: -3.19, 2.5%: -2.39, 5%: -1.86, 10%: -1.35, 50%: +0.03, 90%: +1.22, 95%: +1.61, 97.5%: +2.01, 99%: +2.61 |

The prior's reference (code review 3.2) was checked on the pre-test folds of the current snapshot
(`work_v3/validate_v3.jsonl`, names `s0_median` / `s0_prev20`): meanAE paired prev20 - median +0.00000
[-0.00001, +0.00002] (fold B) and +0.00001 [-0.00008, +0.00015] (fold A); IS80 0.5535 vs 0.5534 (B) and 0.5203
vs 0.5192 (A); coverage +-1 sigma 66.5 vs 66.6 / 70.7 vs 70.5. Neutral within noise. It was kept because the
fitted prior and k no longer depend on how long the snapshot is: fitted at T_END - 1.0 / - 0.5, the NX prior
sd is 0.097 / 0.114 and k 0.976 / 0.982 (all-history median: 0.097 / 0.133 and 0.983 / 0.958).

Pre-test summary of the selection, paired vs fair_v2 on the same item keys:
- fold B: +0.0005 [-0.0012, +0.0021]
- fold A: +0.0015 [+0.0005, +0.0024]
- vs B2: +0.0004 / -0.0005

So on pre-test fair_v3 tied fair_v2. On test it is better; the test window has 2-7x more scans per item.
Source: `work_v3/pretest_ablations.csv`.

## 4. Comparison on the test window (same item keys for every model)

Sources:
- `work_v3/final_table.csv` and `work_v3/outputs/*/summary.md` (each records its window and snapshot)
- harness metric code; item-keyed queries in `work_v3/cache/queries_item.pkl`
- current snapshot, re-scored 2026-10-10 after the code review fixes (section 10); the paired differences
  below are on exactly the same 22,498 sales for every model

| metric | B0 owner | B2 spec | fair_v2 | **fair_v3** | fair_v3, pure pre-test selection (no time weight) |
|---|---|---|---|---|---|
| medAE % all / seen / SOFS | 27.0 / 27.9 / 26.1 | 18.5 / 17.3 / 19.9 | 19.8 / 20.4 / 19.1 | **18.8 / 18.5 / 19.3** | 18.9 / 18.4 / 19.4 |
| meanAE | 0.1524 | 0.1116 | 0.1128 | **0.1116** | 0.1116 |
| paired vs B2 [95% CI] | +0.041 [0.015, 0.083] | - | +0.0012 [+0.0003, +0.0021] | **+0.0000 [-0.0006, +0.0006]** | -0.0000 [-0.0006, +0.0006] |
| paired vs fair_v2 | +0.040 | -0.0012 [-0.0021, -0.0003] | - | **-0.0011 [-0.0018, -0.0006]** | -0.0012 [-0.0018, -0.0006] |
| paired vs B1 (median of 20) | +0.040 | -0.0012 [-0.0017, -0.0006] | -0.0000 [-0.0009, +0.0010] | **-0.0012 [-0.0018, -0.0005]** | -0.0012 [-0.0018, -0.0006] |
| bias (mean e) all / seen / SOFS | -0.026 / +0.002 / -0.058 | -0.014 / +0.029 / -0.062 | +0.009 / +0.050 / -0.036 | **-0.003 / +0.038 / -0.048** | -0.004 / +0.037 / -0.049 |
| cov +-1 / +-2 sigma | 73.2 / 94.3 | 73.7 / 93.2 | 70.2 / 92.6 | **69.9 / 91.6** | 70.0 / 91.6 |
| IS80 (paired vs B2) | 0.969 | 0.591 | 0.569 (-0.021) | **0.569 (-0.022)** | 0.569 (-0.021) |
| PIT max deviation (pp) | 6.1 | 4.7 | 3.0 | **1.7** | 1.7 |
| median sigma | 0.130 | 0.138 | 0.127 | **0.126** | 0.126 |
| medAE % Etc / Use / NX / Equip | 26.1 / 38.1 / 27.0 / 23.3 | 24.0 / 19.9 / 9.6 / 21.6 | 23.9 / 24.3 / 11.3 / 21.9 | **23.4 / 22.8 / 10.1 / 22.1** | 23.3 / 22.6 / 9.9 / 22.1 |
| grid step p95 / p99 | 0.006 / 0.016 | 0.026 / 0.052 | 0.003 / 0.007 | **0.007 / 0.011** | 0.008 / 0.013 |
| total variation per item per 12 h | 0.069 | 0.328 | 0.069 | **0.140** | 0.143 |
| jumps > 5% per item per 12 h (items ever jumping) | 0.47 (24%) | 4.97 (85%) | 0.002 (0.2%) | **0.014 (1.4%)** | 0.070 (3.5%) |
| largest 10-min step | 0.219 | 0.167 | 0.022 | **0.026** | 0.038 |
| sigma jumps per item per 12 h | 0.39 | 0.57 | 0 | **0.014** | 0.014 |
| one new sale: mean change / share > 5% | 0.0015 / 0.6% | 0.0046 / 6.4% | 0.00001 / 0 | **0.00001 / 0** | 0.00002 / 0 |
| Cash/NX mean error by 3 h block | +.109 +.085 +.080 +.096 | -.003 -.030 -.027 -.020 | +.039 -.006 -.004 +.001 | **+.014 -.025 -.026 -.016** | +.013 -.026 -.025 -.016 |
| causality audit failures (plain / refitted copy) | 0/100, 0/5 | 0/100, 0/5 | 5/100, 5/5 | **0/100, 0/5** | 0/100, 0/5 |
| predict all queries (s) | 0.5 | 8.9 | 2.8 | **1.6** | 2.1 |

fair_v2's 5 audit failures are all refitted copies (max 0.0016 log10): fair_v2's fit() uses every event it is
handed, so a copy refitted on events that reach past T_CUTOFF gets other constants. Its scores above are not
affected (the harness fits it on events truncated at T_CUTOFF), but it would leak if a backtest fitted it on
longer events. fair_v3 truncates inside fit().

By segment, fair_v3 vs B2 (paired): Etc -0.0003 [-0.0014, +0.0008], Use +0.0006 [-0.0008, +0.0023], NX
-0.0003 [-0.0011, +0.0003], Equip +0.0005 [-0.0004, +0.0015]. None is significant.

On the harness's own stat-bucket keys (`harness/outputs/fair_v3`, 22,013 test sales; a bucket is predicted by
its item): meanAE 0.111, 0 missing predictions (4,986 missing before fix 1.9), paired vs B1 -0.0001 [-0.0009,
+0.0007], vs B2 +0.0011 [+0.0003, +0.0019]. The difference is equipment: B2 prices each stat bucket on its own
(Equip meanAE 0.110 vs fair_v3's 0.116 there), while fair_v3 merges an item's stat rolls by design.

**Probes in the test window** (report only; from the 2026-10-10 12:20 snapshot, not re-run after the review
fixes). They use the smoothness judge's perturbations from
`judge/probe.py`, applied at test start + 2 h on busy non-NX items, plus a ramp. The raw results are in
`work_v3/probe_v3.csv` and `probe_v3_raw.csv`.

| probe | B2 | fair_v2 | **fair_v3** |
|---|---|---|---|
| step +26%: share absorbed at 1 / 2 / 4 / 6 / 10 h | .68 / .86 / 1 / 1 / 1 | .16 / .42 / .70 / .81 / .95 | **.49 / .78 / 1.00 / 1.07 / 1.05** |
| step t50 / t90 | 0.8 / 2.2 h | 2.5 / 8.7 h | **1.2 / 2.8 h** |
| ramp +30% over 12 h: share at 1 / 2 / 4 / 6 / 10 h | .39 / .50 / .82 / .64 / .91 | .04 / .12 / .29 / .31 / .59 | **.20 / .41 / .65 / .57 / .86** |
| ramp lag at 10 h (log10) | 0.009 | 0.039 | **0.013** |
| one 2x sale: peak change (median item) | 0.0050 | 0.0024 | **0.0041** |
| cheap shop (5 asks at -37%): peak change | 0.0084 | 0.0008 | **0.0008** |

**Test-window ablations of fair_v3** (report only; each row removes one piece; current snapshot):

| variant | meanAE | paired vs fair_v3 | jumps12 | NX blocks |
|---|---|---|---|---|
| fair_v3 | 0.1116 | - | 0.014 | +.014 -.025 -.026 -.016 |
| no trend (beta = 0) | 0.1132 | +0.0015 [+0.0010, +0.0022] | 0.014 | +.048 +.013 +.011 +.017 |
| no book | 0.1123 | +0.0007 [+0.0005, +0.0010] | 0.022 | +.016 -.027 -.028 -.019 |
| no NX pool | 0.1116 | +0.0000 [-0.0002, +0.0002] | 0.014 | +.027 -.011 -.014 -.006 |
| no glide | 0.1113 | -0.0003 [-0.0004, -0.0002] | 1.16 | +.013 -.023 -.024 -.015 |
| sigma2 prior vs the all-history median (before 3.2) | 0.1116 | +0.0000 [-0.0000, +0.0000] | 0.016 | +.015 -.025 -.025 -.016 |

What the table shows:
- **The trend term is the main gain, and the book is next.** On test the NX pool adds nothing to meanAE
  (+0.0000), though it moves the NX block errors; on pre-test fold B it was worth 0.003.
- **The glide costs about 0.0003 meanAE and removes 99% of the jumps.**
- **The sigma2 prior's reference does not move accuracy**; with the old one IS80 is 0.570 vs 0.569.

## 5. Cash/NX differentiation: the 15 most liquid NX items at T_END

(From the 2026-10-10 12:20 snapshot; not re-run after the review fixes.)

Slopes are in % per day. "Pooled" is the shared NX slope s0. "Prints 24 h" is a robust (Theil-Sen)
trend of the item's own sales over its last 24 h, shown as a sanity check. Source:
`work_v3/nx_slopes_T_END.csv`.

| item | sales | fair (mesos) | fitted slope | pooled | item deviation | prints 24 h |
|---|---|---|---|---|---|---|
| Selective 5-slot Coupon | 1330 | 20,496 | +67 | +47 | +20 | +44 |
| Kitty Chat Ring | 317 | 10,488 | +69 | +47 | +22 | +53 |
| Gold Kitty Slippers | 276 | 11,119 | +62 | +47 | +14 | +43 |
| Ripped Jeans | 253 | 9,643 | +51 | +47 | +4 | +26 |
| Orange Hooded Shirt | 240 | 10,564 | +71 | +47 | +24 | +37 |
| Blue Watch | 218 | 10,918 | +69 | +47 | +22 | +45 |
| Cat Hat | 210 | 9,880 | +89 | +47 | +42 | +111 |
| Rainbow Knit | 206 | 8,418 | +67 | +47 | +20 | +66 |
| Blue Bucket Hat | 203 | 8,844 | +70 | +47 | +23 | +54 |
| White Ribboned Sailor Dress | 197 | 9,880 | +50 | +47 | +3 | +16 |
| Tourist T | 197 | 8,776 | +88 | +47 | +40 | +71 |
| Lined Hip-Hop Pants | 197 | 9,077 | +68 | +47 | +21 | +44 |
| Patissier Uniform | 192 | 7,912 | +83 | +47 | +36 | +62 |
| Purple Dorothy Dress | 187 | 8,462 | +83 | +47 | +36 | +75 |
| White Jeans | 181 | 8,829 | +81 | +47 | +33 | +52 |

What the table shows:
- **The items differentiate.** Item deviations run from +3 (Sailor Dress, Ripped Jeans) to +42%/day
  (Cat Hat). Their order broadly follows the items' own 24 h print trends.
- **None of the 15 is falling at T_END.** Among all 75 eligible NX items, none has a negative fitted slope
  at T_END either.
- **The fitted slopes run above the 24 h print trends.** Fair sat about 7% above NX prints in the last 3 h
  (block error -0.030). That momentum overshoot is the same effect the step probe shows (1.07 at 6 h).
- **Slopes for non-NX items, at T_END:**
  - median |slope| is 10%/day (Etc, Equip) and 21%/day (Use)
  - the 90th percentile is 27-54%/day
  - 68-70% of Etc and Equip items are falling
- **Within a scan gap these slopes barely move fair.** 10%/day is 0.4% per hour.
- **The slope changes slowly.** The median hourly change is 0.009 log10/day.

## 6. Causality, data hygiene, runtime

- **Causality audit:** 0/100 (max difference 0) for fair_v3. Since the code review, 5 of the 100 audited
  copies (spread over the window, the latest included) are also refitted: fit(events.truncate(t), T_CUTOFF),
  so constants fitted on data after the cutoff would show up too. fair_v3: 0/5. fair_v2: 5/5 (see section 4).
  The audit also refuses a model whose fit_info['t_cutoff'] lies after its first query time.
- **Constants and the backtest.** fit() fits every constant (sigma2 / premium priors, k, band quantiles) only
  on events known strictly before its cutoff, truncating longer events itself, and records the cutoff in
  fit_info['t_cutoff'] (and the last sale it saw in t_data_max). A backtest deciding from t0 must use
  from_db(t_fit=t0); the default T_END - 0.5 is the harness's cutoff. refit_copy(events) gives the refitted
  copy for a backtest's own causality check.
- **No adjustment of prices.** Every sale enters at its recorded log10 price per item. Clipping a
  surprise at 1.25 sigma only limits how far one scan can move fair.
- **Fat-finger sales are skipped.** These are sales more than 10x off the running median of the item's
  earlier sales, with at least 3 earlier sales, recomputed per item_id. Of 76 flagged in total, 32 are
  pre-test and 44 in the test window. 40 of the 22,498 scored test sales are flagged; they are still
  scored, as in the harness.
- **Double-counted sales** (one shop listing compared twice after a misread seller name) are found by
  content (mm_paths.duplicate_sales), not by a hardcoded id list: sale ids are renumbered between
  snapshots. In the current snapshot they are 26087/26088 (Bronze Ore x10 @309, Topaz Ore x2 @349); the old
  id list dropped two genuine first-sight equipment sales instead and kept the duplicate.
- **Caches.** Every harness and work_v3 cache is stamped with the snapshot's fingerprint and rebuilt when it
  differs; the events and queries are checked to end at T_END and lie in the window.
- **Runtime.** Fit (premium-prior pass + calibration) and prepare take 2-3 s. Prediction is 1.6 s for
  59,539 queries, lazy per item. The NX pool runs every NX item once, on the first NX query. The audit takes
  35-45 s (item keys) and about 2 min on the harness's bucketed keys (each truncated copy is re-keyed).
- **Privacy.** No seller names appear anywhere. Nothing outside `research/fairprice/` was written, and
  nothing was committed.

## 7. Plots (`plots_v3/`, made with `$PY work_v3/plot_v3.py`)

Each plot covers the last 30 h, with the test window shaded. It shows sales (filled = seen happening,
open = sold on first sight), fair_v2 (orange, dashed) and fair_v3 (blue), each with its 10-90% sale
band.

- `nx_selective_5slot_coupon.png`: Selective 5-slot Coupon (5680001). Both models follow the NX rise.
  fair_v3 is slightly ahead of fair_v2 through the test, and its band is narrower where prints are tight.
- `scroll_hat_accuracy_intermediate.png`: Hat Accuracy Scroll: Intermediate (2040001), a genuine rise.
  fair_v3 follows the prints up, ending near 8,300 against fair_v2's 7,100; fair_v2 lags.
- `equip_work_gloves_all_stats.png`: Work Gloves (1082000), all stat rolls as one item. This is a flat,
  noisy market; both models stay in the middle of the prints.

## 8. Weaknesses, caveats and the owner's decisions

- **Smoothness is the price of the simplicity.** fair_v3 has 5x fair_v2's (very low) jump rate and
  nearly 2x its total variation. Part of the total variation is the trend itself: NX items moving +50-90%
  per day must move. Two knobs exist, neither re-tuned on the test:
  - **The glide (`tau_out_h`).** 0.5 h cost +0.0002 on pre-test.
  - **`beta` 0.5.** It halves the slope noise of flat items for about +0.002 on pre-test.
- **Momentum overshoot.** After a genuine step, fair overshoots by about 5-7% of the step for several
  hours. At the end of the NX rise it ran about 7% above prints. Damping toward the NX pool keeps NX
  trends alive, and that is the cost.
- **Seen vs SOFS.** With no kind adjustment, fair sits between the two kinds of print: seen sales +0.045
  above, SOFS -0.038 below. The mix the scraper produces moves fair; that is the owner's chosen
  convention.
- **Disclosure.**
  - (a) One untuned smoke configuration was scored on the test window once, before any tuning
    (`work_v3/outputs/v3_smoke_untuned`). Nothing was set from it.
  - (b) The time-based scan weight (`tau_h`, `a_lo`) was added **after** the test smoothness was seen.
    The test showed scan-rate-driven noise in Etc items, whose items have 2-7x more scans per 12 h in the
    test window than pre-test. Its values were chosen on the pre-test folds, where it cost nothing.
  - The strictly pre-test selection is the last column of the table: same accuracy, 0.12 jumps per
    item per 12 h. Turn the time weight off with `FairModel(tau_h=0)`.
- **Thin validation.** The pre-test folds have about 3-16k scored sales each, and the test is one 12 h
  window. Differences under about 0.001 meanAE are within noise. On the current snapshot fair_v3 and B2 tie
  on accuracy; fair_v3's case rests on calibration (IS80, PIT), smoothness and NX tracking.
- **The equipment universe is the harness's.** The 60 equipment sales without readable stats or scrolled
  remain excluded, so the comparison is like-for-like. Including them is one filter in `harness/data.py`.

## 9. Files

| path | what |
|---|---|
| `fair_v3.py` | the model: `FairModel` (from_db / fit / prepare / predict / band / path / slope), `item_events` |
| `work_v3/common.py` | harness on item-keyed events (queries, outputs, `--compare`; caches stamped) |
| `work_v3/validate_v3.py`, `batch_v3.py`, `g1-g7.{json,out}`, `validate_v3.jsonl` | pre-test folds and tuning runs |
| `harness/folds.py` | the fold / scoring / probe / paired code shared by `validate_v3.py` and `validate.py` (fair_v2) |
| `harness/test_fairprice.py` | tests for the code review fixes (`$PY harness/test_fairprice.py`, about 1 min) |
| `work_v3/ablate_pretest.py`, `pretest_ablations.csv` | paired pre-test evidence per piece |
| `work_v3/outputs/*/summary.md`, `final_table.csv`, `outputs/comparison.md` | test-window scores (B0, B1, B2, fair_v2, fair_v3, ablations) |
| `work_v3/probe_v3.py`, `probe_v3.csv` | step / ramp / 2x-sale / cheap-shop probes |
| `work_v3/nx_slopes_T_END.csv` | the NX differentiation table |
| `work_v3/plot_v3.py`, `plots_v3/*.png` | the three plots |

## 10. Changelog

**2026-10-10, code review fixes** (research/CODE_REVIEW.md; item numbers of `code_review_items.json`). The
tables above were re-scored after these.

- **1.6 / item 6: no look-ahead in the fitted constants.** fit(events, t_cutoff) now fits every constant on
  events known strictly before t_cutoff only (it truncates longer events itself) and records
  fit_info['t_cutoff'] and t_data_max; from_db(t_fit=t0) is the way a backtest deciding from t0 loads fair_v3.
  At t_fit = T_END - 1.0 the constants differ from the default T_END - 0.5 (k 0.976 vs 0.982, NX prior sd 0.097
  vs 0.114), so the backtest must pass its own window start (engine.fair_model, owned by the engine group).
  The harness's causality audit now also refits 5 audited copies on the truncated events: a fit that uses
  data after its cutoff fails it (tested), fair_v3 passes 0/5. refit_copy(events) is the same check for
  run.py's check_fair.
- **1.7 / item 7: double-counted sales by content.** harness/data.py drops mm_paths.duplicate_sales(expect=2)
  instead of the ids {46676, 46677}. Current snapshot: before, 26087/26088 (the real duplicate) stayed and
  46676/46677 (a Battle Shield @15,999 and a Brown Doroness Robe @7,999, genuine) were dropped; after, the
  reverse. Every other sale, quote and key is identical. research_s1.db: the rebuilt events and queries are
  identical to the old s1 caches (still 46676/46677 there).
- **1.8 / item 8: comparisons on one window.** harness outputs are per snapshot (outputs_<MM_TAG>, under
  MM_WORK when set); every summary records T_START, T_END and the snapshot; a baseline is paired only when it
  was scored on the same window and exactly the same test sales (else skipped and said so); --compare and
  --rescore leave out runs from another window. The stored fair_v3_s2 comparison ("vs B1 +0.0030, no better")
  paired runs from different windows; re-scored on one window, fair_v3 vs B1 is -0.0001 [-0.0009, +0.0007] on
  the bucketed keys and -0.0012 [-0.0018, -0.0005] on the item keys.
- **1.9 / item 9: equipment on the harness's bucketed keys.** fit() and prepare() re-key bucketed events by
  item (item_events, which now keeps t_known_max). Before: 4,986 of 22,014 test sales (every Equip one) had no
  prediction and k was 0.946; after: 0 missing and k 0.958 / 0.982, the same as on item keys.
- **2.3 / item 15: caches know their snapshot.** events.pkl, queries.pkl, work_v3/cache/events_item.pkl,
  queries_item.pkl and the validate_v3 reference pickles carry a <cache>.stamp.json with
  mm_paths.fingerprint(...) plus the cache's version (for queries also which events they came from) and are
  rebuilt when it differs. load_events / evaluate.run / common.run assert that the events end at T_END and
  the queries lie in [T_START - 1 s, T_END]; data._build asserts every quote_events reading is a listing of the
  snapshot and that the readings end at T_END. The old work_v3 cache (an earlier snapshot) was rebuilt.
- **2.11 FP-9 / item 23.** fit() resets zq and k (a refit kept the old band quantiles); __init__ rejects phi
  outside (0, 1) (phi = 1 divided by zero) and a {category: value} parameter that misses a group without
  'default'.
- **3.2 / item 26: sigma2 prior against a local reference** (previous-20-sale median, s0_ref='prev20'; the old
  one is s0_ref='median'). Pre-test folds: neutral (section 3). Test: +0.0000 meanAE, IS80 0.569 vs 0.570.
- **4.3 / item 30: one fold implementation.** harness/folds.py holds the folds, fold queries, scoring, noise
  metrics, step / ramp probes and the paired bootstrap; validate.py and validate_v3.py import it. On the same
  events the refactored scripts give identical scored sales and metrics (validate_v3 with the old prior;
  validate.py with fair_v2), plus the fields one of them lacked (nx_bias, bias_<segment>). Both probe copies now
  get the fold's t_known_max (validate.py left it unset on the shifted copy; fair_v2's probe numbers did not
  change).
