# clip_0.75

dist: lognormal; eligible test sales: 24226; missing predictions: 0; predict time: 0.900 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 24226 | 0.074 | 18.6 | 0.111 | 29.0 | -4.42e-03 | 7.59e-04 | 0.060 | 69.6 | 91.5 | 1.768 | 11.4 | 9.403 | 0.565 | 0.123 |
| seen | 13402 | 0.073 | 18.2 | 0.104 | 27.1 | 0.035 | 0.027 | 0.048 | 73.0 | 94.2 | 5.329 | 4.671 | 12.8 | 0.516 | 0.128 |
| sofs | 10824 | 0.076 | 19.0 | 0.118 | 31.4 | -0.053 | -0.030 | 0.076 | 65.4 | 88.2 | 9.651 | 19.7 | 5.146 | 0.626 | 0.118 |
| Etc | 9360 | 0.088 | 22.4 | 0.126 | 33.5 | -4.08e-03 | 6.04e-03 | 0.075 | 67.3 | 91.5 | 3.024 | 11.6 | 10.8 | 0.631 | 0.130 |
| Use | 3770 | 0.087 | 22.0 | 0.124 | 33.1 | 7.85e-03 | 0.014 | 0.068 | 69.2 | 92.3 | 3.130 | 10.7 | 9.204 | 0.642 | 0.133 |
| Cash/NX | 5412 | 0.039 | 9.409 | 0.068 | 16.9 | -0.020 | -0.010 | 0.024 | 72.6 | 89.9 | 4.235 | 13.0 | 6.116 | 0.379 | 0.088 |
| Equip | 5677 | 0.085 | 21.5 | 0.117 | 31.0 | 1.90e-03 | 2.76e-03 | 0.066 | 70.8 | 92.6 | 1.827 | 9.900 | 10.3 | 0.581 | 0.143 |
| Setup | 7 | 0.201 | 59.0 | 0.251 | 78.1 | 0.239 | 0.201 | 0.429 | 42.9 | 57.1 | 47.1 | 0.000 | 57.1 | 1.615 | 0.148 |
| no_fat_finger | 24188 | 0.074 | 18.6 | 0.108 | 28.1 | -3.92e-03 | 8.55e-04 | 0.059 | 69.7 | 91.7 | 1.787 | 11.3 | 9.364 | 0.537 | 0.123 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 509 | 32804 | 1.23e-03 | 5.27e-03 | 8.37e-03 | 0.112 | 0.124 | 0.000 | 0.000 | 0.000 | 0.000 | 0.020 | 4000063 | 3 |
| Cash/NX | 79 | - | - | 4.17e-03 | - | 0.118 | - | 0.000 | - | - | - | - | - | - |
| Equip | 287 | - | - | 4.73e-03 | - | 0.095 | - | 0.000 | - | - | - | - | - | - |
| Etc | 68 | - | - | 7.64e-03 | - | 0.169 | - | 0.000 | - | - | - | - | - | - |
| Setup | 1 | - | - | 2.41e-03 | - | 0.049 | - | 0.000 | - | - | - | - | - | - |
| Use | 74 | - | - | 5.86e-03 | - | 0.128 | - | 0.000 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 509 | 32804 | 0.000 | 2.04e-03 | 3.90e-03 | 0.025 | 0.029 | 5.89e-03 | 0.393 | 9.15e-03 | 0.014 | 1082000|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 9160 | 7.83e-06 | 2.29e-05 | 1.05e-05 | 0.000 | 0.000 | 5.40e-04 | 1.63e-03 |
| quote_add_only | 2000 | 41549 | 5.80e-06 | 1.86e-05 | 8.34e-06 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 33605 | 5.87e-06 | 1.82e-05 | 8.05e-06 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 10187 | 7.73e-06 | 2.12e-05 | 9.91e-06 | 0.000 | 0.000 | 5.10e-04 | 1.34e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1369 | -0.029 | -0.016 | 0.065 |
| Cash/NX block1 (h 3-6) | 1481 | -0.018 | -7.78e-03 | 0.071 |
| Cash/NX block2 (h 6-9) | 1347 | -0.026 | -9.29e-03 | 0.071 |
| Cash/NX block3 (h 9-12) | 1215 | -6.98e-03 | -2.36e-03 | 0.063 |
| non-NX block0 (h 0-3) | 4883 | -0.018 | -2.54e-03 | 0.127 |
| non-NX block1 (h 3-6) | 5105 | 0.011 | 0.012 | 0.127 |
| non-NX block2 (h 6-9) | 4943 | 2.53e-03 | 7.64e-03 | 0.118 |
| non-NX block3 (h 9-12) | 3883 | 6.43e-03 | 0.012 | 0.118 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | n_refit | n_refit_fail | refit_max_abs_diff | seconds |
|---|---|---|---|---|---|---|---|
| audit | 10 | 0 | 0.000 | 5 | 0 | 0.000 | 19.4 |
