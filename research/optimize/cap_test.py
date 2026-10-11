"""Owner, 2026-10-10: remove the 20k mesos-per-item stock cap; test units caps instead (pieces: at most P held at
once; stacks: at most F x the item's average units sold per 12 h, known before the buy). Current Scalp settings
otherwise (buy -b sigma, sell +b/4 sigma, b 1.0 / 0.75 / 1.0). Recent 12 h (in sample) and a 6 h -> 6 h walk-forward
for the 18-slot store (list ranked on [T-12h, T-6h), store run on [T-6h, T])."""
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import strategy as ST
import engine
import b_grid
H = 1 / 24
def variants(stack):
    def units(P, F):
        return lambda key, avg12: (max(1.0, F * avg12) if key in stack else P)
    return {"mesos cap 20k (now)": dict(cap=20_000),
            "no cap": dict(cap=None),
            "pieces 1, stacks 10% of 12h volume": dict(cap=None, cap_units_fn=units(1, 0.10)),
            "pieces 1, stacks 25%": dict(cap=None, cap_units_fn=units(1, 0.25)),
            "pieces 2, stacks 25%": dict(cap=None, cap_units_fn=units(2, 0.25)),
            "pieces 2, stacks 50%": dict(cap=None, cap_units_fn=units(2, 0.50))}
def run(data, kind, stack, w0, w1, hours, extra):
    table = b_grid.load_table(hours, w0)
    engine.warm_fair_model("v3", data, t_fit=w0)
    items, cands = [], []
    for b in ST.B_VALUES:
        cfg = ST.config(b, w0, w1, table, mark_rule="fair_fee"); cfg.update(extra)
        r = engine.run(data, cfg)
        mine = ST.keys_of(kind, b)
        it = r["items"][r["items"].key.isin(mine)]; items.append(it)
        bu = r["buys"][r["buys"].key.isin(mine)]; fl = r["fills"][r["fills"].lot_id.isin(set(bu.lot_id))]
        cands += ST.candidates(bu, fl, {k: 1e18 for k in mine}, stack, w1)   # J = realized (store value)
    it = pd.concat(items)
    unreal = (it.leftover_units * it.mark_per_unit_end.fillna(0) - it.leftover_cost).sum()
    return dict(spent=it.cost_bought.sum(), realized=it.realized.sum(), unrealized=unreal, bought=it.units_bought.sum(),
                sold=it.units_sold.sum(), buys=int(it.buys.sum()), peak_cost=it.max_capital.sum()), cands
def rank(c):
    return [k for _, k in sorted(((v[0] / max(v[1], ST.MIN_SLOT_H), k) for k, v in ST.item_stats(c).items() if v[0] > 0), reverse=True)]
if __name__ == "__main__":
    T = engine.T_END
    data = engine.load_data(key_start=T - 1.0)
    kind, stack = ST.kinds(data)
    rows = []
    for name, extra in variants(stack).items():
        m12, c12 = run(data, kind, stack, T - 12 * H, T, 12, extra)
        _, p6 = run(data, kind, stack, T - 12 * H, T - 6 * H, 12, extra)
        _, r6 = run(data, kind, stack, T - 6 * H, T, 6, extra)
        o12, o6 = rank(c12), rank(p6)
        row = dict(variant=name, **m12,
                   roi_realized=m12["realized"] / m12["spent"], roi_total=(m12["realized"] + m12["unrealized"]) / m12["spent"],
                   store25_12h_insample=ST.store_fcfs(c12, set(o12[:25]))[0],
                   store25_wf6h=ST.store_fcfs(r6, set(o6[:25]))[0], store40_wf6h=ST.store_fcfs(r6, set(o6[:40]))[0])
        rows.append(row); print({k: (round(v, 3) if isinstance(v, float) and abs(v) < 10 else (round(v) if isinstance(v, float) else v)) for k, v in row.items()}, flush=True)
    pd.DataFrame(rows).to_csv(os.path.join(HERE, "cap_test.csv"), index=False)
