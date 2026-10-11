# robust_ewma_v4_stable

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 59.7 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.077 | 19.3 | 0.111 | 29.1 | -0.027 | -0.019 | 0.057 | 71.7 | 93.0 | 4.337 | 12.7 | 5.663 | 0.559 | 0.132 |
| seen | 9044 | 0.070 | 17.6 | 0.102 | 26.5 | 0.026 | 0.017 | 0.046 | 76.8 | 95.8 | 5.920 | 4.080 | 9.487 | 0.513 | 0.136 |
| sofs | 14902 | 0.080 | 20.4 | 0.116 | 30.7 | -0.059 | -0.041 | 0.064 | 68.6 | 91.4 | 7.897 | 17.9 | 3.342 | 0.586 | 0.127 |
| Etc | 8634 | 0.098 | 25.2 | 0.130 | 35.0 | -0.027 | -0.013 | 0.084 | 72.5 | 92.9 | 3.470 | 11.4 | 7.030 | 0.662 | 0.150 |
| Use | 3743 | 0.087 | 22.2 | 0.123 | 32.8 | -6.09e-03 | 1.97e-03 | 0.061 | 71.0 | 93.9 | 3.321 | 9.752 | 6.679 | 0.620 | 0.136 |
| Cash/NX | 6763 | 0.056 | 13.7 | 0.079 | 20.0 | -0.039 | -0.030 | 0.019 | 71.1 | 92.3 | 6.836 | 16.4 | 3.164 | 0.396 | 0.097 |
| Equip | 4805 | 0.081 | 20.4 | 0.111 | 29.1 | -0.025 | -0.017 | 0.059 | 71.8 | 93.5 | 4.069 | 12.0 | 5.931 | 0.554 | 0.136 |
| Setup | 1 | 0.023 | 5.357 | 0.023 | 5.357 | -0.023 | -0.023 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.384 | 0.150 |
| no_fat_finger | 23908 | 0.077 | 19.3 | 0.108 | 28.3 | -0.026 | -0.019 | 0.055 | 71.8 | 93.2 | 4.378 | 12.6 | 5.622 | 0.532 | 0.132 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.037 | -0.074 | -0.011 | 64.5 | 0.254 |
| B1_median20 | 23946 | 394 | 1.84e-03 | 6.17e-04 | 3.18e-03 | 48.7 | 0.000 |
| B2_spec_blend | 23946 | 394 | 1.92e-03 | 7.96e-04 | 3.10e-03 | 40.1 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 8.13e-04 | 2.81e-03 | 4.09e-03 | 0.062 | 0.078 | 0.000 | 0.000 | 0.000 | 0.000 | 0.011 | 4000025 | 63 |
| Cash/NX | 75 | - | - | 3.43e-03 | - | 0.141 | - | 0.000 | - | - | - | - | - | - |
| Equip | 210 | - | - | 2.48e-03 | - | 0.053 | - | 0.000 | - | - | - | - | - | - |
| Etc | 63 | - | - | 2.53e-03 | - | 0.046 | - | 0.000 | - | - | - | - | - | - |
| Setup | 1 | - | - | 4.09e-04 | - | 0.016 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 2.57e-03 | - | 0.068 | - | 0.000 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 2.96e-04 | 1.45e-03 | 2.50e-03 | 0.028 | 0.035 | 0.000 | 0.000 | 0.000 | 5.40e-03 | 1092000|+ |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 2.43e-06 | 8.23e-06 | 3.54e-06 | 0.000 | 0.000 | 8.40e-07 | 2.97e-06 |
| quote_add_only | 2000 | 41345 | 2.01e-06 | 6.87e-06 | 2.96e-06 | 0.000 | 0.000 | 9.57e-07 | 3.07e-06 |
| quote_remove_only | 2000 | 23691 | 2.03e-06 | 6.87e-06 | 2.92e-06 | 0.000 | 0.000 | 8.34e-07 | 3.02e-06 |
| sale_with_removal | 2000 | 7075 | 2.27e-06 | 6.99e-06 | 3.10e-06 | 0.000 | 0.000 | 7.65e-07 | 2.52e-06 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.040 | -0.034 | 0.086 |
| Cash/NX block1 (h 3-6) | 1663 | -0.023 | -0.010 | 0.073 |
| Cash/NX block2 (h 6-9) | 823 | -0.022 | -0.019 | 0.062 |
| Cash/NX block3 (h 9-12) | 1570 | -0.062 | -0.045 | 0.082 |
| non-NX block0 (h 0-3) | 5796 | -0.036 | -0.025 | 0.125 |
| non-NX block1 (h 3-6) | 4284 | -0.026 | -0.017 | 0.123 |
| non-NX block2 (h 6-9) | 1797 | 0.028 | 0.019 | 0.125 |
| non-NX block3 (h 9-12) | 5306 | -0.022 | -8.73e-03 | 0.121 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 235.5 |
