"""Does what comes back depend on how far under fair the offer was? (owner, 2026-12-01: "why is it that only offers at
or under 0.8x fair are counted. should we use all offer data or no"). a_from_data.py's share of fair that came back and
its A (average, ceiling 1), by the offer's price / fair. Same command line as a_from_data.py.
"""
import numpy as np
import flat_cost_all_kinds as FC
import tabs_basic as TB
import a_from_data as AD
SS = TB.SS
BANDS = (0, 0.5, 0.65, 0.8, 0.9, 1.0, 1.1, 99)

d = SS.d; off = d[d.src == "offer"]; r = 10 ** (off.lp - off.fair).values
print(f"offers in the cache: {len(off):,}; price / fair: " + ", ".join(f"{q:.0%} {np.quantile(r, q):.2f}" for q in (0.01, 0.25, 0.5, 0.75, 0.99, 1.0)))
FC.CAP = 99.0; o, _ = FC.prepare(d, SS.D["t_end"], 4.0, SS.repo, SS.D.get("first"), SS.D.get("first_ms")); e = SS.K["equipment"]
print(f"judged offers at any price: {len(o):,}; equipment rows: {len(e):,}, price / list fair up to {(e.price / e.sell).max():.2f}")
sets = [(AD.NAMES[i], o[o.kind == SS.KINDS[i]], "F") for i in range(3)] + [(AD.NAMES[3], e, "sell")]
print("\nprice / fair | offers | mesos at fair | middle N | share of fair that came back (by mesos) | A on the average")
for name, g, fc in sets:
    F = g[fc].values; later = g.later.values; never = np.isnan(later); rec = np.where(never, 0.0, np.minimum(F, np.where(never, 0.0, later)) / F)
    n = g.N.values.astype(float); w = (g.units.values * F).astype(float); dep = g.price.values / F
    print(f" {name}")
    for lo, hi in zip(BANDS[:-1], BANDS[1:]):
        m = (dep >= lo) & (dep < hi)
        if m.sum() < 30: continue
        print(f"   {lo:4.2f}-{min(hi, 9.99):4.2f} | {m.sum():6,} | {w[m].sum() / 1e6:7.1f}M | {np.median(n[m]):7.1f} | {(w[m] * rec[m]).sum() / w[m].sum():.2f} | {AD.fit_a(n[m], rec[m], w[m], ceil=1.0)[0]:g}")
