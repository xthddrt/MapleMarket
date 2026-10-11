# fair_v2

dist: lognormal; eligible test sales: 22498; missing predictions: 0; predict time: 2.800 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 22498 | 0.079 | 19.8 | 0.113 | 29.6 | 8.84e-03 | 0.014 | 0.059 | 70.2 | 92.6 | 2.959 | 9.579 | 10.5 | 0.569 | 0.127 |
| seen | 11807 | 0.081 | 20.4 | 0.111 | 29.0 | 0.050 | 0.041 | 0.052 | 71.6 | 94.2 | 6.104 | 3.896 | 14.5 | 0.540 | 0.131 |
| sofs | 10691 | 0.076 | 19.1 | 0.115 | 30.4 | -0.036 | -0.012 | 0.067 | 68.7 | 90.7 | 5.854 | 15.9 | 6.117 | 0.602 | 0.124 |
| Etc | 8328 | 0.093 | 23.9 | 0.128 | 34.2 | 0.011 | 0.016 | 0.072 | 68.9 | 92.5 | 3.028 | 9.234 | 11.6 | 0.639 | 0.135 |
| Use | 3398 | 0.095 | 24.3 | 0.132 | 35.6 | 0.039 | 0.043 | 0.067 | 67.1 | 92.6 | 5.215 | 8.181 | 13.8 | 0.674 | 0.131 |
| Cash/NX | 5296 | 0.047 | 11.3 | 0.070 | 17.6 | 5.11e-03 | 0.014 | 0.019 | 76.1 | 93.5 | 6.167 | 8.894 | 7.194 | 0.375 | 0.096 |
| Equip | 5472 | 0.086 | 21.9 | 0.119 | 31.4 | -9.44e-03 | -6.64e-03 | 0.073 | 68.4 | 91.7 | 2.306 | 11.6 | 10.1 | 0.586 | 0.133 |
| Setup | 4 | 0.054 | 13.3 | 0.163 | 45.7 | 0.152 | 0.043 | 0.250 | 75.0 | 75.0 | 40.0 | 0.000 | 25.0 | 1.262 | 0.139 |
| no_fat_finger | 22457 | 0.078 | 19.8 | 0.109 | 28.6 | 8.89e-03 | 0.014 | 0.057 | 70.3 | 92.7 | 2.947 | 9.485 | 10.5 | 0.537 | 0.127 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 22498 | 416 | -0.040 | -0.082 | -0.014 | 62.3 | 0.000 |
| B1_median20 | 22498 | 416 | -1.52e-05 | -9.16e-04 | 9.78e-04 | 54.3 | 0.000 |
| B2_spec_blend | 22498 | 416 | 1.16e-03 | 2.70e-04 | 2.10e-03 | 44.0 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 8.08e-04 | 3.02e-03 | 6.72e-03 | 0.069 | 0.083 | 2.35e-03 | 0.000 | 0.235 | 3.70e-03 | 0.022 | 1040058 | 5 |
| Cash/NX | 78 | - | - | 4.38e-03 | - | 0.132 | - | 0.000 | - | - | - | - | - | - |
| Equip | 209 | - | - | 2.53e-03 | - | 0.057 | - | 4.78e-03 | - | - | - | - | - | - |
| Etc | 67 | - | - | 2.55e-03 | - | 0.063 | - | 0.000 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.66e-03 | - | 0.033 | - | 0.000 | - | - | - | - | - | - |
| Use | 71 | - | - | 2.93e-03 | - | 0.079 | - | 0.000 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 426 | 27028 | 1.47e-04 | 5.87e-04 | 1.05e-03 | 0.013 | 0.015 | 0.000 | 0.000 | 0.000 | 3.84e-03 | 4000023 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 8666 | 4.49e-06 | 1.21e-05 | 5.84e-06 | 0.000 | 0.000 | 6.26e-07 | 1.84e-06 |
| quote_add_only | 2000 | 38825 | 2.98e-06 | 8.28e-06 | 4.09e-06 | 0.000 | 0.000 | 5.82e-07 | 1.59e-06 |
| quote_remove_only | 2000 | 29031 | 2.81e-06 | 8.25e-06 | 4.31e-06 | 0.000 | 0.000 | 5.07e-07 | 1.49e-06 |
| sale_with_removal | 2000 | 9024 | 5.74e-06 | 1.77e-05 | 8.38e-06 | 0.000 | 0.000 | 5.77e-07 | 1.63e-06 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1020 | 0.039 | 0.041 | 0.079 |
| Cash/NX block1 (h 3-6) | 1631 | -5.70e-03 | 2.91e-03 | 0.063 |
| Cash/NX block2 (h 6-9) | 1405 | -3.54e-03 | 0.014 | 0.077 |
| Cash/NX block3 (h 9-12) | 1240 | 1.49e-03 | 0.012 | 0.066 |
| non-NX block0 (h 0-3) | 2175 | 0.034 | 0.032 | 0.131 |
| non-NX block1 (h 3-6) | 5070 | 6.90e-03 | 0.013 | 0.120 |
| non-NX block2 (h 6-9) | 5122 | 4.42e-03 | 9.89e-03 | 0.134 |
| non-NX block3 (h 9-12) | 4835 | 8.35e-03 | 0.012 | 0.121 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | n_refit | n_refit_fail | refit_max_abs_diff | seconds | examples |
|---|---|---|---|---|---|---|---|---|
| audit | 100 | 5 | 1.61e-03 | 5 | 5 | 1.61e-03 | 60.7 | [["1040028", 2461323.987674, 0.0005893468548225089], ["1082000", 2461324.165926, 0.0008886229879365715], ["1032003", 2461324.272396, 0.0010488708099350985], ["1002011", 2461324.355729, 0.0015483041156612032], ["1087020", 2461324.48, 0.0016070968289129683]] |
