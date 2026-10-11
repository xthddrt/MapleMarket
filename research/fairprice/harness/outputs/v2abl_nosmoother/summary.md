# v2abl_nosmoother

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 5.900 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.077 | 19.3 | 0.109 | 28.5 | 1.89e-03 | 0.010 | 0.053 | 70.0 | 92.9 | 2.312 | 10.6 | 9.254 | 0.542 | 0.125 |
| seen | 9044 | 0.078 | 19.8 | 0.109 | 28.6 | 0.059 | 0.048 | 0.052 | 70.6 | 94.2 | 6.793 | 3.207 | 15.4 | 0.531 | 0.129 |
| sofs | 14902 | 0.076 | 19.0 | 0.109 | 28.4 | -0.033 | -0.016 | 0.054 | 69.7 | 92.1 | 5.011 | 15.0 | 5.496 | 0.548 | 0.122 |
| Etc | 8634 | 0.095 | 24.4 | 0.131 | 35.1 | 3.57e-03 | 0.015 | 0.079 | 69.6 | 92.8 | 2.613 | 10.1 | 11.0 | 0.654 | 0.143 |
| Use | 3743 | 0.093 | 24.0 | 0.124 | 33.1 | 0.023 | 0.030 | 0.063 | 67.8 | 92.9 | 4.160 | 8.843 | 11.6 | 0.612 | 0.129 |
| Cash/NX | 6763 | 0.055 | 13.5 | 0.074 | 18.7 | -3.59e-03 | 7.45e-03 | 0.013 | 71.9 | 93.5 | 3.479 | 11.4 | 6.521 | 0.363 | 0.094 |
| Equip | 4805 | 0.077 | 19.3 | 0.107 | 27.8 | -0.010 | -2.96e-03 | 0.056 | 70.0 | 92.3 | 2.404 | 11.7 | 8.137 | 0.537 | 0.124 |
| Setup | 1 | 2.81e-03 | 0.648 | 2.81e-03 | 0.648 | -2.81e-03 | -2.81e-03 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.346 | 0.135 |
| no_fat_finger | 23908 | 0.077 | 19.3 | 0.106 | 27.7 | 2.50e-03 | 0.010 | 0.052 | 70.2 | 93.0 | 2.300 | 10.5 | 9.219 | 0.515 | 0.124 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.039 | -0.077 | -0.013 | 63.2 | 0.254 |
| B1_median20 | 23946 | 394 | -8.24e-05 | -1.03e-03 | 8.51e-04 | 49.7 | 0.000 |
| B2_spec_blend | 23946 | 394 | -3.13e-06 | -1.04e-03 | 1.07e-03 | 44.4 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.30e-03 | 0.011 | 0.019 | 0.187 | 0.198 | 0.455 | 0.000 | 20.7 | 0.726 | 0.236 | 1082014|0 | 9 |
| Cash/NX | 75 | - | - | 9.65e-03 | - | 0.213 | - | 0.097 | - | - | - | - | - | - |
| Equip | 210 | - | - | 0.011 | - | 0.192 | - | 0.550 | - | - | - | - | - | - |
| Etc | 63 | - | - | 0.010 | - | 0.174 | - | 0.572 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.19e-03 | - | 0.039 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 0.010 | - | 0.166 | - | 0.452 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 5.27e-05 | 3.01e-03 | 9.21e-03 | 0.040 | 0.052 | 0.308 | 16.8 | 0.456 | 0.079 | 1082014|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 1.94e-03 | 7.43e-03 | 3.14e-03 | 0.550 | 0.100 | 4.84e-04 | 1.95e-03 |
| quote_add_only | 2000 | 41345 | 2.42e-06 | 9.89e-06 | 7.31e-06 | 0.000 | 22.9 | 1.34e-07 | 1.86e-07 |
| quote_remove_only | 2000 | 23691 | 0.000 | 6.84e-06 | 2.91e-06 | 0.000 | 51.1 | 1.35e-07 | 1.89e-07 |
| sale_with_removal | 2000 | 7075 | 1.88e-03 | 7.47e-03 | 3.16e-03 | 0.850 | 0.000 | 4.70e-04 | 1.82e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.021 | -0.015 | 0.081 |
| Cash/NX block1 (h 3-6) | 1663 | 0.020 | 0.030 | 0.077 |
| Cash/NX block2 (h 6-9) | 823 | 0.018 | 0.019 | 0.064 |
| Cash/NX block3 (h 9-12) | 1570 | -9.65e-03 | 6.09e-04 | 0.066 |
| non-NX block0 (h 0-3) | 5796 | -0.013 | -2.75e-03 | 0.122 |
| non-NX block1 (h 3-6) | 4284 | 9.94e-03 | 0.019 | 0.122 |
| non-NX block2 (h 6-9) | 1797 | 0.054 | 0.045 | 0.130 |
| non-NX block3 (h 9-12) | 5306 | 1.21e-03 | 0.011 | 0.121 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
