# kalman_ml_q1

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 20.2 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.075 | 18.7 | 0.110 | 28.9 | -0.021 | -6.73e-03 | 0.059 | 71.4 | 92.9 | 3.903 | 12.8 | 6.097 | 0.560 | 0.141 |
| seen | 9044 | 0.071 | 17.8 | 0.103 | 26.8 | 0.040 | 0.033 | 0.047 | 75.8 | 95.7 | 6.163 | 3.837 | 10.4 | 0.513 | 0.150 |
| sofs | 14902 | 0.077 | 19.3 | 0.115 | 30.2 | -0.059 | -0.037 | 0.066 | 68.8 | 91.3 | 8.300 | 18.3 | 3.463 | 0.588 | 0.135 |
| Etc | 8634 | 0.095 | 24.4 | 0.133 | 35.8 | -0.023 | -8.05e-03 | 0.089 | 73.4 | 94.4 | 3.734 | 10.6 | 6.266 | 0.673 | 0.168 |
| Use | 3743 | 0.087 | 22.3 | 0.126 | 33.5 | -0.025 | -5.60e-03 | 0.072 | 73.6 | 93.8 | 5.031 | 12.5 | 4.969 | 0.651 | 0.147 |
| Cash/NX | 6763 | 0.052 | 12.7 | 0.074 | 18.6 | -0.020 | -5.66e-03 | 0.016 | 68.3 | 90.5 | 6.428 | 16.4 | 5.885 | 0.378 | 0.084 |
| Equip | 4805 | 0.078 | 19.7 | 0.109 | 28.4 | -0.017 | -7.23e-03 | 0.055 | 70.7 | 93.1 | 3.028 | 12.0 | 6.972 | 0.540 | 0.132 |
| Setup | 1 | 7.03e-03 | 1.632 | 7.03e-03 | 1.632 | 7.03e-03 | 7.03e-03 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.467 | 0.182 |
| no_fat_finger | 23908 | 0.074 | 18.7 | 0.107 | 28.1 | -0.021 | -6.73e-03 | 0.058 | 71.5 | 93.1 | 3.943 | 12.7 | 6.057 | 0.533 | 0.141 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.038 | -0.076 | -0.012 | 60.4 | 0.000 |
| B1_median20 | 23946 | 394 | 1.22e-03 | 6.58e-05 | 2.36e-03 | 49.7 | 0.000 |
| B2_spec_blend | 23946 | 394 | 1.30e-03 | 5.30e-04 | 2.09e-03 | 41.1 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 3.69e-03 | 0.023 | 0.040 | 0.425 | 0.458 | 4.396 | 2.182 | 81.0 | 6.318 | 0.135 | 5152000 | 71 |
| Cash/NX | 75 | - | - | 0.018 | - | 0.432 | - | 2.378 | - | - | - | - | - | - |
| Equip | 210 | - | - | 0.018 | - | 0.356 | - | 2.454 | - | - | - | - | - | - |
| Etc | 63 | - | - | 0.021 | - | 0.488 | - | 3.025 | - | - | - | - | - | - |
| Setup | 1 | - | - | 0.030 | - | 0.444 | - | 12.0 | - | - | - | - | - | - |
| Use | 67 | - | - | 0.038 | - | 0.814 | - | 13.9 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 5.47e-04 | 3.52e-03 | 7.13e-03 | 0.062 | 0.079 | 0.149 | 12.0 | 0.245 | 0.044 | 2000001 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 3.84e-03 | 0.012 | 5.44e-03 | 2.050 | 0.000 | 7.51e-04 | 2.14e-03 |
| quote_add_only | 2000 | 41345 | 2.75e-03 | 8.63e-03 | 3.81e-03 | 0.600 | 0.000 | 8.19e-05 | 5.43e-04 |
| quote_remove_only | 2000 | 23691 | 3.17e-09 | 3.24e-06 | 5.64e-07 | 0.000 | 0.000 | 1.74e-06 | 6.95e-06 |
| sale_with_removal | 2000 | 7075 | 4.63e-03 | 0.014 | 6.49e-03 | 4.500 | 0.000 | 8.33e-04 | 2.44e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.040 | -0.030 | 0.084 |
| Cash/NX block1 (h 3-6) | 1663 | -2.06e-03 | 0.013 | 0.072 |
| Cash/NX block2 (h 6-9) | 823 | 1.83e-03 | 5.23e-03 | 0.061 |
| Cash/NX block3 (h 9-12) | 1570 | -0.017 | -3.69e-03 | 0.066 |
| non-NX block0 (h 0-3) | 5796 | -0.051 | -0.035 | 0.127 |
| non-NX block1 (h 3-6) | 4284 | -0.010 | 4.82e-03 | 0.123 |
| non-NX block2 (h 6-9) | 1797 | 0.029 | 0.026 | 0.125 |
| non-NX block3 (h 9-12) | 5306 | -0.017 | -8.89e-04 | 0.123 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 191.2 |
