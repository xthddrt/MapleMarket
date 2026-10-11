# hier2_smoothest

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 1.100 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.076 | 19.1 | 0.109 | 28.5 | -4.84e-03 | 3.40e-03 | 0.054 | 69.8 | 92.7 | 1.740 | 11.5 | 8.849 | 0.542 | 0.125 |
| seen | 9044 | 0.076 | 19.0 | 0.107 | 27.9 | 0.052 | 0.041 | 0.050 | 71.5 | 94.4 | 6.539 | 3.461 | 14.5 | 0.520 | 0.129 |
| sofs | 14902 | 0.076 | 19.2 | 0.110 | 28.9 | -0.039 | -0.022 | 0.057 | 68.7 | 91.7 | 6.307 | 16.3 | 5.415 | 0.556 | 0.122 |
| Etc | 8634 | 0.092 | 23.6 | 0.130 | 35.0 | -3.53e-03 | 6.98e-03 | 0.081 | 70.0 | 92.8 | 2.136 | 10.6 | 10.3 | 0.653 | 0.144 |
| Use | 3743 | 0.091 | 23.4 | 0.124 | 32.9 | 0.010 | 0.021 | 0.063 | 66.8 | 92.5 | 2.974 | 9.885 | 11.0 | 0.612 | 0.125 |
| Cash/NX | 6763 | 0.054 | 13.2 | 0.074 | 18.7 | -9.28e-03 | 1.27e-03 | 0.014 | 69.9 | 92.3 | 3.574 | 13.6 | 6.757 | 0.366 | 0.089 |
| Equip | 4805 | 0.076 | 19.2 | 0.107 | 28.1 | -0.013 | -5.06e-03 | 0.056 | 71.5 | 93.2 | 2.383 | 11.2 | 7.617 | 0.538 | 0.130 |
| Setup | 1 | 0.013 | 3.067 | 0.013 | 3.067 | -0.013 | -0.013 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.440 | 0.172 |
| no_fat_finger | 23908 | 0.076 | 19.1 | 0.106 | 27.7 | -4.24e-03 | 3.57e-03 | 0.053 | 69.9 | 92.8 | 1.727 | 11.4 | 8.813 | 0.516 | 0.125 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.039 | -0.077 | -0.013 | 65.0 | 0.254 |
| B1_median20 | 23946 | 394 | -1.88e-04 | -1.14e-03 | 7.63e-04 | 52.0 | 0.000 |
| B2_spec_blend | 23946 | 394 | -1.09e-04 | -1.09e-03 | 9.01e-04 | 48.2 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.46e-03 | 0.010 | 0.016 | 0.197 | 0.193 | 0.175 | 0.000 | 13.7 | 0.282 | 0.054 | 1082014|0 | 9 |
| Cash/NX | 75 | - | - | 9.58e-03 | - | 0.223 | - | 0.164 | - | - | - | - | - | - |
| Equip | 210 | - | - | 0.011 | - | 0.194 | - | 0.213 | - | - | - | - | - | - |
| Etc | 63 | - | - | 0.010 | - | 0.209 | - | 0.136 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.85e-03 | - | 0.059 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 9.02e-03 | - | 0.179 | - | 0.104 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.17e-04 | 2.88e-03 | 6.71e-03 | 0.042 | 0.048 | 0.148 | 9.856 | 0.187 | 0.056 | 1082027|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 1.79e-03 | 6.50e-03 | 2.75e-03 | 0.050 | 0.100 | 4.85e-04 | 1.95e-03 |
| quote_add_only | 2000 | 41345 | 6.48e-06 | 3.24e-05 | 1.53e-05 | 0.000 | 22.9 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 23691 | 0.000 | 2.29e-05 | 7.95e-06 | 0.000 | 51.1 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 7075 | 1.73e-03 | 6.47e-03 | 2.63e-03 | 0.000 | 0.000 | 4.74e-04 | 1.75e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.025 | -0.017 | 0.082 |
| Cash/NX block1 (h 3-6) | 1663 | 0.016 | 0.027 | 0.076 |
| Cash/NX block2 (h 6-9) | 823 | 9.02e-03 | 9.97e-03 | 0.063 |
| Cash/NX block3 (h 9-12) | 1570 | -0.019 | -8.84e-03 | 0.066 |
| non-NX block0 (h 0-3) | 5796 | -0.018 | -8.46e-03 | 0.122 |
| non-NX block1 (h 3-6) | 4284 | 5.88e-03 | 0.017 | 0.122 |
| non-NX block2 (h 6-9) | 1797 | 0.045 | 0.038 | 0.128 |
| non-NX block3 (h 9-12) | 5306 | -0.010 | 5.39e-04 | 0.121 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 461.5 |
