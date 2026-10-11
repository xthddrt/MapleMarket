# v2abl_noguard

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 5.200 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.077 | 19.4 | 0.110 | 28.8 | 7.26e-04 | 8.96e-03 | 0.054 | 70.7 | 93.2 | 2.199 | 10.4 | 8.903 | 0.546 | 0.128 |
| seen | 9044 | 0.078 | 19.7 | 0.110 | 28.7 | 0.057 | 0.047 | 0.053 | 71.8 | 94.4 | 6.827 | 3.173 | 14.5 | 0.533 | 0.131 |
| sofs | 14902 | 0.076 | 19.2 | 0.110 | 28.9 | -0.033 | -0.016 | 0.055 | 70.0 | 92.5 | 4.730 | 14.7 | 5.482 | 0.553 | 0.125 |
| Etc | 8634 | 0.093 | 24.0 | 0.131 | 35.2 | -8.12e-05 | 0.010 | 0.081 | 71.0 | 93.4 | 3.366 | 9.937 | 10.1 | 0.655 | 0.146 |
| Use | 3743 | 0.097 | 25.0 | 0.127 | 34.0 | 0.031 | 0.038 | 0.063 | 68.4 | 92.9 | 4.881 | 8.042 | 12.3 | 0.619 | 0.132 |
| Cash/NX | 6763 | 0.055 | 13.6 | 0.075 | 18.8 | -3.73e-03 | 6.97e-03 | 0.013 | 71.8 | 93.7 | 3.671 | 10.9 | 6.329 | 0.365 | 0.095 |
| Equip | 4805 | 0.077 | 19.4 | 0.109 | 28.4 | -0.015 | -6.62e-03 | 0.057 | 70.3 | 92.4 | 2.196 | 12.2 | 7.846 | 0.545 | 0.126 |
| Setup | 1 | 3.95e-03 | 0.913 | 3.95e-03 | 0.913 | -3.95e-03 | -3.95e-03 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.350 | 0.137 |
| no_fat_finger | 23908 | 0.077 | 19.4 | 0.107 | 28.0 | 1.32e-03 | 9.01e-03 | 0.053 | 70.8 | 93.3 | 2.187 | 10.3 | 8.867 | 0.520 | 0.128 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.038 | -0.075 | -0.012 | 61.2 | 0.254 |
| B1_median20 | 23946 | 394 | 8.96e-04 | -2.53e-04 | 2.20e-03 | 50.3 | 0.000 |
| B2_spec_blend | 23946 | 394 | 9.75e-04 | -2.67e-04 | 2.31e-03 | 42.9 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.07e-03 | 3.93e-03 | 7.39e-03 | 0.094 | 0.105 | 0.000 | 0.000 | 0.000 | 0.000 | 0.017 | 1082014|0 | 20 |
| Cash/NX | 75 | - | - | 5.75e-03 | - | 0.136 | - | 0.000 | - | - | - | - | - | - |
| Equip | 210 | - | - | 3.85e-03 | - | 0.087 | - | 0.000 | - | - | - | - | - | - |
| Etc | 63 | - | - | 3.46e-03 | - | 0.074 | - | 0.000 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.23e-03 | - | 0.032 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 3.72e-03 | - | 0.097 | - | 0.000 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.68e-04 | 7.62e-04 | 1.46e-03 | 0.015 | 0.019 | 0.000 | 0.000 | 0.000 | 0.013 | 1082014|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 7.71e-06 | 2.05e-05 | 9.88e-06 | 0.000 | 0.000 | 7.83e-07 | 2.11e-06 |
| quote_add_only | 2000 | 41345 | 5.34e-06 | 1.47e-05 | 9.80e-06 | 0.000 | 0.000 | 7.13e-07 | 2.04e-06 |
| quote_remove_only | 2000 | 23691 | 4.47e-06 | 1.17e-05 | 5.79e-06 | 0.000 | 0.000 | 5.72e-07 | 1.93e-06 |
| sale_with_removal | 2000 | 7075 | 9.75e-06 | 2.95e-05 | 1.56e-05 | 0.000 | 0.000 | 6.22e-07 | 1.79e-06 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.021 | -0.018 | 0.082 |
| Cash/NX block1 (h 3-6) | 1663 | 0.019 | 0.028 | 0.077 |
| Cash/NX block2 (h 6-9) | 823 | 0.021 | 0.022 | 0.065 |
| Cash/NX block3 (h 9-12) | 1570 | -0.011 | -1.57e-03 | 0.065 |
| non-NX block0 (h 0-3) | 5796 | -0.012 | -1.63e-03 | 0.124 |
| non-NX block1 (h 3-6) | 4284 | 2.92e-03 | 0.014 | 0.123 |
| non-NX block2 (h 6-9) | 1797 | 0.055 | 0.044 | 0.131 |
| non-NX block3 (h 9-12) | 5306 | 1.31e-05 | 9.56e-03 | 0.122 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
