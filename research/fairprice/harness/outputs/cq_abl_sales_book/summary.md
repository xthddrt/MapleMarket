# cq_abl_sales_book

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 55.8 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.078 | 19.7 | 0.110 | 28.8 | 0.011 | 0.021 | 0.051 | 69.5 | 92.9 | 3.235 | 9.626 | 10.6 | 0.542 | 0.127 |
| seen | 9044 | 0.082 | 20.7 | 0.114 | 29.9 | 0.068 | 0.058 | 0.052 | 68.9 | 93.7 | 7.028 | 3.019 | 17.0 | 0.541 | 0.130 |
| sofs | 14902 | 0.076 | 19.1 | 0.108 | 28.2 | -0.024 | -4.90e-03 | 0.051 | 69.9 | 92.4 | 3.636 | 13.6 | 6.670 | 0.543 | 0.125 |
| Etc | 8634 | 0.093 | 23.9 | 0.131 | 35.2 | 7.17e-03 | 0.020 | 0.079 | 69.1 | 92.4 | 3.167 | 10.1 | 11.4 | 0.655 | 0.143 |
| Use | 3743 | 0.093 | 23.8 | 0.125 | 33.4 | 0.026 | 0.037 | 0.061 | 69.9 | 93.8 | 4.748 | 7.694 | 10.9 | 0.618 | 0.140 |
| Cash/NX | 6763 | 0.059 | 14.5 | 0.077 | 19.3 | 0.010 | 0.024 | 0.012 | 70.3 | 93.7 | 5.319 | 9.389 | 8.990 | 0.358 | 0.093 |
| Equip | 4805 | 0.076 | 19.3 | 0.107 | 28.1 | 6.42e-03 | 0.014 | 0.051 | 68.9 | 91.8 | 3.111 | 10.5 | 11.1 | 0.538 | 0.126 |
| Setup | 1 | 0.014 | 3.377 | 0.014 | 3.377 | 0.014 | 0.014 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.317 | 0.124 |
| no_fat_finger | 23908 | 0.078 | 19.7 | 0.107 | 28.0 | 0.011 | 0.021 | 0.050 | 69.6 | 93.0 | 3.224 | 9.532 | 10.5 | 0.516 | 0.127 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.038 | -0.076 | -0.012 | 64.7 | 0.254 |
| B1_median20 | 23946 | 394 | 9.08e-04 | -9.36e-05 | 1.84e-03 | 48.5 | 0.000 |
| B2_spec_blend | 23946 | 394 | 9.87e-04 | -1.44e-04 | 2.11e-03 | 43.9 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 8.16e-04 | 8.44e-03 | 0.014 | 0.138 | 0.140 | 0.154 | 0.000 | 11.1 | 0.220 | 0.059 | 1092000|+ | 7 |
| Cash/NX | 75 | - | - | 8.65e-03 | - | 0.201 | - | 0.321 | - | - | - | - | - | - |
| Equip | 210 | - | - | 8.30e-03 | - | 0.109 | - | 0.116 | - | - | - | - | - | - |
| Etc | 63 | - | - | 8.67e-03 | - | 0.163 | - | 0.032 | - | - | - | - | - | - |
| Setup | 1 | - | - | 2.74e-03 | - | 0.058 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 8.04e-03 | - | 0.144 | - | 0.204 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 6.86e-05 | 2.57e-03 | 4.85e-03 | 0.027 | 0.037 | 0.000 | 0.000 | 0.000 | 0.013 | 2040001 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 1.83e-03 | 6.38e-03 | 2.70e-03 | 0.000 | 0.250 | 9.66e-04 | 2.09e-03 |
| quote_add_only | 2000 | 41345 | 1.08e-05 | 2.04e-04 | 1.08e-04 | 0.000 | 0.050 | 3.78e-07 | 1.18e-05 |
| quote_remove_only | 2000 | 23691 | 0.000 | 3.61e-06 | 6.92e-07 | 0.000 | 82.3 | 1.40e-07 | 4.65e-07 |
| sale_with_removal | 2000 | 7075 | 1.68e-03 | 5.68e-03 | 2.43e-03 | 0.050 | 0.100 | 8.69e-04 | 1.95e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -8.41e-03 | 6.52e-06 | 0.080 |
| Cash/NX block1 (h 3-6) | 1663 | 0.028 | 0.039 | 0.080 |
| Cash/NX block2 (h 6-9) | 823 | 0.038 | 0.039 | 0.072 |
| Cash/NX block3 (h 9-12) | 1570 | 8.92e-03 | 0.019 | 0.069 |
| non-NX block0 (h 0-3) | 5796 | -9.44e-03 | -5.26e-04 | 0.121 |
| non-NX block1 (h 3-6) | 4284 | 0.013 | 0.024 | 0.122 |
| non-NX block2 (h 6-9) | 1797 | 0.064 | 0.055 | 0.133 |
| non-NX block3 (h 9-12) | 5306 | 0.014 | 0.025 | 0.123 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
