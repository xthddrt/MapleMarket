# hier2_main

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 0.400 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.076 | 19.1 | 0.109 | 28.4 | -3.41e-03 | 4.67e-03 | 0.054 | 69.4 | 92.6 | 1.915 | 11.4 | 9.075 | 0.541 | 0.124 |
| seen | 9044 | 0.076 | 19.1 | 0.107 | 27.9 | 0.054 | 0.043 | 0.051 | 71.0 | 94.3 | 6.605 | 3.395 | 15.0 | 0.521 | 0.128 |
| sofs | 14902 | 0.076 | 19.0 | 0.110 | 28.7 | -0.038 | -0.021 | 0.055 | 68.5 | 91.6 | 6.266 | 16.3 | 5.503 | 0.553 | 0.121 |
| Etc | 8634 | 0.092 | 23.6 | 0.130 | 35.0 | -1.16e-03 | 9.76e-03 | 0.079 | 69.6 | 92.6 | 2.101 | 10.4 | 10.7 | 0.653 | 0.143 |
| Use | 3743 | 0.090 | 23.1 | 0.123 | 32.7 | 8.47e-03 | 0.018 | 0.064 | 66.4 | 92.5 | 2.680 | 10.2 | 10.6 | 0.609 | 0.123 |
| Cash/NX | 6763 | 0.054 | 13.3 | 0.075 | 18.7 | -8.91e-03 | 1.46e-03 | 0.014 | 69.9 | 92.3 | 3.426 | 13.4 | 6.890 | 0.366 | 0.089 |
| Equip | 4805 | 0.076 | 19.1 | 0.107 | 27.8 | -8.96e-03 | -2.19e-03 | 0.055 | 70.8 | 93.0 | 2.112 | 11.2 | 8.054 | 0.534 | 0.128 |
| Setup | 1 | 0.023 | 5.324 | 0.023 | 5.324 | -0.023 | -0.023 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.440 | 0.172 |
| no_fat_finger | 23908 | 0.076 | 19.0 | 0.106 | 27.6 | -2.80e-03 | 4.75e-03 | 0.052 | 69.5 | 92.7 | 1.902 | 11.3 | 9.039 | 0.515 | 0.124 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.039 | -0.077 | -0.013 | 67.0 | 0.254 |
| B1_median20 | 23946 | 394 | -4.49e-04 | -1.34e-03 | 4.30e-04 | 51.3 | 0.000 |
| B2_spec_blend | 23946 | 394 | -3.70e-04 | -1.32e-03 | 5.56e-04 | 47.2 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.54e-03 | 0.011 | 0.019 | 0.212 | 0.212 | 0.477 | 0.000 | 27.6 | 0.622 | 0.064 | 1082014|0 | 9 |
| Cash/NX | 75 | - | - | 0.012 | - | 0.239 | - | 0.399 | - | - | - | - | - | - |
| Equip | 210 | - | - | 0.013 | - | 0.211 | - | 0.709 | - | - | - | - | - | - |
| Etc | 63 | - | - | 0.010 | - | 0.219 | - | 0.136 | - | - | - | - | - | - |
| Setup | 1 | - | - | 2.01e-03 | - | 0.062 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 9.20e-03 | - | 0.180 | - | 0.167 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.22e-04 | 2.83e-03 | 6.74e-03 | 0.042 | 0.047 | 0.153 | 10.3 | 0.195 | 0.045 | 1082027|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 1.77e-03 | 6.58e-03 | 2.85e-03 | 0.150 | 0.100 | 4.81e-04 | 1.95e-03 |
| quote_add_only | 2000 | 41345 | 6.49e-06 | 3.24e-05 | 1.56e-05 | 0.000 | 22.9 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 23691 | 0.000 | 2.28e-05 | 8.01e-06 | 0.000 | 51.1 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 7075 | 1.71e-03 | 6.51e-03 | 2.75e-03 | 0.050 | 0.000 | 4.70e-04 | 1.73e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.025 | -0.017 | 0.082 |
| Cash/NX block1 (h 3-6) | 1663 | 0.017 | 0.029 | 0.076 |
| Cash/NX block2 (h 6-9) | 823 | 7.58e-03 | 7.74e-03 | 0.063 |
| Cash/NX block3 (h 9-12) | 1570 | -0.018 | -8.47e-03 | 0.066 |
| non-NX block0 (h 0-3) | 5796 | -0.018 | -7.92e-03 | 0.121 |
| non-NX block1 (h 3-6) | 4284 | 9.42e-03 | 0.020 | 0.122 |
| non-NX block2 (h 6-9) | 1797 | 0.048 | 0.039 | 0.128 |
| non-NX block3 (h 9-12) | 5306 | -8.61e-03 | 1.85e-03 | 0.121 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 627.7 |
