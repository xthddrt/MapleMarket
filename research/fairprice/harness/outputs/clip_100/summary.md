# clip_100

dist: lognormal; eligible test sales: 24226; missing predictions: 0; predict time: 1.100 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 24226 | 0.077 | 19.3 | 0.112 | 29.5 | 9.67e-04 | 6.72e-03 | 0.060 | 69.0 | 91.6 | 1.583 | 10.7 | 10.1 | 0.562 | 0.125 |
| seen | 13402 | 0.076 | 19.2 | 0.108 | 28.1 | 0.039 | 0.032 | 0.049 | 71.3 | 94.0 | 5.277 | 4.723 | 13.6 | 0.521 | 0.129 |
| sofs | 10824 | 0.077 | 19.5 | 0.118 | 31.1 | -0.046 | -0.024 | 0.075 | 66.2 | 88.8 | 8.182 | 18.2 | 5.802 | 0.614 | 0.120 |
| Etc | 9360 | 0.091 | 23.4 | 0.127 | 34.0 | -3.79e-04 | 9.16e-03 | 0.075 | 67.0 | 91.6 | 2.062 | 11.2 | 11.1 | 0.629 | 0.131 |
| Use | 3770 | 0.088 | 22.4 | 0.125 | 33.5 | 0.012 | 0.019 | 0.070 | 69.3 | 92.3 | 3.554 | 10.1 | 9.867 | 0.644 | 0.132 |
| Cash/NX | 5412 | 0.043 | 10.5 | 0.070 | 17.4 | -8.06e-03 | -9.94e-04 | 0.023 | 72.2 | 90.2 | 2.258 | 11.5 | 7.742 | 0.373 | 0.089 |
| Equip | 5677 | 0.087 | 22.2 | 0.119 | 31.4 | 4.06e-03 | 6.38e-03 | 0.065 | 69.3 | 92.7 | 1.555 | 9.530 | 10.9 | 0.578 | 0.142 |
| Setup | 7 | 0.102 | 26.3 | 0.222 | 66.8 | 0.180 | 0.102 | 0.429 | 57.1 | 57.1 | 32.9 | 0.000 | 42.9 | 1.367 | 0.149 |
| no_fat_finger | 24188 | 0.077 | 19.3 | 0.109 | 28.6 | 1.46e-03 | 6.76e-03 | 0.059 | 69.1 | 91.8 | 1.570 | 10.6 | 10.1 | 0.534 | 0.125 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 509 | 32804 | 1.65e-03 | 9.86e-03 | 0.016 | 0.188 | 0.204 | 0.191 | 0.000 | 10.6 | 0.277 | 0.049 | 2041008 | 17 |
| Cash/NX | 79 | - | - | 7.18e-03 | - | 0.183 | - | 0.051 | - | - | - | - | - | - |
| Equip | 287 | - | - | 9.13e-03 | - | 0.158 | - | 0.087 | - | - | - | - | - | - |
| Etc | 68 | - | - | 0.014 | - | 0.294 | - | 0.786 | - | - | - | - | - | - |
| Setup | 1 | - | - | 8.71e-03 | - | 0.124 | - | 0.000 | - | - | - | - | - | - |
| Use | 74 | - | - | 0.010 | - | 0.208 | - | 0.203 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 509 | 32804 | 0.000 | 2.04e-03 | 3.80e-03 | 0.025 | 0.029 | 3.93e-03 | 0.196 | 6.10e-03 | 0.011 | 4000023 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 9160 | 1.40e-05 | 4.19e-05 | 1.89e-05 | 0.000 | 0.000 | 5.35e-04 | 1.64e-03 |
| quote_add_only | 2000 | 41549 | 9.10e-06 | 3.51e-05 | 1.48e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 33605 | 8.90e-06 | 3.33e-05 | 1.39e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 10187 | 1.24e-05 | 3.76e-05 | 1.71e-05 | 0.000 | 0.000 | 5.20e-04 | 1.39e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1369 | -0.017 | -6.62e-03 | 0.065 |
| Cash/NX block1 (h 3-6) | 1481 | -3.70e-03 | 1.90e-03 | 0.074 |
| Cash/NX block2 (h 6-9) | 1347 | -0.015 | -1.53e-03 | 0.073 |
| Cash/NX block3 (h 9-12) | 1215 | 3.76e-03 | 6.80e-03 | 0.067 |
| non-NX block0 (h 0-3) | 4883 | -0.011 | 2.80e-03 | 0.128 |
| non-NX block1 (h 3-6) | 5105 | 0.016 | 0.016 | 0.128 |
| non-NX block2 (h 6-9) | 4943 | 4.13e-03 | 0.010 | 0.120 |
| non-NX block3 (h 9-12) | 3883 | 5.86e-03 | 0.012 | 0.119 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | n_refit | n_refit_fail | refit_max_abs_diff | seconds |
|---|---|---|---|---|---|---|---|
| audit | 10 | 0 | 0.000 | 5 | 0 | 0.000 | 24.6 |
