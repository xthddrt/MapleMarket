# v2abl_lamfixed

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 6.300 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.076 | 19.2 | 0.111 | 29.0 | -0.027 | -0.017 | 0.059 | 71.5 | 93.1 | 4.467 | 13.1 | 5.533 | 0.558 | 0.133 |
| seen | 9044 | 0.070 | 17.6 | 0.101 | 26.2 | 0.032 | 0.022 | 0.047 | 76.8 | 95.9 | 6.097 | 3.903 | 9.664 | 0.511 | 0.137 |
| sofs | 14902 | 0.080 | 20.1 | 0.117 | 30.8 | -0.063 | -0.044 | 0.066 | 68.2 | 91.5 | 8.649 | 18.6 | 3.026 | 0.587 | 0.131 |
| Etc | 8634 | 0.093 | 23.8 | 0.133 | 35.8 | -0.035 | -0.022 | 0.088 | 70.5 | 93.0 | 3.977 | 12.4 | 6.023 | 0.667 | 0.152 |
| Use | 3743 | 0.088 | 22.3 | 0.122 | 32.5 | 3.47e-03 | 9.77e-03 | 0.062 | 70.9 | 93.9 | 2.332 | 9.378 | 7.668 | 0.616 | 0.136 |
| Cash/NX | 6763 | 0.054 | 13.3 | 0.076 | 19.2 | -0.029 | -0.017 | 0.016 | 73.3 | 93.3 | 6.540 | 15.3 | 3.460 | 0.388 | 0.099 |
| Equip | 4805 | 0.079 | 19.9 | 0.111 | 29.0 | -0.034 | -0.026 | 0.063 | 71.0 | 92.5 | 4.110 | 14.1 | 5.911 | 0.555 | 0.132 |
| Setup | 1 | 0.019 | 4.475 | 0.019 | 4.475 | -0.019 | -0.019 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.364 | 0.142 |
| no_fat_finger | 23908 | 0.076 | 19.2 | 0.108 | 28.2 | -0.026 | -0.017 | 0.057 | 71.6 | 93.3 | 4.508 | 13.0 | 5.492 | 0.532 | 0.133 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.037 | -0.075 | -0.011 | 64.5 | 0.254 |
| B1_median20 | 23946 | 394 | 1.67e-03 | 5.53e-04 | 2.67e-03 | 53.0 | 0.000 |
| B2_spec_blend | 23946 | 394 | 1.75e-03 | 9.16e-04 | 2.57e-03 | 44.7 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.04e-03 | 3.96e-03 | 8.57e-03 | 0.098 | 0.106 | 0.054 | 0.000 | 1.683 | 0.087 | 0.051 | 1082014|0 | 11 |
| Cash/NX | 75 | - | - | 5.06e-03 | - | 0.127 | - | 0.000 | - | - | - | - | - | - |
| Equip | 210 | - | - | 4.07e-03 | - | 0.093 | - | 0.083 | - | - | - | - | - | - |
| Etc | 63 | - | - | 3.34e-03 | - | 0.080 | - | 0.065 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.10e-03 | - | 0.024 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 3.58e-03 | - | 0.083 | - | 0.015 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.84e-04 | 8.26e-04 | 1.63e-03 | 0.017 | 0.021 | 0.000 | 0.000 | 0.000 | 0.019 | 1082014|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 3.78e-06 | 1.07e-05 | 5.14e-06 | 0.000 | 0.000 | 8.32e-07 | 2.22e-06 |
| quote_add_only | 2000 | 41345 | 3.74e-06 | 1.03e-05 | 7.92e-06 | 0.000 | 0.000 | 7.50e-07 | 2.13e-06 |
| quote_remove_only | 2000 | 23691 | 3.81e-06 | 9.76e-06 | 4.69e-06 | 0.000 | 0.000 | 6.05e-07 | 1.93e-06 |
| sale_with_removal | 2000 | 7075 | 3.71e-06 | 9.87e-06 | 6.73e-06 | 0.000 | 0.000 | 6.66e-07 | 1.94e-06 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.053 | -0.049 | 0.089 |
| Cash/NX block1 (h 3-6) | 1663 | -8.05e-03 | -1.88e-03 | 0.072 |
| Cash/NX block2 (h 6-9) | 823 | 6.08e-04 | 2.56e-03 | 0.061 |
| Cash/NX block3 (h 9-12) | 1570 | -0.028 | -0.018 | 0.068 |
| non-NX block0 (h 0-3) | 5796 | -0.051 | -0.038 | 0.128 |
| non-NX block1 (h 3-6) | 4284 | -0.027 | -0.016 | 0.122 |
| non-NX block2 (h 6-9) | 1797 | 0.033 | 0.024 | 0.125 |
| non-NX block3 (h 9-12) | 5306 | -0.019 | -8.54e-03 | 0.121 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
