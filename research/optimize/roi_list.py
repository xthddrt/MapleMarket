"""ROI per item (owner, 2026-10-10), no cash constraint: the Scalp strategy (strategy.py: buy at -b sigma, sell at
+b/4 sigma, b per kind, cap 20k per item, A_rank fills) over the recent 12 h and the 12 h before, each its own run.
realized   = fills' P&L after the 3% fee (sold within the window)
unrealized = units still held at the window's end x (0.97 x fair at the end - cost)   (gains and losses)
ROI        = (realized + unrealized) / mesos spent;  realized ROI = realized / mesos spent
The previous window has no fill table fitted before it (no full-coverage data before T-24h), so it uses the recent
window's table (fitted on data up to T-12h: i.e. partly on itself) and is labelled in-sample.
    .venv/bin/python research/optimize/roi_list.py
"""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import strategy as ST
import engine
OUT = os.path.join(HERE, "roi_items.csv")
def run(data, kind, w0, w1, table):
    rows, fl_all, b_all = [], [], []
    for b in ST.B_VALUES:
        r = engine.run(data, ST.config(b, w0, w1, table, mark_rule="fair_fee", kind=kind))
        mine = ST.keys_of(kind, b)
        it = r["items"][r["items"].key.isin(mine)]
        rows.append(it)
    return pd.concat(rows, ignore_index=True)
def main():
    T = engine.T_END
    data = engine.load_data(key_start=T - 1.0)
    kind, _ = ST.kinds(data)
    rec_table = ST.load_table("recent")
    try:
        prev_table, prev_label = ST.load_table("previous"), "out of sample"
    except Exception as e:
        prev_table = dict(rec_table); prev_table["cutoff"] = T - 1.0; prev_table.pop("_path", None)
        prev_label = "fill shares measured on the following 12 h (in-sample)"
    out = {}
    for name, w0, w1, table in (("prev", T - 1.0, T - 0.5, prev_table), ("recent", T - 0.5, T, rec_table)):
        engine.warm_fair_model("v3", data, t_fit=w0)
        it = run(data, kind, w0, w1, table)
        it = it.assign(unrealized=it.leftover_units * it.mark_per_unit_end.fillna(0) - it.leftover_cost)
        it = it[it.buys > 0]
        out[name] = it.set_index("key")[["name", "category", "buys", "units_bought", "units_sold", "cost_bought",
                                         "realized", "unrealized", "leftover_units", "leftover_cost"]]
    P, R = out["prev"], out["recent"]
    t = R.add_suffix("_recent").join(P.add_suffix("_prev"), how="outer")
    t["name"] = t.name_recent.fillna(t.name_prev); t["kind"] = t.index.map(kind)
    for w in ("prev", "recent"):
        for c in ("buys", "units_bought", "units_sold", "cost_bought", "realized", "unrealized", "leftover_cost"):
            t[f"{c}_{w}"] = t[f"{c}_{w}"].fillna(0)
        sp = t[f"cost_bought_{w}"].replace(0, np.nan)
        t[f"roi_{w}"] = (t[f"realized_{w}"] + t[f"unrealized_{w}"]) / sp
        t[f"roi_realized_{w}"] = t[f"realized_{w}"] / sp
    sp = (t.cost_bought_prev + t.cost_bought_recent).replace(0, np.nan)
    t["profit_total"] = t.realized_prev + t.unrealized_prev + t.realized_recent + t.unrealized_recent
    t["roi_total"] = t.profit_total / sp
    t["roi_realized_total"] = (t.realized_prev + t.realized_recent) / sp
    t["spent_total"] = sp
    t["both_windows"] = (t.cost_bought_prev > 0) & (t.cost_bought_recent > 0)
    t["prev_label"] = prev_label
    cols = ["name", "kind", "both_windows", "spent_total", "profit_total", "roi_total", "roi_realized_total",
            "cost_bought_prev", "realized_prev", "unrealized_prev", "roi_prev",
            "cost_bought_recent", "realized_recent", "unrealized_recent", "roi_recent",
            "units_bought_prev", "units_sold_prev", "units_bought_recent", "units_sold_recent", "buys_prev", "buys_recent"]
    t = t[cols + ["prev_label"]].sort_values("roi_total", ascending=False)
    t.to_csv(OUT)
    tot = {w: (t[f"cost_bought_{w}"].sum(), t[f"realized_{w}"].sum(), t[f"unrealized_{w}"].sum()) for w in ("prev", "recent")}
    print(f"T = {engine.T_END:.6f}; previous window: {prev_label}")
    for w, (c, r, u) in tot.items():
        print(f"{w:7s} spent {c:>11,.0f}  realized {r:>10,.0f} ({r / c:.1%})  unrealized {u:>10,.0f} ({u / c:.1%})  total ROI {(r + u) / c:.1%}")
    pd.set_option("display.width", 240)
    show = t[t.spent_total >= 5000]
    fmt = show.head(40)[["name", "kind", "both_windows", "spent_total", "profit_total", "roi_total", "roi_realized_total", "roi_prev", "roi_recent"]]
    print(fmt.round(3).to_string())
    print("\nitems traded:", len(t), "| both windows:", int(t.both_windows.sum()), "| spent >= 5k:", len(show))
if __name__ == "__main__":
    main()
