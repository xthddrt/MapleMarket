# tick_t15_doubleweight

dist: lognormal; eligible test sales: 23946; missing predictions: 4805; predict time: 3.800 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 19141 | 0.074 | 18.5 | 0.108 | 28.2 | -6.08e-03 | 2.52e-03 | 0.052 | 70.1 | 92.5 | 1.986 | 11.9 | 8.343 | 0.543 | 0.121 |
| seen | 7201 | 0.073 | 18.2 | 0.105 | 27.5 | 0.053 | 0.041 | 0.048 | 72.3 | 94.5 | 6.681 | 3.319 | 14.2 | 0.521 | 0.127 |
| sofs | 11940 | 0.075 | 18.8 | 0.109 | 28.6 | -0.042 | -0.022 | 0.054 | 68.7 | 91.2 | 7.077 | 17.1 | 4.841 | 0.557 | 0.117 |
| Etc | 8634 | 0.093 | 23.8 | 0.129 | 34.6 | -9.03e-03 | 2.83e-03 | 0.077 | 68.8 | 91.7 | 2.601 | 11.9 | 10.2 | 0.653 | 0.138 |
| Use | 3743 | 0.087 | 22.3 | 0.121 | 32.3 | 0.010 | 0.017 | 0.063 | 70.2 | 93.1 | 2.530 | 9.538 | 9.137 | 0.615 | 0.137 |
| Cash/NX | 6763 | 0.052 | 12.8 | 0.073 | 18.4 | -0.011 | -3.98e-03 | 0.015 | 71.6 | 93.1 | 4.426 | 13.2 | 5.574 | 0.363 | 0.096 |
| Setup | 1 | 4.41e-03 | 1.020 | 4.41e-03 | 1.020 | -4.41e-03 | -4.41e-03 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.356 | 0.139 |
| no_fat_finger | 19106 | 0.074 | 18.5 | 0.105 | 27.2 | -5.48e-03 | 2.57e-03 | 0.050 | 70.2 | 92.6 | 1.971 | 11.8 | 8.301 | 0.512 | 0.121 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 19141 | 202 | -0.049 | -0.097 | -0.017 | 74.3 | 0.000 |
| B1_median20 | 19141 | 202 | -1.53e-03 | -2.40e-03 | -7.22e-04 | 60.4 | 0.000 |
| B2_spec_blend | 19141 | 202 | -1.63e-03 | -2.51e-03 | -7.30e-04 | 44.6 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 206 | 13108 | 1.96e-03 | 8.06e-03 | 0.013 | 0.184 | 0.192 | 0.024 | 0.000 | 1.942 | 0.038 | 0.025 | 4010101 | 8 |
| Cash/NX | 75 | - | - | 6.02e-03 | - | 0.176 | - | 0.000 | - | - | - | - | - | - |
| Etc | 63 | - | - | 0.010 | - | 0.244 | - | 0.079 | - | - | - | - | - | - |
| Setup | 1 | - | - | 4.28e-03 | - | 0.090 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 7.72e-03 | - | 0.171 | - | 0.000 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 206 | 13108 | 3.04e-05 | 2.73e-03 | 4.90e-03 | 0.037 | 0.043 | 0.015 | 0.485 | 0.023 | 0.012 | 5222001 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 1647 | 11862 | 1.19e-05 | 3.24e-05 | 1.51e-05 | 0.000 | 0.000 | 5.66e-04 | 1.61e-03 |
| quote_add_only | 1476 | 41345 | 9.81e-06 | 3.09e-05 | 1.38e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 1383 | 23691 | 9.97e-06 | 2.89e-05 | 1.33e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 1438 | 7075 | 1.15e-05 | 2.95e-05 | 1.42e-05 | 0.000 | 0.000 | 5.21e-04 | 1.40e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.019 | -0.013 | 0.081 |
| Cash/NX block1 (h 3-6) | 1663 | 7.48e-03 | 0.018 | 0.073 |
| Cash/NX block2 (h 6-9) | 823 | 4.23e-03 | 3.22e-03 | 0.060 |
| Cash/NX block3 (h 9-12) | 1570 | -0.026 | -0.011 | 0.067 |
| non-NX block0 (h 0-3) | 4278 | -0.013 | -6.70e-04 | 0.126 |
| non-NX block1 (h 3-6) | 3110 | 8.89e-03 | 0.019 | 0.124 |
| non-NX block2 (h 6-9) | 1241 | 0.043 | 0.027 | 0.131 |
| non-NX block3 (h 9-12) | 3749 | -0.017 | -3.77e-03 | 0.128 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
