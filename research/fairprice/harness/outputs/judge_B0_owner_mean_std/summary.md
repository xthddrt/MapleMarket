# judge_B0_owner_mean_std

dist: normal_mesos; eligible test sales: 23946; missing predictions: 0; predict time: - s


## Accuracy and calibration on test sales (log10 units; *_pct = %)

| group | n | medAE | medAE_pct | meanAE | meanAE_pct | bias_mean | bias_median | share_AE_gt_2x | cov1 | cov2 | pit_maxdev | pit_low | pit_high | IS80 | med_sigma |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 23946 | 0.103 | 26.7 | 0.148 | 40.6 | -0.027 | 0.012 | 0.095 | 72.0 | 94.3 | 5.736 | 4.264 | 14.1 | 0.903 | 0.127 |
| seen | 9044 | 0.107 | 28.0 | 0.145 | 39.6 | 0.014 | 0.039 | 0.087 | 69.8 | 92.3 | 9.858 | 1.537 | 19.9 | 1.001 | 0.130 |
| sofs | 14902 | 0.100 | 25.9 | 0.150 | 41.1 | -0.052 | -9.16e-03 | 0.101 | 73.3 | 95.5 | 5.240 | 5.919 | 10.6 | 0.843 | 0.125 |
| Etc | 8634 | 0.105 | 27.3 | 0.138 | 37.6 | -0.050 | -0.032 | 0.095 | 79.3 | 96.4 | 6.342 | 5.571 | 7.656 | 0.944 | 0.141 |
| Use | 3743 | 0.143 | 38.9 | 0.280 | 90.6 | -0.158 | -0.019 | 0.286 | 75.5 | 94.1 | 21.7 | 3.233 | 12.9 | 1.636 | 0.151 |
| Cash/NX | 6763 | 0.101 | 26.1 | 0.112 | 29.3 | 0.084 | 0.092 | 0.013 | 58.1 | 90.9 | 17.7 | 1.035 | 27.7 | 0.593 | 0.114 |
| Equip | 4805 | 0.084 | 21.2 | 0.112 | 29.5 | -0.040 | -0.031 | 0.062 | 75.7 | 95.2 | 4.735 | 7.263 | 7.388 | 0.693 | 0.122 |
| Setup | 1 | 0.092 | 23.7 | 0.092 | 23.7 | -0.092 | -0.092 | 0.000 | 100.0 | 100.0 | 90.0 | 0.000 | 0.000 | 0.529 | 0.154 |
| no_fat_finger | 23908 | 0.102 | 26.6 | 0.145 | 39.7 | -0.026 | 0.012 | 0.094 | 72.1 | 94.4 | 5.838 | 4.162 | 14.0 | 0.882 | 0.127 |


## Per-item paired bootstrap vs baselines: mean(|e| - |e_base|), negative = better

| group | n_sales | n_items | mean_diff | ci_lo | ci_hi | items_won_pct | items_tied_pct |
|---|---|---|---|---|---|---|---|
| B0_owner_mean_std | 23946 | 394 | 0.000 | 0.000 | 0.000 | 0.000 | 100.0 |
| B1_median20 | 23946 | 394 | 0.039 | 0.013 | 0.076 | 37.8 | 0.000 |
| B2_spec_blend | 23946 | 394 | 0.039 | 0.013 | 0.076 | 33.0 | 0.000 |


## Smoothness of fair on the 10-min grid (|delta log10| per step; jumps > log10 1.05)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | jumps12_med | keys_with_jump_pct | jump_step_pct | max_step | max_step_key | max_step_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 0.000 | 8.74e-03 | 0.021 | 0.104 | 0.123 | 0.877 | 0.000 | 35.6 | 0.975 | 1.047 | 4000013 | 27 |
| Cash/NX | 75 | - | - | 6.98e-03 | - | 0.121 | - | 0.438 | - | - | - | - | - | - |
| Equip | 210 | - | - | 8.19e-03 | - | 0.083 | - | 0.839 | - | - | - | - | - | - |
| Etc | 63 | - | - | 9.72e-03 | - | 0.127 | - | 1.031 | - | - | - | - | - | - |
| Setup | 1 | - | - | 1.14e-03 | - | 0.031 | - | 0.000 | - | - | - | - | - | - |
| Use | 67 | - | - | 0.011 | - | 0.129 | - | 1.355 | - | - | - | - | - | - |


## Smoothness of sigma (jump = step > 10 % of sigma)

| group | keys | steps | step_med | step_p95 | step_p99 | tv12_med | tv12_mean | jumps12_mean | keys_with_jump_pct | jump_step_pct | max_step | max_step_key |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 416 | 24106 | 0.000 | 4.11e-03 | 0.011 | 0.052 | 0.065 | 0.655 | 34.6 | 0.801 | 0.627 | 4000013 |


## Event sensitivity: |change| across one isolated event (t_e - 1 s -> t_e + 1 s)

| group | n | n_population | dfair_med | dfair_p90 | dfair_mean | dfair_gt_5pct | dfair_zero_pct | dsigma_med | dsigma_p90 |
|---|---|---|---|---|---|---|---|---|---|
| sale_only | 2000 | 11862 | 8.31e-04 | 5.55e-03 | 2.24e-03 | 0.900 | 0.000 | 3.95e-04 | 2.63e-03 |
| quote_add_only | 2000 | 41345 | 0.000 | 0.000 | 0.000 | 0.000 | 100.0 | 0.000 | 0.000 |
| quote_remove_only | 2000 | 23691 | 0.000 | 0.000 | 0.000 | 0.000 | 100.0 | 0.000 | 0.000 |
| sale_with_removal | 2000 | 7075 | 9.45e-04 | 5.56e-03 | 2.26e-03 | 1.200 | 0.000 | 3.93e-04 | 2.89e-03 |


## Tracking: signed error (price - fair) by 3 h block

| group | n | mean_err | median_err | meanAE |
|---|---|---|---|---|
| Cash/NX block0 (h 0-3) | 2707 | 0.075 | 0.081 | 0.108 |
| Cash/NX block1 (h 3-6) | 1663 | 0.091 | 0.103 | 0.116 |
| Cash/NX block2 (h 6-9) | 823 | 0.107 | 0.106 | 0.120 |
| Cash/NX block3 (h 9-12) | 1570 | 0.080 | 0.085 | 0.109 |
| non-NX block0 (h 0-3) | 5796 | -0.078 | -0.035 | 0.161 |
| non-NX block1 (h 3-6) | 4284 | -0.069 | -0.030 | 0.160 |
| non-NX block2 (h 6-9) | 1797 | -0.027 | 2.56e-03 | 0.163 |
| non-NX block3 (h 9-12) | 5306 | -0.080 | -0.032 | 0.165 |


## Causality audit

| group | n_checked | note |
|---|---|---|
| audit | 0 | not run |
