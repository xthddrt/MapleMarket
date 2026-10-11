"""Diff clean-room r2 items/buys/fills against the engine's outputs."""
import sys
import pandas as pd, numpy as np
R = "/Users/sallyliu/MapleMarket/research/backtest"
suf = sys.argv[1] if len(sys.argv) > 1 else ""
mi = pd.read_csv(f"{R}/cleanroom/r2/items{suf}.csv", dtype={"key": str})
mb = pd.read_csv(f"{R}/cleanroom/r2/buys{suf}.csv", dtype={"key": str})
mf = pd.read_csv(f"{R}/cleanroom/r2/fills{suf}.csv", dtype={"key": str})
ei = pd.read_csv(f"{R}/outputs/items_default.csv", dtype={"key": str})
et = pd.read_csv(f"{R}/outputs/trades_default.csv", dtype={"key": str})
cols = ["buys", "units_bought", "cost_bought", "units_sold", "realized", "leftover_units", "leftover_cost",
        "leftover_mark", "net", "mark_per_unit_end", "net_ex_largest_trade", "net_ex_snipes", "snipe_buys",
        "tape_sales_filled", "max_capital", "displaced_sales", "displaced_items"]
m = mi.merge(ei, on="key", suffixes=("_cr", "_en"), how="left")
bad = 0
for c in cols:
    if c + "_cr" not in m:
        continue
    d = (m[c + "_cr"].fillna(0) - m[c + "_en"].fillna(0)).abs()
    nb = (d > 1e-3).sum()
    bad += nb
    if nb:
        print(f"{c}: {nb} keys differ, e.g.\n", m.loc[d > 1e-3, ["key", c + "_cr", c + "_en"]].head(10).to_string())
print("item columns differing:", bad, "over", len(m), "keys")
print("sum realized cr/en", mi.realized.sum(), m.realized_en.sum(), "net", mi.net.sum(), m.net_en.sum())
# buys
eb = et[et.event == "buy"]
eb = eb[eb.key.isin(set(mi.key))]
kb = set(zip(mb.key, mb.quote_id)) if len(mb) else set()
ke = set(zip(eb.key, eb.quote_id))
print("buys: mine", len(kb), "engine", len(ke), "only mine", sorted(kb - ke)[:10], "only engine", sorted(ke - kb)[:10])
j = mb.merge(eb, on=["key", "quote_id"], suffixes=("_cr", "_en"))
for a, b in [("fair_cr", "fair_en"), ("sig", "sigma"), ("plan", "planned_ask"), ("units_cr", "units_en"), ("pe", "price_each"),
             ("lot_pnl_cr", "lot_pnl_en"), ("thr", "threshold")]:
    if a in j and b in j:
        d = (j[a] - j[b]).abs()
        print(f"  buy {a} vs {b}: max abs diff {d.max():.3g}")
# fills
ef = et[(et.event == "fill") & et.key.isin(set(mi.key))]
mf2 = mf.assign(lot_id=mf.key + "#" + mf.lot.astype(str))
fa = mf2.groupby(["key", "sale_id"]).units.sum()
fb = ef.groupby(["key", "sale_id"]).units.sum()
x = pd.concat([fa.rename("cr"), fb.rename("en")], axis=1).fillna(0)
x = x[(x.cr - x.en).abs() > 1e-9]
print("fills by (key, sale) differing:", len(x)); print(x.head(20))
jf = mf2.merge(ef, on=["lot_id", "sale_id"], suffixes=("_cr", "_en"))
print("fill rows matched", len(jf), "of", len(mf2), len(ef), "ask diff max", (jf.ask_cr - jf.ask_en).abs().max() if len(jf) else None,
      "units diff max", (jf.units_cr - jf.units_en).abs().max() if len(jf) else None)
