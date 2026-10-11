# kalman_smooth_q0.03

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 7.000 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.076 | 19.0 | 0.111 | 29.1 | -0.027 | -9.79e-03 | 0.060 | 72.7 | 93.5 | 4.650 | 12.7 | 5.350 | 0.561 | 0.143 |
| seen | 9044 | 0.072 | 18.0 | 0.103 | 26.6 | 0.029 | 0.028 | 0.047 | 77.7 | 96.0 | 5.699 | 4.301 | 8.835 | 0.514 | 0.154 |
| sofs | 14902 | 0.078 | 19.6 | 0.116 | 30.7 | -0.062 | -0.039 | 0.068 | 69.7 | 91.9 | 7.877 | 17.9 | 3.234 | 0.590 | 0.138 |
| Etc | 8634 | 0.093 | 24.0 | 0.135 | 36.4 | -0.039 | -0.022 | 0.094 | 75.1 | 94.8 | 5.518 | 11.6 | 4.482 | 0.684 | 0.173 |
| Use | 3743 | 0.089 | 22.8 | 0.126 | 33.5 | -0.017 | 2.49e-03 | 0.069 | 74.8 | 94.4 | 4.683 | 11.2 | 5.317 | 0.644 | 0.147 |
| Cash/NX | 6763 | 0.053 | 12.9 | 0.073 | 18.3 | -0.014 | -1.36e-03 | 0.014 | 69.3 | 91.7 | 4.535 | 14.5 | 6.417 | 0.368 | 0.086 |
| Equip | 4805 | 0.080 | 20.3 | 0.110 | 28.9 | -0.032 | -0.021 | 0.058 | 71.7 | 92.9 | 4.568 | 13.4 | 5.432 | 0.548 | 0.134 |
| Setup | 1 | 0.026 | 6.114 | 0.026 | 6.114 | -0.026 | -0.026 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.397 | 0.155 |
| no_fat_finger | 23908 | 0.075 | 19.0 | 0.108 | 28.3 | -0.027 | -9.71e-03 | 0.059 | 72.8 | 93.6 | 4.692 | 12.7 | 5.308 | 0.535 | 0.143 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.037 | -0.075 | -0.011 | 64.2 | 0.000 |
| B1_median20 | 23946 | 394 | 1.93e-03 | 3.24e-04 | 3.61e-03 | 54.3 | 0.000 |
| B2_spec_blend | 23946 | 394 | 2.01e-03 | 6.90e-04 | 3.48e-03 | 44.9 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.13e-03 | 6.43e-03 | 0.011 | 0.122 | 0.130 | 0.094 | 0.000 | 5.529 | 0.149 | 0.112 | 2000000 | 5 |
| Cash/NX | 75 | - | - | 6.55e-03 | - | 0.165 | - | 0.214 | - | - | - | - | - | - |
| Equip | 210 | - | - | 5.58e-03 | - | 0.100 | - | 0.041 | - | - | - | - | - | - |
| Etc | 63 | - | - | 5.51e-03 | - | 0.122 | - | 0.048 | - | - | - | - | - | - |
| Setup | 1 | - | - | 7.80e-03 | - | 0.114 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 8.74e-03 | - | 0.178 | - | 0.172 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 6.66e-05 | 2.78e-03 | 4.95e-03 | 0.034 | 0.040 | 8.65e-03 | 0.481 | 0.012 | 0.014 | 1082027|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 9.45e-04 | 3.05e-03 | 1.40e-03 | 0.000 | 0.000 | 6.86e-04 | 1.80e-03 |
| quote_add_only | 2000 | 41345 | 6.30e-04 | 2.12e-03 | 9.28e-04 | 0.000 | 0.000 | 4.56e-06 | 3.59e-05 |
| quote_remove_only | 2000 | 23691 | 4.77e-08 | 3.75e-06 | 7.25e-07 | 0.000 | 0.000 | 5.59e-08 | 2.27e-07 |
| sale_with_removal | 2000 | 7075 | 1.00e-03 | 3.23e-03 | 1.47e-03 | 0.000 | 0.000 | 6.67e-04 | 1.94e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.026 | -0.017 | 0.082 |
| Cash/NX block1 (h 3-6) | 1663 | -2.84e-05 | 0.013 | 0.072 |
| Cash/NX block2 (h 6-9) | 823 | 0.011 | 0.010 | 0.060 |
| Cash/NX block3 (h 9-12) | 1570 | -0.020 | -6.67e-03 | 0.066 |
| non-NX block0 (h 0-3) | 5796 | -0.057 | -0.039 | 0.130 |
| non-NX block1 (h 3-6) | 4284 | -0.032 | -0.014 | 0.125 |
| non-NX block2 (h 6-9) | 1797 | 0.023 | 0.018 | 0.125 |
| non-NX block3 (h 9-12) | 5306 | -0.025 | -7.76e-03 | 0.123 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 74.6 |
