# fair_v3_s2

dist: lognormal; eligible test sales: 21948; missing predictions: 4977; predict time: 0.900 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 16971 | 0.072 | 17.9 | 0.110 | 28.7 | -3.32e-03 | 1.82e-03 | 0.057 | 68.8 | 91.1 | 1.986 | 12.0 | 9.334 | 0.566 | 0.118 |
| seen | 8952 | 0.071 | 17.8 | 0.104 | 27.0 | 0.045 | 0.032 | 0.044 | 72.4 | 94.1 | 6.012 | 3.988 | 13.6 | 0.517 | 0.122 |
| sofs | 8019 | 0.073 | 18.2 | 0.116 | 30.7 | -0.057 | -0.029 | 0.070 | 64.9 | 87.8 | 10.9 | 20.9 | 4.627 | 0.620 | 0.111 |
| Etc | 8281 | 0.092 | 23.5 | 0.128 | 34.3 | -3.06e-03 | 5.39e-03 | 0.074 | 66.1 | 91.2 | 2.003 | 12.0 | 11.2 | 0.644 | 0.130 |
| Use | 3423 | 0.089 | 22.8 | 0.127 | 34.1 | 0.013 | 0.015 | 0.069 | 67.9 | 91.8 | 2.813 | 10.4 | 9.874 | 0.669 | 0.134 |
| Cash/NX | 5263 | 0.042 | 10.2 | 0.069 | 17.2 | -0.014 | -7.27e-03 | 0.021 | 73.7 | 90.5 | 3.901 | 12.9 | 6.099 | 0.375 | 0.093 |
| Setup | 4 | 0.059 | 14.5 | 0.166 | 46.7 | 0.137 | 0.029 | 0.250 | 75.0 | 75.0 | 15.0 | 0.000 | 25.0 | 1.231 | 0.141 |
| no_fat_finger | 16934 | 0.072 | 17.9 | 0.105 | 27.5 | -3.38e-03 | 1.92e-03 | 0.055 | 69.0 | 91.3 | 1.969 | 11.9 | 9.265 | 0.525 | 0.118 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 10507 | 215 | -0.034 | -0.045 | -0.022 | 64.2 | 0.000 |
| B1_median20 | 10507 | 215 | 3.03e-03 | -7.73e-03 | 0.014 | 54.0 | 0.000 |
| B2_spec_blend | 10507 | 215 | 3.50e-03 | -7.45e-03 | 0.014 | 50.2 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 217 | 14492 | 1.76e-03 | 7.71e-03 | 0.012 | 0.165 | 0.181 | 0.037 | 0.000 | 3.226 | 0.055 | 0.025 | 4000008 | 44 |
| Cash/NX | 78 | - | - | 5.35e-03 | - | 0.158 | - | 0.000 | - | - | - | - | - | - |
| Etc | 67 | - | - | 9.60e-03 | - | 0.227 | - | 0.090 | - | - | - | - | - | - |
| Setup | 1 | - | - | 3.39e-03 | - | 0.073 | - | 0.000 | - | - | - | - | - | - |
| Use | 71 | - | - | 7.83e-03 | - | 0.163 | - | 0.028 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 217 | 14492 | 0.000 | 2.29e-03 | 4.50e-03 | 0.029 | 0.035 | 0.023 | 0.461 | 0.035 | 0.010 | 4010001 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 1603 | 8559 | 1.18e-05 | 3.23e-05 | 1.52e-05 | 0.000 | 0.000 | 5.33e-04 | 1.58e-03 |
| quote_add_only | 1396 | 37790 | 9.17e-06 | 2.85e-05 | 1.32e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 1344 | 28121 | 8.77e-06 | 2.67e-05 | 1.20e-05 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 1430 | 8815 | 1.01e-05 | 2.97e-05 | 1.36e-05 | 0.000 | 0.000 | 4.85e-04 | 1.27e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 1007 | 0.011 | 0.015 | 0.072 |
| Cash/NX block1 (h 3-6) | 1678 | -0.018 | -0.011 | 0.064 |
| Cash/NX block2 (h 6-9) | 1313 | -0.028 | -0.011 | 0.077 |
| Cash/NX block3 (h 9-12) | 1265 | -0.015 | -6.40e-03 | 0.065 |
| non-NX block0 (h 0-3) | 1678 | 0.017 | 0.020 | 0.127 |
| non-NX block1 (h 3-6) | 3270 | -3.22e-03 | 3.70e-03 | 0.125 |
| non-NX block2 (h 6-9) | 3279 | -2.65e-03 | 7.96e-03 | 0.137 |
| non-NX block3 (h 9-12) | 3481 | 2.81e-03 | 5.51e-03 | 0.122 |


## Causality audit

| group | n_checked | n_fail | max_abs_diff | seconds |
|---|---|---|---|---|
| audit | 20 | 0 | 0.000 | 5.100 |
