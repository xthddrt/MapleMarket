# clip_1.25

dist: lognormal; eligible test sales: 24226; missing predictions: 0; predict time: 1.200 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 24226 | 0.075 | 18.7 | 0.111 | 29.1 | -3.13e-03 | 2.34e-03 | 0.061 | 69.5 | 91.5 | 1.645 | 11.2 | 9.506 | 0.564 | 0.124 |
| seen | 13402 | 0.074 | 18.5 | 0.105 | 27.4 | 0.036 | 0.029 | 0.048 | 72.6 | 94.1 | 5.180 | 4.820 | 12.9 | 0.516 | 0.128 |
| sofs | 10824 | 0.076 | 19.2 | 0.118 | 31.2 | -0.051 | -0.028 | 0.077 | 65.7 | 88.2 | 9.207 | 19.2 | 5.312 | 0.623 | 0.119 |
| Etc | 9360 | 0.090 | 23.1 | 0.126 | 33.7 | -3.04e-03 | 6.55e-03 | 0.075 | 67.2 | 91.5 | 2.350 | 11.6 | 10.8 | 0.629 | 0.130 |
| Use | 3770 | 0.087 | 22.2 | 0.124 | 33.1 | 6.08e-03 | 0.013 | 0.069 | 69.4 | 92.2 | 2.865 | 10.7 | 8.992 | 0.642 | 0.132 |
| Cash/NX | 5412 | 0.041 | 9.889 | 0.068 | 17.0 | -0.017 | -7.03e-03 | 0.024 | 72.7 | 89.9 | 3.607 | 12.6 | 6.412 | 0.376 | 0.088 |
| Equip | 5677 | 0.086 | 21.8 | 0.118 | 31.1 | 3.71e-03 | 5.40e-03 | 0.065 | 70.4 | 92.5 | 1.996 | 9.671 | 10.6 | 0.580 | 0.142 |
| Setup | 7 | 0.174 | 49.3 | 0.242 | 74.7 | 0.220 | 0.174 | 0.429 | 42.9 | 57.1 | 32.9 | 0.000 | 42.9 | 1.535 | 0.149 |
| no_fat_finger | 24188 | 0.074 | 18.7 | 0.108 | 28.2 | -2.64e-03 | 2.44e-03 | 0.059 | 69.6 | 91.6 | 1.663 | 11.2 | 9.468 | 0.535 | 0.124 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 509 | 32804 | 1.45e-03 | 7.03e-03 | 0.011 | 0.144 | 0.157 | 0.018 | 0.000 | 1.179 | 0.027 | 0.026 | 4000008 | 14 |
| Cash/NX | 79 | - | - | 4.91e-03 | - | 0.140 | - | 0.000 | - | - | - | - | - | - |
| Equip | 287 | - | - | 6.43e-03 | - | 0.128 | - | 0.000 | - | - | - | - | - | - |
| Etc | 68 | - | - | 9.94e-03 | - | 0.225 | - | 0.088 | - | - | - | - | - | - |
| Setup | 1 | - | - | 4.17e-03 | - | 0.071 | - | 0.000 | - | - | - | - | - | - |
| Use | 74 | - | - | 7.63e-03 | - | 0.158 | - | 0.041 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 509 | 32804 | 0.000 | 2.02e-03 | 3.84e-03 | 0.025 | 0.029 | 5.89e-03 | 0.393 | 9.15e-03 | 0.013 | 1082000|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 9160 | 1.04e-05 | 3.14e-05 | 1.41e-05 | 0.000 | 0.000 | 5.37e-04 | 1.63e-03 |
| quote_add_only | 2000 | 41549 | 7.30e-06 | 2.57e-05 | 1.10e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 33605 | 7.18e-06 | 2.47e-05 | 1.05e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 10187 | 9.88e-06 | 2.85e-05 | 1.29e-05 | 0.000 | 0.000 | 5.13e-04 | 1.33e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1369 | -0.025 | -0.013 | 0.064 |
| Cash/NX block1 (h 3-6) | 1481 | -0.014 | -4.50e-03 | 0.071 |
| Cash/NX block2 (h 6-9) | 1347 | -0.024 | -6.88e-03 | 0.072 |
| Cash/NX block3 (h 9-12) | 1215 | -4.37e-03 | 1.67e-03 | 0.064 |
| non-NX block0 (h 0-3) | 4883 | -0.017 | -2.04e-03 | 0.127 |
| non-NX block1 (h 3-6) | 5105 | 0.012 | 0.012 | 0.127 |
| non-NX block2 (h 6-9) | 4943 | 2.60e-03 | 7.81e-03 | 0.119 |
| non-NX block3 (h 9-12) | 3883 | 5.59e-03 | 0.010 | 0.118 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | n_refit | n_refit_fail | refit_max_abs_diff | seconds |
|---|---|---|---|---|---|---|---|
| audit | 10 | 0 | 0.000 | 5 | 0 | 0.000 | 25.1 |
