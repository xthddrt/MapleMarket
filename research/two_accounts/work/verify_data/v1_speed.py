"""Sale speed at fair, traded set: the replay's estimator (half-gap exposure, Poisson on log r in 0.85-1.15) vs an
interval-censored exponential MLE (P(sold within gap g) = 1 - exp(-rate g)), by day; plus gap lengths."""
from common import *
from scipy.optimize import minimize
sc, nx, unt, lab = traded()
rd = pd.read_pickle(O + 'readings.pkl'); rd = rd[rd.key.isin(sc | nx)].copy()
rd['gap'] = np.where(rd.outcome == 'sold', 2 * rd.hours, rd.hours)
rd['ts'] = jd2ts(rd.t.values)
near = rd[(rd.r >= 0.85) & (rd.r <= 1.15)].copy(); near['x'] = np.log(near.r)
def ic_mle(d):
    x, g, y = d.x.values, d.gap.values, d.purchase.values.astype(bool)
    def nll(th):
        lam = np.exp(th[0] + th[1] * x) * g
        return -(np.log(-np.expm1(-lam[y])).sum() - lam[~y].sum())
    a0, b0 = pfit(x, y.astype(float), d.hours.values)
    r = minimize(nll, [a0, b0], method='Nelder-Mead', options={'xatol': 1e-6, 'fatol': 1e-6, 'maxiter': 4000})
    return math.exp(r.x[0]), r.x[1]
DAYS = [pd.Timestamp(x) for x in ('2026-10-10T06:00Z', '2026-10-11T06:00Z', '2026-10-12T06:00Z', '2026-10-13T06:00Z', '2026-10-15T00:00Z')]
rows = []
for kind, m in (('NX piece', ~near.stackable), ('scroll s=1', near.stackable & (near.qty_items == 1))):
    for i in range(-1, 4):
        w = m & ((near.ts >= DAYS[i]) & (near.ts < DAYS[i + 1]) if i >= 0 else (near.ts >= DAYS[0]) | True)
        d = near[w]
        a, b = pfit(d.x.values, d.purchase.values.astype(float), d.hours.values)
        lam_ic, b_ic = ic_mle(d)
        # direct, no model: readings with ask in 0.97-1.03 fair, share sold within the gap, gap-matched (2-6 h)
        dd = d[(d.r >= 0.97) & (d.r <= 1.03) & (d.gap >= 2) & (d.gap <= 6)]
        lam_direct = -np.log(1 - dd.purchase.mean()) / dd.gap.mean() if len(dd) else np.nan
        rows.append(dict(kind=kind, day='all' if i < 0 else DAYS[i].strftime('%m-%d'), n=len(d), purchases=int(d.purchase.sum()),
                         med_gap_h=round(d.gap.median(), 2), share_gap_over6=round((d.gap > 6).mean(), 3),
                         h_halfgap_x12=round(1.2 / math.exp(a), 2), h_ICmle_x12=round(1.2 / lam_ic, 2),
                         h_direct_097_103_x12=round(1.2 / lam_direct, 2), n_direct=len(dd), slope_halfgap=round(b, 2), slope_ic=round(b_ic, 2)))
print(pd.DataFrame(rows).to_string())
