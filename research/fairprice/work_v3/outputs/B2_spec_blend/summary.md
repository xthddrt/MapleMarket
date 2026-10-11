# B2_spec_blend

dist: lognormal; eligible test sales: 22498; missing predictions: 0; predict time: 8.900 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 22498 | 0.074 | 18.5 | 0.112 | 29.3 | -0.014 | -4.59e-03 | 0.064 | 73.7 | 93.2 | 4.735 | 10.8 | 7.187 | 0.591 | 0.138 |
| seen | 11807 | 0.069 | 17.3 | 0.102 | 26.5 | 0.029 | 0.016 | 0.048 | 77.3 | 95.2 | 6.990 | 4.540 | 9.986 | 0.538 | 0.140 |
| sofs | 10691 | 0.079 | 19.9 | 0.122 | 32.5 | -0.062 | -0.039 | 0.082 | 69.6 | 91.0 | 7.809 | 17.8 | 4.097 | 0.649 | 0.137 |
| Etc | 8328 | 0.094 | 24.0 | 0.128 | 34.2 | -0.016 | -1.31e-03 | 0.077 | 69.6 | 92.2 | 3.929 | 11.9 | 9.018 | 0.652 | 0.142 |
| Use | 3398 | 0.079 | 19.9 | 0.127 | 34.0 | -0.025 | -0.018 | 0.076 | 70.2 | 92.3 | 4.979 | 15.0 | 5.739 | 0.686 | 0.132 |
| Cash/NX | 5296 | 0.040 | 9.604 | 0.069 | 17.3 | -0.022 | -8.91e-03 | 0.026 | 85.6 | 96.8 | 11.9 | 7.685 | 1.869 | 0.434 | 0.133 |
| Equip | 5472 | 0.085 | 21.6 | 0.118 | 31.4 | 1.96e-03 | 4.34e-05 | 0.075 | 70.3 | 91.8 | 2.445 | 9.759 | 10.4 | 0.589 | 0.142 |
| Setup | 4 | 0.084 | 21.2 | 0.171 | 48.2 | 0.136 | 0.048 | 0.250 | 75.0 | 75.0 | 15.0 | 0.000 | 25.0 | 1.208 | 0.153 |
| no_fat_finger | 22457 | 0.074 | 18.5 | 0.108 | 28.3 | -0.014 | -4.44e-03 | 0.062 | 73.8 | 93.4 | 4.762 | 10.8 | 7.129 | 0.558 | 0.138 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 22498 | 416 | -0.041 | -0.083 | -0.015 | 64.4 | 0.000 |
| B1_median20 | 22498 | 416 | -1.18e-03 | -1.68e-03 | -6.49e-04 | 63.2 | 4.567 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 1.16e-05 | 0.026 | 0.052 | 0.328 | 0.391 | 4.974 | 3.153 | 85.0 | 6.941 | 0.167 | 1060050 | 44 |
| Cash/NX | 78 | - | - | 0.018 | - | 0.287 | - | 2.950 | - | - | - | - | - | - |
| Equip | 209 | - | - | 0.025 | - | 0.338 | - | 4.636 | - | - | - | - | - | - |
| Etc | 67 | - | - | 0.034 | - | 0.521 | - | 8.691 | - | - | - | - | - | - |
| Setup | 1 | - | - | 0.023 | - | 0.405 | - | 4.408 | - | - | - | - | - | - |
| Use | 71 | - | - | 0.024 | - | 0.350 | - | 4.694 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 0.000 | 3.69e-03 | 0.012 | 0.042 | 0.056 | 0.572 | 27.7 | 0.721 | 0.091 | 1002017 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 8666 | 0.000 | 0.017 | 4.64e-03 | 6.400 | 56.8 | 3.00e-04 | 2.51e-03 |
| quote_add_only | 2000 | 38825 | 0.000 | 3.40e-03 | 1.11e-03 | 0.600 | 64.1 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 29031 | 0.000 | 1.22e-03 | 6.17e-04 | 0.400 | 82.3 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 9024 | 1.69e-04 | 0.016 | 5.18e-03 | 5.600 | 43.0 | 3.26e-04 | 2.66e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1020 | -2.74e-03 | -3.26e-06 | 0.070 |
| Cash/NX block1 (h 3-6) | 1631 | -0.030 | -0.013 | 0.065 |
| Cash/NX block2 (h 6-9) | 1405 | -0.027 | -0.013 | 0.078 |
| Cash/NX block3 (h 9-12) | 1240 | -0.020 | -6.51e-03 | 0.065 |
| non-NX block0 (h 0-3) | 2175 | 0.013 | 1.31e-03 | 0.124 |
| non-NX block1 (h 3-6) | 5070 | -0.020 | -8.12e-03 | 0.121 |
| non-NX block2 (h 6-9) | 5122 | -0.012 | -1.34e-03 | 0.133 |
| non-NX block3 (h 9-12) | 4835 | -0.013 | -4.33e-03 | 0.120 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds | n_refit | n_refit_fail | refit_max_abs_diff |
|---|---|---|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 36.3 | 5.000 | 0.000 | 0.000 |
