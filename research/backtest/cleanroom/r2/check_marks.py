"""Recompute the alternative marks (qall, S-only, le_cost, liq_capped) for keys with buys, from my own lots."""
import math, sys, os
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cr2
R = "/Users/sallyliu/MapleMarket/research/backtest"
d = cr2.load()
mi = pd.read_csv(f"{R}/cleanroom/r2/items_all.csv", dtype={"key": str})
mb = pd.read_csv(f"{R}/cleanroom/r2/buys_all.csv", dtype={"key": str})
mf = pd.read_csv(f"{R}/cleanroom/r2/fills_all.csv", dtype={"key": str})
ei = pd.read_csv(f"{R}/outputs/items_default.csv", dtype={"key": str}).set_index("key")
hs = pd.read_csv(f"{R}/outputs/history_sales.csv.gz", dtype={"key": str})
vol = hs[(hs.seen_at >= cr2.T_START) & hs.kind.isin(["sold", "partial"])].groupby("key").quantity.sum()
rows = []
for key, g in mb.groupby("key"):
    it = cr2.Item(d, key)
    it.lifted = set()
    fq = it.f(cr2.T_END)
    mq = 0.97 * fq["fair"] * 10 ** (-fq["sig"])
    S = 10 ** fq["S"]
    mS = 0.97 * S * 10 ** (-fq["sig"])
    r = mi.set_index("key").loc[key]
    mark = r.mark_per_unit_end
    sold = mf[mf.key == key].groupby("lot").units.sum()
    left = [(b.units - sold.get(i, 0), b.pe) for i, b in enumerate(g.itertuples())]
    le = r.realized + sum(u * (min(mark, pe) - pe) for u, pe in left)
    lu = sum(u for u, _ in left)
    cap = vol.get(key, 0) * 1.0
    excess = max(0.0, lu - cap)
    # pro rata over lots: each lot's excess share marked at min(mark, cost)
    liq = r.net
    if lu > 0 and excess > 0:
        fr = excess / lu
        liq = r.net + sum(u * fr * (min(mark, pe) - mark) for u, pe in left)
    rows.append(dict(key=key, qall_cr=r.realized + lu * mq - r.leftover_cost, qall_en=ei.loc[key, "net_mark_qall"],
                     S_cr=r.realized + lu * mS - r.leftover_cost, S_en=ei.loc[key, "net_mark_S"],
                     le_cr=le, le_en=ei.loc[key, "net_mark_le_cost"], liq_cr=liq, liq_en=ei.loc[key, "net_liq_capped"],
                     uni=r.universe))
x = pd.DataFrame(rows)
for c in ["qall", "S", "le", "liq"]:
    dd = (x[c + "_cr"] - x[c + "_en"]).abs()
    print(c, "keys differing", (dd > 1e-3).sum(), "sum cr", x[c + "_cr"].sum().round(1), "sum en", x[c + "_en"].sum().round(1))
    if (dd > 1e-3).sum():
        print(x.loc[dd > 1e-3, ["key", c + "_cr", c + "_en"]].head())
print(x.groupby("uni")[["qall_cr", "S_cr", "le_cr", "liq_cr"]].sum())
