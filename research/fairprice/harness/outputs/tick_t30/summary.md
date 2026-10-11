# tick_t30

dist: lognormal; eligible test sales: 23946; missing predictions: 4805; predict time: 2.500 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 19141 | 0.074 | 18.6 | 0.108 | 28.2 | -6.62e-03 | 1.80e-03 | 0.053 | 70.0 | 92.4 | 1.881 | 11.8 | 8.333 | 0.544 | 0.121 |
| seen | 7201 | 0.073 | 18.2 | 0.105 | 27.4 | 0.052 | 0.038 | 0.048 | 72.3 | 94.4 | 6.681 | 3.319 | 14.0 | 0.520 | 0.127 |
| sofs | 11940 | 0.075 | 18.8 | 0.110 | 28.7 | -0.042 | -0.022 | 0.056 | 68.6 | 91.2 | 6.901 | 16.9 | 4.908 | 0.558 | 0.117 |
| Etc | 8634 | 0.092 | 23.7 | 0.129 | 34.7 | -0.010 | 4.74e-04 | 0.077 | 68.7 | 91.7 | 2.381 | 12.0 | 10.0 | 0.654 | 0.138 |
| Use | 3743 | 0.088 | 22.3 | 0.121 | 32.2 | 9.42e-03 | 0.016 | 0.065 | 70.7 | 93.1 | 2.733 | 9.431 | 9.084 | 0.615 | 0.138 |
| Cash/NX | 6763 | 0.053 | 13.0 | 0.073 | 18.4 | -0.011 | -3.72e-03 | 0.014 | 71.2 | 92.9 | 4.248 | 12.8 | 5.752 | 0.363 | 0.096 |
| Setup | 1 | 0.018 | 4.342 | 0.018 | 4.342 | -0.018 | -0.018 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.356 | 0.139 |
| no_fat_finger | 19106 | 0.074 | 18.5 | 0.105 | 27.3 | -6.01e-03 | 1.92e-03 | 0.051 | 70.1 | 92.6 | 1.866 | 11.7 | 8.291 | 0.513 | 0.121 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 19141 | 202 | -0.049 | -0.097 | -0.017 | 75.7 | 0.000 |
| B1_median20 | 19141 | 202 | -1.39e-03 | -2.28e-03 | -5.97e-04 | 59.9 | 0.000 |
| B2_spec_blend | 19141 | 202 | -1.49e-03 | -2.37e-03 | -5.93e-04 | 44.1 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 206 | 13108 | 2.03e-03 | 8.18e-03 | 0.013 | 0.188 | 0.198 | 0.039 | 0.000 | 2.913 | 0.061 | 0.025 | 4000008 | 72 |
| Cash/NX | 75 | - | - | 6.13e-03 | - | 0.183 | - | 0.000 | - | - | - | - | - | - |
| Etc | 63 | - | - | 0.011 | - | 0.250 | - | 0.111 | - | - | - | - | - | - |
| Setup | 1 | - | - | 3.80e-03 | - | 0.082 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 7.71e-03 | - | 0.178 | - | 0.015 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 206 | 13108 | 3.15e-05 | 2.73e-03 | 4.88e-03 | 0.037 | 0.043 | 0.015 | 0.485 | 0.023 | 9.87e-03 | 2040602 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 1647 | 11862 | 1.20e-05 | 3.27e-05 | 1.54e-05 | 0.000 | 0.000 | 5.71e-04 | 1.62e-03 |
| quote_add_only | 1476 | 41345 | 1.00e-05 | 3.10e-05 | 1.39e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 1383 | 23691 | 1.01e-05 | 2.90e-05 | 1.35e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 1438 | 7075 | 1.15e-05 | 2.99e-05 | 1.44e-05 | 0.000 | 0.000 | 5.20e-04 | 1.42e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.015 | -8.52e-03 | 0.081 |
| Cash/NX block1 (h 3-6) | 1663 | 8.04e-03 | 0.018 | 0.073 |
| Cash/NX block2 (h 6-9) | 823 | 1.96e-03 | 1.63e-03 | 0.060 |
| Cash/NX block3 (h 9-12) | 1570 | -0.030 | -0.014 | 0.068 |
| non-NX block0 (h 0-3) | 4278 | -0.015 | -2.23e-03 | 0.126 |
| non-NX block1 (h 3-6) | 3110 | 8.70e-03 | 0.019 | 0.124 |
| non-NX block2 (h 6-9) | 1241 | 0.041 | 0.024 | 0.131 |
| non-NX block3 (h 9-12) | 3749 | -0.019 | -6.28e-03 | 0.128 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
