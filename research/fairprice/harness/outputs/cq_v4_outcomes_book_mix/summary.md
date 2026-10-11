# cq_v4_outcomes_book_mix

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 18.7 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.076 | 19.1 | 0.108 | 28.3 | 1.96e-03 | 0.011 | 0.052 | 70.7 | 92.8 | 2.675 | 10.5 | 9.275 | 0.541 | 0.127 |
| seen | 9044 | 0.078 | 19.6 | 0.109 | 28.4 | 0.058 | 0.048 | 0.051 | 71.7 | 94.2 | 6.639 | 3.361 | 15.0 | 0.528 | 0.130 |
| sofs | 14902 | 0.075 | 18.8 | 0.108 | 28.3 | -0.032 | -0.014 | 0.053 | 70.0 | 91.9 | 4.817 | 14.8 | 5.825 | 0.549 | 0.125 |
| Etc | 8634 | 0.091 | 23.3 | 0.130 | 34.9 | -4.93e-04 | 9.98e-03 | 0.079 | 69.5 | 92.3 | 2.532 | 10.9 | 10.7 | 0.655 | 0.142 |
| Use | 3743 | 0.091 | 23.2 | 0.123 | 32.7 | 0.016 | 0.027 | 0.062 | 72.5 | 93.9 | 3.332 | 8.336 | 9.137 | 0.615 | 0.142 |
| Cash/NX | 6763 | 0.055 | 13.5 | 0.074 | 18.5 | 1.96e-04 | 0.010 | 0.013 | 71.6 | 93.3 | 3.760 | 10.8 | 7.334 | 0.358 | 0.093 |
| Equip | 4805 | 0.076 | 19.2 | 0.106 | 27.8 | -1.88e-03 | 4.26e-03 | 0.052 | 69.8 | 92.0 | 2.799 | 11.0 | 9.553 | 0.537 | 0.127 |
| Setup | 1 | 3.22e-03 | 0.743 | 3.22e-03 | 0.743 | 3.22e-03 | 3.22e-03 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.317 | 0.124 |
| no_fat_finger | 23908 | 0.076 | 19.1 | 0.106 | 27.5 | 2.58e-03 | 0.011 | 0.051 | 70.8 | 92.9 | 2.664 | 10.4 | 9.240 | 0.515 | 0.127 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.040 | -0.078 | -0.013 | 66.8 | 0.254 |
| B1_median20 | 23946 | 394 | -7.56e-04 | -1.75e-03 | 2.40e-04 | 52.0 | 0.000 |
| B2_spec_blend | 23946 | 394 | -6.76e-04 | -1.67e-03 | 3.61e-04 | 48.2 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.03e-03 | 8.60e-03 | 0.015 | 0.153 | 0.152 | 0.185 | 0.000 | 14.4 | 0.286 | 0.057 | 1092000|+ | 7 |
| Cash/NX | 75 | - | - | 8.96e-03 | - | 0.214 | - | 0.365 | - | - | - | - | - | - |
| Equip | 210 | - | - | 8.32e-03 | - | 0.123 | - | 0.149 | - | - | - | - | - | - |
| Etc | 63 | - | - | 8.84e-03 | - | 0.168 | - | 0.113 | - | - | - | - | - | - |
| Setup | 1 | - | - | 3.29e-03 | - | 0.071 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 8.31e-03 | - | 0.160 | - | 0.166 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 7.25e-05 | 2.59e-03 | 4.80e-03 | 0.028 | 0.038 | 0.000 | 0.000 | 0.000 | 0.013 | 2040001 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 1.85e-03 | 6.26e-03 | 2.66e-03 | 0.000 | 0.000 | 9.71e-04 | 2.08e-03 |
| quote_add_only | 2000 | 41345 | 1.41e-05 | 1.98e-04 | 1.07e-04 | 0.000 | 0.000 | 3.45e-07 | 1.10e-05 |
| quote_remove_only | 2000 | 23691 | 1.48e-09 | 1.05e-05 | 4.43e-06 | 0.000 | 0.000 | 1.41e-07 | 4.75e-07 |
| sale_with_removal | 2000 | 7075 | 1.74e-03 | 5.69e-03 | 2.50e-03 | 0.050 | 0.000 | 8.78e-04 | 1.93e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.011 | -3.75e-03 | 0.080 |
| Cash/NX block1 (h 3-6) | 1663 | 0.020 | 0.031 | 0.076 |
| Cash/NX block2 (h 6-9) | 823 | 0.020 | 0.020 | 0.063 |
| Cash/NX block3 (h 9-12) | 1570 | -0.011 | 8.45e-05 | 0.065 |
| non-NX block0 (h 0-3) | 5796 | -0.012 | -3.89e-03 | 0.121 |
| non-NX block1 (h 3-6) | 4284 | 7.23e-03 | 0.019 | 0.121 |
| non-NX block2 (h 6-9) | 1797 | 0.051 | 0.042 | 0.128 |
| non-NX block3 (h 9-12) | 5306 | -1.75e-03 | 8.21e-03 | 0.121 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 100 | 0 | 0.000 | 131.0 |
