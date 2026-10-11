# fair_v3

dist: lognormal; eligible test sales: 22013; missing predictions: 0; predict time: 1.900 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 22013 | 0.074 | 18.7 | 0.111 | 29.0 | -2.73e-03 | 1.32e-03 | 0.058 | 70.2 | 91.8 | 1.700 | 11.0 | 9.154 | 0.564 | 0.125 |
| seen | 11559 | 0.073 | 18.4 | 0.105 | 27.3 | 0.039 | 0.028 | 0.046 | 73.4 | 94.4 | 5.744 | 4.256 | 12.7 | 0.519 | 0.130 |
| sofs | 10454 | 0.076 | 19.0 | 0.117 | 30.9 | -0.049 | -0.026 | 0.072 | 66.6 | 88.8 | 8.529 | 18.5 | 5.252 | 0.614 | 0.120 |
| Etc | 8328 | 0.091 | 23.4 | 0.127 | 34.1 | -3.27e-03 | 4.96e-03 | 0.073 | 67.9 | 92.0 | 1.619 | 11.2 | 10.5 | 0.639 | 0.134 |
| Use | 3398 | 0.089 | 22.8 | 0.128 | 34.2 | 0.013 | 0.015 | 0.069 | 69.8 | 92.4 | 2.937 | 10.1 | 9.182 | 0.669 | 0.137 |
| Cash/NX | 5296 | 0.042 | 10.1 | 0.069 | 17.2 | -0.016 | -7.80e-03 | 0.023 | 73.8 | 90.4 | 3.977 | 12.5 | 6.023 | 0.378 | 0.092 |
| Equip | 4987 | 0.084 | 21.4 | 0.116 | 30.5 | 9.73e-04 | 1.89e-03 | 0.065 | 70.3 | 92.5 | 1.851 | 9.846 | 10.3 | 0.565 | 0.139 |
| Setup | 4 | 0.055 | 13.6 | 0.165 | 46.1 | 0.137 | 0.028 | 0.250 | 75.0 | 75.0 | 40.0 | 0.000 | 25.0 | 1.227 | 0.144 |
| no_fat_finger | 21973 | 0.074 | 18.6 | 0.107 | 28.0 | -2.73e-03 | 1.34e-03 | 0.057 | 70.3 | 91.9 | 1.685 | 10.9 | 9.098 | 0.532 | 0.125 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 22013 | 460 | -0.040 | -0.084 | -0.014 | 57.4 | 0.000 |
| B1_median20 | 22013 | 460 | -1.25e-04 | -9.49e-04 | 7.30e-04 | 53.3 | 0.000 |
| B2_spec_blend | 22013 | 460 | 1.10e-03 | 3.20e-04 | 1.93e-03 | 44.6 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 474 | 29146 | 1.46e-03 | 7.02e-03 | 0.011 | 0.148 | 0.156 | 0.013 | 0.000 | 1.266 | 0.021 | 0.026 | 4000008 | 41 |
| Cash/NX | 78 | - | - | 5.16e-03 | - | 0.154 | - | 0.000 | - | - | - | - | - | - |
| Equip | 257 | - | - | 6.26e-03 | - | 0.123 | - | 0.000 | - | - | - | - | - | - |
| Etc | 67 | - | - | 9.66e-03 | - | 0.220 | - | 0.060 | - | - | - | - | - | - |
| Setup | 1 | - | - | 3.32e-03 | - | 0.066 | - | 0.000 | - | - | - | - | - | - |
| Use | 71 | - | - | 7.72e-03 | - | 0.159 | - | 0.028 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 474 | 29146 | 0.000 | 2.13e-03 | 4.08e-03 | 0.027 | 0.030 | 0.013 | 0.422 | 0.021 | 0.014 | 1082000|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 8564 | 1.06e-05 | 3.18e-05 | 1.41e-05 | 0.000 | 0.000 | 5.63e-04 | 1.71e-03 |
| quote_add_only | 2000 | 37935 | 8.00e-06 | 2.67e-05 | 1.17e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 28525 | 6.93e-06 | 2.41e-05 | 1.03e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 8824 | 9.69e-06 | 2.91e-05 | 1.30e-05 | 0.000 | 0.000 | 5.36e-04 | 1.41e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1020 | 0.014 | 0.014 | 0.071 |
| Cash/NX block1 (h 3-6) | 1631 | -0.025 | -0.013 | 0.064 |
| Cash/NX block2 (h 6-9) | 1405 | -0.026 | -0.010 | 0.077 |
| Cash/NX block3 (h 9-12) | 1240 | -0.016 | -5.71e-03 | 0.065 |
| non-NX block0 (h 0-3) | 2093 | 0.028 | 0.021 | 0.125 |
| non-NX block1 (h 3-6) | 4926 | -7.93e-03 | -2.11e-03 | 0.119 |
| non-NX block2 (h 6-9) | 4967 | 5.19e-04 | 7.96e-03 | 0.133 |
| non-NX block3 (h 9-12) | 4731 | 8.73e-05 | 3.56e-03 | 0.119 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | n_refit | n_refit_fail | refit_max_abs_diff | seconds |
|---|---|---|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 5 | 0 | 0.000 | 144.3 |
