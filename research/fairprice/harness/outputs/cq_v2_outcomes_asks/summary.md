# cq_v2_outcomes_asks

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 10.1 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.079 | 20.1 | 0.111 | 29.2 | 0.013 | 0.020 | 0.053 | 69.6 | 93.0 | 3.155 | 9.346 | 10.8 | 0.546 | 0.129 |
| seen | 9044 | 0.084 | 21.3 | 0.115 | 30.5 | 0.069 | 0.059 | 0.056 | 68.7 | 93.7 | 7.172 | 3.052 | 17.2 | 0.549 | 0.132 |
| sofs | 14902 | 0.077 | 19.4 | 0.109 | 28.4 | -0.021 | -5.10e-03 | 0.051 | 70.2 | 92.6 | 3.166 | 13.2 | 6.945 | 0.544 | 0.127 |
| Etc | 8634 | 0.094 | 24.1 | 0.131 | 35.3 | 7.50e-03 | 0.019 | 0.078 | 69.3 | 92.4 | 2.669 | 10.1 | 11.5 | 0.657 | 0.142 |
| Use | 3743 | 0.097 | 24.9 | 0.130 | 34.8 | 0.041 | 0.047 | 0.068 | 69.4 | 94.2 | 4.764 | 6.252 | 12.2 | 0.632 | 0.146 |
| Cash/NX | 6763 | 0.059 | 14.5 | 0.077 | 19.3 | 0.013 | 0.021 | 0.011 | 70.0 | 93.8 | 5.112 | 9.064 | 9.596 | 0.358 | 0.095 |
| Equip | 4805 | 0.078 | 19.6 | 0.109 | 28.5 | 8.44e-04 | 4.23e-03 | 0.054 | 69.7 | 92.0 | 2.362 | 10.8 | 10.3 | 0.543 | 0.129 |
| Setup | 1 | 0.013 | 2.979 | 0.013 | 2.979 | 0.013 | 0.013 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.330 | 0.129 |
| no_fat_finger | 23908 | 0.079 | 20.0 | 0.108 | 28.3 | 0.014 | 0.020 | 0.051 | 69.7 | 93.2 | 3.145 | 9.252 | 10.8 | 0.520 | 0.129 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.037 | -0.075 | -0.011 | 61.2 | 0.000 |
| B1_median20 | 23946 | 394 | 2.10e-03 | 8.81e-04 | 3.36e-03 | 45.4 | 0.000 |
| B2_spec_blend | 23946 | 394 | 2.18e-03 | 8.70e-04 | 3.60e-03 | 40.1 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 7.34e-04 | 0.010 | 0.019 | 0.157 | 0.158 | 0.485 | 0.000 | 25.2 | 0.577 | 0.101 | 1007147 | 2 |
| Cash/NX | 75 | - | - | 9.54e-03 | - | 0.207 | - | 0.612 | - | - | - | - | - | - |
| Equip | 210 | - | - | 0.010 | - | 0.125 | - | 0.516 | - | - | - | - | - | - |
| Etc | 63 | - | - | 9.97e-03 | - | 0.184 | - | 0.275 | - | - | - | - | - | - |
| Setup | 1 | - | - | 3.47e-03 | - | 0.065 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 0.011 | - | 0.173 | - | 0.448 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 5.22e-05 | 2.63e-03 | 4.93e-03 | 0.028 | 0.038 | 0.000 | 0.000 | 0.000 | 0.013 | 2040001 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 1.98e-03 | 7.43e-03 | 3.13e-03 | 0.300 | 0.250 | 9.64e-04 | 2.10e-03 |
| quote_add_only | 2000 | 41345 | 8.24e-06 | 3.14e-05 | 1.60e-05 | 0.000 | 0.100 | 3.72e-07 | 3.23e-06 |
| quote_remove_only | 2000 | 23691 | 0.000 | 3.65e-06 | 1.58e-06 | 0.000 | 82.3 | 1.37e-07 | 4.65e-07 |
| sale_with_removal | 2000 | 7075 | 1.96e-03 | 7.26e-03 | 3.06e-03 | 0.150 | 0.050 | 8.88e-04 | 1.97e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -3.81e-03 | 3.55e-03 | 0.081 |
| Cash/NX block1 (h 3-6) | 1663 | 0.030 | 0.040 | 0.080 |
| Cash/NX block2 (h 6-9) | 823 | 0.038 | 0.036 | 0.070 |
| Cash/NX block3 (h 9-12) | 1570 | 0.011 | 0.018 | 0.069 |
| non-NX block0 (h 0-3) | 5796 | -6.40e-03 | 3.84e-04 | 0.123 |
| non-NX block1 (h 3-6) | 4284 | 0.013 | 0.022 | 0.123 |
| non-NX block2 (h 6-9) | 1797 | 0.065 | 0.056 | 0.135 |
| non-NX block3 (h 9-12) | 5306 | 0.016 | 0.025 | 0.125 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
