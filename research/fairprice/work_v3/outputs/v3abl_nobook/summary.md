# v3abl_nobook

dist: lognormal; eligible test sales: 22498; missing predictions: 0; predict time: 0.600 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 22498 | 0.075 | 18.9 | 0.112 | 29.5 | -4.85e-03 | -8.84e-04 | 0.061 | 70.0 | 91.8 | 1.501 | 11.4 | 8.961 | 0.571 | 0.127 |
| seen | 11807 | 0.074 | 18.5 | 0.106 | 27.7 | 0.035 | 0.025 | 0.049 | 73.3 | 94.4 | 5.266 | 4.734 | 12.2 | 0.525 | 0.132 |
| sofs | 10691 | 0.077 | 19.4 | 0.119 | 31.5 | -0.049 | -0.029 | 0.075 | 66.4 | 88.8 | 8.754 | 18.8 | 5.341 | 0.622 | 0.122 |
| Etc | 8328 | 0.091 | 23.4 | 0.128 | 34.2 | -5.63e-03 | 2.95e-03 | 0.074 | 67.9 | 92.1 | 1.647 | 11.3 | 9.942 | 0.640 | 0.135 |
| Use | 3398 | 0.088 | 22.5 | 0.128 | 34.2 | 9.91e-03 | 0.011 | 0.071 | 70.2 | 92.6 | 2.172 | 10.3 | 8.858 | 0.672 | 0.138 |
| Cash/NX | 5296 | 0.042 | 10.1 | 0.070 | 17.5 | -0.017 | -9.92e-03 | 0.023 | 73.9 | 90.4 | 4.090 | 13.2 | 5.910 | 0.380 | 0.093 |
| Equip | 5472 | 0.087 | 22.2 | 0.120 | 31.9 | -7.81e-04 | 5.71e-04 | 0.072 | 69.3 | 92.1 | 1.776 | 10.4 | 10.5 | 0.588 | 0.142 |
| Setup | 4 | 0.065 | 16.2 | 0.165 | 46.3 | 0.100 | -5.27e-03 | 0.250 | 75.0 | 75.0 | 40.0 | 0.000 | 25.0 | 1.130 | 0.144 |
| no_fat_finger | 22457 | 0.075 | 18.9 | 0.109 | 28.5 | -4.80e-03 | -8.35e-04 | 0.060 | 70.1 | 91.9 | 1.486 | 11.3 | 8.906 | 0.539 | 0.127 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 22498 | 416 | -0.040 | -0.082 | -0.015 | 61.5 | 0.000 |
| B1_median20 | 22498 | 416 | -4.62e-04 | -1.10e-03 | 2.33e-04 | 54.1 | 0.000 |
| B2_spec_blend | 22498 | 416 | 7.15e-04 | 5.43e-05 | 1.36e-03 | 42.8 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 1.49e-03 | 7.11e-03 | 0.011 | 0.147 | 0.157 | 0.022 | 0.000 | 1.408 | 0.030 | 0.028 | 4000025 | 33 |
| Cash/NX | 78 | - | - | 5.48e-03 | - | 0.161 | - | 0.000 | - | - | - | - | - | - |
| Equip | 209 | - | - | 5.95e-03 | - | 0.107 | - | 0.000 | - | - | - | - | - | - |
| Etc | 67 | - | - | 0.010 | - | 0.235 | - | 0.112 | - | - | - | - | - | - |
| Setup | 1 | - | - | 3.97e-03 | - | 0.069 | - | 0.000 | - | - | - | - | - | - |
| Use | 71 | - | - | 7.87e-03 | - | 0.182 | - | 0.028 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 0.000 | 2.16e-03 | 4.19e-03 | 0.025 | 0.030 | 0.014 | 0.469 | 0.022 | 0.014 | 1082000 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 8666 | 1.09e-05 | 3.11e-05 | 1.41e-05 | 0.000 | 0.000 | 5.63e-04 | 1.64e-03 |
| quote_add_only | 2000 | 38825 | 7.75e-06 | 2.57e-05 | 1.13e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 29031 | 7.35e-06 | 2.66e-05 | 1.11e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 9024 | 9.94e-06 | 2.91e-05 | 1.31e-05 | 0.000 | 0.000 | 5.34e-04 | 1.48e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1020 | 0.016 | 0.016 | 0.072 |
| Cash/NX block1 (h 3-6) | 1631 | -0.027 | -0.015 | 0.065 |
| Cash/NX block2 (h 6-9) | 1405 | -0.028 | -0.013 | 0.078 |
| Cash/NX block3 (h 9-12) | 1240 | -0.019 | -7.84e-03 | 0.065 |
| non-NX block0 (h 0-3) | 2175 | 0.025 | 0.019 | 0.127 |
| non-NX block1 (h 3-6) | 5070 | -0.010 | -3.76e-03 | 0.120 |
| non-NX block2 (h 6-9) | 5122 | -1.71e-03 | 5.88e-03 | 0.134 |
| non-NX block3 (h 9-12) | 4835 | -1.97e-03 | 3.29e-04 | 0.121 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | n_refit | n_refit_fail | refit_max_abs_diff | seconds |
|---|---|---|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 5 | 0 | 0.000 | 35.7 |
