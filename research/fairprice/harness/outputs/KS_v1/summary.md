# KS_v1

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 57.2 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.074 | 18.5 | 0.109 | 28.7 | -0.033 | -0.020 | 0.058 | 71.5 | 92.9 | 4.855 | 13.1 | 5.145 | 0.558 | 0.128 |
| seen | 9044 | 0.065 | 16.1 | 0.097 | 25.1 | 0.024 | 0.015 | 0.043 | 77.8 | 95.7 | 5.820 | 4.180 | 8.724 | 0.501 | 0.130 |
| sofs | 14902 | 0.080 | 20.1 | 0.117 | 30.9 | -0.067 | -0.047 | 0.067 | 67.6 | 91.2 | 8.501 | 18.5 | 2.973 | 0.593 | 0.127 |
| Etc | 8634 | 0.092 | 23.5 | 0.131 | 35.2 | -0.034 | -0.021 | 0.086 | 68.9 | 92.1 | 4.200 | 12.8 | 6.903 | 0.664 | 0.143 |
| Use | 3743 | 0.082 | 20.7 | 0.122 | 32.5 | -0.033 | -0.022 | 0.067 | 73.4 | 94.3 | 5.699 | 11.3 | 4.301 | 0.634 | 0.144 |
| Cash/NX | 6763 | 0.054 | 13.2 | 0.077 | 19.4 | -0.041 | -0.025 | 0.020 | 74.8 | 93.6 | 8.270 | 15.1 | 1.730 | 0.398 | 0.107 |
| Equip | 4805 | 0.076 | 19.2 | 0.107 | 27.8 | -0.018 | -0.010 | 0.054 | 69.9 | 92.3 | 2.570 | 12.2 | 7.451 | 0.535 | 0.123 |
| Setup | 1 | 0.012 | 2.893 | 0.012 | 2.893 | -0.012 | -0.012 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.336 | 0.131 |
| no_fat_finger | 23908 | 0.074 | 18.5 | 0.107 | 27.8 | -0.032 | -0.020 | 0.057 | 71.6 | 93.1 | 4.897 | 13.0 | 5.103 | 0.532 | 0.128 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.038 | -0.076 | -0.012 | 69.8 | 0.000 |
| B1_median20 | 23946 | 394 | 4.17e-04 | -7.04e-04 | 1.51e-03 | 57.9 | 0.000 |
| B2_spec_blend | 23946 | 394 | 4.96e-04 | -9.28e-05 | 1.10e-03 | 50.0 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.00e-03 | 4.77e-03 | 9.89e-03 | 0.106 | 0.122 | 0.192 | 0.000 | 6.971 | 0.203 | 0.089 | 1002116|0 | 35 |
| Cash/NX | 75 | - | - | 3.82e-03 | - | 0.118 | - | 0.114 | - | - | - | - | - | - |
| Equip | 210 | - | - | 5.43e-03 | - | 0.097 | - | 0.314 | - | - | - | - | - | - |
| Etc | 63 | - | - | 4.33e-03 | - | 0.089 | - | 0.067 | - | - | - | - | - | - |
| Setup | 1 | - | - | 2.76e-03 | - | 0.089 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 4.84e-03 | - | 0.122 | - | 0.015 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 3.76e-04 | 2.43e-03 | 5.64e-03 | 0.041 | 0.060 | 0.097 | 4.087 | 0.100 | 0.113 | 1112227 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 3.97e-06 | 1.23e-05 | 5.85e-06 | 0.000 | 0.000 | 1.71e-06 | 6.50e-06 |
| quote_add_only | 2000 | 41345 | 3.53e-06 | 1.13e-05 | 5.24e-06 | 0.000 | 0.000 | 1.64e-06 | 5.62e-06 |
| quote_remove_only | 2000 | 23691 | 3.00e-06 | 1.02e-05 | 4.58e-06 | 0.000 | 0.000 | 1.38e-06 | 4.82e-06 |
| sale_with_removal | 2000 | 7075 | 3.51e-06 | 9.98e-06 | 4.89e-06 | 0.000 | 0.000 | 1.30e-06 | 4.51e-06 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.056 | -0.050 | 0.089 |
| Cash/NX block1 (h 3-6) | 1663 | -0.026 | -8.30e-03 | 0.071 |
| Cash/NX block2 (h 6-9) | 823 | -0.013 | -2.33e-03 | 0.059 |
| Cash/NX block3 (h 9-12) | 1570 | -0.046 | -0.025 | 0.072 |
| non-NX block0 (h 0-3) | 5796 | -0.043 | -0.030 | 0.124 |
| non-NX block1 (h 3-6) | 4284 | -0.028 | -0.015 | 0.120 |
| non-NX block2 (h 6-9) | 1797 | 0.021 | 0.012 | 0.121 |
| non-NX block3 (h 9-12) | 5306 | -0.033 | -0.019 | 0.122 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 8.88e-16 | 238.6 |
