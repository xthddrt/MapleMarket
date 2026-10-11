# robust_ewma_v3_salesonly

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 59.9 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.078 | 19.7 | 0.110 | 28.8 | -5.41e-03 | -7.20e-05 | 0.054 | 71.2 | 93.1 | 2.257 | 10.7 | 8.348 | 0.547 | 0.126 |
| seen | 9044 | 0.078 | 19.7 | 0.108 | 28.1 | 0.045 | 0.036 | 0.049 | 73.3 | 94.9 | 6.484 | 3.516 | 13.3 | 0.527 | 0.131 |
| sofs | 14902 | 0.078 | 19.6 | 0.111 | 29.2 | -0.036 | -0.021 | 0.058 | 69.8 | 92.1 | 4.998 | 15.0 | 5.335 | 0.559 | 0.122 |
| Etc | 8634 | 0.094 | 24.2 | 0.129 | 34.7 | -0.012 | -1.94e-03 | 0.079 | 71.5 | 92.8 | 3.424 | 10.6 | 8.814 | 0.655 | 0.141 |
| Use | 3743 | 0.094 | 24.2 | 0.126 | 33.6 | 0.027 | 0.031 | 0.067 | 71.2 | 93.9 | 4.561 | 7.775 | 10.5 | 0.621 | 0.129 |
| Cash/NX | 6763 | 0.056 | 13.9 | 0.075 | 19.0 | -8.35e-03 | -3.49e-03 | 0.013 | 71.1 | 93.4 | 2.917 | 11.4 | 7.083 | 0.368 | 0.095 |
| Equip | 4805 | 0.079 | 20.1 | 0.110 | 28.9 | -0.014 | -0.011 | 0.058 | 70.7 | 92.9 | 2.383 | 12.0 | 7.617 | 0.547 | 0.132 |
| Setup | 1 | 0.035 | 8.392 | 0.035 | 8.392 | -0.035 | -0.035 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.354 | 0.138 |
| no_fat_finger | 23908 | 0.078 | 19.6 | 0.107 | 27.9 | -4.78e-03 | 2.02e-05 | 0.053 | 71.3 | 93.3 | 2.276 | 10.6 | 8.311 | 0.521 | 0.126 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.038 | -0.076 | -0.012 | 61.9 | 0.000 |
| B1_median20 | 23946 | 394 | 6.99e-04 | -3.34e-04 | 1.76e-03 | 47.2 | 0.000 |
| B2_spec_blend | 23946 | 394 | 7.78e-04 | -3.15e-04 | 1.94e-03 | 42.4 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.10e-03 | 3.77e-03 | 5.92e-03 | 0.098 | 0.109 | 0.035 | 0.000 | 0.240 | 8.30e-03 | 0.025 | 4000025 | 63 |
| Cash/NX | 75 | - | - | 3.29e-03 | - | 0.136 | - | 0.000 | - | - | - | - | - | - |
| Equip | 210 | - | - | 3.71e-03 | - | 0.087 | - | 0.000 | - | - | - | - | - | - |
| Etc | 63 | - | - | 4.36e-03 | - | 0.071 | - | 0.229 | - | - | - | - | - | - |
| Setup | 1 | - | - | 3.13e-03 | - | 0.110 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 4.19e-03 | - | 0.098 | - | 0.000 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 2.88e-04 | 1.46e-03 | 2.42e-03 | 0.026 | 0.036 | 0.000 | 0.000 | 0.000 | 5.65e-03 | 4000025 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 3.48e-06 | 9.73e-06 | 4.62e-06 | 0.000 | 0.000 | 8.50e-07 | 3.06e-06 |
| quote_add_only | 2000 | 41345 | 3.39e-06 | 9.85e-06 | 4.60e-06 | 0.000 | 0.000 | 9.40e-07 | 3.21e-06 |
| quote_remove_only | 2000 | 23691 | 3.44e-06 | 9.09e-06 | 4.36e-06 | 0.000 | 0.000 | 7.87e-07 | 2.91e-06 |
| sale_with_removal | 2000 | 7075 | 3.48e-06 | 8.98e-06 | 4.30e-06 | 0.000 | 0.000 | 7.35e-07 | 2.51e-06 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.013 | -0.010 | 0.082 |
| Cash/NX block1 (h 3-6) | 1663 | 0.014 | 0.022 | 0.075 |
| Cash/NX block2 (h 6-9) | 823 | 0.010 | 9.68e-03 | 0.062 |
| Cash/NX block3 (h 9-12) | 1570 | -0.034 | -0.025 | 0.072 |
| non-NX block0 (h 0-3) | 5796 | -0.015 | -9.42e-03 | 0.124 |
| non-NX block1 (h 3-6) | 4284 | -3.72e-03 | 3.61e-03 | 0.122 |
| non-NX block2 (h 6-9) | 1797 | 0.045 | 0.037 | 0.129 |
| non-NX block3 (h 9-12) | 5306 | -9.26e-03 | -7.08e-04 | 0.122 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 232.7 |
