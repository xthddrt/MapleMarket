# v3_smoke

dist: lognormal; eligible test sales: 24571; missing predictions: 0; predict time: 0.600 s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 24571 | 0.078 | 19.7 | 0.110 | 28.9 | 7.39e-04 | 7.96e-03 | 0.054 | 70.5 | 93.3 | 2.166 | 9.934 | 9.116 | 0.547 | 0.129 |
| seen | 9245 | 0.079 | 19.9 | 0.109 | 28.4 | 0.049 | 0.041 | 0.049 | 72.0 | 94.5 | 6.398 | 3.602 | 13.9 | 0.532 | 0.134 |
| sofs | 15326 | 0.078 | 19.6 | 0.111 | 29.2 | -0.029 | -0.011 | 0.057 | 69.6 | 92.6 | 3.775 | 13.8 | 6.225 | 0.556 | 0.126 |
| Etc | 8634 | 0.093 | 23.8 | 0.129 | 34.5 | -7.50e-03 | 2.60e-03 | 0.076 | 70.0 | 92.8 | 2.439 | 10.9 | 9.428 | 0.651 | 0.145 |
| Use | 3743 | 0.089 | 22.6 | 0.122 | 32.3 | 0.013 | 0.019 | 0.060 | 71.0 | 93.9 | 3.038 | 9.003 | 8.897 | 0.609 | 0.136 |
| Cash/NX | 6763 | 0.056 | 13.6 | 0.075 | 18.9 | 0.011 | 0.017 | 0.011 | 70.0 | 93.6 | 3.657 | 8.961 | 9.375 | 0.357 | 0.097 |
| Equip | 5430 | 0.084 | 21.2 | 0.116 | 30.7 | -7.35e-03 | -3.74e-03 | 0.069 | 71.6 | 93.4 | 2.099 | 10.3 | 8.453 | 0.574 | 0.143 |
| Setup | 1 | 0.021 | 4.872 | 0.021 | 4.872 | -0.021 | -0.021 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.405 | 0.158 |
| no_fat_finger | 24533 | 0.078 | 19.7 | 0.107 | 28.1 | 1.35e-03 | 8.04e-03 | 0.053 | 70.6 | 93.5 | 2.153 | 9.844 | 9.082 | 0.521 | 0.129 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 381 | 23048 | 1.07e-03 | 0.015 | 0.026 | 0.207 | 0.241 | 1.299 | 0.000 | 40.4 | 1.991 | 0.103 | 1082014 | 9 |
| Cash/NX | 75 | - | - | 0.012 | - | 0.256 | - | 0.291 | - | - | - | - | - | - |
| Equip | 175 | - | - | 0.012 | - | 0.160 | - | 0.650 | - | - | - | - | - | - |
| Etc | 63 | - | - | 0.023 | - | 0.384 | - | 4.415 | - | - | - | - | - | - |
| Setup | 1 | - | - | 2.19e-03 | - | 0.059 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 0.015 | - | 0.233 | - | 1.212 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 381 | 23048 | 0.000 | 7.56e-03 | 0.016 | 0.083 | 0.105 | 1.082 | 47.5 | 1.623 | 0.055 | 1082009 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 12116 | 4.50e-03 | 0.011 | 5.36e-03 | 0.450 | 0.000 | 1.63e-03 | 4.22e-03 |
| quote_add_only | 2000 | 42773 | 8.70e-07 | 2.91e-06 | 1.37e-06 | 0.000 | 0.000 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 24205 | 9.05e-07 | 3.17e-06 | 2.04e-06 | 0.000 | 0.000 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 7251 | 3.99e-03 | 0.011 | 4.94e-03 | 0.150 | 0.000 | 1.56e-03 | 3.47e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | 9.80e-03 | 0.017 | 0.083 |
| Cash/NX block1 (h 3-6) | 1663 | 0.022 | 0.032 | 0.078 |
| Cash/NX block2 (h 6-9) | 823 | 0.024 | 0.020 | 0.063 |
| Cash/NX block3 (h 9-12) | 1570 | -6.46e-03 | 9.76e-04 | 0.066 |
| non-NX block0 (h 0-3) | 6063 | -0.012 | -2.70e-03 | 0.124 |
| non-NX block1 (h 3-6) | 4427 | 2.50e-03 | 0.011 | 0.122 |
| non-NX block2 (h 6-9) | 1862 | 0.034 | 0.023 | 0.126 |
| non-NX block3 (h 9-12) | 5456 | -0.011 | -7.27e-04 | 0.123 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
