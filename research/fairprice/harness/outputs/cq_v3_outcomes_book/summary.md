# cq_v3_outcomes_book

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 12.4 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.078 | 19.7 | 0.110 | 28.9 | 0.012 | 0.022 | 0.052 | 69.7 | 93.0 | 3.393 | 9.488 | 10.7 | 0.543 | 0.129 |
| seen | 9044 | 0.083 | 21.0 | 0.114 | 30.2 | 0.070 | 0.060 | 0.054 | 69.1 | 93.8 | 7.315 | 2.919 | 17.3 | 0.544 | 0.131 |
| sofs | 14902 | 0.075 | 18.9 | 0.108 | 28.1 | -0.023 | -5.08e-03 | 0.050 | 70.2 | 92.6 | 3.475 | 13.5 | 6.630 | 0.542 | 0.126 |
| Etc | 8634 | 0.093 | 24.0 | 0.132 | 35.4 | 9.92e-03 | 0.022 | 0.079 | 69.6 | 92.6 | 3.062 | 9.972 | 11.7 | 0.658 | 0.143 |
| Use | 3743 | 0.093 | 23.8 | 0.125 | 33.4 | 0.026 | 0.038 | 0.061 | 70.3 | 93.9 | 4.908 | 7.534 | 10.8 | 0.618 | 0.140 |
| Cash/NX | 6763 | 0.058 | 14.2 | 0.076 | 19.2 | 9.82e-03 | 0.021 | 0.012 | 70.1 | 93.7 | 4.668 | 9.493 | 8.901 | 0.357 | 0.093 |
| Equip | 4805 | 0.076 | 19.3 | 0.108 | 28.2 | 8.96e-03 | 0.015 | 0.051 | 69.1 | 92.0 | 3.424 | 10.1 | 11.2 | 0.538 | 0.127 |
| Setup | 1 | 0.024 | 5.604 | 0.024 | 5.604 | 0.024 | 0.024 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.319 | 0.124 |
| no_fat_finger | 23908 | 0.078 | 19.7 | 0.107 | 28.1 | 0.013 | 0.022 | 0.050 | 69.8 | 93.2 | 3.383 | 9.394 | 10.6 | 0.516 | 0.128 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.038 | -0.076 | -0.012 | 64.2 | 0.254 |
| B1_median20 | 23946 | 394 | 1.13e-03 | 3.02e-05 | 2.19e-03 | 50.8 | 0.000 |
| B2_spec_blend | 23946 | 394 | 1.21e-03 | 2.56e-05 | 2.42e-03 | 44.2 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 9.50e-04 | 8.46e-03 | 0.014 | 0.143 | 0.145 | 0.158 | 0.000 | 12.3 | 0.241 | 0.059 | 1092000|+ | 7 |
| Cash/NX | 75 | - | - | 8.64e-03 | - | 0.199 | - | 0.338 | - | - | - | - | - | - |
| Equip | 210 | - | - | 8.36e-03 | - | 0.117 | - | 0.129 | - | - | - | - | - | - |
| Etc | 63 | - | - | 8.56e-03 | - | 0.173 | - | 0.048 | - | - | - | - | - | - |
| Setup | 1 | - | - | 3.51e-03 | - | 0.066 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 8.10e-03 | - | 0.143 | - | 0.151 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 7.05e-05 | 2.59e-03 | 4.90e-03 | 0.027 | 0.037 | 0.000 | 0.000 | 0.000 | 0.013 | 2040001 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 1.84e-03 | 6.26e-03 | 2.66e-03 | 0.000 | 0.250 | 9.76e-04 | 2.10e-03 |
| quote_add_only | 2000 | 41345 | 1.01e-05 | 2.05e-04 | 1.05e-04 | 0.000 | 0.050 | 3.44e-07 | 1.11e-05 |
| quote_remove_only | 2000 | 23691 | 0.000 | 3.66e-06 | 1.56e-06 | 0.000 | 82.3 | 1.40e-07 | 4.68e-07 |
| sale_with_removal | 2000 | 7075 | 1.74e-03 | 5.69e-03 | 2.50e-03 | 0.050 | 0.050 | 8.79e-04 | 1.96e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -7.70e-03 | 8.62e-04 | 0.080 |
| Cash/NX block1 (h 3-6) | 1663 | 0.027 | 0.038 | 0.079 |
| Cash/NX block2 (h 6-9) | 823 | 0.035 | 0.035 | 0.069 |
| Cash/NX block3 (h 9-12) | 1570 | 8.27e-03 | 0.019 | 0.069 |
| non-NX block0 (h 0-3) | 5796 | -8.36e-03 | 7.57e-04 | 0.121 |
| non-NX block1 (h 3-6) | 4284 | 0.015 | 0.026 | 0.123 |
| non-NX block2 (h 6-9) | 1797 | 0.067 | 0.058 | 0.134 |
| non-NX block3 (h 9-12) | 5306 | 0.017 | 0.027 | 0.124 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 102.1 |
