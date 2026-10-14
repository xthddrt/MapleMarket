"""Deal flow passing  m >= A + k p  per scraper-hour (traded set): units, cost, expected & realized margin."""
import numpy as np, pandas as pd, sim2
P = sim2.load_pool(); LAM1 = 16.33; n = len(P['F'])
m = 0.97 * P['SP'] - P['p']
phi = np.where(P['nx'], 0.937, 0.968)
mr = phi * 0.97 * P['SP'] - P['p']
q = np.where(P['nx'], 1, P['q'])
rows = []
for kind in ['nx', 'sc']:
    sel = P['nx'] if kind == 'nx' else ~P['nx']
    for k in [0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.5, 0.6, 0.8, 1.0]:
        for A in ([0, 2000, 4000, 8000] if kind == 'nx' else [0, 1000]):
            ok = sel & (m >= A + k * P['p']) & (P['p'] <= 0.75 * P['F'])
            f = LAM1 / n
            rows.append(dict(kind=kind, k=k, A=A, deals_h=ok.sum() * f, cost_h=(q * P['p'])[ok].sum() * f,
                             exp_margin_h=(q * m)[ok].sum() * f, real_margin_h=(q * mr)[ok].sum() * f,
                             roi_real=(q * mr)[ok].sum() / max(1, (q * P['p'])[ok].sum()), n=int(ok.sum())))
df = pd.DataFrame(rows); print(df.round(3).to_string(index=False))
