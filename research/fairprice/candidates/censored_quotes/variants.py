"""Tuned variants of the censored-quote family (hyperparameters chosen on the PRE-TEST window, see tune_*.csv).

    PY=/Users/sallyliu/MapleMarket/.venv/bin/python; H=/Users/sallyliu/MapleMarket/research/fairprice/harness
    $PY $H/evaluate.py --module variants.py --cls CQ_Outcomes
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cq_model import CensoredQuoteFair  # noqa: E402

# chosen on pre-test (tune_core / tune_trend / tune_sigma): accuracy is flat across the grid, so the smoothest
# setting within ~0.5% of the best mean |e| was taken.
CORE = dict(q_level={'default': 0.0015, 'Cash/NX': 0.003}, q_slope={'default': 0.0, 'Cash/NX': 0.001},
            trend_segments=('Cash/NX',), P_slope0=0.05 ** 2, R_sale=0.13 ** 2, huber_c=1.5, rho=0.9,
            N_sig=80, clip_sig=2.0)


class CQ_SalesOnly(CensoredQuoteFair):
    """V0: the same robust state-space filter on sale prints only (reference inside the family)."""
    name = 'cq_v0_sales_only'

    def __init__(self, **kw):
        super().__init__(**{**dict(CORE, use_outcomes=False, use_asks=False), **kw})


class CQ_Outcomes(CensoredQuoteFair):
    """V1: + quote outcomes (sold / unsold at the next look) through the hazard likelihood, market-wide
    adaptive hazard intercept (half-life 3 h), outcome weight 0.5 (tune_outcomes)."""
    name = 'cq_v1_outcomes'

    def __init__(self, **kw):
        super().__init__(**{**dict(CORE, use_outcomes=True, w_out=0.5, adaptive_alpha=True, alpha_hl_days=0.125,
                                use_asks=False), **kw})


class CQ_OutcomesFixedAlpha(CensoredQuoteFair):
    """V1b: as V1 but the hazard intercept fixed at its pre-test value (shows the demand-drift risk)."""
    name = 'cq_v1b_outcomes_fixed_alpha'

    def __init__(self, **kw):
        super().__init__(**{**dict(CORE, use_outcomes=True, w_out=0.5, adaptive_alpha=False, use_asks=False), **kw})


class CQ_OutcomesAsks(CensoredQuoteFair):
    """V2: V1 + ask-presence quantile steps (tau 0.2, weight 0.01; pre-test says asks add nothing, kept small)."""
    name = 'cq_v2_outcomes_asks'

    def __init__(self, **kw):
        super().__init__(**{**dict(CORE, use_outcomes=True, w_out=0.5, adaptive_alpha=True, alpha_hl_days=0.125,
                                use_asks=True, w_ask=0.01, ask_tau=0.2), **kw})


BOOK = dict(use_book=True, w_book=1.0, book_tau=0.2, book_age_h=3.0, book_min=3, book_dt_h=1.0)   # tune: book sweep


class CQ_OutcomesBook(CensoredQuoteFair):
    """V3: V1 + the standing book's 20th percentile (<= 3 h readings, not known superseded) as a
    rate-capped pseudo-observation (full weight at most once per hour of book time)."""
    name = 'cq_v3_outcomes_book'

    def __init__(self, **kw):
        super().__init__(**{**dict(CORE, use_outcomes=True, w_out=0.5, adaptive_alpha=True, alpha_hl_days=0.125,
                                **BOOK), **kw})


class CQ_BookOnly(CensoredQuoteFair):
    """Ablation: V3 without the quote outcomes (sales + standing book)."""
    name = 'cq_abl_sales_book'

    def __init__(self, **kw):
        super().__init__(**{**dict(CORE, use_outcomes=False, **BOOK), **kw})


class CQ_OutcomesBookMix(CensoredQuoteFair):
    """V4: V3 + fair centred on the current market-wide kind mix (seen vs sold-on-first-sight)."""
    name = 'cq_v4_outcomes_book_mix'

    def __init__(self, **kw):
        super().__init__(**{**dict(CORE, use_outcomes=True, w_out=0.5, adaptive_alpha=True, alpha_hl_days=0.125,
                                mix_w=1.0, mix_hl_days=0.25, **BOOK), **kw})


class CQ_BookMix(CensoredQuoteFair):
    """Ablation: V4 without the quote outcomes (sales + standing book + kind-mix centring)."""
    name = 'cq_abl_sales_book_mix'

    def __init__(self, **kw):
        super().__init__(**{**dict(CORE, use_outcomes=False, mix_w=1.0, mix_hl_days=0.25, **BOOK), **kw})
