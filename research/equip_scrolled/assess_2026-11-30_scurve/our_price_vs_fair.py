"""At what price / fair did our own lots sell (the half of the sale-time estimate that is ours)? Every store sale of a
scroll, NX or Etc lot of ours: the price (what it netted / 0.97) over the champion fair at that moment (unified.line),
and over the fair we bought on; by kind and by the list rule of the day (at fair until 11-25, 0.98 x fair after).
Equipment: our_equip_sales_vs_fair.py.

    UNIFIED=<parts folder> UNIFIED_S=Sa MM_SELL=0.99 EQ_ROWS=rows_now.pkl WIN_ALL=1 <repo>/.venv-research/bin/python our_price_vs_fair.py <repo> <cache> <eq> <lean state>
"""
import numpy as np
import tabs_basic as TB
import unified as UF
SS = TB.SS
rows = {}
for b in SS.buys:
    k = b["kind"]
    if k == "equip piece" or not b.get("fair"): continue
    import trade_items
    kind = "Etc" if trade_items.is_etc(b["item_id"]) else ("stat scrolls" if k == "stackable" else "NX")
    L = UF.line(b["item_id"])
    if not L: continue
    lt, lf = np.array([x[0] for x in L]), np.array([x[1] for x in L])
    for how, n, each, ts in b["sold"]:
        if how == "NPC": continue
        i = np.searchsorted(lt, ts * 1000, "right") - 1
        if i < 0: continue
        p = each / 0.97
        rows.setdefault(kind, []).append((p / lf[i], p / b["fair"], n * p, b["at"][:10] >= "2026-11-25"))
for kind, R in rows.items():
    R = np.array(R, float)
    for lab, m in (("all", np.ones(len(R), bool)), ("before 11-25 (listed at fair)", R[:, 3] == 0), ("from 11-25 (0.98 x fair)", R[:, 3] == 1)):
        if not m.any(): continue
        a, b_, w = R[m, 0], R[m, 1], R[m, 2]
        print(f"{kind:12s} {lab:30s} {m.sum():4d} sales: price / champion fair middle {np.median(a):.3f}, by mesos {np.average(a, weights=w):.3f}, quarter-three quarters {np.quantile(a, 0.25):.3f}-{np.quantile(a, 0.75):.3f} | price / the fair we bought on middle {np.median(b_):.3f}")
