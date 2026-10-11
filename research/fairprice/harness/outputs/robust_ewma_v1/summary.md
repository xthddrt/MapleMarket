# robust_ewma_v1

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 60.9 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.075 | 18.9 | 0.110 | 28.8 | -0.028 | -0.018 | 0.058 | 71.1 | 92.5 | 4.149 | 13.1 | 5.851 | 0.558 | 0.129 |
| seen | 9044 | 0.069 | 17.1 | 0.100 | 25.8 | 0.028 | 0.017 | 0.046 | 77.0 | 95.5 | 5.986 | 4.014 | 9.940 | 0.507 | 0.133 |
| sofs | 14902 | 0.081 | 20.4 | 0.116 | 30.6 | -0.062 | -0.043 | 0.065 | 67.5 | 90.7 | 8.649 | 18.6 | 3.369 | 0.588 | 0.124 |
| Etc | 8634 | 0.094 | 24.0 | 0.130 | 34.9 | -0.026 | -0.011 | 0.085 | 71.5 | 92.5 | 3.655 | 11.6 | 7.540 | 0.661 | 0.144 |
| Use | 3743 | 0.085 | 21.6 | 0.121 | 32.1 | -0.017 | -7.92e-03 | 0.064 | 70.5 | 93.5 | 3.668 | 10.9 | 6.332 | 0.619 | 0.128 |
| Cash/NX | 6763 | 0.055 | 13.5 | 0.078 | 19.7 | -0.041 | -0.030 | 0.020 | 70.6 | 91.7 | 7.389 | 17.4 | 2.809 | 0.400 | 0.094 |
| Equip | 4805 | 0.079 | 20.1 | 0.109 | 28.6 | -0.020 | -0.012 | 0.058 | 71.4 | 93.1 | 3.278 | 11.6 | 6.722 | 0.547 | 0.133 |
| Setup | 1 | 0.023 | 5.484 | 0.023 | 5.484 | -0.023 | -0.023 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.370 | 0.144 |
| no_fat_finger | 23908 | 0.075 | 18.9 | 0.107 | 27.9 | -0.027 | -0.018 | 0.056 | 71.2 | 92.7 | 4.190 | 13.0 | 5.810 | 0.531 | 0.129 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.038 | -0.076 | -0.012 | 66.0 | 0.254 |
| B1_median20 | 23946 | 394 | 7.33e-04 | -3.16e-04 | 1.81e-03 | 53.6 | 0.000 |
| B2_spec_blend | 23946 | 394 | 8.12e-04 | -3.54e-05 | 1.70e-03 | 44.9 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 9.36e-04 | 3.59e-03 | 5.85e-03 | 0.083 | 0.097 | 0.000 | 0.000 | 0.000 | 0.000 | 0.020 | 2020002 | 3 |
| Cash/NX | 75 | - | - | 3.70e-03 | - | 0.124 | - | 0.000 | - | - | - | - | - | - |
| Equip | 210 | - | - | 3.68e-03 | - | 0.075 | - | 0.000 | - | - | - | - | - | - |
| Etc | 63 | - | - | 3.47e-03 | - | 0.066 | - | 0.000 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.36e-03 | - | 0.046 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 3.33e-03 | - | 0.086 | - | 0.000 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 2.93e-04 | 1.41e-03 | 2.37e-03 | 0.028 | 0.035 | 0.000 | 0.000 | 0.000 | 4.97e-03 | 1092000|+ |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 3.14e-06 | 9.34e-06 | 4.24e-06 | 0.000 | 0.000 | 8.14e-07 | 2.97e-06 |
| quote_add_only | 2000 | 41345 | 2.88e-06 | 8.25e-06 | 3.86e-06 | 0.000 | 0.000 | 9.32e-07 | 3.09e-06 |
| quote_remove_only | 2000 | 23691 | 2.64e-06 | 7.67e-06 | 3.62e-06 | 0.000 | 0.000 | 8.12e-07 | 2.88e-06 |
| sale_with_removal | 2000 | 7075 | 2.76e-06 | 7.52e-06 | 3.62e-06 | 0.000 | 0.000 | 7.60e-07 | 2.52e-06 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.050 | -0.045 | 0.088 |
| Cash/NX block1 (h 3-6) | 1663 | -0.023 | -0.010 | 0.072 |
| Cash/NX block2 (h 6-9) | 823 | -0.018 | -0.015 | 0.061 |
| Cash/NX block3 (h 9-12) | 1570 | -0.056 | -0.037 | 0.078 |
| non-NX block0 (h 0-3) | 5796 | -0.039 | -0.027 | 0.124 |
| non-NX block1 (h 3-6) | 4284 | -0.023 | -0.011 | 0.121 |
| non-NX block2 (h 6-9) | 1797 | 0.030 | 0.021 | 0.124 |
| non-NX block3 (h 9-12) | 5306 | -0.022 | -8.09e-03 | 0.121 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 233.7 |
