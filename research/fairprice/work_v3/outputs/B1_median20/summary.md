# B1_median20

dist: lognormal; eligible test sales: 22498; missing predictions: 0; predict time: 1.400 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 22498 | 0.079 | 20.0 | 0.113 | 29.7 | -2.50e-03 | 0.000 | 0.068 | 72.6 | 93.3 | 6.970 | 9.899 | 8.370 | 0.591 | 0.138 |
| seen | 11807 | 0.079 | 20.0 | 0.108 | 28.1 | 0.038 | 0.023 | 0.057 | 75.0 | 94.8 | 8.193 | 4.785 | 11.6 | 0.554 | 0.140 |
| sofs | 10691 | 0.079 | 20.0 | 0.119 | 31.4 | -0.047 | -0.022 | 0.080 | 70.1 | 91.6 | 5.621 | 15.5 | 4.789 | 0.631 | 0.137 |
| Etc | 8328 | 0.097 | 25.0 | 0.129 | 34.6 | -7.40e-03 | 0.000 | 0.082 | 69.7 | 92.2 | 4.866 | 11.0 | 10.0 | 0.654 | 0.142 |
| Use | 3398 | 0.085 | 21.6 | 0.128 | 34.3 | 7.42e-03 | 1.45e-05 | 0.080 | 67.4 | 92.5 | 4.832 | 11.6 | 9.388 | 0.684 | 0.132 |
| Cash/NX | 5296 | 0.046 | 11.1 | 0.070 | 17.4 | -5.81e-04 | 0.000 | 0.022 | 84.8 | 97.3 | 14.9 | 6.269 | 3.210 | 0.423 | 0.133 |
| Equip | 5472 | 0.090 | 23.0 | 0.120 | 32.0 | -3.18e-03 | 0.000 | 0.082 | 68.7 | 91.6 | 3.834 | 10.7 | 10.2 | 0.598 | 0.142 |
| Setup | 4 | 0.049 | 11.8 | 0.160 | 44.7 | 0.160 | 0.049 | 0.250 | 75.0 | 75.0 | 40.0 | 0.000 | 25.0 | 1.279 | 0.153 |
| no_fat_finger | 22457 | 0.079 | 20.0 | 0.109 | 28.6 | -2.44e-03 | 0.000 | 0.066 | 72.8 | 93.4 | 7.001 | 9.805 | 8.314 | 0.559 | 0.138 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 22498 | 416 | -0.040 | -0.081 | -0.014 | 57.7 | 0.000 |
| B2_spec_blend | 22498 | 416 | 1.18e-03 | 6.49e-04 | 1.68e-03 | 32.2 | 4.567 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 0.000 | 0.029 | 0.064 | 0.193 | 0.292 | 5.788 | 4.000 | 77.2 | 8.635 | 0.236 | 4080000 | 69 |
| Cash/NX | 78 | - | - | 0.023 | - | 0.231 | - | 4.997 | - | - | - | - | - | - |
| Equip | 209 | - | - | 0.024 | - | 0.156 | - | 4.340 | - | - | - | - | - | - |
| Etc | 67 | - | - | 0.049 | - | 0.533 | - | 11.5 | - | - | - | - | - | - |
| Setup | 1 | - | - | 0.000 | - | 1.60e-04 | - | 0.000 | - | - | - | - | - | - |
| Use | 71 | - | - | 0.029 | - | 0.204 | - | 5.583 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 0.000 | 3.69e-03 | 0.012 | 0.042 | 0.056 | 0.572 | 27.7 | 0.721 | 0.091 | 1002017 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 8666 | 0.000 | 0.028 | 7.61e-03 | 15.7 | 58.1 | 3.00e-04 | 2.51e-03 |
| quote_add_only | 2000 | 38825 | 0.000 | 0.000 | 0.000 | 0.000 | 100.0 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 29031 | 0.000 | 0.000 | 0.000 | 0.000 | 100.0 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 9024 | 0.000 | 0.026 | 7.74e-03 | 17.2 | 57.1 | 3.26e-04 | 2.66e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1020 | 0.019 | 0.012 | 0.074 |
| Cash/NX block1 (h 3-6) | 1631 | -9.38e-03 | 0.000 | 0.063 |
| Cash/NX block2 (h 6-9) | 1405 | -4.66e-03 | 2.17e-05 | 0.078 |
| Cash/NX block3 (h 9-12) | 1240 | -6.05e-04 | 0.000 | 0.065 |
| non-NX block0 (h 0-3) | 2175 | 0.022 | 1.09e-03 | 0.127 |
| non-NX block1 (h 3-6) | 5070 | -0.011 | 0.000 | 0.121 |
| non-NX block2 (h 6-9) | 5122 | -3.68e-03 | 0.000 | 0.135 |
| non-NX block3 (h 9-12) | 4835 | -4.98e-03 | 0.000 | 0.122 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds | n_refit | n_refit_fail | refit_max_abs_diff |
|---|---|---|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 31.9 | 5.000 | 0.000 | 0.000 |
