# v3abl_noglide

dist: lognormal; eligible test sales: 22498; missing predictions: 0; predict time: 1.600 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 22498 | 0.075 | 18.9 | 0.111 | 29.2 | -2.69e-03 | 1.56e-03 | 0.060 | 69.7 | 91.6 | 1.768 | 11.3 | 9.454 | 0.568 | 0.125 |
| seen | 11807 | 0.074 | 18.5 | 0.106 | 27.5 | 0.038 | 0.027 | 0.047 | 72.7 | 94.1 | 5.359 | 4.641 | 12.9 | 0.523 | 0.129 |
| sofs | 10691 | 0.077 | 19.3 | 0.118 | 31.1 | -0.047 | -0.025 | 0.074 | 66.3 | 88.8 | 8.558 | 18.6 | 5.593 | 0.618 | 0.120 |
| Etc | 8328 | 0.091 | 23.2 | 0.127 | 34.0 | -3.34e-03 | 4.37e-03 | 0.074 | 67.7 | 91.7 | 1.499 | 11.4 | 10.6 | 0.639 | 0.132 |
| Use | 3398 | 0.088 | 22.5 | 0.127 | 33.9 | 0.012 | 0.014 | 0.069 | 69.5 | 92.4 | 1.978 | 10.2 | 9.123 | 0.667 | 0.135 |
| Cash/NX | 5296 | 0.042 | 10.1 | 0.069 | 17.1 | -0.015 | -6.22e-03 | 0.022 | 73.7 | 90.7 | 3.901 | 12.5 | 6.099 | 0.375 | 0.091 |
| Equip | 5472 | 0.086 | 21.9 | 0.119 | 31.5 | 7.66e-04 | 1.17e-03 | 0.071 | 68.9 | 91.7 | 1.685 | 10.5 | 11.1 | 0.585 | 0.138 |
| Setup | 4 | 0.056 | 13.7 | 0.165 | 46.1 | 0.138 | 0.029 | 0.250 | 75.0 | 75.0 | 40.0 | 0.000 | 25.0 | 1.231 | 0.142 |
| no_fat_finger | 22457 | 0.075 | 18.9 | 0.108 | 28.2 | -2.64e-03 | 1.65e-03 | 0.058 | 69.8 | 91.7 | 1.753 | 11.2 | 9.400 | 0.536 | 0.125 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 22498 | 416 | -0.041 | -0.083 | -0.016 | 62.7 | 0.000 |
| B1_median20 | 22498 | 416 | -1.46e-03 | -2.09e-03 | -8.11e-04 | 58.9 | 0.000 |
| B2_spec_blend | 22498 | 416 | -2.85e-04 | -8.36e-04 | 2.66e-04 | 47.8 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 1.28e-03 | 0.016 | 0.025 | 0.219 | 0.251 | 1.161 | 0.000 | 32.4 | 1.794 | 0.056 | 4020007 | 30 |
| Cash/NX | 78 | - | - | 0.011 | - | 0.260 | - | 0.141 | - | - | - | - | - | - |
| Equip | 209 | - | - | 0.014 | - | 0.157 | - | 0.461 | - | - | - | - | - | - |
| Etc | 67 | - | - | 0.022 | - | 0.374 | - | 4.337 | - | - | - | - | - | - |
| Setup | 1 | - | - | 4.07e-03 | - | 0.085 | - | 0.000 | - | - | - | - | - | - |
| Use | 71 | - | - | 0.017 | - | 0.268 | - | 1.365 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 0.000 | 2.11e-03 | 4.12e-03 | 0.025 | 0.029 | 0.014 | 0.469 | 0.022 | 0.014 | 1082000 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 8666 | 4.75e-03 | 0.014 | 6.20e-03 | 0.250 | 0.000 | 5.50e-04 | 1.63e-03 |
| quote_add_only | 2000 | 38825 | 1.03e-06 | 5.24e-06 | 6.27e-06 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 29031 | 1.08e-06 | 5.53e-06 | 3.35e-06 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 9024 | 4.25e-03 | 0.013 | 5.72e-03 | 0.600 | 0.000 | 5.27e-04 | 1.47e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1020 | 0.013 | 0.015 | 0.070 |
| Cash/NX block1 (h 3-6) | 1631 | -0.023 | -9.17e-03 | 0.063 |
| Cash/NX block2 (h 6-9) | 1405 | -0.024 | -7.67e-03 | 0.077 |
| Cash/NX block3 (h 9-12) | 1240 | -0.015 | -5.00e-03 | 0.065 |
| non-NX block0 (h 0-3) | 2175 | 0.024 | 0.018 | 0.126 |
| non-NX block1 (h 3-6) | 5070 | -6.21e-03 | -3.46e-04 | 0.119 |
| non-NX block2 (h 6-9) | 5122 | -3.43e-04 | 6.07e-03 | 0.133 |
| non-NX block3 (h 9-12) | 4835 | -6.64e-04 | 3.29e-03 | 0.120 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | n_refit | n_refit_fail | refit_max_abs_diff | seconds |
|---|---|---|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 5 | 0 | 0.000 | 37.1 |
