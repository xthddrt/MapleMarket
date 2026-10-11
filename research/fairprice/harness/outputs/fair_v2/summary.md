# fair_v2

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 5.300 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.077 | 19.3 | 0.109 | 28.7 | 3.56e-04 | 9.17e-03 | 0.053 | 70.5 | 93.1 | 2.082 | 10.5 | 8.979 | 0.544 | 0.127 |
| seen | 9044 | 0.078 | 19.7 | 0.109 | 28.6 | 0.057 | 0.047 | 0.052 | 71.4 | 94.2 | 6.793 | 3.207 | 14.9 | 0.532 | 0.131 |
| sofs | 14902 | 0.076 | 19.0 | 0.110 | 28.7 | -0.034 | -0.017 | 0.054 | 70.0 | 92.4 | 4.870 | 14.9 | 5.362 | 0.552 | 0.125 |
| Etc | 8634 | 0.093 | 24.0 | 0.130 | 35.0 | -6.51e-05 | 0.012 | 0.079 | 70.7 | 93.2 | 3.123 | 9.984 | 10.4 | 0.654 | 0.145 |
| Use | 3743 | 0.095 | 24.4 | 0.126 | 33.6 | 0.028 | 0.035 | 0.062 | 68.3 | 93.0 | 4.186 | 8.149 | 11.9 | 0.617 | 0.131 |
| Cash/NX | 6763 | 0.055 | 13.6 | 0.075 | 18.7 | -4.01e-03 | 7.02e-03 | 0.013 | 71.8 | 93.5 | 3.642 | 11.1 | 6.358 | 0.365 | 0.095 |
| Equip | 4805 | 0.077 | 19.4 | 0.108 | 28.3 | -0.014 | -6.49e-03 | 0.057 | 70.0 | 92.3 | 2.237 | 12.2 | 7.867 | 0.543 | 0.126 |
| Setup | 1 | 2.91e-03 | 0.672 | 2.91e-03 | 0.672 | -2.91e-03 | -2.91e-03 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.348 | 0.136 |
| no_fat_finger | 23908 | 0.076 | 19.2 | 0.107 | 27.8 | 9.62e-04 | 9.25e-03 | 0.052 | 70.6 | 93.2 | 2.096 | 10.4 | 8.943 | 0.518 | 0.127 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.038 | -0.076 | -0.012 | 61.7 | 0.254 |
| B1_median20 | 23946 | 394 | 3.80e-04 | -6.55e-04 | 1.48e-03 | 52.0 | 0.000 |
| B2_spec_blend | 23946 | 394 | 4.59e-04 | -6.47e-04 | 1.62e-03 | 43.4 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.08e-03 | 4.06e-03 | 9.05e-03 | 0.098 | 0.108 | 7.87e-03 | 0.000 | 0.240 | 0.012 | 0.029 | 1082014|0 | 20 |
| Cash/NX | 75 | - | - | 5.97e-03 | - | 0.140 | - | 0.000 | - | - | - | - | - | - |
| Equip | 210 | - | - | 4.01e-03 | - | 0.092 | - | 0.016 | - | - | - | - | - | - |
| Etc | 63 | - | - | 3.52e-03 | - | 0.078 | - | 0.000 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.25e-03 | - | 0.032 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 3.84e-03 | - | 0.096 | - | 0.000 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.75e-04 | 7.96e-04 | 1.52e-03 | 0.016 | 0.020 | 0.000 | 0.000 | 0.000 | 0.013 | 1082014|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 7.79e-06 | 2.10e-05 | 1.02e-05 | 0.000 | 0.000 | 7.97e-07 | 2.17e-06 |
| quote_add_only | 2000 | 41345 | 5.30e-06 | 1.50e-05 | 9.53e-06 | 0.000 | 0.000 | 7.20e-07 | 2.08e-06 |
| quote_remove_only | 2000 | 23691 | 4.50e-06 | 1.21e-05 | 5.97e-06 | 0.000 | 0.000 | 5.82e-07 | 1.92e-06 |
| sale_with_removal | 2000 | 7075 | 9.88e-06 | 3.02e-05 | 1.46e-05 | 0.000 | 0.000 | 6.34e-07 | 1.86e-06 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.022 | -0.018 | 0.082 |
| Cash/NX block1 (h 3-6) | 1663 | 0.019 | 0.028 | 0.077 |
| Cash/NX block2 (h 6-9) | 823 | 0.020 | 0.021 | 0.064 |
| Cash/NX block3 (h 9-12) | 1570 | -0.011 | -1.70e-03 | 0.065 |
| non-NX block0 (h 0-3) | 5796 | -0.014 | -4.44e-03 | 0.123 |
| non-NX block1 (h 3-6) | 4284 | 3.77e-03 | 0.014 | 0.122 |
| non-NX block2 (h 6-9) | 1797 | 0.056 | 0.044 | 0.130 |
| non-NX block3 (h 9-12) | 5306 | 1.40e-04 | 0.011 | 0.122 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 24.8 |
