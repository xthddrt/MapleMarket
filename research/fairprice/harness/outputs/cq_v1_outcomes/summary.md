# cq_v1_outcomes

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 6.600 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.079 | 20.0 | 0.111 | 29.1 | 0.013 | 0.020 | 0.053 | 69.6 | 93.0 | 3.143 | 9.329 | 10.7 | 0.545 | 0.129 |
| seen | 9044 | 0.084 | 21.2 | 0.115 | 30.4 | 0.069 | 0.059 | 0.056 | 68.6 | 93.6 | 7.083 | 2.974 | 17.1 | 0.548 | 0.132 |
| sofs | 14902 | 0.077 | 19.4 | 0.108 | 28.4 | -0.021 | -5.03e-03 | 0.051 | 70.2 | 92.6 | 3.186 | 13.2 | 6.898 | 0.544 | 0.127 |
| Etc | 8634 | 0.094 | 24.2 | 0.131 | 35.3 | 7.95e-03 | 0.020 | 0.078 | 69.1 | 92.3 | 2.692 | 10.1 | 11.5 | 0.657 | 0.142 |
| Use | 3743 | 0.096 | 24.9 | 0.129 | 34.7 | 0.040 | 0.047 | 0.067 | 69.6 | 94.1 | 4.694 | 6.252 | 12.0 | 0.631 | 0.147 |
| Cash/NX | 6763 | 0.059 | 14.5 | 0.077 | 19.3 | 0.012 | 0.021 | 0.011 | 70.0 | 93.8 | 5.245 | 9.182 | 9.463 | 0.358 | 0.095 |
| Equip | 4805 | 0.078 | 19.6 | 0.109 | 28.5 | 1.52e-03 | 5.28e-03 | 0.054 | 69.8 | 92.1 | 2.425 | 10.6 | 10.2 | 0.542 | 0.129 |
| Setup | 1 | 0.012 | 2.806 | 0.012 | 2.806 | 0.012 | 0.012 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.330 | 0.129 |
| no_fat_finger | 23908 | 0.079 | 20.0 | 0.108 | 28.3 | 0.014 | 0.020 | 0.051 | 69.7 | 93.1 | 3.132 | 9.235 | 10.7 | 0.519 | 0.129 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.037 | -0.075 | -0.011 | 60.9 | 0.000 |
| B1_median20 | 23946 | 394 | 1.98e-03 | 7.92e-04 | 3.24e-03 | 46.4 | 0.000 |
| B2_spec_blend | 23946 | 394 | 2.06e-03 | 7.77e-04 | 3.47e-03 | 41.6 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 7.49e-04 | 0.010 | 0.019 | 0.159 | 0.160 | 0.524 | 0.000 | 27.4 | 0.614 | 0.102 | 1007147 | 2 |
| Cash/NX | 75 | - | - | 9.63e-03 | - | 0.208 | - | 0.625 | - | - | - | - | - | - |
| Equip | 210 | - | - | 0.011 | - | 0.129 | - | 0.570 | - | - | - | - | - | - |
| Etc | 63 | - | - | 0.010 | - | 0.186 | - | 0.259 | - | - | - | - | - | - |
| Setup | 1 | - | - | 3.57e-03 | - | 0.067 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 0.011 | - | 0.173 | - | 0.522 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 5.25e-05 | 2.63e-03 | 4.90e-03 | 0.028 | 0.038 | 0.000 | 0.000 | 0.000 | 0.013 | 2040001 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 2.00e-03 | 7.57e-03 | 3.18e-03 | 0.300 | 0.250 | 9.64e-04 | 2.09e-03 |
| quote_add_only | 2000 | 41345 | 0.000 | 3.46e-06 | 2.38e-06 | 0.000 | 85.1 | 1.36e-07 | 4.59e-07 |
| quote_remove_only | 2000 | 23691 | 0.000 | 3.66e-06 | 1.60e-06 | 0.000 | 82.3 | 1.37e-07 | 4.65e-07 |
| sale_with_removal | 2000 | 7075 | 1.98e-03 | 7.37e-03 | 3.11e-03 | 0.200 | 0.050 | 8.94e-04 | 1.97e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -4.39e-03 | 3.20e-03 | 0.081 |
| Cash/NX block1 (h 3-6) | 1663 | 0.030 | 0.040 | 0.080 |
| Cash/NX block2 (h 6-9) | 823 | 0.038 | 0.035 | 0.069 |
| Cash/NX block3 (h 9-12) | 1570 | 0.010 | 0.018 | 0.069 |
| non-NX block0 (h 0-3) | 5796 | -6.40e-03 | 2.31e-04 | 0.122 |
| non-NX block1 (h 3-6) | 4284 | 0.014 | 0.023 | 0.123 |
| non-NX block2 (h 6-9) | 1797 | 0.066 | 0.057 | 0.135 |
| non-NX block3 (h 9-12) | 5306 | 0.016 | 0.025 | 0.125 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 104.4 |
