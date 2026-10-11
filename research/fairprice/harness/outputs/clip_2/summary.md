# clip_2

dist: lognormal; eligible test sales: 24226; missing predictions: 0; predict time: 1.100 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 24226 | 0.076 | 19.0 | 0.111 | 29.2 | -1.38e-03 | 4.56e-03 | 0.060 | 69.4 | 91.6 | 1.413 | 11.0 | 9.733 | 0.562 | 0.125 |
| seen | 13402 | 0.075 | 18.8 | 0.106 | 27.7 | 0.037 | 0.031 | 0.047 | 72.2 | 94.1 | 5.210 | 4.790 | 13.2 | 0.517 | 0.128 |
| sofs | 10824 | 0.076 | 19.2 | 0.118 | 31.2 | -0.049 | -0.027 | 0.075 | 65.8 | 88.6 | 8.773 | 18.8 | 5.497 | 0.619 | 0.119 |
| Etc | 9360 | 0.091 | 23.2 | 0.127 | 33.8 | -1.87e-03 | 8.06e-03 | 0.075 | 67.2 | 91.6 | 1.976 | 11.4 | 10.9 | 0.629 | 0.130 |
| Use | 3770 | 0.087 | 22.2 | 0.125 | 33.2 | 8.03e-03 | 0.014 | 0.068 | 69.2 | 92.3 | 3.210 | 10.6 | 9.284 | 0.642 | 0.132 |
| Cash/NX | 5412 | 0.042 | 10.1 | 0.069 | 17.1 | -0.013 | -4.92e-03 | 0.024 | 72.7 | 90.1 | 3.071 | 12.3 | 6.929 | 0.374 | 0.088 |
| Equip | 5677 | 0.086 | 22.0 | 0.118 | 31.2 | 4.27e-03 | 6.20e-03 | 0.064 | 69.9 | 92.7 | 1.732 | 9.530 | 10.8 | 0.578 | 0.142 |
| Setup | 7 | 0.138 | 37.3 | 0.232 | 70.6 | 0.200 | 0.138 | 0.429 | 57.1 | 57.1 | 32.9 | 0.000 | 42.9 | 1.449 | 0.149 |
| no_fat_finger | 24188 | 0.075 | 19.0 | 0.108 | 28.3 | -8.82e-04 | 4.61e-03 | 0.059 | 69.5 | 91.8 | 1.431 | 11.0 | 9.695 | 0.534 | 0.125 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 509 | 32804 | 1.57e-03 | 8.52e-03 | 0.013 | 0.165 | 0.183 | 0.059 | 0.000 | 3.536 | 0.091 | 0.034 | 2041008 | 17 |
| Cash/NX | 79 | - | - | 5.88e-03 | - | 0.162 | - | 0.000 | - | - | - | - | - | - |
| Equip | 287 | - | - | 7.91e-03 | - | 0.145 | - | 0.000 | - | - | - | - | - | - |
| Etc | 68 | - | - | 0.012 | - | 0.268 | - | 0.338 | - | - | - | - | - | - |
| Setup | 1 | - | - | 5.72e-03 | - | 0.096 | - | 0.000 | - | - | - | - | - | - |
| Use | 74 | - | - | 9.05e-03 | - | 0.189 | - | 0.095 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 509 | 32804 | 0.000 | 2.04e-03 | 3.85e-03 | 0.025 | 0.029 | 3.93e-03 | 0.196 | 6.10e-03 | 0.010 | 1082000|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 9160 | 1.23e-05 | 3.68e-05 | 1.68e-05 | 0.000 | 0.000 | 5.34e-04 | 1.63e-03 |
| quote_add_only | 2000 | 41549 | 8.37e-06 | 3.14e-05 | 1.32e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 33605 | 8.28e-06 | 3.00e-05 | 1.24e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 10187 | 1.13e-05 | 3.33e-05 | 1.51e-05 | 0.000 | 0.000 | 5.18e-04 | 1.38e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1369 | -0.021 | -9.84e-03 | 0.064 |
| Cash/NX block1 (h 3-6) | 1481 | -9.66e-03 | -9.48e-04 | 0.072 |
| Cash/NX block2 (h 6-9) | 1347 | -0.021 | -5.34e-03 | 0.072 |
| Cash/NX block3 (h 9-12) | 1215 | -1.24e-03 | 4.24e-03 | 0.066 |
| non-NX block0 (h 0-3) | 4883 | -0.014 | 1.73e-04 | 0.128 |
| non-NX block1 (h 3-6) | 5105 | 0.014 | 0.014 | 0.128 |
| non-NX block2 (h 6-9) | 4943 | 3.13e-03 | 9.30e-03 | 0.119 |
| non-NX block3 (h 9-12) | 3883 | 5.61e-03 | 0.010 | 0.119 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | n_refit | n_refit_fail | refit_max_abs_diff | seconds |
|---|---|---|---|---|---|---|---|
| audit | 10 | 0 | 0.000 | 5 | 0 | 0.000 | 24.7 |
