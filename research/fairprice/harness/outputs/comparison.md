# Fair-price forecasters: headline comparison

Window [2461323.980729, 2461324.480729] of research.db; left out (another window): KS_v0_noNXdrift, KS_v1, KS_v2, KS_v3_smoothest, audit_repro_v2, cq_abl_sales_book, cq_abl_sales_book_mix, cq_sens_v4_wout2, cq_v0_sales_only, cq_v1_outcomes, cq_v1b_outcomes_fixed_alpha, cq_v2_outcomes_asks, cq_v3_outcomes_book, cq_v4_outcomes_book_mix, fair_v2, fair_v2_preaudit, fair_v3_s2, hier1_perSaleIndex, hier2_main, hier2_noindex, hier2_nopool, hier2_noquotes, hier2_smoothest, judge_B0_owner_mean_std, judge_B1_median20, judge_B2_spec_blend, judge_KS_v2, judge_KS_v3_smoothest, judge_cq_v4_outcomes_book_mix, judge_hier2_smoothest, judge_kalman_smooth_q0.1_qb_kseg, judge_robust_ewma_v2_flow, judge_robust_ewma_v4_stable, kalman_ml_q1, kalman_q0.3, kalman_smooth_q0.03, kalman_smooth_q0.1, kalman_smooth_q0.1_qb_kseg, robust_ewma_v1, robust_ewma_v2_flow, robust_ewma_v3_salesonly, robust_ewma_v4_stable, tick_t15_doubleweight, tick_t15_sameweight, tick_t30, v2abl_C1_core, v2abl_G0_hierlike, v2abl_bookscan, v2abl_lamfixed, v2abl_noguard, v2abl_nopool, v2abl_noquotes, v2abl_nosmoother, v2abl_nostatevar, v2dev_base

| metric | B0_owner_mean_std | B1_median20 | B2_spec_blend | fair_v3 |
|---|---|---|---|---|
| sales.all.n | 22013 | 22013 | 22013 | 22013 |
| meta.all.n_missing | 0.000 | 0.000 | 0.000 | 0.000 |
| sales.all.medAE_pct | 26.5 | 20.0 | 18.1 | 18.7 |
| sales.seen.medAE_pct | 27.6 | 19.9 | 16.9 | 18.4 |
| sales.sofs.medAE_pct | 25.6 | 20.0 | 19.8 | 19.0 |
| sales.all.meanAE | 0.151 | 0.111 | 0.110 | 0.111 |
| sales.all.bias_mean | -0.026 | -3.58e-03 | -0.017 | -2.73e-03 |
| sales.all.cov1 | 72.8 | 72.6 | 73.6 | 70.2 |
| sales.all.cov2 | 94.4 | 93.4 | 93.4 | 91.8 |
| sales.all.IS80 | 0.948 | 0.580 | 0.580 | 0.564 |
| sales.all.pit_maxdev | 5.916 | 7.044 | 4.719 | 1.700 |
| sales.all.med_sigma | 0.127 | 0.137 | 0.137 | 0.125 |
| s_fair.all.step_p95 | 5.79e-03 | 0.027 | 0.025 | 7.02e-03 |
| s_fair.all.step_p99 | 0.015 | 0.062 | 0.052 | 0.011 |
| s_fair.all.tv12_med | 0.066 | 0.166 | 0.320 | 0.148 |
| s_fair.all.jumps12_mean | 0.430 | 5.104 | 4.633 | 0.013 |
| s_fair.all.max_step | 0.219 | 0.236 | 0.161 | 0.026 |
| s_sigma.all.step_p95 | 2.72e-03 | 3.61e-03 | 3.61e-03 | 2.13e-03 |
| s_sigma.all.jumps12_mean | 0.381 | 0.514 | 0.514 | 0.013 |
| event.sale_only.dfair_mean | 1.61e-03 | 7.66e-03 | 4.65e-03 | 1.41e-05 |
| event.sale_only.dfair_gt_5pct | 0.700 | 17.1 | 5.800 | 0.000 |
| event.quote_add_only.dfair_mean | 0.000 | 0.000 | 1.33e-03 | 1.17e-05 |
| event.quote_add_only.dfair_gt_5pct | 0.000 | 0.000 | 1.000 | 0.000 |
| event.quote_remove_only.dfair_mean | 0.000 | 0.000 | 6.03e-04 | 1.03e-05 |
| event.quote_remove_only.dfair_gt_5pct | 0.000 | 0.000 | 0.400 | 0.000 |
| event.sale_with_removal.dfair_mean | 1.96e-03 | 7.44e-03 | 5.27e-03 | 1.30e-05 |
| tracking.NX_b0.mean_err | 0.109 | 0.019 | -2.74e-03 | 0.014 |
| tracking.NX_b1.mean_err | 0.085 | -9.38e-03 | -0.030 | -0.025 |
| tracking.NX_b2.mean_err | 0.080 | -4.66e-03 | -0.027 | -0.026 |
| tracking.NX_b3.mean_err | 0.096 | -6.05e-04 | -0.020 | -0.016 |
| vs.B1_median20.mean_diff | 0.040 | - | -1.22e-03 | -1.25e-04 |
| vs.B2_spec_blend.mean_diff | 0.041 | 1.22e-03 | - | 1.10e-03 |
| vs.B2_spec_blend.ci_lo | 0.015 | 7.01e-04 | - | 3.20e-04 |
| vs.B2_spec_blend.ci_hi | 0.086 | 1.74e-03 | - | 1.93e-03 |
| vs.B2_spec_blend.items_won_pct | 38.7 | 35.9 | - | 44.6 |
| causality.audit.n_fail | 0.000 | 0.000 | 0.000 | 0.000 |
| causality.audit.n_refit_fail | 0.000 | 0.000 | 0.000 | 0.000 |
| meta.all.predict_seconds | 0.500 | 2.200 | 8.200 | 1.900 |
