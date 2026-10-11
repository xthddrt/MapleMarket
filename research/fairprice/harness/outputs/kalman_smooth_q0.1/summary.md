# kalman_smooth_q0.1

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 19.6 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.075 | 18.8 | 0.110 | 28.9 | -0.025 | -8.44e-03 | 0.059 | 71.9 | 93.2 | 4.333 | 13.0 | 5.667 | 0.559 | 0.141 |
| seen | 9044 | 0.071 | 17.9 | 0.102 | 26.6 | 0.034 | 0.030 | 0.046 | 76.6 | 95.9 | 5.754 | 4.246 | 9.631 | 0.511 | 0.151 |
| sofs | 14902 | 0.077 | 19.4 | 0.115 | 30.4 | -0.061 | -0.038 | 0.067 | 69.1 | 91.6 | 8.306 | 18.3 | 3.261 | 0.588 | 0.136 |
| Etc | 8634 | 0.095 | 24.4 | 0.134 | 36.1 | -0.032 | -0.017 | 0.091 | 74.1 | 94.6 | 4.719 | 11.3 | 5.281 | 0.678 | 0.170 |
| Use | 3743 | 0.089 | 22.8 | 0.125 | 33.3 | -0.022 | -2.55e-03 | 0.070 | 73.7 | 94.1 | 4.764 | 12.0 | 5.236 | 0.643 | 0.144 |
| Cash/NX | 6763 | 0.053 | 12.9 | 0.073 | 18.4 | -0.016 | -2.84e-03 | 0.016 | 68.8 | 91.2 | 5.629 | 15.6 | 6.122 | 0.371 | 0.084 |
| Equip | 4805 | 0.080 | 20.2 | 0.109 | 28.6 | -0.027 | -0.016 | 0.055 | 71.1 | 92.8 | 3.944 | 13.2 | 6.056 | 0.544 | 0.132 |
| Setup | 1 | 0.028 | 6.571 | 0.028 | 6.571 | -0.028 | -0.028 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.400 | 0.156 |
| no_fat_finger | 23908 | 0.075 | 18.8 | 0.108 | 28.1 | -0.024 | -8.32e-03 | 0.058 | 72.0 | 93.3 | 4.374 | 12.9 | 5.626 | 0.532 | 0.141 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.038 | -0.076 | -0.012 | 64.7 | 0.000 |
| B1_median20 | 23946 | 394 | 1.25e-03 | -1.21e-04 | 2.63e-03 | 54.6 | 0.000 |
| B2_spec_blend | 23946 | 394 | 1.33e-03 | 3.22e-04 | 2.46e-03 | 44.4 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.46e-03 | 9.05e-03 | 0.016 | 0.171 | 0.180 | 0.223 | 0.000 | 13.9 | 0.344 | 0.135 | 2000000 | 5 |
| Cash/NX | 75 | - | - | 8.00e-03 | - | 0.195 | - | 0.284 | - | - | - | - | - | - |
| Equip | 210 | - | - | 7.31e-03 | - | 0.138 | - | 0.065 | - | - | - | - | - | - |
| Etc | 63 | - | - | 7.89e-03 | - | 0.180 | - | 0.097 | - | - | - | - | - | - |
| Setup | 1 | - | - | 0.013 | - | 0.182 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 0.013 | - | 0.283 | - | 0.769 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.22e-04 | 2.71e-03 | 4.77e-03 | 0.036 | 0.041 | 8.65e-03 | 0.481 | 0.012 | 0.015 | 5150000 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 1.47e-03 | 4.58e-03 | 2.06e-03 | 0.050 | 0.000 | 6.85e-04 | 1.80e-03 |
| quote_add_only | 2000 | 41345 | 1.00e-03 | 3.09e-03 | 1.39e-03 | 0.000 | 0.000 | 1.12e-05 | 8.00e-05 |
| quote_remove_only | 2000 | 23691 | 2.28e-08 | 3.60e-06 | 6.55e-07 | 0.000 | 0.000 | 1.80e-07 | 7.18e-07 |
| sale_with_removal | 2000 | 7075 | 1.64e-03 | 4.98e-03 | 2.27e-03 | 0.000 | 0.000 | 6.66e-04 | 1.90e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.031 | -0.022 | 0.082 |
| Cash/NX block1 (h 3-6) | 1663 | -1.32e-03 | 0.012 | 0.072 |
| Cash/NX block2 (h 6-9) | 823 | 9.48e-03 | 9.79e-03 | 0.060 |
| Cash/NX block3 (h 9-12) | 1570 | -0.020 | -6.01e-03 | 0.066 |
| non-NX block0 (h 0-3) | 5796 | -0.055 | -0.039 | 0.128 |
| non-NX block1 (h 3-6) | 4284 | -0.025 | -7.42e-03 | 0.124 |
| non-NX block2 (h 6-9) | 1797 | 0.028 | 0.025 | 0.125 |
| non-NX block3 (h 9-12) | 5306 | -0.021 | -4.58e-03 | 0.122 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 190.1 |
