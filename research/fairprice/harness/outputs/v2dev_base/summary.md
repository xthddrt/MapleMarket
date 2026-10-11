# v2dev_base

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 12.3 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.076 | 19.2 | 0.111 | 29.1 | -0.026 | -0.016 | 0.059 | 70.1 | 92.6 | 3.832 | 13.7 | 6.168 | 0.555 | 0.127 |
| seen | 9044 | 0.070 | 17.5 | 0.101 | 26.3 | 0.032 | 0.023 | 0.046 | 75.5 | 95.4 | 5.644 | 4.356 | 10.7 | 0.506 | 0.131 |
| sofs | 14902 | 0.079 | 20.0 | 0.117 | 30.8 | -0.061 | -0.043 | 0.067 | 66.9 | 90.9 | 9.313 | 19.3 | 3.389 | 0.585 | 0.123 |
| Etc | 8634 | 0.095 | 24.4 | 0.133 | 36.0 | -0.033 | -0.021 | 0.090 | 68.9 | 92.3 | 3.204 | 13.2 | 6.857 | 0.668 | 0.147 |
| Use | 3743 | 0.089 | 22.7 | 0.122 | 32.4 | -5.89e-04 | 6.89e-03 | 0.061 | 69.4 | 93.5 | 2.546 | 10.2 | 8.282 | 0.610 | 0.131 |
| Cash/NX | 6763 | 0.053 | 13.1 | 0.076 | 19.1 | -0.027 | -0.017 | 0.017 | 72.4 | 92.8 | 6.052 | 15.9 | 3.948 | 0.385 | 0.095 |
| Equip | 4805 | 0.078 | 19.7 | 0.110 | 29.0 | -0.032 | -0.023 | 0.062 | 69.5 | 91.9 | 4.110 | 14.1 | 6.410 | 0.551 | 0.126 |
| Setup | 1 | 0.025 | 5.869 | 0.025 | 5.869 | -0.025 | -0.025 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.349 | 0.136 |
| no_fat_finger | 23908 | 0.076 | 19.2 | 0.108 | 28.3 | -0.025 | -0.016 | 0.058 | 70.2 | 92.7 | 3.872 | 13.6 | 6.128 | 0.529 | 0.127 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.037 | -0.075 | -0.011 | 63.7 | 0.254 |
| B1_median20 | 23946 | 394 | 1.78e-03 | 6.08e-04 | 2.97e-03 | 52.0 | 0.000 |
| B2_spec_blend | 23946 | 394 | 1.86e-03 | 9.08e-04 | 2.93e-03 | 44.4 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.16e-03 | 0.010 | 0.016 | 0.173 | 0.174 | 0.173 | 0.000 | 13.5 | 0.274 | 0.059 | 1082014|0 | 9 |
| Cash/NX | 75 | - | - | 9.67e-03 | - | 0.209 | - | 0.088 | - | - | - | - | - | - |
| Equip | 210 | - | - | 0.011 | - | 0.171 | - | 0.241 | - | - | - | - | - | - |
| Etc | 63 | - | - | 9.15e-03 | - | 0.171 | - | 0.121 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.74e-03 | - | 0.046 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 9.21e-03 | - | 0.159 | - | 0.104 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 5.06e-05 | 2.81e-03 | 6.83e-03 | 0.038 | 0.044 | 0.117 | 7.452 | 0.145 | 0.058 | 1082027|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 1.87e-03 | 6.86e-03 | 2.84e-03 | 0.050 | 0.250 | 4.88e-04 | 1.96e-03 |
| quote_add_only | 2000 | 41345 | 1.02e-05 | 1.78e-04 | 1.04e-04 | 0.000 | 0.000 | 2.31e-07 | 4.06e-06 |
| quote_remove_only | 2000 | 23691 | 1.30e-05 | 1.72e-04 | 1.00e-04 | 0.000 | 0.150 | 3.21e-07 | 3.58e-06 |
| sale_with_removal | 2000 | 7075 | 1.78e-03 | 7.13e-03 | 2.81e-03 | 0.050 | 0.000 | 4.72e-04 | 1.76e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.048 | -0.043 | 0.088 |
| Cash/NX block1 (h 3-6) | 1663 | -6.65e-03 | 1.75e-03 | 0.072 |
| Cash/NX block2 (h 6-9) | 823 | -1.60e-03 | 1.31e-03 | 0.062 |
| Cash/NX block3 (h 9-12) | 1570 | -0.026 | -0.017 | 0.068 |
| non-NX block0 (h 0-3) | 5796 | -0.049 | -0.037 | 0.129 |
| non-NX block1 (h 3-6) | 4284 | -0.025 | -0.014 | 0.123 |
| non-NX block2 (h 6-9) | 1797 | 0.029 | 0.021 | 0.124 |
| non-NX block3 (h 9-12) | 5306 | -0.019 | -9.08e-03 | 0.121 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
