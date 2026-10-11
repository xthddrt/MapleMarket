# judge_B2_spec_blend

dist: lognormal; eligible test sales: 23946; missing predictions: 0; predict time: - s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.074 | 18.7 | 0.109 | 28.5 | -0.026 | -0.015 | 0.058 | 72.9 | 93.5 | 3.999 | 12.1 | 6.001 | 0.566 | 0.137 |
| seen | 9044 | 0.067 | 16.6 | 0.099 | 25.6 | 0.030 | 0.017 | 0.047 | 77.4 | 95.4 | 7.691 | 4.423 | 10.3 | 0.525 | 0.138 |
| sofs | 14902 | 0.078 | 19.8 | 0.115 | 30.4 | -0.059 | -0.039 | 0.065 | 70.3 | 92.3 | 6.776 | 16.8 | 3.409 | 0.592 | 0.135 |
| Etc | 8634 | 0.095 | 24.5 | 0.130 | 34.9 | -0.024 | -0.011 | 0.085 | 69.3 | 92.0 | 3.262 | 12.9 | 8.536 | 0.665 | 0.144 |
| Use | 3743 | 0.081 | 20.6 | 0.123 | 32.6 | -0.034 | -0.023 | 0.069 | 69.5 | 92.7 | 4.935 | 14.9 | 5.263 | 0.639 | 0.129 |
| Cash/NX | 6763 | 0.053 | 13.0 | 0.076 | 19.2 | -0.031 | -0.018 | 0.020 | 81.4 | 96.6 | 8.196 | 9.641 | 1.804 | 0.420 | 0.126 |
| Equip | 4805 | 0.078 | 19.6 | 0.107 | 28.0 | -0.014 | -4.50e-03 | 0.056 | 70.3 | 92.5 | 2.549 | 12.0 | 7.929 | 0.539 | 0.130 |
| Setup | 1 | 8.69e-05 | 0.020 | 8.69e-05 | 0.020 | -8.69e-05 | -8.69e-05 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.422 | 0.165 |
| no_fat_finger | 23908 | 0.074 | 18.6 | 0.106 | 27.7 | -0.025 | -0.015 | 0.057 | 73.1 | 93.7 | 4.040 | 12.0 | 5.960 | 0.540 | 0.137 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | -0.039 | -0.076 | -0.013 | 67.0 | 0.000 |
| B1_median20 | 23946 | 394 | -7.93e-05 | -7.76e-04 | 6.22e-04 | 59.4 | 4.822 |
| B2_spec_blend | 23946 | 394 | 0.000 | 0.000 | 0.000 | 0.000 | 100.0 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 3.26e-05 | 0.029 | 0.058 | 0.384 | 0.442 | 6.171 | 5.000 | 86.3 | 8.575 | 0.221 | 4003007 | 53 |
| Cash/NX | 75 | - | - | 0.024 | - | 0.339 | - | 4.282 | - | - | - | - | - | - |
| Equip | 210 | - | - | 0.026 | - | 0.346 | - | 5.617 | - | - | - | - | - | - |
| Etc | 63 | - | - | 0.039 | - | 0.581 | - | 10.1 | - | - | - | - | - | - |
| Setup | 1 | - | - | 0.011 | - | 0.180 | - | 4.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 0.031 | - | 0.419 | - | 6.331 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 0.000 | 5.44e-03 | 0.018 | 0.066 | 0.083 | 1.018 | 42.1 | 1.269 | 0.128 | 4020008 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 0.000 | 0.017 | 4.50e-03 | 6.150 | 58.0 | 4.85e-04 | 3.79e-03 |
| quote_add_only | 2000 | 41345 | 0.000 | 3.66e-03 | 1.29e-03 | 0.650 | 62.5 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 23691 | 0.000 | 3.49e-05 | 3.19e-04 | 0.100 | 87.8 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 7075 | 5.21e-05 | 0.015 | 5.10e-03 | 5.800 | 44.7 | 4.68e-04 | 3.79e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | -0.044 | -0.038 | 0.087 |
| Cash/NX block1 (h 3-6) | 1663 | -0.018 | -7.33e-03 | 0.073 |
| Cash/NX block2 (h 6-9) | 823 | -8.75e-03 | -1.74e-05 | 0.059 |
| Cash/NX block3 (h 9-12) | 1570 | -0.034 | -0.016 | 0.069 |
| non-NX block0 (h 0-3) | 5796 | -0.035 | -0.022 | 0.123 |
| non-NX block1 (h 3-6) | 4284 | -0.016 | -3.49e-03 | 0.119 |
| non-NX block2 (h 6-9) | 1797 | 0.016 | 1.45e-03 | 0.122 |
| non-NX block3 (h 9-12) | 5306 | -0.030 | -0.015 | 0.123 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
