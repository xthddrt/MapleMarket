# cq_v1b_outcomes_fixed_alpha

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 6.500 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.079 | 20.0 | 0.111 | 29.2 | 0.013 | 0.021 | 0.053 | 69.5 | 93.0 | 3.147 | 9.300 | 10.8 | 0.546 | 0.129 |
| seen | 9044 | 0.084 | 21.3 | 0.116 | 30.5 | 0.070 | 0.059 | 0.056 | 68.4 | 93.6 | 7.227 | 2.952 | 17.2 | 0.549 | 0.132 |
| sofs | 14902 | 0.077 | 19.3 | 0.108 | 28.4 | -0.021 | -4.84e-03 | 0.051 | 70.2 | 92.6 | 3.153 | 13.2 | 6.905 | 0.543 | 0.127 |
| Etc | 8634 | 0.094 | 24.2 | 0.131 | 35.3 | 8.34e-03 | 0.020 | 0.079 | 69.1 | 92.3 | 2.703 | 10.1 | 11.6 | 0.657 | 0.142 |
| Use | 3743 | 0.097 | 24.9 | 0.129 | 34.7 | 0.040 | 0.047 | 0.067 | 69.6 | 94.2 | 4.710 | 6.198 | 11.9 | 0.631 | 0.147 |
| Cash/NX | 6763 | 0.059 | 14.5 | 0.077 | 19.3 | 0.013 | 0.021 | 0.012 | 69.8 | 93.8 | 5.304 | 9.123 | 9.537 | 0.358 | 0.095 |
| Equip | 4805 | 0.077 | 19.5 | 0.109 | 28.5 | 2.00e-03 | 5.91e-03 | 0.054 | 69.8 | 92.1 | 2.466 | 10.6 | 10.4 | 0.543 | 0.129 |
| Setup | 1 | 0.012 | 2.802 | 0.012 | 2.802 | 0.012 | 0.012 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.329 | 0.128 |
| no_fat_finger | 23908 | 0.079 | 20.0 | 0.108 | 28.3 | 0.014 | 0.021 | 0.051 | 69.6 | 93.1 | 3.136 | 9.206 | 10.8 | 0.519 | 0.129 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.037 | -0.075 | -0.011 | 60.9 | 0.000 |
| B1_median20 | 23946 | 394 | 2.06e-03 | 8.56e-04 | 3.33e-03 | 45.9 | 0.000 |
| B2_spec_blend | 23946 | 394 | 2.14e-03 | 8.45e-04 | 3.55e-03 | 41.4 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 7.61e-04 | 0.010 | 0.019 | 0.160 | 0.160 | 0.607 | 0.000 | 27.4 | 0.614 | 0.102 | 1007147 | 2 |
| Cash/NX | 75 | - | - | 9.60e-03 | - | 0.210 | - | 0.625 | - | - | - | - | - | - |
| Equip | 210 | - | - | 0.011 | - | 0.129 | - | 0.735 | - | - | - | - | - | - |
| Etc | 63 | - | - | 0.010 | - | 0.186 | - | 0.259 | - | - | - | - | - | - |
| Setup | 1 | - | - | 3.74e-03 | - | 0.066 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 0.011 | - | 0.173 | - | 0.522 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 5.26e-05 | 2.63e-03 | 4.92e-03 | 0.028 | 0.038 | 0.000 | 0.000 | 0.000 | 0.013 | 2040001 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 2.00e-03 | 7.57e-03 | 3.18e-03 | 0.350 | 0.250 | 9.60e-04 | 2.09e-03 |
| quote_add_only | 2000 | 41345 | 0.000 | 3.47e-06 | 2.47e-06 | 0.000 | 85.1 | 1.35e-07 | 4.57e-07 |
| quote_remove_only | 2000 | 23691 | 0.000 | 3.65e-06 | 1.67e-06 | 0.000 | 82.3 | 1.36e-07 | 4.62e-07 |
| sale_with_removal | 2000 | 7075 | 2.00e-03 | 7.41e-03 | 3.11e-03 | 0.150 | 0.050 | 8.93e-04 | 1.97e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -3.86e-03 | 4.06e-03 | 0.081 |
| Cash/NX block1 (h 3-6) | 1663 | 0.030 | 0.040 | 0.080 |
| Cash/NX block2 (h 6-9) | 823 | 0.038 | 0.035 | 0.070 |
| Cash/NX block3 (h 9-12) | 1570 | 0.010 | 0.018 | 0.069 |
| non-NX block0 (h 0-3) | 5796 | -6.04e-03 | 5.12e-04 | 0.122 |
| non-NX block1 (h 3-6) | 4284 | 0.014 | 0.023 | 0.123 |
| non-NX block2 (h 6-9) | 1797 | 0.066 | 0.057 | 0.135 |
| non-NX block3 (h 9-12) | 5306 | 0.016 | 0.026 | 0.125 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 104.4 |
