# clip_1.5

dist: lognormal; eligible test sales: 24226; missing predictions: 0; predict time: 1.100 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 24226 | 0.075 | 18.8 | 0.111 | 29.1 | -2.54e-03 | 3.23e-03 | 0.061 | 69.5 | 91.5 | 1.558 | 11.1 | 9.601 | 0.563 | 0.124 |
| seen | 13402 | 0.074 | 18.6 | 0.105 | 27.5 | 0.036 | 0.030 | 0.047 | 72.4 | 94.2 | 5.225 | 4.775 | 13.0 | 0.516 | 0.128 |
| sofs | 10824 | 0.076 | 19.2 | 0.118 | 31.2 | -0.050 | -0.028 | 0.077 | 65.8 | 88.2 | 9.041 | 19.0 | 5.395 | 0.621 | 0.119 |
| Etc | 9360 | 0.090 | 23.1 | 0.126 | 33.7 | -2.72e-03 | 6.94e-03 | 0.075 | 67.2 | 91.6 | 2.190 | 11.5 | 10.8 | 0.629 | 0.130 |
| Use | 3770 | 0.087 | 22.3 | 0.124 | 33.1 | 6.57e-03 | 0.013 | 0.070 | 69.2 | 92.3 | 2.865 | 10.8 | 9.125 | 0.642 | 0.131 |
| Cash/NX | 5412 | 0.041 | 9.894 | 0.068 | 17.0 | -0.016 | -6.35e-03 | 0.024 | 72.8 | 89.9 | 3.330 | 12.4 | 6.689 | 0.376 | 0.088 |
| Equip | 5677 | 0.086 | 21.9 | 0.118 | 31.2 | 4.00e-03 | 5.46e-03 | 0.065 | 70.2 | 92.5 | 1.908 | 9.635 | 10.7 | 0.579 | 0.142 |
| Setup | 7 | 0.162 | 45.1 | 0.239 | 73.3 | 0.213 | 0.162 | 0.429 | 42.9 | 57.1 | 32.9 | 0.000 | 42.9 | 1.504 | 0.149 |
| no_fat_finger | 24188 | 0.075 | 18.8 | 0.108 | 28.2 | -2.05e-03 | 3.28e-03 | 0.059 | 69.6 | 91.7 | 1.576 | 11.1 | 9.563 | 0.535 | 0.124 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 509 | 32804 | 1.50e-03 | 7.64e-03 | 0.012 | 0.152 | 0.168 | 0.024 | 0.000 | 1.572 | 0.037 | 0.027 | 2041008 | 17 |
| Cash/NX | 79 | - | - | 5.28e-03 | - | 0.148 | - | 0.000 | - | - | - | - | - | - |
| Equip | 287 | - | - | 7.00e-03 | - | 0.136 | - | 0.000 | - | - | - | - | - | - |
| Etc | 68 | - | - | 0.011 | - | 0.240 | - | 0.118 | - | - | - | - | - | - |
| Setup | 1 | - | - | 4.77e-03 | - | 0.079 | - | 0.000 | - | - | - | - | - | - |
| Use | 74 | - | - | 8.12e-03 | - | 0.169 | - | 0.054 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 509 | 32804 | 0.000 | 2.03e-03 | 3.82e-03 | 0.025 | 0.029 | 5.89e-03 | 0.393 | 9.15e-03 | 0.012 | 1082000|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 9160 | 1.14e-05 | 3.39e-05 | 1.53e-05 | 0.000 | 0.000 | 5.36e-04 | 1.63e-03 |
| quote_add_only | 2000 | 41549 | 7.78e-06 | 2.84e-05 | 1.20e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 33605 | 7.60e-06 | 2.67e-05 | 1.13e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 10187 | 1.05e-05 | 3.08e-05 | 1.38e-05 | 0.000 | 0.000 | 5.14e-04 | 1.36e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1369 | -0.024 | -0.012 | 0.064 |
| Cash/NX block1 (h 3-6) | 1481 | -0.012 | -4.28e-03 | 0.071 |
| Cash/NX block2 (h 6-9) | 1347 | -0.023 | -6.74e-03 | 0.072 |
| Cash/NX block3 (h 9-12) | 1215 | -3.25e-03 | 2.62e-03 | 0.065 |
| non-NX block0 (h 0-3) | 4883 | -0.016 | -1.34e-03 | 0.128 |
| non-NX block1 (h 3-6) | 5105 | 0.013 | 0.013 | 0.127 |
| non-NX block2 (h 6-9) | 4943 | 2.68e-03 | 8.19e-03 | 0.119 |
| non-NX block3 (h 9-12) | 3883 | 5.46e-03 | 9.46e-03 | 0.118 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | n_refit | n_refit_fail | refit_max_abs_diff | seconds |
|---|---|---|---|---|---|---|---|
| audit | 10 | 0 | 0.000 | 5 | 0 | 0.000 | 25.0 |
