"""Best items for ONE 18-slot store (owner, 2026-10-10), current Scalp settings (strategy.py: buy -b sigma, sell
+b/4 sigma, b 1.0 / 0.75 / 1.0, cap 20k). An item's value to the store = its REALIZED profit per slot-hour (what a
slot earns; unsold stock blocks the slot). ROI columns (realized + unrealized at 0.97 x fair) from roi_items.csv.
Store: causal first-come-first-served admission from an item list (strategy.store_fcfs).
  in sample   : list ranked on the recent 12 h, store run on the same 12 h
  walk-forward: list ranked on [T-12h, T-6h), store run on [T-6h, T]
"""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import strategy as ST
import engine
import b_grid
H = 1 / 24
def cands(data, kind, stack, w0, w1, hours):
    table = b_grid.load_table(hours, w0)
    engine.warm_fair_model("v3", data, t_fit=w0)
    out = []
    for b in ST.B_VALUES:
        r = engine.run(data, ST.config(b, w0, w1, table, kind=kind))
        mine = ST.keys_of(kind, b)
        bu = r["buys"][r["buys"].key.isin(mine)]; fl = r["fills"][r["fills"].lot_id.isin(set(bu.lot_id))]
        out += ST.candidates(bu, fl, {k: 1e18 for k in mine}, stack, w1)     # J = realized only
    return out
def main():
    T = engine.T_END
    data = engine.load_data(key_start=T - 1.0)
    kind, stack = ST.kinds(data)
    roi = pd.read_csv(os.path.join(HERE, "roi_items.csv"), dtype={"key": str}).set_index("key")
    c12 = cands(data, kind, stack, T - 12 * H, T, 12)
    st = ST.item_stats(c12)
    t = pd.DataFrame([dict(key=k, realized=v[0], slot_hours=v[1], entries=v[2]) for k, v in st.items()]).set_index("key")
    t["realized_per_slot_h"] = t.realized / t.slot_hours.clip(lower=ST.MIN_SLOT_H)
    t = t.join(roi[["name", "kind", "spent_total", "roi_total", "roi_realized_total", "roi_recent", "roi_prev",
                    "units_bought_recent", "units_sold_recent", "buys_recent", "buys_prev"]], how="left")
    t = t[t.realized > 0].sort_values("realized_per_slot_h", ascending=False)
    order = t.index.tolist()
    ins = {n: ST.store_fcfs(c12, set(order[:n])) for n in (18, 25, 40, 60)}
    t["in_store_top25"] = t.index.map(lambda k: ins[25][1].get(k, 0.0))
    p6 = cands(data, kind, stack, T - 12 * H, T - 6 * H, 12)
    r6 = cands(data, kind, stack, T - 6 * H, T, 6)
    rank6 = [k for _, k in sorted(((v[0] / max(v[1], ST.MIN_SLOT_H), k) for k, v in ST.item_stats(p6).items() if v[0] > 0), reverse=True)]
    wf = {n: ST.store_fcfs(r6, set(rank6[:n]))[0] for n in (18, 25, 40, 60)}
    t.to_csv(os.path.join(HERE, "store_roi_items.csv"))
    print("18-slot store, realized profit:")
    print("  in sample (recent 12 h):", {n: round(v[0]) for n, v in ins.items()})
    print("  walk-forward (list from 10:25-16:25, store 16:25-22:25):", {n: round(v) for n, v in wf.items()},
          "| same 6 h with an in-sample list:", {n: round(ST.store_fcfs(r6, set(order[:n]))[0]) for n in (18, 25, 40)})
    pd.set_option("display.width", 240)
    cols = ["name", "kind", "realized_per_slot_h", "realized", "slot_hours", "in_store_top25", "roi_realized_total",
            "roi_total", "roi_prev", "roi_recent", "buys_prev", "buys_recent", "units_bought_recent", "units_sold_recent"]
    print(t[cols].head(40).round(2).to_string())
if __name__ == "__main__":
    main()
