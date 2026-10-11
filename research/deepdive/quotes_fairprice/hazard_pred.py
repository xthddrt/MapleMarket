"""Hazard-weighted ask as a fair-price predictor: E[log price of the next sale | book] =
sum_j h_j * lp_j / sum_j h_j, h_j = P(ask j is lifted before the next visit) from a logit on x = lp - sales median
(last 20) and the ask's market rank fraction, fit on outcomes known before the test window only."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/deepdive/quotes_fairprice')
from data import OUT, T_TEST  # noqa: E402
from hazard import logit_fit  # noqa: E402
from sweep_quotes import qfeats  # noqa: E402

pd.set_option('display.width', 250)


def main():
    u = pd.read_pickle(f'{OUT}/hazard_obs2.pkl')
    k = u[u.outcome.isin(['sold', 'unsold']) & u.ref.notna() & u.gap_h.notna()].copy()
    k['y'] = (k.outcome == 'sold').astype(float)
    tr = k[k.next_t < T_TEST]
    X = lambda f: np.column_stack([f.x.clip(-1, 1), f.x.clip(-1, 1) ** 2, f.rank_frac])
    b = logit_fit(X(tr), tr.y.values)
    print('weighting logit (pre-test): intercept, x, x^2, rank_frac =', b.round(3))
    d = pd.read_pickle(f'{OUT}/targets.pkl')
    B = pd.read_pickle(f'{OUT}/books.pkl')
    te = d[d.test & (d.n_prior >= 5)].copy()
    hw, hw_ex, q20 = [], [], []
    for r in te.itertuples():
        bk = B[r.sale_id]
        for excl, out in ((False, hw), (True, hw_ex)):
            m = bk['age'] <= 3
            if excl:
                m &= ~bk['own']
            lp = bk['lp'][m]
            if len(lp) == 0:
                out.append(np.nan); continue
            x = np.clip(lp - r.S_med_last20, -1, 1)
            rank = np.array([(lp < v - 1e-12).mean() for v in lp]) if len(lp) < 400 else \
                np.searchsorted(np.sort(lp), lp - 1e-12) / len(lp)
            h = 1 / (1 + np.exp(-(b[0] + b[1] * x + b[2] * x ** 2 + b[3] * rank)))
            out.append(np.sum(h * lp) / np.sum(h))
        f = qfeats(bk, 3.0)
        q20.append(f.get('q20', np.nan))
    te['HW'] = hw; te['HW_exOwn'] = hw_ex; te['q20'] = q20
    te['blend_q20'] = 0.6 * te.S_med_last20 + 0.4 * te.q20
    te['blend_HW'] = 0.5 * te.S_med_last20 + 0.5 * te.HW
    m = te[['HW', 'q20']].notna().all(axis=1)
    te = te[m]
    sp = te.kind.isin(['sold', 'partial'])
    rows = []
    for p in ('S_med_last20', 'q20', 'HW', 'HW_exOwn', 'blend_q20', 'blend_HW'):
        e = te[p] - te.lp
        rows.append({'pred': p, 'n': int(e.notna().sum()), 'MdAE': e.abs().median(), 'bias': e.median(),
                     'MdAE_sold/partial': e[sp].abs().median(), 'MdAE_first_sight': e[~sp].abs().median(),
                     'within25%': (e.abs() <= np.log10(1.25)).mean()})
    print(pd.DataFrame(rows).round(4).to_string(index=False))


if __name__ == '__main__':
    main()
