# v3abl_notrend

dist: lognormal; eligible test sales: 22498; missing predictions: 0; predict time: 1.800 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 22498 | 0.079 | 19.9 | 0.113 | 29.8 | 5.53e-03 | 0.012 | 0.059 | 70.1 | 92.7 | 2.608 | 9.823 | 10.1 | 0.567 | 0.129 |
| seen | 11807 | 0.080 | 20.2 | 0.110 | 28.8 | 0.044 | 0.038 | 0.049 | 72.1 | 94.5 | 5.706 | 4.294 | 13.4 | 0.535 | 0.133 |
| sofs | 10691 | 0.077 | 19.4 | 0.117 | 30.9 | -0.037 | -0.013 | 0.069 | 67.8 | 90.7 | 5.929 | 15.9 | 6.398 | 0.603 | 0.124 |
| Etc | 8328 | 0.091 | 23.4 | 0.127 | 34.0 | -4.17e-03 | 4.07e-03 | 0.072 | 68.8 | 92.4 | 1.888 | 10.8 | 9.918 | 0.638 | 0.137 |
| Use | 3398 | 0.091 | 23.3 | 0.130 | 34.9 | 0.024 | 0.028 | 0.069 | 70.6 | 93.1 | 2.802 | 8.534 | 10.1 | 0.672 | 0.142 |
| Cash/NX | 5296 | 0.050 | 12.2 | 0.075 | 18.8 | 0.020 | 0.024 | 0.018 | 71.4 | 93.0 | 6.431 | 8.440 | 10.6 | 0.370 | 0.100 |
| Equip | 5472 | 0.086 | 22.0 | 0.118 | 31.4 | -5.75e-03 | -3.84e-03 | 0.072 | 70.3 | 92.5 | 2.489 | 10.4 | 9.759 | 0.585 | 0.143 |
| Setup | 4 | 0.055 | 13.5 | 0.164 | 46.0 | 0.145 | 0.035 | 0.250 | 75.0 | 75.0 | 40.0 | 0.000 | 25.0 | 1.242 | 0.147 |
| no_fat_finger | 22457 | 0.079 | 19.9 | 0.110 | 28.8 | 5.58e-03 | 0.012 | 0.057 | 70.2 | 92.8 | 2.595 | 9.730 | 10.0 | 0.535 | 0.129 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 22498 | 416 | -0.039 | -0.081 | -0.014 | 61.8 | 0.000 |
| B1_median20 | 22498 | 416 | 3.91e-04 | -3.91e-04 | 1.28e-03 | 49.3 | 0.000 |
| B2_spec_blend | 22498 | 416 | 1.57e-03 | 7.84e-04 | 2.43e-03 | 42.3 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 1.14e-03 | 6.86e-03 | 0.011 | 0.132 | 0.143 | 0.014 | 0.000 | 1.174 | 0.022 | 0.026 | 4000063 | 30 |
| Cash/NX | 78 | - | - | 6.01e-03 | - | 0.147 | - | 0.000 | - | - | - | - | - | - |
| Equip | 209 | - | - | 5.59e-03 | - | 0.105 | - | 0.000 | - | - | - | - | - | - |
| Etc | 67 | - | - | 9.39e-03 | - | 0.208 | - | 0.045 | - | - | - | - | - | - |
| Setup | 1 | - | - | 3.28e-03 | - | 0.067 | - | 0.000 | - | - | - | - | - | - |
| Use | 71 | - | - | 7.70e-03 | - | 0.157 | - | 0.042 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 0.000 | 2.24e-03 | 4.30e-03 | 0.026 | 0.030 | 0.014 | 0.469 | 0.022 | 0.014 | 1082000 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 8666 | 1.09e-05 | 3.06e-05 | 1.40e-05 | 0.000 | 0.000 | 5.67e-04 | 1.69e-03 |
| quote_add_only | 2000 | 38825 | 7.17e-06 | 2.50e-05 | 1.07e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 29031 | 6.85e-06 | 2.61e-05 | 1.07e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 9024 | 1.02e-05 | 2.83e-05 | 1.30e-05 | 0.000 | 0.000 | 5.55e-04 | 1.54e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1020 | 0.048 | 0.044 | 0.084 |
| Cash/NX block1 (h 3-6) | 1631 | 0.013 | 0.016 | 0.068 |
| Cash/NX block2 (h 6-9) | 1405 | 0.011 | 0.020 | 0.081 |
| Cash/NX block3 (h 9-12) | 1240 | 0.017 | 0.025 | 0.070 |
| non-NX block0 (h 0-3) | 2175 | 0.027 | 0.020 | 0.128 |
| non-NX block1 (h 3-6) | 5070 | -7.24e-03 | -1.34e-03 | 0.119 |
| non-NX block2 (h 6-9) | 5122 | -3.62e-04 | 6.51e-03 | 0.133 |
| non-NX block3 (h 9-12) | 4835 | -5.47e-04 | 2.07e-03 | 0.120 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | n_refit | n_refit_fail | refit_max_abs_diff | seconds |
|---|---|---|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 5 | 0 | 0.000 | 44.0 |
