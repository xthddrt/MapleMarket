"""Pre-test paired evidence for each piece of fair_v3: the selected model vs the model without that piece
(fold A and fold B, items resampled). Writes pretest_ablations.csv."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd
import validate_v3 as V, common
ABL = {'no trend (beta 0)': {'beta': 0.0}, 'no NX pool': {'nx_pool': False}, 'no book': {'use_quotes': False},
       'no glide': {'tau_out_h': 0.0}, 'sigma clip 9 / kappa 0.03 / n0 10': {'clip_v': 9.0, 'kappa': 0.03, 'n0': 10},
       'phi 0.5': {'phi': 0.5}}
rows = []
for f in ('B', 'A'):
    r0, S0 = V.score(lambda: common.make('fair_v3'), f, probes=False)
    for nm, kw in ABL.items():
        r, S = V.score(lambda: common.make('fair_v3', kw), f, probes=False)
        d, lo, hi = V.paired(S, S0)
        rows.append(dict(fold=f, variant=nm, meanAE=r['meanAE'], d_vs_selected=d, lo=lo, hi=hi, IS80=r['IS80'],
                         jumps12=r['jumps12'], sig_jumps12=r['sig_jumps12'], nx_mAE=r['mAE_Cash/NX']))
    for ref in ('fair_v2', 'B2'):
        d, lo, hi = V.paired(S0, V.reference(f, ref))
        rows.append(dict(fold=f, variant=f'selected vs {ref}', meanAE=r0['meanAE'], d_vs_selected=d, lo=lo, hi=hi))
D = pd.DataFrame(rows)
D.to_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pretest_ablations.csv'), index=False)
print(D.round(4).to_string())
