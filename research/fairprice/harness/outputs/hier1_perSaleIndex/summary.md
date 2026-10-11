# hier1_perSaleIndex

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 1.200 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.076 | 19.1 | 0.110 | 29.0 | -0.020 | -6.91e-03 | 0.058 | 70.9 | 93.4 | 3.519 | 12.5 | 6.481 | 0.551 | 0.130 |
| seen | 9044 | 0.072 | 18.2 | 0.103 | 26.9 | 0.042 | 0.034 | 0.049 | 75.4 | 95.6 | 6.351 | 3.649 | 11.6 | 0.513 | 0.135 |
| sofs | 14902 | 0.078 | 19.6 | 0.115 | 30.2 | -0.058 | -0.038 | 0.064 | 68.3 | 92.0 | 7.897 | 17.9 | 3.349 | 0.575 | 0.127 |
| Etc | 8634 | 0.094 | 24.1 | 0.134 | 36.0 | -0.026 | -1.00e-02 | 0.091 | 71.0 | 93.4 | 3.447 | 11.5 | 7.482 | 0.669 | 0.153 |
| Use | 3743 | 0.092 | 23.5 | 0.124 | 33.0 | -0.010 | 2.68e-03 | 0.064 | 70.4 | 93.9 | 3.321 | 11.3 | 6.679 | 0.618 | 0.129 |
| Cash/NX | 6763 | 0.055 | 13.5 | 0.075 | 18.9 | -0.020 | -7.00e-03 | 0.015 | 70.6 | 92.8 | 5.023 | 15.0 | 5.057 | 0.372 | 0.092 |
| Equip | 4805 | 0.077 | 19.4 | 0.108 | 28.3 | -0.018 | -0.010 | 0.055 | 71.8 | 93.6 | 3.465 | 11.7 | 6.535 | 0.540 | 0.134 |
| Setup | 1 | 6.01e-03 | 1.393 | 6.01e-03 | 1.393 | 6.01e-03 | 6.01e-03 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.481 | 0.188 |
| no_fat_finger | 23908 | 0.076 | 19.1 | 0.108 | 28.1 | -0.019 | -6.88e-03 | 0.057 | 71.1 | 93.5 | 3.559 | 12.4 | 6.441 | 0.525 | 0.130 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.037 | -0.075 | -0.012 | 62.9 | 0.254 |
| B1_median20 | 23946 | 394 | 1.40e-03 | 1.56e-04 | 2.73e-03 | 53.6 | 0.000 |
| B2_spec_blend | 23946 | 394 | 1.48e-03 | 4.88e-04 | 2.53e-03 | 41.9 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 2.99e-03 | 0.021 | 0.038 | 0.267 | 0.388 | 3.215 | 0.000 | 38.0 | 4.812 | 0.081 | 5150000 | 35 |
| Cash/NX | 75 | - | - | 0.038 | - | 0.987 | - | 14.3 | - | - | - | - | - | - |
| Equip | 210 | - | - | 0.012 | - | 0.262 | - | 1.194 | - | - | - | - | - | - |
| Etc | 63 | - | - | 0.010 | - | 0.249 | - | 0.095 | - | - | - | - | - | - |
| Setup | 1 | - | - | 3.25e-03 | - | 0.076 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 9.36e-03 | - | 0.201 | - | 0.090 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 8.03e-05 | 4.53e-03 | 9.98e-03 | 0.056 | 0.067 | 0.328 | 21.6 | 0.431 | 0.039 | 4020107 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 1.86e-03 | 7.65e-03 | 3.18e-03 | 0.450 | 0.200 | 8.33e-04 | 3.02e-03 |
| quote_add_only | 2000 | 41345 | 0.000 | 5.15e-04 | 2.40e-04 | 0.000 | 52.4 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 23691 | 0.000 | 1.75e-04 | 1.06e-04 | 0.000 | 80.8 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 7075 | 1.74e-03 | 6.21e-03 | 2.70e-03 | 0.400 | 0.000 | 8.21e-04 | 2.72e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.040 | -0.034 | 0.084 |
| Cash/NX block1 (h 3-6) | 1663 | 1.02e-03 | 0.014 | 0.073 |
| Cash/NX block2 (h 6-9) | 823 | -0.011 | -5.79e-03 | 0.061 |
| Cash/NX block3 (h 9-12) | 1570 | -0.010 | 2.93e-04 | 0.068 |
| non-NX block0 (h 0-3) | 5796 | -0.051 | -0.035 | 0.127 |
| non-NX block1 (h 3-6) | 4284 | -7.66e-03 | 7.47e-03 | 0.123 |
| non-NX block2 (h 6-9) | 1797 | 0.030 | 0.023 | 0.125 |
| non-NX block3 (h 9-12) | 5306 | -0.014 | 4.69e-04 | 0.122 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 422.8 |
