# B1_median20

dist: lognormal; eligible test sales: 22013; missing predictions: 0; predict time: 2.200 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 22013 | 0.079 | 20.0 | 0.111 | 29.1 | -3.58e-03 | 0.000 | 0.063 | 72.6 | 93.4 | 7.044 | 10.1 | 8.172 | 0.580 | 0.137 |
| seen | 11559 | 0.079 | 19.9 | 0.106 | 27.5 | 0.037 | 0.023 | 0.053 | 74.8 | 95.0 | 8.271 | 4.853 | 11.5 | 0.544 | 0.139 |
| sofs | 10454 | 0.079 | 20.0 | 0.117 | 30.8 | -0.049 | -0.022 | 0.075 | 70.2 | 91.8 | 5.841 | 15.8 | 4.458 | 0.621 | 0.136 |
| Etc | 8328 | 0.097 | 25.0 | 0.129 | 34.6 | -7.40e-03 | 0.000 | 0.082 | 69.7 | 92.2 | 4.866 | 11.0 | 10.0 | 0.654 | 0.142 |
| Use | 3398 | 0.085 | 21.6 | 0.128 | 34.3 | 7.42e-03 | 1.45e-05 | 0.080 | 67.4 | 92.5 | 4.832 | 11.6 | 9.388 | 0.684 | 0.132 |
| Cash/NX | 5296 | 0.046 | 11.1 | 0.070 | 17.4 | -5.81e-04 | 0.000 | 0.022 | 84.8 | 97.3 | 14.9 | 6.269 | 3.210 | 0.423 | 0.133 |
| Equip | 4987 | 0.082 | 20.7 | 0.112 | 29.6 | -8.00e-03 | 0.000 | 0.065 | 68.2 | 92.2 | 3.856 | 11.5 | 9.485 | 0.553 | 0.132 |
| Setup | 4 | 0.049 | 11.8 | 0.160 | 44.7 | 0.160 | 0.049 | 0.250 | 75.0 | 75.0 | 40.0 | 0.000 | 25.0 | 1.279 | 0.153 |
| no_fat_finger | 21973 | 0.079 | 20.0 | 0.107 | 28.1 | -3.57e-03 | 0.000 | 0.062 | 72.7 | 93.6 | 7.076 | 9.980 | 8.115 | 0.548 | 0.137 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 22013 | 460 | -0.040 | -0.084 | -0.014 | 56.5 | 0.000 |
| B2_spec_blend | 22013 | 460 | 1.22e-03 | 7.01e-04 | 1.74e-03 | 35.9 | 4.565 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 474 | 29146 | 0.000 | 0.027 | 0.062 | 0.166 | 0.256 | 5.104 | 3.000 | 73.8 | 7.754 | 0.236 | 4080000 | 69 |
| Cash/NX | 78 | - | - | 0.023 | - | 0.231 | - | 4.997 | - | - | - | - | - | - |
| Equip | 257 | - | - | 0.023 | - | 0.127 | - | 3.348 | - | - | - | - | - | - |
| Etc | 67 | - | - | 0.049 | - | 0.533 | - | 11.5 | - | - | - | - | - | - |
| Setup | 1 | - | - | 0.000 | - | 1.60e-04 | - | 0.000 | - | - | - | - | - | - |
| Use | 71 | - | - | 0.029 | - | 0.204 | - | 5.583 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 474 | 29146 | 0.000 | 3.61e-03 | 0.012 | 0.041 | 0.052 | 0.514 | 28.1 | 0.655 | 0.091 | 1002017|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 8564 | 0.000 | 0.026 | 7.66e-03 | 17.1 | 58.0 | 2.90e-04 | 2.74e-03 |
| quote_add_only | 2000 | 37935 | 0.000 | 0.000 | 0.000 | 0.000 | 100.0 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 28525 | 0.000 | 0.000 | 0.000 | 0.000 | 100.0 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 8824 | 0.000 | 0.026 | 7.44e-03 | 15.8 | 55.6 | 3.40e-04 | 2.82e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1020 | 0.019 | 0.012 | 0.074 |
| Cash/NX block1 (h 3-6) | 1631 | -9.38e-03 | 0.000 | 0.063 |
| Cash/NX block2 (h 6-9) | 1405 | -4.66e-03 | 2.17e-05 | 0.078 |
| Cash/NX block3 (h 9-12) | 1240 | -6.05e-04 | 0.000 | 0.065 |
| non-NX block0 (h 0-3) | 2093 | 0.020 | 1.09e-03 | 0.124 |
| non-NX block1 (h 3-6) | 4926 | -0.012 | 0.000 | 0.119 |
| non-NX block2 (h 6-9) | 4967 | -6.27e-03 | 0.000 | 0.133 |
| non-NX block3 (h 9-12) | 4731 | -5.41e-03 | 0.000 | 0.119 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds | n_refit | n_refit_fail | refit_max_abs_diff |
|---|---|---|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 47.8 | 5.000 | 0.000 | 0.000 |
