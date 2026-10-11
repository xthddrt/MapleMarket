# clip_3

dist: lognormal; eligible test sales: 24226; missing predictions: 0; predict time: 1.200 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 24226 | 0.076 | 19.2 | 0.112 | 29.3 | -1.08e-04 | 5.71e-03 | 0.060 | 69.2 | 91.6 | 1.361 | 10.8 | 9.940 | 0.562 | 0.125 |
| seen | 13402 | 0.076 | 19.0 | 0.107 | 27.9 | 0.038 | 0.031 | 0.048 | 71.7 | 94.0 | 5.262 | 4.738 | 13.4 | 0.519 | 0.129 |
| sofs | 10824 | 0.077 | 19.4 | 0.118 | 31.1 | -0.047 | -0.025 | 0.075 | 66.0 | 88.7 | 8.237 | 18.2 | 5.700 | 0.616 | 0.120 |
| Etc | 9360 | 0.091 | 23.3 | 0.127 | 33.9 | -1.31e-03 | 8.57e-03 | 0.075 | 67.0 | 91.6 | 1.870 | 11.3 | 10.9 | 0.629 | 0.131 |
| Use | 3770 | 0.087 | 22.1 | 0.125 | 33.3 | 0.011 | 0.017 | 0.070 | 69.5 | 92.3 | 3.210 | 10.3 | 9.761 | 0.644 | 0.132 |
| Cash/NX | 5412 | 0.043 | 10.3 | 0.069 | 17.3 | -0.010 | -1.99e-03 | 0.023 | 72.4 | 90.1 | 2.517 | 11.6 | 7.483 | 0.373 | 0.089 |
| Equip | 5677 | 0.087 | 22.1 | 0.118 | 31.3 | 4.36e-03 | 6.92e-03 | 0.064 | 69.5 | 92.8 | 1.767 | 9.406 | 10.8 | 0.578 | 0.143 |
| Setup | 7 | 0.105 | 27.4 | 0.223 | 67.2 | 0.182 | 0.105 | 0.429 | 57.1 | 57.1 | 32.9 | 0.000 | 42.9 | 1.378 | 0.149 |
| no_fat_finger | 24188 | 0.076 | 19.2 | 0.109 | 28.5 | 3.86e-04 | 5.80e-03 | 0.059 | 69.3 | 91.8 | 1.349 | 10.7 | 9.902 | 0.534 | 0.125 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 509 | 32804 | 1.62e-03 | 9.41e-03 | 0.015 | 0.179 | 0.197 | 0.101 | 0.000 | 5.108 | 0.152 | 0.044 | 2041008 | 17 |
| Cash/NX | 79 | - | - | 6.61e-03 | - | 0.174 | - | 0.000 | - | - | - | - | - | - |
| Equip | 287 | - | - | 8.82e-03 | - | 0.154 | - | 0.014 | - | - | - | - | - | - |
| Etc | 68 | - | - | 0.013 | - | 0.281 | - | 0.551 | - | - | - | - | - | - |
| Setup | 1 | - | - | 8.20e-03 | - | 0.120 | - | 0.000 | - | - | - | - | - | - |
| Use | 74 | - | - | 9.92e-03 | - | 0.199 | - | 0.135 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 509 | 32804 | 0.000 | 2.04e-03 | 3.80e-03 | 0.025 | 0.029 | 3.93e-03 | 0.196 | 6.10e-03 | 0.010 | 4000023 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 9160 | 1.34e-05 | 4.03e-05 | 1.82e-05 | 0.000 | 0.000 | 5.33e-04 | 1.65e-03 |
| quote_add_only | 2000 | 41549 | 8.92e-06 | 3.39e-05 | 1.42e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 33605 | 8.70e-06 | 3.22e-05 | 1.34e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 10187 | 1.20e-05 | 3.59e-05 | 1.64e-05 | 0.000 | 0.000 | 5.16e-04 | 1.39e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1369 | -0.018 | -8.05e-03 | 0.064 |
| Cash/NX block1 (h 3-6) | 1481 | -6.58e-03 | 1.40e-03 | 0.073 |
| Cash/NX block2 (h 6-9) | 1347 | -0.018 | -2.53e-03 | 0.073 |
| Cash/NX block3 (h 9-12) | 1215 | 1.55e-03 | 5.71e-03 | 0.067 |
| non-NX block0 (h 0-3) | 4883 | -0.013 | 1.55e-03 | 0.128 |
| non-NX block1 (h 3-6) | 5105 | 0.015 | 0.015 | 0.128 |
| non-NX block2 (h 6-9) | 4943 | 3.63e-03 | 0.010 | 0.120 |
| non-NX block3 (h 9-12) | 3883 | 5.67e-03 | 0.010 | 0.119 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | n_refit | n_refit_fail | refit_max_abs_diff | seconds |
|---|---|---|---|---|---|---|---|
| audit | 10 | 0 | 0.000 | 5 | 0 | 0.000 | 25.2 |
