# v2abl_noquotes

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 2.500 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.078 | 19.8 | 0.110 | 29.0 | 2.28e-03 | 0.010 | 0.054 | 69.4 | 92.7 | 2.379 | 10.6 | 9.952 | 0.547 | 0.126 |
| seen | 9044 | 0.080 | 20.3 | 0.111 | 29.2 | 0.059 | 0.048 | 0.054 | 69.9 | 93.9 | 6.738 | 3.262 | 16.0 | 0.536 | 0.130 |
| sofs | 14902 | 0.077 | 19.4 | 0.110 | 28.9 | -0.032 | -0.016 | 0.055 | 69.0 | 91.9 | 5.092 | 15.1 | 6.254 | 0.554 | 0.123 |
| Etc | 8634 | 0.094 | 24.2 | 0.131 | 35.3 | 7.73e-04 | 0.013 | 0.080 | 69.6 | 92.6 | 3.065 | 10.6 | 10.8 | 0.656 | 0.142 |
| Use | 3743 | 0.095 | 24.3 | 0.128 | 34.1 | 0.033 | 0.038 | 0.068 | 67.6 | 92.9 | 3.999 | 8.175 | 13.6 | 0.629 | 0.133 |
| Cash/NX | 6763 | 0.057 | 14.0 | 0.075 | 18.9 | -1.28e-04 | 9.21e-03 | 0.012 | 69.8 | 93.0 | 3.021 | 10.9 | 8.177 | 0.364 | 0.092 |
| Equip | 4805 | 0.080 | 20.2 | 0.109 | 28.6 | -0.015 | -8.79e-03 | 0.057 | 69.7 | 92.2 | 2.196 | 12.2 | 8.137 | 0.544 | 0.125 |
| Setup | 1 | 0.026 | 6.250 | 0.026 | 6.250 | -0.026 | -0.026 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.339 | 0.132 |
| no_fat_finger | 23908 | 0.078 | 19.8 | 0.108 | 28.1 | 2.89e-03 | 0.010 | 0.053 | 69.5 | 92.8 | 2.367 | 10.5 | 9.917 | 0.521 | 0.126 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.037 | -0.075 | -0.011 | 61.7 | 0.000 |
| B1_median20 | 23946 | 394 | 1.41e-03 | 3.60e-04 | 2.51e-03 | 45.7 | 0.000 |
| B2_spec_blend | 23946 | 394 | 1.49e-03 | 3.33e-04 | 2.75e-03 | 40.1 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.16e-03 | 5.15e-03 | 0.012 | 0.112 | 0.134 | 0.266 | 0.000 | 4.567 | 0.290 | 0.050 | 1082014|0 | 10 |
| Cash/NX | 75 | - | - | 6.36e-03 | - | 0.140 | - | 0.105 | - | - | - | - | - | - |
| Equip | 210 | - | - | 4.73e-03 | - | 0.101 | - | 0.142 | - | - | - | - | - | - |
| Etc | 63 | - | - | 5.28e-03 | - | 0.095 | - | 0.674 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.73e-03 | - | 0.050 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 5.76e-03 | - | 0.110 | - | 0.458 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.89e-04 | 9.60e-04 | 2.31e-03 | 0.018 | 0.024 | 0.000 | 0.000 | 0.000 | 0.017 | 1082014|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 8.02e-06 | 2.20e-05 | 1.08e-05 | 0.000 | 0.000 | 8.26e-07 | 2.34e-06 |
| quote_add_only | 2000 | 41345 | 5.89e-06 | 1.66e-05 | 1.10e-05 | 0.000 | 0.000 | 7.72e-07 | 2.26e-06 |
| quote_remove_only | 2000 | 23691 | 4.82e-06 | 1.44e-05 | 6.81e-06 | 0.000 | 0.000 | 6.36e-07 | 2.02e-06 |
| sale_with_removal | 2000 | 7075 | 1.04e-05 | 3.13e-05 | 1.62e-05 | 0.000 | 0.000 | 6.62e-07 | 1.98e-06 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.016 | -0.013 | 0.082 |
| Cash/NX block1 (h 3-6) | 1663 | 0.023 | 0.032 | 0.078 |
| Cash/NX block2 (h 6-9) | 823 | 0.024 | 0.023 | 0.066 |
| Cash/NX block3 (h 9-12) | 1570 | -9.20e-03 | -9.47e-04 | 0.066 |
| non-NX block0 (h 0-3) | 5796 | -0.014 | -6.60e-03 | 0.124 |
| non-NX block1 (h 3-6) | 4284 | 5.21e-03 | 0.016 | 0.123 |
| non-NX block2 (h 6-9) | 1797 | 0.058 | 0.046 | 0.133 |
| non-NX block3 (h 9-12) | 5306 | 1.40e-03 | 0.011 | 0.122 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
