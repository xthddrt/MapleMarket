# tick_t15_sameweight

dist: lognormal; eligible test sales: 23946; missing predictions: 4805; predict time: 3.700 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 19141 | 0.074 | 18.6 | 0.108 | 28.2 | -6.38e-03 | 2.03e-03 | 0.052 | 70.0 | 92.4 | 1.907 | 11.8 | 8.354 | 0.544 | 0.121 |
| seen | 7201 | 0.073 | 18.3 | 0.105 | 27.4 | 0.052 | 0.039 | 0.048 | 72.2 | 94.3 | 6.667 | 3.333 | 14.1 | 0.520 | 0.127 |
| sofs | 11940 | 0.075 | 18.8 | 0.110 | 28.7 | -0.042 | -0.022 | 0.055 | 68.7 | 91.2 | 6.901 | 16.9 | 4.916 | 0.557 | 0.117 |
| Etc | 8634 | 0.093 | 23.7 | 0.129 | 34.6 | -0.010 | 6.60e-04 | 0.077 | 68.6 | 91.7 | 2.451 | 12.0 | 10.1 | 0.654 | 0.138 |
| Use | 3743 | 0.088 | 22.3 | 0.121 | 32.2 | 9.93e-03 | 0.015 | 0.065 | 70.7 | 93.0 | 2.706 | 9.431 | 9.164 | 0.616 | 0.138 |
| Cash/NX | 6763 | 0.053 | 13.0 | 0.073 | 18.4 | -0.011 | -3.75e-03 | 0.014 | 71.4 | 92.9 | 4.292 | 12.8 | 5.708 | 0.363 | 0.096 |
| Setup | 1 | 0.019 | 4.540 | 0.019 | 4.540 | -0.019 | -0.019 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.355 | 0.139 |
| no_fat_finger | 19106 | 0.074 | 18.5 | 0.105 | 27.3 | -5.77e-03 | 2.15e-03 | 0.051 | 70.1 | 92.5 | 1.893 | 11.7 | 8.312 | 0.513 | 0.121 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 19141 | 202 | -0.049 | -0.097 | -0.017 | 75.7 | 0.000 |
| B1_median20 | 19141 | 202 | -1.39e-03 | -2.27e-03 | -5.97e-04 | 61.4 | 0.000 |
| B2_spec_blend | 19141 | 202 | -1.48e-03 | -2.37e-03 | -5.85e-04 | 45.0 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 206 | 13108 | 2.02e-03 | 8.22e-03 | 0.013 | 0.188 | 0.197 | 0.039 | 0.000 | 2.913 | 0.061 | 0.025 | 4000008 | 72 |
| Cash/NX | 75 | - | - | 6.17e-03 | - | 0.183 | - | 0.000 | - | - | - | - | - | - |
| Etc | 63 | - | - | 0.011 | - | 0.250 | - | 0.111 | - | - | - | - | - | - |
| Setup | 1 | - | - | 4.26e-03 | - | 0.085 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 7.81e-03 | - | 0.177 | - | 0.015 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 206 | 13108 | 3.02e-05 | 2.73e-03 | 4.89e-03 | 0.037 | 0.043 | 0.015 | 0.485 | 0.023 | 9.85e-03 | 2040602 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 1647 | 11862 | 1.21e-05 | 3.28e-05 | 1.53e-05 | 0.000 | 0.000 | 5.68e-04 | 1.61e-03 |
| quote_add_only | 1476 | 41345 | 9.98e-06 | 3.10e-05 | 1.40e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 1383 | 23691 | 1.01e-05 | 2.89e-05 | 1.35e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 1438 | 7075 | 1.17e-05 | 3.00e-05 | 1.44e-05 | 0.000 | 0.000 | 5.22e-04 | 1.42e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.015 | -8.51e-03 | 0.081 |
| Cash/NX block1 (h 3-6) | 1663 | 8.19e-03 | 0.019 | 0.073 |
| Cash/NX block2 (h 6-9) | 823 | 1.96e-03 | 1.34e-03 | 0.060 |
| Cash/NX block3 (h 9-12) | 1570 | -0.030 | -0.014 | 0.068 |
| non-NX block0 (h 0-3) | 4278 | -0.014 | -1.44e-03 | 0.126 |
| non-NX block1 (h 3-6) | 3110 | 8.82e-03 | 0.019 | 0.124 |
| non-NX block2 (h 6-9) | 1241 | 0.041 | 0.024 | 0.131 |
| non-NX block3 (h 9-12) | 3749 | -0.019 | -5.73e-03 | 0.128 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
