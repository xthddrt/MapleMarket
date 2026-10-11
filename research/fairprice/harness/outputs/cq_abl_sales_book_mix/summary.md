# cq_abl_sales_book_mix

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 9.200 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.076 | 19.2 | 0.108 | 28.3 | 2.98e-04 | 9.74e-03 | 0.052 | 70.3 | 92.7 | 2.646 | 10.8 | 9.166 | 0.541 | 0.126 |
| seen | 9044 | 0.077 | 19.5 | 0.108 | 28.2 | 0.055 | 0.045 | 0.050 | 71.3 | 94.2 | 6.340 | 3.660 | 14.6 | 0.524 | 0.129 |
| sofs | 14902 | 0.076 | 19.0 | 0.108 | 28.3 | -0.033 | -0.015 | 0.054 | 69.7 | 91.8 | 5.079 | 15.1 | 5.845 | 0.550 | 0.124 |
| Etc | 8634 | 0.093 | 23.8 | 0.129 | 34.7 | -3.50e-03 | 6.96e-03 | 0.079 | 69.1 | 92.1 | 2.414 | 11.3 | 10.3 | 0.653 | 0.141 |
| Use | 3743 | 0.090 | 23.2 | 0.123 | 32.7 | 0.015 | 0.028 | 0.061 | 72.3 | 94.0 | 3.615 | 8.416 | 9.030 | 0.615 | 0.142 |
| Cash/NX | 6763 | 0.056 | 13.7 | 0.074 | 18.6 | 2.88e-04 | 0.013 | 0.013 | 71.1 | 93.3 | 3.500 | 10.9 | 7.393 | 0.359 | 0.092 |
| Equip | 4805 | 0.077 | 19.3 | 0.106 | 27.7 | -4.68e-03 | 1.74e-03 | 0.052 | 69.7 | 91.8 | 2.986 | 11.6 | 9.657 | 0.537 | 0.126 |
| Setup | 1 | 6.30e-03 | 1.461 | 6.30e-03 | 1.461 | -6.30e-03 | -6.30e-03 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.316 | 0.123 |
| no_fat_finger | 23908 | 0.076 | 19.2 | 0.105 | 27.4 | 9.18e-04 | 9.86e-03 | 0.051 | 70.4 | 92.8 | 2.634 | 10.7 | 9.131 | 0.514 | 0.126 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.040 | -0.078 | -0.014 | 69.0 | 0.254 |
| B1_median20 | 23946 | 394 | -9.38e-04 | -1.82e-03 | -5.53e-05 | 51.5 | 0.000 |
| B2_spec_blend | 23946 | 394 | -8.59e-04 | -1.78e-03 | 7.26e-05 | 47.5 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 9.98e-04 | 8.56e-03 | 0.015 | 0.150 | 0.150 | 0.203 | 0.000 | 14.7 | 0.303 | 0.057 | 1092000|+ | 7 |
| Cash/NX | 75 | - | - | 8.92e-03 | - | 0.218 | - | 0.428 | - | - | - | - | - | - |
| Equip | 210 | - | - | 8.26e-03 | - | 0.118 | - | 0.146 | - | - | - | - | - | - |
| Etc | 63 | - | - | 8.79e-03 | - | 0.161 | - | 0.097 | - | - | - | - | - | - |
| Setup | 1 | - | - | 2.74e-03 | - | 0.066 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 8.34e-03 | - | 0.161 | - | 0.234 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 7.02e-05 | 2.57e-03 | 4.78e-03 | 0.028 | 0.037 | 2.40e-03 | 0.240 | 4.15e-03 | 0.013 | 2040001 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 1.84e-03 | 6.39e-03 | 2.71e-03 | 0.000 | 0.000 | 9.68e-04 | 2.05e-03 |
| quote_add_only | 2000 | 41345 | 1.53e-05 | 2.01e-04 | 1.10e-04 | 0.000 | 0.000 | 3.74e-07 | 1.18e-05 |
| quote_remove_only | 2000 | 23691 | 1.48e-09 | 9.62e-06 | 3.59e-06 | 0.000 | 0.000 | 1.41e-07 | 4.74e-07 |
| sale_with_removal | 2000 | 7075 | 1.69e-03 | 5.67e-03 | 2.43e-03 | 0.050 | 0.000 | 8.85e-04 | 1.92e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.012 | -4.12e-03 | 0.081 |
| Cash/NX block1 (h 3-6) | 1663 | 0.020 | 0.032 | 0.077 |
| Cash/NX block2 (h 6-9) | 823 | 0.022 | 0.023 | 0.064 |
| Cash/NX block3 (h 9-12) | 1570 | -0.010 | -5.26e-04 | 0.065 |
| non-NX block0 (h 0-3) | 5796 | -0.013 | -4.32e-03 | 0.121 |
| non-NX block1 (h 3-6) | 4284 | 4.92e-03 | 0.016 | 0.121 |
| non-NX block2 (h 6-9) | 1797 | 0.048 | 0.039 | 0.128 |
| non-NX block3 (h 9-12) | 5306 | -5.01e-03 | 4.91e-03 | 0.121 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 71.6 |
