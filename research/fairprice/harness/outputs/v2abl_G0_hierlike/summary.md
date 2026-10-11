# v2abl_G0_hierlike

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: 5.200 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.076 | 19.1 | 0.109 | 28.5 | -4.24e-03 | 3.78e-03 | 0.054 | 69.5 | 92.4 | 1.761 | 11.5 | 9.050 | 0.543 | 0.121 |
| seen | 9044 | 0.075 | 18.9 | 0.107 | 27.9 | 0.052 | 0.041 | 0.050 | 71.3 | 94.2 | 6.484 | 3.516 | 14.9 | 0.522 | 0.126 |
| sofs | 14902 | 0.076 | 19.2 | 0.110 | 28.9 | -0.038 | -0.021 | 0.057 | 68.5 | 91.3 | 6.414 | 16.4 | 5.496 | 0.556 | 0.119 |
| Etc | 8634 | 0.092 | 23.5 | 0.130 | 35.0 | -3.35e-03 | 7.31e-03 | 0.081 | 69.6 | 92.5 | 2.240 | 10.8 | 10.6 | 0.654 | 0.141 |
| Use | 3743 | 0.093 | 23.9 | 0.124 | 32.9 | 0.015 | 0.023 | 0.063 | 67.5 | 92.5 | 3.251 | 9.511 | 10.9 | 0.611 | 0.126 |
| Cash/NX | 6763 | 0.054 | 13.2 | 0.074 | 18.7 | -9.45e-03 | 7.34e-04 | 0.014 | 71.3 | 93.0 | 3.760 | 12.7 | 6.240 | 0.366 | 0.092 |
| Equip | 4805 | 0.076 | 19.1 | 0.107 | 28.1 | -0.013 | -5.61e-03 | 0.057 | 68.5 | 91.3 | 2.778 | 12.8 | 8.720 | 0.540 | 0.119 |
| Setup | 1 | 0.015 | 3.470 | 0.015 | 3.470 | -0.015 | -0.015 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.330 | 0.129 |
| no_fat_finger | 23908 | 0.076 | 19.0 | 0.106 | 27.7 | -3.64e-03 | 3.83e-03 | 0.053 | 69.7 | 92.6 | 1.748 | 11.5 | 9.014 | 0.517 | 0.121 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.039 | -0.077 | -0.013 | 64.7 | 0.254 |
| B1_median20 | 23946 | 394 | -2.17e-04 | -1.18e-03 | 7.66e-04 | 54.1 | 0.000 |
| B2_spec_blend | 23946 | 394 | -1.38e-04 | -1.14e-03 | 8.86e-04 | 47.5 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 1.50e-03 | 0.010 | 0.016 | 0.200 | 0.195 | 0.170 | 0.000 | 13.2 | 0.274 | 0.049 | 1082014|0 | 9 |
| Cash/NX | 75 | - | - | 9.88e-03 | - | 0.226 | - | 0.111 | - | - | - | - | - | - |
| Equip | 210 | - | - | 0.011 | - | 0.196 | - | 0.209 | - | - | - | - | - | - |
| Etc | 63 | - | - | 9.72e-03 | - | 0.205 | - | 0.096 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.81e-03 | - | 0.056 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 9.27e-03 | - | 0.182 | - | 0.183 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 0.000 | 2.72e-03 | 7.03e-03 | 0.035 | 0.042 | 0.189 | 11.3 | 0.216 | 0.063 | 1082027|0 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 1.83e-03 | 6.70e-03 | 2.78e-03 | 0.050 | 0.100 | 4.56e-04 | 1.85e-03 |
| quote_add_only | 2000 | 41345 | 6.48e-06 | 3.24e-05 | 1.59e-05 | 0.000 | 22.9 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 23691 | 0.000 | 2.29e-05 | 8.05e-06 | 0.000 | 51.1 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 7075 | 1.75e-03 | 6.62e-03 | 2.67e-03 | 0.000 | 0.000 | 4.38e-04 | 1.63e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.024 | -0.017 | 0.082 |
| Cash/NX block1 (h 3-6) | 1663 | 0.015 | 0.027 | 0.075 |
| Cash/NX block2 (h 6-9) | 823 | 8.41e-03 | 8.45e-03 | 0.063 |
| Cash/NX block3 (h 9-12) | 1570 | -0.020 | -0.011 | 0.066 |
| non-NX block0 (h 0-3) | 5796 | -0.017 | -7.72e-03 | 0.123 |
| non-NX block1 (h 3-6) | 4284 | 6.39e-03 | 0.017 | 0.122 |
| non-NX block2 (h 6-9) | 1797 | 0.046 | 0.037 | 0.127 |
| non-NX block3 (h 9-12) | 5306 | -9.77e-03 | -1.23e-04 | 0.121 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
