# B0_owner_mean_std

dist: normal_mesos; eligible test sales: 22498; missing predictions: 0; predict time: 0.500 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 22498 | 0.104 | 27.0 | 0.152 | 42.0 | -0.026 | 0.012 | 0.098 | 73.2 | 94.3 | 6.089 | 3.911 | 13.6 | 0.969 | 0.130 |
| seen | 11807 | 0.107 | 27.9 | 0.150 | 41.3 | 2.24e-03 | 0.031 | 0.090 | 72.1 | 93.3 | 8.484 | 1.516 | 17.6 | 1.032 | 0.133 |
| sofs | 10691 | 0.101 | 26.1 | 0.155 | 42.9 | -0.058 | -0.011 | 0.108 | 74.4 | 95.4 | 4.077 | 6.557 | 9.232 | 0.899 | 0.126 |
| Etc | 8328 | 0.101 | 26.1 | 0.137 | 37.0 | -0.042 | -0.025 | 0.089 | 79.6 | 96.2 | 5.730 | 4.611 | 7.901 | 0.939 | 0.136 |
| Use | 3398 | 0.140 | 38.1 | 0.290 | 95.2 | -0.148 | -1.79e-03 | 0.279 | 74.3 | 92.9 | 19.1 | 2.972 | 15.2 | 1.622 | 0.147 |
| Cash/NX | 5296 | 0.104 | 27.0 | 0.118 | 31.3 | 0.091 | 0.096 | 0.018 | 58.0 | 91.5 | 17.7 | 1.341 | 27.7 | 0.687 | 0.116 |
| Equip | 5472 | 0.091 | 23.3 | 0.124 | 32.9 | -0.040 | -0.032 | 0.078 | 77.4 | 94.9 | 5.552 | 5.921 | 7.822 | 0.882 | 0.134 |
| Setup | 4 | 0.118 | 31.3 | 0.177 | 50.2 | 0.059 | -0.040 | 0.250 | 75.0 | 75.0 | 40.0 | 0.000 | 25.0 | 1.281 | 0.152 |
| no_fat_finger | 22457 | 0.104 | 26.9 | 0.150 | 41.1 | -0.026 | 0.012 | 0.097 | 73.3 | 94.4 | 6.193 | 3.807 | 13.6 | 0.946 | 0.130 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B1_median20 | 22498 | 416 | 0.040 | 0.014 | 0.081 | 42.3 | 0.000 |
| B2_spec_blend | 22498 | 416 | 0.041 | 0.015 | 0.083 | 35.6 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 0.000 | 5.79e-03 | 0.016 | 0.069 | 0.082 | 0.471 | 0.000 | 24.2 | 0.577 | 0.219 | 4080100 | 18 |
| Cash/NX | 78 | - | - | 4.21e-03 | - | 0.067 | - | 0.196 | - | - | - | - | - | - |
| Equip | 209 | - | - | 6.13e-03 | - | 0.065 | - | 0.490 | - | - | - | - | - | - |
| Etc | 67 | - | - | 6.13e-03 | - | 0.078 | - | 0.577 | - | - | - | - | - | - |
| Setup | 1 | - | - | 4.99e-03 | - | 0.112 | - | 1.469 | - | - | - | - | - | - |
| Use | 71 | - | - | 6.81e-03 | - | 0.084 | - | 0.603 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 0.000 | 2.77e-03 | 8.10e-03 | 0.034 | 0.045 | 0.387 | 23.5 | 0.481 | 0.467 | 1112215 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 8666 | 5.10e-04 | 3.79e-03 | 1.53e-03 | 0.600 | 0.000 | 2.51e-04 | 1.74e-03 |
| quote_add_only | 2000 | 38825 | 0.000 | 0.000 | 0.000 | 0.000 | 100.0 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 29031 | 0.000 | 0.000 | 0.000 | 0.000 | 100.0 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 9024 | 7.46e-04 | 4.30e-03 | 1.77e-03 | 0.500 | 0.000 | 2.73e-04 | 1.98e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1020 | 0.109 | 0.108 | 0.125 |
| Cash/NX block1 (h 3-6) | 1631 | 0.085 | 0.090 | 0.109 |
| Cash/NX block2 (h 6-9) | 1405 | 0.080 | 0.091 | 0.121 |
| Cash/NX block3 (h 9-12) | 1240 | 0.096 | 0.104 | 0.121 |
| non-NX block0 (h 0-3) | 2175 | -0.040 | -0.011 | 0.164 |
| non-NX block1 (h 3-6) | 5070 | -0.068 | -0.026 | 0.159 |
| non-NX block2 (h 6-9) | 5122 | -0.065 | -0.027 | 0.168 |
| non-NX block3 (h 9-12) | 4835 | -0.064 | -0.026 | 0.162 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds | n_refit | n_refit_fail | refit_max_abs_diff |
|---|---|---|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 21.3 | 5.000 | 0.000 | 0.000 |
