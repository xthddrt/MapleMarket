# KS_v3_smoothest

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 45.6 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.074 | 18.6 | 0.109 | 28.6 | -0.031 | -0.019 | 0.058 | 72.1 | 93.2 | 4.959 | 12.6 | 5.041 | 0.557 | 0.131 |
| seen | 9044 | 0.066 | 16.4 | 0.098 | 25.3 | 0.024 | 0.015 | 0.044 | 78.1 | 95.7 | 6.019 | 3.981 | 8.470 | 0.505 | 0.133 |
| sofs | 14902 | 0.079 | 20.0 | 0.116 | 30.7 | -0.064 | -0.044 | 0.067 | 68.5 | 91.6 | 7.776 | 17.8 | 2.959 | 0.589 | 0.129 |
| Etc | 8634 | 0.092 | 23.5 | 0.131 | 35.2 | -0.034 | -0.019 | 0.087 | 69.9 | 92.5 | 4.153 | 12.5 | 6.648 | 0.663 | 0.145 |
| Use | 3743 | 0.083 | 21.0 | 0.122 | 32.4 | -0.027 | -0.017 | 0.065 | 73.8 | 94.5 | 5.725 | 10.4 | 4.275 | 0.632 | 0.147 |
| Cash/NX | 6763 | 0.054 | 13.3 | 0.076 | 19.3 | -0.038 | -0.023 | 0.019 | 75.2 | 93.8 | 8.122 | 14.0 | 1.878 | 0.395 | 0.107 |
| Equip | 4805 | 0.077 | 19.4 | 0.107 | 27.9 | -0.019 | -0.011 | 0.056 | 70.3 | 92.4 | 2.945 | 12.3 | 7.201 | 0.537 | 0.126 |
| Setup | 1 | 0.014 | 3.236 | 0.014 | 3.236 | -0.014 | -0.014 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.319 | 0.124 |
| no_fat_finger | 23908 | 0.074 | 18.5 | 0.107 | 27.8 | -0.030 | -0.019 | 0.057 | 72.2 | 93.3 | 5.002 | 12.5 | 4.998 | 0.531 | 0.131 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.039 | -0.077 | -0.013 | 69.5 | 0.254 |
| B1_median20 | 23946 | 394 | 2.62e-04 | -8.35e-04 | 1.38e-03 | 59.4 | 0.000 |
| B2_spec_blend | 23946 | 394 | 3.41e-04 | -3.46e-04 | 1.02e-03 | 50.5 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 8.26e-04 | 3.68e-03 | 6.78e-03 | 0.080 | 0.091 | 0.033 | 0.000 | 2.163 | 0.050 | 0.045 | 1402004|0 | 22 |
| Cash/NX | 75 | - | - | 3.86e-03 | - | 0.121 | - | 0.013 | - | - | - | - | - | - |
| Equip | 210 | - | - | 3.88e-03 | - | 0.067 | - | 0.056 | - | - | - | - | - | - |
| Etc | 63 | - | - | 3.04e-03 | - | 0.063 | - | 0.016 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.64e-03 | - | 0.062 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 3.59e-03 | - | 0.092 | - | 0.000 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 2.54e-04 | 1.59e-03 | 3.47e-03 | 0.025 | 0.039 | 0.050 | 1.683 | 0.033 | 0.100 | 1082014|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 3.31e-06 | 9.81e-06 | 4.48e-06 | 0.000 | 0.000 | 1.11e-06 | 4.35e-06 |
| quote_add_only | 2000 | 41345 | 2.82e-06 | 8.79e-06 | 3.98e-06 | 0.000 | 0.000 | 1.01e-06 | 3.85e-06 |
| quote_remove_only | 2000 | 23691 | 2.29e-06 | 7.33e-06 | 3.44e-06 | 0.000 | 0.000 | 9.00e-07 | 3.30e-06 |
| sale_with_removal | 2000 | 7075 | 2.77e-06 | 7.59e-06 | 3.72e-06 | 0.000 | 0.000 | 8.95e-07 | 2.89e-06 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.049 | -0.042 | 0.088 |
| Cash/NX block1 (h 3-6) | 1663 | -0.024 | -7.90e-03 | 0.071 |
| Cash/NX block2 (h 6-9) | 823 | -0.013 | -2.98e-03 | 0.059 |
| Cash/NX block3 (h 9-12) | 1570 | -0.047 | -0.026 | 0.072 |
| non-NX block0 (h 0-3) | 5796 | -0.040 | -0.026 | 0.124 |
| non-NX block1 (h 3-6) | 4284 | -0.029 | -0.015 | 0.120 |
| non-NX block2 (h 6-9) | 1797 | 0.022 | 0.013 | 0.122 |
| non-NX block3 (h 9-12) | 5306 | -0.032 | -0.018 | 0.122 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 1.78e-15 | 164.5 |
