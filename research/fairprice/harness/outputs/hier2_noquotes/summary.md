# hier2_noquotes

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 0.300 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.077 | 19.3 | 0.110 | 28.7 | -2.74e-03 | 4.90e-03 | 0.055 | 69.1 | 92.5 | 1.773 | 11.4 | 9.400 | 0.544 | 0.124 |
| seen | 9044 | 0.077 | 19.3 | 0.108 | 28.3 | 0.054 | 0.042 | 0.052 | 70.3 | 94.2 | 6.484 | 3.516 | 15.3 | 0.525 | 0.128 |
| sofs | 14902 | 0.077 | 19.3 | 0.111 | 29.0 | -0.037 | -0.022 | 0.057 | 68.4 | 91.5 | 6.159 | 16.2 | 5.811 | 0.556 | 0.121 |
| Etc | 8634 | 0.093 | 23.9 | 0.131 | 35.2 | -1.17e-03 | 8.73e-03 | 0.081 | 69.1 | 92.4 | 2.182 | 10.8 | 10.8 | 0.655 | 0.141 |
| Use | 3743 | 0.092 | 23.6 | 0.124 | 33.1 | 0.012 | 0.020 | 0.065 | 67.0 | 92.7 | 2.530 | 9.698 | 10.7 | 0.617 | 0.129 |
| Cash/NX | 6763 | 0.055 | 13.4 | 0.075 | 18.9 | -7.77e-03 | 1.29e-03 | 0.016 | 69.1 | 92.1 | 3.160 | 13.2 | 7.571 | 0.367 | 0.088 |
| Equip | 4805 | 0.077 | 19.4 | 0.109 | 28.4 | -9.75e-03 | -4.83e-03 | 0.056 | 70.7 | 93.1 | 2.154 | 11.2 | 8.470 | 0.538 | 0.128 |
| Setup | 1 | 0.054 | 13.2 | 0.054 | 13.2 | -0.054 | -0.054 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.423 | 0.165 |
| no_fat_finger | 23908 | 0.076 | 19.3 | 0.107 | 27.9 | -2.13e-03 | 5.01e-03 | 0.053 | 69.2 | 92.7 | 1.760 | 11.3 | 9.365 | 0.518 | 0.124 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.038 | -0.076 | -0.012 | 65.0 | 0.000 |
| B1_median20 | 23946 | 394 | 6.44e-04 | -3.50e-04 | 1.78e-03 | 50.8 | 0.000 |
| B2_spec_blend | 23946 | 394 | 7.24e-04 | -3.65e-04 | 1.90e-03 | 44.7 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.49e-03 | 0.014 | 0.026 | 0.239 | 0.240 | 1.682 | 1.000 | 57.0 | 1.917 | 0.064 | 1082014|0 | 9 |
| Cash/NX | 75 | - | - | 0.013 | - | 0.254 | - | 0.589 | - | - | - | - | - | - |
| Equip | 210 | - | - | 0.017 | - | 0.242 | - | 2.585 | - | - | - | - | - | - |
| Etc | 63 | - | - | 0.012 | - | 0.237 | - | 0.892 | - | - | - | - | - | - |
| Setup | 1 | - | - | 2.67e-03 | - | 0.064 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 0.012 | - | 0.203 | - | 0.846 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 0.000 | 2.99e-03 | 6.73e-03 | 0.038 | 0.043 | 0.117 | 7.692 | 0.149 | 0.058 | 1082027|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 2.02e-03 | 9.09e-03 | 3.66e-03 | 1.350 | 0.100 | 4.82e-04 | 2.03e-03 |
| quote_add_only | 2000 | 41345 | 6.47e-06 | 3.24e-05 | 1.60e-05 | 0.000 | 22.9 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 23691 | 0.000 | 2.28e-05 | 8.33e-06 | 0.000 | 51.1 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 7075 | 1.99e-03 | 9.41e-03 | 3.69e-03 | 1.550 | 0.000 | 4.69e-04 | 1.95e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.022 | -0.015 | 0.083 |
| Cash/NX block1 (h 3-6) | 1663 | 0.018 | 0.029 | 0.077 |
| Cash/NX block2 (h 6-9) | 823 | 7.04e-03 | 5.77e-03 | 0.063 |
| Cash/NX block3 (h 9-12) | 1570 | -0.019 | -9.83e-03 | 0.067 |
| non-NX block0 (h 0-3) | 5796 | -0.017 | -9.37e-03 | 0.123 |
| non-NX block1 (h 3-6) | 4284 | 9.50e-03 | 0.019 | 0.123 |
| non-NX block2 (h 6-9) | 1797 | 0.049 | 0.038 | 0.129 |
| non-NX block3 (h 9-12) | 5306 | -7.84e-03 | 1.34e-03 | 0.122 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 267.5 |
