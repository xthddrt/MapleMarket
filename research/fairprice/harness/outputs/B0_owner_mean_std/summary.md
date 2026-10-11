# B0_owner_mean_std

dist: normal_mesos; eligible test sales: 22013; missing predictions: 0; predict time: 0.500 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 22013 | 0.102 | 26.5 | 0.151 | 41.6 | -0.026 | 0.013 | 0.096 | 72.8 | 94.4 | 5.916 | 4.084 | 13.7 | 0.948 | 0.127 |
| seen | 11559 | 0.106 | 27.6 | 0.149 | 40.9 | 4.10e-03 | 0.034 | 0.087 | 71.5 | 93.3 | 8.434 | 1.566 | 17.9 | 1.010 | 0.132 |
| sofs | 10454 | 0.099 | 25.6 | 0.154 | 42.4 | -0.058 | -0.011 | 0.105 | 74.2 | 95.5 | 4.004 | 6.868 | 9.097 | 0.879 | 0.124 |
| Etc | 8328 | 0.101 | 26.1 | 0.137 | 37.0 | -0.042 | -0.025 | 0.089 | 79.6 | 96.2 | 5.730 | 4.611 | 7.901 | 0.939 | 0.136 |
| Use | 3398 | 0.140 | 38.1 | 0.290 | 95.2 | -0.148 | -1.79e-03 | 0.279 | 74.3 | 92.9 | 19.1 | 2.972 | 15.2 | 1.622 | 0.147 |
| Cash/NX | 5296 | 0.104 | 27.0 | 0.118 | 31.3 | 0.091 | 0.096 | 0.018 | 58.0 | 91.5 | 17.7 | 1.341 | 27.7 | 0.687 | 0.116 |
| Equip | 4987 | 0.085 | 21.7 | 0.115 | 30.3 | -0.038 | -0.030 | 0.065 | 76.0 | 95.2 | 4.157 | 6.878 | 7.720 | 0.779 | 0.124 |
| Setup | 4 | 0.118 | 31.3 | 0.177 | 50.2 | 0.059 | -0.040 | 0.250 | 75.0 | 75.0 | 40.0 | 0.000 | 25.0 | 1.281 | 0.152 |
| no_fat_finger | 21973 | 0.102 | 26.4 | 0.148 | 40.7 | -0.025 | 0.013 | 0.094 | 72.9 | 94.5 | 6.018 | 3.982 | 13.7 | 0.925 | 0.127 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B1_median20 | 22013 | 460 | 0.040 | 0.014 | 0.084 | 43.5 | 0.000 |
| B2_spec_blend | 22013 | 460 | 0.041 | 0.015 | 0.086 | 38.7 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 474 | 29146 | 0.000 | 5.79e-03 | 0.015 | 0.066 | 0.078 | 0.430 | 0.000 | 21.5 | 0.511 | 0.219 | 4080100 | 18 |
| Cash/NX | 78 | - | - | 4.21e-03 | - | 0.067 | - | 0.196 | - | - | - | - | - | - |
| Equip | 257 | - | - | 6.05e-03 | - | 0.058 | - | 0.412 | - | - | - | - | - | - |
| Etc | 67 | - | - | 6.13e-03 | - | 0.078 | - | 0.577 | - | - | - | - | - | - |
| Setup | 1 | - | - | 4.99e-03 | - | 0.112 | - | 1.469 | - | - | - | - | - | - |
| Use | 71 | - | - | 6.81e-03 | - | 0.084 | - | 0.603 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 474 | 29146 | 0.000 | 2.72e-03 | 7.88e-03 | 0.033 | 0.042 | 0.381 | 23.0 | 0.477 | 0.467 | 1112215 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 8564 | 5.19e-04 | 3.92e-03 | 1.61e-03 | 0.700 | 0.000 | 2.52e-04 | 1.88e-03 |
| quote_add_only | 2000 | 37935 | 0.000 | 0.000 | 0.000 | 0.000 | 100.0 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 28525 | 0.000 | 0.000 | 0.000 | 0.000 | 100.0 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 8824 | 7.32e-04 | 4.51e-03 | 1.96e-03 | 0.850 | 0.000 | 2.77e-04 | 2.10e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1020 | 0.109 | 0.108 | 0.125 |
| Cash/NX block1 (h 3-6) | 1631 | 0.085 | 0.090 | 0.109 |
| Cash/NX block2 (h 6-9) | 1405 | 0.080 | 0.091 | 0.121 |
| Cash/NX block3 (h 9-12) | 1240 | 0.096 | 0.104 | 0.121 |
| non-NX block0 (h 0-3) | 2093 | -0.039 | -7.03e-03 | 0.163 |
| non-NX block1 (h 3-6) | 4926 | -0.068 | -0.024 | 0.157 |
| non-NX block2 (h 6-9) | 4967 | -0.065 | -0.027 | 0.167 |
| non-NX block3 (h 9-12) | 4731 | -0.064 | -0.023 | 0.159 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds | n_refit | n_refit_fail | refit_max_abs_diff |
|---|---|---|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 29.7 | 5.000 | 0.000 | 0.000 |
