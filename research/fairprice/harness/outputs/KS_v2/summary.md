# KS_v2

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 45.2 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.074 | 18.6 | 0.109 | 28.6 | -0.032 | -0.019 | 0.058 | 71.5 | 93.0 | 4.855 | 12.9 | 5.145 | 0.557 | 0.129 |
| seen | 9044 | 0.066 | 16.3 | 0.098 | 25.2 | 0.024 | 0.015 | 0.043 | 77.7 | 95.7 | 5.865 | 4.135 | 8.647 | 0.503 | 0.131 |
| sofs | 14902 | 0.079 | 20.0 | 0.116 | 30.7 | -0.065 | -0.045 | 0.068 | 67.8 | 91.3 | 8.279 | 18.3 | 3.020 | 0.590 | 0.127 |
| Etc | 8634 | 0.091 | 23.4 | 0.131 | 35.2 | -0.034 | -0.020 | 0.087 | 69.0 | 92.2 | 3.794 | 12.8 | 6.880 | 0.663 | 0.143 |
| Use | 3743 | 0.082 | 20.9 | 0.122 | 32.4 | -0.030 | -0.019 | 0.068 | 73.2 | 94.3 | 5.699 | 11.2 | 4.301 | 0.632 | 0.144 |
| Cash/NX | 6763 | 0.054 | 13.3 | 0.077 | 19.3 | -0.039 | -0.024 | 0.019 | 75.0 | 93.7 | 8.122 | 14.4 | 1.878 | 0.395 | 0.105 |
| Equip | 4805 | 0.077 | 19.3 | 0.107 | 27.9 | -0.018 | -0.010 | 0.055 | 69.8 | 92.2 | 2.945 | 12.6 | 7.284 | 0.536 | 0.124 |
| Setup | 1 | 0.013 | 3.151 | 0.013 | 3.151 | -0.013 | -0.013 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.315 | 0.123 |
| no_fat_finger | 23908 | 0.074 | 18.5 | 0.107 | 27.8 | -0.031 | -0.019 | 0.057 | 71.6 | 93.1 | 4.897 | 12.8 | 5.103 | 0.531 | 0.129 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.039 | -0.077 | -0.013 | 68.8 | 0.254 |
| B1_median20 | 23946 | 394 | 2.41e-04 | -8.54e-04 | 1.33e-03 | 60.2 | 0.000 |
| B2_spec_blend | 23946 | 394 | 3.20e-04 | -3.26e-04 | 9.60e-04 | 50.0 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 8.82e-04 | 3.99e-03 | 7.88e-03 | 0.090 | 0.102 | 0.067 | 0.000 | 3.125 | 0.095 | 0.063 | 1472005|0 | 5 |
| Cash/NX | 75 | - | - | 3.92e-03 | - | 0.122 | - | 0.030 | - | - | - | - | - | - |
| Equip | 210 | - | - | 4.31e-03 | - | 0.078 | - | 0.112 | - | - | - | - | - | - |
| Etc | 63 | - | - | 3.43e-03 | - | 0.070 | - | 0.033 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.96e-03 | - | 0.073 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 3.88e-03 | - | 0.101 | - | 0.000 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 2.76e-04 | 1.74e-03 | 3.82e-03 | 0.030 | 0.041 | 0.035 | 1.683 | 0.029 | 0.090 | 1112227 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 3.54e-06 | 1.07e-05 | 4.94e-06 | 0.000 | 0.000 | 1.29e-06 | 4.98e-06 |
| quote_add_only | 2000 | 41345 | 3.10e-06 | 9.71e-06 | 4.42e-06 | 0.000 | 0.000 | 1.17e-06 | 4.28e-06 |
| quote_remove_only | 2000 | 23691 | 2.56e-06 | 8.41e-06 | 3.82e-06 | 0.000 | 0.000 | 1.01e-06 | 3.65e-06 |
| sale_with_removal | 2000 | 7075 | 3.05e-06 | 8.27e-06 | 4.12e-06 | 0.000 | 0.000 | 1.01e-06 | 3.33e-06 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.051 | -0.044 | 0.088 |
| Cash/NX block1 (h 3-6) | 1663 | -0.025 | -7.67e-03 | 0.071 |
| Cash/NX block2 (h 6-9) | 823 | -0.014 | -2.87e-03 | 0.059 |
| Cash/NX block3 (h 9-12) | 1570 | -0.047 | -0.026 | 0.072 |
| non-NX block0 (h 0-3) | 5796 | -0.041 | -0.027 | 0.124 |
| non-NX block1 (h 3-6) | 4284 | -0.028 | -0.015 | 0.120 |
| non-NX block2 (h 6-9) | 1797 | 0.022 | 0.013 | 0.122 |
| non-NX block3 (h 9-12) | 5306 | -0.033 | -0.019 | 0.122 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 8.88e-16 | 165.8 |
