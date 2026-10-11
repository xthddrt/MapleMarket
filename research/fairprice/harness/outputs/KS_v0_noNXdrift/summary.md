# KS_v0_noNXdrift

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 41.5 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.073 | 18.4 | 0.108 | 28.4 | -0.022 | -8.64e-03 | 0.056 | 75.9 | 94.6 | 5.122 | 9.864 | 4.878 | 0.562 | 0.143 |
| seen | 9044 | 0.069 | 17.2 | 0.100 | 25.9 | 0.032 | 0.025 | 0.043 | 79.1 | 96.0 | 6.484 | 3.516 | 8.271 | 0.521 | 0.142 |
| sofs | 14902 | 0.076 | 19.1 | 0.114 | 29.9 | -0.054 | -0.032 | 0.064 | 74.0 | 93.7 | 7.182 | 13.7 | 2.818 | 0.588 | 0.143 |
| Etc | 8634 | 0.092 | 23.5 | 0.131 | 35.2 | -0.034 | -0.021 | 0.086 | 70.2 | 92.6 | 4.466 | 12.3 | 6.463 | 0.664 | 0.147 |
| Use | 3743 | 0.082 | 20.7 | 0.122 | 32.5 | -0.033 | -0.022 | 0.067 | 74.4 | 94.7 | 6.046 | 10.7 | 3.954 | 0.637 | 0.148 |
| Cash/NX | 6763 | 0.053 | 12.9 | 0.073 | 18.4 | -2.54e-03 | 9.06e-03 | 0.012 | 87.4 | 98.4 | 8.152 | 4.953 | 1.848 | 0.411 | 0.144 |
| Equip | 4805 | 0.076 | 19.2 | 0.107 | 27.8 | -0.018 | -0.010 | 0.054 | 71.2 | 92.8 | 2.986 | 11.7 | 7.014 | 0.535 | 0.126 |
| Setup | 1 | 0.012 | 2.893 | 0.012 | 2.893 | -0.012 | -0.012 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.346 | 0.135 |
| no_fat_finger | 23908 | 0.073 | 18.4 | 0.106 | 27.5 | -0.021 | -8.59e-03 | 0.054 | 76.0 | 94.7 | 5.165 | 9.771 | 4.835 | 0.536 | 0.143 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.039 | -0.077 | -0.014 | 70.8 | 0.000 |
| B1_median20 | 23946 | 394 | -6.15e-04 | -1.60e-03 | 3.51e-04 | 58.9 | 0.000 |
| B2_spec_blend | 23946 | 394 | -5.36e-04 | -1.10e-03 | -6.85e-06 | 51.3 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 9.48e-04 | 5.30e-03 | 0.011 | 0.108 | 0.125 | 0.194 | 0.000 | 6.971 | 0.207 | 0.089 | 1002116|0 | 35 |
| Cash/NX | 75 | - | - | 6.12e-03 | - | 0.141 | - | 0.127 | - | - | - | - | - | - |
| Equip | 210 | - | - | 5.43e-03 | - | 0.097 | - | 0.314 | - | - | - | - | - | - |
| Etc | 63 | - | - | 4.33e-03 | - | 0.089 | - | 0.067 | - | - | - | - | - | - |
| Setup | 1 | - | - | 2.76e-03 | - | 0.089 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 4.84e-03 | - | 0.122 | - | 0.015 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 4.19e-04 | 2.79e-03 | 6.01e-03 | 0.048 | 0.064 | 0.084 | 4.327 | 0.100 | 0.083 | 4080004 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 4.37e-06 | 1.65e-05 | 7.02e-06 | 0.000 | 0.000 | 2.05e-06 | 8.18e-06 |
| quote_add_only | 2000 | 41345 | 3.61e-06 | 1.27e-05 | 5.68e-06 | 0.000 | 0.000 | 1.78e-06 | 6.56e-06 |
| quote_remove_only | 2000 | 23691 | 3.05e-06 | 1.11e-05 | 4.91e-06 | 0.000 | 0.000 | 1.51e-06 | 5.55e-06 |
| sale_with_removal | 2000 | 7075 | 3.42e-06 | 1.09e-05 | 5.01e-06 | 0.000 | 0.000 | 1.49e-06 | 5.46e-06 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -6.31e-03 | 2.83e-04 | 0.082 |
| Cash/NX block1 (h 3-6) | 1663 | -1.14e-04 | 0.016 | 0.072 |
| Cash/NX block2 (h 6-9) | 823 | 0.020 | 0.027 | 0.064 |
| Cash/NX block3 (h 9-12) | 1570 | -0.010 | 5.45e-03 | 0.065 |
| non-NX block0 (h 0-3) | 5796 | -0.043 | -0.030 | 0.124 |
| non-NX block1 (h 3-6) | 4284 | -0.028 | -0.015 | 0.120 |
| non-NX block2 (h 6-9) | 1797 | 0.021 | 0.012 | 0.121 |
| non-NX block3 (h 9-12) | 5306 | -0.033 | -0.019 | 0.122 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 8.88e-16 | 131.4 |
