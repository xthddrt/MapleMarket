# robust_ewma_v2_flow

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 2.200 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.076 | 19.1 | 0.109 | 28.5 | -0.018 | -0.011 | 0.054 | 71.3 | 92.8 | 3.051 | 12.4 | 6.949 | 0.551 | 0.127 |
| seen | 9044 | 0.070 | 17.6 | 0.102 | 26.4 | 0.036 | 0.023 | 0.047 | 75.9 | 95.3 | 6.252 | 3.748 | 11.3 | 0.512 | 0.132 |
| sofs | 14902 | 0.079 | 19.9 | 0.113 | 29.7 | -0.051 | -0.033 | 0.059 | 68.5 | 91.2 | 7.675 | 17.7 | 4.281 | 0.574 | 0.123 |
| Etc | 8634 | 0.097 | 25.0 | 0.129 | 34.6 | -0.019 | -5.28e-03 | 0.080 | 72.1 | 92.5 | 5.219 | 11.3 | 8.351 | 0.657 | 0.141 |
| Use | 3743 | 0.087 | 22.3 | 0.121 | 32.2 | 1.71e-04 | 7.26e-03 | 0.061 | 70.5 | 94.0 | 2.279 | 9.565 | 7.988 | 0.612 | 0.129 |
| Cash/NX | 6763 | 0.055 | 13.5 | 0.077 | 19.4 | -0.033 | -0.025 | 0.018 | 70.4 | 92.1 | 6.546 | 16.5 | 3.771 | 0.388 | 0.093 |
| Equip | 4805 | 0.078 | 19.6 | 0.108 | 28.1 | -0.011 | -6.23e-03 | 0.055 | 71.8 | 93.0 | 2.404 | 10.8 | 8.096 | 0.540 | 0.131 |
| Setup | 1 | 0.022 | 5.194 | 0.022 | 5.194 | -0.022 | -0.022 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.356 | 0.139 |
| no_fat_finger | 23908 | 0.076 | 19.1 | 0.106 | 27.6 | -0.018 | -0.011 | 0.053 | 71.4 | 92.9 | 3.090 | 12.3 | 6.910 | 0.524 | 0.127 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.039 | -0.077 | -0.013 | 68.0 | 0.254 |
| B1_median20 | 23946 | 394 | -2.74e-04 | -1.25e-03 | 7.18e-04 | 57.6 | 0.000 |
| B2_spec_blend | 23946 | 394 | -1.95e-04 | -1.09e-03 | 7.24e-04 | 46.2 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 8.77e-04 | 3.06e-03 | 4.54e-03 | 0.076 | 0.087 | 0.000 | 0.000 | 0.000 | 0.000 | 0.016 | 4000025 | 63 |
| Cash/NX | 75 | - | - | 3.30e-03 | - | 0.138 | - | 0.000 | - | - | - | - | - | - |
| Equip | 210 | - | - | 2.85e-03 | - | 0.063 | - | 0.000 | - | - | - | - | - | - |
| Etc | 63 | - | - | 3.01e-03 | - | 0.056 | - | 0.000 | - | - | - | - | - | - |
| Setup | 1 | - | - | 2.45e-03 | - | 0.060 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 3.12e-03 | - | 0.081 | - | 0.000 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 2.85e-04 | 1.38e-03 | 2.31e-03 | 0.026 | 0.034 | 0.000 | 0.000 | 0.000 | 5.76e-03 | 1092000|+ |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 2.93e-06 | 8.81e-06 | 3.99e-06 | 0.000 | 0.000 | 8.37e-07 | 2.93e-06 |
| quote_add_only | 2000 | 41345 | 2.61e-06 | 8.27e-06 | 3.66e-06 | 0.000 | 0.000 | 9.27e-07 | 2.99e-06 |
| quote_remove_only | 2000 | 23691 | 2.47e-06 | 7.72e-06 | 3.38e-06 | 0.000 | 0.000 | 7.81e-07 | 2.89e-06 |
| sale_with_removal | 2000 | 7075 | 2.63e-06 | 7.81e-06 | 3.53e-06 | 0.000 | 0.000 | 7.39e-07 | 2.43e-06 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.039 | -0.033 | 0.085 |
| Cash/NX block1 (h 3-6) | 1663 | -0.014 | -7.87e-04 | 0.071 |
| Cash/NX block2 (h 6-9) | 823 | -0.013 | -0.012 | 0.060 |
| Cash/NX block3 (h 9-12) | 1570 | -0.055 | -0.037 | 0.077 |
| non-NX block0 (h 0-3) | 5796 | -0.027 | -0.019 | 0.122 |
| non-NX block1 (h 3-6) | 4284 | -0.014 | -4.29e-03 | 0.120 |
| non-NX block2 (h 6-9) | 1797 | 0.039 | 0.027 | 0.125 |
| non-NX block3 (h 9-12) | 5306 | -0.013 | -1.06e-03 | 0.120 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 90.4 |
