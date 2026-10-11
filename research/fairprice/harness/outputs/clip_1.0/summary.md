# clip_1.0

dist: lognormal; eligible test sales: 24226; missing predictions: 0; predict time: 0.800 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 24226 | 0.074 | 18.7 | 0.111 | 29.0 | -3.82e-03 | 1.39e-03 | 0.061 | 69.7 | 91.5 | 1.797 | 11.4 | 9.424 | 0.564 | 0.124 |
| seen | 13402 | 0.073 | 18.3 | 0.105 | 27.2 | 0.035 | 0.028 | 0.048 | 72.9 | 94.2 | 5.225 | 4.775 | 12.8 | 0.516 | 0.128 |
| sofs | 10824 | 0.076 | 19.2 | 0.118 | 31.3 | -0.052 | -0.028 | 0.078 | 65.7 | 88.2 | 9.521 | 19.5 | 5.238 | 0.625 | 0.118 |
| Etc | 9360 | 0.089 | 22.8 | 0.126 | 33.6 | -3.58e-03 | 5.84e-03 | 0.075 | 67.4 | 91.5 | 2.778 | 11.6 | 10.7 | 0.630 | 0.130 |
| Use | 3770 | 0.087 | 22.1 | 0.124 | 33.1 | 6.02e-03 | 0.013 | 0.070 | 69.6 | 92.2 | 2.918 | 10.9 | 9.045 | 0.642 | 0.132 |
| Cash/NX | 5412 | 0.040 | 9.623 | 0.068 | 16.9 | -0.019 | -8.47e-03 | 0.025 | 72.7 | 90.0 | 3.865 | 12.9 | 6.245 | 0.378 | 0.088 |
| Equip | 5677 | 0.085 | 21.7 | 0.117 | 31.1 | 3.24e-03 | 4.74e-03 | 0.066 | 70.6 | 92.5 | 2.267 | 9.829 | 10.5 | 0.581 | 0.143 |
| Setup | 7 | 0.187 | 53.7 | 0.246 | 76.2 | 0.228 | 0.187 | 0.429 | 42.9 | 57.1 | 32.9 | 0.000 | 42.9 | 1.568 | 0.149 |
| no_fat_finger | 24188 | 0.074 | 18.6 | 0.108 | 28.1 | -3.32e-03 | 1.45e-03 | 0.060 | 69.8 | 91.6 | 1.816 | 11.3 | 9.385 | 0.536 | 0.124 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 509 | 32804 | 1.36e-03 | 6.26e-03 | 9.86e-03 | 0.129 | 0.143 | 6.01e-03 | 0.000 | 0.589 | 9.15e-03 | 0.024 | 4000008 | 14 |
| Cash/NX | 79 | - | - | 4.55e-03 | - | 0.129 | - | 0.000 | - | - | - | - | - | - |
| Equip | 287 | - | - | 5.64e-03 | - | 0.113 | - | 0.000 | - | - | - | - | - | - |
| Etc | 68 | - | - | 8.96e-03 | - | 0.204 | - | 0.045 | - | - | - | - | - | - |
| Setup | 1 | - | - | 3.28e-03 | - | 0.061 | - | 0.000 | - | - | - | - | - | - |
| Use | 74 | - | - | 6.81e-03 | - | 0.144 | - | 0.000 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 509 | 32804 | 0.000 | 2.03e-03 | 3.88e-03 | 0.025 | 0.029 | 5.89e-03 | 0.393 | 9.15e-03 | 0.014 | 1082000|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 9160 | 9.28e-06 | 2.76e-05 | 1.25e-05 | 0.000 | 0.000 | 5.39e-04 | 1.62e-03 |
| quote_add_only | 2000 | 41549 | 6.71e-06 | 2.28e-05 | 9.87e-06 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 33605 | 6.66e-06 | 2.23e-05 | 9.44e-06 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 10187 | 8.97e-06 | 2.52e-05 | 1.16e-05 | 0.000 | 0.000 | 5.11e-04 | 1.31e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1369 | -0.027 | -0.014 | 0.065 |
| Cash/NX block1 (h 3-6) | 1481 | -0.016 | -5.71e-03 | 0.071 |
| Cash/NX block2 (h 6-9) | 1347 | -0.025 | -7.60e-03 | 0.072 |
| Cash/NX block3 (h 9-12) | 1215 | -5.46e-03 | 3.24e-04 | 0.064 |
| non-NX block0 (h 0-3) | 4883 | -0.017 | -1.78e-03 | 0.127 |
| non-NX block1 (h 3-6) | 5105 | 0.012 | 0.011 | 0.127 |
| non-NX block2 (h 6-9) | 4943 | 2.53e-03 | 7.61e-03 | 0.118 |
| non-NX block3 (h 9-12) | 3883 | 5.80e-03 | 0.011 | 0.118 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | n_refit | n_refit_fail | refit_max_abs_diff | seconds |
|---|---|---|---|---|---|---|---|
| audit | 10 | 0 | 0.000 | 5 | 0 | 0.000 | 19.2 |
