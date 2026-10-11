# v2abl_C1_core

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 4.400 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.077 | 19.3 | 0.109 | 28.7 | 2.04e-03 | 0.010 | 0.054 | 70.2 | 93.0 | 2.170 | 10.4 | 9.200 | 0.543 | 0.125 |
| seen | 9044 | 0.078 | 19.7 | 0.110 | 28.8 | 0.059 | 0.048 | 0.053 | 70.9 | 94.3 | 6.827 | 3.173 | 15.1 | 0.532 | 0.129 |
| sofs | 14902 | 0.076 | 19.1 | 0.109 | 28.6 | -0.032 | -0.015 | 0.055 | 69.8 | 92.2 | 4.810 | 14.8 | 5.603 | 0.549 | 0.122 |
| Etc | 8634 | 0.094 | 24.1 | 0.131 | 35.2 | 2.76e-03 | 0.013 | 0.081 | 70.1 | 93.0 | 2.926 | 9.961 | 10.7 | 0.654 | 0.144 |
| Use | 3743 | 0.095 | 24.6 | 0.126 | 33.6 | 0.027 | 0.034 | 0.064 | 68.1 | 92.9 | 4.881 | 8.469 | 11.9 | 0.615 | 0.130 |
| Cash/NX | 6763 | 0.055 | 13.5 | 0.075 | 18.7 | -3.06e-03 | 7.72e-03 | 0.013 | 71.8 | 93.5 | 3.479 | 11.2 | 6.521 | 0.363 | 0.094 |
| Equip | 4805 | 0.076 | 19.2 | 0.108 | 28.1 | -0.012 | -3.77e-03 | 0.057 | 70.1 | 92.3 | 2.196 | 11.6 | 8.179 | 0.539 | 0.124 |
| Setup | 1 | 3.07e-03 | 0.709 | 3.07e-03 | 0.709 | -3.07e-03 | -3.07e-03 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.348 | 0.136 |
| no_fat_finger | 23908 | 0.077 | 19.3 | 0.107 | 27.9 | 2.64e-03 | 0.010 | 0.053 | 70.4 | 93.1 | 2.157 | 10.3 | 9.164 | 0.517 | 0.125 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.038 | -0.076 | -0.012 | 63.5 | 0.254 |
| B1_median20 | 23946 | 394 | 4.34e-04 | -6.04e-04 | 1.54e-03 | 49.2 | 0.000 |
| B2_spec_blend | 23946 | 394 | 5.13e-04 | -6.53e-04 | 1.73e-03 | 44.2 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.25e-03 | 9.89e-03 | 0.015 | 0.179 | 0.179 | 0.129 | 0.000 | 9.615 | 0.207 | 0.048 | 1082014|0 | 9 |
| Cash/NX | 75 | - | - | 9.56e-03 | - | 0.209 | - | 0.044 | - | - | - | - | - | - |
| Equip | 210 | - | - | 0.010 | - | 0.179 | - | 0.186 | - | - | - | - | - | - |
| Etc | 63 | - | - | 8.88e-03 | - | 0.172 | - | 0.016 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.19e-03 | - | 0.039 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 9.20e-03 | - | 0.167 | - | 0.153 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 5.11e-05 | 2.77e-03 | 6.88e-03 | 0.038 | 0.044 | 0.123 | 7.933 | 0.153 | 0.062 | 1082027|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 1.84e-03 | 6.76e-03 | 2.78e-03 | 0.050 | 0.100 | 4.77e-04 | 1.94e-03 |
| quote_add_only | 2000 | 41345 | 2.42e-06 | 9.89e-06 | 7.31e-06 | 0.000 | 22.9 | 1.35e-07 | 1.88e-07 |
| quote_remove_only | 2000 | 23691 | 0.000 | 6.84e-06 | 2.91e-06 | 0.000 | 51.1 | 1.35e-07 | 1.91e-07 |
| sale_with_removal | 2000 | 7075 | 1.77e-03 | 6.76e-03 | 2.69e-03 | 0.000 | 0.000 | 4.61e-04 | 1.73e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.020 | -0.014 | 0.081 |
| Cash/NX block1 (h 3-6) | 1663 | 0.020 | 0.031 | 0.077 |
| Cash/NX block2 (h 6-9) | 823 | 0.019 | 0.020 | 0.064 |
| Cash/NX block3 (h 9-12) | 1570 | -9.31e-03 | 8.28e-04 | 0.066 |
| non-NX block0 (h 0-3) | 5796 | -0.011 | -9.57e-04 | 0.123 |
| non-NX block1 (h 3-6) | 4284 | 7.71e-03 | 0.018 | 0.123 |
| non-NX block2 (h 6-9) | 1797 | 0.054 | 0.044 | 0.130 |
| non-NX block3 (h 9-12) | 5306 | 9.60e-04 | 0.010 | 0.122 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
