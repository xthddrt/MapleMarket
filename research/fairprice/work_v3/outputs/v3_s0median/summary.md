# v3_s0median

dist: lognormal; eligible test sales: 22498; missing predictions: 0; predict time: 1.600 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 22498 | 0.075 | 18.9 | 0.112 | 29.3 | -2.62e-03 | 1.34e-03 | 0.060 | 69.2 | 91.4 | 1.773 | 11.5 | 9.548 | 0.570 | 0.124 |
| seen | 11807 | 0.074 | 18.5 | 0.106 | 27.6 | 0.038 | 0.028 | 0.048 | 72.3 | 94.0 | 5.282 | 4.718 | 13.0 | 0.524 | 0.128 |
| sofs | 10691 | 0.076 | 19.2 | 0.118 | 31.2 | -0.048 | -0.026 | 0.073 | 65.8 | 88.6 | 8.969 | 19.0 | 5.696 | 0.620 | 0.119 |
| Etc | 8328 | 0.091 | 23.4 | 0.127 | 34.1 | -3.27e-03 | 4.96e-03 | 0.073 | 66.6 | 91.5 | 1.852 | 11.9 | 10.8 | 0.640 | 0.131 |
| Use | 3398 | 0.089 | 22.8 | 0.128 | 34.2 | 0.013 | 0.015 | 0.069 | 68.5 | 92.3 | 2.878 | 10.1 | 9.476 | 0.670 | 0.138 |
| Cash/NX | 5296 | 0.042 | 10.0 | 0.069 | 17.2 | -0.015 | -7.66e-03 | 0.023 | 74.3 | 90.7 | 4.241 | 12.8 | 5.759 | 0.378 | 0.094 |
| Equip | 5472 | 0.087 | 22.1 | 0.119 | 31.5 | 8.28e-04 | 1.57e-03 | 0.071 | 68.6 | 91.3 | 1.539 | 10.6 | 11.3 | 0.586 | 0.136 |
| Setup | 4 | 0.055 | 13.6 | 0.165 | 46.2 | 0.136 | 0.027 | 0.250 | 75.0 | 75.0 | 40.0 | 0.000 | 25.0 | 1.224 | 0.146 |
| no_fat_finger | 22457 | 0.075 | 18.8 | 0.108 | 28.3 | -2.57e-03 | 1.39e-03 | 0.058 | 69.3 | 91.6 | 1.758 | 11.4 | 9.494 | 0.537 | 0.124 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 22498 | 416 | -0.041 | -0.083 | -0.015 | 62.0 | 0.000 |
| B1_median20 | 22498 | 416 | -1.15e-03 | -1.75e-03 | -5.03e-04 | 57.5 | 0.000 |
| B2_spec_blend | 22498 | 416 | 2.93e-05 | -5.55e-04 | 6.02e-04 | 45.9 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 1.40e-03 | 6.93e-03 | 0.011 | 0.142 | 0.151 | 0.016 | 0.000 | 1.408 | 0.026 | 0.026 | 4000008 | 41 |
| Cash/NX | 78 | - | - | 5.24e-03 | - | 0.155 | - | 0.000 | - | - | - | - | - | - |
| Equip | 209 | - | - | 5.74e-03 | - | 0.104 | - | 0.000 | - | - | - | - | - | - |
| Etc | 67 | - | - | 9.66e-03 | - | 0.220 | - | 0.060 | - | - | - | - | - | - |
| Setup | 1 | - | - | 3.39e-03 | - | 0.067 | - | 0.000 | - | - | - | - | - | - |
| Use | 71 | - | - | 7.79e-03 | - | 0.160 | - | 0.042 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 0.000 | 2.12e-03 | 4.09e-03 | 0.025 | 0.029 | 0.014 | 0.469 | 0.022 | 0.014 | 1082000 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 8666 | 1.07e-05 | 3.07e-05 | 1.39e-05 | 0.000 | 0.000 | 5.42e-04 | 1.60e-03 |
| quote_add_only | 2000 | 38825 | 7.28e-06 | 2.56e-05 | 1.10e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 29031 | 6.88e-06 | 2.63e-05 | 1.08e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 9024 | 9.91e-06 | 2.86e-05 | 1.30e-05 | 0.000 | 0.000 | 5.23e-04 | 1.46e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1020 | 0.015 | 0.015 | 0.071 |
| Cash/NX block1 (h 3-6) | 1631 | -0.025 | -0.013 | 0.064 |
| Cash/NX block2 (h 6-9) | 1405 | -0.025 | -9.44e-03 | 0.077 |
| Cash/NX block3 (h 9-12) | 1240 | -0.016 | -5.64e-03 | 0.065 |
| non-NX block0 (h 0-3) | 2175 | 0.028 | 0.020 | 0.127 |
| non-NX block1 (h 3-6) | 5070 | -7.43e-03 | -1.82e-03 | 0.119 |
| non-NX block2 (h 6-9) | 5122 | 1.61e-04 | 7.57e-03 | 0.133 |
| non-NX block3 (h 9-12) | 4835 | -2.75e-04 | 3.50e-03 | 0.121 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | n_refit | n_refit_fail | refit_max_abs_diff | seconds |
|---|---|---|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 5 | 0 | 0.000 | 43.2 |
