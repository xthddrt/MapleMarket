# v3abl_nopool

dist: lognormal; eligible test sales: 22498; missing predictions: 0; predict time: 1.300 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 22498 | 0.075 | 19.0 | 0.112 | 29.3 | 1.62e-04 | 4.81e-03 | 0.060 | 69.9 | 91.9 | 2.159 | 10.7 | 9.659 | 0.567 | 0.127 |
| seen | 11807 | 0.075 | 18.9 | 0.107 | 27.9 | 0.040 | 0.031 | 0.048 | 72.5 | 94.1 | 5.638 | 4.362 | 13.1 | 0.526 | 0.131 |
| sofs | 10691 | 0.076 | 19.2 | 0.117 | 30.9 | -0.044 | -0.021 | 0.072 | 67.1 | 89.4 | 7.735 | 17.7 | 5.846 | 0.613 | 0.122 |
| Etc | 8328 | 0.091 | 23.4 | 0.127 | 34.1 | -3.27e-03 | 4.96e-03 | 0.073 | 67.9 | 92.0 | 1.631 | 11.1 | 10.4 | 0.639 | 0.134 |
| Use | 3398 | 0.089 | 22.8 | 0.128 | 34.2 | 0.013 | 0.015 | 0.069 | 69.8 | 92.4 | 2.849 | 10.1 | 9.094 | 0.669 | 0.137 |
| Cash/NX | 5296 | 0.043 | 10.3 | 0.069 | 17.2 | -3.48e-03 | 3.04e-03 | 0.020 | 73.7 | 91.3 | 4.335 | 11.1 | 7.515 | 0.370 | 0.094 |
| Equip | 5472 | 0.087 | 22.1 | 0.119 | 31.5 | 8.16e-04 | 1.55e-03 | 0.071 | 69.4 | 91.9 | 1.886 | 10.1 | 10.9 | 0.585 | 0.140 |
| Setup | 4 | 0.055 | 13.6 | 0.165 | 46.1 | 0.137 | 0.028 | 0.250 | 75.0 | 75.0 | 40.0 | 0.000 | 25.0 | 1.227 | 0.144 |
| no_fat_finger | 22457 | 0.075 | 18.9 | 0.108 | 28.3 | 2.12e-04 | 4.85e-03 | 0.058 | 70.1 | 92.1 | 2.145 | 10.6 | 9.605 | 0.535 | 0.127 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 22498 | 416 | -0.041 | -0.083 | -0.015 | 62.7 | 0.000 |
| B1_median20 | 22498 | 416 | -1.14e-03 | -1.73e-03 | -4.94e-04 | 56.7 | 0.000 |
| B2_spec_blend | 22498 | 416 | 3.70e-05 | -5.06e-04 | 6.07e-04 | 43.8 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 1.32e-03 | 6.93e-03 | 0.011 | 0.139 | 0.149 | 0.014 | 0.000 | 1.408 | 0.022 | 0.026 | 4000008 | 41 |
| Cash/NX | 78 | - | - | 5.38e-03 | - | 0.148 | - | 0.000 | - | - | - | - | - | - |
| Equip | 209 | - | - | 5.74e-03 | - | 0.104 | - | 0.000 | - | - | - | - | - | - |
| Etc | 67 | - | - | 9.66e-03 | - | 0.220 | - | 0.060 | - | - | - | - | - | - |
| Setup | 1 | - | - | 3.32e-03 | - | 0.066 | - | 0.000 | - | - | - | - | - | - |
| Use | 71 | - | - | 7.72e-03 | - | 0.159 | - | 0.028 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 0.000 | 2.14e-03 | 4.17e-03 | 0.025 | 0.030 | 0.014 | 0.469 | 0.022 | 0.014 | 1082000 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 8666 | 1.08e-05 | 3.07e-05 | 1.40e-05 | 0.000 | 0.000 | 5.53e-04 | 1.64e-03 |
| quote_add_only | 2000 | 38825 | 7.30e-06 | 2.56e-05 | 1.10e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 29031 | 6.86e-06 | 2.63e-05 | 1.08e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 9024 | 1.00e-05 | 2.86e-05 | 1.31e-05 | 0.000 | 0.000 | 5.34e-04 | 1.50e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1020 | 0.027 | 0.025 | 0.074 |
| Cash/NX block1 (h 3-6) | 1631 | -0.011 | -4.69e-03 | 0.062 |
| Cash/NX block2 (h 6-9) | 1405 | -0.014 | 2.47e-03 | 0.077 |
| Cash/NX block3 (h 9-12) | 1240 | -6.40e-03 | 1.61e-03 | 0.064 |
| non-NX block0 (h 0-3) | 2175 | 0.028 | 0.020 | 0.127 |
| non-NX block1 (h 3-6) | 5070 | -7.40e-03 | -1.87e-03 | 0.119 |
| non-NX block2 (h 6-9) | 5122 | 1.46e-04 | 7.54e-03 | 0.133 |
| non-NX block3 (h 9-12) | 4835 | -2.78e-04 | 3.45e-03 | 0.121 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | n_refit | n_refit_fail | refit_max_abs_diff | seconds |
|---|---|---|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 5 | 0 | 0.000 | 38.5 |
