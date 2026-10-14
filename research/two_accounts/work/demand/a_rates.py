"""(a) units sold per listing-hour by ask/fair band, scrolls vs NX; stack size effect.
Definitions exactly as mesos_filter.build/rates: same-session readings, gap < 12 h, exposure = gap (still listed) or
gap/2 (sold); units sold = qty (sold) or qty - next qty (partial)."""
import numpy as np
import pandas as pd

from common import BANDS, band_label, load_readings, OUTD

rd, ev = load_readings()
rd.to_pickle(OUTD + "/rd_joined.pkl")
rng = np.random.default_rng(1)


def cell(d, nboot=200):
    """rates per listing-hour with a cluster bootstrap over listings (90% interval)."""
    g = d.groupby("lineage_id").agg(p=("purchase", "sum"), u=("units_sold", "sum"), h=("hours", "sum"))
    P, U, H = g.p.sum(), g.u.sum(), g.h.sum()
    if H <= 0:
        return None
    arr = g[["p", "u", "h"]].values
    bs = []
    for _ in range(nboot):
        s = arr[rng.integers(0, len(arr), len(arr))].sum(0)
        bs.append((s[0] / s[2], s[1] / s[2]))
    bs = np.array(bs)
    return dict(readings=len(d), listings=len(g), listing_h=round(H), purchases=int(P), units=int(U),
                purch_per_h=P / H, units_per_h=U / H,
                uph_lo=np.quantile(bs[:, 1], 0.05), uph_hi=np.quantile(bs[:, 1], 0.95),
                mean_h_to_first_sale=H / max(P, 1e-9))


rows = []
for kind in ["scroll", "NX"]:
    for xcol, xname in [("r", "ask/fair"), ("rl", "ask/(fair x L of its spot)")]:
        for lo, hi in BANDS:
            d = rd[(rd.kind == kind) & (rd[xcol] >= lo) & (rd[xcol] < hi)]
            if kind == "scroll":
                d1 = d[d.qty_items == 1]
            else:
                d1 = d
            c = cell(d1)
            if c:
                rows.append(dict(kind=kind, x=xname, band=band_label(lo, hi), subset="stack 1" if kind == "scroll" else "piece", **c))
            if kind == "scroll":
                c = cell(d)
                if c:
                    rows.append(dict(kind=kind, x=xname, band=band_label(lo, hi), subset="all stacks", **c))
T = pd.DataFrame(rows)
pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 30)
print(T.round(4).to_string())
T.to_csv(OUTD + "/a_band_rates.csv", index=False)

# buy-list only (the scrolls we buy) as a check
print("\n-- buy-list scrolls only, stack 1, ask/fair bands")
for lo, hi in BANDS:
    d = rd[(rd.kind == "scroll") & rd.buy & (rd.qty_items == 1) & (rd.r >= lo) & (rd.r < hi)]
    c = cell(d, 50)
    if c:
        print(band_label(lo, hi), {k: (round(v, 4) if isinstance(v, float) else v) for k, v in c.items()})

# stack size, near fair (location-adjusted 0.90-1.10 and raw 0.85-1.15)
print("\n-- stat scroll stacks by size s (units per day of the stack, purchase events per hour)")
srows = []
for xcol, lo, hi in [("r", 0.85, 1.15), ("rl", 0.90, 1.10)]:
    for s_lo, s_hi in [(1, 1), (2, 2), (3, 3), (4, 4), (5, 6), (7, 9), (10, 19), (20, 99)]:
        d = rd[(rd.kind == "scroll") & (rd[xcol] >= lo) & (rd[xcol] < hi) & (rd.qty_items >= s_lo) & (rd.qty_items <= s_hi)]
        c = cell(d, 100)
        if not c:
            continue
        msize = np.average(d.qty_items, weights=d.hours)
        srows.append(dict(window=f"{xcol} {lo}-{hi}", s=f"{s_lo}-{s_hi}" if s_lo != s_hi else str(s_lo), mean_s=msize,
                          readings=c["readings"], listings=c["listings"], listing_h=c["listing_h"],
                          purchases=c["purchases"], units=c["units"], units_per_day=24 * c["units_per_h"],
                          upd_lo=24 * c["uph_lo"], upd_hi=24 * c["uph_hi"], purch_per_h=c["purch_per_h"],
                          H_hours=msize / c["units_per_h"] if c["units_per_h"] > 0 else np.inf))
S = pd.DataFrame(srows)
print(S.round(3).to_string())
S.to_csv(OUTD + "/a_stack_rates.csv", index=False)

# purchases: units per purchase event by stack size (how many units a buyer takes at once)
print("\n-- units per purchase event (partial + sold), stat scrolls near fair, by stack size")
d = rd[(rd.kind == "scroll") & (rd.r.between(0.85, 1.15)) & rd.purchase]
d = d.assign(sb=pd.cut(d.qty_items, [0, 1, 2, 4, 9, 99]))
print(d.groupby("sb", observed=True).agg(n=("units_sold", "size"), mean_units=("units_sold", "mean"),
                                          share_whole=("outcome", lambda x: (x == "sold").mean())).round(3))
