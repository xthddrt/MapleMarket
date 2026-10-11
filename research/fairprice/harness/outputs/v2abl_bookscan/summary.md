# v2abl_bookscan

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 17.9 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.077 | 19.4 | 0.109 | 28.6 | 5.55e-04 | 9.16e-03 | 0.053 | 69.7 | 92.8 | 2.166 | 10.7 | 9.509 | 0.543 | 0.125 |
| seen | 9044 | 0.078 | 19.7 | 0.109 | 28.6 | 0.057 | 0.047 | 0.052 | 70.5 | 94.0 | 6.605 | 3.395 | 15.5 | 0.530 | 0.128 |
| sofs | 14902 | 0.076 | 19.1 | 0.109 | 28.6 | -0.034 | -0.017 | 0.053 | 69.3 | 92.1 | 5.105 | 15.1 | 5.899 | 0.550 | 0.123 |
| Etc | 8634 | 0.094 | 24.1 | 0.131 | 35.1 | 2.38e-04 | 0.013 | 0.080 | 69.9 | 92.7 | 3.238 | 10.3 | 10.6 | 0.654 | 0.144 |
| Use | 3743 | 0.093 | 23.8 | 0.124 | 33.2 | 0.023 | 0.032 | 0.060 | 68.0 | 93.1 | 3.759 | 8.736 | 12.0 | 0.613 | 0.130 |
| Cash/NX | 6763 | 0.056 | 13.7 | 0.075 | 18.7 | -2.25e-03 | 7.89e-03 | 0.013 | 70.7 | 93.2 | 3.065 | 11.1 | 7.630 | 0.364 | 0.093 |
| Equip | 4805 | 0.076 | 19.1 | 0.107 | 28.0 | -0.012 | -4.15e-03 | 0.055 | 69.6 | 92.1 | 2.404 | 12.4 | 8.325 | 0.540 | 0.123 |
| Setup | 1 | 9.06e-03 | 2.109 | 9.06e-03 | 2.109 | -9.06e-03 | -9.06e-03 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.339 | 0.132 |
| no_fat_finger | 23908 | 0.077 | 19.3 | 0.106 | 27.8 | 1.16e-03 | 9.30e-03 | 0.051 | 69.9 | 92.9 | 2.153 | 10.6 | 9.474 | 0.517 | 0.125 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.039 | -0.077 | -0.013 | 64.5 | 0.254 |
| B1_median20 | 23946 | 394 | 9.31e-05 | -9.00e-04 | 1.08e-03 | 51.3 | 0.000 |
| B2_spec_blend | 23946 | 394 | 1.72e-04 | -9.02e-04 | 1.24e-03 | 44.4 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.07e-03 | 4.16e-03 | 9.62e-03 | 0.097 | 0.110 | 0.067 | 0.000 | 1.683 | 0.104 | 0.061 | 1082014|0 | 10 |
| Cash/NX | 75 | - | - | 5.97e-03 | - | 0.144 | - | 0.000 | - | - | - | - | - | - |
| Equip | 210 | - | - | 3.99e-03 | - | 0.088 | - | 0.088 | - | - | - | - | - | - |
| Etc | 63 | - | - | 3.78e-03 | - | 0.082 | - | 0.150 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.53e-03 | - | 0.036 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 3.87e-03 | - | 0.097 | - | 0.000 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.74e-04 | 7.94e-04 | 1.56e-03 | 0.016 | 0.020 | 0.000 | 0.000 | 0.000 | 0.017 | 1082014|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 7.47e-06 | 2.08e-05 | 1.01e-05 | 0.000 | 0.000 | 8.04e-07 | 2.16e-06 |
| quote_add_only | 2000 | 41345 | 5.40e-06 | 1.49e-05 | 1.02e-05 | 0.000 | 0.000 | 7.04e-07 | 2.05e-06 |
| quote_remove_only | 2000 | 23691 | 4.61e-06 | 1.26e-05 | 6.12e-06 | 0.000 | 0.000 | 5.76e-07 | 1.88e-06 |
| sale_with_removal | 2000 | 7075 | 9.92e-06 | 3.04e-05 | 1.59e-05 | 0.000 | 0.000 | 6.30e-07 | 1.84e-06 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.016 | -0.013 | 0.082 |
| Cash/NX block1 (h 3-6) | 1663 | 0.019 | 0.029 | 0.077 |
| Cash/NX block2 (h 6-9) | 823 | 0.020 | 0.022 | 0.064 |
| Cash/NX block3 (h 9-12) | 1570 | -0.012 | -2.51e-03 | 0.065 |
| non-NX block0 (h 0-3) | 5796 | -0.015 | -4.11e-03 | 0.122 |
| non-NX block1 (h 3-6) | 4284 | 4.09e-03 | 0.015 | 0.122 |
| non-NX block2 (h 6-9) | 1797 | 0.055 | 0.046 | 0.130 |
| non-NX block3 (h 9-12) | 5306 | -1.88e-04 | 9.98e-03 | 0.122 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
