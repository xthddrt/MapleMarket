# fair_v3_pretest_sel

dist: lognormal; eligible test sales: 22498; missing predictions: 0; predict time: 2.100 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 22498 | 0.075 | 18.9 | 0.112 | 29.3 | -3.93e-03 | 7.73e-04 | 0.061 | 70.0 | 91.6 | 1.675 | 11.3 | 9.343 | 0.569 | 0.126 |
| seen | 11807 | 0.073 | 18.4 | 0.106 | 27.5 | 0.037 | 0.026 | 0.048 | 73.2 | 94.2 | 5.367 | 4.633 | 12.8 | 0.523 | 0.130 |
| sofs | 10691 | 0.077 | 19.4 | 0.118 | 31.3 | -0.049 | -0.026 | 0.074 | 66.4 | 88.9 | 8.698 | 18.7 | 5.528 | 0.621 | 0.121 |
| Etc | 8328 | 0.091 | 23.3 | 0.127 | 34.1 | -5.37e-03 | 2.91e-03 | 0.073 | 68.1 | 92.0 | 1.395 | 11.4 | 10.4 | 0.640 | 0.133 |
| Use | 3398 | 0.089 | 22.6 | 0.127 | 34.1 | 0.011 | 0.014 | 0.071 | 69.1 | 92.4 | 2.407 | 10.3 | 9.300 | 0.669 | 0.136 |
| Cash/NX | 5296 | 0.041 | 9.877 | 0.069 | 17.2 | -0.016 | -7.36e-03 | 0.023 | 74.2 | 90.6 | 3.882 | 12.7 | 6.118 | 0.378 | 0.091 |
| Equip | 5472 | 0.087 | 22.1 | 0.119 | 31.5 | 3.39e-05 | 1.34e-03 | 0.072 | 69.2 | 91.7 | 1.806 | 10.5 | 10.9 | 0.586 | 0.139 |
| Setup | 4 | 0.055 | 13.6 | 0.165 | 46.1 | 0.137 | 0.027 | 0.250 | 75.0 | 75.0 | 40.0 | 0.000 | 25.0 | 1.226 | 0.143 |
| no_fat_finger | 22457 | 0.075 | 18.8 | 0.108 | 28.3 | -3.88e-03 | 8.18e-04 | 0.059 | 70.1 | 91.8 | 1.660 | 11.2 | 9.289 | 0.537 | 0.126 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 22498 | 416 | -0.041 | -0.083 | -0.015 | 62.7 | 0.000 |
| B1_median20 | 22498 | 416 | -1.18e-03 | -1.78e-03 | -5.51e-04 | 57.9 | 0.000 |
| B2_spec_blend | 22498 | 416 | -7.04e-06 | -6.00e-04 | 5.78e-04 | 45.9 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 1.43e-03 | 7.59e-03 | 0.013 | 0.143 | 0.160 | 0.070 | 0.000 | 3.521 | 0.111 | 0.038 | 4000008 | 41 |
| Cash/NX | 78 | - | - | 5.46e-03 | - | 0.156 | - | 0.000 | - | - | - | - | - | - |
| Equip | 209 | - | - | 5.99e-03 | - | 0.106 | - | 4.78e-03 | - | - | - | - | - | - |
| Etc | 67 | - | - | 0.012 | - | 0.237 | - | 0.328 | - | - | - | - | - | - |
| Setup | 1 | - | - | 3.33e-03 | - | 0.066 | - | 0.000 | - | - | - | - | - | - |
| Use | 71 | - | - | 8.38e-03 | - | 0.167 | - | 0.099 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 0.000 | 2.15e-03 | 4.18e-03 | 0.026 | 0.030 | 0.014 | 0.469 | 0.022 | 0.013 | 1082000 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 8666 | 1.21e-05 | 3.83e-05 | 1.70e-05 | 0.000 | 0.000 | 5.52e-04 | 1.64e-03 |
| quote_add_only | 2000 | 38825 | 8.07e-06 | 3.10e-05 | 1.28e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 29031 | 7.14e-06 | 2.98e-05 | 1.22e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 9024 | 1.12e-05 | 3.53e-05 | 1.55e-05 | 0.000 | 0.000 | 5.35e-04 | 1.48e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1020 | 0.013 | 0.014 | 0.071 |
| Cash/NX block1 (h 3-6) | 1631 | -0.026 | -0.013 | 0.064 |
| Cash/NX block2 (h 6-9) | 1405 | -0.025 | -8.80e-03 | 0.077 |
| Cash/NX block3 (h 9-12) | 1240 | -0.016 | -4.90e-03 | 0.065 |
| non-NX block0 (h 0-3) | 2175 | 0.026 | 0.019 | 0.126 |
| non-NX block1 (h 3-6) | 5070 | -8.41e-03 | -1.85e-03 | 0.119 |
| non-NX block2 (h 6-9) | 5122 | -2.11e-03 | 4.69e-03 | 0.133 |
| non-NX block3 (h 9-12) | 4835 | -1.76e-03 | 2.43e-03 | 0.121 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | n_refit | n_refit_fail | refit_max_abs_diff | seconds |
|---|---|---|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 5 | 0 | 0.000 | 43.0 |
