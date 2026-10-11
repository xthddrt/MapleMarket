# judge_B1_median20

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: - s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.079 | 20.0 | 0.109 | 28.5 | -4.93e-03 | 0.000 | 0.059 | 72.4 | 93.8 | 7.101 | 10.1 | 8.110 | 0.563 | 0.137 |
| seen | 9044 | 0.079 | 20.0 | 0.106 | 27.5 | 0.044 | 0.030 | 0.055 | 74.0 | 94.9 | 8.465 | 4.102 | 12.7 | 0.545 | 0.138 |
| sofs | 14902 | 0.079 | 20.0 | 0.111 | 29.2 | -0.035 | -0.011 | 0.061 | 71.4 | 93.2 | 6.273 | 13.7 | 5.348 | 0.574 | 0.135 |
| Etc | 8634 | 0.097 | 25.0 | 0.130 | 34.9 | -0.011 | 0.000 | 0.087 | 69.0 | 92.4 | 6.284 | 11.7 | 9.833 | 0.665 | 0.144 |
| Use | 3743 | 0.089 | 22.8 | 0.122 | 32.6 | 4.93e-03 | 1.09e-05 | 0.072 | 67.6 | 93.0 | 5.335 | 11.0 | 10.1 | 0.634 | 0.129 |
| Cash/NX | 6763 | 0.057 | 14.1 | 0.076 | 19.1 | 1.57e-03 | 0.000 | 0.017 | 81.5 | 97.2 | 10.7 | 6.181 | 4.303 | 0.408 | 0.126 |
| Equip | 4805 | 0.079 | 20.0 | 0.108 | 28.2 | -0.011 | 0.000 | 0.058 | 69.2 | 92.5 | 4.901 | 11.8 | 8.803 | 0.542 | 0.130 |
| Setup | 1 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.422 | 0.165 |
| no_fat_finger | 23908 | 0.079 | 20.0 | 0.106 | 27.7 | -4.30e-03 | 0.000 | 0.058 | 72.5 | 94.0 | 7.128 | 9.963 | 8.073 | 0.536 | 0.137 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.039 | -0.076 | -0.013 | 62.2 | 0.000 |
| B1_median20 | 23946 | 394 | 0.000 | 0.000 | 0.000 | 0.000 | 100.0 |
| B2_spec_blend | 23946 | 394 | 7.93e-05 | -6.22e-04 | 7.76e-04 | 35.8 | 4.822 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 0.000 | 0.033 | 0.068 | 0.234 | 0.321 | 6.446 | 4.432 | 77.2 | 9.844 | 0.279 | 1082027|0 | 16 |
| Cash/NX | 75 | - | - | 0.030 | - | 0.336 | - | 7.243 | - | - | - | - | - | - |
| Equip | 210 | - | - | 0.023 | - | 0.168 | - | 4.438 | - | - | - | - | - | - |
| Etc | 63 | - | - | 0.051 | - | 0.532 | - | 12.0 | - | - | - | - | - | - |
| Setup | 1 | - | - | 0.000 | - | 0.000 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 0.039 | - | 0.244 | - | 6.673 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 0.000 | 5.44e-03 | 0.018 | 0.066 | 0.083 | 1.018 | 42.1 | 1.269 | 0.128 | 4020008 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 0.000 | 0.028 | 7.42e-03 | 16.1 | 58.7 | 4.85e-04 | 3.79e-03 |
| quote_add_only | 2000 | 41345 | 0.000 | 0.000 | 0.000 | 0.000 | 100.0 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 23691 | 0.000 | 0.000 | 0.000 | 0.000 | 100.0 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 7075 | 0.000 | 0.026 | 7.48e-03 | 15.6 | 57.3 | 4.68e-04 | 3.79e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | 5.74e-04 | 0.000 | 0.085 |
| Cash/NX block1 (h 3-6) | 1663 | 0.012 | 0.011 | 0.077 |
| Cash/NX block2 (h 6-9) | 823 | 0.012 | 8.69e-05 | 0.061 |
| Cash/NX block3 (h 9-12) | 1570 | -0.013 | 0.000 | 0.067 |
| non-NX block0 (h 0-3) | 5796 | -0.013 | 0.000 | 0.122 |
| non-NX block1 (h 3-6) | 4284 | -8.02e-04 | 0.000 | 0.120 |
| non-NX block2 (h 6-9) | 1797 | 0.024 | 1.09e-03 | 0.124 |
| non-NX block3 (h 9-12) | 5306 | -0.018 | 0.000 | 0.123 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
