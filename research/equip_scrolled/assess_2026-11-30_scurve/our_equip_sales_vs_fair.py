"""What our store's equipment really sold for against the champion fair (owner, 2026-12-01: "what equipments were
previously selling for vs the fair we have now? how much of a discount was there on top of the already .98*fair").
Every equipment buy of ours sold in the store: the store price (what it netted / 0.97) against the unified fair of its
identical copies at the moment of the sale (our own stores' copies left out of the asks), and at the buy.

    UNIFIED_S=Sa MM_SELL=0.99 EQ_ROWS=rows_now.pkl WIN_ALL=1 <repo>/.venv-research/bin/python our_equip_sales_vs_fair.py <repo> <cache> <eq> <lean state>
"""
import sys
import numpy as np
import tabs_basic as TB
import speed_fit as SF
import unified as UF
SS = TB.SS; OURS = ("AMWF", "Thrifty", "Thrift", "Brahma")
E = UF.Equip(sys.argv[3] + "/state.db", sys.argv[3] + "/events.pkl")


def fair_at(item, cell, t_ms):
    y = E.sales_S(item, cell, t_ms, None); T = E.last_T
    E.asks(item, cell, t_ms, None)                  # (fills the group's cache)
    cl, first, last, sold_t, _ = E.cache[(item, cell)]; a = []
    for i in np.flatnonzero((first <= t_ms) & (last >= t_ms - UF.LIVE_MS) & (sold_t >= t_ms)).tolist() if len(cl) else []:
        if cl[i][1] in OURS: continue
        q = cl[i][4][0][1]
        for tt, pp in cl[i][4]:
            if tt > t_ms: break
            q = pp
        if q > 0: a.append(np.log10(q))
    f = UF.fair_log(y, a, T, t_ms)
    return 10 ** f if f == f else np.nan


rows = []
for b in SS.buys:
    if b["kind"] != "equip piece": continue
    st = [x for x in b["sold"] if x[0] != "NPC"]
    if not st: continue
    cell = SF.eq_group(b)
    if cell is None: continue
    _, _, each, ts = st[0]; price = each / 0.97
    rows.append((b["name"], b["at"][:10], price, fair_at(b["item_id"], cell, ts * 1000), fair_at(b["item_id"], cell, b["t"] * 1000), b.get("fair"), (ts - b["t"]) / 3600))
R = [r for r in rows if r[3] == r[3]]
print(f"{len(rows)} equipment buys of ours sold in the store with their group found; {len(R)} with a champion fair at the sale")
print("item | bought | store price | champion fair at the sale | price / fair | champion fair at the buy | the fair we bought on | hours to sell")
for n, d, p, fs, fb, f0, h in sorted(R, key=lambda r: r[1]):
    print(f"  {n[:28]:28s} | {d} | {p:>11,.0f} | {fs:>11,.0f} | {p / fs:5.2f} | {fb:>11,.0f} | {f0 or 0:>11,.0f} | {h:6.1f}")
p = np.array([r[2] for r in R]); fs = np.array([r[3] for r in R]); h = np.array([r[6] for r in R]); d = np.array([r[1] for r in R])
for lab, m in (("all", np.ones(len(R), bool)), ("from 11-25 (list at 0.98)", d >= "2026-11-25"), ("sold within 24 h", h <= 24), ("sold after 24 h", h > 24)):
    if not m.any(): continue
    r = p[m] / fs[m]
    print(f"  {lab:26s} {m.sum():3d} sales | price / champion fair: by mesos {p[m].sum() / fs[m].sum():.3f}, middle {np.median(r):.3f}, quarter {np.quantile(r, 0.25):.3f}, three quarters {np.quantile(r, 0.75):.3f}"
          f" | beyond 0.98: by mesos {p[m].sum() / fs[m].sum() / 0.98 - 1:+.1%}")
