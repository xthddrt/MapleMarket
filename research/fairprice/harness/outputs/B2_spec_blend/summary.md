# B2_spec_blend

dist: lognormal; eligible test sales: 22013; missing predictions: 0; predict time: 8.200 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 22013 | 0.072 | 18.1 | 0.110 | 28.7 | -0.017 | -6.63e-03 | 0.060 | 73.6 | 93.4 | 4.719 | 11.2 | 6.778 | 0.580 | 0.137 |
| seen | 11559 | 0.068 | 16.9 | 0.100 | 25.9 | 0.027 | 0.015 | 0.045 | 77.3 | 95.5 | 7.026 | 4.732 | 9.715 | 0.527 | 0.139 |
| sofs | 10454 | 0.078 | 19.8 | 0.120 | 31.9 | -0.066 | -0.040 | 0.078 | 69.5 | 91.2 | 8.357 | 18.4 | 3.530 | 0.639 | 0.136 |
| Etc | 8328 | 0.094 | 24.0 | 0.128 | 34.2 | -0.016 | -1.31e-03 | 0.077 | 69.6 | 92.2 | 3.929 | 11.9 | 9.018 | 0.652 | 0.142 |
| Use | 3398 | 0.079 | 19.9 | 0.127 | 34.0 | -0.025 | -0.018 | 0.076 | 70.2 | 92.3 | 4.979 | 15.0 | 5.739 | 0.686 | 0.132 |
| Cash/NX | 5296 | 0.040 | 9.604 | 0.069 | 17.3 | -0.022 | -8.91e-03 | 0.026 | 85.6 | 96.8 | 11.9 | 7.685 | 1.869 | 0.434 | 0.133 |
| Equip | 4987 | 0.079 | 20.0 | 0.110 | 28.9 | -9.08e-03 | -1.55e-03 | 0.059 | 69.8 | 92.6 | 2.152 | 11.2 | 8.943 | 0.543 | 0.132 |
| Setup | 4 | 0.084 | 21.2 | 0.171 | 48.2 | 0.136 | 0.048 | 0.250 | 75.0 | 75.0 | 15.0 | 0.000 | 25.0 | 1.208 | 0.153 |
| no_fat_finger | 21973 | 0.072 | 18.0 | 0.106 | 27.7 | -0.017 | -6.58e-03 | 0.059 | 73.7 | 93.6 | 4.745 | 11.1 | 6.717 | 0.548 | 0.137 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 22013 | 460 | -0.041 | -0.086 | -0.015 | 61.3 | 0.000 |
| B1_median20 | 22013 | 460 | -1.22e-03 | -1.74e-03 | -7.01e-04 | 59.6 | 4.565 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 474 | 29146 | 5.79e-06 | 0.025 | 0.052 | 0.320 | 0.371 | 4.633 | 3.000 | 81.9 | 6.557 | 0.161 | 4001009 | 20 |
| Cash/NX | 78 | - | - | 0.018 | - | 0.287 | - | 2.950 | - | - | - | - | - | - |
| Equip | 257 | - | - | 0.024 | - | 0.310 | - | 4.070 | - | - | - | - | - | - |
| Etc | 67 | - | - | 0.034 | - | 0.521 | - | 8.691 | - | - | - | - | - | - |
| Setup | 1 | - | - | 0.023 | - | 0.405 | - | 4.408 | - | - | - | - | - | - |
| Use | 71 | - | - | 0.024 | - | 0.350 | - | 4.694 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 474 | 29146 | 0.000 | 3.61e-03 | 0.012 | 0.041 | 0.052 | 0.514 | 28.1 | 0.655 | 0.091 | 1002017|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 8564 | 0.000 | 0.016 | 4.65e-03 | 5.800 | 57.1 | 2.90e-04 | 2.74e-03 |
| quote_add_only | 2000 | 37935 | 0.000 | 3.66e-03 | 1.33e-03 | 1.000 | 64.5 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 28525 | 0.000 | 1.01e-03 | 6.03e-04 | 0.400 | 82.5 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 8824 | 3.42e-04 | 0.016 | 5.27e-03 | 5.350 | 41.3 | 3.40e-04 | 2.82e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1020 | -2.74e-03 | -3.26e-06 | 0.070 |
| Cash/NX block1 (h 3-6) | 1631 | -0.030 | -0.013 | 0.065 |
| Cash/NX block2 (h 6-9) | 1405 | -0.027 | -0.013 | 0.078 |
| Cash/NX block3 (h 9-12) | 1240 | -0.020 | -6.51e-03 | 0.065 |
| non-NX block0 (h 0-3) | 2093 | 9.11e-03 | 4.35e-04 | 0.122 |
| non-NX block1 (h 3-6) | 4926 | -0.024 | -0.010 | 0.119 |
| non-NX block2 (h 6-9) | 4967 | -0.017 | -5.45e-03 | 0.131 |
| non-NX block3 (h 9-12) | 4731 | -0.016 | -7.09e-03 | 0.118 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds | n_refit | n_refit_fail | refit_max_abs_diff |
|---|---|---|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 38.9 | 5.000 | 0.000 | 0.000 |
