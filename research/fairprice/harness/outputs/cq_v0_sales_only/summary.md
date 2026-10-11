# cq_v0_sales_only

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 2.700 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.079 | 20.0 | 0.111 | 29.1 | 0.011 | 0.020 | 0.053 | 69.1 | 92.7 | 2.984 | 9.663 | 10.8 | 0.545 | 0.127 |
| seen | 9044 | 0.083 | 21.0 | 0.114 | 30.1 | 0.066 | 0.057 | 0.054 | 68.1 | 93.4 | 7.050 | 3.229 | 17.0 | 0.544 | 0.130 |
| sofs | 14902 | 0.077 | 19.4 | 0.109 | 28.4 | -0.022 | -5.96e-03 | 0.052 | 69.7 | 92.3 | 3.569 | 13.6 | 6.972 | 0.545 | 0.125 |
| Etc | 8634 | 0.094 | 24.0 | 0.130 | 35.0 | 4.57e-03 | 0.017 | 0.078 | 68.4 | 91.9 | 2.576 | 10.5 | 11.4 | 0.655 | 0.140 |
| Use | 3743 | 0.096 | 24.7 | 0.129 | 34.7 | 0.040 | 0.047 | 0.066 | 69.2 | 94.1 | 4.737 | 6.359 | 12.0 | 0.630 | 0.147 |
| Cash/NX | 6763 | 0.059 | 14.6 | 0.077 | 19.4 | 0.013 | 0.023 | 0.011 | 70.0 | 93.7 | 4.638 | 9.197 | 9.744 | 0.359 | 0.094 |
| Equip | 4805 | 0.078 | 19.8 | 0.109 | 28.4 | -2.50e-03 | 2.33e-03 | 0.054 | 69.0 | 91.6 | 2.258 | 11.3 | 10.2 | 0.542 | 0.127 |
| Setup | 1 | 0.010 | 2.396 | 0.010 | 2.396 | -0.010 | -0.010 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.327 | 0.127 |
| no_fat_finger | 23908 | 0.079 | 19.9 | 0.108 | 28.2 | 0.012 | 0.020 | 0.051 | 69.2 | 92.9 | 2.973 | 9.570 | 10.7 | 0.519 | 0.127 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.037 | -0.075 | -0.011 | 61.9 | 0.000 |
| B1_median20 | 23946 | 394 | 1.72e-03 | 6.74e-04 | 2.82e-03 | 43.1 | 0.000 |
| B2_spec_blend | 23946 | 394 | 1.80e-03 | 6.15e-04 | 3.07e-03 | 39.1 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 0.000 | 0.010 | 0.019 | 0.152 | 0.150 | 0.711 | 0.000 | 29.1 | 0.676 | 0.101 | 1007147 | 2 |
| Cash/NX | 75 | - | - | 9.61e-03 | - | 0.210 | - | 0.751 | - | - | - | - | - | - |
| Equip | 210 | - | - | 0.011 | - | 0.113 | - | 0.801 | - | - | - | - | - | - |
| Etc | 63 | - | - | 0.010 | - | 0.174 | - | 0.501 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.34e-03 | - | 0.036 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 0.011 | - | 0.164 | - | 0.594 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 5.13e-05 | 2.60e-03 | 4.83e-03 | 0.028 | 0.038 | 0.000 | 0.000 | 0.000 | 0.013 | 2040001 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 2.08e-03 | 7.71e-03 | 3.27e-03 | 0.500 | 0.350 | 9.60e-04 | 2.07e-03 |
| quote_add_only | 2000 | 41345 | 0.000 | 3.31e-06 | 5.16e-07 | 0.000 | 86.0 | 1.35e-07 | 4.50e-07 |
| quote_remove_only | 2000 | 23691 | 0.000 | 3.58e-06 | 6.28e-07 | 0.000 | 83.2 | 1.35e-07 | 4.56e-07 |
| sale_with_removal | 2000 | 7075 | 1.88e-03 | 7.42e-03 | 3.06e-03 | 0.250 | 0.100 | 8.89e-04 | 1.93e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -5.57e-03 | 1.08e-03 | 0.081 |
| Cash/NX block1 (h 3-6) | 1663 | 0.030 | 0.040 | 0.080 |
| Cash/NX block2 (h 6-9) | 823 | 0.040 | 0.042 | 0.072 |
| Cash/NX block3 (h 9-12) | 1570 | 0.011 | 0.018 | 0.070 |
| non-NX block0 (h 0-3) | 5796 | -8.02e-03 | -1.47e-03 | 0.122 |
| non-NX block1 (h 3-6) | 4284 | 0.011 | 0.021 | 0.123 |
| non-NX block2 (h 6-9) | 1797 | 0.062 | 0.052 | 0.134 |
| non-NX block3 (h 9-12) | 5306 | 0.012 | 0.021 | 0.124 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 67.5 |
