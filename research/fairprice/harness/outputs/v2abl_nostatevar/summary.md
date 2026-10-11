# v2abl_nostatevar

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 6.400 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.076 | 19.2 | 0.109 | 28.6 | 2.53e-04 | 8.86e-03 | 0.053 | 70.9 | 93.4 | 2.357 | 10.3 | 8.707 | 0.544 | 0.129 |
| seen | 9044 | 0.078 | 19.7 | 0.109 | 28.6 | 0.057 | 0.047 | 0.052 | 71.9 | 94.5 | 6.816 | 3.184 | 14.4 | 0.532 | 0.133 |
| sofs | 14902 | 0.075 | 19.0 | 0.109 | 28.6 | -0.034 | -0.017 | 0.054 | 70.3 | 92.7 | 4.766 | 14.6 | 5.234 | 0.551 | 0.125 |
| Etc | 8634 | 0.093 | 24.0 | 0.130 | 35.0 | 2.54e-04 | 0.012 | 0.079 | 71.3 | 93.8 | 3.447 | 9.602 | 9.937 | 0.654 | 0.148 |
| Use | 3743 | 0.094 | 24.1 | 0.125 | 33.4 | 0.026 | 0.034 | 0.062 | 69.0 | 93.3 | 3.652 | 8.255 | 11.4 | 0.615 | 0.131 |
| Cash/NX | 6763 | 0.055 | 13.5 | 0.075 | 18.7 | -4.35e-03 | 6.53e-03 | 0.013 | 72.1 | 93.8 | 3.775 | 10.8 | 6.225 | 0.365 | 0.096 |
| Equip | 4805 | 0.077 | 19.3 | 0.108 | 28.1 | -0.013 | -6.05e-03 | 0.056 | 69.9 | 92.3 | 2.383 | 12.4 | 7.929 | 0.542 | 0.124 |
| Setup | 1 | 3.69e-03 | 0.852 | 3.69e-03 | 0.852 | -3.69e-03 | -3.69e-03 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.345 | 0.135 |
| no_fat_finger | 23908 | 0.076 | 19.1 | 0.106 | 27.8 | 8.58e-04 | 8.94e-03 | 0.052 | 71.0 | 93.6 | 2.377 | 10.2 | 8.671 | 0.518 | 0.129 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.039 | -0.077 | -0.013 | 62.4 | 0.254 |
| B1_median20 | 23946 | 394 | 1.76e-04 | -7.84e-04 | 1.15e-03 | 51.3 | 0.000 |
| B2_spec_blend | 23946 | 394 | 2.55e-04 | -7.66e-04 | 1.32e-03 | 43.7 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.07e-03 | 4.00e-03 | 8.94e-03 | 0.097 | 0.109 | 0.054 | 0.000 | 1.683 | 0.087 | 0.052 | 1082014|0 | 11 |
| Cash/NX | 75 | - | - | 5.69e-03 | - | 0.137 | - | 0.000 | - | - | - | - | - | - |
| Equip | 210 | - | - | 4.00e-03 | - | 0.091 | - | 0.083 | - | - | - | - | - | - |
| Etc | 63 | - | - | 3.44e-03 | - | 0.078 | - | 0.065 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.23e-03 | - | 0.032 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 3.76e-03 | - | 0.093 | - | 0.015 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.63e-04 | 7.92e-04 | 1.53e-03 | 0.015 | 0.019 | 0.000 | 0.000 | 0.000 | 0.017 | 1082014|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 7.80e-06 | 2.10e-05 | 1.02e-05 | 0.000 | 0.000 | 7.88e-07 | 2.16e-06 |
| quote_add_only | 2000 | 41345 | 5.33e-06 | 1.51e-05 | 1.02e-05 | 0.000 | 0.000 | 7.06e-07 | 2.07e-06 |
| quote_remove_only | 2000 | 23691 | 4.47e-06 | 1.21e-05 | 5.97e-06 | 0.000 | 0.000 | 5.75e-07 | 1.83e-06 |
| sale_with_removal | 2000 | 7075 | 9.91e-06 | 3.04e-05 | 1.58e-05 | 0.000 | 0.000 | 6.22e-07 | 1.80e-06 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.022 | -0.018 | 0.082 |
| Cash/NX block1 (h 3-6) | 1663 | 0.019 | 0.027 | 0.076 |
| Cash/NX block2 (h 6-9) | 823 | 0.021 | 0.022 | 0.065 |
| Cash/NX block3 (h 9-12) | 1570 | -0.012 | -1.64e-03 | 0.065 |
| non-NX block0 (h 0-3) | 5796 | -0.014 | -4.25e-03 | 0.123 |
| non-NX block1 (h 3-6) | 4284 | 4.25e-03 | 0.015 | 0.122 |
| non-NX block2 (h 6-9) | 1797 | 0.056 | 0.045 | 0.130 |
| non-NX block3 (h 9-12) | 5306 | 1.43e-04 | 0.010 | 0.122 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
