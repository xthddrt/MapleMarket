# kalman_smooth_q0.1_qb_kseg

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 5.400 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.075 | 18.8 | 0.109 | 28.6 | -0.023 | -0.012 | 0.058 | 71.8 | 93.5 | 4.133 | 12.2 | 5.867 | 0.553 | 0.141 |
| seen | 9044 | 0.071 | 17.7 | 0.101 | 26.3 | 0.034 | 0.026 | 0.045 | 76.0 | 95.8 | 6.196 | 3.804 | 9.951 | 0.510 | 0.147 |
| sofs | 14902 | 0.077 | 19.4 | 0.114 | 30.1 | -0.058 | -0.038 | 0.066 | 69.2 | 92.1 | 7.266 | 17.3 | 3.389 | 0.579 | 0.136 |
| Etc | 8634 | 0.092 | 23.7 | 0.133 | 35.7 | -0.034 | -0.023 | 0.089 | 72.3 | 94.0 | 4.105 | 11.8 | 5.895 | 0.672 | 0.163 |
| Use | 3743 | 0.086 | 21.8 | 0.121 | 32.1 | -9.47e-03 | -3.04e-03 | 0.066 | 73.1 | 93.9 | 3.321 | 10.2 | 6.679 | 0.625 | 0.142 |
| Cash/NX | 6763 | 0.053 | 13.0 | 0.073 | 18.4 | -0.012 | -1.79e-03 | 0.014 | 70.6 | 93.0 | 4.470 | 13.2 | 5.530 | 0.366 | 0.092 |
| Equip | 4805 | 0.079 | 19.9 | 0.109 | 28.6 | -0.031 | -0.023 | 0.057 | 71.4 | 93.0 | 4.339 | 13.1 | 5.661 | 0.546 | 0.133 |
| Setup | 1 | 0.035 | 8.440 | 0.035 | 8.440 | -0.035 | -0.035 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.398 | 0.155 |
| no_fat_finger | 23908 | 0.075 | 18.8 | 0.106 | 27.8 | -0.023 | -0.012 | 0.056 | 71.9 | 93.7 | 4.173 | 12.1 | 5.827 | 0.527 | 0.141 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.039 | -0.077 | -0.013 | 66.0 | 0.000 |
| B1_median20 | 23946 | 394 | 2.34e-04 | -8.53e-04 | 1.25e-03 | 53.6 | 0.000 |
| B2_spec_blend | 23946 | 394 | 3.13e-04 | -4.89e-04 | 1.08e-03 | 43.7 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.23e-03 | 9.84e-03 | 0.017 | 0.169 | 0.175 | 0.301 | 0.000 | 18.5 | 0.460 | 0.132 | 2000000 | 5 |
| Cash/NX | 75 | - | - | 8.37e-03 | - | 0.194 | - | 0.321 | - | - | - | - | - | - |
| Equip | 210 | - | - | 8.41e-03 | - | 0.133 | - | 0.098 | - | - | - | - | - | - |
| Etc | 63 | - | - | 9.14e-03 | - | 0.184 | - | 0.145 | - | - | - | - | - | - |
| Setup | 1 | - | - | 0.010 | - | 0.146 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 0.014 | - | 0.275 | - | 1.068 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.10e-04 | 2.70e-03 | 4.65e-03 | 0.038 | 0.041 | 8.65e-03 | 0.481 | 0.012 | 0.017 | 5150000 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 2.06e-03 | 6.61e-03 | 2.88e-03 | 0.200 | 0.000 | 7.19e-04 | 1.86e-03 |
| quote_add_only | 2000 | 41345 | 4.93e-04 | 1.85e-03 | 7.82e-04 | 0.000 | 0.000 | 2.90e-06 | 2.85e-05 |
| quote_remove_only | 2000 | 23691 | 1.95e-08 | 3.57e-06 | 6.47e-07 | 0.000 | 0.000 | 1.66e-07 | 6.84e-07 |
| sale_with_removal | 2000 | 7075 | 2.21e-03 | 7.35e-03 | 3.13e-03 | 0.100 | 0.000 | 6.77e-04 | 1.89e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.026 | -0.019 | 0.082 |
| Cash/NX block1 (h 3-6) | 1663 | 3.92e-03 | 0.014 | 0.072 |
| Cash/NX block2 (h 6-9) | 823 | 0.012 | 9.73e-03 | 0.061 |
| Cash/NX block3 (h 9-12) | 1570 | -0.018 | -7.92e-03 | 0.066 |
| non-NX block0 (h 0-3) | 5796 | -0.053 | -0.041 | 0.127 |
| non-NX block1 (h 3-6) | 4284 | -0.026 | -0.014 | 0.122 |
| non-NX block2 (h 6-9) | 1797 | 0.028 | 0.016 | 0.123 |
| non-NX block3 (h 9-12) | 5306 | -0.021 | -0.012 | 0.121 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 55.7 |
