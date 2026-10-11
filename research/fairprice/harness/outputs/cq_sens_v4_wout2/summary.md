# cq_sens_v4_wout2

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 3.200 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.080 | 20.1 | 0.111 | 29.1 | 0.012 | 0.021 | 0.054 | 70.1 | 93.1 | 3.297 | 9.417 | 10.3 | 0.547 | 0.131 |
| seen | 9044 | 0.085 | 21.5 | 0.116 | 30.5 | 0.072 | 0.063 | 0.058 | 69.6 | 93.9 | 7.293 | 2.742 | 16.7 | 0.550 | 0.135 |
| sofs | 14902 | 0.076 | 19.2 | 0.108 | 28.3 | -0.025 | -7.81e-03 | 0.051 | 70.5 | 92.6 | 3.625 | 13.5 | 6.375 | 0.545 | 0.128 |
| Etc | 8634 | 0.097 | 25.0 | 0.134 | 36.1 | 0.013 | 0.019 | 0.084 | 69.7 | 92.6 | 3.167 | 9.613 | 11.8 | 0.666 | 0.148 |
| Use | 3743 | 0.092 | 23.7 | 0.125 | 33.2 | 0.022 | 0.034 | 0.061 | 71.6 | 94.1 | 4.053 | 7.801 | 9.939 | 0.617 | 0.140 |
| Cash/NX | 6763 | 0.058 | 14.3 | 0.076 | 19.1 | 8.95e-03 | 0.022 | 0.012 | 70.0 | 93.8 | 5.245 | 9.715 | 8.280 | 0.359 | 0.094 |
| Equip | 4805 | 0.078 | 19.7 | 0.109 | 28.4 | 7.12e-03 | 9.58e-03 | 0.052 | 70.1 | 92.4 | 3.236 | 9.906 | 10.7 | 0.542 | 0.131 |
| Setup | 1 | 0.026 | 6.284 | 0.026 | 6.284 | 0.026 | 0.026 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.316 | 0.123 |
| no_fat_finger | 23908 | 0.079 | 20.0 | 0.108 | 28.3 | 0.013 | 0.021 | 0.052 | 70.3 | 93.3 | 3.318 | 9.323 | 10.2 | 0.521 | 0.131 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.037 | -0.075 | -0.011 | 68.3 | 0.254 |
| B1_median20 | 23946 | 394 | 2.02e-03 | 4.53e-04 | 3.54e-03 | 50.8 | 0.000 |
| B2_spec_blend | 23946 | 394 | 2.10e-03 | 4.44e-04 | 3.78e-03 | 43.4 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.21e-03 | 9.03e-03 | 0.016 | 0.171 | 0.170 | 0.212 | 0.000 | 17.5 | 0.340 | 0.057 | 1092000|+ | 7 |
| Cash/NX | 75 | - | - | 0.010 | - | 0.232 | - | 0.472 | - | - | - | - | - | - |
| Equip | 210 | - | - | 8.82e-03 | - | 0.143 | - | 0.156 | - | - | - | - | - | - |
| Etc | 63 | - | - | 8.83e-03 | - | 0.199 | - | 0.111 | - | - | - | - | - | - |
| Setup | 1 | - | - | 6.41e-03 | - | 0.116 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 8.73e-03 | - | 0.168 | - | 0.196 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 7.58e-05 | 2.66e-03 | 5.00e-03 | 0.028 | 0.038 | 0.000 | 0.000 | 0.000 | 0.013 | 2040001 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 1.82e-03 | 5.89e-03 | 2.56e-03 | 0.000 | 0.000 | 9.74e-04 | 2.09e-03 |
| quote_add_only | 2000 | 41345 | 1.43e-05 | 2.02e-04 | 1.08e-04 | 0.000 | 0.000 | 2.76e-07 | 9.40e-06 |
| quote_remove_only | 2000 | 23691 | 1.48e-09 | 1.05e-05 | 6.35e-06 | 0.000 | 0.000 | 1.40e-07 | 4.70e-07 |
| sale_with_removal | 2000 | 7075 | 2.07e-03 | 5.84e-03 | 2.76e-03 | 0.050 | 0.000 | 8.81e-04 | 2.01e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -5.66e-03 | 3.08e-03 | 0.080 |
| Cash/NX block1 (h 3-6) | 1663 | 0.026 | 0.038 | 0.079 |
| Cash/NX block2 (h 6-9) | 823 | 0.030 | 0.031 | 0.068 |
| Cash/NX block3 (h 9-12) | 1570 | 4.82e-03 | 0.020 | 0.070 |
| non-NX block0 (h 0-3) | 5796 | -6.10e-03 | 1.32e-03 | 0.121 |
| non-NX block1 (h 3-6) | 4284 | 0.017 | 0.028 | 0.124 |
| non-NX block2 (h 6-9) | 1797 | 0.065 | 0.059 | 0.134 |
| non-NX block3 (h 9-12) | 5306 | 0.014 | 0.023 | 0.126 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
