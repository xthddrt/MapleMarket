"""How much fill evidence (sales after a listing time t0, observed by T_END) each timing convention gives:
certain (t_lo >= t0), fractional (uniform over [t_lo, t_hi]), optimistic (t_hi > t0). Counted in sales (rows)."""
import numpy as np, pandas as pd
from q import T_END
ev = pd.read_csv('sales_evidence.csv')
ev = ev[(ev.dup_misread_seller == 0)]
T0 = T_END - 0.5
out = []
for h in range(0, 12):
    t0 = T0 + h / 24
    x = ev[ev.t_hi > t0]
    cert = x.t_lo >= t0
    frac = np.where(cert, 1.0, np.where(x.t_lo.notna(), (x.t_hi - t0) / (x.t_hi - x.t_lo), 0.0))
    for kind in ('sold/partial', 'first sight'):
        m = ~x.kind.isin(('sold_on_first_sight', 'partial_on_first_sight')) if kind == 'sold/partial' else x.kind.isin(('sold_on_first_sight', 'partial_on_first_sight'))
        out.append(dict(h=h, kind=kind, optimistic=int(m.sum()), fractional=round(float(frac[m.values].sum())), certain=int((cert & m).sum()),
                        unbounded=int((m & x.t_lo.isna()).sum())))
r = pd.DataFrame(out)
print(r.pivot(index='h', columns='kind', values=['certain', 'fractional', 'optimistic', 'unbounded']).to_string())
