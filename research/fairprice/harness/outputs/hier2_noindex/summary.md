# hier2_noindex

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 0.900 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.079 | 20.0 | 0.110 | 28.8 | 3.85e-03 | 0.014 | 0.053 | 70.9 | 93.9 | 2.466 | 9.066 | 9.659 | 0.541 | 0.135 |
| seen | 9044 | 0.082 | 20.8 | 0.111 | 29.0 | 0.057 | 0.050 | 0.051 | 71.3 | 94.8 | 7.114 | 2.886 | 15.0 | 0.533 | 0.139 |
| sofs | 14902 | 0.077 | 19.4 | 0.110 | 28.7 | -0.028 | -0.010 | 0.055 | 70.7 | 93.3 | 3.585 | 12.8 | 6.415 | 0.546 | 0.131 |
| Etc | 8634 | 0.090 | 23.1 | 0.130 | 34.8 | -7.43e-03 | 1.96e-03 | 0.080 | 73.0 | 94.3 | 2.891 | 9.474 | 8.339 | 0.652 | 0.155 |
| Use | 3743 | 0.093 | 24.0 | 0.124 | 33.1 | 0.020 | 0.028 | 0.063 | 70.3 | 93.8 | 3.358 | 8.603 | 10.3 | 0.610 | 0.134 |
| Cash/NX | 6763 | 0.062 | 15.5 | 0.079 | 20.0 | 0.023 | 0.027 | 0.011 | 66.5 | 93.1 | 4.979 | 7.925 | 13.4 | 0.364 | 0.092 |
| Equip | 4805 | 0.076 | 19.1 | 0.107 | 27.9 | -0.015 | -7.62e-03 | 0.057 | 73.9 | 94.4 | 3.632 | 10.3 | 6.368 | 0.538 | 0.139 |
| Setup | 1 | 0.011 | 2.579 | 0.011 | 2.579 | -0.011 | -0.011 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.486 | 0.190 |
| no_fat_finger | 23908 | 0.079 | 19.9 | 0.107 | 28.0 | 4.47e-03 | 0.014 | 0.052 | 71.1 | 94.0 | 2.454 | 8.972 | 9.624 | 0.515 | 0.135 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.038 | -0.076 | -0.012 | 64.2 | 0.254 |
| B1_median20 | 23946 | 394 | 9.19e-04 | -6.61e-05 | 1.99e-03 | 46.4 | 0.000 |
| B2_spec_blend | 23946 | 394 | 9.98e-04 | -9.63e-06 | 2.10e-03 | 43.4 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.20e-03 | 0.011 | 0.019 | 0.195 | 0.195 | 0.461 | 0.000 | 26.4 | 0.577 | 0.064 | 1082014|0 | 9 |
| Cash/NX | 75 | - | - | 9.59e-03 | - | 0.199 | - | 0.351 | - | - | - | - | - | - |
| Equip | 210 | - | - | 0.012 | - | 0.204 | - | 0.684 | - | - | - | - | - | - |
| Etc | 63 | - | - | 9.78e-03 | - | 0.198 | - | 0.121 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.91e-03 | - | 0.057 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 9.02e-03 | - | 0.178 | - | 0.210 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.23e-04 | 3.01e-03 | 7.22e-03 | 0.042 | 0.050 | 0.145 | 9.856 | 0.191 | 0.049 | 1082027|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 1.91e-03 | 6.66e-03 | 2.92e-03 | 0.200 | 0.100 | 5.11e-04 | 2.08e-03 |
| quote_add_only | 2000 | 41345 | 6.80e-06 | 3.26e-05 | 1.58e-05 | 0.000 | 26.2 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 23691 | 0.000 | 2.30e-05 | 7.63e-06 | 0.000 | 60.2 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 7075 | 1.83e-03 | 6.56e-03 | 2.83e-03 | 0.050 | 0.000 | 5.03e-04 | 1.93e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | 0.014 | 0.021 | 0.084 |
| Cash/NX block1 (h 3-6) | 1663 | 0.039 | 0.046 | 0.085 |
| Cash/NX block2 (h 6-9) | 823 | 0.044 | 0.041 | 0.072 |
| Cash/NX block3 (h 9-12) | 1570 | 9.90e-03 | 0.014 | 0.070 |
| non-NX block0 (h 0-3) | 5796 | -0.016 | -7.06e-03 | 0.122 |
| non-NX block1 (h 3-6) | 4284 | 2.29e-03 | 0.013 | 0.122 |
| non-NX block2 (h 6-9) | 1797 | 0.043 | 0.034 | 0.127 |
| non-NX block3 (h 9-12) | 5306 | -0.011 | -5.62e-04 | 0.121 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 457.8 |
