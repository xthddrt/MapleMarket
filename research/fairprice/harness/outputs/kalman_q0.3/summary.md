# kalman_q0.3

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 6.200 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.075 | 18.8 | 0.110 | 28.8 | -0.023 | -7.97e-03 | 0.059 | 71.2 | 92.9 | 3.978 | 13.1 | 6.022 | 0.558 | 0.139 |
| seen | 9044 | 0.071 | 17.8 | 0.103 | 26.6 | 0.037 | 0.032 | 0.047 | 75.8 | 95.7 | 5.909 | 4.091 | 10.4 | 0.510 | 0.149 |
| sofs | 14902 | 0.077 | 19.3 | 0.115 | 30.2 | -0.060 | -0.038 | 0.067 | 68.4 | 91.3 | 8.541 | 18.5 | 3.382 | 0.587 | 0.134 |
| Etc | 8634 | 0.094 | 24.3 | 0.133 | 35.9 | -0.027 | -0.012 | 0.090 | 73.2 | 94.3 | 3.931 | 11.1 | 6.069 | 0.674 | 0.167 |
| Use | 3743 | 0.088 | 22.5 | 0.125 | 33.2 | -0.024 | -4.35e-03 | 0.071 | 73.2 | 93.9 | 4.897 | 12.2 | 5.103 | 0.644 | 0.143 |
| Cash/NX | 6763 | 0.053 | 12.9 | 0.074 | 18.5 | -0.019 | -4.71e-03 | 0.017 | 67.9 | 90.6 | 6.383 | 16.4 | 5.974 | 0.376 | 0.083 |
| Equip | 4805 | 0.079 | 19.9 | 0.109 | 28.4 | -0.022 | -0.012 | 0.055 | 70.5 | 93.0 | 3.278 | 12.7 | 6.722 | 0.541 | 0.130 |
| Setup | 1 | 0.020 | 4.701 | 0.020 | 4.701 | -0.020 | -0.020 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.414 | 0.162 |
| no_fat_finger | 23908 | 0.075 | 18.8 | 0.107 | 28.0 | -0.022 | -7.86e-03 | 0.058 | 71.3 | 93.1 | 4.019 | 13.0 | 5.981 | 0.532 | 0.139 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.038 | -0.076 | -0.012 | 63.2 | 0.000 |
| B1_median20 | 23946 | 394 | 1.02e-03 | -2.10e-04 | 2.25e-03 | 52.0 | 0.000 |
| B2_spec_blend | 23946 | 394 | 1.10e-03 | 2.50e-04 | 2.00e-03 | 43.1 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 2.16e-03 | 0.014 | 0.024 | 0.253 | 0.272 | 1.068 | 0.000 | 36.3 | 1.481 | 0.077 | 1092000|+ | 7 |
| Cash/NX | 75 | - | - | 0.011 | - | 0.270 | - | 0.605 | - | - | - | - | - | - |
| Equip | 210 | - | - | 0.011 | - | 0.209 | - | 0.490 | - | - | - | - | - | - |
| Etc | 63 | - | - | 0.012 | - | 0.290 | - | 0.476 | - | - | - | - | - | - |
| Setup | 1 | - | - | 0.020 | - | 0.291 | - | 4.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 0.022 | - | 0.466 | - | 3.910 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 2.40e-04 | 2.82e-03 | 4.88e-03 | 0.042 | 0.048 | 0.011 | 0.721 | 0.017 | 0.020 | 5150000 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 2.29e-03 | 7.22e-03 | 3.20e-03 | 0.300 | 0.000 | 6.93e-04 | 1.84e-03 |
| quote_add_only | 2000 | 41345 | 1.59e-03 | 4.94e-03 | 2.20e-03 | 0.000 | 0.000 | 2.76e-05 | 1.94e-04 |
| quote_remove_only | 2000 | 23691 | 9.44e-09 | 3.38e-06 | 5.99e-07 | 0.000 | 0.000 | 5.27e-07 | 2.11e-06 |
| sale_with_removal | 2000 | 7075 | 2.65e-03 | 7.96e-03 | 3.68e-03 | 0.750 | 0.000 | 6.99e-04 | 1.95e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.036 | -0.027 | 0.083 |
| Cash/NX block1 (h 3-6) | 1663 | -1.95e-03 | 0.013 | 0.072 |
| Cash/NX block2 (h 6-9) | 823 | 6.43e-03 | 7.50e-03 | 0.061 |
| Cash/NX block3 (h 9-12) | 1570 | -0.019 | -4.55e-03 | 0.066 |
| non-NX block0 (h 0-3) | 5796 | -0.053 | -0.038 | 0.127 |
| non-NX block1 (h 3-6) | 4284 | -0.018 | -1.02e-03 | 0.123 |
| non-NX block2 (h 6-9) | 1797 | 0.030 | 0.027 | 0.124 |
| non-NX block3 (h 9-12) | 5306 | -0.019 | -2.42e-03 | 0.122 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 66.4 |
